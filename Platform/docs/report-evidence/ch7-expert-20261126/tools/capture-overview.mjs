import {go,shot,api,close,root,send} from './browser.mjs';
import fs from 'node:fs';
import path from 'node:path';
try {
 fs.writeFileSync(path.join(root,'00_environment/browser.json'),JSON.stringify(await send('Browser.getVersion'),null,2));
 for(const [route,name,note] of [
  ['/','S01_workbench','工作台入口，原有实验与案例'],
  ['/system','S02_system','系统信息；精确文件身份见 identity.json'],
  ['/environments','S03_environments','两组真实 Bellhop 环境'],
  ['/cases','S17_cases','两组原始预置案例入口，后续修改过的草稿不能代表历史运行输入'],
  ['/runs','S28_history','历史运行目录；本轮采集前状态'],
  ['/workspace/channel-analysis','S06_recorded-channel','实录信道分析入口与已安装资源']
 ]) {await go(route);await shot(name,{operation_step:note})}
 fs.writeFileSync(path.join(root,'00_environment/recorded-channels.json'),JSON.stringify(await api('/recorded-channels'),null,2));
}finally{close()}
