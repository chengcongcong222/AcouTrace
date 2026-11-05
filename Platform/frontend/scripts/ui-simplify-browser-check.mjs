// Read-only live-service checks; unsaved edits are deliberately never submitted.
import fs from "node:fs";
import assert from "node:assert/strict";
const out = process.argv[2];
const target = (await (await fetch("http://127.0.0.1:9228/json/list")).json()).find(t => t.type === "page");
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, {once:true}));
let next = 0;
const pending = new Map(), errors = [], checks = [];
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params);
  if (m.method === "Page.javascriptDialogOpening") void send("Page.handleJavaScriptDialog", {accept:true});
  if (pending.has(m.id)) {const [ok,no] = pending.get(m.id); pending.delete(m.id); m.error ? no(Error(JSON.stringify(m.error))) : ok(m.result);}
});
const send = (method,params={}) => new Promise((ok,no)=>{const id=++next; pending.set(id,[ok,no]);ws.send(JSON.stringify({id,method,params}));});
const evaluate = async expression => {const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
const wait = async expression => {for(let i=0;i<200;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw Error(`Timeout ${expression}`);};
const click = name => evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===${JSON.stringify(name)} && e.getClientRects().length); if(!e)throw Error('Missing button '+${JSON.stringify(name)});e.click()})()`);
const select = (label,value) => evaluate(`(()=>{const e=document.querySelector('select[aria-label="${label}"]');e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('change',{bubbles:true}))})()`);
const shot = async name => {const r=await send("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});fs.writeFileSync(`${out}/${name}.png`,Buffer.from(r.data,"base64"));};
try {
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/experiment"});
  await wait("!!document.querySelector('select[aria-label=物理层实现]')");
  assert(await evaluate("!document.body.innerText.includes('信道资源 / 实验环境') && !document.body.innerText.includes('研究设置') && !document.body.innerText.includes('执行方式') && !document.body.innerText.includes('通信接收')"));
  await evaluate("(()=>{const e=document.querySelector('.experiment-control-panel input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,'切换保留测试-不保存');e.dispatchEvent(new Event('input',{bubbles:true}))})()");
  await evaluate("document.querySelector('button[aria-label=实录信道通信]').click()");
  await wait("!!document.querySelector('.recorded-experiment-page')");
  assert(await evaluate("!document.querySelector('[role=alertdialog]')"));
  await evaluate("document.querySelector('button[aria-label=几何声场网络]').click()");
  assert(await evaluate("document.querySelector('.experiment-control-panel input').value==='切换保留测试-不保存'"));
  await click("物理模式");
  assert(await evaluate("document.querySelector('select[aria-label=物理层实现]').value==='Both'"));
  await shot("workbench");
  checks.push("No duplicate Bellhop environment/mode controls; direct tabs; switch types without modal, unsaved name preserved; A+B default visible in physical mode");
  const groups=await(await fetch("http://127.0.0.1:8012/run-groups")).json();
  const pair=groups.find(g=>!g.archived && g.members.length===2 && g.members.every(m=>m.result) && g.members.some(m=>m.member==='A'));
  assert(pair,"Live completed A/B pair required");
  const a=pair.members.find(m=>m.member==='A'),b=pair.members.find(m=>m.member==='B');
  await send("Page.navigate",{url:`http://127.0.0.1:4182/runs/${a.run_id}?group=${pair.group_id}`});
  await wait("!!document.querySelector('select[aria-label=查看运行模式]')");
  await select("查看运行模式",b.run_id);
  await wait(`location.pathname.endsWith('${b.run_id}') && !!document.querySelector('select[aria-label=查看运行模式]')`);
  await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='查看结果'&&!e.disabled)");
  await shot("runtime-b");
  await click("查看结果");
  await wait("!!document.querySelector('select[aria-label=结果模式]')");
  await select("结果模式",a.run_id);
  await wait(`document.querySelector('select[aria-label=结果模式]').value==='${a.run_id}'`);
  assert(await evaluate(`location.pathname.endsWith('${b.run_id}')`));
  await shot("result-a");
  checks.push("Actual retained A/B pair: runtime switched A→B; result drawer switched B→A without changing underlying runtime; no new simulation");
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-test"});
  await wait("document.body.innerText.includes('当前仅安装 1 个 CIR')");
  await shot("file-cir-availability");
  checks.push("File workbench reports one installed CIR; does not imply a second real resource exists");
  const data=await(await fetch("http://127.0.0.1:8012/file-experiments/group-67dd7f4bb7294400b84aa9c4ac6be586")).json();
  const m=data.members[0];
  assert.equal(m.metrics.arrived_frames,65); assert.equal(m.metrics.crc_fail,65);
  assert(m.receptions.length===65 && m.receptions.every(e=>e.waveform.noise_power_relative===0));
  fs.writeFileSync(`${out}/file-failure-summary.json`,JSON.stringify({group:data.group_id,filename:data.request.filename,plan:data.plan,metrics:m.metrics,all_65_noise_powers_zero:true},null,2));
  assert.equal(errors.length,0);
  fs.writeFileSync(`${out}/browser.json`,JSON.stringify({method:"Chromium CDP automation on main 4182; no API writes; not human sign-off",checks,errors,passed:true},null,2));
} catch(e) {fs.writeFileSync(`${out}/browser-failure.json`,JSON.stringify({error:String(e),errors,checks},null,2));throw e;}
finally {ws.close();}
