import React, { useEffect, useRef, useState } from 'react';
import { useResource } from './useResource.jsx';

const base = '/api/v1/mcp';
const servers = base + '/servers';
const entry = name => servers + '/' + encodeURIComponent(name);

function Capability({ api, item, enabled }) {
  const [input,setInput] = useState(item.uri || '{}');
  const [result,setResult] = useState('');
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const current = useRef();
  useEffect(() => () => current.current?.abort(), []);
  async function invoke() {
    if (current.current || !item.implemented || !enabled) return;
    const controller = new AbortController();
    current.current = controller;
    setBusy(true); setResult(''); setError('');
    try {
      let data;
      if (item.uri) {
        if (!input.trim() || /[{}]/.test(input)) throw new Error('请先将 URI 占位符替换为实际值。');
        data = await api._fetch(base + '/resources/' + encodeURIComponent(input), {signal:controller.signal});
      } else {
        const args = JSON.parse(input);
        if (!args || Array.isArray(args) || typeof args !== 'object') throw new Error('请输入 JSON 对象。');
        data = await api._fetch(base + '/tools/' + encodeURIComponent(item.name) + '/call', {
          method:'POST', headers:api._headers(true), body:JSON.stringify({arguments:args}), signal:controller.signal,
        });
      }
      if (data.status !== 'ok') throw new Error(data.result?.message || data.result?.errors?.join('，') || '调用失败');
      if (!controller.signal.aborted) setResult(JSON.stringify(item.uri ? data.content : data.result, null, 2));
    } catch (error) {
      if (!controller.signal.aborted) setError(error instanceof SyntaxError ? '参数必须是有效的 JSON。' : error.message);
    } finally { current.current = null; if (!controller.signal.aborted) setBusy(false); }
  }
  return <details className="answer-detail">
    <summary>{item.uri || item.name} · {item.implemented ? '已绑定' : '仅声明'}</summary>
    <div className="qh-stack">
      <p>{item.description}</p>
      {item.input_schema && <pre className="qh-text">{JSON.stringify(item.input_schema,null,2)}</pre>}
      {item.implemented && enabled && <>
        <label className="qh-field">{item.uri ? '资源 URI' : '工具参数 JSON'}
          <textarea className="input-light font-mono" rows={item.uri ? 2 : 4} disabled={busy}
            value={input} onChange={e => {setInput(e.target.value); setResult(''); setError('');}}/>
        </label>
        <div><button className="btn-outline" onClick={invoke} disabled={busy}>{busy ? '请求中…' : item.uri ? '读取资源' : '调用工具'}</button></div>
        {error && <p className="notice error" role="alert">{error}</p>}
        {result && <pre className="qh-text" aria-label="MCP 结果">{result}</pre>}
      </>}
    </div>
  </details>;
}

function Entry({ api,server,readOnly,run,busy }) {
  const [open,setOpen] = useState(false);
  const details = useResource(open ? server.name : null, signal => api._fetch(entry(server.name), {signal}));
  return <article className="manage-item">
    <div className="qh-row">
      <h3>{server.name}</h3>
      <span className={`tag ${server.enabled ? 'ok' : ''}`}>{server.enabled ? '已登记' : '已停用'}</span>
      <span className="tag">{server.kind === 'builtin' ? '内置' : '外部登记'}</span>
    </div>
    <p className="muted">{server.description} · {server.transport} · {server.host}:{server.port}</p>
    <div className="qh-row">
      <button className="btn-outline" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '收起' : `工具 ${server.tool_count} · 资源 ${server.resource_count}`}
      </button>
      <button disabled={busy || readOnly} className="btn-outline" onClick={() => run('health',server)}>检查目录</button>
      {!readOnly && <button disabled={busy} className="btn-outline" onClick={() => run(server.enabled ? 'stop' : 'start',server)}>
        {server.enabled ? '停用' : '启用'}
      </button>}
      {!readOnly && server.kind === 'external' && <button disabled={busy} className="subtle-action text-red-600"
        onClick={() => run('remove',server)}>移除登记</button>}
    </div>
    {details.loading && <p role="status">正在读取工具与资源…</p>}
    {details.error && <p role="alert" className="notice error">{details.error} <button onClick={details.retry}>重试</button></p>}
    {details.value && <div>
      {!details.value.tools.length && !details.value.resources.length && <p className="muted">没有登记工具或资源。</p>}
      {[...details.value.tools,...details.value.resources].map(item =>
        <Capability api={api} item={item} enabled={details.value.enabled && (!readOnly || !!item.uri)} key={item.uri || item.name}/>)}
    </div>}
  </article>;
}

export function McpPanel({ api }) {
  const list = useResource('servers', signal => api._fetch(servers,{signal}));
  const [message,setMessage] = useState(null);
  const [busy,setBusy] = useState(false);
  const [adding,setAdding] = useState(false);
  const [filter,setFilter] = useState('');
  async function run(action,server) {
    if (busy) return;
    if (['remove','stop'].includes(action) && !confirm(`确认${action === 'stop' ? '停用' : '移除登记'} ${server.name}？`)) return;
    setMessage(null); setBusy(true);
    try {
      const data = action === 'register'
        ? await api._fetch(servers + '/register', {method:'POST', headers:api._headers(true), body:JSON.stringify(server)})
        : action === 'remove'
          ? await api._fetch(entry(server.name), {method:'DELETE'})
          : await api._fetch(entry(server.name) + '/' + action, {method:'POST'});
      if (action === 'health') {
        if (data.check_scope !== 'local_catalog' || data.remote_checked !== false) throw new Error('未确认检查范围。');
        setMessage({ text:server.name + ' · ' + data.message, error:data.status === 'error' });
        return;
      }
      const expected = {register:'registered',remove:'removed',start:'started',stop:'stopped'};
      if (data.status !== expected[action]) throw new Error('目录状态未确认，请刷新核对。');
      setMessage({ text:action === 'register' ? '已在当前进程登记，重启后失效。' : '本地目录已更新。' });
      setAdding(false); setFilter(''); list.retry();
    } catch (error) {setMessage({error:true,text:error.message});}
    finally {setBusy(false);}
  }
  const items = list.value?.servers?.filter(item =>
    [item.name,item.server_type,item.description].join(' ').toLowerCase().includes(filter.toLowerCase()));
  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>MCP 服务</h2>
      <p>本地目录显示已注册的工具和资源。目录检查不会连接远端，只有已绑定的内置能力可以在此调用。</p>
    </header>
    <div className="qh-row">
      <input className="input-light flex-1" aria-label="筛选 MCP 服务" value={filter} placeholder="按名称或类型筛选" onChange={event => setFilter(event.target.value)}/>
      <button className="btn-outline" onClick={list.retry} disabled={busy || list.loading}>刷新</button>
      {list.value?.configuration_read_only === false && <button className="btn-dark" disabled={busy} onClick={() => setAdding(!adding)}>{adding ? '取消登记' : '登记外部服务'}</button>}
    </div>
    {adding && list.value?.configuration_read_only === false && <form className="manage-item" onSubmit={event => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.currentTarget));
      run('register',{...data,port:Number(data.port),name:data.name.trim()});
    }}>
      <p className="muted">仅在当前进程保存元数据。请勿填写密钥、密码或命令。</p>
      <div className="field-row">
        <label>名称<input className="input-light" required name="name" maxLength={128}/></label>
        <label>传输方式<select className="input-light" name="transport"><option>sse</option><option>stdio</option></select></label>
        <label>主机<input className="input-light" required name="host" defaultValue="127.0.0.1" maxLength={255}/></label>
        <label>端口<input className="input-light" name="port" type="number" required min="1" max="65535" defaultValue="8080"/></label>
        <button className="btn-dark" disabled={busy}>确认登记</button>
      </div>
    </form>}
    {message && <p className={`notice ${message.error ? 'error':'ok'}`} role="status">{message.text}</p>}
    {list.error && <p className="notice error" role="alert">{list.error}</p>}
    {(busy || list.loading) && <p role="status">正在更新目录…</p>}
    {items?.length === 0 && <p className="notice">没有匹配的服务。</p>}
    {items?.map(server => <Entry key={server.name} {...{api,server,run,busy}} readOnly={list.value.configuration_read_only}/>)}
  </div>;
}
