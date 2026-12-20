import React, { useState, useEffect, useRef } from 'react';
import { useDatabases, useResource, databaseLabel } from './useResource.jsx';

function Comparison({ snapshots, databases }) {
  const loaded = databases.filter(db => snapshots[db.db_id]);
  if (loaded.length < 2) return <p className="notice">请依次选择至少两个数据源来加载结构快照。</p>;
  const names = new Set(loaded.flatMap(db => Object.keys(snapshots[db.db_id].tables)));
  return <div className="data-grid" role="region" tabIndex="0" aria-label="跨库结构对比">
    <table className="table-light">
      <thead><tr><th>表名</th>{loaded.map(db => <th key={db.db_id}>{databaseLabel(db)}</th>)}</tr></thead>
      <tbody>{[...names].sort().map(name => <tr key={name}>
        <th scope="row">{name}</th>
        {loaded.map(db => {
          const table = snapshots[db.db_id].tables[name];
          return <td key={db.db_id}>{table?.column_count != null ? table.column_count + ' 列' : '—'}</td>;
        })}
      </tr>)}</tbody>
    </table>
  </div>;
}

function Table({ table }) {
  const [open, setOpen] = useState(false);
  return <details className="manage-item" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer">
      <strong className="break-all">{table.name}</strong> <span className="muted">{table.column_count} 列
        {table.row_count_estimate != null && ' · 约 ' + table.row_count_estimate.toLocaleString('zh-CN') + ' 行'}
      </span>
      {table.comment && <span className="muted"> · {table.comment}</span>}
    </summary>
    {open && <div className="data-grid mt-3" tabIndex="0" role="region" aria-label={table.name + ' 字段'}>
      <table className="table-light">
        <thead><tr><th>字段</th><th>类型</th><th>约束与引用</th><th>说明</th></tr></thead>
        <tbody>{table.columns.map(c => <tr key={c.name}>
          <th scope="row">{c.name}</th><td>{c.type}</td>
          <td>{[c.is_primary_key && '主键', c.nullable === false && '非空',
            c.is_foreign_key && ('外键 ' + (c.references?.join('.') || ''))].filter(Boolean).join(' · ') || '—'}</td>
          <td>{c.is_pii && <span className="tag">{c.pii_type || '敏感字段'}</span>} {c.comment || '—'}</td>
        </tr>)}</tbody>
      </table>
    </div>}
  </details>;
}

function TableSearch({ api, snapshot, tenantWorkspace }) {
  const [input,setInput] = useState('');
  const [query,setQuery] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setQuery(input.trim()), 300);
    return () => clearTimeout(timer);
  }, [input]);
  const db = snapshot.db_id;
  const search = useResource(!tenantWorkspace && query && query === input.trim() ? query : null,
    async signal => {
      const data = await api.schemaSearch(db, query, signal);
      if (data?.db_id !== db || !Array.isArray(data.results)) throw new Error('检索响应异常。');
      return data;
    });
  const all = Object.values(snapshot.tables);
  const term = query.toLowerCase();
  const matches = item => [item.name, item.comment].some(s => s?.toLowerCase().includes(term));
  const names = search.value && new Set(search.value.results.map(row => row.table_name));
  const loading = input.trim() !== query || search.loading;
  const tables = loading ? [] : !query ? all : all.filter(table =>
    names ? names.has(table.name) : matches(table) || table.columns.some(matches));
  return <>
    <label className="qh-field">搜索当前数据源
      <input type="search" className="input-light" placeholder="搜索表名或列名…" value={input}
        onChange={e => setInput(e.target.value)} onKeyDown={e => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) setQuery(input.trim());
        }}/>
    </label>
    {search.error && <p className="notice warn">远程检索失败，已改用本机快照。<button onClick={search.retry}>重试</button></p>}
    {search.value?.truncated && <p className="notice warn">匹配结果已截断，请缩小搜索范围。</p>}
    {loading ? <p role="status">正在搜索…</p> : tables.length === 0
      ? <p className="notice">{query ? '未找到匹配的表或列' : '当前快照没有数据表'}</p>
      : tables.map(table => <Table key={table.name} table={table}/>)}
  </>;
}

export function SchemaPanel({ tenantWorkspace, api, maintenance }) {
  const sources = useDatabases(api);
  const [selected,select] = useState('');
  const [compare,setCompare] = useState(false);
  const [snapshots,setSnapshots] = useState({});
  const [refreshing,setRefreshing] = useState(false);
  const [message,setMessage] = useState(null);
  const operation = useRef();
  useEffect(() => () => operation.current?.abort(), []);
  const list = sources.value || [];
  const db = list.find(row => row.db_id === selected) || list[0];
  const id = db?.db_id;
  const schema = useResource(id, async signal => {
    const snapshot = await api.schema(id,signal);
    if (snapshot?.db_id !== id || !snapshot.tables) throw new Error('快照和所选数据源不一致。');
    if (!signal.aborted) setSnapshots(old => ({...old,[id]:snapshot}));
    return snapshot;
  });
  async function refresh() {
    if (!id || operation.current) return;
    const request = new AbortController();
    operation.current = request;
    setRefreshing(true); setMessage(null);
    setSnapshots(previous => {const next = {...previous}; delete next[id]; return next;});
    try {
      const result = await api.schemaRefresh(id,request.signal);
      if (result?.db_id !== id || result.status !== 'refreshed') throw new Error('服务未确认刷新结果。');
      if (result.rag_indexed !== true || result.warnings?.length) {
        setMessage({type:'warn', text:'结构已刷新，索引维护需要检查。' + (result.warnings || []).join('、')});
      } else setMessage({type:'ok',text:'结构与检索索引已刷新。'});
    } catch (error) {
      if (!request.signal.aborted) setMessage({type:'error',text:'刷新失败，重新读取已有快照。' + error.message});
    } finally {
      if (!request.signal.aborted) { setRefreshing(false); schema.retry(); }
      operation.current = null;
    }
  }
  const snapshot = schema.value;
  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>数据表结构</h2><p>展开表名查看全部字段。行数为快照估算值。</p></header>
    <div className="qh-row">
      <button className="btn-outline" onClick={() => {setMessage(null); sources.retry();}} disabled={sources.loading || refreshing}>刷新列表</button>
      <button className="btn-outline" aria-pressed={compare} onClick={() => setCompare(!compare)}>{compare ? '返回表结构' : '跨库对比'}</button>
      {!tenantWorkspace && !maintenance && <button className="btn-dark" disabled={!id || refreshing || schema.loading} onClick={refresh}>
        {refreshing ? '刷新中…' : '刷新结构'}</button>}
    </div>
    {sources.loading && <p role="status">正在读取数据源…</p>}
    {sources.error && <p role="alert" className="notice error">数据库信息不可用。{sources.error}</p>}
    {sources.value?.length === 0 && <p className="notice">暂无可用数据源。</p>}
    <div className="qh-row">{list.map(row => <button key={row.db_id} disabled={refreshing}
      className={row.db_id === id ? 'btn-dark' : 'btn-outline'} aria-pressed={row.db_id === id}
      onClick={() => { select(row.db_id); setMessage(null); }}>{databaseLabel(row)}</button>)}</div>
    {message && <p role="status" className={'notice ' + message.type}>{message.text}</p>}
    {schema.loading && <p role="status">正在读取快照…</p>}
    {schema.error && <p role="alert" className="notice error">{schema.error} <button onClick={schema.retry}>重试</button></p>}
    {compare ? <Comparison snapshots={snapshots} databases={list}/> : !refreshing && snapshot && <>
      <div className="qh-row"><strong>{snapshot.table_count} 张表 · {Object.values(snapshot.tables).reduce((n,t) => n+t.column_count,0)} 个字段</strong>
        <span className="muted break-all">{snapshot.database_name} · {id}</span></div>
      <TableSearch key={id} api={api} snapshot={snapshot} tenantWorkspace={tenantWorkspace}/>
    </>}
  </div>;
}
