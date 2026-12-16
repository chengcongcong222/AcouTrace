"""Preflight and run the frozen study with a new ns-3 process per scenario and treatment."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from inventory import ROOT, digest, table
from publish import CAT, KINDS, OUT, check, write

CFG = ROOT/'configs/binding.json'
EXE = ROOT/'.local/build/study'
DST = ROOT/'results/reuse'


# Pin the G4 definition, including the noise seed and all non-selected edges.
FROZEN='ac80a64187777191bf2bac396b20eca46c18bf673248d2a90d42580951a0312a'


def preflight(config=CFG, catalog=CAT):
    if not __debug__:
        raise RuntimeError('Study consistency checks require Python without -O')
    p=json.loads(config.read_text())
    if p['schema']!='study-directed-static-v1' or p['source']!='simulation_bellhop_static':
        raise ValueError('Unsupported source')
    if p['binding']!=[1,0] or p['node_xyz_m'][:2]!=[[0,0,-2],[60,0,-2]]:
        raise ValueError('No matching edge or geometry')
    if (p['fc_hz'],p['emission_bandwidth_hz'],p['fs_hz'])!=(25000,4000,8000):
        raise ValueError('Unverified carrier or sample rate')
    if p['slot_ns']*max(map(len,p['scenarios'].values()))>p['valid_until_ns'] or p['valid_until_ns']>60_000_000_000:
        raise ValueError('Slot outside validity')
    if (p['variants']!=['geometry','reference','estimate'] or p['scenarios']!={'single':[1],'mixed':[1,2,3,4,5]}
        or p['geometry_asset']!='results/known/25000.arr.gz'):
        raise ValueError('Unfrozen study composition')
    canonical=json.dumps(p,sort_keys=True,allow_nan=False).encode()
    if hashlib.sha256(canonical).hexdigest()!=FROZEN:
        raise ValueError('Configuration diverges from the preregistered study')
    paths={'geometry':'-'}
    for k in KINDS:
        d=catalog/f'ci-5m-60m-{k}'/'1'
        record=check(d,k)
        if p['assets'][k]!=record['sha256']:
            raise ValueError('Asset checksum does not match frozen binding')
        paths[k]=d/'external.json'
    return p,paths


def collect(data,p):
    tx={t['tx']:t for t in data['transmissions']}
    rows=[]
    bounds={(r['sender'],r['receiver']):r for r in data['budget']}
    assert len(tx)==len(p['scenarios'][data['scenario']])
    assert len(bounds)==len(data['receivers'])==len(tx)**2
    for r in data['receivers']:
        t=tx[r['tx']]
        b=bounds.pop((t['sender'],r['receiver']))
        assert t['sender']==p['scenarios'][data['scenario']][t['start_ns']//p['slot_ns']]
        assert t['start_ns']%p['slot_ns']==0
        assert t['end_ns']-t['start_ns']==1_520_000_000
        assert r['arrival_ns']==t['start_ns']+b['first_ns']
        assert r['complete_ns']==t['end_ns']+b['first_ns']+b['tail_ns']
        assert r['complete_ns']+p['guard_ns']+b['slack_ns']==t['start_ns']+p['slot_ns']
        assert b['slack_ns']>=0
        if 'paths' in r:
            assert b['paths']==r['paths']
        if r['disposition']==3:
            assert r['receiver']==0 and r['crc'] and r['bits']==120
        if 'crc' in r and not r['crc']:
            assert r['disposition']==1
        if [t['sender'],r['receiver']]!=p['binding']:
            assert b['provider']=='geometry'
        else:
            assert b['provider']==data['variant']
        rows.append(dict(scenario=data['scenario'],variant=data['variant'],**{**b,**t,**r}))
    assert not bounds and data['commit_ns']==len(tx)*p['slot_ns']
    assert sum(r['disposition']==3 for r in rows)==data['deliveries']
    return rows


def run(output=DST,config=CFG,catalog=CAT):
    p,descriptors=preflight(config,catalog)
    output.mkdir(parents=True,exist_ok=True)
    reports,all_rows=[],[]
    with tempfile.TemporaryDirectory() as td:
        arr=Path(td)/'field.arr'
        arr.write_bytes(gzip.decompress((ROOT/p['geometry_asset']).read_bytes()))
        for scenario in ['single','mixed']:
            for variant in p['variants']:
                command=[EXE,config,arr,scenario,variant,descriptors[variant]]
                first=subprocess.check_output(command)
                file=output/f'{scenario}-{variant}.json'
                file.write_bytes(first)
                second=subprocess.check_output(command)
                if first!=second:
                    (output/(file.stem+'-repeat.json')).write_bytes(second)
                    raise ValueError('Replay mismatch')
                data=json.loads(first)
                rows=collect(data,p)
                all_rows.extend(rows)
                controls=[{k:v for k,v in row.items() if k!='variant'}
                          for row in rows if [row['sender'],row['receiver']]!=p['binding']]
                common=[data['transmissions'],data['features'],controls]
                if variant=='geometry':
                    baseline=common
                if common!=baseline:
                    raise ValueError('Unrelated edge or inputs changed')
                target=[r for r in rows if r['receiver']==0]
                bits=sum(r.get('bits',0) for r in target)
                errors=sum(r.get('errors',0) for r in target)
                assert all(r['noise_upa2']>0 for r in target if 'bits' in r)
                reports.append(dict(scenario=scenario,variant=variant,frames=len(target),
                        attempts=len(rows),unbound_unchanged=len(controls),
                        crc_pass=sum(r.get('crc') is True for r in target),
                        no_decision=sum('bits' not in r for r in target),target_bits=bits,
                        target_errors=errors if bits else '',target_ber=errors/bits if bits else '',
                        delivered=data['deliveries'],fusion_count=len(data['fusion']),
                        cycle_ns=data['commit_ns'],repeat_identical=True,sha256=digest(file)))
    table(output/'summary.csv',reports)
    columns=list(dict.fromkeys(k for r in all_rows for k in r))
    table(output/'attempts.csv',[{k:r.get(k,'') for k in columns} for r in all_rows])
    sources=[ROOT/'scripts/run_study.py', ROOT/'integration/study.cpp', ROOT/'integration/CMakeLists.txt',
             ROOT.parents[1]/'adapters/internal/directed_static_overlay.hpp']
    write(output/'identity.json',dict(source_sha256={f.name:digest(f) for f in sources},config_sha256=digest(config),program_sha256=digest(EXE),
          platform_base='65405f204f71ad8b05eb4bedfe7feb691925767a',ns3='3.47',runs=len(reports),
          attempts=len(all_rows),repeat_runs=len(reports),arrivals_sha256=digest(ROOT/p['geometry_asset'])))
    return reports


if __name__=='__main__':
    for line in run():
        print(line)
