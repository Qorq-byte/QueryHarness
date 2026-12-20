import React, { useState, useEffect, useRef } from 'react';
import { columnNames, displayValue, serializeRows, valueAt } from './results.mjs';

export function CopyBtn({ text, label = '复制', className = 'code-btn' }) {
  const [message, setMessage] = useState('');
  const timer = useRef();
  useEffect(() => () => clearTimeout(timer.current), []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(typeof text === 'function' ? text() : text);
      setMessage('已复制');
    } catch {
      setMessage('复制失败，请手动选择');
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setMessage(''), 2400);
  }
  return <button type="button" className={className} onClick={copy} aria-live="polite">
    <svg width="14" height="14" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeWidth="1.8" aria-hidden="true">
      <rect x="8" y="8" width="13" height="13" rx="3"/><path d="M5 16a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2"/>
    </svg>{message || label}
  </button>;
}

export function SqlCard({ sql, dialect, onSendToWorkbench }) {
  return <div className="code-card">
    <div className="code-header">
      <span className="code-lang">SQL · {dialect || 'ansi'}</span>
      <CopyBtn text={sql} />
      {onSendToWorkbench && <button className="code-btn" onClick={() => onSendToWorkbench(sql, dialect)}>在工作台打开 ↗</button>}
    </div>
    <pre tabIndex="0" aria-label="SQL 代码"><code>{sql}</code></pre>
  </div>;
}

function exportRows(rows, headers) {
  const blob = new Blob(['\ufeff', serializeRows(rows, headers)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'queryharness-results.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ResultCell({ value }) {
  const text = displayValue(value);
  const special = value == null || value === '';
  return <td className={typeof value === 'number' ? 'numeric' : special ? 'null-value' : ''}>
    {text.length > 90 || text.includes('\n')
      ? <details><summary title="展开完整内容">{text.slice(0, 60)}…</summary><div>{text}</div></details>
      : text}
  </td>;
}

export function ResultTable({ rows, columns, truncated, rowCount }) {
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(25);
  useEffect(() => setPage(0), [rows]);
  if (!Array.isArray(rows)) return <p role="alert" className="notice error">没有收到有效的结果集。</p>;
  if (!rows.length) return <p className="notice" role="status">查询执行完成，结果为 0 行</p>;
  const headers = columnNames(rows, columns);
  const last = Math.ceil(rows.length / size) - 1;
  const current = Math.min(page, last);
  const start = current * size;
  const end = Math.min(start + size, rows.length);
  return <section className="result-set">
    <div className="result-tools">
      <strong>{rows.length} 行 · {headers.length} 列</strong>
      <span className="flex-1" />
      <CopyBtn className="subtle-action" label="复制本页" text={() => serializeRows(rows.slice(start, end), headers, '\t')} />
      <button className="subtle-action" onClick={() => exportRows(rows, headers)}>导出 CSV</button>
    </div>
    {(truncated || rowCount > rows.length) && <p className="notice warn">结果已截断，显示和导出仅包含收到的 {rows.length} 行。</p>}
    <div className="data-grid" tabIndex="0" role="region" aria-label="可滚动查询结果">
      <table className="table-light" aria-label="查询结果">
        <thead><tr>{headers.map((name, i) => <th key={i} scope="col" className={typeof valueAt(rows[0], name, i) === "number" ? "numeric" : ""}>{name}</th>)}</tr></thead>
        <tbody>{rows.slice(start, end).map((row, index) =>
          <tr key={start + index}>{headers.map((name, i) =>
            <ResultCell key={i} value={valueAt(row, name, i)}/>)}</tr>)}</tbody>
      </table>
    </div>
    <div className="result-tools">
      <span aria-live="polite">{start + 1}–{end} / {rows.length} 行</span>
      <select aria-label="每页行数" value={size} onChange={e => { setPage(0); setSize(Number(e.target.value)); }}>
        {[25, 50, 100].map(n => <option key={n} value={n}>{n} 行/页</option>)}
      </select>
      <span className="flex-1"/>
      <button className="subtle-action" disabled={current === 0} onClick={() => setPage(current - 1)}>上一页</button>
      <button className="subtle-action" disabled={current === last} onClick={() => setPage(current + 1)}>下一页</button>
    </div>
  </section>;
}
