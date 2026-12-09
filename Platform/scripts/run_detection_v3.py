#!/usr/bin/env python3
"""Freeze the V2.2 modem for the V3.0 formal batch and run the exact frozen jobs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import traceback

from compare_geometric_modems import collect
from recompute_bearing_evidence import calculate, require
from run_detection_v2 import encode, write_json

ROUNDS = 30
REPEATS = 6
EXPECTED_OSDM = {
    'block_length': 128, 'vector_length': 16, 'cyclic_prefix': 32, 'constellation': 'Qpsk',
    'minimum_sync_correlation': 0.20, 'maximum_sync_search': 48, 'receiver_version': 2,
}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as stream:
        from hashlib import file_digest
        return file_digest(stream, 'sha256').hexdigest()


def freeze_jobs(args):
    screen = read(args.screen / 'freeze.json')
    previous = read(args.original)
    worker_sha = digest(args.worker)
    require(screen['worker_sha256'] == worker_sha, 'Worker is not the V2.2 screened binary')
    files = {item['run']: item for item in screen['work']}
    groups = sorted(previous['scenes'])
    require(len(groups) == len(files) == 5, 'Expected five screened scenes')
    used = {seed for entries in previous['seeds'].values() for seed in entries}
    for path in args.historical.glob('acceptance-*/**/command.json'):
        try:
            used.add(int(read(path)['execution']['deterministic_seed']))
        except (ValueError, KeyError):
            continue
    rng = random.SystemRandom()
    seeds = []
    while len(seeds) < len(groups) * REPEATS:
        seed = rng.randrange(1, 2**31)
        if seed not in used:
            used.add(seed)
            seeds.append(seed)
    new_scenes = {}
    jobs = []
    for index, group in enumerate(groups):
        scene = previous['scenes'][group]
        run = next(run for run in files if f'-{group.lower()}-' in run)
        prior = next(args.screen.glob(f'*/*/{run}'))
        require(read(prior/'independent.json')['completed_task_count'] == 8, 'Required V2.2 screen did not complete')
        template = read(prior/'command.json')
        origin = next((prior/'definitions').glob('*.json'))
        require(digest(origin)==files[run]['definition_sha256'], 'Screen definition hash differs')
        definition = read(origin)
        exp = definition['experiment']
        require(exp['osdm'] == EXPECTED_OSDM and exp['bit_rate_bps'] == 320
                and exp['source_level_db'] == 140 and exp['waveform_modulation'] == 'Osdm'
                and exp['waveform_noise'] == 'Awgn' and exp['physical_layer'] == 'Channel2Waveform'
                and exp['mac_mode'] == 'AdaptiveTdma' and exp['routing_mode'] == 'Direct',
                f'Unexpected V2.2 modem/physical config for {group}')
        for key in ('environment', 'nodes', 'trajectory_assets', 'trajectory_bindings', 'spatial_domain'):
            require(definition[key] == scene['definition'][key], f'V2.2 scene differs: {group} {key}')
        original = scene['definition']['experiment']
        require(all(exp[key] == original[key] for key in ('waveform_noise_psd_db_re_1upa2_per_hz','target_x_m',
                'target_y_m','planning_cycle_duration_ns','adaptive_tdma','center_frequency_hz','occupied_bandwidth_hz'))
                and definition['detection_task_v2'] == scene['definition']['detection_task_v2']
                and definition['detection_task_v2']['policy'] == 'DynamicAdaptiveTdma',
                'Frozen physical/task settings differ from source')
        env_folder = args.env_root / definition['environment']['asset_id']
        env = {p.name: digest(p) for p in sorted(env_folder.iterdir()) if p.is_file()}
        require(env == scene['environment_file_sha256'], 'Published BELLHOP bytes differ')
        title = f'综合性能复测 · {group} · {scene["depth_m"]} m'
        definition['scenario_name'] = title
        exp['name'] = title
        new_scenes[group] = dict(scene, definition=definition, screened_run=run)
        for seed in seeds[index*REPEATS:(index+1)*REPEATS]:
            run_id=f'v3-{group.lower()}-{seed}'
            doc=json.loads(encode(definition))
            doc['experiment']['deterministic_seed']=seed
            payload=encode(doc)
            identity=sha256(payload).hexdigest()
            folder=args.output/'B'/group/run_id
            definitions=folder/'definitions'
            definitions.mkdir(parents=True,exist_ok=False)
            path=definitions/(identity+'.json')
            path.write_bytes(payload)
            command=dict(template, run_id=run_id, authored_definition_path=str(path), authored_definition_sha256=identity)
            command['execution']=dict(template['execution'],simulation_cycle_count=str(ROUNDS),deterministic_seed=str(seed))
            write_json(folder/'command.json',command)
            jobs.append(dict(group=group,seed=seed,run_id=run_id,definition_sha256=identity,
                             relative_path=str(folder.relative_to(args.output))))
    identity = {'frozen_at_utc':datetime.now(timezone.utc).isoformat(),
                'worker_sha256':worker_sha,'source_revision':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                'worker_runtime': 'V2.2 pinned binary / ns-3 3.47', 'screen_manifest_sha256':digest(args.screen/'freeze.json'),
                'original_frozen_sha256':digest(args.original),'runner_sha256':digest(Path(__file__)),
                'source_level_reference_db':140, 'frame': {'payload_bits':120,'crc_bits':32,'pad_bits':104,
                    'training_samples':128,'cp_samples':64,'samples':320,'sample_rate_hz':160,'airtime_seconds':2},
                'cycles':ROUNDS,'repeats':REPEATS,'scenes':new_scenes,'jobs':jobs,
                'seeds':{group:[job['seed'] for job in jobs if job['group']==group] for group in groups}}
    with (args.output/'frozen.json').open('xb') as handle:
        handle.write(encode(identity))
    return identity


def one(args, job):
    directory=args.output/job['relative_path']
    run=job['run_id']
    command=read(directory/'command.json')
    path=directory/'definitions'/(job['definition_sha256']+'.json')
    require(digest(path)==job['definition_sha256'] and command['authored_definition_sha256']==job['definition_sha256'],
            'Definition hash mismatch')
    command['authored_definition_path']=str(path)
    output=directory/'events.ndjson'
    with output.open('xb') as stdout, (directory/'worker.stderr').open('xb') as stderr:
        result=subprocess.run([args.worker,args.env_root],input=json.dumps(command).encode()+b'\n',stdout=stdout,stderr=stderr,
            env={**os.environ,'PLATFORM_BEARING_EVIDENCE':'1','PLATFORM_GEOMETRY_RX_DIAGNOSTICS':'1'},timeout=240)
    require(result.returncode==0, f'Worker returned {result.returncode}')
    capture_path=directory/'bearing-evidence'/(run+'.json')
    stats=calculate(capture_path,output,path,None)
    capture=read(capture_path)
    rounds=job.get('cycles',ROUNDS)
    rows=collect(directory,capture,stats,read(path),run,job['group'],'OSDM-Qpsk-V2',job['seed'],rounds)
    require(len(rows)==stats['sent_frames'] and len(stats['tasks'])==rounds,'Evidence rows or task count differ')
    for row in rows:
        require(row['sample_count']==320 and row['sample_rate_hz']==160 and row['airtime_s']==2.0,
                f"Unexpected emitted waveform: {row['transmission_id']}")
    write_json(directory/'independent.json',stats)
    write_json(directory/'target-reception.json',rows)
    names=('sent_frames','delivered_frames','compared_bits','compared_frames','payload_bits_sent','airtime_ns',
           'payload_rate_bps','error_bits','ber','target_crc_failures','minimum_observations','minimum_sources',
           'maximum_task_ns','completed_task_count','failed_task_count','checks')
    summary={name:stats[name] for name in names}
    summary.update(job,worker_exit=0,sync_failures=sum(r['physical_failure']=='Synchronization' for r in rows),
        no_reception=sum(r['physical_failure']=='NoReception' for r in rows),
        other_physical_failures=sum(r['physical_failure'] not in ('None','NoReception','Synchronization') for r in rows))
    print(job['group'],run,'delivery',summary['delivered_frames'],'/',summary['sent_frames'],
          'BER',summary['error_bits'],'/',summary['compared_bits'],'tasks',summary['completed_task_count'],flush=True)
    return summary


def run_jobs(args, frozen, summary_name='B_run_summary.json'):
    require(digest(args.worker)==frozen['worker_sha256'],'Worker no longer matches freeze')
    for metadata in frozen['scenes'].values():
        env=args.env_root/metadata['definition']['environment']['asset_id']
        require({p.name:digest(p) for p in env.iterdir() if p.is_file()}==metadata['environment_file_sha256'],
                'BELLHOP asset changed after freeze')

    def guarded(job):
        try:
            return one(args,job)
        except Exception:
            failure=traceback.format_exc()
            (args.output/job['relative_path']/'verification-failure.txt').write_text(failure)
            print(job['run_id'],failure,flush=True)
            return dict(job,worker_exit=1,verification_failure=failure)

    with ThreadPoolExecutor(max_workers=4) as pool:
        summary=list(pool.map(guarded,frozen['jobs']))
    write_json(args.output/summary_name,summary)
    if any(row['worker_exit'] for row in summary):
        raise SystemExit('Batch includes Worker or independent-verification failures. See retained evidence.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('worker','env-root','output','screen','original','historical'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('step',choices=('freeze','run'))
    args=parser.parse_args()
    for attr in ('worker','env_root','output','screen','original','historical'):
        setattr(args,attr,getattr(args,attr).resolve())
    if args.step=='freeze':
        args.output.mkdir(parents=True,exist_ok=False)
        frozen=freeze_jobs(args)
        print('Frozen',len(frozen['jobs']),'jobs /',ROUNDS*len(frozen['jobs']),'tasks')
        print(digest(args.output/'frozen.json'))
    else:
        run_jobs(args,read(args.output/'frozen.json'))


if __name__=='__main__':
    main()
