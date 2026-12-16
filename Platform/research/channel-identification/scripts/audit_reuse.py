"""Check the saved ns-3 traces independently, without running the estimator or simulator."""
import csv
import json
import numpy as np
from inventory import ROOT, digest, table

D = ROOT/'results/reuse'


def require(condition, why):
    if not condition:
        raise ValueError(why)


def fusion(p, data, solution):
    ids = [tuple(x) for x in solution['observations']]
    observations = {(x['sender'], x['sequence']): x for x in data['features']}
    tx = {x['tx']: (x['sender'], x['packet']) for x in data['transmissions']}
    accepted = {tx[r['tx']]: r for r in data['receivers']
                if r['receiver'] == 0 and r['disposition'] == 3 and r.get('crc')}
    require(len(set(ids)) == len(ids) and len({x[0] for x in ids}) >= p['minimum_sources'],
            'Duplicate observation or too few sources')
    obs = [observations[i] for i in ids]
    used = [accepted[x['sender'], x['packet']] for x in obs]
    require(min(x['sample_ns'] for x in obs) == solution['start_ns'] and
            max(x['complete_ns'] for x in used) <= solution['output_ns'] == data['commit_ns'],
            'Invalid causal order')
    # Orthogonal bearing-line residual, solved by SVD using the actual quantized angles.
    positions = np.array([p['node_xyz_m'][x['sender']][:2] for x in obs])
    angle = np.deg2rad([x['bearing_cdeg']/100 for x in obs])
    a = np.column_stack((-np.sin(angle), np.cos(angle)))
    b = (a*positions).sum(axis=1)
    xy, _, rank, _ = np.linalg.lstsq(a, b, rcond=None)
    diff = np.linalg.norm(xy-[solution['x_m'], solution['y_m']])
    rms = np.sqrt(np.mean(np.square(a@xy-b)))
    require(rank == 2 and diff < 1e-9 and abs(rms-solution['rms_m']) < 1e-9,
            'Fusion disagrees with bearing-line solution')
    return dict(scenario=data['scenario'], variant=data['variant'],
                unique_sources=len({k[0] for k in ids}), sample_ns=solution['start_ns'],
                last_delivery_ns=max(x['complete_ns'] for x in used), output_ns=solution['output_ns'],
                x_m=xy[0], y_m=xy[1], solver_distance_m=diff, line_rms_m=rms,
                distance_to_simulation_target_m=np.linalg.norm(xy-p['target_xy_m']))


def audit():
    config = ROOT/'configs/binding.json'
    p = json.loads(config.read_text())
    meta = json.loads((D/'identity.json').read_text())
    require(meta['config_sha256'] == digest(config), 'Binding changed')
    require(meta['arrivals_sha256'] == digest(ROOT/p['geometry_asset']), 'Field changed')
    with (D/'summary.csv').open() as f:
        rows = list(csv.DictReader(f))
    with (D/'attempts.csv').open() as f:
        attempts = list(csv.DictReader(f))
    require(len(rows) == meta['runs'] == 6 and len(attempts) == meta['attempts'], 'Incomplete files')
    require({(r['scenario'],r['variant']) for r in rows} ==
            {(s,v) for s in p['scenarios'] for v in p['variants']}, 'Missing comparison')
    seen = set()
    output = []
    for row in rows:
        k = row['scenario'], row['variant']
        f = D/('-'.join(k)+'.json')
        require(digest(f) == row['sha256'], 'Raw trace changed')
        data = json.loads(f.read_text())
        require(k == (data['scenario'],data['variant']), 'Run ID mismatch')
        tx = {x['tx']: x for x in data['transmissions']}
        kept = [r for r in data['receivers'] if r['receiver'] == 0]
        comparisons = [r for r in kept if 'bits' in r]
        bits = sum(r['bits'] for r in comparisons)
        errors = sum(r['errors'] for r in comparisons)
        require(int(row['frames']) == len(kept) == len(tx) and
                int(row['attempts']) == len(data['receivers']) and
                int(row['crc_pass']) == sum(r['crc'] for r in comparisons) and
                int(row['no_decision']) == len(kept)-len(comparisons) and
                int(row['delivered']) == data['deliveries'] == sum(r['disposition']==3 for r in kept) and
                int(row['fusion_count']) == len(data['fusion']) and
                int(row['target_bits']) == bits and
                ((row['target_errors']==row['target_ber']=='') if not bits else
                 (int(row['target_errors'])==errors and float(row['target_ber'])==errors/bits)),
                'Target summary disagrees with receiver trace')
        for rx in data['receivers']:
            key = (*k, rx['rx'])
            a = [r for r in attempts if (r['scenario'],r['variant'],int(r['rx'])) == key]
            t = tx[rx['tx']]
            bound = next(b for b in data['budget'] if b['sender']==t['sender'] and b['receiver']==rx['receiver'])
            require(len(a)==1 and key not in seen and
                    all(a[0][field]==str(value) for field,value in {**bound,**t,**rx}.items()),
                    'Attempt CSV diverged from raw trace')
            seen.add(key)
        output.extend(fusion(p,data,s) for s in data['fusion'])
    require(len(seen)==len(attempts), 'Unexpected attempt rows')
    if output:
        table(D/'fusion_check.csv',output)
    print(f'{len(rows)} configurations, {len(seen)} reception attempts, {len(output)} fusion outputs reconciled')


if __name__ == '__main__':
    audit()
