"""Read-only evidence exports for one-factor comparison, rerun and Bellhop assets."""
import argparse, copy, csv, hashlib, json, pathlib, shutil, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser()
p.add_argument('--private', required=True, type=pathlib.Path)
p.add_argument('--workspace', required=True, type=pathlib.Path)
a = p.parse_args()

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def csvsave(name, rows):
    with (ROOT / 'data' / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def fetch_run(rid, tag):
    files = []
    parsed = {}
    for part in ['definition-context', 'results', 'events']:
        route = '/runs/' + rid + '/' + part
        raw = urllib.request.urlopen('http://127.0.0.1:8012' + route, timeout=60).read()
        name = rid + '-' + part + ('.sse' if part == 'events' else '.json')
        (a.private / name).write_bytes(raw)
        files.append(dict(relative_private_path=name, bytes=len(raw), sha256=sha(raw), run_id=rid, source='GET ' + route))
        if part != 'events': parsed[part] = json.loads(raw)
    ctx = parsed['definition-context']; result = parsed['results']
    definition = (a.workspace / 'run-definitions' / (ctx['definition_sha256'] + '.json')).read_bytes()
    assert sha(definition) == ctx['definition_sha256']
    (ROOT / 'data' / ('frozen_definition_' + tag + '.json')).write_bytes(definition)
    save(ROOT / 'data' / ('run_context_' + tag + '.json'), ctx)
    save(ROOT / 'data' / ('run_result_' + tag + '.json'), result)
    return json.loads(definition), result, files

original = json.loads((ROOT / 'data/frozen_definition_5m.json').read_text())
baseline = json.loads((ROOT / 'data/run_result_5m.json').read_text())
contrast = json.loads((ROOT / 'evidence/contrast-run.json').read_text())
definition, result, files = fetch_run(contrast['run_id'], '5m_noise36')

def semantic(d):
    d = copy.deepcopy(d)
    for key in ['experiment_id', 'scenario_id', 'scenario_name', 'experiment_source_revision', 'scenario_source_revision']:
        d.pop(key, None)
    d['experiment'].pop('name')
    return d

left, right = semantic(original), semantic(definition)
before = left['experiment'].pop('waveform_noise_psd_db_re_1upa2_per_hz')
after = right['experiment'].pop('waveform_noise_psd_db_re_1upa2_per_hz')
assert (before, after) == (38, 36)
assert left == right, 'Additional physical input changed in single-factor demonstration'

def summary(res, noise):
    waves = [w for w in res['visualization']['waveform'] if w['receiver_node_id'] == '0']
    errors = sum(int(w['bit_error_count']) for w in waves)
    bits = sum(int(w['payload_bit_count']) for w in waves)
    return dict(run_id=res['run_id'], noise_psd_db_re_1upa2_per_hz=noise, seed=20261104,
                cycle_count=res['projection']['cycle_count'], tx_count=res['projection']['transmission_count'],
                target_delivery_count=res['projection']['local_delivery_count'], payload_error_bits=errors,
                payload_compared_bits=bits, payload_ber=errors / bits,
                target_crc_failures=sum(not w['crc_ok'] for w in waves), fusion_count=len(res['fusion_results']),
                maximum_fusion_window_s=max(int(f['fusion_period_ns']) / 1e9 for f in res['fusion_results']))

csvsave('single_factor_comparison.csv', [summary(baseline, before), summary(result, after)])
save(ROOT / 'evidence/contrast-audit.json', dict(single_changed_physical_field='waveform_noise_psd_db_re_1upa2_per_hz',
     before=before, after=after, other_physical_inputs_equal=True, exclusions='Only resource identities, draft revision and display names'))

rerun_file = ROOT / 'evidence/frozen-rerun.json'
if rerun_file.exists():
    rerun = json.loads(rerun_file.read_text())
    rd, rr, rf = fetch_run(rerun['run_id'], '5m_frozen_rerun'); files += rf
    checks = {'frozen_definition_exactly_equal': rd == original,
              **{key + '_exactly_equal': rr[key] == baseline[key] for key in ['projection', 'fusion_results', 'visualization']}}
    assert all(checks.values()), checks
    save(ROOT / 'evidence/frozen-rerun-audit.json', {**rerun, **checks, 'summary': summary(rr, before)})

asset_files = []
for case, build_id in [('5m', 'env-build-60373e70cfe7'), ('15m', 'env-build-300509861aba')]:
    build_file = a.workspace / 'builds' / (build_id + '.json')
    build = json.loads(build_file.read_text()); artifact = build['artifact']
    inputs = json.loads((ROOT / 'data' / ('environment_inputs_' + case + '.json')).read_text())['payload']
    assert inputs == artifact['source_snapshot']['payload']
    local_dir = a.private / 'bellhop' / case; local_dir.mkdir(parents=True, exist_ok=True)
    save(ROOT / 'data' / ('bellhop_build_' + case + '.json'), build)
    csvsave('ssp_' + case + '.csv', inputs['sound_speed_profile'])
    csvsave('bathymetry_' + case + '.csv', inputs['bathymetry'])
    folder = a.workspace / 'builds' / build_id
    for name in ['environment.env', 'environment.bty', 'environment.arr', 'environment.prt', 'calculation.log', 'ray-preview/environment.env', 'ray-preview/environment.ray']:
        file = folder / name; data = file.read_bytes()
        if name == 'environment.arr': assert sha(data) == artifact['arrivals_sha256']
        if name == 'ray-preview/environment.ray': assert sha(data) == artifact['ray_plot']['sha256']
        if name in artifact['input_summary']['input_files_sha256']:
            assert sha(data) == artifact['input_summary']['input_files_sha256'][name]
        dest = local_dir / name; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
        public = None
        if len(data) < 20000:
            public = 'data/bellhop_' + case + '_' + name.replace('/', '_')
            (ROOT / public).write_bytes(data)
        asset_files.append(dict(case_id=case, environment_asset_id=artifact['environment_asset_id'],
                               relative_private_path=str(dest.relative_to(a.private)), bytes=len(data),
                               sha256=sha(data), repository_path=public, source_path=str(file)))
save(ROOT / 'evidence/supplement-raw-index.json', files)
save(ROOT / 'evidence/bellhop-file-index.json', asset_files)
print(json.dumps({'contrast': summary(result, after), 'private_raw_files': len(files), 'bellhop_files': len(asset_files)}, ensure_ascii=False))
