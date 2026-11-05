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
const report = { method: "Chromium CDP operations on main 4182/8012; API reads verify frozen inputs and actual results", errors };
try {
  report.reruns=[];
  await send('Page.enable');await send('Runtime.enable');
  const prior=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
  for(const item of prior.cases){
    await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
    await send('Page.navigate',{url:`http://127.0.0.1:4182/runs/${item.run_id}`});
    await wait("[...document.querySelectorAll('button')].some(e=>e.textContent==='按原配置重新运行'&&!e.disabled)");
    await click('按原配置重新运行');
    await wait(`location.pathname.startsWith('/runs/')&&!location.pathname.includes('${item.run_id}') && [...document.querySelectorAll('button')].some(e=>e.textContent==='查看结果'&&!e.disabled)`);
    const runId=await evaluate("location.pathname.split('/').pop()");
    await click('实时跟随');await wait("document.body.innerText.includes('第 30 轮 · 已完成')");
    const metrics=await evaluate("[...document.querySelectorAll('.live-metric-strip > span')].map(e=>e.innerText)");
    assert(metrics[0].startsWith('通信传输速率'));assert(metrics[1].includes(item.ber));assert(metrics[2].startsWith('周期轮次时间'));
    const widths=[];
    for(const width of [1440,1920,2560]){
      await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:false});
      const layout=await evaluate("(()=>{const cells=[...document.querySelectorAll('.live-metric-strip > span')].slice(0,3);return {overflow:document.documentElement.scrollWidth>innerWidth,values:cells.map(e=>{const r=e.querySelector('b').getBoundingClientRect();return {x:r.x,y:r.y,width:r.width}}),cellOverflow:cells.some(e=>e.scrollWidth>e.clientWidth)}})()");
      assert(!layout.overflow&&!layout.cellOverflow);assert(Math.max(...layout.values.map(e=>e.y))-Math.min(...layout.values.map(e=>e.y))<2);
      widths.push({width,...layout});
    }
    await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1000,deviceScaleFactor:1,mobile:false});
    await capture(`${item.context.scenario.nodes.length}-runtime-final`);
    const context=await api(`/runs/${runId}/definition-context`),result=await api(`/runs/${runId}/results`);
    assert.equal(context.definition_sha256,item.definition_sha256);
    const frames=result.visualization.waveform.filter(f=>f.receiver_node_id==='0');
    const bits=frames.reduce((s,f)=>s+Number(f.payload_bit_count),0),errors=frames.reduce((s,f)=>s+Number(f.bit_error_count),0);
    assert.equal(bits,item.bits);assert.equal(errors,item.errors);
    assert.deepEqual(result.fusion_results,item.fusions);
    assert.deepEqual(result.projection,item.projection);
    await click('查看结果');
    await wait("document.querySelectorAll('[aria-label=\"分布式探测逐轮核对\"] tbody tr').length===30");
    const reference=await evaluate("[...document.querySelectorAll('tr')].find(e=>e.querySelector('th')?.textContent==='通信误码率 BER')?.innerText");
    assert(reference.includes(item.ber)&&reference.includes(`${bits} bit`));
    await evaluate("[...document.querySelectorAll('tr')].find(e=>e.querySelector('th')?.textContent==='通信误码率 BER').scrollIntoView({block:'center'})");
    await capture(`${item.context.scenario.nodes.length}-reference-final`);
    report.reruns.push({name:item.name,original_run_id:item.run_id,run_id:runId,definition_sha256:context.definition_sha256,bits,errors,ber:item.ber,widths,metrics,reference});
    console.log(JSON.stringify({name:item.name,runId,bits,errors}));
  }
  await send('Page.navigate',{url:'http://127.0.0.1:4182/cases'});
  await wait("document.querySelectorAll('.catalog-card').length===2");await capture('catalog-final');
  assert.deepEqual(errors,[]);report.passed=true;
} catch(error){report.failure=String(error);await capture('failure');throw error;}
finally{fs.writeFileSync(`${directory}/browser.json`,JSON.stringify(report,null,2)+'\n');ws.close();}
