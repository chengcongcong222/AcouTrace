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
  await send("Emulation.setDeviceMetricsOverride", { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: "http://127.0.0.1:4182/cases" });
  await wait("[...document.querySelectorAll('a')].some(e=>e.textContent==='浅水五移动节点协同通信与方位融合')");
  await capture("case-catalog");
  await evaluate("[...document.querySelectorAll('a')].find(e=>e.textContent==='浅水五移动节点协同通信与方位融合').click()");
  await wait("!!document.querySelector('svg[aria-label=\"可编辑场景画布\"]') && document.querySelectorAll('[role=button][aria-label^=\"选择节点 N\"]').length===6");
  report.editor_url = await evaluate("location.href");
  const draftId = new URL(report.editor_url).searchParams.get("draft");
  const revision = (await api(`/authoring/drafts/experiment/${draftId}`)).revision;
  await capture("case-editor");
  await click("保存实验草稿");
  for (let i = 0; i < 100 && (await api(`/authoring/drafts/experiment/${draftId}`)).revision === revision; i++)
    await new Promise(r => setTimeout(r, 100));
  assert((await api(`/authoring/drafts/experiment/${draftId}`)).revision > revision);
  await wait("[...document.querySelectorAll('[role=status]')].some(e=>e.textContent==='已保存')");
  await send("Page.reload");
  await wait("document.querySelectorAll('[role=button][aria-label^=\"选择节点 N\"]').length===6");
  await click("保存并运行");
  await wait("location.pathname.startsWith('/runs/') && [...document.querySelectorAll('button')].some(e=>e.textContent==='查看结果'&&!e.disabled)");
  report.run_id = await evaluate("location.pathname.split('/').pop()");
  await click("实时跟随");
  await wait("document.querySelector('[aria-label=\"固定探测目标：仿真参考位置，不是定位算法输入\"]') !== null");
  assert(await evaluate("document.body.innerText.includes('通信传输速率') && document.body.innerText.includes('通信误码率 BER') && !document.body.innerText.includes('节点发送速率')"));
  await evaluate("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('显示设置')).click()");
  await click("周期完成");
  await wait("document.body.innerText.includes('第 6 个通信周期完成')");
  assert(await evaluate("!document.body.innerText.includes('第 0 个通信周期完成')"));
  await capture("runtime");
  await click("查看结果");
  await wait("document.querySelectorAll('[aria-label=\"分布式探测逐轮核对\"] tbody tr').length===6");
  const rows = await evaluate("[...document.querySelectorAll('[aria-label=\"分布式探测逐轮核对\"] tbody tr')].map(e=>e.innerText)");
  assert(rows.every(r => r.includes("本轮来源齐备")), rows.join("\n"));
  report.displayed_rounds = rows;
  await evaluate("document.querySelector('[aria-label=\"分布式探测逐轮核对\"]').scrollIntoView({block:'center'})");
  await capture("round-audit");
  report.context = await api(`/runs/${report.run_id}/definition-context`);
  report.run = await api(`/runs/${report.run_id}`);
  const result = await api(`/runs/${report.run_id}/results`);
  const context = report.context;
  assert.equal(context.experiment.phy.bit_rate_bits_per_second, "60");
  assert.equal(context.experiment.phy.physical_layer, "Channel2Waveform");
  assert.equal(context.experiment.mac.mode, "AdaptiveTdma");
  assert.equal(context.experiment.simulation_cycle_count, "6");
  assert.equal(context.experiment.planning_cycle_duration_ns, "30000000000");
  assert.equal(context.scenario.nodes.length, 6);
  assert.equal(result.projection.transmission_count, "30");
  assert.equal(result.projection.local_delivery_count, "30");
  assert.equal(result.fusion_results.length, 6);
  for (const f of result.fusion_results) {
    assert.equal(f.observation_count, "5"); assert.equal(f.fusion_period_ns, "30000000000");
    assert.deepEqual(result.visualization.fusion_sources.filter(s => s.fusion_sequence === f.fusion_sequence).map(s => s.node_id).sort(), ["1", "2", "3", "4", "5"]);
  }
  const targetFrames = result.visualization.waveform.filter(f => f.receiver_node_id === "0");
  report.target_receptions = { frames: targetFrames.length, bits: targetFrames.reduce((s, f) => s + Number(f.payload_bit_count), 0),
    errors: targetFrames.reduce((s, f) => s + Number(f.bit_error_count), 0), crc_passed: targetFrames.filter(f => f.crc_ok).length };
  assert.deepEqual(report.target_receptions, { frames: 30, bits: 3600, errors: 0, crc_passed: 30 });
  fs.writeFileSync(`${directory}/result.json`, JSON.stringify(result, null, 2) + "\n");
  const sse = await fetch(`http://127.0.0.1:8012/runs/${report.run_id}/events`);
  fs.writeFileSync(`${directory}/events.sse`, await sse.text());
  report.system = await api("/system/info");
  assert.equal(report.system.release_id, "COOPERATIVE-BEARING-20261104");
  assert.deepEqual(errors, []);
  report.passed = true;
} catch (error) { report.failure = String(error); await capture("failure"); throw error; }
finally { fs.writeFileSync(`${directory}/browser.json`, JSON.stringify(report, null, 2) + "\n"); ws.close(); }
