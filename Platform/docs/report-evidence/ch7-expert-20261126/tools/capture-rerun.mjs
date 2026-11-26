import fs from 'node:fs';import path from 'node:path';
import {root,go,shot,click,wait,ev,api,sleep,close} from './browser.mjs';
const out=path.join(root,'evidence/frozen-rerun.json');
try {
 const base=JSON.parse(fs.readFileSync(path.join(root,'evidence/demo-runs.json')))[0];
 let replay;
 if(fs.existsSync(out)) replay=JSON.parse(fs.readFileSync(out));
 else {
  await go('/runs/'+base.run_id);await shot('S29_before-frozen-rerun',{case_id:'5m',run_id:base.run_id,operation_step:'在已完成的采集副本上按原配置重新运行'});
  await click('按原配置重新运行');
  await wait(`location.pathname.startsWith('/runs/run-')&&location.pathname!==${JSON.stringify('/runs/'+base.run_id)}`,60000);
  replay={source_run_id:base.run_id,run_id:await ev("location.pathname.split('/').at(-1)"),method:'真实页面点击按原配置重新运行'};
  fs.writeFileSync(out,JSON.stringify(replay,null,2));
 }
 const end=Date.now()+240000;let state;
 while(Date.now()<end){state=await api('/runs/'+replay.run_id);if(['Completed','Failed','Cancelled'].includes(state.lifecycle))break;await sleep(800)}
 if(state.lifecycle!=='Completed')throw Error('Frozen rerun '+JSON.stringify(state));
 await go('/runs/'+replay.run_id);await shot('S29_frozen-rerun-completed',{case_id:'5m',run_id:replay.run_id,operation_step:'冻结配置重跑完成；另存新Run'});
 await go('/results/'+replay.run_id);await click('波形通信');await shot('S29_frozen-rerun-waveform',{case_id:'5m',run_id:replay.run_id});
 await go('/run-groups');await shot('S31_group-history-empty',{operation_step:'当前对照组归档为空；只证明入口可访问，不宣称现有A/B成对结果'});
 await go('/runs');await shot('S28_history-after-capture',{operation_step:'原记录保留，新增素材采集副本及冻结重跑'});
} finally {close()}
