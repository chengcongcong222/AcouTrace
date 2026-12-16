"""After stopping only the isolated candidate, test copy/restore in a separate empty directory.
Call prepare, start on the copy, call probe, stop the copy and restart the untouched RC.
"""
from pathlib import Path
import csv,fcntl,gzip,hashlib,json,os,shutil,sqlite3,sys

original=Path(os.environ['SOURCE_RC']).resolve()
dest=Path(os.environ['G6_HOME']).resolve()
out=Path(os.environ['SHOTS'])
legacy=Path(__file__).resolve().parents[2]/'channel-identification-g6/results/matrix'
row=next(x for x in csv.DictReader((legacy/'index.csv').open()) if x['variant']=='estimate_loss_26dB')
raw=(legacy/'raw'/(row['run_id']+'.json.gz')).read_bytes()
def sha(b):
    return hashlib.sha256(b).hexdigest()
assert sha(raw)==row['bundle_sha256']
source=json.loads(gzip.decompress(raw))
def inventory(root):
    return {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file()}
def exclusive(root):
    marker=(root/'.channel-rc').open('rb')
    fcntl.flock(marker,fcntl.LOCK_EX|fcntl.LOCK_NB)
    return marker
def write(name, obj):
    (out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def stage():
    from ns3_factory_backend.run_history import RunHistory
    lock=exclusive(original)
    assert not dest.exists() and original not in dest.parents
    inventory_orig=inventory(original)
    shutil.copytree(original,dest)
    assert inventory(dest)==inventory_orig
    write('backup.json',inventory_orig)
    # Only the clone is changed. Repoint paths to contemporary definitions, never rewrite their bytes.
    work=dest/'workspace'
    history=RunHistory(work/'run-history.sqlite3')
    with history.connect() as db:
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
        rows=[json.loads(d) for d, in db.execute('select body from runs')]
    payload=json.dumps(source['definition'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    assert sha(payload)==row['definition_sha256']
    (work/'run-definitions'/(row['definition_sha256']+'.json')).write_bytes(payload)
    rows.append(source['history'])
    for item in rows:
        c=item['command']
        p=work/'run-definitions'/(c['authored_definition_sha256']+'.json')
        assert sha(p.read_bytes())==c['authored_definition_sha256']
        c['authored_definition_path']=str(p)
    history.save_many(rows)
    print('Restored',len(inventory_orig),'files, injected G6',row['run_id'])
def probe():
    from lab import C,archive
    from matrix import same
    assert inventory(original)==json.loads((out/'backup.json').read_text())
    absent=C.api.post('/runs/'+row['run_id']+'/rerun')
    assert absent.status_code==404 and absent.json()['error']['code']=='TrajectoryNotFound'
    write('missing-track.json',absent.json())
    C.setup()  # import the original G6 six fixed tracks via its published import recipe
    checks=[]
    for run in [row['run_id'],json.loads((out/'history.json').read_text())['run']]:
        orig=source if run==row['run_id'] else json.loads(gzip.decompress((out/'raw'/(run+'.json.gz')).read_bytes()))
        assert C.checked(C.api.get('/runs/'+run))['lifecycle']=='Completed'
        replay=C.post('/runs/'+run+'/rerun')['run_id']
        result=archive(replay)
        same(orig,result)
        checks.append(dict(original=run,repeat=replay,identical_events=len(result['history']['events']),definition_sha256=result['waveform']['definition_sha256'],schema=result['definition']['schema']))
    write('restore.json',checks)
    print(checks)
if __name__=='__main__':
    {'prepare':stage,'probe':probe}[sys.argv[1]]()
