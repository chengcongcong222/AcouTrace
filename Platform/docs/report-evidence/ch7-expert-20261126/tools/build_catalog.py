"""Build evidence indexes from real capture logs and task checklist, without editing PNGs."""
import argparse, csv, hashlib, json, pathlib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser(); p.add_argument('--checklist', required=True, type=pathlib.Path); a = p.parse_args()
identity = json.loads((ROOT / '00_environment/identity.json').read_text())
task = list(csv.DictReader(a.checklist.open(encoding='utf-8-sig')))
tasks = {r['截图ID']: r for r in task}
captures = [json.loads(s) for s in (ROOT / 'evidence/capture-log.jsonl').read_text().splitlines()]
assert len({r['filename'] for r in captures}) == len(captures), 'Duplicate filenames need explicit treatment'

cases = {r['case_id']: r for r in json.loads((ROOT / 'evidence/run-index.json').read_text())}
envs = {'5m': '5-m-woa-environment-3b4ebaa39f02-r1', '15m': '15m-environment-da6a8d67429e-r1'}
manual = {1:'M01',2:'M01',3:'M02',4:'M02',5:'M02',6:'M02',7:'M02',8:'M03',9:'M03/M05',10:'M03/M05',11:'M03/M06',12:'M03/M06',13:'M04/M05',14:'M04/M06',15:'M04',16:'M04/M10',17:'M05/M06',18:'M05/M06',19:'M05',20:'M06',21:'M07/M08',22:'M05/M07',23:'M06/M07',24:'M05/M07',25:'M06/M07',26:'M05/M07',27:'M06/M07',28:'M08',29:'M08',30:'M09',31:'M10',32:'M10'}
manifest = []
for cap in captures:
    sid = cap['shot_id']; name = cap['filename']; route = cap['actual_route']
    case = cap.get('case_id', '')
    if not case:
        if '_15m_' in name or 'experiment-ca52e07d6222' in route: case = '15m'
        elif '_5m_' in name or 'experiment-c4c707193a75' in route: case = '5m'
    if sid == 'S30': case = '5m_noise36'
    if 'frozen-rerun-completed' in name or 'frozen-rerun-waveform' in name: case = '5m_frozen_rerun'
    temporary = sid in ['S31','S32'] or 'mode-A' in name or 'mode-C' in name or 'trajectory-dialog' in name
    rid = cap.get('run_id', '')
    if not rid and case in cases and not temporary: rid = cases[case]['run_id']
    if '/runs/run-' in route or '/results/run-' in route: rid = route.split('/')[-1].split('?')[0]
    if temporary: rid = ''
    asset = cap.get('asset_identity') or envs.get('5m' if case.startswith('5m') else case, '')
    if 'channel-analysis' in route: asset = 'uwa-blue-1-element-0 v1; full resource catalog in 00_environment/recorded-channels.json'
    if 'mode-C' in name: asset = '当前实录信道目录；未启动文件通信'
    note = '1920×1080，100%缩放；真实原PNG，未重绘或替换页面内容。'
    if '/workspace/experiment' in route and rid: note += '配置属于新采集副本；正式运行身份由保存后的冻结定义核对。'
    if temporary: note += '仅配置/提示演示，未保存或运行该临时修改；不能当作基准运行配置。'
    if sid == 'S29': note += '通用CSV为只读数据导出；CIR有页面JSON按钮；回放前缀非最终统计。'
    if sid == 'S31': note += '成对结果未取得；当前组目录为空，已安装算法仅展示参数页。'
    if name.endswith('S17_cases.png'): note += '原案例当前草稿已修改，不代表历史或采集副本冻结条件。'
    op = cap.get('operation_step') or tasks[sid]['具体拍摄需求'].split('：')[0] + '；详见M01—M10操作记录'
    title = (ROOT / 'evidence' / (pathlib.Path(name).stem + '-page.txt')).read_text().splitlines()
    page = title[title.index('当前模块') + 1] if '当前模块' in title else cap['page_title']
    raw = (ROOT / name).read_bytes()
    assert raw[:8] == b'\x89PNG\r\n\x1a\n' and int.from_bytes(raw[16:20], 'big') == 1920 and int.from_bytes(raw[20:24], 'big') == 1080
    manifest.append(dict(shot_id=sid, filename=name, page_title=page, actual_route='http://127.0.0.1:4182'+route,
       operation_step=op, case_id=case, run_id=rid, frontend_identity='index-rlZ2B1kP.js; SHA-256 '+identity['frontend']['assets']['index-rlZ2B1kP.js'],
       backend_identity=identity['backend']['system']['release_id']+'; '+identity['backend']['system']['build']['source_revision'],
       worker_sha=identity['worker']['sha256'], git_sha=identity['source']['head'], asset_identity=asset,
       captured_at=cap['captured_at'], claim_supported=op, target_ch7=tasks[sid]['用途'], target_manual=manual[int(sid[1:])],
       source_type='真实界面截图', status='已完成', notes=note, sha256=hashlib.sha256(raw).hexdigest()))

def writecsv(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
writecsv(ROOT / 'screenshot-manifest.csv', manifest)
for row in task:
    sid = row['截图ID']; shots = [s for s in manifest if s['shot_id'] == sid]; assert shots
    row['采集状态'] = '数据替代' if sid == 'S29' else '无法取得' if sid == 'S31' else '已完成'
    row['Git相对路径'] = '; '.join('Platform/docs/report-evidence/ch7-expert-20261126/'+s['filename'] for s in shots)
    row['RunId'] = '; '.join(sorted({s['run_id'] for s in shots if s['run_id']}))
    row['软件版本/Worker身份'] = 'index-rlZ2B1kP.js / RUN-HISTORY-CLEANUP-20261104 / Worker '+identity['worker']['sha256']
    row['缺失原因或备注'] = {'S29':'回放与冻结重跑已实际操作；CIR有JSON导出按钮；普通Run逐周期CSV通过只读API导出，页面无通用CSV下载入口。',
        'S31':'部分素材已取得：A+B配置入口和已安装算法参数；当前对照组归档为空，两个成员实际结果无法取得，不为补图另造实验。',
        'S07':'合法Blue CIR分析与扫频信号回放；无解码、无RunId、无BER/CRC，身份见分析JSON。',
        'S17':'原案例入口；当前原草稿已修改。30周期证据使用独立采集副本。',
        'S32':'临时周期数0在保存前被拒绝；未保存输入，未新增失败Run。'}.get(sid,'同一部署真实截图；数据口径和缺失字段见data/README.md。')
writecsv(ROOT / 'S01-S32-checklist.csv', task)

availability = [
 ('首页与系统','需新截取','已完成','/；/system','S01/S02','旧截图版本不同'),
 ('环境目录与详情','当前可复用','已完成','/environments；/workspace/environment','S03/S04','资源未修改，页面新截'),
 ('声线与ARR','当前可复用','已完成','信道计算结果','S05；bellhop-file-index.json','原输入及ARR/声线哈希核对'),
 ('实录信道资源','当前可复用','已完成','/workspace/channel-analysis','S06/S07','4个资源；Blue合法分析'),
 ('轨迹目录与绑定','当前可复用','已完成','实验工作台→节点→场景运动路径','S08/S10/S12','未创建或覆盖轨迹'),
 ('两组历史30周期结果','当前可复用','已完成','/runs','run-index.json','复用输入并新跑；不复用旧前端截图'),
 ('旧仓库案例证据','已在仓库存在','仅作为历史对账','Platform/docs/acceptance/yellow-river-cases-20261105','task-order.md','不冒充本轮部署截图'),
 ('场景与实验编辑','需新截取','已完成','/workspace/experiment?draft=...','S09—S18','只使用采集副本'),
 ('算法选择与参数','需新截取','已完成','网络→MAC','S15/S31','配置与执行范围分开'),
 ('运行监控与事件','需新截取','已完成','/runs/<RunId>','S19—S21','新Run真实页面'),
 ('结果与融合','需新截取','已完成','/results/<RunId>','S22—S27','包含缺失来源和跨周期窗口'),
 ('历史、回放与重跑','需新截取','已完成','/runs','S28/S29','冻结重跑结果一致'),
 ('普通Run页面CSV导出','无法取得','数据替代','结果页','S29；data/*.csv','只读API导出，未虚构下载按钮'),
 ('CIR分析JSON导出','需新截取','已完成','信道分析→导出分析数据','S29；cir-analysis.json','真实blob导出'),
 ('A/B成对结果','无法取得','部分截图','/run-groups','S31','目录为空，仅配置入口和算法参数可取'),
 ('单因素对照与错误提示','需新截取','已完成','采集副本','S30/S32','只改噪声；周期0拒绝'),
 ('完整规划/队列/恢复报文细节','无法取得','缺失','事件及planning-evidence','missing-evidence.md','不推造缺失过程'),
]
writecsv(ROOT/'00_environment/availability.csv',[dict(feature=f,inventory_state=i,collection_state=s,actual_entry=e,evidence=v,notes=n) for f,i,s,e,v,n in availability])

events=[json.loads(l) for l in (ROOT/'data/communication_events_5m.jsonl').read_text().splitlines()]
tx=next(e for e in events if e['trace']['kind']=='Transmission'); tid=tx['trace']['payload']['transmission_id']
sample=[e for e in events if e['trace']['payload'].get('transmission_id')==tid]
sample += [next(e for e in events if e['trace']['kind']==k) for k in ['Fusion','CycleCommit']]
(ROOT/'evidence/mechanism_sample_5m.json').write_text(json.dumps({'run_id':tx['run_id'],'scope':'首次物理发送及其所有接收分支，另附首轮Fusion与CycleCommit；后两者不是仅由这一包形成','counts':dict(Counter(e['trace']['kind'] for e in sample)),'events':sample},ensure_ascii=False,indent=2)+'\n')

files=[]
for file in sorted(ROOT.rglob('*')):
    if file.is_file() and file.suffix=='.csv' and file.parent.name=='data':
        with file.open(encoding='utf-8-sig') as stream:
            reader=csv.reader(stream); columns=next(reader); count=sum(1 for _ in reader)
        files.append(dict(filename=str(file.relative_to(ROOT)), rows=count, columns=';'.join(columns), sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
writecsv(ROOT/'data-file-manifest.csv',files)
summary={'screenshots':len(manifest),'dimensions':'1920×1080','checklist_status_counts':dict(Counter(t['采集状态'] for t in task)), 'csv_tables':len(files),'missing_ids':[t['截图ID'] for t in task if t['采集状态']=='无法取得']}
(ROOT/'evidence/collection-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False))
