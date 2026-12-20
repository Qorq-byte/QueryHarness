import React, { useState } from 'react';
import { useResource } from './useResource.jsx';

const kindLabel = {domain:'领域',term:'术语',rule:'规则'};
const keys = { domain:'name', term:'term', rule:'id' };
const fields = {
  domain:[['name','领域标识','例如: healthcare'],['label_zh','中文名称'],['label_en','英文名称'],
    ['description_zh','中文说明'],['description_en','英文说明'],['keywords','关键词（逗号分隔）'],['timezone','时区'],['currency','货币']],
  term:[['term','术语名称'],['term_en','英文名称'],['description','说明'],['mapping_type','映射类型'],
    ['table','关联表'],['expression','SQL 表达式'],['condition','筛选条件'],['precision','小数位数'],['tags','标签（逗号分隔）']],
  rule:[['id','规则 ID'],['description','说明'],['pattern','匹配模式（正则表达式）'],['sql_template','SQL 模板'],['enforce','强制约束（每行一条）']],
};
function initial(kind,item) {
  const data = item || {};
  if (kind === 'domain') return { name:data.name, label_zh:data.label?.zh, label_en:data.label?.en,
    description_zh:data.description?.zh, description_en:data.description?.en,
    timezone:data.timezone ?? 'UTC', currency:data.currency ?? 'USD', keywords:data.keywords?.join(', ') };
  if (kind === 'term') return { term:data.term,term_en:data.term_en,description:data.description,
    ...data.mapping,mapping_type:data.mapping?.type || 'derived_column',tags:data.tags?.join(', ') };
  return { ...data,enforce:data.enforce?.join('\n') };
}

function payload(kind,draft,edit) {
  const values = Object.fromEntries(fields[kind].map(([name]) => [name,String(draft[name] ?? '').trim()]));
  if (!values[keys[kind]]) throw new Error('请填写' + kindLabel[kind] + '标识。');
  if (/[\/\\]/.test(values[keys[kind]]) || ['.','..'].includes(values[keys[kind]])) throw new Error('标识不能包含路径分隔符。');
  if (kind === 'domain' && edit) delete values.name;
  for (const key of ['tags','keywords','enforce']) {
    if (key in values) values[key] = values[key].split(key === 'enforce' ? /\r?\n/ : /[,，]/).map(v=>v.trim()).filter(Boolean);
  }
  if (kind === 'term') {
    if (values.precision && !/^\d+$/.test(values.precision)) throw new Error('小数位数应为非负整数。');
    values.precision = values.precision === '' ? null : Number(values.precision);
    values.table ||= null;
    values.condition ||= null;
  }
  return values;
}

export function DomainPanel({ api,configurationReadOnly,ModalForm,ModalField }) {
  const [selected,setSelected] = useState('');
  const [kind,setKind] = useState('term');
  const [filter,setFilter] = useState('');
  const [modal,setModal] = useState();
  const [draft,setDraft] = useState({});
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState(null);
  const [revision,refresh] = useState(0);
  const domains = useResource(revision, signal => api.domains(signal).then(data => data.domains));
  const active = domains.value?.find(d => d.name === selected) || domains.value?.find(d => d.is_active) || domains.value?.[0];
  const name = active?.name;
  const items = useResource(name ? JSON.stringify([name,kind,revision]) : null, async signal => {
    const data = kind === 'term' ? await api.glossary(name,signal) : await api.rules(name,signal);
    const list = kind === 'term' ? data.terms : data.rules;
    if (!Array.isArray(list)) throw new Error('没有收到有效的领域内容。');
    return list;
  });
  const filtered = items.value?.filter(item => JSON.stringify(item).toLowerCase().includes(filter.toLowerCase()));
  function open(kind,item) {
    setDraft(initial(kind,item));
    setMessage(null);
    setModal({kind,item});
  }
  function close() {
    if (busy) return;
    setModal(null);
    setMessage(null);
  }
  async function change(type,item,remove=false) {
    if (busy || configurationReadOnly) return;
    const key = item?.[keys[type]];
    if (remove && !confirm(`确认删除${kindLabel[type]}“${key}”${type === 'domain' ? '及其术语和规则' : ''}？`)) return;
    setBusy(true); setMessage(null);
    try {
      const data = remove ? undefined : payload(type,draft,!!item);
      const calls = {
        domain:() => remove ? api.deleteDomain(key) : item ? api.updateDomain(key,data) : api.createDomain(data),
        term:() => remove ? api.deleteGlossaryTerm(name,key) : item ? api.updateGlossaryTerm(name,key,data) : api.addGlossaryTerm(name,data),
        rule:() => remove ? api.deleteRule(name,key) : item ? api.updateRule(name,key,data) : api.addRule(name,data),
      };
      const response = await calls[type]();
      if (response?.status !== (remove ? 'deleted' : item ? 'updated' : 'created')) throw new Error('保存状态未确认，请刷新列表后核对。');
      const warnings = [...(response.warnings || [])];
      if (response.rag_indexed === false) warnings.push('检索索引尚未同步。');
      const result = kindLabel[type] + (remove ? '已删除' : '已保存');
      setMessage({ type:warnings.length ? 'warn':'ok', text:[result,response.persistence,...warnings].filter(Boolean).join(' · ') });
      if (type === 'domain') setSelected(remove ? '' : response.name);
      else setSelected(name);
      setModal(null); setFilter(''); refresh(n => n + 1);
    } catch (error) {setMessage({type:'error',text:error.message});}
    finally {setBusy(false);}
  }
  const banner = message && <p className={`notice ${message.type}`} role={message.type === 'error' ? 'alert' : 'status'}>{message.text}</p>;
  const error = domains.error || items.error;
  const readOnly = configurationReadOnly || busy;
  return <div className="qh-stack panel-content">
    <header className="panel-header qh-row">
      <div className="flex-1"><h2>领域知识</h2><p>维护术语映射、业务规则和自动识别使用的关键词。</p></div>
      {!configurationReadOnly && <button className="btn-dark" disabled={busy} onClick={() => open('domain')}>+ 新建领域</button>}
    </header>
    {configurationReadOnly && <p className="notice">当前为只读发布模式，领域变更需在维护期间完成。</p>}
    {!modal && banner}
    {error && <p className="notice error" role="alert">{error} <button onClick={() => refresh(n=>n+1)}>重试</button></p>}
    {(domains.loading || items.loading) && <p role="status">正在加载领域知识…</p>}
    {domains.value?.length === 0 && <p className="notice">暂无领域。</p>}
    {active && <>
      <div className="manage-item">
        <div className="field-row">
          <label className="wide">当前领域<select className="input-light" disabled={busy} value={name} onChange={e => {setSelected(e.target.value); setFilter(''); setMessage(null);}}>
            {domains.value.map(d => <option key={d.name} value={d.name}>{d.label?.zh || d.name} · {d.name}</option>)}
          </select></label>
          {!configurationReadOnly && <>
            <button className="btn-outline" disabled={busy} onClick={() => open('domain',active)}>编辑领域</button>
            <button className="subtle-action text-red-600" disabled={busy} onClick={() => change('domain',active,true)}>删除领域</button>
          </>}
        </div>
        {active.description?.zh && <p className="muted">{active.description.zh}</p>}
        <div className="qh-row">{active.keywords?.map((word,i) => <span key={i} className="tag">{word}</span>)}</div>
      </div>
      <div className="qh-row">
        {['term','rule'].map(type => <button className={`btn-outline ${type === kind ? 'active' : ''}`} key={type} disabled={busy}
          aria-pressed={kind === type} onClick={() => {setKind(type); setFilter('');}}>
          {kindLabel[type]} · {type === 'term' ? active.glossary_count : active.rules_count}
        </button>)}
        <span className="flex-1"/>
        {!configurationReadOnly && <button className="btn-dark" disabled={readOnly} onClick={() => open(kind)}>添加{kindLabel[kind]}</button>}
      </div>
      <input className="input-light" placeholder="筛选名称、表达式或说明" aria-label="筛选领域内容" value={filter} onChange={event => setFilter(event.target.value)}/>
      {filtered?.length === 0 && <p className="notice">没有匹配的{kindLabel[kind]}。</p>}
      {filtered?.map(item => <article className="manage-item" key={item[keys[kind]]}>
        <div className="qh-row">
          <strong>{item[keys[kind]]}</strong>{item.term_en && <span className="muted">{item.term_en}</span>}
          <span className="flex-1"/>
          {!configurationReadOnly && <>
            <button className="btn-outline" disabled={busy} onClick={() => open(kind,item)}>编辑</button>
            <button className="subtle-action text-red-600" disabled={busy} onClick={() => change(kind,item,true)}>删除</button>
          </>}
        </div>
        {item.description && <p>{item.description}</p>}
        {item.mapping && <p className="muted">{[item.mapping.type,item.mapping.table,item.mapping.expression,item.mapping.condition].filter(Boolean).join(' · ')}</p>}
        {item.tags?.length > 0 && <span className="muted">{item.tags.join(' · ')}</span>}
        {item.pattern && <p className="muted">匹配模式 {item.pattern}</p>}
        {item.sql_template && <pre className="qh-text">{item.sql_template}</pre>}
        {item.enforce?.map((text,index) => <p className="muted" key={index}>{text}</p>)}
      </article>)}
    </>}
    {modal && <ModalForm title={(modal.item ? '编辑':'新建') + kindLabel[modal.kind]} saving={busy} onSave={() => change(modal.kind,modal.item)} onClose={close}>
      {fields[modal.kind].map(([key,label,placeholder]) => {
        if (modal.item && key === 'name') return null;
        const update = value => setDraft(old => ({...old,[key]:value}));
        if (key === 'mapping_type') return <label key={key} className="qh-field">{label}
          <select value={draft[key]} onChange={event => update(event.target.value)} className="input-light">
            <option value="derived_column">派生列</option><option value="filter_condition">筛选条件</option><option value="table_ref">数据表</option>
          </select>
        </label>;
        return <ModalField key={key} label={label + (key === keys[modal.kind] ? ' *' : '')} placeholder={placeholder}
          isTextarea={['description','enforce','sql_template'].includes(key)} value={draft[key] ?? ''} onChange={update}/>;
      })}
      {banner}
    </ModalForm>}
  </div>;
}
