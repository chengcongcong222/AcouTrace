// Real main-entry operation. Automated browser verification, not manual sign-off.
import fs from "node:fs";
import assert from "node:assert/strict";
const directory=process.argv[2];
const reopen=process.argv.includes("--reopen");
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
const change=(label,value,kind="input")=>evaluate(`(()=>{const e=[...document.querySelectorAll('label')].find(e=>e.textContent.startsWith(${JSON.stringify(label)})).querySelector(${JSON.stringify(kind)});Object.getOwnPropertyDescriptor(${kind==="select"?"HTMLSelectElement":"HTMLInputElement"}.prototype,'value').set.call(e,${JSON.stringify(value)});e.dispatchEvent(new Event('${kind==="select"?"change":"input"}',{bubbles:true}))})()`);
const capture=async name=>{const r=await send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(`${directory}/${name}.png`,Buffer.from(r.data,"base64"));};
const report={method:"Chromium CDP, actual 4182/8012 main entry; automated",errors};
const name=`记录页验证-${Date.now()}`;
try {
  await send("Page.enable");await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
  if(reopen) {
    const previous=JSON.parse(fs.readFileSync(`${directory}/browser.json`,"utf8"));
    await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-history"});
    await wait("!!document.querySelector('.file-history-table tbody tr')");
    await evaluate(`document.querySelector('a[href="/channel-tests/${previous.group_id}"]').click()`);
    await wait("document.querySelector('.file-hero [role=status]')?.textContent.startsWith('执行完成')");
    await evaluate("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('接收与校验详情')).click()");
    await click("查看发送 / 接收文件对比");
    await wait("document.querySelectorAll('.file-compare-columns pre.file-safe-preview').length===2");
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.file-compare-columns pre.file-safe-preview')].map(e=>e.textContent)"),["水声测试 ABC 123","水声测试 ABC 123"]);
    await capture("reopened-comparison");report.group_id=previous.group_id;report.passed=true;
  } else {
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-test"});
  await wait("!!document.querySelector('.file-channels input')");
  assert.equal(await evaluate("document.querySelectorAll('.recorded-workspace-nav>a').length"),3);
  assert(await evaluate("!document.body.innerText.includes('最近文件实验') && !document.body.innerText.includes('代理网络与旧实验')"));
  await capture("file-transfer-no-history");
  await change("实验名称",name);
  await click("输入文字");
  await evaluate(`(()=>{const e=document.querySelector('textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,'水声测试 ABC 123');e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await click("使用这段文字");await wait("document.body.innerText.includes('文字测试.txt') && document.body.innerText.includes('已保存')");
  await evaluate("[...document.querySelectorAll('.file-channels article')].forEach(e=>{const input=e.querySelector('input[type=checkbox]');if(input.checked!==e.textContent.includes('Blue 1'))input.click()})");
  await click("检查配置");await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='开始文件传输测试'&&!e.disabled)");
  await click("开始文件传输测试");
  await wait("location.pathname.startsWith('/channel-tests/') && document.querySelector('.file-hero [role=status]')?.textContent.startsWith('执行完成')");
  report.group_id=await evaluate("location.pathname.split('/').pop()");
  const result=await(await fetch(`http://127.0.0.1:8012/file-experiments/${report.group_id}`)).json();
  report.execution={state:result.state,report:result.members[0].report,metrics:result.members[0].metrics};
  await evaluate("document.querySelector('a[href=\"/workspace/channel-history\"]').click()");
  await wait("!!document.querySelector('.file-history-table tbody tr')");
  assert(await evaluate("document.querySelectorAll('.file-history-table th').length===8"));
  await capture("file-history-list");
  // Exercise pagination with the supported URL page size; avoid creating fake history.
  await send("Page.navigate",{url:"http://127.0.0.1:4182/workspace/channel-history?page_size=10"});
  await wait("document.querySelectorAll('.file-history-table tbody tr').length===10");
  await click("下一页");await wait("document.querySelector('.file-pagination')?.innerText.includes('第 2 页')");
  await click("上一页");await wait("document.querySelector('.file-pagination')?.innerText.includes('第 1 页')");
  await change("名称 / 文件",name);await wait("document.querySelectorAll('.file-history-table tbody tr').length===1");
  await change("信道","uwa-blue-1-element-0","select");
  await wait("!document.querySelector('[role=alert]') && document.querySelectorAll('.file-history-table tbody tr').length===1");
  await change("结果",result.members[0].report.status==="Verified"?"verified":"incomplete","select");
  await wait("document.querySelectorAll('.file-history-table tbody tr').length===1");
  await click("删除");await wait("!!document.querySelector('[role=dialog]')");
  await click("取消");assert(await evaluate("!document.querySelector('[role=dialog]')"));
  await click("删除");await click("移入回收站");
  await wait("document.body.innerText.includes('没有符合条件的实验。')");
  await change("记录位置","true","select");await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='恢复')");
  await capture("file-history-trash");
  await click("恢复");await wait("document.body.innerText.includes('回收站为空。')");
  await change("记录位置","false","select");await wait("document.querySelectorAll('.file-history-table tbody tr').length===1");
  await send("Page.reload",{});await wait("document.querySelectorAll('.file-history-table tbody tr').length===1");
  report.restoreSurvivesReload=true;
  await change("名称 / 文件","不存在的记录内容");await wait("document.body.innerText.includes('没有符合条件的实验。')");
  await change("名称 / 文件","");await change("信道","","select");await change("结果","all","select");
  await wait("document.querySelectorAll('.file-history-table tbody tr').length>1");
  report.widths=[];
  for(const width of [1600,1280,800,390]) {
    await send("Emulation.setDeviceMetricsOverride",{width,height:1000,deviceScaleFactor:1,mobile:false});
    const overflow=await evaluate("document.documentElement.scrollWidth>innerWidth");
    report.widths.push({width,overflow});assert(!overflow,`overflow ${width}`);
  }
  assert.equal(errors.length,0);report.passed=true;
  }
} catch(e) {report.failure=String(e);throw e;}
finally {fs.writeFileSync(`${directory}/${reopen?"reopen":"browser"}.json`,JSON.stringify(report,null,2));await send("Browser.close");ws.close();}
