"""Read-only comparison of live launch paths with the V3.1 checkpoint and the staged release."""
import csv, hashlib, json, os, re, subprocess, urllib.request
from pathlib import Path

def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def live():
    values = {}
    listing = subprocess.check_output(['ss','-ltnp'], text=True)
    for port in (8012,4182):
        row = next(r for r in listing.splitlines() if f'127.0.0.1:{port} ' in r)
        pid = int(re.search(r'pid=(\d+)',row)[1])
        base = Path(f'/proc/{pid}')
        env = dict(e.split('=',1) for e in (base/'environ').read_text().split('\0') if '=' in e)
        values[port] = (pid,(base/'cwd').resolve(), (base/'cmdline').read_text().strip('\0').split('\0'), env)
    return values

def files(root):
    return {str(p.relative_to(root)):sha(p) for p in sorted(root.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}

def dump(p,v):
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

def git(root,*args):
    return subprocess.check_output(['git','-C',root,*args],text=True).strip()

def main():
    out=Path(os.environ["AUDIT"])
    old=Path(os.environ["L"])
    assert git(old,'rev-parse','HEAD')=='3dfbc0443690b5f62beec4b2e04a31fd80d906ec'
    assert not git(old,'status','--porcelain')
    data=live()
    pid,repo,cmd,e=data[8012]
    v=repo/'Platform'
    assert v==Path(os.environ['V'])
    installed=Path(e['PYTHONPATH'])
    dist=Path(e['PLATFORM_FRONTEND_DIST_ROOT'])
    assert str(dist) in data[4182][2]
    source=files(old/'backend/src')
    assert files(installed)==source
    ui=files(dist)
    assert files(Path(os.environ['P'])/'old/frontend/dist')==ui
    for f, value in ui.items():
        result=urllib.request.urlopen('http://127.0.0.1:4182/'+f,timeout=5).read()
        assert hashlib.sha256(result).hexdigest()==value
    paths={k:Path(value) for k,value in e.items() if k.startswith('PLATFORM_') and value.startswith('/')}
    identity={k:dict(path=str(p),target=str(p.resolve()),sha256=sha(p) if p.is_file() else None) for k,p in sorted(paths.items())}
    assert '/Platform' in (Path(e['PLATFORM_DETECTION_V31_WORKER']).parents[1]/'CMakeCache.txt').read_text()
    paths_changed=git(v,'diff','--name-only','--relative','HEAD','--','.').splitlines()
    extra=git(v,'ls-files','--others','--exclude-standard').splitlines()
    status=[]
    for name in sorted(set(paths_changed+extra)):
        def digest(p):
            return sha(p/name) if (p/name).is_file() else ''
        original,stable,rc=[digest(p) for p in (v,old,Path.cwd())]
        kind='tracked' if name in paths_changed else 'untracked'
        if kind=='tracked': assert original==stable and original, name
        status.append([name,kind,original,stable,rc,'same' if rc==original else 'modified' if rc else 'local-only'])
    with (out/'working-tree.csv').open('w',newline='') as fp:
        table=csv.writer(fp,lineterminator='\n')
        table.writerow(['relative_to_Platform','original','working_sha256','checkpoint_sha256','candidate_sha256','candidate'])
        table.writerows(status)
    desc=json.load(urllib.request.urlopen('http://127.0.0.1:8012/system/info',timeout=5))
    assert desc['build']['source_revision']==e['PLATFORM_SOURCE_REVISION']
    dump(out/'primary.json',dict(system=desc,processes={port:dict(pid=p,cwd=str(c),command=args) for port,(p,c,args,_) in data.items()},
         profile=identity,frontend_files=ui,rebuilt_identical=True,installed_backend_matches_3dfbc04=len(source),
         matching_tracked_edits=len(paths_changed),untracked=len(extra),fusion_ns=int(e['PLATFORM_DETECTION_V2_FUSION_NS']),
         local_base=git(v,'rev-parse','HEAD'),checkpoint=git(old,'rev-parse','HEAD')))
    print('frontend identical',len(ui),'backend identical',len(source),'tracked edits match',len(paths_changed),'untracked',len(extra))
    print('local-only outside docs:',[s[0] for s in status if s[-1]=='local-only' and not s[0].startswith('docs/')])

if __name__=='__main__': main()
