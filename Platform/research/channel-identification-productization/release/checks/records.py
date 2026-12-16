"""Reconcile raw UI records, including overhearing and historical reruns. Python 3.11+."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import zlib

ui = Path(os.getenv('SHOTS', Path(__file__).resolve().parents[1]/'evidence/ui'))


def read(name):
    return json.loads((ui/name).read_bytes())


def table(name, rows):
    with (ui/name).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def key(item):
    return item['transmission_id'], item['receiver_node_id']


def valid(data):
    return zlib.crc32(data[:-4]) == int.from_bytes(data[-4:], 'little')


runs = read('assembly.json')['runs']
history = read('history.json')
assert history['run'] == runs['controlled']
runs['archived-repeat'] = history['repeat']
motion = read('motion.json')
runs['motion'] = motion['run']
tasks = motion['tasks']
assert len(tasks) == 4 and len({int(t['committed_at_ns']) - int(t['started_at_ns']) for t in tasks}) > 1
for t in tasks:
    assert t['status'] == 'Completed' and t['source_count'] == t['active_senders'] == 5
    assert not t['fallback_senders'] and int(t['published_at_ns']) - int(t['fusion_started_at_ns']) == 76000
assert not read('reopened.json')['errors']
frames, overview, fusion, nodes = [], [], [], []
for name, run in runs.items():
    with gzip.open(ui / 'raw' / (run+'.json.gz')) as f:
        raw = json.load(f)
    h, d, w = (raw[k] for k in ('history', 'definition', 'waveform'))
    assert h['lifecycle'] == 'Completed' and not w['capture_incomplete']
    assert run == h['result']['run_id'] == w['run_id'] == raw['context']['run_id']
    encoded = json.dumps(d, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode()
    assert hashlib.sha256(encoded).hexdigest() == h['command']['authored_definition_sha256'] == w['definition_sha256']
    policy = d.get('identified_channel', {}).get('binding', {})
    tx = {r['transmission_id']:r for r in w['tx_frames']}
    delivered = {r['transmission_id'] for r in w['accepted_features']}
    rx = {key(r):r for r in w['rx_decisions']}
    shown = {key(r):r for r in h['result']['visualization']['waveform']}
    reception = [e['trace'] for e in h['events'] if e['trace']['kind'] == 'Reception']
    assert len(tx) == 20 and len(rx) == len(shown) == len(reception) == 100
    data = []
    for e in reception:
        p = e['payload']
        ident, receiver = k = key(p)
        sent = tx[ident]
        received = rx.pop(k)
        v = shown.pop(k)
        a, b = (bytes.fromhex(x['frame_hex']) for x in (sent, received))
        assert len(a) == len(b) == 19 and valid(a)
        wrong = sum((x ^ y).bit_count() for x,y in zip(a[:-4],b[:-4]))
        assert wrong == int(v['bit_error_count']) == int(p['waveform']['bit_error_count'])
        assert valid(b) == received['crc_ok'] == v['crc_ok'] == p['waveform']['crc_ok']
        target = receiver == str(d['fusion_center_node_id'])
        local = p['disposition'] == 'LocalDelivery'
        assert local == (valid(b) and target) == (target and ident in delivered)
        data.append(dict(label=name, run=run, tx=ident, sender=sent['sender_node_id'],
                         receiver=receiver, target=int(target), selected=int(target and sent['sender_node_id']==policy.get('sender_node_id')),
                         start_ns=sent['started_at_ns'], end_ns=sent['ended_at_ns'], reception_ns=e['occurred_at_ns'],
                         payload_bits=120, wrong_bits=wrong, crc_ok=int(valid(b)), delivered=int(local)))
    assert not rx and not shown
    frames.extend(data)
    results = h['result']['fusion_results']
    for i, r in enumerate(results, 1):
        fusion.append(dict(label=name, run=run, number=i, **{k:json.dumps(v, ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()}))
    for n in d['nodes']:
        nodes.append(dict(label=name, run=run, **n))
    targets = [r for r in data if r['target']]
    overview.append(dict(label=name, run=run, policy=policy.get('policy','MotionBoundAdaptiveTdma'),
                         events=len(h['events']), receptions=len(data), target_frames=len(targets),
                         target_errors=sum(r['wrong_bits'] for r in targets), target_bits=sum(r['payload_bits'] for r in targets),
                         selected_frames=sum(r['selected'] for r in targets), deliveries=sum(r['delivered'] for r in targets),
                         fusions=len(results), definition_sha256=w['definition_sha256']))
for file, records in [('runs',overview), ('receptions',frames), ('fusion',fusion), ('nodes',nodes)]:
    table(file+'.csv', records)
print('Reconciled',len(frames),'receptions and',len(fusion),'fusion outputs across',len(runs),'archives including repeats.')
