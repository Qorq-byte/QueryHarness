import React, { useState, useEffect, useLayoutEffect, useRef } from 'react';
import { completeResponse, progressEvent, queryBody } from './query.mjs';
import { QueryAnswer } from './QueryAnswer.jsx';
import { History, useHistory } from './History.jsx';
import { defaultOptions, useSources, Readiness, ScopeSelect, QueryOptions, QueryProgress, SourceErrors } from './QueryControls.jsx';

const newId = () => Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
const suggestions = [
  ['查看数据表','列出当前数据库中的所有表名'],
  ['按月汇总','按月统计今年的订单数与销售总额'],
  ['分析排名','查询订单数最多的前 10 位用户'],
];

function Welcome({ userName, fill, onConnect, hasSources }) {
  return <section className="welcome">
    <img src="/assets/queryharness.svg" width="48" height="48" alt=""/>
    <p>{userName}，你好</p>
    <h1>想从数据里了解什么？</h1>
    <span>描述问题，查看生成的 SQL、检查依据和查询结果。</span>
    <div className="suggestions">
      {suggestions.map(([label, text]) => <button key={label} type="button" onClick={() => fill(text)}>
        <strong>{label}<span aria-hidden="true">↗</span></strong>
        <span>{text}</span>
      </button>)}
    </div>
    {hasSources === false && <div className="qh-row muted">暂无数据源，可在查询选项中补充表结构生成 SQL。
      {onConnect && <button className="subtle-action" onClick={onConnect}>连接数据库 ↗</button>}
    </div>}
  </section>;
}

export function ChatPanel({ maintenance, api, active, userName, onSendToWorkbench, historyKey, tenantWorkspace, onConnect }) {
  const [turns, setTurns] = useState([]);
  const [input, setInput] = useState('');
  const [panel, setPanel] = useState('');
  const [progress, setProgress] = useState();
  const [options, setOptions] = useState(defaultOptions);
  const [notice, setNotice] = useState('');
  const request = useRef();
  const conversation = useRef({ id:newId(), sessionId:'' });
  const composer = useRef();
  const feed = useRef();
  const currentTurn = useRef();
  const history = useHistory(historyKey);
  const sources = useSources(api, active, tenantWorkspace);
  const agent = sources.agents.value?.find(item => item.name === options.agent);
  const db = sources.databases.value?.find(item => item.db_id === options.database);
  const set = values => setOptions(previous => ({ ...previous, ...values }));
  const busy = !!progress;
  const plan = agent ? agent.label || agent.name : options.plan;
  const canExecute = agent ? agent.enable_execution : options.plan !== 'explore';
  const execute = Boolean(canExecute && options.execute);
  const last = turns.at(-1);
  const closePanel = () => setPanel('');
  const fill = text => { setInput(text); composer.current?.focus(); };
  const selectionMissing = (options.database && !sources.databases.loading &&
    !(options.agent ? agent?.database_ids.includes(options.database) : db))
    || (options.agent && !sources.agents.loading && !agent)
    || (!options.agent && ((options.domain && !sources.domains.loading && !sources.domains.value?.some(d => d.name === options.domain))
      || (options.model && !sources.models.loading && !sources.models.value?.some(m => m.model === options.model))
      || (!['auto','request_query'].includes(options.plan) && !sources.plans.loading && !sources.plans.value?.some(p => p.id === options.plan))));
  const ready = !selectionMissing && !sources.databases.loading && !sources.databases.error &&
    !(options.agent && sources.agents.loading) && !(options.model && sources.models.loading) &&
    !(options.domain && sources.domains.loading) && !(options.plan !== 'request_query' && sources.plans.loading);

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => { if (!active) closePanel(); }, [active]);
  useLayoutEffect(() => {
    if (!active || !composer.current) return;
    const element = composer.current;
    element.style.height = 'auto';
    element.style.height = Math.min(element.scrollHeight + 2, 165, window.innerHeight * .23) + 'px';
  }, [input, active]);
  useLayoutEffect(() => {
    if (!active || !feed.current) return;
    if (currentTurn.current) {
      feed.current.scrollTop = currentTurn.current.offsetTop - 10;
    } else feed.current.scrollTop = 0;
  }, [turns,active]);

  function stop(showNotice = true) {
    request.current?.abort();
    request.current = null;
    setProgress(null);
    setNotice(showNotice ? '已取消查询，可编辑问题后重试。' : '');
    if (showNotice && last?.pending) {
      setTurns(items => items.slice(0,-1));
      fill(last.text);
    }
  }

  function openConversation(entry) {
    stop(false);
    conversation.current = { id:entry && !entry.legacy ? entry.id : newId(), sessionId:entry?.sessionId || '' };
    setTurns(entry?.turns || []);
    setInput(entry && !entry.turns.length ? entry.queryText : '');
    setOptions(old => ({ ...old, ddl:'', notes:'' }));
    closePanel();
    composer.current?.focus();
  }

  async function submit(text) {
    const question = text.trim();
    if (!question || request.current || !ready) return;
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    const context = conversation.current;
    const turn = { text:question, database:options.database, agent:agent?.label, id:newId() };
    const recent = turns.slice(-39);
    setTurns([...recent,{ ...turn, pending:true }]);
    setInput('');
    setProgress({ stages:[] });
    setNotice('');
    closePanel();
    try {
      let domain = agent?.domain || options.domain;
      let data;
      if (agent) {
        const response = await api.querySubagent(agent.name, {
          nl_text:question, database:options.database, execute,
        }, signal);
        if (!response?.data) throw new Error(response?.errors?.join('，') || '子 Agent 未返回结果');
        data = completeResponse(response.data);
      } else {
        if (!domain && maintenance && !tenantWorkspace) domain = 'default';
        if (!domain) {
          try {
            const detected = await api.detectDomain(question, signal);
            domain = detected.recommendation || (tenantWorkspace ? '' : 'default');
          } catch (error) {
            if (signal.aborted) return;
            domain = tenantWorkspace ? '' : 'default';
            turn.detectionWarning = '自动识别领域失败，已使用默认范围。';
          }
        }
        if (signal.aborted) return;
        const body = queryBody({ ...options, text:question, domain, execute,
          sessionId:context.sessionId, dialect:db?.db_type || options.dialect });
        const result = await api.queryStream(body, (event, value) => {
          if (request.current === controller) setProgress(previous => progressEvent(previous || {},event,value));
        }, signal);
        data = completeResponse(result);
      }
      if (signal.aborted) return;
      if (!agent && data.session_id) context.sessionId = data.session_id;
      const updated = [...recent,{ ...turn,data,domain }];
      setTurns(updated);
      history.save(context.id, updated, context.sessionId);
    } catch (error) {
      if (!signal.aborted) setTurns([...recent,{ ...turn,error:error.message || '无法取得结果' }]);
    } finally {
      if (request.current === controller) { request.current = null; setProgress(null); }
    }
  }

  const ask = () => submit(input);
  const retry = turn => submit(turn.text);
  const inputAttributes = {
    value:input, maxLength:10000, rows:1,
    onChange:event => setInput(event.target.value),
    onKeyDown:event => {
      if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        if (!busy) ask();
      }
    },
  };

  return <section className="query-pane">
    <header className="query-heading">
      <div className="qh-row"><h2>智能查询</h2><Readiness sources={sources} tenant={tenantWorkspace}/></div>
      <div className="qh-row">
        <button className="btn-outline" title="历史查询" aria-haspopup="dialog" onClick={() => setPanel('history')}>
          <svg width="16" height="16" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8" fill="none" aria-hidden="true">
            <path d="M3 12a9 9 0 1 1 2.6 6.4M3 6v6h6M12 7v5l3 2"/>
          </svg>历史查询</button>
        <button className="btn-dark" title="新建对话" onClick={() => openConversation()}>＋ 新建对话</button>
      </div>
    </header>
    <div className="turn-feed" ref={feed}>
      {!turns.length && <Welcome userName={userName} fill={fill} onConnect={onConnect} hasSources={sources.databases.value && sources.databases.value.length > 0}/>}
      {turns.map((turn, index) => <article className="turn msg-enter" ref={index === turns.length - 1 ? currentTurn : null}
          key={turn.id || turn.data?.query_id || index}>
        <div className="question">
          <p>{turn.text}</p>
          <button className="subtle-action" disabled={busy} onClick={() => fill(turn.text)}>编辑问题</button>
        </div>
        {turn.detectionWarning && <p className="notice warn">{turn.detectionWarning}</p>}
        {turn.pending && progress && <QueryProgress progress={progress} cancel={() => stop()}/>}
        {turn.error && <p className="notice error" role="alert">查询失败 · {turn.error}</p>}
        {turn.data && <QueryAnswer api={api} turn={turn} onSendToWorkbench={onSendToWorkbench} allowFeedback={!tenantWorkspace && !maintenance}/>}
        {(turn.error || turn.data?.status === 'failed') && <div>
          <button className="btn-outline" disabled={busy || !ready} onClick={() => retry(turn)}>重新查询</button>
        </div>}
      </article>)}
    </div>
    <div className="query-dock">
      <SourceErrors sources={sources}/>
      {(notice || history.error) && <p className="notice" role="status">{notice || history.error}</p>}
      {selectionMissing && <p role="alert" className="notice warn">
        已选的数据源、领域、模型或工作流当前不可用。
        <button className="subtle-action" onClick={() => set(defaultOptions)}>重置查询选项</button>
      </p>}
      {(plan !== 'request_query' || options.domain || options.model || options.ddl || options.notes) &&
        <p className="query-context">
          {[plan, !agent && options.domain, !agent && options.model, !agent && (options.ddl || options.notes) && '附有表结构说明'].filter(Boolean).join(' · ')}
        </p>}
      <div className="composer">
        <textarea ref={composer} aria-label="数据问题" placeholder="描述你的数据问题…" {...inputAttributes}/>
        <div className="composer-tools">
          <ScopeSelect {...{sources,options,set,agent}} disabled={busy}/>
          <button className="subtle-action" title="查询选项" aria-haspopup="dialog" onClick={() => setPanel('options')} disabled={busy}>
            <svg height="16" width="16" stroke="currentColor" fill="none" viewBox="0 0 24 24" strokeWidth="1.8" aria-hidden="true">
              <path d="M3 7h4m5 0h9M3 17h10m5 0h3"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/>
            </svg>选项</button>
          <label className="execute-toggle">
            <input type="checkbox" checked={execute} disabled={busy || !canExecute || (!agent && options.plan === 'reflection')}
              onChange={event => set({execute:event.target.checked})}/>只读执行</label>
          <span className="flex-1"/>
          {!!input && <button className="icon-btn" aria-label="清空问题" title="清空问题" onClick={() => fill('')}>×</button>}
          {busy ? <button type="button" className="send-btn" aria-label="停止当前请求" title="停止" onClick={() => stop()}>
            <svg height="18" width="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><rect x="4" y="4" width="12" height="12" rx="2"/></svg>
          </button> : <button type="button" className="send-btn" aria-label="发送查询" title="发送" onClick={ask} disabled={!input.trim() || !ready}>
            <svg height="21" width="21" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7"/></svg>
          </button>}
        </div>
      </div>
      <div className="composer-hint"><span>{execute ? '按所选范围执行只读查询' : '仅生成，不执行 SQL'}</span>
        <span>{input.length > 9000 && `${input.length} / 10000 · `}Enter 发送 · Shift + Enter 换行</span></div>
    </div>
    {panel === 'options' && <QueryOptions {...{sources, options, set, agent}} tenant={tenantWorkspace} onClose={closePanel}/>}
    {panel === 'history' && <History history={history} onLoad={openConversation} onClose={closePanel}/>}
  </section>;
}
