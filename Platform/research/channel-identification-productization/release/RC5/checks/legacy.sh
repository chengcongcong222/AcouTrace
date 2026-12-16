set -eu
export SHOTS="$AUDIT"
mkdir -p "$AUDIT"
$VPY "$R/tests/frozen_cases.py" >"$LGS/cases-$1.log" 2>&1 || { tail -5 "$LGS/cases-$1.log"|cut -c1-148;exit 1; }
$VPY "$T/checks/independent.py" >"$LGS/detection-$1.log" 2>&1 || { tail -8 "$LGS/detection-$1.log";exit 1; }
cmp "$AUDIT/detection.json" "$T/evidence/detection.json";cmp "$AUDIT/detection-cycles.csv" "$T/evidence/detection-cycles.csv"
$VPY - <<'PY'
import os, json,hashlib
from pathlib import Path
a,b=[json.loads((p/'cases.json').read_bytes())for p in (Path(os.environ['AUDIT']),Path(os.environ['T'])/'evidence')]
assert len(a)==len(b)==2
for x,y in zip(a,b):
 assert x.pop('worker_sha256')==hashlib.sha256(Path(os.environ['PLATFORM_SIM_WORKER_PATH']).read_bytes()).hexdigest()
 y.pop('worker_sha256')
 assert x==y
print('5m,15m and independent 30-task check matched')
PY
