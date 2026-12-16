"""Compare each historical result via the API and verify frozen definitions, events and archive checksums."""
import json,sqlite3,hashlib,sys,os,collections
from pathlib import Path
from urllib.request import urlopen

name=sys.argv[1]
out=Path(os.environ['E'])
port=18675 if name=='copy' else 8012
base=f'http://127.0.0.1:{port}/'
data=Path(os.environ['DAT' if port==18675 else 'RETAINED_DATA'])
def get(path):
    return json.load(urlopen(base+path,timeout=45))
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(d):return sha(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
def save(path,doc):path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
before=name=='before'
old=before or name=='rollback'
ready=get('ready')
info=get('system/info')
assert ready['status']=='ready' and info['runtime_mode']=='single-active-run-durable-history'
if not old:
    assert info['build']['source_revision']==os.environ['RC']
    assert info['interfaces']['frontend_release']=='index-1vKL52JQ.js'
    caps=get('channel-identification/capabilities')
    assert caps['available'] and caps['revision']==os.environ['RC']
    save(out/(name+'-capabilities.json'),caps)
save(out/(name+'-info.json'),info)
save(out/(name+'-ready.json'),ready)
catalog=get('algorithms')
alg=catalog['algorithms']
assert len(alg)==5
if not old:assert catalog['worker_sha256']==sha((Path(os.environ['BUILD'])/'worker/platform_sim_worker').read_bytes())
save(out/(name+'-algorithms.json'),catalog)
items=get('runs')
assert all(x['lifecycle']=='Completed' and x['result_available'] and x['event_stream_complete'] and not x['history_error'] for x in items)
assert {i['run_id']for i in get('results')}=={i['run_id']for i in items}
stats={}
for path in ('trajectories','authoring/experiment-presets','recorded-channels','recorded-noise','environments','authoring/drafts'):
    objects=get(path)
    if path=='environments' and not old:
        assert sum(v['environment_asset_id']=='ci-g6-5m-25k' for v in objects)==1
        objects=[v for v in objects if v['environment_asset_id']!='ci-g6-5m-25k']
    stats[path]=sorted(digest(r) for r in objects)
stats['algorithms']=sorted(digest(r) for r in alg)
ref={} if before else json.loads((out/'before-history.json').read_bytes())
copies={r['run_id']:r for r in items if before or r['run_id'] in ref['rows']}
assert copies and (before or set(copies)==set(ref['rows']))
if name!='copy':assert len(copies)==len(items)
dbfile=data/'workspace/run-history.sqlite3'
assert not dbfile.with_name(dbfile.name+'-wal').exists()
rows={}
with sqlite3.connect(f'file:{dbfile}?mode=ro&immutable=1',uri=True) as db:
    assert db.execute('pragma integrity_check').fetchone()==('ok',)
    for rid,body,chk in db.execute('select id,body,sha256 from runs order by id'):
        if rid not in copies:continue
        assert sha(body.encode())==chk
        obj=json.loads(body)
        assert rid==obj['command']['run_id']
        path=Path(obj['command']['authored_definition_path'])
        assert sha(path.read_bytes())==obj['command']['authored_definition_sha256']
        rr=get('runs/'+rid+'/results')
        assert rr['run_id']==rid
        for key,value in obj['result'].items():
            assert rr[key]==value,(key,rid)
        rows[rid]=dict(events=len(obj['events']),archive=chk,result=digest(rr),definition=sha(path.read_bytes()))
assert set(rows)==set(copies)
report=dict(count=len(rows),events=sum(r['events'] for r in rows.values()),resources=stats,rows=rows)
save(out/(name+'-history.json'),report)
print(name,len(rows),report['events'],{k:len(v) for k,v in stats.items()},flush=True)
if not before:
    assert rows==ref['rows'],[rid for rid,v in rows.items() if v!=ref['rows'][rid]]
    for k,items in ref['resources'].items():
        if name=='copy' and k in ('trajectories','authoring/drafts'):
            assert set(items)<=set(stats[k]),k
        else:assert stats[k]==items,k
print(name,'all historical results and resources checked')
