"""Run the pre-registered factorial matrix once, using the actual service."""
from client import ROOT,P,post,payload,draft,wait,archive,api,checked
import hashlib
import itertools
import json
import csv

dest=ROOT/'results/matrix'
raw=dest/'raw'
dest.mkdir(exist_ok=True)
identity=json.loads((ROOT/'results/platform/identity.json').read_text())
if checked(api.get('/system/info'))['simulation'] != identity['system']['simulation']:
    raise ValueError("Unexpected simulator")
with (dest/'index.csv').open('x',newline='') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['seed','noise_psd_db','variant','run_id','state','definition_sha256','bundle_sha256'])
    for seed,psd,variant in itertools.product(P['seeds'],P['noise_psd_db'],P['variants']):
        experiment=draft('experiment','浅水固定站位 · 信道复用对照',payload(variant,seed,psd))
        run=post(f'/authoring/experiments/{experiment}/runs')['run_id']
        state=wait(run)
        bundle=archive(run,raw)
        file=raw/f'{run}.json.gz'
        writer.writerow([seed,psd,variant,run,state['lifecycle'],
                         bundle['history']['command']['authored_definition_sha256'],
                         hashlib.sha256(file.read_bytes()).hexdigest()])
        f.flush()
        print(seed,psd,variant,run,state['lifecycle'],state['failure'],flush=True)
