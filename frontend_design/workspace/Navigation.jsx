import React, { useState, useRef, useEffect } from 'react';

const GROUPS = [
  ['查询与分析', ['query', 'workbench', 'metrics']],
  ['数据与知识', ['connect', 'schema', 'domain', 'documents']],
  ['管理', ['workflow', 'mcp', 'learning', 'settings']],
];
const preference = 'queryharness_compact_navigation';

function MenuIcon({ collapsed, mobile, open }) {
  return <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {mobile ? <path d={open ? 'M5 5l14 14M5 19 19 5' : 'M3 5h18M3 12h18M3 19h18'}/>
      : <><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 5v14"/>
        <path d={collapsed ? 'm14 9 3 3-3 3' : 'm16 9-3 3 3 3'}/></>}
  </svg>;
}

export function WorkspaceNav({ links, userName, userAvatar, active, onSelect, onLogout, logoutIcon }) {
  const [compact, setCompact] = useState(() => localStorage.getItem(preference) === '1');
  const drawer = useRef();
  const [mobile, setMobile] = useState(() => matchMedia('(max-width: 767px)').matches);
  const [expanded, setExpanded] = useState(false);
  const collapsed = !mobile && compact;
  useEffect(() => {
    const media = matchMedia('(max-width: 767px)');
    const onChange = () => { setExpanded(false); setMobile(media.matches); };
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);
  useEffect(() => {
    if (expanded) drawer.current?.showModal();
    else drawer.current?.close();
  }, [expanded]);

  const current = links.find(item => item.key === active);
  const select = key => event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    setExpanded(false);
    onSelect(key);
  };
  function toggle() {
    if (mobile) return setExpanded(false);
    setCompact(!compact);
    try { localStorage.setItem(preference, compact ? '0' : '1'); }
    catch { /* navigation still works without persisted preferences */ }
  }

  const nav = <nav className={`qh-nav${collapsed ? ' compact' : ''}`} aria-label="工作台导航">
    <div className="nav-brand">
      <a href="/" title="QueryHarness 首页" aria-label="QueryHarness 首页">
        <img src="/assets/queryharness.svg" alt="" width="32" height="32"/>
        {!collapsed && <span>QueryHarness</span>}
      </a>
      <button type="button" onClick={toggle} className="icon-btn"
        aria-label={mobile ? '关闭导航' : collapsed ? '展开导航' : '收起导航'}
        title={mobile ? '关闭导航' : collapsed ? '展开导航' : '收起导航'}>
        <MenuIcon mobile={mobile} open collapsed={collapsed}/>
      </button>
    </div>
    <div className="nav-groups">
      {GROUPS.map(([title, ids]) => {
        const items = ids.map(key => links.find(link => link.key === key)).filter(Boolean);
        return items.length > 0 && <div key={title} role="group" aria-label={title}>
          {!collapsed && <p>{title}</p>}
          {items.map(link => <a className="nav-item" key={link.key} href={link.href}
            aria-current={active === link.key ? 'page' : undefined} onClick={select(link.key)}
            aria-label={link.label} title={link.label}>{link.icon}{!collapsed && <span>{link.label}</span>}</a>)}
        </div>;
      })}
    </div>
    <div className="nav-account">
      <a href="#user" onClick={select('user')} className="nav-item" aria-label="用户设置"
         aria-current={active === 'user' ? 'page' : undefined} title={`${userName} · 用户设置`}>
        <img src={userAvatar || '/assets/default-avatar.svg'} alt="" width="28" height="28" />
        {!collapsed && <span>{userName}<small>用户设置</small></span>}
      </a>
      <button className="icon-btn" aria-label="退出登录" title="退出登录" onClick={onLogout}>{logoutIcon}</button>
    </div>
  </nav>;
  if (!mobile) return nav;
  return <>
    <div className="nav-mobile">
      <button type="button" className="icon-btn" aria-label="打开导航" aria-expanded={expanded}
        aria-controls="workspace-nav" onClick={() => setExpanded(true)}><MenuIcon mobile /></button>
      <a href="/"><img src="/assets/queryharness.svg" width="26" height="26" alt=""/>QueryHarness</a>
      <span>{current?.label}</span>
    </div>
    <dialog ref={drawer} id="workspace-nav" aria-label="工作台导航" onClose={() => setExpanded(false)}
      onClick={event => { if (event.target === event.currentTarget) setExpanded(false); }}>{nav}</dialog>
  </>;
}
