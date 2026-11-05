// Browser-operated acceptance rehearsal; not a third-party/manual sign-off.
import fs from "node:fs";
import assert from "node:assert/strict";
const directory = process.argv[2];
fs.mkdirSync(directory, { recursive: true });
const tab = (await (await fetch("http://127.0.0.1:9227/json/list")).json()).find(t => t.type === "page");
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0; const pending = new Map(), errors = [];
ws.addEventListener("message", e => { const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params);
  if (pending.has(m.id)) { const [ok, no] = pending.get(m.id); pending.delete(m.id); m.error ? no(Error(JSON.stringify(m.error))) : ok(m.result); }
});
const send = (method, params = {}) => new Promise((ok, no) => { const i = ++id; pending.set(i, [ok, no]); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async expression => { const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw Error(JSON.stringify(r.exceptionDetails)); return r.result.value; };
const wait = async expression => { for (let i = 0; i < 450; i++) { if (await evaluate(expression)) return;
  await new Promise(r => setTimeout(r, 100)); } throw Error(`Timeout: ${expression}`); };
const click = text => evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===${JSON.stringify(text)}&&!e.disabled);if(!e)throw Error('Missing button');e.click()})()`);
const capture = async name => { const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${directory}/${name}.png`, Buffer.from(r.data, "base64")); };
const api = async path => { const r = await fetch("http://127.0.0.1:8012" + path); assert(r.ok, path); return r.json(); };

const kept = ['run-551facfd6c854ce1bf9b3bcf569f40e6','run-7b9ee254db3f43ea94e1424d4703fd57'];
const report = {method:'Chromium CDP, existing main 4182/8012; API readback verifies real results',errors};
const phase=process.argv[3]||'prepare';
const snapshot=async rid=>({result:await api(`/runs/${rid}/results`),events:await (await fetch(`http://127.0.0.1:8012/runs/${rid}/events`)).text()});
try {
 await send('Page.enable'); await send('Runtime.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
 if(phase==='prepare') {
  await send('Page.navigate',{url:'http://127.0.0.1:4182/cases'});
  await wait("document.body.innerText.includes('浅水五移动节点协同通信与方位融合')");
  assert(!(await evaluate('document.body.innerText')).includes('浅水四节点协同通信与融合'));
  await capture('case-after-cleanup');
  report.created=[];report.before={};
  for(let i=0;i<3;i++) {
   await send('Page.navigate',{url:`http://127.0.0.1:4182/runs/${kept[0]}`});
   await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='按原配置重新运行'&&!e.disabled)");
   await click('按原配置重新运行');
   await wait(`location.pathname.startsWith('/runs/')&&!location.pathname.endsWith('${kept[0]}')`);
   const rid=(await evaluate('location.pathname')).split('/').at(-1);
   for(let j=0;j<300;j++){if((await api(`/runs/${rid}`)).lifecycle==='Completed')break;await new Promise(r=>setTimeout(r,100));}
   const state=await api(`/runs/${rid}`);assert.equal(state.lifecycle,'Completed');
   report.created.push(rid);report.before[rid]=await snapshot(rid);
  }
  for(const rid of kept)report.before[rid]=await snapshot(rid);
 } else {
  const previous=JSON.parse(fs.readFileSync(`${directory}/prepare.json`));
  report.created=previous.created;
  for(const [rid,value] of Object.entries(previous.before)){if(phase==='resume-bulk'&&rid===previous.created[0]){assert.equal((await fetch(`http://127.0.0.1:8012/runs/${rid}`)).status,404);continue;}assert.deepEqual(await snapshot(rid),value);}
  report.exact_restart_restore=true;
  await send('Page.navigate',{url:'http://127.0.0.1:4182/runs'});
  await wait(`document.querySelectorAll('.run-record-table tbody tr').length===${phase==='resume-bulk'?4:5}`);
  await wait("document.body.innerText.includes('验收浅水环境')");
  const text=await evaluate('document.body.innerText');
  assert(!kept.some(rid=>text.includes(rid)));assert(!text.includes('场景 / 环境版本'));assert(!text.includes('Completed'));
  await capture('history-before-delete');
  const first=report.created[0];
  if(phase!=='resume-bulk') {
  await evaluate(`(()=>{const row=document.querySelector('.run-record-table a[href="/runs/${first}"]').closest('tr');[...row.querySelectorAll('button')].find(e=>e.textContent==='删除').click()})()`);
  await wait("!!document.querySelector('[role=dialog]')");await click('取消');
  assert.equal((await api('/runs')).length,5);
  await evaluate(`(()=>{const row=document.querySelector('.run-record-table a[href="/runs/${first}"]').closest('tr');[...row.querySelectorAll('button')].find(e=>e.textContent==='删除').click()})()`);
  await wait("!!document.querySelector('[role=dialog]')");await click('确认删除');
  await wait("document.querySelectorAll('.run-record-table tbody tr').length===4");
  }
  for(const rid of report.created.slice(1)) await evaluate(`document.querySelector('.run-record-table a[href="/runs/${rid}"]').closest('tr').querySelector('input[type=checkbox]').click()`);
  await click('删除所选');await wait("!!document.querySelector('[role=dialog]')");await click('确认删除');
  await wait("document.querySelectorAll('.run-record-table tbody tr').length===2");
  assert.deepEqual((await api('/runs')).map(r=>r.run_id),kept);
  for(const rid of report.created)assert.equal((await fetch(`http://127.0.0.1:8012/runs/${rid}/results`)).status,404);
  for(const rid of kept)assert.deepEqual(await snapshot(rid),previous.before[rid]);
  await capture('history-cleaned');
  report.single_and_bulk_delete=true;
 }
 assert.deepEqual(errors,[]);report.passed=true;
} catch(error){report.failure=String(error);await capture(`failure-${phase}`);throw error;}
finally{fs.writeFileSync(`${directory}/${phase}.json`,JSON.stringify(report,null,2));ws.close();}
