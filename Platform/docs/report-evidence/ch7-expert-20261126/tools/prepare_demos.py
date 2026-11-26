"""Copy the exact historical authoring inputs to new, labeled demonstration drafts.
Run once; the output index makes repeating this collector non-destructive.
"""
import argparse, copy, csv, json, pathlib, urllib.request
ROOT=pathlib.Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser();p.add_argument('--workspace',type=pathlib.Path,required=True);args=p.parse_args()
index=ROOT/'evidence/demo-drafts.json'
if index.exists():
    print(index.read_text());raise SystemExit(0)
def request(route,body=None):
    req=urllib.request.Request('http://127.0.0.1:8012'+route,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(req,timeout=20))
assert not any(r['lifecycle'] in ('Running','Queued','Starting') for r in request('/runs'))
rows=[]
for case,rid in [('5m','run-00afd996501046dc867bcf4574f68359'),('15m','run-b58a5d9047ee4cf6ab6088ee949e7159')]:
    ctx=request(f'/runs/{rid}/definition-context')
    originals={}
    for kind in ['scenario','experiment']:
        obj=ctx[kind];id=obj[kind+'_id']
        originals[kind]=json.loads((args.workspace/'published'/kind/(id+'.json')).read_text())
        (ROOT/'data'/f'published_{kind}_{case}.json').write_text(json.dumps(originals[kind],ensure_ascii=False,indent=2)+'\n')
    sp=copy.deepcopy(originals['scenario']['payload']);sp.pop('preset_case_id',None)
    scene=request('/authoring/drafts',{'kind':'scenario','name':f'素材采集 · {case} · 原30周期布设','payload':sp})
    ep=copy.deepcopy(originals['experiment']['payload']);ep.pop('preset_case_id',None)
    ep['scenario_id']=scene['draft_id'];ep['scenario_revision']=scene['revision']
    exp=request('/authoring/drafts',{'kind':'experiment','name':f'素材采集 · 黄河{5 if case=="5m" else 7}移动节点-{case} · 30周期','payload':ep})
    rows.append({'case_id':case,'historical_run_id':rid,'historical_definition_sha256':ctx['definition_sha256'],'scenario':scene,'experiment':exp,'copy_method':'authoring API duplicate; original drafts and resources unchanged; preset_case_id removed to avoid taking over case shortcuts'})
    index.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
print(json.dumps([{'case':r['case_id'],'draft':r['experiment']['draft_id']} for r in rows],ensure_ascii=False))
