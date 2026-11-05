// Actual main-entry browser operation, not mocked data or manual sign-off.
import fs from "node:fs";
import assert from "node:assert/strict";
const directory=process.argv[2];
const postRestart=process.argv.includes("--post-restart");
const tab=(await(await fetch("http://127.0.0.1:9227/json/list")).json()).find(t=>t.type==="page");
const ws=new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener("open",r,{once:true}));
let id=0;const pending=new Map(),errors=[];
ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")errors.push(m.params);
  if(pending.has(m.id)){const [ok,no]=pending.get(m.id);pending.delete(m.id);m.error?no(Error(JSON.stringify(m.error))):ok(m.result);}});
const send=(method,params={})=>new Promise((ok,no)=>{const i=++id;pending.set(i,[ok,no]);ws.send(JSON.stringify({id:i,method,params}));});
const evaluate=async expression=>{const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
const wait=async expression=>{for(let i=0;i<600;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw Error(`Timeout: ${expression}`);};
const click=label=>evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===${JSON.stringify(label)}&&!e.disabled);if(!e)throw Error('Missing button '+${JSON.stringify(label)});e.click()})()`);
const select=(label,value)=>evaluate(`(()=>{const e=[...document.querySelectorAll('label')].find(e=>e.textContent.startsWith(${JSON.stringify(label)})).querySelector('select');Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(e,${JSON.stringify(value)});e.dispatchEvent(new Event('change',{bubbles:true}))})()`);
const capture=async name=>{const r=await send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(`${directory}/${name}.png`,Buffer.from(r.data,"base64"));};
const report={method:"Chromium CDP, actual 4182/8012 main entry; automated, not manual acceptance",errors};
try {
  await send("Page.enable");await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
  if(postRestart) {
    const previous=JSON.parse(fs.readFileSync(`${directory}/browser.json`,"utf8"));
    await send("Page.navigate",{url:`http://127.0.0.1:4182/channel-tests/${previous.text.group_id}`});
    await wait("document.querySelector('.file-hero [role=status]')?.textContent.startsWith('执行完成')");
    await evaluate("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('接收与校验详情')).click()");
    await click("预览已校验的接收内容");await wait("!!document.querySelector('pre.file-safe-preview')");
    assert.equal(await evaluate("document.querySelector('pre.file-safe-preview').textContent"),'水声测试 ABC 123');
    await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-analysis"});
    await wait("[...document.querySelectorAll('option')].some(e=>e.textContent.includes('Blue 1'))");
    const changeStart=value=>evaluate(`(()=>{const e=[...document.querySelectorAll('label')].find(e=>e.textContent.startsWith('起点')).querySelector('input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,${JSON.stringify(String(value))});e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
    await changeStart(100);await click("开始分析");await wait("document.body.innerText.includes('请缩短分析时长')");
    assert.equal(await evaluate("[...document.querySelectorAll('label')].find(e=>e.textContent.startsWith('起点')).querySelector('input').value"),"100");
    await changeStart(0);await click("开始分析");await wait("!!document.querySelector('.channel-heatmap canvas')");
    assert.equal(errors.length,0);report.passed=true;report.savedTextReopened=true;report.coverageErrorRecovered=true;
    await capture("channel-analysis-post-restart");
  } else {
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-analysis"});
  await wait("[...document.querySelectorAll('option')].some(e=>e.textContent.includes('Blue 1'))");
  await select("示例信号","Chirp");await click("开始分析");
  await wait("!!document.querySelector('.channel-heatmap canvas')");
  assert(await evaluate("!document.body.innerText.includes('源文件 SHA')"));
  await capture("channel-analysis-response");
  await click("功率时延分布");await capture("channel-analysis-profile");
  await click("示例信号回放");await capture("channel-analysis-probe");
  await select("实录信道","uwa-yellow-6-element-0");await click("开始分析");
  await wait("document.body.innerText.includes('波形采样率') && !document.body.innerText.includes('正在校验与分析')");
  await click("时变响应");await capture("channel-analysis-yellow6");
  report.widths=[];
  for(const width of [1600,1280,1000,800,390]) {
    await send("Emulation.setDeviceMetricsOverride",{width,height:1000,deviceScaleFactor:1,mobile:false});
    const overflow=await evaluate("document.documentElement.scrollWidth>innerWidth");
    report.widths.push({width,overflow});assert(!overflow,`overflow ${width}`);
  }
  await send("Emulation.setDeviceMetricsOverride",{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
  await evaluate("document.querySelector('a[href=\"/workspace/channel-test\"]').click()");
  await wait("!!document.querySelector('.file-channels input')");
  await click("输入文字");
  await evaluate(`(()=>{const e=document.querySelector('textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,'水声测试 ABC 123');e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await click("使用这段文字");await wait("document.body.innerText.includes('文字测试.txt') && document.body.innerText.includes('已保存')");
  await evaluate("[...document.querySelectorAll('.file-channels article')].find(e=>e.textContent.includes('Blue 1')).querySelector('input[type=checkbox]').click()");
  await click("检查配置");await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='开始文件传输测试'&&!e.disabled)");
  await capture("file-text-input");await click("开始文件传输测试");
  await wait("location.pathname.startsWith('/channel-tests/') && document.querySelector('.file-hero [role=status]')?.textContent.startsWith('执行完成')");
  const group=await evaluate("location.pathname.split('/').pop()");
  report.text=await(await fetch(`http://127.0.0.1:8012/file-experiments/${group}`)).json();
  await evaluate("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('接收与校验详情')).click()");
  if(report.text.members[0].report.status==="Verified") {
    await click("预览已校验的接收内容");await wait("!!document.querySelector('pre.file-safe-preview')");
    assert.equal(await evaluate("document.querySelector('pre.file-safe-preview').textContent"),'水声测试 ABC 123');
  } else assert(await evaluate("document.body.innerText.includes('不可完整下载')"));
  await capture("file-text-result");
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-test"});
  await wait("!!document.querySelector('.file-channels input')");
  assert(await evaluate("document.querySelector('.file-channels input').checked"));
  await click("示例图片");await click("使用示例图片");
  await wait("document.body.innerText.includes('3126 字节 · 已保存')");
  await evaluate("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('查看待发送内容')).click()");
  await wait("document.querySelector('img.file-safe-preview')?.naturalWidth===32");
  await capture("file-image-input");await click("检查配置");
  await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='开始文件传输测试'&&!e.disabled)");
  await click("开始文件传输测试");
  await wait("location.pathname.startsWith('/channel-tests/') && document.querySelector('.file-hero [role=status]')?.textContent.startsWith('执行完成')");
  const imageId=await evaluate("location.pathname.split('/').pop()");
  report.image=await(await fetch(`http://127.0.0.1:8012/file-experiments/${imageId}`)).json();
  assert.equal(report.image.plan.file_bytes,3126);
  if(report.image.members[0].report.status!=="Verified")assert(await evaluate("!document.querySelector('img.file-safe-preview')"));
  await capture("file-image-result");
  assert.equal(errors.length,0);report.passed=true;
  }
} catch(e) {report.failure=String(e);throw e;}
finally {fs.writeFileSync(`${directory}/${postRestart?"post-restart":"browser"}.json`,JSON.stringify(report,null,2));await send("Browser.close");ws.close();}
