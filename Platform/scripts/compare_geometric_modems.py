#!/usr/bin/env python3
"""Run a paired, short geometry-modem comparison from frozen bearing experiments."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess

from recompute_bearing_evidence import calculate, require
from run_detection_v2 import encode, write_json

S = 1_000_000_000
MODES = ['BFSK-off', 'BFSK-MMSE'] + [f'OSDM-{scheme}-V{version}'
         for scheme in ('Bpsk', 'Qpsk') for version in range(1, 5)]


def prepare(definition, modem, profile):
    defined = json.loads(encode(definition))
    exp = defined['experiment']
    if modem.startswith('BFSK'):
        defined['bfsk_receiver'] = 'IdealKnownChannelMmse' if modem.endswith('MMSE') else 'Unequalized'
        return defined
    _, constellation, version = modem.split('-')
    # Both profiles cover the observed receive tail and preserve a two-second
    # emission. The short BPSK profile needs two data blocks for 152 bits.
    k, cp = (128, 32) if profile == 'short' else (256, 32)
    exp['waveform_modulation'] = 'Osdm'
    bits_per_symbol = 2 if constellation == 'Qpsk' else 1
    samples = (1 + math.ceil(152 / (k * bits_per_symbol))) * (k + cp)
    require(samples % 2 == 0, 'OSDM sample rate must be an integer at 2 s')
    exp['bit_rate_bps'] = samples * bits_per_symbol // 2
    exp['osdm'] = {'block_length': k, 'vector_length': 16, 'cyclic_prefix': cp,
                   'constellation': constellation, 'minimum_sync_correlation': .20,
                   'maximum_sync_search': 48, 'receiver_version': int(version[1:])}
    return defined


def events_of(path):
    return [data['trace'] for line in path.open() if 'trace' in (data := json.loads(line))]


def collect(directory, capture, recomputed, definition, run, group, modem, seed, trials):
    epochs = events_of(directory / 'events.ndjson')
    receiver = str(definition['experiment']['fusion_receiver_node_id'])
    remote = lambda row: row['receiver_node_id'] == receiver
    tx = {row['transmission_id']: row for row in capture['tx_frames']}
    reception = {p['transmission_id']: trace for trace in epochs
                 if trace['kind'] == 'Reception' and remote(p := trace['payload'])}
    channels = {p['transmission_id']: p['outcome'] for trace in epochs
                if trace['kind'] == 'ChannelOutcome' and remote(p := trace['payload'])}
    diagnostics = {p['transmission_id']: p for p in capture['geometry_reception_diagnostics'] if remote(p)}
    decision = {p['transmission_id']: p for p in capture['rx_decisions'] if remote(p)}
    stats = {p['transmission_id']: p for p in recomputed['frame_statistics']}
    source_nodes = {str(row['node_id']): row for row in definition['nodes']}
    bindings = {str(row['node_id']): (row['asset_id'], row['track_id']) for row in definition['trajectory_bindings']}
    tracks = {(a['asset_id'], t['track_id']): t['points'] for a in definition['trajectory_assets'] for t in a['tracks']}

    def xyz(node, timestamp):
        key = bindings.get(node)
        if key is None:
            return tuple(source_nodes[node][a] for a in ('x_m', 'y_m', 'z_m'))
        points = tracks[key]
        for l, r in zip(points, points[1:]):
            if l['time_ns'] <= timestamp <= r['time_ns']:
                fraction = (timestamp-l['time_ns'])/(r['time_ns']-l['time_ns'])
                return tuple(l[a]+fraction*(r[a]-l[a]) for a in ('x_m', 'y_m', 'z_m'))
        raise ValueError('Frame escaped the frozen trajectory')

    rows = []
    for key, frame in tx.items():
        start = int(frame['started_at_ns'])
        end = int(frame['ended_at_ns'])
        task = next(t for t in recomputed['tasks'] if t['t0_ns'] <= start < t['commit_ns'])
        info = diagnostics.get(key, {})
        recv = reception.get(key, {})
        response = channels.get(key, {})
        payload = recv.get('payload', {})
        sample = stats[key]
        received = decision.get(key, {})
        signal = info.get('signal_power_upa2')
        noise = info.get('noise_power_upa2')
        snr = 10*math.log10(signal/noise) if signal and noise else None
        taps = info.get('taps', [])
        strongest = max(taps, key=lambda p:p['gain_real']**2+p['gain_imag']**2,default=None)
        require((not taps and response.get('type')!='Signal') or
                (taps and len(taps)==int(response['path_count'])), 'Channel diagnostics coverage differs')
        require(not received or info['failure']=='None', 'CRC decision with receiver failure')
        require(not recv or received or info.get('failure') not in (None,'None'), 'Missing physical failure evidence')
        if sample.get('compared_bits'):
            reference_noise = float(payload['waveform']['noise_power_upa2'])
            reference_signal = float(payload['waveform']['signal_power_upa2'])
            require(math.isclose(signal, reference_signal, rel_tol=1e-10)
                    and math.isclose(noise, reference_noise, rel_tol=1e-10), 'Diagnostic power differs from reception')
        rows.append(dict(group=group, modem=modem, seed=seed, run_id=run, task=int(task['task_id'])+1,
                         source=frame['sender_node_id'], receiver=receiver, transmission_id=key,
                         start_ns=frame['started_at_ns'], end_ns=frame['ended_at_ns'],
                         receive_end_ns=recv.get('occurred_at_ns'), payload_hex=frame['payload_hex'],
                         tx_frame_hex=frame['frame_hex'], rx_frame_hex=received.get('frame_hex'),
                         sample_count=frame['sample_count'], sample_rate_hz=frame['sample_rate_hz'],
                         airtime_s=(end-start)/S, source_level_db=definition['experiment']['source_level_db'],
                         noise_psd_db=definition['experiment']['waveform_noise_psd_db_re_1upa2_per_hz'],
                         horizontal_range_m=math.dist(xyz(frame['sender_node_id'],start)[:2],xyz(receiver,start)[:2]),
                         range_m=math.dist(xyz(frame['sender_node_id'],start),xyz(receiver,start)),
                         loss_db=response.get('aggregate_transmission_loss_db'),
                         first_arrival_ns=response.get('first_arrival_delay_ns'), paths=len(taps),
                         strongest_excess_ms=strongest['excess_delay_s']*1000 if strongest else None,
                         last_excess_ms=max((tap['excess_delay_s']*1000 for tap in taps),default=None),
                         signal_power_upa2=signal, noise_power_upa2=noise, snr_db=snr,
                         physical_failure=info.get('failure', 'NoReception'),
                         pre_residual=info.get('pre_decode_residual'), post_residual=info.get('post_processing_residual'),
                         bits=sample.get('compared_bits',0), errors=sample.get('error_bits',0),
                         crc=received.get('crc_ok'), delivered=payload.get('disposition')=='LocalDelivery',
                         trials=trials))
    return rows


def make_job(args, scene, group, modem, seed, rounds):
    definition = prepare(scene['definition'], modem, args.profile)
    exp = definition['experiment']
    exp['deterministic_seed'] = seed
    definition['bearing_evidence_worker_sha256'] = args.worker_sha
    run = f'v21-{group.lower()}-{modem.lower()}-{args.profile}-{seed}'
    directory = args.output / run
    directory.mkdir(exist_ok=False)
    paths = directory / 'definitions'
    paths.mkdir()
    digest = sha256(payload := encode(definition)).hexdigest()
    definition_file = paths / (digest+'.json')
    definition_file.write_bytes(payload)
    command = dict(args.template)
    command.update(run_id=run, authored_definition_path=str(definition_file), authored_definition_sha256=digest,
        preset=dict(args.template['preset'], scenario_id=definition['scenario_id'], experiment_id=definition['experiment_id'],
                    definition_version=str(definition['version'])),
        environment={'asset_id':definition['environment']['asset_id'],
                     'asset_format_version':str(definition['environment']['format_version'])},
        execution=dict(args.template['execution'], simulation_cycle_count=str(rounds), deterministic_seed=str(seed),
                       waveform_modulation=exp['waveform_modulation'],
                       waveform_noise_psd_db_re_1upa2_per_hz=exp['waveform_noise_psd_db_re_1upa2_per_hz']))
    write_json(directory/'command.json',command)
    return directory, definition_file, definition, command, group, modem, seed, rounds


def execute(args, job):
    directory, definition_file, definition, command, group, modem, seed, rounds = job
    events = directory/'events.ndjson'
    with events.open('wb') as stdout, (directory/'worker.stderr').open('wb') as stderr:
        ret = subprocess.run([args.worker,args.env_root],input=json.dumps(command).encode()+b'\n',
                            stdout=stdout,stderr=stderr,env={**os.environ,'PLATFORM_BEARING_EVIDENCE':'1',
                                'PLATFORM_GEOMETRY_RX_DIAGNOSTICS':'1'},timeout=140)
    if ret.returncode:
        raise RuntimeError(f'{directory}: {events.read_text()[-1500:]}')
    capture_path = directory/'bearing-evidence'/(command['run_id']+'.json')
    capture = json.loads(capture_path.read_bytes())
    recalculated = calculate(capture_path,events,definition_file,None)
    write_json(directory/'independent.json',recalculated)
    rows = collect(directory,capture,recalculated,definition,command['run_id'],group,modem,seed,rounds)
    print(group,seed,modem, len(rows), sum(r['bits'] for r in rows), sum(r['errors'] for r in rows),
          sum(r['delivered'] for r in rows), sum(r['physical_failure']!='None' for r in rows),flush=True)
    return rows


def compare_inputs(args, rows):
    keys = ['group','seed','task','source','transmission_id','start_ns','end_ns','tx_frame_hex',
            'range_m','loss_db','first_arrival_ns','paths','strongest_excess_ms','last_excess_ms']
    for group, seeds in args.groups.items():
        for seed in seeds:
            for modem in args.modems:
                resident = [[r[k] for k in keys] for r in rows if r['group']==group and r['seed']==seed and r['modem']==modem]
                if modem==args.modems[0]:
                    reference=resident
                require(resident==reference,f'Unpaired inputs or transmit schedule: {group}/{seed}/{modem}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('worker','env-root','output','frozen','start-template'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--screen',action='store_true',help='Use a separate short five-scene engineering screen')
    parser.add_argument('--follow-up', action='store_true', help='Use separate engineering seeds on the two diagnostic scenes')
    parser.add_argument('--profile', choices=('reference', 'short'), default='reference')
    parser.add_argument('--modem',choices=MODES,action='append')
    args=parser.parse_args()
    args.output=args.output.resolve()
    args.worker=args.worker.resolve()
    args.output.mkdir(parents=True,exist_ok=True)
    args.worker_sha=sha256(args.worker.read_bytes()).hexdigest()
    args.template=json.loads(args.start_template.read_bytes())
    config=json.loads(args.frozen.read_bytes())
    args.groups={group:[2026121101+index,2026121111+index]
                 for index,group in enumerate(config['scenes'])} if args.screen else {
                'T02':[2026120907,2026121002],'T04':[2026120919,2026121004]}
    if args.follow_up:
        require(not args.screen, 'Follow-up seeds are for the two diagnostic scenes')
        args.groups = {'T02':[2026121202], 'T04':[2026121204]}
    args.modems=args.modem or MODES
    rounds=8
    jobs=[make_job(args,config['scenes'][group],group,modem,seed,rounds) for group,seeds in args.groups.items()
          for seed in seeds for modem in args.modems]
    with (args.output/'freeze.json').open('xb') as f:
        f.write(encode(dict(worker_sha256=args.worker_sha, base_definition_sha256=sha256(args.frozen.read_bytes()).hexdigest(),
            seeds=args.groups, modems=args.modems, rounds=rounds, profile=args.profile,
            purpose='engineering screen' if args.screen else 'paired diagnosis',
            runs=[{'run_id':job[3]['run_id'],'definition_sha256':job[3]['authored_definition_sha256']} for job in jobs])))
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=[row for run in pool.map(lambda job:execute(args,job),jobs) for row in run]
    compare_inputs(args,rows)
    write_json(args.output/'frame-evidence.json',rows)


if __name__=='__main__':
    main()
