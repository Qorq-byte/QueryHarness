// Exercise the imported runtime, including byte splits and failures after headers.
import assert from 'node:assert/strict';
import { buildSync } from 'esbuild';
import { createRequire } from 'node:module';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { readQueryEvents, requestJSON, streamQuery } from './workspace/transport.mjs';
import {
  candidateGroups, completeResponse, feedbackBody, feedbackReceipt, historyEntry, loadEntries,
  legacyEntries, progressEvent, queryBody, remember,
} from './workspace/query.mjs';
import { columnNames, displayValue, serializeRows } from './workspace/results.mjs';
import { connectionParams, publicProfile } from './workspace/connections.mjs';

function splitResponse(text) {
  const bytes = new TextEncoder().encode(text);
  return new Response(new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  }), { headers:{'Content-Type':'text/event-stream; charset=utf-8'} });
}
const done = {status:'completed',query_id:'q1',primary_sql:'SELECT 1'};
const stream = ': heartbeat\r\nevent: stage\r\ndata: {"stage":"解析",\r\ndata: "status":"started"}\r\n\r\n' +
  'event: done\r\ndata: ' + JSON.stringify(done);
const events = [];
const actual = await readQueryEvents(splitResponse(stream), (...args) => events.push(args));
assert.deepEqual(completeResponse(actual), done);
assert.deepEqual(events, [['stage',{stage:'解析',status:'started'}]]);
assert.throws(() => completeResponse({status:'completed', query_id:'q1'}));
assert.throws(() => completeResponse({...done,query_id:''}));
await assert.rejects(readQueryEvents(new Response('html')), {code:'INVALID_STREAM'});
await assert.rejects(readQueryEvents(splitResponse('event: done\ndata: []\n\n')), {code:'INVALID_STREAM'});
await assert.rejects(readQueryEvents(splitResponse('event: done\ndata: {')), SyntaxError);
await assert.rejects(readQueryEvents(splitResponse('event: error\ndata: {"message":"终止"}\n\n'), () => {}),
  {code:'INCOMPLETE_STREAM',message:'终止'});
const original = globalThis.fetch;
try {
  let sent = 0;
  globalThis.fetch = async (path,options) => {
    sent++;
    assert.equal(path,'/api/v1/query/stream');
    assert.equal(options.headers.Authorization,'Bearer fixture');
    assert.deepEqual(JSON.parse(options.body), {nl_text:'测试'});
    return splitResponse('event: stage\ndata: {"stage":"parse"}\n\n');
  };
  await assert.rejects(streamQuery({nl_text:'测试'}, () => {}, {headers:{Authorization:'Bearer fixture'}}),
    {code:'INCOMPLETE_STREAM'});
  assert.equal(sent,1,'Never replay as a JSON query');
  let unauthorized = 0;
  globalThis.fetch = async () => new Response('{"detail":{"message":"登录超时","code":"EXPIRED"}}',{status:401});
  await assert.rejects(requestJSON('/private',{onUnauthorized:()=>unauthorized++}),{status:401,code:'EXPIRED'});
  assert.equal(unauthorized,1);
  globalThis.fetch = async () => new Response('not JSON');
  await assert.rejects(requestJSON('/invalid'), {code:'INVALID_RESPONSE'});
  globalThis.fetch = async () => { throw new TypeError('offline'); };
  await assert.rejects(requestJSON('/offline'), {code:'API_OFFLINE'});
  const delayed = signal => new Promise((_, reject) => {
    const abort = () => reject(signal.reason);
    if (signal.aborted) abort();
    else signal.addEventListener('abort',abort,{once:true});
  });
  for (const afterHeaders of [true,false]) {
    globalThis.fetch = async (_, {signal}) =>
      afterHeaders ? {ok:true,json:()=>delayed(signal)} : delayed(signal);
    await assert.rejects(requestJSON('/slow',{timeout:12}), {code:'API_TIMEOUT'});
    const controller = new AbortController();
    const pending = requestJSON('/cancel',{signal:controller.signal});
    controller.abort();
    await assert.rejects(pending,{name:'AbortError'});
  }
} finally { globalThis.fetch = original; }

const next = progressEvent({ db:'a', preview:'stale', states:{execute:'已完成'} },'stage',
  {db_id:'b', stage:'parse',status:'started'});
assert.deepEqual(next.states,{parse:'进行中'});
assert.equal(next.preview,'');
assert.equal(queryBody({plan:'explore',execute:true,text:'tables'}).execute,false);
assert.throws(()=>queryBody({plan:'reflection',text:'x',database:'a',execute:false}));
assert.throws(()=>queryBody({plan:'candidate_review',text:'x'}));
assert.equal(queryBody({plan:'auto',text:'x'}).auto_plan,true);
assert.equal(candidateGroups({candidates:[{db_id:'a'},{db_id:'a'},{db_id:'b'}]}).length,2);
const turn = {text:'查询',data:{...done,execution:{rows:[{v:'private-result'}]},session_id:'s'}};
assert.throws(()=>feedbackBody(turn,'SELECT 1',3,'SELECT 1 '));
assert.equal(feedbackBody(turn,'SELECT 1',3,'SELECT 2').sql_final,'SELECT 2');
assert.throws(()=>feedbackReceipt({status:'ok'}));
assert.equal(feedbackReceipt({status:'recorded',persisted:false,learning:true}).ok,false);
assert.equal(feedbackReceipt({status:'recorded',persisted:true,learning:true}).ok,true);
const entry = historyEntry('id', Array(15).fill(turn),'s');
assert.equal(entry.turns.length,10);
assert(!JSON.stringify(entry).includes('private-result'));
assert.equal(remember(Array.from({length:55}, (_,i)=>({id:String(i)})),entry).length,50);
assert.throws(()=>remember([],{...entry,queryText:'x'.repeat(901000)}));
const storage = { getItem:key => key === 'me' ? JSON.stringify([entry]) : null };
assert.deepEqual(loadEntries(storage,'other'),[]);
assert.equal(loadEntries(storage,'me')[0].turns.length,10);
const old = legacyEntries({getItem:()=>JSON.stringify([{queryText:'查询', messages:[
  {kind:'result',queryId:'legacy',execution:turn.data.execution}]}])},'old');
assert.equal(old[0].turns[0].data.execution.row_count,1);
assert(!JSON.stringify(old).includes('private-result'));
const profile = connectionParams('mysql',' db ',{host:'localhost',port:3306,user:'u',password:'private'});
assert.equal(profile.config.password,'private');
assert(!Object.hasOwn(publicProfile(profile).config,'password'));
assert.throws(()=>connectionParams('postgresql','db',{host:'localhost',port:65536}));
assert.throws(()=>connectionParams('trino','db',{host:'localhost',user:'u',port:8080,database:'bad'}));
assert.equal(displayValue(null),'NULL');
assert.notEqual(displayValue(''),displayValue(null));
assert.deepEqual(columnNames([[1,2]]),['col_1','col_2']);
assert.equal(serializeRows([{b:-5,a:' +1'},{b:null,a:'"quoted"'}],['a','b']),
  '"a","b"\r\n"\' +1","-5"\r\n"""quoted""","NULL"');
assert.equal(serializeRows([['=a','b\nc']],['a','b'],'\t'),"a\tb\r\n'=a\tb c");

// Run the real React table with a long result. Server render must stay bounded.
const bundle = buildSync({entryPoints:['frontend_design/workspace/Results.jsx'],bundle:true,
  write:false, format:'cjs', platform:'node', packages:'external'});
const built = {exports:{}};
new Function('module','require',bundle.outputFiles[0].text)(built,createRequire(import.meta.url));
const table = rows => renderToStaticMarkup(createElement(built.exports.ResultTable, {rows,truncated:true}));
const markup = table(Array.from({length:10000},(_,i)=>({a:i,b:'<script>',c:'长'.repeat(150)})));
assert.equal((markup.match(/<tr>/g)||[]).length,26);
assert(markup.includes('结果已截断') && markup.includes('1–25 / 10000'));
assert(markup.includes('<details>') && !markup.includes('<script>'));
assert(table([]).includes('结果为 0 行'));
assert(table(null).includes('没有收到有效的结果集'));
console.log('[PASS] JSON/SSE, cancellation, query state, feedback, history, connection profiles, CSV and React pagination');
