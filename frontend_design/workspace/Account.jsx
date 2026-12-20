import React, { useState } from 'react';
import { useResource } from './useResource.jsx';

const tooLong = value => new TextEncoder().encode(value).length > 72;
const formats = ['image/png','image/jpeg','image/gif','image/webp'];

export function UserSettingsPanel({api,userName,userAvatar,onLogout,onUserUpdate}) {
  const account = useResource('me',signal => api._fetch('/api/v1/auth/me',{signal}));
  const [busy,setBusy] = useState('');
  const [notice,setNotice] = useState();
  const [section,select] = useState('avatar');
  async function save(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const password = data.get('current');
    const next = data.get('next');
    setBusy(section); setNotice(null);
    try {
      if (tooLong(password || '') || tooLong(next || '')) throw new Error('密码最多为 72 个 UTF-8 字节。');
      if (section === 'password') {
        if (Array.from(next).length < 6) throw new Error('新密码至少需要 6 个字符。');
        if (next !== data.get('repeat')) throw new Error('两次输入的新密码不一致。');
        const response = await api.changePassword(password,next);
        if (response.status !== 'ok') throw new Error('未确认密码修改结果。');
        setNotice({text:'密码修改成功。'});
      } else if (section === 'avatar') {
        const file = data.get('avatar');
        if (!file.size || !formats.includes(file.type)) throw new Error('请选择有效的 PNG、JPEG、GIF 或 WebP 图片。');
        if (file.size > 5*1024*1024) throw new Error('文件不能超过 5 MiB。');
        const response = await api.uploadAvatar(file);
        if (response.status !== 'ok' || !/^\/avatars\/[^/]+$/.test(response.avatar_url)) throw new Error('未确认头像更新结果。');
        onUserUpdate({avatar_url:response.avatar_url});
        account.retry();
        setNotice({text:'头像已更新。'});
      } else {
        if (!data.has('confirmed') || !confirm('确定永久注销当前账号？此操作不可撤销。')) return;
        const response = await api.deleteAccount(password);
        if (response.status !== 'ok') throw new Error('未确认注销结果。');
        onLogout();
      }
      form.reset();
    } catch (error) { setNotice({error:true,text:error.message}); }
    finally {setBusy('');}
  }
  const actions = {avatar:'更换头像',password:'修改密码',remove:'注销账号'};
  return <div className="qh-stack panel-content">
    <header className="panel-header"><h2>用户设置</h2><p>管理当前账号的头像和登录信息。</p></header>
    <div className="qh-row">
      <img className="rounded-full object-cover" width="52" height="52" style={{height:52}} alt=""
        src={account.value?.avatar_url?.startsWith('/avatars/') ? account.value.avatar_url : userAvatar || '/assets/default-avatar.svg'}/>
      <div className="min-w-0 break-all"><h3>{userName}</h3>
        {account.value && <p className="muted">{account.value.email} · 租户 {account.value.tenant_id}</p>}
      </div>
    </div>
    {account.error && <p role="alert" className="notice warn">无法读取个人资料 <button onClick={account.retry}>重试</button></p>}
    <div className="qh-row">{Object.entries(actions).map(([key,title]) =>
      <button key={key} disabled={!!busy} aria-pressed={section === key} className={section === key ? 'btn-outline active' : 'btn-outline'}
        onClick={() => {select(key); setNotice(null);}}>{title}</button>)}</div>
    <form key={section} className="manage-item max-w-xl" onSubmit={save}>
      <fieldset className="qh-stack" disabled={!!busy}>
        {section === 'avatar' ? <>
          <label className="qh-field">选择新头像<input name="avatar" accept={formats.join(',')} type="file" required/></label>
          <p className="muted">支持 PNG、JPEG、GIF 和 WebP，文件不超过 5 MiB，最多 3200 万像素。</p>
        </> : <>
          <input type="hidden" autoComplete="username" value={account.value?.email || ''}/>
          {section === 'remove' && <p className="notice error">注销后将无法继续使用此账号。</p>}
          <label className="qh-field">当前密码<input className="input-light" type="password" autoComplete="current-password" required name="current"/></label>
          {section === 'password' ? <>
            <label className="qh-field">新密码<input className="input-light" type="password" required name="next" autoComplete="new-password" minLength={6}/></label>
            <label className="qh-field">确认新密码<input className="input-light" type="password" required name="repeat" autoComplete="new-password"/></label>
          </> : <label><input type="checkbox" name="confirmed" required/> 我已了解，确认注销当前账号</label>}
        </>}
        <div><button type="submit" className={section==='remove' ? 'btn-outline text-red-600' : 'btn-dark'}>
          {busy ? '正在提交…' : actions[section]}</button></div>
      </fieldset>
      {notice && <p role="status" className={notice.error ? 'notice error' : 'notice ok'}>{notice.text}</p>}
    </form>
  </div>;
}
