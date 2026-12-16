"""Make new unbound copies in the isolated RC only. Existing tests and archived v1 stay unchanged."""
import gzip
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root.parent / 'tests'))
from lab import out, C, setup

host = 'http://127.0.0.1:18673'
assert str(C.api.base_url).rstrip('/') == host
assert C.checked(C.api.get('/system/info'))['release_id'] == 'channel-rc-isolated'
destination = out/'demo'
destination.mkdir(exist_ok=False)
runs = json.loads((out/'assembly.json').read_bytes())['runs']
links = {}
for kind, distance in [('native',60), ('controlled',80)]:
    with gzip.open(out/'raw'/(runs[kind]+'.json.gz')) as fp:
        original = json.load(fp)['definition']
    s, p = setup('demo-'+kind, 11, 10, distance)
    lines = ['track_id,time_s,x_m,y_m,z_m']
    for n in s['nodes']:
        pos = n['initial_position']
        xyz = [pos[k+'_meters'] for k in 'xyz']
        observed = next(t for t in original['nodes'] if str(t['node_id']) == n['node_id'])
        assert xyz == [observed[k+'_m'] for k in 'xyz']
        for t in (0,60):
            lines.append(','.join(map(str, ['N'+n['node_id'], t, *xyz])))
    for k in ('bit_rate_bits_per_second','center_frequency_hz','source_level_db',
              'planning_cycle_duration_ns','occupied_bandwidth_hz','target_x_m','target_y_m'):
        assert float(original['experiment'][k if k!='bit_rate_bits_per_second' else 'bit_rate_bps']) == float(p[k])
    exp = C.draft('experiment', '装配练习 · '+str(distance)+' m · 待选信道',p)
    links[kind] = host + '/workspace/experiment?draft=' + exp
    (destination/(kind+'.csv')).write_text('\n'.join(lines)+'\n')
    (destination/(kind+'.json')).write_text(json.dumps(dict(scene=s,experiment=p,source_run=runs[kind]),ensure_ascii=False,indent=2)+'\n')
(destination/'links.json').write_text(json.dumps(links,indent=2)+'\n')
print(links)
