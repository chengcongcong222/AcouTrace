import sys,os,json,collections,urllib.request,subprocess,hashlib
from pathlib import Path
def get(endpoint):
    return json.load(urllib.request.urlopen('http://127.0.0.1:8012/'+endpoint,timeout=10))
p=Path(os.environ['RETAINED_DATA'])/'workspace'
name=sys.argv[1]
before=json.loads((Path(os.environ['E'])/'before-history.json').read_text())
info=get('system/info')
a=get('runs')
b=[json.loads(f.read_bytes()) for f in (p/'builds').glob('*.json')]
jobs=[] if name=='before' else get('channel-identification/jobs')
children=[]
assert info['runtime_mode']=='single-active-run-durable-history'
assert len(a)==len(before['rows']) and all(r['run_id']in before['rows'] and r['lifecycle']=='Completed' and r['result_available'] and r['event_stream_complete'] for r in a)
assert all(r['state']in ['Failed','Completed','Cancelled']for r in b)
assert not get('run-groups') and not get('file-experiments')
assert not [j for j in jobs if j['status'].lower() in ('queued','pending','running','processing')]
for f in Path('/proc').glob('[0-9]*/exe'):
    try:path=f.readlink()
    except OSError:continue
    if path.name in ('platform_sim_worker','bellhopcxx2d','platform_environment_asset_publisher','platform_trajectory_generator_bridge'):children.append(str(path))
assert not children,children
ts=collections.Counter(v['state']for v in b)
obj=dict(stage=name,release=info['release_id'],completed=len(a),environment_builds=ts,active_processes=children,channel_jobs=len(jobs),file_transfers=0,run_groups=0)
print(obj,flush=True)
(Path(os.environ['E'])/('idle-'+name+'.json')).write_text(json.dumps(obj,indent=2)+'\n')
