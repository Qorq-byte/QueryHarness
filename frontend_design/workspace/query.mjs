export const stageLabels = {
  parse:'理解输入', retrieve:'检索与关联', generate:'SQL 生成', validate:'SQL 校验', execute:'SQL 执行',
  review:'候选复核', reflect:'执行反思', respond:'组织答复', resolve:'指标解析', format:'格式化',
  explain:'结构分析', translate:'方言翻译',
};
const stageStates = { started:'进行中', completed:'已完成', failed:'失败', skipped:'跳过' };
export function progressEvent(previous, event, data) {
  if (event === 'workflow_start') return { ...previous, stages:data.stages || [], plan:data.plan_id };
  if (event === 'sql') return { ...previous, preview:data.primary_sql || '' };
  if (event === 'error') return { ...previous, error:data.message || '工作流失败' };
  if (event !== 'stage') return previous;
  const changed = previous.db !== data.db_id;
  const states = changed ? {} : previous.states;
  const status = data.skipped ? 'skipped' : data.status;
  const stages = previous.stages?.includes(data.stage) ? previous.stages : [...(previous.stages || []), data.stage];
  return { ...previous, db:data.db_id, preview:changed ? '' : previous.preview, stages,
    states:{ ...states, [data.stage]:stageStates[status] || status } };
}

export function queryBody({ text, domain, sessionId, database, dialect, ddl, notes, model, plan, execute, candidates }) {
  const auto = plan === 'auto';
  if ((plan === 'reflection' || plan === 'candidate_review') && !database) {
    throw new Error('此工作流需要选定一个数据源');
  }
  if (plan === 'reflection' && !execute) throw new Error('反思工作流需要开启只读执行');
  return {
    nl_text:text.trim(), session_id:sessionId || undefined, domain, database, dialect,
    schema_ddl:ddl, schema_notes:notes, num_candidates:plan === 'candidate_review' ? 1 : candidates,
    plan_id:auto ? 'request_query' : plan, auto_plan:auto, execute:plan === 'explore' ? false : execute,
    model:model || undefined,
  };
}

// Only the final message may supply SQL, warnings and execution results. Stage events are previews.
export function completeResponse(data) {
  if (!['completed','failed'].includes(data?.status) || !data.query_id) {
    throw new Error('未收到有效的最终查询结果');
  }
  if (data.status === 'completed' && !data.primary_sql && !data.candidates?.length &&
      !data.plan_output?.response && !data.plan_output?.search) {
    throw new Error('查询结束，但未收到 SQL 或检索结果');
  }
  return data;
}

export function candidateGroups(response) {
  const candidates = response.candidates?.length ? response.candidates : response.primary_sql
    ? [{ id:'primary', sql_text:response.primary_sql, execution:response.execution, validation:response.validation }]
    : [];
  const groups = new Map();
  for (const [index, item] of candidates.entries()) {
    const key = item.db_id || item.database_name || '';
    const list = groups.get(key) || [];
    const candidate = index === 0 && item.sql_text === response.primary_sql ? {
      ...item, execution:item.execution ?? response.execution, validation:item.validation ?? response.validation,
    } : item;
    list.push(candidate);
    groups.set(key, list);
  }
  return Array.from(groups.values());
}

export function feedbackBody(turn, sql, rating, finalSql) {
  if (!turn.data.query_id || !sql) throw new Error('缺少查询标识或原始 SQL');
  if (rating === 3 && (!finalSql?.trim() || sql.trim() === finalSql.trim())) {
    throw new Error('请修改 SQL 后再提交');
  }
  return { query_id:turn.data.query_id, session_id:turn.data.session_id || '',
    nl_input:turn.text, sql_generated:sql, sql_final:finalSql?.trim() || '', rating, domain:turn.domain || '' };
}

export function feedbackReceipt(data) {
  if (data?.status !== 'recorded' || typeof data.persisted !== 'boolean' || typeof data.learning !== 'boolean') {
    throw new Error('服务未确认反馈状态，请检查后重试');
  }
  return {
    ok:data.persisted && data.learning,
    message:(data.persisted ? '已写入 MySQL' : '仅进程内保留') + ' · ' +
      (data.learning ? '已进入学习队列' : '学习队列不可用'),
  };
}

function historyExecution(value) {
  if (!value) return null;
  return { row_count:value.row_count ?? value.rows?.length, elapsed:value.elapsed,
    truncated:value.truncated, summaryOnly:true };
}

// Never write result rows, pasted DDL, prompts used internally by models or credentials to storage.
function historyTurn(turn) {
  const { data, text, domain, database, agent } = turn;
  return { text, domain, database, agent, data:{
    status:data.status, query_id:data.query_id, session_id:data.session_id, plan_id:data.plan_id,
    primary_sql:data.primary_sql, warnings:data.warnings, errors:data.errors, linked_tables:data.linked_tables,
    execution:historyExecution(data.execution),
    candidates:data.candidates?.map(item => ({ id:item.id, sql_text:item.sql_text, dialect:item.dialect,
      db_id:item.db_id, database_name:item.database_name, execution:historyExecution(item.execution) })),
    plan_output:{ search:{ references:data.plan_output?.search?.references } },
    summaryOnly:true,
  } };
}

export function historyEntry(id, turns, sessionId) {
  const recent = turns.filter(turn => turn.data?.query_id).slice(-10);
  const last = recent.at(-1);
  if (!last) return null;
  return { id, sessionId, queryText:last.text, domain:last.domain, time:new Date().toLocaleString('zh-CN'),
    turns:recent.map(historyTurn) };
}

export function remember(entries, entry) {
  const remaining = entries.filter(item => item.id !== entry.id);
  const next = [entry, ...remaining].slice(0, 50);
  while (next.length > 1 && JSON.stringify(next).length > 900000) next.pop();
  if (JSON.stringify(next).length > 900000) throw new Error('本次查询过长，未保存到浏览器历史');
  return next;
}

export function loadEntries(storage, key) {
  const entries = JSON.parse(storage.getItem(key) || '[]');
  if (!Array.isArray(entries)) throw new Error('无法读取本地历史');
  return entries.filter(item => item && typeof item.id === 'string' && typeof item.queryText === 'string' &&
    Array.isArray(item.turns) && item.turns.every(turn => typeof turn?.text === 'string' && turn.data?.query_id));
}

// Read the preceding format without migrating, mutating or re-saving its stored result rows.
export function legacyEntries(storage, key) {
  const old = JSON.parse(storage.getItem(key) || '[]');
  if (!Array.isArray(old)) return [];
  return old.filter(item => item && typeof item.queryText === 'string' && Array.isArray(item.messages))
    .map(item => {
      const turns = item.messages.filter(msg => msg?.kind === 'result').map(msg => historyTurn({
        text:msg.text || item.queryText, domain:msg.detectedDomain || item.domain,
        data:{ status:msg.errors?.length ? 'failed' : 'completed', query_id:msg.queryId, session_id:item.sessionId,
          primary_sql:msg.primarySql, candidates:msg.candidates, execution:msg.execution,
          warnings:msg.warnings, errors:msg.errors },
      }));
      return { legacy:true, id:item.id, time:item.time, queryText:item.queryText, sessionId:item.sessionId, turns };
    });
}
