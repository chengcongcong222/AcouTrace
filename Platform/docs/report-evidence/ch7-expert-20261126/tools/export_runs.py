"""Read-only export of complete runs; counts are calculated from actual events.
No simulations, inferred missing observations or synthetic waveform data.
"""
import argparse, collections, csv, hashlib, json, pathlib, urllib.request
from decimal import Decimal
ROOT=pathlib.Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser();p.add_argument('--private',required=True,type=pathlib.Path);p.add_argument('--workspace',required=True,type=pathlib.Path);a=p.parse_args()
def savej(path,obj): path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def fetch(route,file):
    raw=urllib.request.urlopen('http://127.0.0.1:8012'+route,timeout=60).read();(a.private/file).write_bytes(raw);return raw

def csvsave(name,rows):
    assert rows
    with (ROOT/'data'/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def sec(n):return str(Decimal(str(n))/Decimal(1000000000))
index=[];scenes={};proof=[];files=[]
for demo in json.loads((ROOT/'evidence/demo-runs.json').read_text()):
    case=demo['case_id'];rid=demo['run_id']
    raw={k:fetch(f'/runs/{rid}/{k}',f'{rid}-{k}.'+('sse' if k=='events' else 'json')) for k in ['definition-context','results','events']}
    ctx=json.loads(raw['definition-context']);res=json.loads(raw['results'])
    stream=[json.loads(line[6:]) for line in raw['events'].decode().splitlines() if line.startswith('data: ')]
    ev=[e for e in stream if 'trace' in e];terminal=stream[-1];n=int(terminal['last_sequence'])
    assert [int(e['sequence']) for e in ev]==list(range(1,n+1)),'Incomplete or duplicated event stream'
    definition=(a.workspace/'run-definitions'/(ctx['definition_sha256']+'.json')).read_bytes();d=json.loads(definition)
    (ROOT/'data'/f'frozen_definition_{case}.json').write_bytes(definition)
    savej(ROOT/'data'/f'run_context_{case}.json',ctx)
    savej(ROOT/'data'/f'run_result_{case}.json',res)
    bykind=collections.defaultdict(list)
    for e in ev:bykind[e['trace']['kind']].append(e)
    receiver=str(ctx['experiment']['fusion_receiver_node_id'])
    tx={e['trace']['payload']['transmission_id']:e for e in bykind['Transmission']}
    rxs=bykind['Reception']; target=[e for e in rxs if e['trace']['payload']['receiver_node_id']==receiver]
    def payload(e):return e['trace']['payload']
    def waveformstats(receptions):
        wave=[payload(e).get('waveform') for e in receptions]
        if any(w is None for w in wave):return None,None,None
        return sum(int(w['bit_error_count']) for w in wave),sum(int(w['payload_bit_count']) for w in wave),sum(not w['crc_ok'] for w in wave)
    err,bits,crc=waveformstats(target)
    # Check all per-reception waveform summaries against the independent result DTO.
    actual={(payload(e)['transmission_id'],payload(e)['receiver_node_id']):payload(e)['waveform'] for e in rxs if payload(e).get('waveform')}
    for w in res['visualization']['waveform']:
        other=actual[(w['transmission_id'],w['receiver_node_id'])]
        assert all(w[k]==other[k] for k in ['payload_bit_count','bit_error_count','crc_ok'])
    assert len(actual)==len(res['visualization']['waveform'])
    commits=bykind['CycleCommit'];assert len(commits)==30
    rows=[];start=int(res['projection']['simulation_started_at_ns'])
    for commit in commits:
        cp=payload(commit);end=int(cp['committed_at_ns'])
        c_tx={i:e for i,e in tx.items() if start<=int(payload(e)['started_at_ns'])<end}
        c_rx=[e for e in rxs if payload(e)['transmission_id'] in c_tx]
        assert all(int(e['trace']['occurred_at_ns'])<=end for e in c_rx)
        c_target=[e for e in c_rx if payload(e)['receiver_node_id']==receiver]
        delivered=[e for e in c_target if payload(e)['disposition']=='LocalDelivery']
        sources=sorted({payload(tx[payload(e)['transmission_id']])['sender_node_id'] for e in delivered},key=int)
        fe=[e for e in bykind['Fusion'] if start<int(payload(e)['completed_at_ns'])<=end]
        er,bi,cr=waveformstats(c_target)
        notes=[]
        if len(sources)<len(d['nodes'])-1:notes.append('本周期目标接收来源未收齐')
        if not fe:notes.append('本周期未形成融合结果')
        if any(int(payload(f)['started_at_ns'])<start for f in fe):notes.append('本周期完成跨周期融合')
        row={'case_id':case,'run_id':rid,'cycle_no':int(cp['cycle_id'])+1,'cycle_start_s':sec(start),'cycle_end_s':sec(end),'planned_duration_s':sec(ctx['experiment']['planning_cycle_duration_ns']),'tx_count':len(c_tx),'rx_attempt_count':len(c_rx),'target_rx_attempt_count':len(c_target),'target_delivery_count':len(delivered),'unique_source_count':len(sources),'source_node_ids':';'.join(sources),'crc_failure_count':'' if cr is None else cr,'payload_error_bits':'' if er is None else er,'payload_compared_bits':'' if bi is None else bi,'payload_ber':'' if not bi else format(Decimal(er)/Decimal(bi),'.12E'),'completed_fusion_count':len(fe),'remarks':'；'.join(notes),'source_event_ids':';'.join(e['sequence'] for e in [*c_tx.values(),*c_rx,*fe,commit])}
        rows.append(row);start=end
    assert sum(r['tx_count'] for r in rows)==int(res['projection']['transmission_count'])
    assert sum(r['rx_attempt_count'] for r in rows)==int(res['projection']['reception_count'])
    assert sum(r['target_delivery_count'] for r in rows)==int(res['projection']['local_delivery_count'])
    assert sum(r['payload_error_bits'] for r in rows)==err and sum(r['payload_compared_bits'] for r in rows)==bits
    assert sum(r['completed_fusion_count'] for r in rows)==len(res['fusion_results'])
    csvsave(f'cycle_metrics_{case}.csv',rows)
    frows=[]
    for f in res['fusion_results']:
        sources=[s for s in res['visualization']['fusion_sources'] if s['fusion_sequence']==f['fusion_sequence']]
        sourceids=sorted({s['node_id'] for s in sources},key=int)
        assert len({(s['node_id'],s['observation_sequence']) for s in sources})==int(f['observation_count'])
        fe=next(e for e in bykind['Fusion'] if payload(e)['fusion_sequence']==f['fusion_sequence'])
        c=next(r for r in rows if Decimal(r['cycle_end_s'])==Decimal(sec(f['completed_at_ns'])))
        frows.append({'run_id':rid,'fusion_id':f['fusion_sequence'],'first_observation_sample_s':sec(f['started_at_ns']),'fusion_completed_s':sec(f['completed_at_ns']),'fusion_window_s':sec(f['fusion_period_ns']),'observation_count':f['observation_count'],'unique_source_count':len(sourceids),'source_node_ids':';'.join(sourceids),'estimated_x_m':f['estimated_target_x_meters'],'estimated_y_m':f['estimated_target_y_meters'],'residual_rms_m':'','related_cycle_no':c['cycle_no'],'source_event_ids':fe['sequence'],'observation_keys':';'.join(s['node_id']+':'+s['observation_sequence'] for s in sources)})
    csvsave(f'fusion_results_{case}.csv',frows)
    binds={str(b['node_id']):b for b in d['trajectory_bindings']};assets={t['asset_id']:t for t in d['trajectory_assets']}
    nodes=[];tracks=[]
    for node in d['nodes']:
        ni=str(node['node_id']);b=binds[ni];track=next(t for t in assets[b['asset_id']]['tracks'] if t['track_id']==b['track_id'])
        points=track['points'];moving=len({(x['x_m'],x['y_m'],x['z_m']) for x in points})>1
        common={'case_id':case,'node_id':ni,'node_role':'固定接收与融合处理节点' if ni==receiver else '移动探测与发送节点','is_moving':moving,'trajectory_id':b['asset_id'],'track_id':b['track_id']}
        nodes.append({**common,'t_s':'0','x_m':node['x_m'],'y_m':node['y_m'],'z_m':node['z_m'],'can_transmit':node['can_transmit'],'can_receive':node['can_receive']})
        for pt in points:tracks.append({**common,'t_s':sec(pt['time_ns']),'x_m':pt['x_m'],'y_m':pt['y_m'],'z_m':pt['z_m'],'point_kind':'冻结轨迹控制点'})
    csvsave(f'scene_nodes_{case}.csv',nodes);csvsave(f'trajectory_{case}.csv',tracks)
    runtime=[{'case_id':case,'run_id':rid,'node_id':payload(e)['node_id'],'t_s':sec(e['trace']['occurred_at_ns']),'x_m':payload(e)['x_meters'],'y_m':payload(e)['y_meters'],'z_m':payload(e)['z_meters'],'source_event_id':e['sequence']} for e in bykind['NodePosition']]
    csvsave(f'trajectory_runtime_{case}.csv',runtime)
    # Compact raw trace retains all actual communication and fusion records.
    compact=[e for e in ev if e['trace']['kind']!='NodePosition']
    with (ROOT/'data'/f'communication_events_{case}.jsonl').open('w') as file:
        for e in compact:file.write(json.dumps(e,ensure_ascii=False,separators=(',',':'))+'\n')
    scenes[case]={'run_id':rid,'water_depth_m':5 if case=='5m' else 15,'coordinate_system':'LocalCartesianMetersZUp','target_x_m':d['experiment']['target_x_m'],'target_y_m':d['experiment']['target_y_m'],'target_z_m':None,'truth_role':'合成方位观测参考真值；二维定位不输入目标真值；未建模目标深度','trajectory_interpolation':'冻结资产分段线性轨迹；trajectory_runtime 为真实事件时刻的位置，非另造采样曲线','runtime_position_rows':len(runtime),'trajectory_control_point_rows':len(tracks),'moving_nodes':sum(n['is_moving'] for n in nodes),'node_count':len(nodes),'environment':d['environment'],'spatial_domain':d['spatial_domain']}
    old=json.loads((a.private/(demo['historical_run_id']+'-results.json')).read_text())
    same={k:res[k]==old[k] for k in ['projection','fusion_results','visualization']}
    assert all(same.values()),same
    summary={'case_id':case,'run_id':rid,'historical_run_id':demo['historical_run_id'],'definition_sha256':ctx['definition_sha256'],'raw_definition_file_sha256':sha(definition),'complete_event_count':n,'cycles':len(rows),'transmissions':len(tx),'target_deliveries':sum(r['target_delivery_count'] for r in rows),'target_payload_errors':err,'target_payload_compared_bits':bits,'target_payload_ber':err/bits,'target_crc_failures':crc,'fusion_count':len(frows),'minimum_observations':min(int(f['observation_count']) for f in frows),'minimum_distinct_sources':min(f['unique_source_count'] for f in frows),'maximum_fusion_window_s':max(float(f['fusion_window_s']) for f in frows),'bit_rate_bps':ctx['experiment']['phy']['bit_rate_bits_per_second'],'projection_fusion_visualization_equal_to_historical':same}
    index.append(summary)
    for name,content in raw.items():files.append({'relative_private_path':f'{rid}-{name}.'+('sse' if name=='events' else 'json'),'bytes':len(content),'sha256':sha(content),'run_id':rid,'source':'GET /runs/'+rid+'/'+name})
    print(json.dumps(summary,ensure_ascii=False))
savej(ROOT/'data/scene_metadata.json',scenes);savej(ROOT/'evidence/run-index.json',index);savej(ROOT/'evidence/raw-file-index.json',files)
