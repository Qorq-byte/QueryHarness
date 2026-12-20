import React, { useEffect, useRef, useState } from 'react';
import { useResource, useDatabases, databaseLabel } from './useResource.jsx';
import { QueryAnswer } from './QueryAnswer.jsx';
import { completeResponse } from './query.mjs';

function MetricBuilder({ api, catalog, onSendToWorkbench }) {
  const [name,setName] = useState(catalog.metrics[0]?.name || '');
  const [dimensions,setDimensions] = useState([]);
  const [filters,setFilters] = useState({});
  const [grain,setGrain] = useState('');
  const [turn,setTurn] = useState();
  const [execute,setExecute] = useState(false);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const request = useRef();
  const metric = catalog.metrics.find(item => item.name === name);
  useEffect(() => () => request.current?.abort(), []);
  function clear() { setTurn(null); setError(''); }
  function select(next) {
    setName(next); setDimensions([]); setFilters({}); setGrain(''); clear();
  }
  async function run(event) {
    event.preventDefault();
    if (!metric || request.current) return;
    clear();
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    const text = [name,...dimensions,grain,...Object.entries(filters).map(([k,v]) => k+'='+v)].filter(Boolean).join(' · ');
    const { database,domain } = catalog;
    try {
      const data = await api.query({ plan_id:'metric_query', nl_text:text, domain, database,
        num_candidates:1, execute, metrics:[name], metric_catalog_version:catalog.version,
        metric_dimensions:dimensions, metric_grain:grain, metric_filters:filters }, controller.signal);
      if (!controller.signal.aborted) setTurn({ text,database,domain,data:completeResponse(data) });
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message);
    } finally {
      if (controller === request.current) { request.current = null; setBusy(false); }
    }
  }
  if (!metric) return <p className="notice">该绑定中没有可用指标。</p>;
  return <div className="qh-stack">
    <form onSubmit={run} className="manage-item">
      <fieldset disabled={busy} className="qh-stack" onChange={clear}>
        <div className="field-row">
          <label className="wide">指标<select className="input-light" value={name} onChange={event => select(event.target.value)}>
            {catalog.metrics.map(item => <option key={item.name}>{item.name}</option>)}
          </select></label>
          {!!metric.grains?.length && <label>时间粒度<select className="input-light" value={grain} onChange={event => setGrain(event.target.value)}>
            <option value="">不分组</option>
            {metric.grains.map(unit => <option key={unit} value={unit}>{{day:'按天',week:'按周',month:'按月'}[unit]}</option>)}
          </select></label>}
        </div>
        <p className="muted">来源 {metric.table} · {metric.aggregation}({metric.column || '*'}) {metric.date_column && ' · 日期字段 ' + metric.date_column}</p>
        {!!metric.dimensions?.length && <div className="qh-stack">
          <strong>分组与等值筛选</strong>
          {metric.dimensions.map(dim => <div key={dim} className="qh-row metric-filter">
            <label><input type="checkbox" checked={dimensions.includes(dim)} onChange={event =>
              setDimensions(event.target.checked ? [...dimensions,dim] : dimensions.filter(d => d !== dim))}/> 按 {dim} 分组</label>
            <input className="input-light" maxLength={1024} aria-label={dim + ' 等值筛选'} value={filters[dim] || ''}
              placeholder="输入等值条件，留空不限" onChange={event => {
                const next = { ...filters };
                if (event.target.value) next[dim] = event.target.value;
                else delete next[dim];
                setFilters(next);
              }}/>
          </div>)}
        </div>}
        <div className="qh-row">
          <label><input type="checkbox" checked={execute} onChange={event => setExecute(event.target.checked)}/> 只读执行</label>
          <span className="flex-1"/><button className="btn-dark">{busy ? '查询中…' : execute ? '执行指标查询' : '生成指标 SQL'}</button>
        </div>
      </fieldset>
      {busy && <button type="button" className="btn-outline" onClick={() => {
        request.current?.abort(); request.current = null; setBusy(false); setError('已取消本次等待。');
      }}>取消查询</button>}
    </form>
    {error && <p className="notice error" role="alert">{error}</p>}
    {turn && <QueryAnswer key={turn.data.query_id} {...{api,turn,onSendToWorkbench}} allowFeedback={false}/>}
  </div>;
}

export function MetricsPanel({api,onSendToWorkbench}) {
  const databases = useDatabases(api);
  const domains = useResource('domains', signal => api.domains(signal).then(data => data.domains));
  const [domain,setDomain] = useState('');
  const [database,setDatabase] = useState('');
  const catalog = useResource(domain && database ? JSON.stringify([domain,database]) : null, async signal => {
    const data = await api._fetch('/api/v1/metrics?' + new URLSearchParams({domain,database}),{signal});
    if (data.domain !== domain || data.database !== database || !Array.isArray(data.metrics) || !data.version)
      throw new Error('指标目录与当前范围不符，请刷新。');
    return data;
  });
  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>指标查询</h2><p>选择领域和数据源，使用当前租户绑定的指标目录。目录由管理员维护，查询时校验版本和表结构。</p></header>
    <div className="field-row">
      <label>领域<select className="input-light" value={domain} onChange={event => setDomain(event.target.value)}>
        <option value="">请选择领域</option>
        {domains.value?.map(item => <option key={item.name} value={item.name}>{item.label?.zh || item.label?.en || (typeof item.label === "string" ? item.label : item.name)} · {item.name}</option>)}
      </select></label>
      <label>数据源<select className="input-light" value={database} onChange={event => setDatabase(event.target.value)}>
        <option value="">请选择数据源</option>
        {databases.value?.map(item => <option key={item.db_id} value={item.db_id}>{databaseLabel(item)}</option>)}
      </select></label>
      <button className="btn-outline" disabled={!database || !domain || catalog.loading} onClick={catalog.retry}>刷新目录</button>
    </div>
    {databases.value?.length === 0 && <p className="notice">暂无已连接的数据源。</p>}
    {domains.value?.length === 0 && <p className="notice">暂无可用领域。</p>}
    {[databases,domains,catalog].map((resource,i) => resource.error &&
      <p key={i} className="notice warn" role="alert">{resource.error} <button onClick={resource.retry}>重试</button></p>)}
    {catalog.loading && <p role="status">正在读取指标目录…</p>}
    {catalog.value && <>
      <p className="muted">版本 {catalog.value.version} · {catalog.value.metrics.length} 个指标</p>
      <MetricBuilder {...{api,catalog:catalog.value,onSendToWorkbench}}/>
    </>}
  </div>;
}
