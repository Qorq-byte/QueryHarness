import React, { useEffect, useRef, useState } from 'react';
import { useResource } from './useResource.jsx';

const types = { user_guide:'用户指南', best_practice:'最佳实践', sql_style:'SQL 规范', faq:'常见问题' };
const pageSize = 15;
const base = '/api/v1/documents';

function DocumentForm({ api, item, domains, onClose, onIndexed }) {
  const dialog = useRef();
  const current = useRef();
  const [title,setTitle] = useState(item.title || '');
  const [domain,setDomain] = useState(item.domain || '');
  const [type,setType] = useState(item.content_type || 'user_guide');
  const [content,setContent] = useState('');
  const [error,setError] = useState('');
  const [saving,setSaving] = useState(false);
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => { node.close(); current.current?.abort(); };
  }, []);
  async function upload(event) {
    event.preventDefault();
    if (!title.trim() || !content.trim() || current.current) return;
    if (!confirm(item.doc_id ? '确认以新正文替换这篇文档的全部内容？' : '同一领域的同名文档将被替换。确认提交？')) return;
    const controller = new AbortController();
    current.current = controller;
    setSaving(true);
    setError('');
    try {
      const data = await api._fetch(base + '/upload', {
        method:'POST', headers:api._headers(true), timeout:120000, signal:controller.signal,
        body:JSON.stringify({title:title.trim(), content, domain:domain || null, content_type:type, doc_id:item.doc_id}),
      });
      if (data.status !== 'indexed' || !data.doc_id || !Number.isInteger(data.chunks_indexed)
          || data.chunks_indexed < 1 || (item.doc_id && data.doc_id !== item.doc_id)) {
        throw new Error('索引结果未确认，请刷新列表检查。');
      }
      if (!controller.signal.aborted) onIndexed(data);
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message);
    } finally {
      current.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }
  async function readFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) return setError('文本文件超过 2 MiB，请分段粘贴。');
    if (content && !confirm('使用文件内容替换已输入的正文？')) return;
    try {
      const text = await file.text();
      setContent(text);
      if (!title.trim()) setTitle(file.name.replace(/\.(txt|md|markdown)$/i,''));
      setError('');
    } catch { setError('读取失败，请选择 UTF-8 文本文件。'); }
  }
  return <dialog className="qh-dialog" ref={dialog} aria-labelledby="doc-heading" onClose={onClose}
    onCancel={event => { if (saving) event.preventDefault(); }}>
    <div>
      <form className="qh-stack" onSubmit={upload}>
        <div className="qh-row">
          <h2 id="doc-heading">{item.doc_id ? '替换文档' : '导入文档'}</h2>
          <span className="flex-1"/><button className="icon-btn" type="button" onClick={onClose} disabled={saving} aria-label="关闭文档表单">✕</button>
        </div>
        <fieldset disabled={saving} className="qh-stack">
          <label className="qh-field">选择 UTF-8 文件（可选）
            <input type="file" accept=".md,.txt,.markdown,text/plain,text/markdown" onChange={readFile}/>
          </label>
          <label className="qh-field">文档标题<input className="input-light" required value={title} maxLength={500} onChange={e => setTitle(e.target.value)}/></label>
          <div className="field-row">
            <label>所属领域<select className="input-light" value={domain} disabled={!!item.doc_id} onChange={e => setDomain(e.target.value)}>
              <option value="">未指定领域</option>
              {domain && !domains.some(d => d.name === domain) && <option value={domain}>{domain}</option>}
              {domains.map(d => <option key={d.name} value={d.name}>{d.label?.zh || d.label?.en || (typeof d.label === "string" ? d.label : d.name)}</option>)}
            </select></label>
            <label>内容类型<select className="input-light" value={type} onChange={e => setType(e.target.value)}>
              {Object.entries(types).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
            </select></label>
          </div>
          <label className="qh-field">完整正文<textarea required rows="8" className="input-light" value={content}
            onChange={e => setContent(e.target.value)} placeholder="粘贴 Markdown 或纯文本"/></label>
          <p className="muted">{item.doc_id ? '保存后将重新分块，原有正文会被完整替换。' : '同一领域内的同名文档会被替换。'}</p>
        </fieldset>
        {error && <p className="notice error" role="alert">{error}</p>}
        <button className="btn-dark" disabled={saving || !content.trim() || !title.trim()}>{saving ? '正在建立索引…' : '保存并建立索引'}</button>
      </form>
    </div>
  </dialog>;
}

export function DocumentsPanel({api,maintenance}) {
  const [domain,setDomain] = useState('');
  const [search,setSearch] = useState('');
  const [query,setQuery] = useState('');
  const [offset,setOffset] = useState(0);
  const [message,setMessage] = useState();
  const [editor,setEditor] = useState();
  const [deleting,setDeleting] = useState('');
  const [version,bump] = useState(0);
  const domains = useResource('domains', signal => api.domains(signal).then(data => data.domains));
  const list = useResource(JSON.stringify([version,domain,offset,query]), async signal => {
    const url = query ? base + '/search?' + new URLSearchParams({domain, q:query,top_k:20}) :
      base + '?' + new URLSearchParams({domain,limit:pageSize,offset});
    const data = await api._fetch(url,{signal});
    if (!Array.isArray(query ? data.results : data.documents) || !Number.isInteger(data.total)) throw new Error('文档服务返回格式不完整。');
    return data;
  });
  const items = query ? list.value?.results : list.value?.documents;
  const total = list.value?.total || 0;
  function reset() { setOffset(0); setSearch(''); setQuery(''); setMessage(null); }
  function updated(data) {
    setEditor(null);
    reset();
    setDomain(data.domain || '');
    bump(x => x + 1);
    setMessage({text:`已索引《${data.title}》 · ${data.chunks_indexed} 个片段`});
  }
  async function remove(item) {
    if (deleting || !confirm(`确认删除《${item.title}》及其所有索引片段？`)) return;
    setDeleting(item.doc_id);
    setMessage(null);
    try {
      const data = await api._fetch(base + '/' + encodeURIComponent(item.doc_id),{method:'DELETE'});
      if (data.status !== 'deleted' || data.doc_id !== item.doc_id) throw new Error('未确认删除，请刷新后核对。');
      if (items.length === 1) setOffset(Math.max(0,offset-pageSize));
      bump(x => x+1);
      setMessage({text:'文档已删除'});
    } catch (error) { setMessage({error:true,text:error.message}); }
    finally { setDeleting(''); }
  }
  return <div className="qh-stack panel-content">
    <header className="panel-header qh-row">
      <div className="flex-1"><h2>知识库文档</h2><p>按领域管理文档和索引，在对话或探索计划中查看检索依据。</p></div>
      <button className="btn-dark" disabled={maintenance || !!deleting} onClick={() => setEditor({domain})}>＋ 导入文档</button>
    </header>
    <form className="field-row" onSubmit={event => { event.preventDefault(); setQuery(search.trim()); setOffset(0); bump(n=>n+1); setMessage(null); }}>
      <label>筛选领域
        <select className="input-light" value={domain} onChange={e => {setDomain(e.target.value); setOffset(0);}}>
          <option value="">全部领域</option>
          {domains.value?.map(item => <option key={item.name} value={item.name}>{item.label?.zh || item.label?.en || (typeof item.label === "string" ? item.label : item.name)}</option>)}
        </select>
      </label>
      <label className="wide">检索文档片段<input className="input-light" placeholder="输入问题或关键词" maxLength={2000}
        value={search} onChange={e => setSearch(e.target.value)}/></label>
      <button className="btn-dark" disabled={!search.trim() || list.loading}>检索</button>
      <button className="btn-outline" type="button" onClick={reset}>清除检索</button>
      <button className="btn-outline" type="button" disabled={list.loading} onClick={list.retry}>刷新</button>
    </form>
    {message && <p role="status" className={`notice ${message.error ? 'error' : 'ok'}`}>{message.text}</p>}
    {domains.error && <p className="notice warn" role="alert">领域列表加载失败 <button onClick={domains.retry}>重试</button></p>}
    {list.loading && <p role="status">正在加载文档…</p>}
    {list.error && <p className="notice error" role="alert">{list.error} <button onClick={list.retry}>重试</button></p>}
    {items && <section className="qh-stack">
      <h3>{query ? `“${query}” 的前 ${total} 个匹配片段` : `共 ${total} 篇文档`}</h3>
      {!items.length && <p className="notice">{query ? '未检索到相关片段。' : '当前范围没有文档。'}</p>}
      {items.map(item => <article className="manage-item" key={item.chunk_id || item.doc_id}>
        <div className="qh-row"><strong>{item.title}</strong>
          <span className="tag">{item.domain || '未指定领域'}</span>
          <span className="tag">{types[item.content_type] || item.content_type}</span><span className="flex-1"/>
          {!maintenance && !query && item.source === 'uploaded' && <>
            <button className="btn-outline" disabled={!!deleting} onClick={() => setEditor(item)}>替换</button>
            <button className="subtle-action text-red-600" disabled={!!deleting} onClick={() => remove(item)}>{deleting === item.doc_id ? '正在删除…' : '删除'}</button>
          </>}
        </div>
        <p className="muted">{item.doc_id} · {query ? `片段 ${item.chunk_index + 1}` : `${item.chunks_indexed} 个片段`}</p>
        {query && <p className="qh-text">{item.content}</p>}
      </article>)}
      {!query && total > pageSize && <div className="qh-row"><button className="btn-outline" disabled={!offset} onClick={() => setOffset(offset-pageSize)}>上一页</button>
        <span>{offset + 1}–{offset + items.length} / {total}</span>
        <button className="btn-outline" disabled={offset+pageSize >= total} onClick={() => setOffset(offset+pageSize)}>下一页</button>
      </div>}
    </section>}
    {editor && <DocumentForm {...{api,item:editor}} domains={domains.value || []} onClose={() => setEditor(null)} onIndexed={updated}/>}
  </div>;
}
