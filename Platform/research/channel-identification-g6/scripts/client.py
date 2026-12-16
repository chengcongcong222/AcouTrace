import json
import gzip
import os
import sqlite3
import time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT/'.local'
LOCAL.mkdir(exist_ok=True)
WORK = Path(os.environ['G6_HOME'])/'workspace'
P = json.loads((ROOT/'configs/design.json').read_text())['worker']
api = httpx.Client(base_url='http://127.0.0.1:18673',timeout=90,trust_env=False)


def checked(resp):
    if not resp.is_success:
        raise RuntimeError((resp.url,resp.status_code,resp.text[:1000]))
    return resp.json()


def post(path,**data):
    return checked(api.post(path,json=data))


def draft(kind,name,payload):
    obj=post('/authoring/drafts',kind=kind,name=name,payload=payload)
    if obj['validation_issues']:
        raise ValueError(obj['validation_issues'])
    return obj['draft_id']


def setup():
    lines = ['track_id,time_s,x_m,y_m,z_m']
    nodes,links=[],[]
    for i,(x,y,z) in enumerate(P['node_xyz_m']):
        for t in (0,60):
            lines.append(f'N{i},{t},{x},{y},{z}')
        nodes.append(dict(node_id=str(i),can_transmit=i!=0,can_receive=True,duplex_mode='HalfDuplex',
                          initial_position=dict(x_meters=x,y_meters=y,z_meters=z)))
        links.append(dict(node_id=str(i),asset_id='ci-g6-tracks',version=1,track_id=f'N{i}'))
    post('/authoring/trajectories/import-csv',asset_id='ci-g6-tracks',version=1,
         name='浅水固定站位',content='\n'.join(lines)+'\n')
    scene=draft('scenario','浅水六节点 · 60 m 指定链路',dict(environment_asset_id='ci-g6-5m-25k',
        environment_version=1,nodes=nodes,trajectory_bindings=links,fusion_center_node_id='0'))
    (LOCAL/'scene').write_text(scene)
    return scene


def payload(variant,seed,psd):
    x,y=P['target_xy_m']
    p=dict(scenario_id=(LOCAL/'scene').read_text(),execution_mode='PlanningV1',routing_mode='Direct',
           workload=P['business'],mac_mode='AdaptiveTdma',planning_cycle_duration_ns=str(P['period_s']*10**9),
           adaptive_tdma=dict(safety_margin_ns='0'),physical_layer='Channel2Waveform',waveform_modulation=P['modem'],
           waveform_noise='Awgn',waveform_noise_psd_db_re_1upa2_per_hz=psd,
           deterministic_seed=str(seed),simulation_cycle_count=str(P['cycles']),
           bit_rate_bits_per_second=str(P['rate_bps']),center_frequency_hz=25000,occupied_bandwidth_hz=4000,
           source_level_db=P['source_db'],fusion_receiver_node_id='0',target_x_m=x,target_y_m=y,
           minimum_bearing_points=str(P['minimum_observations']),maximum_fusion_period_ns='180000000000')
    if variant!='geometry':
        i,j=P['binding']
        p['static_channel']=dict(asset_id='ci-5m-60m-'+variant.split('_')[0],version=1,sender=i,receiver=j,
                                 extra_loss_db=26 if variant=='estimate_loss_26dB' else 0)
    return p


def wait(run):
    for _ in range(900):
        item=checked(api.get('/runs/'+run))
        if item['lifecycle'] in ('Completed','Failed','Cancelled','Canceled'):
            return item
        time.sleep(.1)
    raise TimeoutError(run)


def history(run):
    with sqlite3.connect(WORK/'run-history.sqlite3') as con:
        row=con.execute('select body,sha256 from runs where id=?',(run,)).fetchone()
        import hashlib
        assert hashlib.sha256(row[0].encode()).hexdigest()==row[1]
        return json.loads(row[0])


def archive(run, folder):
    folder.mkdir(exist_ok=True,parents=True)
    record=history(run)
    command=record['command']
    path=Path(command['authored_definition_path'])
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest()==command['authored_definition_sha256']
    bundle=dict(history=record,definition=json.loads(path.read_bytes()),
                context=checked(api.get(f'/runs/{run}/definition-context')))
    evidence=WORK/'bearing-evidence'/f'{run}.json'
    if evidence.exists():
        bundle['waveform']=json.loads(evidence.read_bytes())
    file=folder/f'{run}.json.gz'
    body=json.dumps(bundle,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    file.write_bytes(gzip.compress(body,mtime=0))
    return bundle


if __name__=='__main__':
    if not (LOCAL/'scene').exists():
        setup()
    exp=draft('experiment','浅水六节点 · 指定链路验证',payload('geometry',P['seeds'][0],P['noise_psd_db'][0]))
    (LOCAL/'draft').write_text(exp)
    print(exp)
