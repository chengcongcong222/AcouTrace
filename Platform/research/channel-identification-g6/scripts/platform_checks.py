"""Exercise published versions, validation and restart from the original frozen definition."""
from client import api,checked,archive,post,wait,ROOT,draft,LOCAL,WORK
import hashlib
import copy
import json
import subprocess
import os
from pathlib import Path
from tempfile import TemporaryDirectory

folder=ROOT/'results/platform'
path=Path(os.environ['G6_BUILD'])/'worker'
home=Path(os.environ['G6_HOME'])
browser=json.loads((folder/'browser.json').read_text())
run=browser['run']
assert checked(api.get('/runs/'+run))['lifecycle']=='Completed'
original=archive(run,folder)
definition=original['definition']
h=original['history']
cmd=h['command']
identity={'system':checked(api.get('/system/info')), 'sha256':{},'browser':run,
          'runtime':'isolated loopback / ns-3 / built SPA / real Worker'}
for binary in [path/'platform_sim_worker',path/'platform_resource_catalog_adapter',
               path/'platform_environment_asset_publisher',home/'env/ci-g6-5m-25k/field.bin',
               *sorted((ROOT.parents[1]/'frontend/dist/assets').glob('*'))]:
    identity['sha256'][binary.name]=hashlib.sha256(binary.read_bytes()).hexdigest()

# Edit the isolated draft only. This must not change the definition or the replay.
url='/authoring/drafts/experiment/'+browser['draft']
item=checked(api.get(url))
p=item['payload']
p['static_channel']['extra_loss_db']=12
p['deterministic_seed']='987'
checked(api.put(url,headers={'If-Match':str(item['revision'])},
                json=dict(kind='experiment',name=item['name'],payload=p)))
r=post('/runs/'+run+'/rerun')['run_id']
assert wait(r)['lifecycle']=='Completed'
rep=archive(r,folder)
assert rep['definition']==definition
assert rep['history']['command']['authored_definition_sha256']==cmd['authored_definition_sha256']
assert [v['trace'] for v in rep['history']['events']]==[v['trace'] for v in h['events']]
assert rep['waveform']['rx_decisions']==original['waveform']['rx_decisions']
identity.update(replay=r,traces_equal=len(h['events']),original_sha256=cmd['authored_definition_sha256'],
                new_draft_loss_db=12,new_draft_seed=987)
(folder/'identity.json').write_text(json.dumps(identity,indent=2,ensure_ascii=False)+'\n')

checks=[]
def reject(case,resp):
    assert 400<=resp.status_code<500,(case,resp.status_code,resp.text[:256])
    checks.append(dict(case=case,layer='API',status=resp.status_code,error=resp.json()['error']))

before=len(checked(api.get('/runs')))
reject('wrong-version',api.post('/static-channels/ci-5m-60m-estimate/9/publish'))
reject('foreign-band',api.post('/static-channels/green/1/publish'))
for key,value in [('bit_rate_bits_per_second','60'),('center_frequency_hz',6000),
                  ('occupied_bandwidth_hz',3500),('simulation_cycle_count','5'),('waveform_modulation','Bpsk'),
                  ('physical_layer','Channel1Abstract'),('fusion_receiver_node_id','2'),
                  ('sender',0),('receiver',1),('extra_loss_db',-1),('asset_id','green'),('version',2)]:
    exp=copy.deepcopy(p)
    (exp if key in exp else exp['static_channel'])[key]=value
    ref=draft('experiment','预期拒绝 '+key,exp)
    reject(key,api.post(f'/authoring/experiments/{ref}/runs'))
reject('paired',api.post('/run-groups',json={'draft_id':browser['draft'],'expected_revision':str(item['revision']+1),
                                            'request_idempotency_key':'invalid-g6-duplicate-pair'}))
assert len(checked(api.get('/runs')))==before

# Submit self-consistent outer digests with deliberately bad content. No successful run is allowed.
for case in ('missing-binding','legacy-schema','altered-iq','reversed','moving','wrong-field','duplicate-role'):
    d=copy.deepcopy(definition)
    b=d['static_channel']
    if case=='missing-binding': del d['static_channel']
    if case=='legacy-schema': d['schema']='ns3-factory-authored-run-v2'
    if case=='altered-iq': b['iq'][110]+=.0001
    if case=='reversed': b.update(sender=0,receiver=1)
    if case=='moving':
        for a in d['trajectory_assets']:
            for t in a['tracks']:
                if t['track_id']=='N1': t['points'][-1]['x_m']=61
    if case=='wrong-field': d['environment']['checksum']='0000000000000000'
    if case=='duplicate-role': d['experiment']['fusion_receiver_node_id']=1
    with TemporaryDirectory() as tmp:
        body=json.dumps(d,separators=(',',':')).encode()
        digest=hashlib.sha256(body).hexdigest()
        file=Path(tmp)/(digest+'.json')
        file.write_bytes(body)
        altered=dict(cmd,authored_definition_path=str(file),authored_definition_sha256=digest)
        out=subprocess.run([path/'platform_sim_worker',home/'env'],text=True,capture_output=True,
                           input=json.dumps(altered)+'\n',timeout=10)
        assert out.returncode!=0 and 'WorkerFailed' in out.stdout,(case,out.stdout[:240],out.stderr)
        checks.append(dict(case=case,layer='Worker',status=out.returncode,error=json.loads(out.stdout)))
(folder/'negative.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
print(run,r,len(checks))
