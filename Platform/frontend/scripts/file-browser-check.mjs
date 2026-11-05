// Chromium CDP; real rendered controls, no API writes or response interception.
import fs from "node:fs";
import assert from "node:assert/strict";
const root = process.argv[2], evidenceDir = process.argv[3];
const base = "http://127.0.0.1:4197";
const target = (await (await fetch("http://127.0.0.1:9227/json/list")).json()).find(t => t.type === "page");
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener("open", resolve, {once: true}));
let sequence = 0;
const pending = new Map(), errors = [];
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params);
  if (pending.has(m.id)) {const [ok, no] = pending.get(m.id); pending.delete(m.id); m.error ? no(Error(JSON.stringify(m.error))) : ok(m.result);}
});
const send = (method, params={}) => new Promise((ok,no) => {const id=++sequence; pending.set(id,[ok,no]); ws.send(JSON.stringify({id,method,params}));});
const evaluate = async expression => {
  const r = await send("Runtime.evaluate", {expression, returnByValue:true, awaitPromise:true});
  if (r.exceptionDetails) throw Error(JSON.stringify(r.exceptionDetails));
  return r.result.value;
};
const wait = async expression => {
  for(let i=0;i<400;i++){if(await evaluate(expression))return; await new Promise(r=>setTimeout(r,100));}
  throw Error(`Timeout: ${expression}\n${await evaluate("document.body.innerText")}`);
};
const click = label => evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===${JSON.stringify(label)}&&!e.disabled);if(!e)throw Error('Missing button');e.click()})()`);
const capture = async name => {
  const r = await send("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
  fs.writeFileSync(`${evidenceDir}/${name}.png`, Buffer.from(r.data,"base64"));
};
const evidence = {executed_by:"Chromium CDP automation, page controls → API → actual ns-3 Worker; not human acceptance", checks:[], errors};
try {
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1440,height:1050,deviceScaleFactor:1,mobile:false});
  await send("Page.navigate",{url:`${base}/workspace/channel-test`});
  await wait("!!document.querySelector('.file-channels input')");
  const {root:document} = await send("DOM.getDocument");
  const {nodeId} = await send("DOM.querySelector",{nodeId:document.nodeId,selector:'input[type="file"]'});
  await send("DOM.setFileInputFiles",{nodeId,files:[`${root}/upload.bin`]});
  await wait("document.body.innerText.includes('200 字节 · 已保存')");
  await evaluate("document.querySelectorAll('.file-channels input[type=checkbox]').forEach(e=>e.click())");
  await wait("document.querySelectorAll('.file-channels input[type=number]').length===2");
  await evaluate(`(()=>{const e=document.querySelector('.file-channels input[type=number]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,99);e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await click("检查配置");
  await wait("!!document.querySelector('[role=alert]')");
  assert(await evaluate("document.body.innerText.includes('200 字节 · 已保存')"));
  await evaluate(`(()=>{const e=document.querySelector('.file-channels input[type=number]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,0);e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await click("检查配置");
  await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='开始文件传输测试'&&!e.disabled)");
  await capture("file-workbench");
  evidence.checks.push("Upload binary, select synthetic control + official Blue, reject insufficient coverage, correct while retaining input");
  await click("开始文件传输测试");
  await wait("location.pathname.startsWith('/channel-tests/')");
  await wait("document.body.innerText.includes('执行完成') && !document.body.innerText.includes('待接收')");
  const gid = await evaluate("location.pathname.split('/').pop()");
  const result = await (await fetch(`${base}/file-experiments/${gid}`)).json();
  assert.equal(result.state,"Completed");
  const control = result.members.find(m=>m.channel.includes("identity"));
  assert.equal(control.report.status,"Verified");
  const content = Buffer.from(await (await fetch(`${base}/file-experiments/${gid}/members/${control.member}/download`)).arrayBuffer());
  assert.deepEqual(content,fs.readFileSync(`${root}/upload.bin`));
  const blue = result.members.find(m=>!m.channel.includes("identity"));
  assert.equal(blue.metrics.arrived_frames,2);
  evidence.first = result;
  evidence.checks.push("Actual multi-CIR batch; identity control file byte-for-byte equal; Blue outcomes preserved independently");
  await capture("file-results");
  await click("按冻结配置重跑");
  await wait(`location.pathname!=="/channel-tests/${gid}"`);
  await wait("document.body.innerText.includes('执行完成') && !document.body.innerText.includes('待接收')");
  const repeated = await (await fetch(`${base}/file-experiments/${await evaluate("location.pathname.split('/').pop()")}`)).json();
  assert.deepEqual(repeated.members.map(m=>m.report), result.members.map(m=>m.report));
  assert.deepEqual(repeated.members.map(m=>m.metrics), result.members.map(m=>m.metrics));
  evidence.checks.push("Frozen rerun through page, receive reports and measured bit counts unchanged");
  for (const width of [1280,1440,1920]) {
    await send("Emulation.setDeviceMetricsOverride",{width,height:1000,deviceScaleFactor:1,mobile:false});
    assert(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  }
  evidence.checks.push("No page-level horizontal overflow at 1280/1440/1920; no JavaScript exceptions");
  assert.equal(errors.length,0);
  evidence.passed = true;
} catch(e) {evidence.failure=String(e); throw e;}
finally {fs.writeFileSync(`${evidenceDir}/browser.json`,JSON.stringify(evidence,null,2));ws.close();}
