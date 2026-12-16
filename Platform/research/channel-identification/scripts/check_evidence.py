"""Check the tracked research packet without network access or access to raw field recordings."""
import csv
import json
from pathlib import Path
import re
import subprocess
from PIL import Image
from inventory import ROOT, digest

LIST = ROOT/'review/artifacts.sha256'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def paths():
    names = subprocess.check_output(['git','ls-files','-z','--','.', '../../adapters/internal/directed_static_overlay.hpp'],
                                    cwd=ROOT).decode().split('\0')
    return sorted(n for n in names if n and not (n.startswith('review/') or n.endswith('.md')))


def main():
    files = paths()
    required = set()
    for line in LIST.read_text().splitlines():
        checksum,name = line.split('  ',1)
        require(name in files and name not in required and digest(ROOT/name)==checksum,
                'Missing, duplicate, or changed evidence '+name)
        required.add(name)
    require(required == set(files), 'Missing index entries '+str(set(files)-required))
    for n in files:
        require(not n.startswith('datasets/raw/') and Path(n).suffix.lower() not in
                {'.mat','.wav','.zip','.npz','.pyc'}, 'Raw or transient data present')
    for p in [ROOT/'README.md', *sorted((ROOT/'review').glob('*.md'))]:
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if '://' not in link and not link.startswith('#'):
                require((p.parent/link.split('#')[0]).exists(),'Broken link '+link)
    figures = ROOT/'results/figures'
    for name in ['waveforms','prediction','response','sweep','consistency','reuse','green']:
        require((figures/(name+'.svg')).exists(), 'Missing vector '+name)
        with Image.open(figures/(name+'.png')) as im:
            require(im.width in (5952,5953) and all(abs(v-900)<.01 for v in im.info['dpi']),
                    'Invalid print settings '+name)
            im.verify()
    console = ROOT/'results/console'
    log = json.loads((console/'events.json').read_text())
    require(log['output_matches_cli'] and log['config']==digest(ROOT/'configs/binding.json')
            and len(log['buttons'])==3,'Unverified console')
    for b,name in zip(log['buttons'],['publication','binding','runs']):
        path = console/(name+'.png')
        with Image.open(path) as im:
            require(im.size==(b['width'],b['height']) and digest(path)==b['sha256'],
                    'Capture mismatch '+name)
            im.verify()
    with (ROOT/'results/public/green.csv').open() as f:
        g = list(csv.DictReader(f))
    require(len(g)==64 and all(int(r['green_index_zero_based'])==i and
            r['pairing']=='UNPAIRED' and r['sodac_cycle']=='UNKNOWN' for i,r in enumerate(g)),
            'Unjustified field trial pairing')
    print(len(files),'files verified, links OK, 7 print pairs, 3 native captures, no raw field data')


if __name__ == '__main__':
    main()
