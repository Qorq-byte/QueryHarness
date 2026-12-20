import React, { useEffect, useRef, useState } from 'react';
import { candidateGroups, feedbackBody, feedbackReceipt } from './query.mjs';
import { ResultTable, SqlCard } from './Results.jsx';

function Feedback({ api, turn, sql }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(sql);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [receipt, setReceipt] = useState();
  const request = useRef();
  useEffect(() => () => request.current?.abort(), []);
  async function submit(rating) {
    if (request.current || receipt) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError('');
    try {
      const response = await api.feedback(feedbackBody(turn, sql, rating, rating === 3 ? draft : ''), controller.signal);
      if (!controller.signal.aborted) setReceipt(feedbackReceipt(response));
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message);
    } finally {
      if (!controller.signal.aborted) { request.current = null; setBusy(false); }
    }
  }
  if (receipt) return <p role="status" className={`notice ${receipt.ok ? 'ok' : 'warn'}`}>反馈{receipt.message}</p>;
  return <div className="feedback">
    {editing ? <div className="qh-stack">
      <label className="qh-field">修正 SQL，仅作为反馈提交
        <textarea autoFocus className="input-light font-mono" rows="4" value={draft} maxLength={50000}
          onChange={event => setDraft(event.target.value)} disabled={busy}/>
      </label>
      <div className="qh-row"><button className="btn-dark" disabled={busy || !draft.trim() || draft.trim() === sql.trim()}
          onClick={() => submit(3)}>提交修正</button>
        <button className="btn-outline" disabled={busy} onClick={() => { setEditing(false); setError(''); }}>取消编辑</button>
      </div>
    </div> : <div className="qh-row">
      <span className="muted">这条 SQL 有帮助吗？</span>
      <button disabled={busy} className="subtle-action" onClick={() => submit(4)}>有帮助</button>
      <button disabled={busy} className="subtle-action" onClick={() => submit(2)}>无帮助</button>
      <button disabled={busy} className="subtle-action" onClick={() => setEditing(true)}>编辑并反馈</button>
    </div>}
    {busy && <span role="status">正在提交…</span>}
    {error && <p className="notice error" role="alert">反馈未确认 · {error}</p>}
  </div>;
}

function Evidence({ evidence, validation }) {
  const labels = { passed:'已通过',failed:'未通过',unverified:'未验证' };
  const sources = { live_schema:'实时数据库结构',cached_schema:'缓存结构',user_schema:'用户提供的结构或说明',inferred:'需求推断' };
  if (!evidence?.checks?.length && !validation) return null;
  return <details className="answer-detail">
    <summary>SQL 检查依据{evidence?.source && ' · ' + (sources[evidence.source] || evidence.source)}</summary>
    <div className="qh-stack" aria-label="SQL 检查依据">
      {evidence?.schema_time && <p>结构采集时间 {evidence.schema_time}</p>}
      {evidence?.checks?.map(check => <div key={check.name}>
        <strong className={check.status === 'passed' ? 'text-emerald-700' : 'text-amber-700'}>{check.name} · {labels[check.status] || '未验证'}</strong>
        <p>{check.detail}</p>
      </div>)}
      {evidence?.assumptions?.length > 0 && <div><strong>需要确认的假设</strong>{evidence.assumptions.map((item,i) => <p key={i}>{item}</p>)}</div>}
      {validation?.errors?.map((item,i) => <p key={i} className="notice error">{typeof item === 'string' ? item : item.message || JSON.stringify(item)}</p>)}
      {evidence?.score_policy && <p>{evidence.score_policy}</p>}
    </div>
  </details>;
}

function Candidate({ api, turn, candidate, onSendToWorkbench, allowFeedback }) {
  const { sql_text:sql, dialect, db_id, execution, evidence, validation } = candidate;
  const summary = execution?.summaryOnly;
  const target = db_id || turn.database;
  const validationOk = validation?.is_valid ?? validation?.valid ?? validation?.passed;
  return <div className="qh-stack candidate">
    <div className="qh-row">
      {(candidate.database_name || target) && <span className="tag">{candidate.database_name || target}</span>}
      {typeof validationOk === 'boolean' && <span className={`tag ${validationOk ? 'ok' : 'error'}`}>
        {validationOk ? '校验通过' : '校验未通过'}</span>}
      {!execution && <span className="tag">未执行</span>}
      {execution?.elapsed && <span className="tag">{execution.elapsed}</span>}
    </div>
    <SqlCard sql={sql} dialect={dialect} onSendToWorkbench={onSendToWorkbench
      ? () => onSendToWorkbench(sql, dialect, target || '') : undefined}/>
    {evidence?.clarifications?.length > 0 && <div className="notice warn">
      <strong>请补充关键信息</strong>{evidence.clarifications.map((value,i) => <p key={i}>{value}</p>)}
    </div>}
    <Evidence evidence={evidence} validation={validation}/>
    {execution && (summary
      ? <p className="notice">本机仅保存结果摘要，重新执行可查看当前数据。</p>
      : <ResultTable rows={execution.rows} columns={execution.columns} rowCount={execution.row_count} truncated={execution.truncated}/>)}
    {allowFeedback && !turn.data.summaryOnly && sql && <Feedback api={api} turn={turn} sql={sql}/>}
  </div>;
}

function PlanOutput({ data }) {
  const output = data.plan_output;
  if (!output || data.summaryOnly) return null;
  const { response, response_source, search } = output;
  const referenceTypes = { document:'文档',schema:'数据表',metric:'指标' };
  const responseSources = { template:'模板答复',model:'模型答复',search:'检索概览' };
  const details = ['reflection','candidate_review','fix_hints'].filter(key => output[key] != null);
  return <>
    {response && <div className="response-text">
      <strong>{responseSources[response_source] || '工作流答复'}</strong>
      <p>{typeof response === 'string' ? response : JSON.stringify(response)}</p>
    </div>}
    {search && <div className="reference-list">
      <strong>检索依据 · {search.total_hits ?? search.references?.length ?? 0} 条命中</strong>
      {search.references?.map((item,i) => <p key={i}>
        <span className="tag">{item.type === 'metric' && item.id?.startsWith('glossary.') ? '术语' :
            item.type === 'metric' && item.id?.startsWith('rule.') ? '规则' : referenceTypes[item.type] || item.type}</span>
        {item.title || item.id}{item.title && item.id && <small>{item.id}</small>}
        {item.domain && <small>领域 {item.domain}</small>}
      </p>)}
      {search.errors?.map((message,i) => <p key={i} className="notice warn">{message}</p>)}
    </div>}
    {details.length > 0 && <details className="answer-detail"><summary>查看复核与修订记录</summary>
      <pre className="qh-text">{JSON.stringify(Object.fromEntries(details.map(key => [key,output[key]])),null,2)}</pre>
    </details>}
  </>;
}

export function QueryAnswer({ turn, api, onSendToWorkbench, allowFeedback }) {
  const msg = turn.data;
  const groups = candidateGroups(msg);
  const execution = msg.execution;
  const success = msg.status === 'completed';
  const count = execution?.row_count ?? execution?.rows?.length;
  const title = !success ? '查询失败' : execution && Number.isInteger(count)
    ? `查询执行完成 · ${count} 行` : msg.primary_sql ? 'SQL 已生成 · 未执行' : '检索完成';
  return <div className="qh-stack query-answer">
    <div className="qh-row">
      <strong role="status" className={success ? 'text-emerald-700' : 'text-red-600'}>{title}</strong>
      {msg.warnings?.some(w => w.startsWith('MOCK LLM:')) && <span className="tag warn">测试模型（MOCK）</span>}
      {turn.agent && <span className="tag">{turn.agent}</span>}
      {turn.domain && <span className="tag">{turn.domain}</span>}
      {msg.summaryOnly && <span className="tag">历史摘要</span>}
    </div>
    {msg.errors?.map((text,i) => <p className="notice error" role="alert" key={i}>{text}</p>)}
    <PlanOutput data={msg}/>
    {groups.map((group,index) => <section key={index} className="qh-stack" aria-label={`数据源结果 ${index + 1}`}>
      <Candidate {...{api,turn,onSendToWorkbench,allowFeedback}} candidate={group[0]}/>
      {group.length > 1 && <details className="answer-detail">
        <summary>其他候选 SQL · {group.length - 1} 条</summary>
        {group.slice(1).map((candidate,i) => <Candidate key={i} {...{api,turn,onSendToWorkbench,allowFeedback,candidate}}/>)}
      </details>}
    </section>)}
    {msg.warnings?.length > 0 && <details className="answer-detail warnings" open={!success}>
      <summary>查询提示 · {msg.warnings.length} 条</summary>
      {msg.warnings.map((message,i) => <p key={i}>{message}</p>)}
    </details>}
    <details className="answer-detail"><summary>查看工作流详情{msg.plan_id && ' · ' + msg.plan_id}</summary>
      <p>查询 ID {msg.query_id}</p>
      {msg.session_id && <p>会话 ID {msg.session_id}</p>}
      {msg.source_note && <p>{msg.source_note}</p>}
      {msg.linked_tables?.length > 0 && <p>关联表 {msg.linked_tables.join('、')}</p>}
      {msg.llm_calls != null && <p>模型调用 {msg.llm_calls} 次</p>}
      {msg.plan_selection?.reason && <p>选择依据 {msg.plan_selection.reason}</p>}
      {msg.applied_rules?.length > 0 && <div><strong>已应用规则</strong>
        <pre className="qh-text">{JSON.stringify(msg.applied_rules,null,2)}</pre></div>}
    </details>
  </div>;
}
