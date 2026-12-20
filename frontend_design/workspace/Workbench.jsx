import React, { useState, useRef, useEffect } from 'react';
import { useDatabases, databaseLabel, dialects } from './useResource.jsx';
import { CopyBtn, ResultTable, SqlCard } from './Results.jsx';

const actions = {
  sqlFormat: ['格式化','formatted'], sqlValidate: ['校验','valid'],
  sqlExplain: ['结构分析','analyzed'], sqlTranslate: ['翻译','translated'],
  execute: ['执行','success'],
};

function Output({ result, onApply, db }) {
  if (result.error) return <p role="alert" className="notice error">{result.error}</p>;
  if (result.cancelled) return <p role="status" className="notice">已停止等待，数据库可能仍在处理先前请求。</p>;
  const { data, action } = result;
  if (!data) return <p className="notice">编辑 SQL 后可先校验语法和只读策略。按 Ctrl / ⌘ + Enter 在选定的数据源执行。</p>;
  return <section aria-label="SQL 工具结果" className="qh-stack" aria-live="polite">
    {action === 'execute' && <>
      <strong className="break-all" title={data.database}>执行完成 · {db?.db_id === data.database && db.alias || data.database} · {data.dialect}{data.elapsed ? ' · ' + data.elapsed : ''}</strong>
      <ResultTable rows={data.rows} columns={data.columns} truncated={data.truncated} rowCount={data.row_count}/>
    </>}
    {action === 'sqlValidate' && <>
      <p className={`notice ${data.status === 'valid' && data.read_only === true ? 'ok' : 'warn'}`}>
        语法{data.syntax_ok === true ? '通过' : '未通过'} · 只读策略{data.read_only === true ? '通过' : data.read_only === false ? '未通过' : '未确认'}
      </p>
      {data.errors?.map((text,i) => <p key={i} className="notice error">{text}</p>)}
    </>}
    {action === 'sqlExplain' && <><strong>静态结构分析</strong><pre className="qh-text">{data.plan_text}</pre></>}
    {action === 'sqlFormat' && <p className="notice ok">已格式化{data.note && ' · ' + data.note}</p>}
    {action === 'sqlTranslate' && <>
      <div className="qh-row"><strong>翻译结果 · {data.target_dialect}</strong>
        <button className="btn-outline" onClick={() => onApply(data)}>使用译文</button>
      </div>
      <SqlCard sql={data.translated_sql} dialect={data.target_dialect}/>
    </>}
    {data.warnings?.map((text,i) => <p key={i} className="notice warn">{text}</p>)}
  </section>;
}

export function WorkbenchPanel({ api, sql, setSql, initialDialect, initialDb, onConnect }) {
  const databases = useDatabases(api);
  const [selected, setSelected] = useState(initialDb);
  const [dialect, setDialect] = useState(initialDialect);
  const [target, setTarget] = useState('mysql');
  const [limit, setLimit] = useState(100);
  const [busy, setBusy] = useState('');
  const [result, setResult] = useState({});
  const [original, setOriginal] = useState(null);
  const current = useRef();
  const editor = useRef();
  const db = databases.value?.find(item => item.db_id === selected);
  const driver = db?.db_type;
  const source = dialect || driver || 'ansi';
  const mismatch = driver && source !== 'ansi' && driver !== source;
  const canRun = !!(db && !mismatch && sql.trim() && !busy && limit >= 1 && limit <= 10000 && Number.isInteger(limit));

  useEffect(() => {
    if (selected === undefined && databases.value?.length) setSelected(databases.value[0].db_id);
  }, [databases.value, selected]);
  useEffect(() => () => current.current?.abort(), []);
  function cancel() {
    current.current?.abort();
    current.current = null;
    setBusy('');
    setResult({ cancelled: true });
  }
  function update(text, language) {
    setOriginal({ sql, dialect });
    setSql(text);
    if (language) setDialect(language);
    setResult({});
    editor.current?.focus();
  }
  async function run(action) {
    if (current.current || !sql.trim() || (action === 'execute' && !canRun)) return;
    const request = new AbortController();
    current.current = request;
    setBusy(action);
    setResult({});
    const body = { sql, dialect:source };
    if (action === 'execute') Object.assign(body, { database:db.db_id, max_rows:limit });
    if (action === 'sqlTranslate') body.target_dialect = target;
    try {
      const data = await api[action](body, request.signal);
      if (request.signal.aborted) return;
      if (data?.status !== actions[action][1] && !(action === 'sqlValidate' && data?.status === 'invalid')) {
        throw new Error(data?.errors?.join('，') || data?.message || '未收到操作成功的确认');
      }
      if (action === 'sqlFormat') {
        if (!data.formatted_sql) throw new Error('未收到格式化结果');
        update(data.formatted_sql);
      }
      if (action === 'sqlTranslate' && !data.translated_sql) throw new Error('未收到翻译结果');
      setResult({ action, data });
    } catch (error) {
      if (!request.signal.aborted) setResult({ error:actions[action][0] + '失败 · ' + (error.message === 'SQL execution failed'
        ? '请核对当前数据源、表和字段名称，再检查数据库读取权限。' : error.message) });
    } finally {
      if (current.current === request) {
        setBusy('');
        current.current = null;
      }
    }
  }

  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>SQL 工作台</h2>
      <p>编辑、检查和翻译 SQL，或在已连接的数据源上执行只读查询。</p></header>
    {databases.error && <div className="notice error" role="alert">{databases.error}
      <button className="subtle-action" onClick={databases.retry}>重试</button></div>}
    <div className="field-row">
      <label className="wide">数据源
        <select className="input-light" value={db?.db_id || ''} disabled={!!busy || databases.loading}
            onChange={e => { setSelected(e.target.value); setDialect(''); setResult({}); }}>
          <option value="">{databases.loading ? '加载中…' : '未选择数据源'}</option>
          {databases.value?.map(item => <option key={item.db_id} value={item.db_id}>{databaseLabel(item)}</option>)}
        </select>
      </label>
      <label>源方言
        <select className="input-light" value={source} disabled={!!busy} onChange={e => { setDialect(e.target.value); setResult({}); }}>
          {dialects.map(item => <option key={item} value={item}>{item}</option>)}
        </select>
      </label>
      <label>最多返回行数
        <input className="input-light" type="number" min="1" max="10000" step="1" value={limit} disabled={!!busy}
          onChange={e => { setLimit(e.target.value === '' ? '' : Number(e.target.value)); setResult({}); }} />
      </label>
    </div>
    {databases.value?.length === 0 && <p className="notice">暂无已连接的数据源。可先编辑和校验，或
      <button className="subtle-action" onClick={onConnect}>连接数据库 ↗</button></p>}
    {mismatch && <p className="notice warn">当前数据源使用 {driver}，请使用对应方言再执行。</p>}
    {(!Number.isInteger(limit) || limit < 1 || limit > 10000) &&
      <p className="notice error">返回行数应为 1 到 10000 的整数。</p>}
    <div className="sql-editor">
      <div className="qh-row">
        <label htmlFor="sql-source">SQL 编辑器</label>
        <span className="muted">{sql.length} / 50000</span><span className="flex-1"/>
        {original && <button className="subtle-action" disabled={!!busy} onClick={() => {
          setSql(original.sql); setDialect(original.dialect); setOriginal(null); setResult({});
        }}>撤销替换</button>}
        <CopyBtn text={sql} className="subtle-action"/>
        <button className="subtle-action" disabled={!!busy || !sql} onClick={() => update('')}>清空</button>
      </div>
      <textarea id="sql-source" ref={editor} value={sql} maxLength="50000" spellCheck="false" readOnly={!!busy}
        placeholder="输入 SQL，例如 SELECT 1 AS result" onChange={event => { setSql(event.target.value); setResult({}); setOriginal(null); }}
        onKeyDown={e => {
          if (!e.nativeEvent.isComposing && (e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); run('execute'); }
        }} />
    </div>
    <div className="qh-row">
      {['sqlFormat','sqlValidate','sqlExplain'].map(key =>
        <button key={key} className="btn-outline" disabled={!!busy || !sql.trim()} onClick={() => run(key)}>{actions[key][0]}</button>)}
      <label className="qh-row muted">翻译为
        <select className="input-light" value={target} disabled={!!busy} onChange={e => { setTarget(e.target.value); setResult({}); }}>
          {dialects.filter(item => item !== 'ansi').map(item => <option key={item}>{item}</option>)}
        </select>
      </label>
      <button className="btn-outline" disabled={!!busy || !sql.trim() || target === source} onClick={() => run('sqlTranslate')}>翻译</button>
      <span className="flex-1"/>
      {busy ? <><span role="status">{actions[busy][0]}中…</span><button className="btn-outline" onClick={cancel}>取消</button></>
        : <button className="btn-dark" onClick={() => run('execute')} disabled={!canRun}>执行 SQL</button>}
    </div>
    {!busy && <Output db={db} result={result} onApply={data => {
      const next = data.target_dialect === 'postgres' ? 'postgresql' : data.target_dialect;
      update(data.translated_sql, next);
    }}/>}
  </div>;
}
