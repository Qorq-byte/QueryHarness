// JSON and SSE share one deadline, including the time spent reading the response.
function failure(message, code, extra) {
  return Object.assign(new Error(message), { code, ...extra });
}

export function apiError(status, body) {
  const detail = body?.detail;
  const reason = typeof detail === 'string' ? detail
    : Array.isArray(detail) ? detail.map(item => item.msg).filter(Boolean).join('，')
    : detail?.message;
  const code = body?.error?.code || detail?.code || body?.code || `HTTP_${status}`;
  const message = body?.error?.message || reason || body?.message;
  return failure(typeof message === 'string' && message ? message : `服务返回错误 (HTTP ${status})`,
    code, { status, body });
}

async function request(path, { timeout = 30000, signal, onUnauthorized, ...options }, read) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (signal?.aborted) cancel();
  else signal?.addEventListener('abort', cancel, { once: true });
  const timer = setTimeout(cancel, timeout);
  try {
    const response = await fetch(path, { ...options, signal: controller.signal });
    if (!response.ok) {
      if (response.status === 401) onUnauthorized?.();
      let body;
      try { body = await response.json(); }
      catch (error) { if (!(error instanceof SyntaxError)) throw error; }
      throw apiError(response.status, body);
    }
    return await read(response);
  } catch (error) {
    if (signal?.aborted) throw new DOMException('已取消请求', 'AbortError');
    if (controller.signal.aborted) throw failure('请求超时，请稍后重试', 'API_TIMEOUT');
    if (error instanceof TypeError) throw failure('与服务的连接已中断，请检查网络后重试', 'API_OFFLINE');
    if (error instanceof SyntaxError) throw failure('服务返回的数据无法解析', 'INVALID_RESPONSE');
    throw error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

export function requestJSON(path, options = {}) {
  return request(path, options, response => response.status === 204 ? null : response.json());
}

// A transport chunk may split an event, a CRLF pair, or a multibyte character.
export async function readQueryEvents(response, onEvent) {
  if (!response.body || !/^text\/event-stream(?:;|$)/i.test(response.headers.get('content-type') || '')) {
    throw failure('查询服务没有返回事件流', 'INVALID_STREAM');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  let event = 'message';
  let data = [];
  let failureMessage;
  try {
    while (true) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split(/\r\n|\n|\r(?!$)/);
      pending = lines.pop();
      if (done) lines.push(pending.replace(/\r$/, ''), '');
      for (const line of lines) {
        if (line.startsWith(':')) continue;
        if (line === '') {
          if (data.length) {
            const value = JSON.parse(data.join('\n'));
            if (!value || typeof value !== 'object' || Array.isArray(value)) {
              throw failure('查询事件格式不正确', 'INVALID_STREAM');
            }
            if (event === 'done') return value;
            if (event === 'error') failureMessage = value.message || value.error;
            onEvent(event, value);
          }
          data = [];
          event = 'message';
        } else {
          const separator = line.indexOf(':');
          const key = separator < 0 ? line : line.slice(0, separator);
          const field = separator < 0 ? '' : line.slice(separator + 1).replace(/^ /, '');
          if (key === 'event') event = field || 'message';
          if (key === 'data') data.push(field);
        }
      }
      if (done) throw failure(failureMessage || '连接提前关闭，未收到最终查询结果', 'INCOMPLETE_STREAM');
    }
  } finally {
    try { await reader.cancel(); } catch { /* the network may have closed first */ }
    reader.releaseLock();
  }
}

export function streamQuery(body, onEvent, options = {}) {
  return request('/api/v1/query/stream', {
    timeout: 180000, ...options,
    method: 'POST', body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', ...options.headers },
  }, response => readQueryEvents(response, onEvent));
}
