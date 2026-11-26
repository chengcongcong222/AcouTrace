import fs from 'node:fs';import path from 'node:path';
import {root,go,shot,click,ev,wait,info,api,sleep,close} from './browser.mjs';
const demos=JSON.parse(fs.readFileSync(path.join(root,'evidence/demo-drafts.json')));
const resultsFile=path.join(root,'evidence/demo-runs.json');
const runs=fs.existsSync(resultsFile)?JSON.parse(fs.readFileSync(resultsFile)):[];
async function expand(text){await ev(`(()=>{const e=[...document.querySelectorAll('summary')].find(e=>e.textContent.includes(${JSON.stringify(text)})&&e.getClientRects().length);if(e&&!e.parentElement.open)e.click()})()`)}
try {
 for(const demo of demos){
  if(runs.some(r=>r.case_id===demo.case_id))continue;
  const c=demo.case_id, small=c==='5m';
  const meta={case_id:c,historical_run_id:demo.historical_run_id,experiment_draft_id:demo.experiment.draft_id,asset_identity:demo.scenario.payload.environment_asset_id};
  await go('/workspace/experiment?draft='+demo.experiment.draft_id);
  await wait("!!document.querySelector('.scenario-target')");
  await shot((small?'S09':'S11')+'_'+c+'_scenario',meta);
  await click('N1可发送 · 可接收');
  await shot((small?'S10':'S12')+'_'+c+'_node-trajectory',meta);
  fs.writeFileSync(path.join(root,'evidence',c+'-node-controls.json'),JSON.stringify(await info(),null,2));
  await click('环境与实验参数');await click('网络');
  await expand('自适应 TDMA · 算法参数');await expand('业务与调度周期');
  await shot((small?'S13':'S14')+'_'+c+'_mac-period',meta);
  await expand('定位算法 ·');await expand('算法高级设置');
  await ev("[...document.querySelectorAll('summary')].find(e=>e.textContent.includes('定位算法 ·')).scrollIntoView({block:'center'})");
  await shot((small?'S13':'S14')+'_'+c+'_fusion-settings',meta);
  await click('通信仿真方式');
  await shot((small?'S13':'S14')+'_'+c+'_waveform-noise',meta);
  await click('运行');await expand('重复实验设置');
  await shot((small?'S13':'S14')+'_'+c+'_duration-seed',meta);
  await click('常用设置');
  await shot('S18_'+c+'_before-run',meta);
  await click('保存并运行');
  await wait("location.pathname.startsWith('/runs/')",60000);
  const rid=await ev("location.pathname.split('/').pop()");
  // Save the real identity immediately, even if a later capture fails.
  const record={...meta,run_id:rid,launched_by:'真实页面点击保存并运行'};
  runs.push(record);fs.writeFileSync(resultsFile,JSON.stringify(runs,null,2));
  await wait("document.body.innerText.includes('记录已加载完整')",90000);
  await click('实时跟随');await sleep(250);
  await shot((small?'S19':'S20')+'_'+c+'_runtime',{...record,operation_step:'运行完成后完整记录，显示实际累计统计'});
  record.context=await api('/runs/'+rid+'/definition-context');record.result_projection=(await api('/runs/'+rid+'/results')).projection;
  fs.writeFileSync(resultsFile,JSON.stringify(runs,null,2));
  console.log(JSON.stringify({case:c,run:rid,projection:record.result_projection}));
 }
}finally{close()}
