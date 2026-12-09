"""Read-only projection of the optional Worker capture, independent of run outcomes."""
from collections import defaultdict
import json
from pathlib import Path


def load_bearing_capture(root: Path, run_id: str, definition_sha256: str | None):
    if not definition_sha256:
        return None
    path = root / 'bearing-evidence' / f'{run_id}.json'
    try:
        with path.open('rb') as stream:
            raw = stream.read(64 * 1024 * 1024 + 1)
        if len(raw) > 64 * 1024 * 1024:
            return None
        data = json.loads(raw)
        if (data.get('schema_version') != 1 or data.get('run_id') != run_id
                or data.get('definition_sha256') != definition_sha256):
            return None
        return raw, data
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def airtime_summary(data: dict, transmission_count: int) -> dict | None:
    if data.get('capture_incomplete') is not False:
        return None
    try:
        airtime = data['airtime']
        if (airtime['transmission_count'] != transmission_count
                or len(data['tx_frames']) != transmission_count
                or int(airtime['payload_bits']) <= 0 or int(airtime['duration_ns']) <= 0):
            return None
        return {'payload_bits': airtime['payload_bits'], 'duration_ns': airtime['duration_ns']}
    except (KeyError, ValueError, TypeError):
        return None


def detection_task_summary(data: dict, cycle_count: int) -> list[dict] | None:
    if data.get('capture_incomplete') is not False or not data.get('detection_task_events'):
        return None
    try:
        stages: dict[int, dict] = defaultdict(dict)
        features: dict[str, list[dict]] = defaultdict(list)
        for row in data['detection_task_events']:
            task = stages[int(row['task_id'])]
            stage = row['stage']
            if stage in task:
                return None
            task[stage] = row
        if set(stages) != set(range(cycle_count)):
            return None
        for row in data['accepted_features']:
            features[row['ingested_at_ns']].append(row)
        schedules = {int(row['task_id']): row for row in data.get('detection_task_schedules', [])}
        if schedules and set(schedules) != set(stages):
            return None
        records = []
        for index in range(cycle_count):
            task = stages[index]
            result = task.get('ResultPublished')
            failure = task.get('TaskFailed')
            if bool(result) == bool(failure):
                return None
            observation = features[task['ReceptionDeadline']['time_ns']]
            started = task['TaskStarted']['time_ns']
            next_task = stages[index + 1]['TaskStarted']['time_ns'] if index + 1 < cycle_count else None
            records.append({
                'task': index + 1, 'status': (result or failure)['status'],
                'started_at_ns': started, 'feature_ready_at_ns': task['FeaturesReady']['time_ns'],
                'fusion_started_at_ns': task.get('FusionStarted', {}).get('time_ns'),
                'published_at_ns': result['time_ns'] if result else None,
                'next_started_at_ns': next_task,
                'accepted_reception_ids': [row['reception_id'] for row in observation],
                'source_count': len({row['source_node_id'] for row in observation}),
            })
            if schedules:
                schedule = schedules[index]
                if (int(started) != schedule['t0_ns'] or
                        int(task['ReceptionDeadline']['time_ns']) != schedule['guard_start_ns'] or
                        (next_task is not None and int(next_task) != schedule['commit_ns'])):
                    return None
                records[-1].update(guard_start_ns=str(schedule['guard_start_ns']),
                    committed_at_ns=str(schedule['commit_ns']),
                    active_senders=len(schedule['demands']),
                    fallback_senders=sum(bool(bound['fallback_reason']) for bound in schedule['bounds']))
        return records
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
