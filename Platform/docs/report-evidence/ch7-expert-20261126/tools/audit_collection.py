"""Independent read-only reconciliation and preservation checks (no simulation)."""
import argparse, csv, hashlib, json, pathlib, subprocess, urllib.request
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser(); p.add_argument('--private', required=True, type=pathlib.Path)
p.add_argument('--source', required=True, type=pathlib.Path); a = p.parse_args()
def readj(p): return json.loads(p.read_text())
def get(route): return json.load(urllib.request.urlopen('http://127.0.0.1:8012' + route, timeout=60))
def rows(name): return list(csv.DictReader((ROOT / 'data' / name).open(encoding='utf-8-sig')))
def sha(b): return hashlib.sha256(b).hexdigest()
checks = []
def check(label, condition, detail=None):
    checks.append({'check': label, 'passed': bool(condition), 'detail': detail})
    assert condition, label

for item in readj(ROOT / 'evidence/run-index.json'):
    c = item['case_id']; rid = item['run_id']
    cr = rows('cycle_metrics_' + c + '.csv'); fr = rows('fusion_results_' + c + '.csv')
    result = readj(ROOT / 'data' / ('run_result_' + c + '.json'))
    check(c + ' 30 consecutive complete cycles', [int(x['cycle_no']) for x in cr] == list(range(1, 31)))
    events = [json.loads(line) for line in (ROOT / 'data' / ('communication_events_' + c + '.jsonl')).read_text().splitlines()]
    counts = Counter(e['trace']['kind'] for e in events)
    check(c + ' event/result/table tx count', counts['Transmission'] == sum(int(x['tx_count']) for x in cr) == int(result['projection']['transmission_count']))
    receptions = [e['trace']['payload'] for e in events if e['trace']['kind'] == 'Reception']
    target = [e for e in receptions if e['receiver_node_id'] == '0']
    check(c + ' target delivery count', sum(e['disposition'] == 'LocalDelivery' for e in target) == sum(int(x['target_delivery_count']) for x in cr) == item['target_deliveries'])
    for field, trace in [('payload_error_bits', 'bit_error_count'), ('payload_compared_bits', 'payload_bit_count')]:
        check(c + ' ' + field, sum(int(x[field]) for x in cr) == sum(int(e['waveform'][trace]) for e in target))
    check(c + ' fusion counts', counts['Fusion'] == len(fr) == len(result['fusion_results']) == sum(int(x['completed_fusion_count']) for x in cr))
    check(c + ' missing residual remains empty', all(x['residual_rms_m'] == '' for x in fr))
    check(c + ' frozen definition hash', sha((ROOT / 'data' / ('frozen_definition_' + c + '.json')).read_bytes()) == item['definition_sha256'])
    check(c + ' event references resolve', all(set(x['source_event_ids'].split(';')) <= {e['sequence'] for e in events} for x in cr + fr))
    check(c + ' mobile/node count', sum(x['is_moving'] == 'True' for x in rows('scene_nodes_' + c + '.csv')) == (5 if c == '5m' else 7))
    if c == '5m':
        check('5m cycle6 missing source', int(cr[5]['target_delivery_count']) == 4 and int(cr[5]['completed_fusion_count']) == 0)
        cross = next(f for f in fr if f['related_cycle_no'] == '7')
        check('5m cycle7 cross-cycle fusion', float(cross['fusion_window_s']) == 40 and int(cross['observation_count']) == 9 and int(cross['unique_source_count']) == 5)
    else:
        check('15m cycles22-24 preserve failures and six-source fusion', all(int(cr[i-1]['target_delivery_count']) == 6 and any(f['related_cycle_no'] == str(i) and int(f['unique_source_count']) == 6 for f in fr) for i in [22, 23, 24]))

preservation = {}
routes = {'drafts.json': ('/authoring/drafts', 'draft_id'), 'runs.json': ('/runs', 'run_id'),
          'environments.json': ('/environments', None), 'algorithms.json': ('/algorithms', None),
          'trajectories.json': ('/trajectories', None)}
for filename, (route, key) in routes.items():
    old = readj(a.private / filename); new = get(route)
    if key:
        current = {r[key]: r for r in new}
        check(filename + ' all originals unchanged', all(r == current.get(r[key]) for r in old))
        ids = {r[key] for r in old}
        preservation[filename] = {'original_count': len(old), 'current_count': len(new), 'new_ids': [r[key] for r in new if r[key] not in ids]}
    else:
        check(filename + ' unchanged', old == new)
    (a.private / ('after-' + filename)).write_text(json.dumps(new, ensure_ascii=False, indent=2))
check('No active run', all(r['lifecycle'] in ['Completed', 'Failed', 'Cancelled'] for r in get('/runs')))

identity = readj(ROOT / '00_environment/identity.json')
diff = subprocess.check_output(['git', 'diff', '--binary'], cwd=a.source)
check('Original source tracked changes unchanged', sha(diff) == identity['source']['diff_sha256'])
status = subprocess.check_output(['git', 'status', '--short'], cwd=a.source).decode().splitlines()
check('Original source status unchanged', status == identity['source']['status'])
check('Backend identity unchanged', get('/system/info') == identity['backend']['system'])
for asset, digest in identity['frontend']['assets'].items():
    data = urllib.request.urlopen('http://127.0.0.1:4182/assets/' + asset).read()
    check('Frontend asset unchanged ' + asset, sha(data) == digest)
check('Main entry healthy', get('/health')['status'] == 'ok')
summary = {'checked_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(), 'checks': checks,
           'preservation': preservation, 'all_passed': all(c['passed'] for c in checks)}
(ROOT / 'evidence/final-audit.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'checks': len(checks), 'all_passed': summary['all_passed'], 'preservation': preservation}, ensure_ascii=False))
