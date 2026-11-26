import fs from 'node:fs';import path from 'node:path';
import {root,go,shot,click,ev,wait,select,sleep,info,close} from './browser.mjs';
try {
 for(const [c,id] of [['5m','5-m-woa-environment-3b4ebaa39f02-r1'],['15m','15m-environment-da6a8d67429e-r1']]){
  await go('/workspace/environment?source='+id);await wait("document.body.innerText.includes('条真实声线')");
  await select('.acoustic-panel select','3').catch(()=>ev("(()=>{const e=document.querySelectorAll('select')[0];e.value='3';e.dispatchEvent(new Event('change',{bubbles:true}))})()"));
  await sleep(300);await shot('S05_'+c+'_bellhop-rays',{case_id:c,asset_identity:id,operation_step:'打开发布环境 → 信道计算结果 → 选择与节点相符的发射深度'});
  await click('输入与计算参数');
  await shot('S04_'+c+'_environment-inputs',{case_id:c,asset_identity:id});
  fs.writeFileSync(path.join(root,'evidence',c+'-environment-controls.json'),JSON.stringify(await info(),null,2));
 }
 await go('/workspace/channel-analysis');
 await ev("(()=>{const e=[...document.querySelectorAll('select')].find(e=>[...e.options].some(o=>o.value==='Chirp'));e.value='Chirp';e.dispatchEvent(new Event('change',{bubbles:true}))})()");
 await click('开始分析');await wait("!!document.querySelector('a[download]')",90000);
 const data=await ev("fetch(document.querySelector('a[download]').href).then(r=>r.json())");
 fs.writeFileSync(path.join(root,'data/cir-analysis.json'),JSON.stringify(data,null,2));
 const meta={asset_identity:data.request.asset_id,operation_step:'选择实录信道 → 扫频脉冲 → 开始分析；无文件解码，不产生通信 RunId'};
 await shot('S07_cir-response',meta);await click('功率时延分布');await shot('S07_cir-delay-profile',meta);
 await click('示例信号回放');await shot('S07_chirp-replay',meta);
 await shot('S29_cir-export',{...meta,operation_step:'右上角“导出分析数据”提供本次分析 JSON；同一导出内容保存为 data/cir-analysis.json'});
}finally{close()}
