import fs from 'node:fs';import path from 'node:path';
import {root,go,shot,click,ev,wait,select,sleep,close} from './browser.mjs';
const runs=JSON.parse(fs.readFileSync(path.join(root,'evidence/demo-runs.json')));
try{
 for(const run of runs){
  const c=run.case_id,s=c==='5m',meta={case_id:c,run_id:run.run_id,asset_identity:run.asset_identity};
  await go('/results/'+run.run_id);
  await wait("!!document.querySelector('.report-v2')&&!document.querySelector('.analysis-load-state')");
  await shot((s?'S22':'S23')+'_'+c+'_result-overview',meta);
  await click('波形通信');
  await shot((s?'S22':'S23')+'_'+c+'_ber-crc',meta);
  await click('逐帧误码与校验记录');
  await ev("[...document.querySelectorAll('label')].find(e=>e.textContent.includes('仅看 CRC 失败')).querySelector('input').click()");
  await shot((s?'S26':'S27')+'_'+c+'_crc-failures',meta);
  await click('探测融合');
  await shot((s?'S24':'S25')+'_'+c+'_fusion-first',meta);
  await select('[aria-label="融合轮次"]',s?'6':'22');
  await shot((s?'S26':'S27')+'_'+c+'_fusion-exception',{...meta,operation_step:s?'第6次融合在通信第7周期完成，窗口40秒':'通信第22周期仍形成融合，6个有效来源'});
  await click('逐轮记录');
  await wait("document.querySelector('[aria-label=\"分布式探测逐轮核对\"] tbody').children.length===30");
  await shot((s?'S24':'S25')+'_'+c+'_rounds-first',meta);
  await ev("[...document.querySelectorAll('label')].find(e=>e.textContent.includes('仅看观测未收齐轮次')).querySelector('input').click()");
  await shot((s?'S26':'S27')+'_'+c+'_rounds-exceptions',meta);
  await go('/runs/'+run.run_id);await wait("document.body.innerText.includes('记录已加载完整')");
  await click('显示设置 · 画布 / 日志 / 时间轴同步');
  for(const label of ['开始发送','声传播计算','周期完成'])await ev(`(()=>{const b=[...document.querySelectorAll('.timeline-filters button')].find(e=>e.textContent===${JSON.stringify(label)});if(b&&b.getAttribute('aria-pressed')!=='true')b.click()})()`);
  await click('显示设置 · 画布 / 日志 / 时间轴同步');
  await shot('S21_'+c+'_events-complete',meta);
  await click('完整回放');await click('下一事件');
  await shot('S29_'+c+'_replay-step',{...meta,operation_step:'完整回放 → 下一事件；当前进度随回放变化，不代表另一份最终结果'});
  await click('实时跟随');
 }
}finally{close()}
