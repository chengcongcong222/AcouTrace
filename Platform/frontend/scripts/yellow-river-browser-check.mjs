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
  await send("Page.enable"); await send("Runtime.enable");
  report.cases = [];
  for (const [name, nodes, expectedBits, expectedErrors, seconds] of [
    ["黄河五移动节点协同通信与方位融合-5m", 6, 18000, 1, 20],
    ["黄河7移动节点协同通信与方位融合-15m", 8, 25200, 2, 30],
  ]) {
    await send("Emulation.setDeviceMetricsOverride", { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", {url:"http://127.0.0.1:4182/cases"});
    await wait(`[...document.querySelectorAll('a')].some(e=>e.textContent===${JSON.stringify(name)})`);
    await capture("catalog");
    await evaluate(`[...document.querySelectorAll('a')].find(e=>e.textContent===${JSON.stringify(name)}).click()`);
    await wait(`document.querySelectorAll('[role=button][aria-label^="选择节点 N"]').length===${nodes}`);
    const url = await evaluate("location.href");
    const draftId = new URL(url).searchParams.get("draft");
    const revision = (await api(`/authoring/drafts/experiment/${draftId}`)).revision;
    await click("保存实验草稿");
    for (let i=0;i<100 && (await api(`/authoring/drafts/experiment/${draftId}`)).revision===revision;i++) await new Promise(r=>setTimeout(r,100));
    assert((await api(`/authoring/drafts/experiment/${draftId}`)).revision>revision);
    await wait("[...document.querySelectorAll('[role=status]')].some(e=>e.textContent==='已保存')");
    await send("Page.reload");
    await wait(`document.querySelectorAll('[role=button][aria-label^="选择节点 N"]').length===${nodes}`);
    await capture(`${nodes}-editor`);
    await click("保存并运行");
    await wait("location.pathname.startsWith('/runs/') && [...document.querySelectorAll('button')].some(e=>e.textContent==='查看结果'&&!e.disabled)");
    const runId=await evaluate("location.pathname.split('/').pop()");
    await click("实时跟随");
    
    await wait("document.body.innerText.includes('第 30 轮 · 已完成')");
    const allText=await evaluate("document.body.innerText");
    for (const label of ['通信传输速率','通信误码率 BER','周期轮次时间','有效方位维数']) assert(allText.includes(label),label);
    const metrics=await evaluate("document.querySelector('.live-metric-strip').innerText");
    assert(!metrics.includes('融合轮次')&&!metrics.includes('本轮有效观测'));
    const ber = (expectedErrors/expectedBits).toExponential(2);
    assert(allText.includes(ber),ber);
    await capture(`${nodes}-runtime`);
    const widths=[];
    for(const width of [1440,1920,2560]) {
      await send("Emulation.setDeviceMetricsOverride", {width,height:1000,deviceScaleFactor:1,mobile:false});
      const overflow=await evaluate("document.documentElement.scrollWidth>window.innerWidth");
      widths.push({width,overflow});assert(!overflow,`overflow ${width}`);
    }
    await send("Emulation.setDeviceMetricsOverride", {width:1600,height:1000,deviceScaleFactor:1,mobile:false});
    await click("查看结果");
    await wait("document.querySelectorAll('[aria-label=\"分布式探测逐轮核对\"] tbody tr').length===30");
    const rounds = await evaluate("[...document.querySelectorAll('[aria-label=\"分布式探测逐轮核对\"] tbody tr')].map(e=>e.innerText)");
    const reference = await evaluate("[...document.querySelectorAll('tr')].find(e=>e.querySelector('th')?.textContent==='通信误码率 BER')?.innerText");
    assert(reference?.includes(ber)&&reference?.includes(`${expectedErrors} / ${expectedBits} bit`),reference);
    await evaluate("[...document.querySelectorAll('tr')].find(e=>e.querySelector('th')?.textContent==='通信误码率 BER').scrollIntoView({block:'center'})");
    await capture(`${nodes}-reference`);
    const context=await api(`/runs/${runId}/definition-context`);
    const result=await api(`/runs/${runId}/results`);
    const target=result.visualization.waveform.filter(f=>f.receiver_node_id==='0');
    const bits=target.reduce((s,f)=>s+Number(f.payload_bit_count),0), errors=target.reduce((s,f)=>s+Number(f.bit_error_count),0);
    assert.equal(bits,expectedBits);assert.equal(errors,expectedErrors);
    assert.equal(context.experiment.phy.bit_rate_bits_per_second,'60');
    assert.equal(context.experiment.simulation_cycle_count,'30');
    assert.equal(context.experiment.planning_cycle_duration_ns,String(seconds*1e9));
    assert.equal(context.experiment.phy.physical_layer,'Channel2Waveform');
    assert(result.fusion_results.every(f=>Number(f.observation_count)>=5&&Number(f.fusion_period_ns)<=180e9));
    const record={name,run_id:runId,definition_sha256:context.definition_sha256,context,bits,errors,ber,crc_pass:target.filter(f=>f.crc_ok).length,crc_fail:target.filter(f=>!f.crc_ok).length,projection:result.projection,fusions:result.fusion_results,rounds,widths,reference};
    report.cases.push(record);
    fs.writeFileSync(`${directory}/${nodes}-result.json`,JSON.stringify(result,null,2)+'\n');
    console.log(JSON.stringify({name,runId,bits,errors,ber,crc_fail:record.crc_fail,fusions:result.fusion_results.length}));
  }
  assert.deepEqual(errors,[]);report.passed=true;
} catch(error) {report.failure=String(error);await capture('failure');throw error;}
finally {fs.writeFileSync(`${directory}/browser.json`,JSON.stringify(report,null,2)+'\n');ws.close();}
