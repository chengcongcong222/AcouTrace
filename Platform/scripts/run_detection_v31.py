#!/usr/bin/env python3
"""Freeze V3.1 work points and execute the V3 independent Worker evidence pipeline."""
import argparse
import copy
from datetime import datetime, timezone
from hashlib import sha256
import math
import random
from pathlib import Path
import statistics

from run_detection_v2 import audit_motion, require_geometry
from run_detection_v3 import digest, encode, read, require, run_jobs, write_json

S = 10**9
CASES = {
    'T01': ('良好通信', 136, 0, -12, .80),
    'T02': ('常规通信', 132, 0, 8, 1.06),
    'T03': ('典型多径与噪声扰动', 129, .8, -16, 1.10),
    'T04': ('高典型噪声与长距离', 129, 0, 12, 1.07),
    'T05': ('正常工作范围低余量', 125, .6, -9, 1.08),
}


def scene(prior, worker, group, level=None, control=None):
    item = copy.deepcopy(prior['scenes'][group])
    d = item['definition']
    label, reference, noise_addition, angle, speed_factor = CASES[group]
    root = 'detection-v31-' + group.lower()
    if control:
        root += '-' + control.lower()
    title = f'综合性能复测 V3.1 · {control or group} · {item["depth_m"]} m'
    exp = d['experiment']
    exp.update(name=title, source_level_db=reference if level is None else level,
               waveform_noise_psd_db_re_1upa2_per_hz=exp['waveform_noise_psd_db_re_1upa2_per_hz'] + noise_addition)
    d.update(experiment_id=root, scenario_id=root+'-scene', scenario_name=title,
             bearing_evidence_worker_sha256=worker)
    d['detection_task_v2'].update(policy='MotionBoundAdaptiveTdma', cycle_end_guard_ns=100_000_000)
    origin = d['nodes'][0]
    theta = math.radians(angle)
    for node, asset, binding in zip(d['nodes'], d['trajectory_assets'], d['trajectory_bindings'], strict=True):
        track = asset['tracks'][0]
        p0, p1 = track['points'][:2]
        dx, dy = p1['x_m']-p0['x_m'], p1['y_m']-p0['y_m']
        vx = speed_factor * (math.cos(theta)*dx - math.sin(theta)*dy)
        vy = speed_factor * (math.sin(theta)*dx + math.cos(theta)*dy)
        scale = .65 if control == 'C-RANGE' else 1.0
        x = origin['x_m'] + (p0['x_m']-origin['x_m'])*scale
        y = origin['y_m'] + (p0['y_m']-origin['y_m'])*scale
        points = [{'time_ns': t*60*S, 'x_m': round(x + vx*scale*(t%2),6),
                   'y_m': round(y + vy*scale*(t%2),6), 'z_m': p0['z_m']} for t in range(16)]
        require_geometry(points, item['depth_m'])
        node.update({k:points[0][k] for k in ('x_m','y_m','z_m')})
        track['points'] = points
        identity = sha256(encode([track])).hexdigest()
        aid = f'{root}-{track["track_id"]}-{identity[:12]}'
        asset.update(asset_id=aid, source='V3.1 frozen piecewise-linear operating scenario', checksum_sha256=identity)
        binding['asset_id'] = aid
    if control == 'C-LOAD':
        # Same layout and receiving geometry. The final sender remains a physical receiver.
        d['nodes'][-1]['can_transmit'] = False
    if control == 'C-RANGE':
        exp['target_x_m'] = origin['x_m'] + .65*(exp['target_x_m']-origin['x_m'])
        exp['target_y_m'] = origin['y_m'] + .65*(exp['target_y_m']-origin['y_m'])
    item['motion_audit'] = audit_motion(d['trajectory_assets'], (exp['target_x_m'], exp['target_y_m']))
    item.update(condition=label, planning_bound='MotionEnvelopeBellhopSenders',
                motion_speed_scale=speed_factor, motion_direction_delta_deg=angle, noise_delta_db=noise_addition)
    return item


def freeze(args, prior, specifications, cohort):
    args.output.mkdir(parents=True, exist_ok=False)
    fmt = digest(args.worker)
    scenes, jobs = {}, []
    base_tpl = read(args.baseline / prior['jobs'][0]['relative_path'] / 'command.json')
    for group, base, power, control, cycles, seeds, role, folder_class in specifications:
        metadata = scene(prior, fmt, base, power, control)
        scenes[group] = metadata
        template = metadata['definition']
        for seed in seeds:
            name = f'v31-{group.lower()}-{seed}'
            folder = args.output / folder_class / group / name
            doc = copy.deepcopy(template)
            doc['experiment']['deterministic_seed'] = seed
            encoded = encode(doc)
            definition_id = sha256(encoded).hexdigest()
            definitions = folder / 'definitions'
            definitions.mkdir(parents=True, exist_ok=False)
            path = definitions / (definition_id + '.json')
            path.write_bytes(encoded)
            command = copy.deepcopy(base_tpl)
            preset = dict(command['preset'], experiment_id=doc['experiment_id'], scenario_id=doc['scenario_id'])
            execution = dict(command['execution'], deterministic_seed=str(seed), simulation_cycle_count=str(cycles),
                             waveform_noise_psd_db_re_1upa2_per_hz=doc['experiment']['waveform_noise_psd_db_re_1upa2_per_hz'])
            command.update(run_id=name, authored_definition_path=str(path), authored_definition_sha256=definition_id,
                           environment={'asset_id':doc['environment']['asset_id'],'asset_format_version':'1'},
                           preset=preset, execution=execution)
            write_json(folder/'command.json', command)
            jobs.append(dict(group=group, seed=seed, run_id=name, definition_sha256=definition_id, cycles=cycles,
                             purpose=role, relative_path=str(folder.relative_to(args.output))))
    frozen = dict(cohort=cohort, cycles=30, repeats=6, frame=prior['frame'], worker_sha256=fmt,
        frozen_at_utc=datetime.now(timezone.utc).isoformat(), prior_frozen_sha256=digest(args.baseline/'frozen.json'),
        runner_sha256=digest(Path(__file__)), worker_runtime='V3.1 motion-bound adaptive TDMA / ns-3 3.47',
        source_revision=prior['source_revision'], scenes=scenes, jobs=jobs,
        seeds={group:[j['seed'] for j in jobs if j['group']==group] for group in scenes})
    write_json(args.output/'frozen.json', frozen)
    print(f'{cohort}: {len(jobs)} runs, frozen {digest(args.output/"frozen.json")}', flush=True)
    return frozen


def specifications_for_preflight():
    for i, (group, (_, power, *_)) in enumerate(CASES.items()):
        yield group, group, power, None, 12, [2311000001+i, 2311000101+i], 'EngineeringPreflight', 'B'
        if group in ('T04','T05'):
            yield group+'-Reserve', group, power+3, None, 12, [2311000201+i,2311000301+i], 'PredeclaredReserve', 'B'
    yield 'C-RANGE','T04',129,'C-RANGE',12,[2311000004],'DistanceControl','B'
    yield 'C-LOAD','T04',129,'C-LOAD',12,[2311000004],'DemandControl','B'


def select(preflight):
    frozen = read(preflight/'frozen.json')
    actual = read(preflight/'B_run_summary.json')
    require(all(row['worker_exit']==0 for row in actual), 'Incomplete preflight')
    selected = {}
    assessments = []
    for group in CASES:
        primary = group
        for candidate in (group, group+'-Reserve'):
            jobs = [r for r in actual if r['group']==candidate]
            if not jobs:
                continue
            rows = [r for j in jobs for r in read(preflight/j['relative_path']/'target-reception.json')]
            snr = sorted(r['snr_db'] for r in rows if r['snr_db'] is not None)
            fifth = snr[math.floor(.05*(len(snr)-1))]
            complete = sum(j['completed_task_count'] for j in jobs)
            delivered = sum(j['delivered_frames'] for j in jobs)
            planned = sum(j['sent_frames'] for j in jobs)
            passed = fifth >= 14 and complete == 24 and delivered/planned >= .99
            assessments.append(dict(group=candidate, p05_snr=fifth, median_snr=statistics.median(snr),
                complete=complete, sent=planned, delivered=delivered, passed=passed))
            if passed and group not in selected:
                selected[group] = frozen['scenes'][candidate]['definition']['experiment']['source_level_db']
        require(group in selected, 'No satisfactory predeclared working point for '+primary)
    return selected, assessments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=('preflight','freeze','run'))
    for key in ('baseline','output','worker','env-root','preflight'):
        parser.add_argument('--'+key,type=Path, required=key!='preflight')
    args = parser.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    prior = read(args.baseline/'frozen.json')
    if args.step=='preflight':
        frozen = freeze(args,prior,specifications_for_preflight(),'EngineeringPreflight')
        run_jobs(args,frozen)
    elif args.step=='freeze':
        power, assessments = select(args.preflight)
        earlier = {r['seed'] for source in (args.preflight,args.baseline) for r in read(source/'frozen.json')['jobs']}
        source = random.SystemRandom()
        def seeds(n):
            values = []
            while len(values)<n:
                value=source.randrange(1,2**31)
                if value not in earlier:
                    earlier.add(value)
                    values.append(value)
            return values
        specs = [(g,g,power[g],None,30,seeds(6),'FormalAcceptance','B') for g in CASES]
        # Designated before the batch. Same movement, noise, modem and payload as T05;
        # only modeled transmit source level is changed. Use all assigned seeds.
        specs += [(g,'T05',level,g,20,seeds(2),'SeparatePerformanceBoundary','D')
                  for g,level in [('D01',116),('D02',110)]]
        freeze(args,prior,specs,'V3.1 Formal and Separate Boundary')
        write_json(args.output/'working_point_admission.json',assessments)
    else:
        frozen = read(args.output/'frozen.json')
        for group, role in [('B','FormalAcceptance'),('D','SeparatePerformanceBoundary')]:
            cohort = dict(frozen, jobs=[job for job in frozen['jobs'] if job['purpose']==role])
            run_jobs(args,cohort,group+'_run_summary.json')


if __name__=='__main__':
    main()
