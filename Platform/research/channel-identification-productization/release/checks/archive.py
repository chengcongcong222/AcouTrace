"""Capture the three UI runs without repeating the G6 scientific matrix."""
from pathlib import Path
import json, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests'))
from lab import archive, out
from matrix import same
runs = json.loads((out/'assembly.json').read_bytes())['runs']
loaded = {k:archive(v) for k,v in runs.items()}
same(loaded['native'],loaded['repeat'])
a,b = [loaded[k]['definition']['identified_channel'] for k in ('native','controlled')]
assert a['iq']==b['iq'] and not a['ack'] and b['ack']['purpose']
assert a['geometry'][0][0]==60 and b['geometry'][0][0]==80
assert all(s['definition']['schema'].endswith('-v8') for s in loaded.values())
print('native and rerun identical, fixed 60 m -> 80 m replay confirmed, frozen IQ identical')
