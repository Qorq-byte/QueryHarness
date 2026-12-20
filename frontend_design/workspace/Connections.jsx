import React, { useState } from 'react';
import { useDatabases, useResource, databaseLabel } from './useResource.jsx';

import { dbNames, labels, connectionParams, defaults, publicProfile, disconnectReceipt } from './connections.mjs';

function Preview({api,db}) {
  const schema = useResource(db.db_id, signal => api.schema(db.db_id,signal));
  const catalogs = useResource(db.db_id, signal => api.catalogs(db.db_id,signal));
  return <div className="qh-stack">
    {schema.loading && <p role="status">正在读取表结构…</p>}
    {schema.error && <p role="alert" className="notice error">{schema.error} <button onClick={schema.retry}>重试</button></p>}
    {catalogs.error && <p className="notice warn">目录读取失败 <button onClick={catalogs.retry}>重试</button></p>}
    {catalogs.value?.catalogs?.length > 0 && <p className="muted">目录 {catalogs.value.catalogs.join('、')}</p>}
    {schema.value && <>
      <strong>{schema.value.table_count} 张表</strong>
      <div className="qh-row">{Object.values(schema.value.tables).map(table =>
        <span className="tag" key={table.name}>{table.name} · {table.column_count} 列</span>)}</div>
    </>}
  </div>;
}

export function ConnectPanel({ api, user, onDbChange, validateCapabilities }) {
  const maintenance = user.configuration_read_only === true;
  const profileKey = `queryharness_profiles:v1:${user.tenant_id}:${user.id}`;
  const [type,setType] = useState('sqlite');
  const [fields,setFields] = useState(defaults('sqlite'));
  const [alias,setAlias] = useState('');
  const [notice,setNotice] = useState();
  const [busy,setBusy] = useState('');
  const [catalogs,setCatalogs] = useState([]);
  const [expanded,setExpanded] = useState('');
  const [version,refresh] = useState(0);
  const profiles = useResource(version, () => {
    const saved = JSON.parse(localStorage.getItem(profileKey) || '[]');
    if (!Array.isArray(saved)) throw new Error('无法读取本机配置。');
    return saved.map(publicProfile);
  });
  const databases = useDatabases(api);
  const capabilities = useResource('drivers', async signal => {
    const snapshot = validateCapabilities(await api._fetch('/api/v1/settings/database',{signal}));
    if (!snapshot) throw new Error('数据库能力信息不完整。');
    return snapshot.connectors.filter(row => row.implemented && row.module_discoverable && dbNames[row.type]);
  });
  const enabled = capabilities.value?.some(item => item.type === type);
  function select(next,profile) {
    setType(next); setAlias(profile?.alias || ''); setFields({...defaults(next),...profile?.config});
    setNotice(null); setCatalogs([]);
  }
  function update(key,value) {
    setFields(old => ({...old,[key]:value}));
    setNotice(null); setCatalogs([]);
  }
  function write(profiles) {
    localStorage.setItem(profileKey,JSON.stringify(profiles));
    refresh(n=>n+1);
  }
  async function run(action,dbId) {
    if (busy || (maintenance && action !== 'save')) return;
    if (action === 'disconnect' && !confirm('确认断开此连接并清理关联结构索引？数据库文件和本机配置将保留。')) return;
    setBusy(action); setNotice(null); setCatalogs([]);
    try {
      if (action === 'disconnect') {
        const result = await api.disconnectDb(dbId);
        setNotice(disconnectReceipt(result,dbId));
        setExpanded(''); databases.retry(); onDbChange();
        return;
      }
      const body = connectionParams(type,alias,fields);
      if (action !== 'test' && !body.alias) throw new Error('请填写连接别名。');
      if (action === 'save') {
        const existing = JSON.parse(localStorage.getItem(profileKey) || '[]');
        if (existing.some(item => item.alias === body.alias) && !confirm('确认替换当前账号的同名本机配置？')) return;
        write([publicProfile(body),...existing.filter(item => item.alias !== body.alias)]);
        setNotice({type:'ok',text:'配置已保存在当前浏览器，未保存密码。'});
      } else if (action === 'test') {
        const data = await api.testDb(body);
        if (data.status !== 'ok') throw new Error(data.message || '连接未确认。');
        setCatalogs(data.catalogs || []);
        setNotice({type:'ok',text:'测试连接成功，未注册新连接。'});
      } else {
        const data = await api.connectDb(body);
        if (data.status !== 'connected' || !data.db_id) throw new Error('连接未确认，请刷新后核对。');
        setNotice({type:'ok',text:`已连接 ${body.alias}，连接仅在当前服务进程有效。`});
        if ('password' in fields) setFields(last => ({...last,password:''}));
        setExpanded(data.db_id); databases.retry(); onDbChange();
      }
    } catch (error) {setNotice({type:'error',text:error.message});}
    finally {setBusy('');}
  }
  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>数据库连接</h2><p>使用已安装的驱动测试和连接数据库。连接由当前服务进程管理，重启后需重新连接。</p></header>
    {capabilities.error && <div role="alert" className="notice error">{capabilities.error} <button onClick={capabilities.retry}>重试</button></div>}
    {capabilities.loading && <p role="status">正在读取可用驱动…</p>}
    <div className="manage-item">
      <fieldset className="qh-stack" disabled={!!busy}>
        <div className="field-row">
          <label>数据库类型<select className="input-light" value={type} onChange={e => select(e.target.value)}>
            {!enabled && <option value={type}>驱动不可用</option>}
            {capabilities.value?.map(row => <option key={row.type} value={row.type}>{dbNames[row.type]}</option>)}
          </select></label>
          <label>连接别名<input className="input-light" value={alias} onChange={e => {setAlias(e.target.value);setNotice(null);}}
            placeholder="例如：订单分析" maxLength={80}/></label>
        </div>
        <div className="form-grid">
          {Object.keys(defaults(type)).map(key => <label key={key} className="qh-field">
            {type === 'trino' && key === 'database' ? '数据库（catalog.schema）' : labels[key]}
            {key === 'secure' ? <input type="checkbox" checked={fields.secure} onChange={e => update(key,e.target.checked)}/>
              : <input type={key === 'password' ? 'password' : key === 'port' ? 'number' : 'text'} className="input-light"
                autoComplete={key === 'password' ? 'new-password' : 'off'} value={fields[key] ?? ''}
                placeholder={key === 'path' ? '已存在的文件路径或 :memory:' : ''} onChange={e => update(key,e.target.value)}/>}
          </label>)}
        </div>
        {'path' in fields && <p className="muted">路径相对服务器工作目录。连接不存在的文件可能创建空库，请先核对路径。</p>}
        <div className="qh-row">
          <button className="btn-outline" disabled={!enabled || maintenance} onClick={() => run('test')}>{busy === 'test' ? '测试中…' : '测试连接'}</button>
          <button className="btn-dark" disabled={!enabled || maintenance} onClick={() => run('connect')}>{busy === 'connect' ? '连接中…' : '连接数据库'}</button>
          <button className="btn-outline" disabled={!enabled || !profiles.value} onClick={() => run('save')}>保存本机配置</button>
        </div>
        <p className="muted">保存时，主机、用户名、路径等非密码字段仅保留在当前浏览器的当前账号下。请勿在字段中嵌入密钥。</p>
        {catalogs.length > 0 && <div className="qh-row">可选目录 {catalogs.map(name =>
          <button key={name} className="btn-outline" onClick={() => update('database',name)}>{name}</button>)}</div>}
      </fieldset>
      {notice && <p role={notice.type === 'error' ? 'alert' : 'status'} className={'notice ' + notice.type}>{notice.text}</p>}
    </div>
    {profiles.error && <p className="notice warn">无法读取本机配置，已保留原始数据。</p>}
    {!!profiles.value?.length && <section className="qh-stack"><h3>本机配置</h3>
      {profiles.value.map(profile => <div className="qh-row" key={profile.alias}>
        <strong>{profile.alias}</strong><span className="tag">{dbNames[profile.db_type]}</span><span className="flex-1"/>
        <button className="btn-outline" disabled={!!busy} onClick={() => select(profile.db_type,profile)}>填入配置</button>
        <button className="subtle-action" disabled={!!busy} onClick={() => {
          if (!confirm('仅从本机移除此配置？')) return;
          try {write(JSON.parse(localStorage.getItem(profileKey) || '[]').filter(item => item.alias !== profile.alias));}
          catch {setNotice({type:'error',text:'未能移除本机配置。'});}
        }}>移除</button>
      </div>)}
    </section>}
    <div className="qh-row"><h3>已连接的数据源</h3><span className="flex-1"/>
      <button className="btn-outline" onClick={databases.retry} disabled={!!busy || databases.loading}>刷新列表</button>
    </div>
    {databases.loading && <p role="status">正在读取连接列表…</p>}
    {databases.error && <p role="alert" className="notice error">{databases.error}</p>}
    {databases.value?.length === 0 && <p className="notice">暂无已连接的数据源。</p>}
    {databases.value?.map(db => <article className="manage-item" key={db.db_id}>
      <div className="qh-row">
        <strong>{databaseLabel(db)}</strong><span className="flex-1"/>
        <button className="btn-outline" aria-expanded={expanded===db.db_id} onClick={() => setExpanded(expanded === db.db_id ? '' : db.db_id)}>
          {expanded===db.db_id ? '收起预览' : '预览结构'}</button>
        <button className="subtle-action text-red-600" disabled={!!busy || maintenance} onClick={() => run('disconnect',db.db_id)}>断开连接</button>
      </div>
      <p className="muted">{db.database_name} · {db.db_id}</p>
      {expanded===db.db_id && <Preview api={api} db={db}/>}
    </article>)}
  </div>;
}
