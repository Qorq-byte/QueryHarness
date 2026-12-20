import React, { useCallback, useEffect, useState, useRef } from 'react';
import { historyEntry, legacyEntries, loadEntries, remember } from './query.mjs';

export function useHistory(legacyKey) {
  const key = legacyKey.replace(':v1:', ':v2:');
  const [entries, setEntries] = useState([]);
  const [error, setError] = useState('');
  const reload = useCallback(() => {
    try {
      setEntries([...loadEntries(localStorage, key), ...legacyEntries(localStorage, legacyKey)]);
      setError('');
    } catch { setError('无法读取浏览器历史，原记录仍保留。'); }
  }, [key,legacyKey]);
  useEffect(() => {
    reload();
    const change = event => { if (!event.key || [key,legacyKey].includes(event.key)) reload(); };
    window.addEventListener('storage', change);
    return () => window.removeEventListener('storage', change);
  }, [reload]);
  function save(id, turns, sessionId) {
    try {
      const item = historyEntry(id, turns, sessionId);
      if (!item) return;
      const records = remember(loadEntries(localStorage,key), item);
      localStorage.setItem(key, JSON.stringify(records));
      reload();
    } catch { setError('当前结果仍可查看。本机存储空间不足或不可用，未保存此次历史。'); }
  }
  function remove(entry) {
    if (!confirm(entry ? '确认从当前浏览器删除这段对话？' : '确认清空当前账号在此浏览器中的全部查询历史，包括旧版记录？')) return;
    try {
      if (entry) {
        const target = entry.legacy ? legacyKey : key;
        const records = JSON.parse(localStorage.getItem(target) || '[]');
        localStorage.setItem(target, JSON.stringify(records.filter(item => item.id !== entry.id)));
      } else {
        localStorage.removeItem(key);
        localStorage.removeItem(legacyKey);
      }
      reload();
    } catch { setError('本机历史操作未完成。'); }
  }
  return { entries, error, save, remove };
}

export function History({ history, onLoad, onClose }) {
  const dialog = useRef();
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog className="qh-dialog" aria-labelledby="history-title" ref={dialog} onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) dialog.current.close(); }}>
    <div className="qh-stack">
      <div className="qh-row">
        <h2 id="history-title">历史查询</h2>
        <span className="flex-1"/>
        <button className="icon-btn" aria-label="关闭历史记录" onClick={() => dialog.current.close()}>✕</button>
      </div>
      <p className="muted">此浏览器按账号保存最近 50 段对话，每段最多 10 轮，仅含问题、SQL 和摘要。旧版记录单独保留。</p>
      {history.error && <p className="notice warn">{history.error}</p>}
      <div className="max-h-64 history-list">
        {history.entries.length === 0 && <p className="notice">还没有查询记录。</p>}
        {history.entries.map(entry => <div className="qh-row" key={`${entry.legacy ? 'old-' : ''}${entry.id}`}>
          <button className="history-link" onClick={() => onLoad(entry)}>
            <strong>{entry.queryText}</strong>
            <span>{entry.time} · {entry.turns.length} 轮{entry.legacy ? ' · 旧版' : ''}</span>
          </button>
          <button className="subtle-action" title="删除" onClick={() => history.remove(entry)}>删除</button>
        </div>)}
      </div>
      {!!history.entries.length && <div><button className="btn-outline" onClick={() => history.remove()}>清空本机历史</button></div>}
    </div>
  </dialog>;
}
