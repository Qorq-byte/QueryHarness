import React, { useEffect, useRef } from 'react';
import { useDatabases, useResource, databaseLabel, dialects } from './useResource.jsx';
import { stageLabels } from './query.mjs';

export const defaultOptions = { database:'', domain:'', dialect:'ansi', ddl:'', notes:'',
  agent:'', model:'', plan:'request_query', execute:true, candidates:3 };

export function useSources(api, active, tenant) {
  const key = active ? 'active' : null;
  const databases = useDatabases(api, key);
  const agents = useResource(key, async signal => (await api.listSubagents(signal)).subagents.filter(item =>
    item.status === 'active' && item.capabilities?.includes('nl_query') && item.database_ids?.length));
  const domains = useResource(key, async signal => (await api.domains(signal)).domains);
  const models = useResource(key, async signal =>
    (await api._fetch('/api/v1/settings/available-models', { signal })).models.filter(model => model.available));
  const plans = useResource(tenant ? null : key, async signal =>
    (await api._fetch('/api/v1/workflows',{ signal })).plans.filter(plan =>
      plan.id !== 'request_query' && plan.id !== 'metric_query' && plan.query_executable));
  const readiness = useResource(tenant ? null : key, async signal => {
    try { return await api._fetch('/health/ready', { signal }); }
    catch (error) {
      if (error.status === 503 && error.body?.status === 'not_ready') return error.body;
      throw error;
    }
  });
  return { databases, agents, domains, models, plans, readiness };
}

export function Readiness({ sources, tenant }) {
  const { databases, models, readiness } = sources;
  const value = readiness.value;
  const status = tenant ? models.value?.length ? '有可选模型' : '未配置可用模型'
    : value?.status === 'ready' ? '服务就绪' : value?.components?.llm === false
      ? '测试模式 · 未启用真实模型' : value?.connected_database_count === 0 ? '未连接数据源' : '服务未完全就绪';
  const error = databases.error || models.error || readiness.error;
  const loading = databases.loading || models.loading || readiness.loading;
  return <span className={`connection-state ${!loading && !error && value?.status === 'ready' ? 'ready' : ''}`}>
    <span aria-hidden="true"/>{error ? '连接状态未知' : loading ? '正在检查连接…' : status}
  </span>;
}

function ResourceIssue({ source, title }) {
  return source.error && <p role="alert" className="notice warn">{title}加载失败 · {source.error}
    <button className="subtle-action" onClick={source.retry}>重试</button>
  </p>;
}

export function ScopeSelect({ sources, options, set, disabled, agent }) {
  const { databases } = sources;
  return <label className="query-select">
    <svg viewBox="0 0 24 24" height="17" width="17" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0"/>
    </svg>
    <select aria-label="查询数据源" value={options.database} disabled={disabled || databases.loading}
      onChange={event => set({database:event.target.value})}>
      <option value="">{agent ? '自动选择绑定的数据源' : databases.loading ? '正在加载…' :
        databases.error ? '数据源不可用' : databases.value?.length ? `全部数据库 (${databases.value.length})` : '未连接数据库'}</option>
      {agent ? agent.database_ids.map(id => <option key={id} value={id}>{id}</option>) :
        databases.value?.map(db => <option key={db.db_id} value={db.db_id}>{databaseLabel(db)}</option>)}
    </select>
  </label>;
}

export function QueryOptions({ sources, tenant, options, set, agent, onClose }) {
  const dialog = useRef();
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);
  const { agents, models, domains, plans } = sources;
  const field = name => ({ value:options[name], onChange:event => set({ [name]:event.target.value }) });
  return <dialog className="qh-dialog" aria-labelledby="query-options-title" ref={dialog} onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) dialog.current.close(); }}>
    <div className="qh-stack">
      <div className="qh-row">
        <h2 id="query-options-title">查询选项</h2><span className="flex-1"/>
        <button className="icon-btn" aria-label="关闭查询选项" onClick={() => dialog.current.close()}>✕</button>
      </div>
      <ResourceIssue source={agents} title="子 Agent"/>
      <label className="qh-field">查询方式
        <select value={options.agent} className="input-light" onChange={event => set({agent:event.target.value,database:''})}>
          <option value="">通用查询</option>
          {agents.value?.map(item => <option key={item.name} value={item.name}>{item.label?.zh || item.label?.en || (typeof item.label === "string" ? item.label : item.name)}</option>)}
        </select>
      </label>
      {agent ? <p className="notice">{agent.label || agent.name} · 限于已绑定的数据源与领域，{agent.enable_execution ? '允许只读执行' : '仅生成 SQL'}。</p> : <>
        <ResourceIssue source={domains} title="领域"/>
        <ResourceIssue source={plans} title="工作流"/>
        <ResourceIssue source={models} title="模型"/>
        <div className="field-row">
          <label>领域
            <select className="input-light" {...field('domain')}>
              <option value="">自动识别</option>
              {domains.value?.map(item => <option key={item.name} value={item.name}>{item.label?.zh || item.label?.en || (typeof item.label === "string" ? item.label : item.name)} · {item.name}</option>)}
            </select>
          </label>
          <label>模型
            <select className="input-light" {...field('model')}>
              <option value="">{tenant ? '跟随租户设置' : '跟随系统设置'}</option>
              {models.value?.map(model => <option key={model.provider + '/' + model.model} value={model.model}>
                {model.model} ({model.provider})</option>)}
            </select>
          </label>
        </div>
        <div className="field-row">
          <label>工作流
            <select className="input-light" value={options.plan} onChange={event => {
              const plan = event.target.value;
              set({ plan, execute:plan === 'reflection' || (plan !== 'explore' && options.execute) });
            }}>
              <option value="request_query">标准查询</option>
              <option value="auto">按请求能力自动选择</option>
              {plans.value?.map(plan => <option key={plan.id} value={plan.id}>{plan.name}</option>)}
            </select>
          </label>
          <label>期望候选数
            <select className="input-light" disabled={['candidate_review','explore'].includes(options.plan)}
              value={options.plan === 'candidate_review' ? 1 : options.candidates} onChange={event => set({candidates:Number(event.target.value)})}>
              {[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}
            </select>
          </label>
        </div>
        {['reflection','candidate_review'].includes(options.plan) &&
          <p className="notice">请在主界面选择一个数据源。{options.plan === 'reflection' ? '此工作流需要执行反馈。' : '仅生成一个候选。'}</p>}
        <details className="answer-detail" open={!!(options.ddl || options.notes)}>
          <summary>补充表结构与业务口径</summary>
          <div className="qh-stack">
            <label className="qh-field">未连接数据库时使用的方言
              <select className="input-light" aria-label="SQL 方言" {...field('dialect')}>
                {dialects.map(name => <option key={name}>{name}</option>)}
              </select>
            </label>
            <label className="qh-field">建表语句，仅解析结构
              <textarea className="input-light font-mono" rows="4" aria-label="用户 Schema DDL" maxLength={50000} {...field('ddl')} placeholder="CREATE TABLE orders (...)"/>
            </label>
            <label className="qh-field">表字段说明与业务口径
              <textarea className="input-light" rows="3" aria-label="表字段说明" maxLength={10000} {...field('notes')} placeholder="字段含义、关联条件、时区和统计口径"/>
            </label>
          </div>
        </details>
      </>}
      <div className="qh-row">
        <button className="btn-outline" onClick={() => set(defaultOptions)}>恢复默认</button>
        <span className="flex-1"/><button className="btn-dark" onClick={() => dialog.current.close()}>完成</button>
      </div>
    </div>
  </dialog>;
}

export function QueryProgress({ progress, cancel }) {
  return <div className="qh-stack">
    <div className="qh-row">
      <strong>{progress.db || '正在处理'}</strong>
      {progress.plan && <span className="tag">{progress.plan}</span>}<span className="flex-1"/>
      <button className="btn-outline" onClick={cancel}>取消查询</button>
    </div>
    <ol aria-live="polite" className="qh-row">
      {progress.stages?.map(stage => {
        const status = progress.states?.[stage] || '等待';
        return <li key={stage} className={`tag ${status === '失败' ? 'error' : status === '已完成' ? 'ok' : ''}`}>
          {stageLabels[stage] || stage} · {status}
        </li>;
      })}
    </ol>
    {progress.preview && <pre className="qh-text">{progress.preview}</pre>}
    {progress.error && <p role="alert" className="notice error">{progress.error}</p>}
  </div>;
}

export function SourceErrors({ sources }) {
  return <>
    <ResourceIssue source={sources.databases} title="数据源"/>
    <ResourceIssue source={sources.readiness} title="服务状态"/>
  </>;
}
