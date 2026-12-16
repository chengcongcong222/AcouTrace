"""Compare the first frozen V3.1 task through the candidate gateway in a temporary directory."""
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from ns3_factory_backend.gateway import WorkerGateway
from ns3_factory_backend.wire import StartRunCommand, parse_worker_message
sys.path.insert(0, str(Path.cwd() / 'scripts'))
from recompute_bearing_evidence import calculate


def path(key):
    return Path(os.environ[key]).resolve(strict=True)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


async def validate(temp):
    frozen = path('H') / 'batch/frozen.json'
    manifest = json.loads(frozen.read_bytes())
    job = manifest['jobs'][0]
    assert job['run_id'] == 'v31-t01-1019463402'
    source = frozen.parent / job['relative_path']
    command = json.loads((source / 'command.json').read_bytes())
    definition = temp / 'definitions' / (job['definition_sha256'] + '.json')
    definition.parent.mkdir()
    shutil.copyfile(source / 'definitions' / definition.name, definition)
    assert digest(definition) == command['authored_definition_sha256'] == job['definition_sha256']
    command['authored_definition_path'] = str(definition)
    cfg = json.loads(definition.read_bytes())
    assert cfg['detection_task_v2']['policy'] == 'MotionBoundAdaptiveTdma'
    worker = path('PLATFORM_DETECTION_V31_WORKER')
    assert digest(worker) == manifest['worker_sha256'] == cfg['bearing_evidence_worker_sha256']
    env = temp / 'environments'
    asset = command['environment']['asset_id']
    for name, sha in manifest['scenes']['T01']['environment_file_sha256'].items():
        (env / asset).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path('RETAINED_DATA') / 'environments' / asset / name, env / asset / name)
        assert digest(env / asset / name) == sha
    os.environ['PLATFORM_GEOMETRY_RX_DIAGNOSTICS'] = '1'
    gateway = WorkerGateway(path('PLATFORM_SIM_WORKER_PATH'), env,
                            path('PLATFORM_BEARING_EVIDENCE_WORKER'),
                            path('PLATFORM_DETECTION_V2_WORKER'), worker)
    messages = []
    try:
        ret = await gateway.run(StartRunCommand.model_validate_json(json.dumps(command)), messages.append)
    finally:
        await gateway.shutdown()
    assert ret.completed, ret
    messages.append(ret.completed)
    original = source / 'events.ndjson'
    expected = [parse_worker_message(line) for line in original.read_bytes().splitlines()]
    assert messages == expected
    events = temp / 'events.ndjson'
    events.write_text(''.join(m.model_dump_json(exclude_none=True) + '\n' for m in messages))
    rel = Path('bearing-evidence') / (job['run_id'] + '.json')
    assert digest(temp / rel) == digest(source / rel)
    stats = calculate(temp / rel, events, definition, None)
    archive = json.loads((source / 'independent.json').read_bytes())
    rows = stats['tasks']
    assert rows == archive['tasks'] and len(rows) == 30
    assert len(set(t['cycle_span_ns'] for t in rows)) > 1
    for i, t in enumerate(rows):
        assert t['t4_ns'] - t['t3_ns'] == t['calculation_ns'] == 76000
        assert t['t3_ns'] == t['guard_start_ns'] and t['guard_end_ns'] == t['commit_ns']
        assert t['t5_ns'] == (rows[i+1]['t0_ns'] if i+1 < len(rows) else None)
    keys = ('run_id', 'completed_task_count', 'failed_task_count', 'minimum_sources',
            'payload_rate_bps', 'delivered_frames', 'sent_frames', 'compared_bits',
            'error_bits', 'fusion_count', 'maximum_task_ns')
    assert all(stats[k] == archive[k] for k in keys)
    report = {k: stats[k] for k in keys}
    report.update(source_frozen_sha256=digest(frozen), worker_sha256=digest(worker),
                  reference_events_sha256=digest(original), equal_wire_messages=len(messages),
                  identical_capture_sha256=digest(temp / rel), definition_sha256=digest(definition),
                  equal_tasks=len(rows), cycle_span_ns_range=[f(t['cycle_span_ns'] for t in rows) for f in (min,max)])
    with (path('AUDIT') / 'detection-cycles.csv').open('w', newline='') as fp:
        csvout = csv.DictWriter(fp, fieldnames=rows[0].keys(), lineterminator='\n')
        csvout.writeheader()
        csvout.writerows(rows)
    (path('AUDIT') / 'detection.json').write_text(json.dumps(report, indent=2) + '\n')
    print(report)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(validate(Path(directory)))
