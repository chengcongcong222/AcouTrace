"""Freshly authored moving-node run, dispatched by the isolated service."""
import sys
from pathlib import Path
import json
import os
import hashlib
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tests'))
from lab import setup, run, C, save
from ns3_factory_backend.bearing_evidence import detection_task_summary

assert str(C.api.base_url).rstrip('/') == 'http://127.0.0.1:18673'
scene, payload = setup('release-motion', moving=True)
payload['detection_task_policy'] = 'MotionBoundAdaptiveTdma'
result = run(payload, '独立探测 · 位置自适应周期')
frozen = result['definition']
worker = hashlib.sha256(Path(os.environ['PLATFORM_DETECTION_V31_WORKER']).read_bytes()).hexdigest()
assert frozen['bearing_evidence_worker_sha256'] == worker
assert 'identified_channel' not in frozen
tasks = detection_task_summary(result['waveform'], int(payload['simulation_cycle_count']))
assert tasks and len(tasks) == int(payload['simulation_cycle_count'])
save('motion.json', dict(run=result['history']['command']['run_id'], worker=worker,
                         scene=scene, payload=payload, tasks=tasks))
print(len(tasks), tasks[0])
