#!/usr/bin/env python3
"""Independently recompute one Mode B bearing experiment from saved bytes and ns-3 events."""

import argparse
from collections import defaultdict
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(rows, key):
    mapped = {}
    for row in rows:
        index = key(row)
        require(index not in mapped, f'Duplicate record: {index}')
        mapped[index] = row
    return mapped


def crc_valid(frame):
    return len(frame) > 4 and zlib.crc32(frame[:-4]) == int.from_bytes(frame[-4:], 'little')


def observation(payload, start):
    kind, number, offset_ms, x, y, bearing, confidence, flags = struct.unpack('<BHIhhhBB', payload)
    require(kind == 0x11 and number > 0 and -18000 <= bearing <= 18000
            and 0 <= confidence <= 100 and flags == 0, 'Invalid bearing feature')
    return number, start + offset_ms * 1_000_000, x, y, bearing


def fit_bearings(observations):
    lines = []
    for _, _, x, y, angle in observations:
        theta = math.radians(angle / 100)
        nx, ny = -math.sin(theta), math.cos(theta)
        lines.append((nx, ny, nx * x + ny * y))
    a = math.fsum(nx * nx for nx, _, _ in lines)
    b = math.fsum(nx * ny for nx, ny, _ in lines)
    d = math.fsum(ny * ny for _, ny, _ in lines)
    e = math.fsum(nx * value for nx, _, value in lines)
    f = math.fsum(ny * value for _, ny, value in lines)
    determinant = a * d - b * b
    require(determinant > 0, 'Singular bearing geometry')
    return (e * d - f * b) / determinant, (a * f - b * e) / determinant


def calculate(capture_path, events_path, definition_path, result_path):
    capture = json.loads(capture_path.read_bytes())
    definition_bytes = definition_path.read_bytes()
    definition = json.loads(definition_bytes)
    run_id = capture['run_id']
    require(capture['schema_version'] == 1 and capture['capture_incomplete'] is False,
            'Capture has an unsupported version or incomplete records')
    require(hashlib.sha256(definition_bytes).hexdigest() == capture['definition_sha256'],
            'Frozen definition does not match capture')
    stream = []
    is_sse = events_path.suffix == '.sse'
    for line in events_path.read_text(encoding='utf-8').splitlines():
        if is_sse and not line.startswith('data: '):
            continue
        if line.strip():
            stream.append(json.loads(line[6:] if is_sse else line))
    events = [event for event in stream if 'trace' in event]
    terminal = stream[-1]
    if is_sse:
        require(int(terminal['last_sequence']) == len(events), 'SSE is incomplete')
        result = json.loads(result_path.read_bytes())
        require(result['provenance']['definition_sha256'] == capture['definition_sha256'],
                'Result and captured definition differ')
    else:
        require(terminal['type'] == 'WorkerCompleted', 'Worker did not finish')
        result = terminal['result']
    require(result['run_id'] == run_id and all(event['run_id'] == run_id for event in events),
            'Run identities differ')
    require([int(event['sequence']) for event in events] == list(range(1, len(events) + 1)),
            'Missing or duplicated event sequence')
    kinds = defaultdict(list)
    for event in events:
        kinds[event['trace']['kind']].append(event['trace']['payload'])
    receiver = str(definition['experiment']['fusion_receiver_node_id'])
    txs = unique(kinds['Transmission'], lambda t: t['transmission_id'])
    captured_tx = unique(capture['tx_frames'], lambda t: t['transmission_id'])
    require(txs.keys() == captured_tx.keys() and txs, 'Actual transmissions and capture differ')

    frames, payloads, rates, airtime = {}, {}, {}, 0
    for tid, tx in txs.items():
        row = captured_tx[tid]
        require(all(row[k] == tx[k] for k in ['packet_id', 'sender_node_id', 'started_at_ns', 'ended_at_ns']),
                f'Transmission identity or timing mismatch: {tid}')
        require(tx['target'] == {'type': 'Unicast', 'node_id': receiver}, 'Unexpected target')
        payloads[tid] = bytes.fromhex(row['payload_hex'])
        frames[tid] = bytes.fromhex(row['frame_hex'])
        require(crc_valid(frames[tid]) and frames[tid][:-4] == payloads[tid], f'Invalid encoded frame: {tid}')
        elapsed = int(tx['ended_at_ns']) - int(tx['started_at_ns'])
        sample_ns = Fraction(row['sample_count'] * 10**9, 1) / Fraction(str(row['sample_rate_hz']))
        require(elapsed == math.ceil(sample_ns) and elapsed > 0, f'Waveform airtime mismatch: {tid}')
        airtime += elapsed
        rates[tid] = Fraction(len(payloads[tid]) * 8 * 10**9, elapsed)

    receptions = unique(kinds['Reception'], lambda r: (r['transmission_id'], r['receiver_node_id']))
    decisions = unique(capture['rx_decisions'], lambda r: (r['transmission_id'], r['receiver_node_id']))
    require(decisions.keys() <= receptions.keys(), 'Decision without an actual reception')
    errors, bits, crc_failures, deliveries = 0, 0, 0, 0
    frame_statistics = []
    for tid in txs:
        key = (tid, receiver)
        received = receptions.get(key)
        decision = decisions.get(key)
        reported = received.get('waveform') if received else None
        if decision is None:
            require(reported is None, f'Missing captured bytes for counted reception: {tid}')
            frame_statistics.append({'transmission_id': tid, 'state': 'NoDecision' if received else 'NoReception'})
            continue
        decoded_frame = bytes.fromhex(decision['frame_hex'])
        require(len(decoded_frame) == len(frames[tid]), f'Decided frame length differs: {tid}')
        passed = crc_valid(decoded_frame)
        compare = len(payloads[tid]) * 8
        mistakes = sum((sent ^ decoded).bit_count() for sent, decoded in zip(payloads[tid], decoded_frame[:-4]))
        require(decision['crc_ok'] == passed and reported is not None
                and int(reported['payload_bit_count']) == compare
                and int(reported['bit_error_count']) == mistakes and reported['crc_ok'] == passed,
                f'Payload BER or CRC differs from platform event: {tid}')
        errors += mistakes
        bits += compare
        crc_failures += not passed
        deliveries += received['disposition'] == 'LocalDelivery'
        frame_statistics.append({'transmission_id': tid, 'reception_id': received['reception_id'],
                                 'error_bits': mistakes, 'compared_bits': compare, 'crc_ok': passed})
    target_quality = unique((row for row in result['visualization']['waveform'] if row['receiver_node_id'] == receiver),
                           lambda row: row['transmission_id'])
    compared = [row for row in frame_statistics if 'compared_bits' in row]
    require(set(target_quality) == {row['transmission_id'] for row in compared}, 'Target result coverage differs')
    for row in compared:
        saved = target_quality[row['transmission_id']]
        require(int(saved['payload_bit_count']) == row['compared_bits']
                and int(saved['bit_error_count']) == row['error_bits'] and saved['crc_ok'] == row['crc_ok'],
                'Target result and recomputed frame differ')
    require(deliveries == int(result['projection']['local_delivery_count']), 'Target delivery count differs')

    start = int(result['projection']['simulation_started_at_ns'])
    raw_features, feature_ids = {}, {}
    for row in capture['accepted_features']:
        tid = row['transmission_id']
        reception = receptions[(tid, receiver)]
        decision = decisions[(tid, receiver)]
        payload = bytes.fromhex(row['payload_hex'])
        require(row['receiver_node_id'] == receiver and row['source_node_id'] == txs[tid]['sender_node_id']
                and row['packet_id'] == txs[tid]['packet_id'] and row['reception_id'] == reception['reception_id']
                and reception['disposition'] == 'LocalDelivery' and decision['crc_ok']
                and payload == bytes.fromhex(decision['frame_hex'])[:-4], 'Fusion input is not a valid delivery')
        item = observation(payload, start)
        key = (row['source_node_id'], item[0])
        require(key not in raw_features and item[0] == row['observation_sequence'], 'Duplicate or mismatched accepted feature')
        raw_features[key] = (int(row['ingested_at_ns']), item)
        feature_ids[key] = row['reception_id']

    task_rows = []
    task_configuration = definition.get('detection_task_v2')
    task_stages = defaultdict(dict)
    for item in capture.get('detection_task_events', []):
        stages = task_stages[item['task_id']]
        require(item['stage'] not in stages, 'Duplicate task stage')
        stages[item['stage']] = item
    require(bool(task_stages) == bool(task_configuration), 'Missing or unexpected detection task evidence')
    output_task = {}
    accepted_by_deadline = defaultdict(set)
    for key, (ingested, _) in raw_features.items():
        accepted_by_deadline[ingested].add(key)
    reception_time = {event['trace']['payload']['reception_id']: int(event['trace']['occurred_at_ns'])
                      for event in events if event['trace']['kind'] == 'Reception'}
    if task_configuration:
        commits = unique(kinds['CycleCommit'], lambda row: row['cycle_id'])
        motion_bound = task_configuration['policy'] == 'MotionBoundAdaptiveTdma'
        schedules = unique(capture.get('detection_task_schedules', []), lambda row: row['task_id'])
        require(schedules.keys() == commits.keys() if motion_bound else not schedules,
                'Unexpected local TDMA evidence coverage')
        transmissions_by_start = {int(row['started_at_ns']): row for row in txs.values()}
        last_rx = {}
        for item in kinds['Reception']:
            tid = item['transmission_id']
            last_rx[tid] = max(last_rx.get(tid, 0), reception_time[item['reception_id']])
        require(commits.keys() == task_stages.keys(), 'Task / cycle commit coverage differs')
        require(list(task_stages) == [str(i) for i in range(len(commits))], 'Unexpected task order')
        previous_commit, previous_output = start, None
        match_deadlines = set()
        for task_id, stages in task_stages.items():
            def time(stage):
                return int(stages[stage]['time_ns'])

            t0, t1 = time('TaskStarted'), time('FeaturesReady')
            cutoff = time('ReceptionDeadline')
            commit = int(commits[task_id]['committed_at_ns'])
            require(t0 == previous_commit and t0 <= t1 <= cutoff <= commit
                    and commit - t0 <= 180 * 10**9, 'Task lifecycle violates clock or time limit')
            require(cutoff not in match_deadlines, 'Multiple tasks share a reception deadline')
            match_deadlines.add(cutoff)
            used = accepted_by_deadline[cutoff]
            encoded_sample = start + (t0 - start) // 1_000_000 * 1_000_000
            require(all(t1 <= reception_time[feature_ids[key]] <= cutoff
                        and raw_features[key][1][1] == encoded_sample
                        for key in used), 'Cross-task feature or out-of-window reception')
            succeeded = 'ResultPublished' in stages
            outcome = stages['ResultPublished' if succeeded else 'TaskFailed']
            end = int(outcome['time_ns'])
            t2 = max((reception_time[feature_ids[key]] for key in used), default=None) if succeeded or motion_bound else None
            t3 = time('FusionStarted') if 'FusionStarted' in stages else None
            if motion_bound:
                schedule = schedules[task_id]
                guard = task_configuration['cycle_end_guard_ns']
                margin = definition['experiment']['adaptive_tdma']['safety_margin_ns']
                require(schedule['t0_ns'] == t0 and schedule['commit_ns'] == commit
                        and schedule['guard_start_ns'] == cutoff == commit - guard
                        and schedule['modeled_output_ns'] == end == cutoff + task_configuration['fusion_calculation_ns']
                        and end + task_configuration['state_preparation_ns'] <= commit,
                        'End guard and output must agree with ns-3 task events')
                slot_tail = {row['sender']: row for row in schedule['bounds']}
                demand = {row['sender']: row for row in schedule['demands']}
                requested = {node: row['ready'] + row['queued'] for node, row in demand.items()}
                cursor = t0
                for slot in schedule['slots']:
                    sender = slot['sender']
                    require(slot['start_ns'] == cursor and requested[sender] > 0,
                            'Unexpected slot start or sender demand')
                    requested[sender] -= 1
                    td = slot_tail[sender]
                    if not td['fallback_reason']:
                        fs = definition['experiment']['bit_rate_bps'] / 2
                        require(td['tail_ns'] == td['first_arrival_ns'] + td['excess_delay_ns']
                                + math.ceil(1e9 / fs) + 1, 'Slot acoustic tail budget does not reconcile')
                    tx = transmissions_by_start[cursor]
                    physical_end = int(tx['ended_at_ns']) + td['tail_ns']
                    require(tx['sender_node_id'] == sender and int(tx['ended_at_ns']) - cursor == demand[sender]['airtime_ns']
                            and last_rx.get(tx['transmission_id'], 0) <= physical_end,
                            'Emission or actual receiver completion exceeds local slot budget')
                    cursor = physical_end + margin
                require(cursor == cutoff and not any(requested.values()), 'Slots do not close at the guard boundary')
            else:
                require(end == commit - task_configuration['state_preparation_ns'], 'Unexpected task output time')
            if t3 is not None:
                require(t3 == cutoff and time('FusionCompleted') == end
                        and end - t3 == task_configuration['fusion_calculation_ns'],
                        'Modeled fusion time does not match the frozen definition')
            sources = len({node for node, _ in used})
            if succeeded:
                require('TaskFailed' not in stages and outcome['status'] == 'Completed' and t3 is not None
                        and t2 is not None and t2 <= t3
                        and sources >= definition['experiment']['minimum_bearing_points'],
                        'Invalid successful task')
                fid = outcome['fusion_id']
                require(fid not in output_task, 'Duplicate task output identity')
                output_task[fid] = (cutoff, end)
            else:
                require(outcome['fusion_id'] is None, 'Failed task has a fusion result')
            task_rows.append({'task_id': task_id, 'state': outcome['status'], 'fusion_id': outcome['fusion_id'],
                              't0_ns': t0, 't1_ns': t1, 't2_ns': t2, 't3_ns': t3,
                              't4_ns': end if succeeded else None, 't5_ns': None,
                              'decision_deadline_ns': cutoff, 'terminal_time_ns': end, 'commit_ns': commit,
                              'accepted_observations': len(used), 'accepted_sources': sources,
                              'gathering_ns': None if t2 is None else t2 - t0,
                              'waiting_ns': None if t2 is None or t3 is None else t3 - t2,
                              'calculation_ns': None if t3 is None else end - t3,
                              'end_to_end_ns': end - t0 if succeeded else None, 'start_interval_ns': None,
                              'update_interval_ns': end - previous_output if succeeded and previous_output is not None else None})
            if motion_bound:
                task_rows[-1].update(feature_generation_ns=t1 - t0,
                    gathering_ns=None if t2 is None else t2 - t1, guard_start_ns=cutoff, guard_end_ns=commit,
                    guard_ns=commit - cutoff, protection_after_output_ns=commit - end, cycle_span_ns=commit - t0,
                    active_senders=len(demand), local_tail_total_ns=sum(row['tail_ns'] for row in slot_tail.values()),
                    fallback_senders=sum(bool(row['fallback_reason']) for row in slot_tail.values()))
            if len(task_rows) > 1:
                task_rows[-2]['t5_ns'] = t0
                task_rows[-2]['start_interval_ns'] = t0 - task_rows[-2]['t0_ns']
            previous_commit = commit
            if succeeded:
                previous_output = end
        require({at for at, _ in raw_features.values()} <= match_deadlines, 'Unassigned accepted feature')

    memberships = defaultdict(list)
    for row in result['visualization']['fusion_sources']:
        memberships[row['fusion_sequence']].append((row['node_id'], int(row['observation_sequence'])))
    fusion_rows = []
    begin = start - 1
    fusion_events = unique(kinds['Fusion'], lambda row: row['fusion_sequence'])
    require(fusion_events.keys() == memberships.keys() == {r['fusion_sequence'] for r in result['fusion_results']},
            'Fusion events and result memberships differ')
    if task_configuration:
        require(output_task.keys() == fusion_events.keys(), 'Task output and fusion trace differ')
    for row in result['fusion_results']:
        fid = row['fusion_sequence']
        event = fusion_events[fid]
        complete = int(event['completed_at_ns'])
        keys = memberships[fid]
        if task_configuration:
            cutoff, published = output_task[fid]
            require(complete == published, 'Result and task output time differ')
            available = accepted_by_deadline[cutoff]
        else:
            available = {key for key, (at, _) in raw_features.items() if begin < at <= complete}
        require(len(keys) == len(available) and set(keys) == available,
                f'Fusion does not match the accepted feature accumulation: {fid}')
        inputs = [raw_features[key][1] for key in keys]
        sample = min(item[1] for item in inputs)
        seconds = Fraction(complete - sample, 10**9)
        x, y = fit_bearings(inputs)
        require(int(event['observation_count']) == int(row['observation_count']) == len(keys)
                and int(row['started_at_ns']) == int(event['started_at_ns']) == sample
                and int(row['completed_at_ns']) == complete
                and int(row['fusion_period_ns']) == complete - sample
                and all(math.isclose(saved, computed, abs_tol=1e-6, rel_tol=0)
                        for name, computed in [('estimated_target_x_meters', x), ('estimated_target_y_meters', y)]
                        for saved in [row[name], event[name]]), f'Fusion output differs: {fid}')
        fusion_rows.append({'fusion_id': fid, 'observations': len(keys), 'sources': len({n for n, _ in keys}),
                            'first_sample_ns': sample, 'complete_ns': complete, 'window_s': float(seconds),
                            'x_m': x, 'y_m': y, 'observation_keys': keys})
        begin = complete

    total_bits = sum(len(payload) * 8 for payload in payloads.values())
    cycle_ends = [int(cycle['committed_at_ns']) for cycle in kinds['CycleCommit']]
    require(len(cycle_ends) == int(result['projection']['cycle_count']), 'Cycle count differs')
    uncovered = sorted(set(cycle_ends) - {row['complete_ns'] for row in fusion_rows})
    max_window = max((row['window_s'] for row in fusion_rows), default=None)
    pending = sorted(key for key, (at, _) in raw_features.items() if at > begin)
    checks = {'payload_rate_60': all(rate == 60 for rate in rates.values()),
              'target_ber_at_most_1e_4': bits > 0 and Fraction(errors, bits) <= Fraction(1, 10_000),
              'fusion_has_at_least_5_points_and_sources': bool(fusion_rows) and
                  all(row['observations'] >= 5 and row['sources'] >= 5 for row in fusion_rows),
              'maximum_fusion_window_at_most_180s': max_window is not None and max_window <= 180}
    summary = {'run_id': run_id, 'definition_sha256': capture['definition_sha256'], 'cycles': len(cycle_ends),
               'sent_frames': len(txs), 'delivered_frames': deliveries, 'compared_frames': len(compared),
               'payload_bits_sent': total_bits, 'airtime_ns': airtime, 'payload_rate_bps': total_bits * 1e9 / airtime,
               'target_crc_failures': crc_failures, 'error_bits': errors, 'compared_bits': bits,
               'ber': errors / bits if bits else None, 'fusion_count': len(fusion_rows),
               'minimum_observations': min((r['observations'] for r in fusion_rows), default=None),
               'minimum_sources': min((r['sources'] for r in fusion_rows), default=None),
               'maximum_fusion_window_s': max_window, 'cycle_ends_without_fusion_ns': uncovered,
               'accepted_observations_pending_at_end': pending, 'checks': checks,
               'all_sent_frames_compared': len(compared) == len(txs),
               'frame_statistics': frame_statistics, 'fusion_windows': fusion_rows}
    if task_configuration:
        durations = [row['end_to_end_ns'] for row in task_rows if row['end_to_end_ns'] is not None]
        max_task_ns = max(durations, default=None)
        summary['tasks'] = task_rows
        summary['maximum_task_ns'] = max_task_ns
        summary['completed_task_count'] = len(durations)
        summary['failed_task_count'] = len(task_rows) - len(durations)
        summary['checks']['maximum_fusion_window_at_most_180s'] = max_task_ns is not None and max_task_ns <= 180 * 10**9
        summary['accepted_observations_pending_at_end'] = []
    if is_sse:
        platform_airtime = result['provenance'].get('payload_airtime')
        require(platform_airtime == {'payload_bits': str(total_bits), 'duration_ns': str(airtime)},
                'Platform display inputs differ from independent payload rate')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('events', type=Path)
    parser.add_argument('definition', type=Path)
    parser.add_argument('--result', type=Path, help='Required with SSE input')
    args = parser.parse_args()
    result = calculate(args.capture, args.events, args.definition, args.result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
