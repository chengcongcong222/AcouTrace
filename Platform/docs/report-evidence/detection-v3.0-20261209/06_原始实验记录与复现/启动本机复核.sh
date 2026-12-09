#!/usr/bin/env bash
set -euo pipefail
repo='/home/ccc/work/NS3_Factory/c-file-workbench'
runtime="$repo/Platform/.runtime"
export V3_SOURCE="$repo/Platform"
export V3_STAGE="$runtime/acceptance-v3-formal"
export V3_WORKER="$runtime/acceptance-v22-budget/build/worker/platform_sim_worker"
export V3_ADAPTER="$runtime/acceptance-v2-20261209/build/worker/platform_resource_catalog_adapter"
export V3_ENVIRONMENT='/home/ccc/work/NS3-BELLHOP-Platform-algorithm-integration-v2/Platform/.runtime/retained-system/data/environments'
export PLATFORM_GEOMETRY_RX_DIAGNOSTICS=1
export PYTHONPATH="$V3_SOURCE/backend/src:$V3_STAGE"
browser="$runtime/channel-analysis-20261021/build/backend/venv/bin/python"
if [[ ! -f "$V3_STAGE/ui-checked/run-history.sqlite3" ]]; then
  echo '本机五组界面复核存档缺失，请使用原始复现包的命令行入口。' >&2
  exit 1
fi
echo '请在浏览器打开 http://127.0.0.1:8021/review ，按 Ctrl+C 结束。'
exec "$browser" -m uvicorn review_app:app --host 127.0.0.1 --port 8021
