from pathlib import Path
import sys,json,os,hashlib,urllib.request
p=lambda k: Path(os.environ[k])
def sha(b):return hashlib.sha256(b).hexdigest()
def web(host,item):
    return urllib.request.urlopen('http://127.0.0.1:'+str(host)+'/'+item,timeout=12).read()
info=json.loads(web(8012,'system/info'))
assert info['build']['source_revision']==os.environ['RC']
assert info['release_id']=='ACOUTRACE-RC5-978D802' and info['runtime_mode']=='single-active-run-durable-history'
assert json.loads(web(8012,'ready'))['status']=='ready'
assert json.loads(web(8012,'channel-identification/capabilities'))['available']
dist=p('F')/'frontend/dist'
signatures={}
for file in [dist/'index.html',*(dist/'assets').iterdir()]:
    identity=str(file.relative_to(dist))
    assert file.read_bytes()==web(4182,identity)
    signatures[identity]=sha(file.read_bytes())
pid=(p('Q')/'state/pids/backend.pid').read_text().strip()
env=dict(i.split('=',1) for i in Path('/proc',pid,'environ').read_text().split('\0') if i.startswith('PLATFORM_'))
assert env['PLATFORM_RUN_HISTORY']=='1' and env['PLATFORM_DETECTION_V2_FUSION_NS']=='76000'
assert env['PLATFORM_SOURCE_REVISION']==os.environ['RC']
assert env['PLATFORM_AUTHORING_WORKSPACE']==str(p('RETAINED_DATA')/'workspace')
assert not env.get('PLATFORM_BEARING_EVIDENCE') and not env.get('PLATFORM_GEOMETRY_RX_DIAGNOSTICS')
old=json.loads((p('F')/os.environ['T']/'evidence/primary.json').read_bytes())
for key in ('BEARING_EVIDENCE_WORKER','DETECTION_V2_WORKER','DETECTION_V31_WORKER','SIM_WORKER','RESOURCE_CATALOG_ADAPTER','ENVIRONMENT_ASSET_PUBLISHER','TRAJECTORY_GENERATOR','BELLHOP_EXECUTABLE'):
    binary=Path(env['PLATFORM_'+key])
    signatures[key]=sha(binary.read_bytes())
    if key.endswith('_WORKER') and key!='SIM_WORKER':
        assert signatures[key]==old['profile']['PLATFORM_'+key]['sha256']
assert json.loads(web(8012,'algorithms'))==json.loads((p('E')/'copy-algorithms.json').read_bytes())
assert signatures['SIM_WORKER']==json.loads(web(8012,'algorithms'))['worker_sha256']
report=dict(revision=os.environ['RC'],pid=pid,run_history=env['PLATFORM_RUN_HISTORY'],fusion_ns=int(env['PLATFORM_DETECTION_V2_FUSION_NS']),sha256=signatures)
(p('E')/(sys.argv[1]+'-identity.json')).write_text(json.dumps(report,indent=2)+'\n')
print(sys.argv[1],'identity ok',pid,signatures['SIM_WORKER'])
