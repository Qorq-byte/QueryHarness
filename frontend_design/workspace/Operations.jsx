import React, { useState } from 'react';
import { useResource } from './useResource.jsx';

function LoadState({ resource }) {
  if (resource.loading) return <p role="status" className="muted">正在加载…</p>;
  if (resource.error) return <div role="alert" className="notice error">{resource.error} <button onClick={resource.retry}>重试</button></div>;
  return null;
}

function Summary({ values }) {
  return <div className="summary-grid">{values.map(([key,value]) => <div className="manage-item" key={key}>
    <span className="muted">{key}</span><strong>{value ?? '未提供'}</strong>
  </div>)}</div>;
}

export function WorkflowPanel({ api, maintenance }) {
  const [revision,refresh] = useState(0);
  const [selection,select] = useState('');
  const [text,setText] = useState('');
  const [domain,setDomain] = useState('');
  const [simulation,setSimulation] = useState();
  const [busy,setBusy] = useState(false);
  const plans = useResource(revision, signal => api._fetch('/api/v1/workflows',{signal}).then(data => data.plans));
  const traces = useResource(revision, signal => api._fetch('/api/v1/workflows/traces?limit=20',{signal}).then(data => data.traces));
  const stats = useResource(revision, signal => api._fetch('/api/v1/workflows/stats',{signal}));
  const selected = plans.value?.find(item => item.id === (selection || 'request_query')) || plans.value?.[0];
  async function simulate(event) {
    event.preventDefault();
    if (maintenance || busy || !text.trim()) return;
    setBusy(true); setSimulation(null);
    try {
      const response = await api.workflowSimulate(text.trim(),domain.trim());
      if (response.status !== 'simulation' || !response.actual_query_plan) throw new Error('预览结果不完整。');
      setSimulation(response);
    } catch (error) {setSimulation({error:error.message});}
    finally {setBusy(false);}
  }
  return <div className="qh-stack panel-content">
    <header className="panel-header qh-row">
      <div className="flex-1"><h2>工作流</h2><p>查看固定计划和实际执行记录。自动选择只使用服务端允许的计划。</p></div>
      <button className="btn-outline" disabled={plans.loading || traces.loading || stats.loading} onClick={() => refresh(n => n+1)}>刷新</button>
    </header>
    <LoadState resource={stats}/>
    {stats.value && <Summary values={[
      ['当前进程保留的执行',stats.value.total_executions],
      ['成功率',stats.value.total_executions ? stats.value.success_rate + '%' : '暂无记录'],
      ['平均耗时',stats.value.total_executions ? stats.value.avg_duration_ms + ' ms' : '暂无记录'],
    ]}/>}
    <LoadState resource={plans}/>
    {plans.value && <div className="qh-stack">
      <div className="qh-row">
        {plans.value.map(plan => <button key={plan.id} className={'btn-outline' + (selected.id === plan.id ? ' active' : '')}
          aria-pressed={selected.id === plan.id} onClick={() => select(plan.id)}>{plan.name}</button>)}
      </div>
      {selected && <article className="manage-item">
        <div className="qh-row"><strong>{selected.id}</strong><span className={selected.query_executable ? 'tag ok' : 'tag warn'}>
          {selected.query_executable ? '允许请求' : '当前不可执行'}</span></div>
        <p className="muted">{selected.description}</p>
        {selected.blocker && <p className="notice warn">{selected.blocker}</p>}
        <ol className="qh-row">{selected.nodes.map((node,i) => <li className="tag" key={i}>{i+1} · {node.name}</li>)}</ol>
      </article>}
    </div>}
    <form onSubmit={simulate} className="manage-item">
      <h3>预览自动选择</h3>
      <div className="field-row">
        <label className="wide">问题<input className="input-light" value={text} maxLength={10000} disabled={busy}
          onChange={e => {setText(e.target.value); setSimulation(null);}} placeholder="仅预览计划，不执行查询"/></label>
        <label>领域标识<input className="input-light" value={domain} disabled={busy}
          onChange={e => {setDomain(e.target.value); setSimulation(null);}} placeholder="default"/></label>
        <button className="btn-outline" disabled={maintenance || busy || !text.trim()}>预览计划</button>
      </div>
      {simulation && (simulation.error ? <p role="alert" className="notice error">{simulation.error}</p>
        : <p className="notice">{simulation.actual_query_plan} · {simulation.estimated_nodes} 个节点 · {simulation.reason}</p>)}
    </form>
    <h3>最近执行记录</h3>
    <LoadState resource={traces}/>
    {traces.value?.length === 0 && <p className="notice">当前进程暂无执行记录。</p>}
    {traces.value?.map(trace => <details key={trace.id} className="answer-detail manage-item">
      <summary>{trace.time} · {trace.plan} · {({success:'成功',failed:'失败'})[trace.status] || trace.status || '未知'} · {trace.duration_ms ?? '—'} ms</summary>
      <p>{trace.nl_input}</p><p>节点 {trace.nodes_executed?.join(' → ') || '未记录'}</p>
      {trace.sql_generated && <pre className="qh-text">{trace.sql_generated}</pre>}
      {trace.error && <p className="notice error">{trace.error}</p>}
    </details>)}
  </div>;
}

const statuses = {pending_review:'待审批',approved:'已批准',rejected:'已拒绝'};
export function LearningPanel({ api, maintenance }) {
  const [revision,refresh] = useState(0);
  const [view,setView] = useState('pending_review');
  const [message,setMessage] = useState(null);
  const [busy,setBusy] = useState('');
  const stats = useResource(revision, signal => api._fetch('/api/v1/learning/stats',{signal}));
  const candidates = useResource(Object.hasOwn(statuses,view) ? view + revision : null,
    signal => api._fetch('/api/v1/learning/rule-candidates?status=' + view,{signal}).then(data => data.candidates));
  const feedback = useResource(view === 'recent' ? revision : null, signal =>
    api._fetch('/api/v1/feedback/recent?limit=20',{signal}).then(data => data.records));
  const trends = useResource(view === 'trends' ? revision : null, signal =>
    api._fetch('/api/v1/learning/quality?days=30',{signal}).then(data => data.trends));
  async function review(item,action) {
    if (busy || !confirm(action === 'approve' ? '确认批准？后续匹配查询将显示规则提示。' : '确认拒绝这条候选规则？')) return;
    setBusy(item.id); setMessage(null);
    try {
      const data = await api.learningReviewRule(item.id,action);
      if (data.status !== 'ok' || data.persisted !== true) throw new Error(data.message || '审核未持久化。');
      setMessage({text:action === 'approve' ? '已批准并保存规则。' : '已拒绝并保存审核结果。'});
      refresh(n=>n+1);
    } catch (error) {setMessage({error:true,text:error.message});}
    finally {setBusy('');}
  }
  return <div className="qh-stack panel-content">
    <header className="panel-header qh-row">
      <div className="flex-1"><h2>持续学习</h2><p>检查用户修正和规则候选。批准后向匹配的查询提供提示，保留原始 SQL。</p></div>
      <button className="btn-outline" disabled={!!busy || stats.loading} onClick={() => refresh(n=>n+1)}>刷新</button>
    </header>
    <LoadState resource={stats}/>
    {stats.value && <Summary values={[
      ['累计反馈',stats.value.total_feedback],['平均评分',stats.value.total_feedback ? Number(stats.value.avg_rating).toFixed(2) + ' / 5' : '暂无评分'],
      ['待审批',stats.value.pending_review_count],['已批准',stats.value.approved_rules_count],
    ]}/>}
    <div className="qh-row">{Object.entries({...statuses,recent:'最近反馈',trends:'评分趋势'}).map(([key,label]) =>
      <button key={key} disabled={!!busy} aria-pressed={view === key} className={'btn-outline' + (key === view ? ' active' : '')}
        onClick={() => {setView(key); setMessage(null);}}>{label}</button>)}</div>
    {message && <p className={message.error ? 'notice error' : 'notice ok'} role="status">{message.text}</p>}
    {[candidates,feedback,trends].map((resource,i) => <LoadState resource={resource} key={i}/>)}
    {candidates.value?.length === 0 && <p className="notice">暂无{statuses[view]}的规则候选。</p>}
    {candidates.value?.map(item => <article className="manage-item" key={item.id}>
      <div className="qh-row"><strong>{item.suggested_rule_name || item.id}</strong>
        <span className="tag">{item.domain || '未指定领域'}</span><span className="tag">{item.source_count} 条依据</span>
      </div>
      <p>{item.description}</p><p className="muted">匹配模式 {item.pattern}</p>
      {item.sql_template && <pre className="qh-text">{item.sql_template}</pre>}
      {!!item.supporting_query_ids?.length && <p className="muted">关联查询 {item.supporting_query_ids.join('、')}</p>}
      {!maintenance && view === 'pending_review' && <div className="qh-row">
        <button className="btn-dark" disabled={!!busy} onClick={() => review(item,'approve')}>批准</button>
        <button className="btn-outline" disabled={!!busy} onClick={() => review(item,'reject')}>拒绝</button>
      </div>}
    </article>)}
    {feedback.value?.length === 0 && <p className="notice">暂无反馈。</p>}
    {feedback.value?.map((item,i) => <article key={item.id || i} className="manage-item">
      <strong>{item.nl_input || item.query_id} · 评分 {item.rating}</strong>
      <p className="muted">{item.domain} · {item.query_id}</p>
      <pre className="qh-text">{item.sql_generated}</pre>
      {item.sql_final && <><span>用户修正</span><pre className="qh-text">{item.sql_final}</pre></>}
    </article>)}
    {trends.value && <>
      <p className="muted">最近 30 天 · 评分按满分归一化，不代表 SQL 准确率。</p>
      {trends.value.some(item => item.feedback_count > 0)
        ? <div className="data-grid"><table className="table-light"><thead><tr><th>日期</th><th>反馈数</th><th>归一化评分</th></tr></thead>
          <tbody>{trends.value.filter(item => item.feedback_count > 0).map(item =>
            <tr key={item.date}><td>{item.date}</td><td>{item.feedback_count}</td><td>{Number.isFinite(Number(item.accuracy)) ? (Number(item.accuracy)*100).toFixed(1)+'%' : '未提供'}</td></tr>)}</tbody>
        </table></div> : <p className="notice">暂无评分记录。</p>}
    </>}
  </div>;
}
