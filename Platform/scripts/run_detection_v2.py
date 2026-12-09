#!/usr/bin/env python3
"""Freeze and run the V2 experiment batch via the normal ns-3 Worker wire protocol."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import os
import subprocess

from recompute_bearing_evidence import calculate

S = 1_000_000_000

# (x, y, depth, outward heading, speed), SI units and local Cartesian coordinates.
# Along-track reciprocal passes keep the entire track within the published field.
SCENES = {
    'T01': (5, 0, (153, -5, 2.5), (160, 15), [
        (116, -41, 2.5, 20, .13), (132, 49, 2.5, 35, .15),
        (187, -47, 2.5, 20, .17), (210, 30, 2.5, 8, .18),
        (154, 78, 2.5, 5, .14)]),
    'T02': (5, 1, (142, 0, 2.5), (160, 15), [
        (91, -35, 2, 314, .21), (96, 51, 2.5, 40, .16),
        (150, -68, 3, 353, .27), (201, -45, 2, 38, .28),
        (218, 40, 3, 352, .26), (163, 80, 2.5, 184, .20)]),
    'T03': (15, 1, (165, -10, 7.5), (160, 15), [
        (58, -37, 4, 351, .23), (94, 42, 6, 23, .31),
        (157, -65, 7.5, 8, .32), (215, -55, 9, 352, .24),
        (260, 6, 11, 105, .22), (220, 58, 7.5, 135, .28),
        (129, 81, 6, 183, .26)]),
    'T04': (15, 2, (71, 12, 7.5), (157, 39), [
        (42, 63, 4, 348, .20), (103, -29, 6, 341, .22),
        (135, 57, 7.5, 7, .27), (184, -60, 9, 40, .30),
        (223, -29, 11, 34, .33), (263, 31, 7.5, 79, .38),
        (243, 73, 6, 177, .31)]),
    'T05': (15, 2, (177, 9, 7.5), (160, 15), [
        (67, -19, 4, 300, .33), (75, 37, 6, 68, .26),
        (125, -57, 7.5, 23, .40), (134, 72, 9, 171, .22),
        (186, -62, 11, 87, .31), (235, -37, 6, 355, .37),
        (255, 30, 7.5, 136, .28), (204, 68, 9, 178, .32)]),
}


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def write_json(path, obj):
    path.write_bytes(encode(obj))


def frozen_setup(templates, worker, noise_psd, fusion_ns, protocols):
    worker_hash = sha256(worker.read_bytes()).hexdigest()
    configurations = {}
    for group, (depth, level, rx, target, sensors) in SCENES.items():
        definition = json.loads(templates[depth].read_bytes())
        definition.update(experiment_id=f'detection-v2-{group.lower()}',
                          scenario_id=f'detection-v2-scene-{group.lower()}',
                          scenario_name=f'综合性能测试 · {group} · {depth} m',
                          bearing_evidence_worker_sha256=worker_hash)
        definition['nodes'] = []
        definition['trajectory_assets'] = []
        definition['trajectory_bindings'] = []
        for node, (x, y, z, heading, speed) in enumerate([(*rx, 0, 0), *sensors]):
            theta = math.radians(heading)
            dx, dy = 60 * speed * math.cos(theta), 60 * speed * math.sin(theta)
            points = [{'time_ns': index * 60 * S, 'x_m': round(x + dx * (index % 2), 6),
                       'y_m': round(y + dy * (index % 2), 6), 'z_m': -z} for index in range(16)]
            require_geometry(points, depth)
            track_id = f'N{node}'
            tracks = [{'track_id': track_id, 'points': points}]
            digest = sha256(encode(tracks)).hexdigest()
            asset = f'detection-v2-{group.lower()}-{node}-{digest[:16]}'
            definition['trajectory_assets'].append(
                {'asset_id': asset, 'version': 1, 'checksum_sha256': digest, 'source': 'V2 engineering trajectory', 'tracks': tracks})
            definition['trajectory_bindings'].append(
                {'node_id': node, 'asset_id': asset, 'version': 1, 'track_id': track_id})
            definition['nodes'].append(
                {'node_id': node, 'can_transmit': bool(node), 'can_receive': True, 'duplex_mode': 'HalfDuplex',
                 'x_m': x, 'y_m': y, 'z_m': -z})
        ranges = audit_motion(definition['trajectory_assets'], target)
        definition['experiment'].update(name=definition['scenario_name'],
                                        target_x_m=target[0], target_y_m=target[1],
                                        planning_cycle_duration_ns=30 * S,
                                        waveform_noise_psd_db_re_1upa2_per_hz=noise_psd[level])
        definition['detection_task_v2'] = {'policy': 'DynamicAdaptiveTdma',
                                         'fusion_calculation_ns': fusion_ns, 'state_preparation_ns': 0}
        configurations[group] = {'depth_m': depth, 'noise_level': level, 'motion_audit': ranges,
                                 'planning_bound': 'GlobalFieldTail: LocalMovingEnvelopeNotCertified',
                                 'template_sha256':sha256(templates[depth].read_bytes()).hexdigest(),
                                 'definition': definition}
    return {'worker_sha256': worker_hash, 'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
            'seed_rule': 'six independent seeds per scene, no removal or substitution',
            'cycles': 30, 'ber_limit': 0.0001,
            'scenes': configurations, 'protocols': protocols,
            'seeds': {group: [2026120900 + i * 6 + j + 1 for j in range(6)] for i, group in enumerate(SCENES)}}


def require_geometry(points, depth):
    if not all(0 <= p['x_m'] <= 300 and -100 <= p['y_m'] <= 100
               and .5 <= -p['z_m'] <= depth - .5 for p in points):
        raise ValueError('Trajectory outside environment')


def audit_motion(assets, target):
    endpoints = [[(p['x_m'], p['y_m']) for p in a['tracks'][0]['points'][:2]] for a in assets]

    def distance(left, right):
        dx, dy = left[0][0] - right[0][0], left[0][1] - right[0][1]
        vx, vy = left[1][0] - right[1][0] - dx, left[1][1] - right[1][1] - dy
        denominator = vx * vx + vy * vy
        fraction = max(0, min(1, -(dx * vx + dy * vy) / denominator)) if denominator else 0
        return math.hypot(dx + fraction * vx, dy + fraction * vy), max(math.hypot(dx, dy), math.hypot(dx + vx, dy + vy))

    spans = [distance(path, endpoints[0]) for path in endpoints[1:]]
    pairs = [distance(left, right) for i, left in enumerate(endpoints) for right in endpoints[i + 1:]]
    target_clearance = min(distance(path, [target, target])[0] for path in endpoints)
    separation = min(p[0] for p in pairs)
    if separation < 5 or target_clearance < 5 or max(p[1] for p in pairs) > 300:
        raise ValueError('Relative trajectory geometry outside published envelope')
    return {'minimum_pair_separation_m': separation, 'maximum_pair_range_m': max(p[1] for p in pairs),
            'minimum_target_separation_m': target_clearance, 'fusion_link_ranges_m': spans,
            'speeds_m_s': [math.dist(*path) / 60 for path in endpoints[1:]]}


def start_run(entry, batch, group, seed, cycles, args, start_template, variant='dynamic'):
    run = f'v2-{batch.lower()}-{group.lower()}-{variant}-{seed}'
    directory = args.output / batch / group / run
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'definitions').mkdir()
    entry['experiment']['deterministic_seed'] = seed
    encoded = encode(entry)
    digest = sha256(encoded).hexdigest()
    definition = directory / 'definitions' / (digest + '.json')
    definition.write_bytes(encoded)
    command = start_template.copy()
    command.update(run_id=run, authored_definition_path=str(definition), authored_definition_sha256=digest)
    command['preset'] = {**start_template['preset'], 'scenario_id': entry['scenario_id'],
                         'experiment_id': entry['experiment_id'], 'definition_version': str(entry['version'])}
    command['environment'] = {'asset_id': entry['environment']['asset_id'],
                              'asset_format_version': str(entry['environment']['format_version'])}
    command['execution'] = {**start_template['execution'], 'deterministic_seed': str(seed),
                            'simulation_cycle_count': str(cycles),
                            'waveform_noise_psd_db_re_1upa2_per_hz': entry['experiment']['waveform_noise_psd_db_re_1upa2_per_hz']}
    write_json(directory / 'command.json', command)
    events_file = directory / 'events.ndjson'
    with events_file.open('wb') as output, (directory / 'worker.stderr').open('wb') as stderr:
        exit_code = subprocess.run([str(args.worker), str(args.environment_repository)],
                                   input=json.dumps(command).encode() + b'\n',
                                   env={**os.environ, 'PLATFORM_BEARING_EVIDENCE': '1'},
                                   stdout=output, stderr=stderr, timeout=180).returncode
    if exit_code:
        print(f'{run}: Worker failed ({exit_code})', flush=True)
        return {'group': group, 'seed': seed, 'run_id': run, 'worker_exit': exit_code}
    capture = directory / 'bearing-evidence' / (run + '.json')
    report = calculate(capture, events_file, definition, None)
    write_json(directory / 'independent.json', report)
    brief = {key: report[key] for key in ('run_id', 'sent_frames', 'delivered_frames', 'compared_bits',
                'compared_frames', 'payload_bits_sent', 'airtime_ns', 'payload_rate_bps', 'error_bits',
                'ber', 'target_crc_failures', 'minimum_observations', 'minimum_sources', 'maximum_task_ns',
                'completed_task_count', 'failed_task_count', 'checks')}
    brief.update(group=group, seed=seed, variant=variant, worker_exit=0)
    print(run, brief['ber'], brief['completed_task_count'], brief['maximum_task_ns'], flush=True)
    return brief


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--environment-repository', type=Path, required=True)
    parser.add_argument('--templates', type=Path, nargs=2, required=True)
    parser.add_argument('--start-template', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--psd', type=float, nargs=3, required=True)
    parser.add_argument('--fusion-ns', type=int, required=True)
    parser.add_argument('--freeze-only', action='store_true')
    args = parser.parse_args()
    args.worker = args.worker.resolve()
    args.environment_repository = args.environment_repository.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    frozen = args.output / 'frozen.json'
    if args.freeze_only:
        if frozen.exists():
            raise FileExistsError(frozen)
        protocol = {'B': 'five scenes, six seeds, 30 tasks, no automatic sample expansion',
                    'A03': {'stationary': ['T01', 'T03'], 'psd': [*args.psd, 47, 51, 55],
                            'cycles': 30, 'seed': 2026120991},
                    'C': {'stationary': ['T01', 'T03'], 'cycles': 30, 'seed': 2026120992,
                          'variants': ['fixed-tdma', 'original-adaptive', 'dynamic']}}
        configuration = frozen_setup({5: args.templates[0], 15: args.templates[1]}, args.worker,
                                     args.psd, args.fusion_ns, protocol)
        for scene in configuration['scenes'].values():
            environment = args.environment_repository / scene['definition']['environment']['asset_id']
            scene['environment_file_sha256'] = {p.name: sha256(p.read_bytes()).hexdigest()
                                                for p in sorted(environment.iterdir()) if p.is_file()}
        configuration['runner_sha256'] = sha256(Path(__file__).read_bytes()).hexdigest()
        configuration['source_revision'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        write_json(frozen, configuration)
        return
    configuration = json.loads(frozen.read_bytes())
    if configuration['worker_sha256'] != sha256(args.worker.read_bytes()).hexdigest():
        raise ValueError('Worker differs from the frozen batch')
    start_template = json.loads(args.start_template.read_bytes())
    def perform(item):
        group, seed = item
        entry = json.loads(encode(configuration['scenes'][group]['definition']))
        return start_run(entry, 'B', group, seed, configuration['cycles'], args, start_template)
    runs = [(group, seed) for group, seeds in configuration['seeds'].items() for seed in seeds]
    with ThreadPoolExecutor(max_workers=3) as pool:
        reports = list(pool.map(perform, runs))
    write_json(args.output / 'B_run_summary.json', reports)
    print('worker exit codes', Counter(r['worker_exit'] for r in reports))


if __name__ == '__main__':
    main()
