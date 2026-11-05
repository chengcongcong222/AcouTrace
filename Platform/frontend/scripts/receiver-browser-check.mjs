// Main-entry Chromium check. Real page controls, no mocked network responses.
import fs from "node:fs";
import assert from "node:assert/strict";
const evidenceDir = process.argv[2];
const target = (await (await fetch("http://127.0.0.1:9227/json/list")).json()).find(t => t.type === "page");
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener("open", resolve, {once:true}));
let sequence=0; const pending=new Map(), errors=[];
ws.addEventListener("message", e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")errors.push(m.params);
  if(pending.has(m.id)){const [ok,no]=pending.get(m.id);pending.delete(m.id);m.error?no(Error(JSON.stringify(m.error))):ok(m.result);}});
const send=(method,params={})=>new Promise((ok,no)=>{const id=++sequence;pending.set(id,[ok,no]);ws.send(JSON.stringify({id,method,params}));});
const evaluate=async expression=>{const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
const wait=async expression=>{for(let i=0;i<600;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw Error(`Timeout ${expression}`);};
const click=label=>evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===${JSON.stringify(label)}&&!e.disabled);if(!e)throw Error('Missing button');e.click()})()`);
const capture=async name=>{const r=await send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(`${evidenceDir}/${name}.png`,Buffer.from(r.data,"base64"));};
const report={method:"Chromium CDP on main 4182/8012, actual Worker, not human acceptance",errors};
try {
  await send("Page.enable");await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-test"});
  await wait("!!document.querySelector('.file-channels input')");
  await evaluate(`(()=>{const e=[...document.querySelectorAll('input')].find(e=>e.value==='文件传输测试');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,'接收器v2部署验证');e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  assert(await evaluate("[...document.querySelectorAll('select')].some(e=>e.selectedOptions[0].textContent.includes('时变跟踪'))"));
  const {root}=await send("DOM.getDocument");const {nodeId}=await send("DOM.querySelector",{nodeId:root.nodeId,selector:'input[type=file]'});
  await send("DOM.setFileInputFiles",{nodeId,files:[`${evidenceDir}/upload.bin`]});
  await wait("document.body.innerText.includes('200 字节 · 已保存')");
  await evaluate("[...document.querySelectorAll('.file-channels article')].find(e=>e.textContent.includes('Blue 1')).querySelector('input[type=checkbox]').click()");
  await click("检查配置");
  await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='开始文件传输测试'&&!e.disabled)");
  await capture("receiver-v2-settings");await click("开始文件传输测试");
  await wait("location.pathname.startsWith('/channel-tests/')");
  await wait("document.body.innerText.includes('执行完成')&&!document.body.innerText.includes('待接收')");
  const gid=await evaluate("location.pathname.split('/').pop()");
  const result=await(await fetch(`http://127.0.0.1:8012/file-experiments/${gid}`)).json();
  report.first=result;
  assert.equal(result.request.receiver_version,2);assert.equal(result.members[0].metrics.arrived_frames,2);
  assert.equal(result.members[0].metrics.crc_pass+result.members[0].metrics.crc_fail,2);
  const download=await fetch(`http://127.0.0.1:8012/file-experiments/${gid}/members/C01/download`);
  if(result.members[0].report.status === "Verified") {
    assert.deepEqual(Buffer.from(await download.arrayBuffer()),fs.readFileSync(`${evidenceDir}/upload.bin`));
  } else {
    assert.equal(download.status,400);
    assert(await evaluate("document.body.innerText.includes('不完整')"));
    report.download_check="Incomplete real-CIR reception correctly refuses complete-file download; not a performance pass";
  }
  await capture("receiver-v2-result");await click("按冻结配置重跑");
  await wait(`location.pathname!=="/channel-tests/${gid}"`);
  await wait("document.body.innerText.includes('执行完成')&&!document.body.innerText.includes('待接收')");
  const rid=await evaluate("location.pathname.split('/').pop()");
  const repeated=await(await fetch(`http://127.0.0.1:8012/file-experiments/${rid}`)).json();
  assert.equal(repeated.request.receiver_version,2);
  assert.deepEqual(repeated.members[0].metrics,result.members[0].metrics);report.repeated=repeated;
  assert.equal(errors.length,0);assert(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  report.passed=true;
} catch(e) {report.failure=String(e);throw e;}
finally {fs.writeFileSync(`${evidenceDir}/browser.json`,JSON.stringify(report,null,2));await send("Browser.close");ws.close();}
