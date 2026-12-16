"""Read-only local rollback archive. Never stops services. Rejects unstable inputs."""
from pathlib import Path
import argparse, hashlib, json, os, sqlite3, shlex, subprocess, tarfile
from baseline import sha, dump
parser=argparse.ArgumentParser()
parser.add_argument('destination',type=Path)
parser.add_argument('--cold',action='store_true')
args=parser.parse_args()
intro=json.loads((Path(__file__).parents[1]/'evidence/primary.json').read_bytes())
profile={k:Path(v['path']) for k,v in intro['profile'].items()}
root=Path(intro['processes']['8012']['cwd'])
v=root/'Platform'
data=profile['PLATFORM_AUTHORING_WORKSPACE'].parent
build=profile['PLATFORM_DEMO_BUILD_DIR']
def stopped():
    listing=subprocess.check_output(['ss','-ltn'],text=True)
    if args.cold and any(':'+p+' ' in listing for p in ['4182','8012']):
        raise SystemExit('Cold archive requires the approved service stop first.')
stopped()
def paths():
    roots=[data, data.parent/'algorithms', data.parent/'algorithm-builds',data.parent/'tools',
           root/'start-platform.sh', v/'scripts', v/'frontend/.tools', v/'frontend/node_modules',
           v/'frontend/package.json',v/'frontend/package-lock.json',v/'frontend/vite.config.ts',
           build/'worker',build/'backend/venv']
    for k,p in profile.items():
        if k not in ('PLATFORM_DEMO_BUILD_DIR','PLATFORM_DEMO_STATE_DIR'):
            roots.append(p)
    for p in (v/'frontend/.tools').iterdir():
        roots.append(p.resolve())
    p=profile['PLATFORM_LOCAL_PROFILE']
    seen=set()
    while p not in seen:
        roots.append(p)
        seen.add(p)
        nxt=[shlex.split(line)[1] for line in p.read_text().splitlines() if line.startswith('source ')]
        if not nxt:break
        p=Path(nxt[0])
        assert p.is_absolute()
    changed=subprocess.check_output(['git','-C',v,'ls-files','--modified','--others','--exclude-standard','-z']).decode().split('\0')
    roots.extend(v/f for f in changed if f)
    include=set()
    while roots:
        p=roots.pop()
        if p in include or '__pycache__' in p.parts:continue
        if p.is_symlink():
            include.add(p)
            if str(p.resolve()).startswith('/home/'):roots.append(p.resolve())
        elif p.is_file():include.add(p)
        elif p.is_dir():
            include.add(p)
            roots.extend(p.iterdir())
    return sorted(include)

def scan():
    return {str(p.relative_to('/')): ('link:'+os.readlink(p) if p.is_symlink() else sha(p) if p.is_file() else 'dir') for p in paths()}
def checkdb():
    path=data/'workspace/run-history.sqlite3'
    assert not any(path.with_name(path.name+s).exists() for s in ['-wal','-journal'])
    with sqlite3.connect(f'file:{path}?mode=ro&immutable=1',uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        return db.execute('select count(*) from runs').fetchone()[0]
count=checkdb()
out=args.destination.resolve()
assert data not in out.parents and root not in out.parents
out.mkdir(mode=0o700,parents=True,exist_ok=False)
state=scan()
dump(out/'files.json',state)
archive=out/'stable.tar.gz'
with tarfile.open(archive,'x:gz',compresslevel=1) as dest:
    for name in state:dest.add(Path('/')/name,arcname=name,recursive=False)
seen=set()
with tarfile.open(archive,'r|gz') as tf:
    for m in tf:
        assert m.name in state and m.name not in seen
        seen.add(m.name)
        actual=('link:'+m.linkname if m.issym() else 'dir' if m.isdir() else state[m.linkname] if m.islnk()
                else hashlib.file_digest(tf.extractfile(m),'sha256').hexdigest())
        assert actual==state[m.name],m.name
assert seen==set(state) and state==scan() and count==checkdb()
stopped()
report=dict(mode='cold' if args.cold else 'online-stable-snapshot',release=intro['system']['release_id'],
    inventory_sha256=sha(out/'files.json'),archive_sha256=sha(archive),archive_bytes=archive.stat().st_size,
    entries=len(seen),runs=count,sqlite_integrity='ok',contents_verified=True,source_unchanged=True)
dump(out/'verified.json',report)
print(json.dumps(report))
