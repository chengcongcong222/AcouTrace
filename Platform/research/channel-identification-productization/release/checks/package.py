"""Audit the release and optionally assemble committed inputs and records, without a live database."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile

root = Path(__file__).resolve().parents[1]
project = root.parent
platform = project.parents[1]
ui = root / 'evidence/ui'
old = project / 'evidence/rc'
app_revision = '374dad2e2c6802835719e14f474f66f01411ee36'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(['git','-C',platform,*args])


def validate(write):
    manifest = root / 'manifest.csv'
    entries = [['file','bytes','sha256']]
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p == manifest or '__pycache__' in p.parts:
            continue
        b = p.read_bytes()
        entries.append([p.relative_to(root).as_posix(), str(len(b)), sha(b)])
        if p.suffix == '.md':
            for target in re.findall(r'\]\(([^)#]+)', b.decode()):
                if '://' not in target:
                    assert (p.parent / target).exists() or (write and target=='manifest.csv'),target
    data = json.loads((ui/'system.json').read_bytes())
    assert data['build']['source_revision'] == app_revision
    pages = [json.loads(line) for line in (ui/'pages.ndjson').read_text().splitlines()]
    assert len(pages) == len({v['name'] for v in pages}) == 21
    for page in pages:
        size = page['viewport']
        data = (ui / (page['name']+'.png')).read_bytes()
        assert struct.unpack('>II',data[16:24]) == (size['width'],size['height'])
        assert page['url'].startswith('http://127.0.0.1:18673/')
    for path in [ui/'prediction',old/'delivery',old/'fusion-windows']:
        assert ET.parse(path.with_suffix('.svg')).getroot().tag.endswith('svg')
        b = path.with_suffix('.png').read_bytes()
        assert struct.unpack('>I',b[16:20])[0] == 5953
        assert struct.unpack_from('>IIB',b,b.index(b'pHYs')+4) == (35433,35433,1)
    if write:
        with manifest.open('w', newline='') as f:
            csv.writer(f, lineterminator='\n').writerows(entries)
    with manifest.open() as f:
        assert list(csv.reader(f)) == entries
    print(len(entries)-1,'release files checked, 21 native screenshots, 3 print panels at 900 dpi')


def bundle(destination, environment):
    assert not git('status','--porcelain','--','.'), 'Only package the committed tree'
    rev = git('rev-parse','HEAD').decode().strip()
    assert not git('diff','--name-only',app_revision,rev,'--','.',':!research/channel-identification-productization')
    inputs = [project.relative_to(platform).as_posix(),
              'research/channel-identification/assets',
              'research/channel-identification/results/known/25000.arr.gz',
              'research/channel-identification-g6/configs',
              'research/channel-identification-g6/scripts',
              'backend/src/ns3_factory_backend/identification/demos',
              'backend/src/ns3_factory_backend/identification/contracts',
              'backend/tools/channel_candidate.py']
    paths = git('ls-files','-z','--',*inputs).decode().split('\0')
    files = {name:(platform/name).read_bytes() for name in paths if name}
    for name in ('field.bin','manifest.txt'):
        content = (environment / name).read_bytes()
        assert sha(content) in (root/'evidence/build.txt').read_text()
        files['environment/ci-g6-5m-25k/'+name] = content
    folder = project.relative_to(platform).as_posix()
    files['00_README.md'] = f"""# AcouTrace 信道辨识与复用演示包

[操作入口]({folder}/release/GUIDE.md) · [素材索引]({folder}/release/MEDIA.md) · [本轮复核]({folder}/release/README.md) · [部署与回滚]({folder}/release/DEPLOY.md)

- 应用受测提交 {app_revision}
- [完整 Git 提交](https://github.com/chengcongcong222/AcouTrace/tree/{rev}) 包含交付记录及脚本。
- [可直接导入的两套标准包](backend/src/ns3_factory_backend/identification/demos/) 与 [来源](./{folder}/adapters/README.md)。请选择单个 .channel.zip 导入。Green 限分析。
- [六节点轨迹与参数]({folder}/release/evidence/ui/demo/)及[固定基础场](environment/ci-g6-5m-25k/)。基础场仅供隔离复现，不能替换原环境。
- [本轮截图和原始记录]({folder}/release/evidence/ui/)与[前次四组对照]({folder}/evidence/rc/)分别存放。链接中的 localhost 记录对应本机隔离工作区。
- 本包提供演示数据与审阅材料，应用程序按固定提交取得。脚本从仓库 Platform 目录执行。包内 SHA256SUMS 覆盖其余文件，建议解压到短路径。
""".encode()
    hashes = {k:sha(v) for k,v in sorted(files.items())}
    files['SHA256SUMS'] = ''.join(f'{v}  {k}\n' for k,v in hashes.items()).encode()
    with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,body in files.items():
            z.writestr(name,body)
    with zipfile.ZipFile(destination) as z:
        assert not z.testzip()
        assert len(set(z.namelist())) == len(files) == len(z.namelist())
        assert all(sha(z.read(k)) == v for k,v in hashes.items())
    print(destination, destination.stat().st_size, len(files), sha(destination.read_bytes()))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    cli.add_argument('--zip',type=Path)
    cli.add_argument('--env',type=Path)
    args = cli.parse_args()
    validate(args.write)
    if args.zip:
        assert args.env and not args.write
        bundle(args.zip,args.env)
