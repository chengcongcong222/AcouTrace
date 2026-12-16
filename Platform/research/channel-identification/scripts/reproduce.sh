#!/usr/bin/env bash
# Run in an independent checkout. No downloads, production services, or raw recordings.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1
python -c "import sys; sys.exit(0 if __debug__ else 2)"
if [[ -n "${PYTHONOPTIMIZE:-}" ]]; then echo 'Unset PYTHONOPTIMIZE' >&2; exit 2; fi
bash scripts/build.sh
python scripts/known.py
python scripts/training_check.py
python scripts/publish.py
python scripts/run_study.py
python scripts/audit_reuse.py
python -m unittest discover -s tests -v
python scripts/figures.py
python scripts/reuse_figures.py
python scripts/console.py --capture
