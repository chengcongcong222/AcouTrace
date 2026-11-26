import fs from 'node:fs';import path from 'node:path';
import {root,go,shot,click,ev,wait,select,sleep,api,close} from './browser.mjs';
const demos=JSON.parse(fs.readFileSync(path.join(root,'evidence/demo-drafts.json')));
const contrast=JSON.parse(fs.readFileSync(path.join(root,'evidence/contrast-draft.json')));
const draft=demos[0].experiment.draft_id;
async function setLabel(text,value){await ev(`(()=>{const l=[...document.querySelectorAll('label')].find(e=>e.getClientRects().length&&e.textContent.includes(${JSON.stringify(text)}));const e=l?.querySelector('input');if(!e)throw Error('Input not found: '+${JSON.stringify(text)});Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,${JSON.stringify(String(value))});e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()`)}
try {
 await go('/workspace/experiment?draft='+draft);await click('N1可发送 · 可接收');
 await shot('S08_trajectory-binding',{case_id:'5m',experiment_draft_id:draft,operation_step:'点击 N1，查看绑定轨迹及0–660秒覆盖'});
 await click('新增轨迹');await sleep(200);await shot('S08_trajectory-dialog',{operation_step:'新增轨迹弹窗，仅查看；未保存或生成资源'});
 await go('/workspace/experiment?draft='+draft);await click('网络');
 await click('自适应 TDMA · 算法参数');await click('业务与调度周期');
 await shot('S15_builtin-tdma',{case_id:'5m',operation_step:'基准案例内置自适应 TDMA：安全余量0.2秒、业务与调度间隔20秒'});
 await ev("(()=>{const e=[...document.querySelectorAll('select')].find(e=>[...e.options].some(o=>o.text==='自适应 TDMA · v1.0.0'));e.value=[...e.options].find(o=>o.text==='自适应 TDMA · v1.0.0').value;e.dispatchEvent(new Event('change',{bubbles:true}))})()");
 await click('算法高级参数');
 await shot('S31_installed-algorithm-parameters',{operation_step:'临时选择已安装自适应 TDMA v1.0.0，查看 XML 描述产生的参数页；未保存或运行，不属于基准Run'});
 await go('/workspace/experiment?draft='+draft);await click('通信仿真方式');
 await shot('S16_mode-B',{case_id:'5m'});
 await select('[aria-label="通信仿真方式"]','Channel1Abstract');
 await shot('S16_mode-A',{operation_step:'临时切换模式 A 查看配置；未保存或运行'});
 await select('[aria-label="通信仿真方式"]','Both');
 await shot('S31_paired-entry',{operation_step:'仅展示已部署 A+B 入口；本轮不声称方位融合任务已完成公平成对运行'});
 await go('/workspace/channel-test');await shot('S16_mode-C-file-test',{operation_step:'独立实录信道文件测试入口；未上传私人文件'});
 for(const [c,id] of [['5m','5-m-woa-environment-3b4ebaa39f02-r1'],['15m','15m-environment-da6a8d67429e-r1']]){
  await go('/workspace/environment?source='+id);await click('输入与计算参数');await click('3配置与预览');
  await click('海底材料与声线计算参数');
  await shot('S04_'+c+'_bellhop-settings',{case_id:c,asset_identity:id,operation_step:'查看既有计算参数和底质，不保存、不重新构建'});
 }
 await go('/workspace/experiment?draft='+draft);
 await setLabel('运行周期数',0);await click('保存并运行');
 await wait("document.body.innerText.includes('必须是有效正数')");
 await shot('S32_invalid-cycle-count',{operation_step:'临时将周期数填0，点击保存并运行；前端在保存前拒绝，无新运行；离开页面放弃此临时输入'});
 await go('/workspace/experiment?draft='+contrast.experiment.draft_id);await click('通信仿真方式');
 await setLabel('噪声功率谱密度',36);
 await shot('S30_noise-change',{case_id:'5m-contrast',experiment_draft_id:contrast.experiment.draft_id,operation_step:'仅将噪声PSD从38改为36，其他业务条件保持一致'});
 await click('保存并运行');await wait("location.pathname.startsWith('/runs/')",60000);
 const rid=await ev("location.pathname.split('/').pop()");
 fs.writeFileSync(path.join(root,'evidence/contrast-run.json'),JSON.stringify({run_id:rid,experiment_draft_id:contrast.experiment.draft_id,planned_change:contrast.planned_change},null,2));
 await wait("document.body.innerText.includes('记录已加载完整')",90000);await click('实时跟随');
 await shot('S30_contrast-runtime',{case_id:'5m-contrast',run_id:rid});
 await go('/results/'+rid);await wait("!!document.querySelector('.report-v2')&&!document.querySelector('.analysis-load-state')");
 await click('波形通信');await shot('S30_contrast-waveform',{case_id:'5m-contrast',run_id:rid});
 console.log('CONTRAST_RUN '+rid);
}finally{close()}
