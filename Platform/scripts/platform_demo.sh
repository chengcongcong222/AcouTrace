#!/usr/bin/env bash

set -euo pipefail

platform_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build_dir="${PLATFORM_DEMO_BUILD_DIR:-${platform_root}/build/platform-demo}"
state_dir="${PLATFORM_DEMO_STATE_DIR:-${platform_root}/.runtime/demo}"
environment_repository="${PLATFORM_ENVIRONMENT_REPOSITORY:-${state_dir}/environment-repository}"
backend_port="${PLATFORM_BACKEND_PORT:-8000}"
frontend_port="${PLATFORM_FRONTEND_PORT:-4173}"
backend_source="${PLATFORM_BACKEND_SOURCE_ROOT:-${platform_root}/backend/src}"
frontend_dist="${PLATFORM_FRONTEND_DIST_ROOT:-${platform_root}/frontend/dist}"
pid_dir="${state_dir}/pids"
log_dir="${state_dir}/logs"

worker="${build_dir}/worker/platform_sim_worker"
adapter="${PLATFORM_RESOURCE_CATALOG_ADAPTER:-${build_dir}/worker/platform_resource_catalog_adapter}"
trajectory_generator="${build_dir}/worker/platform_trajectory_generator_bridge"
environment_publisher="${build_dir}/worker/platform_environment_asset_publisher"
asset_builder="${build_dir}/environment/platform_reference_environment_builder"
reference_environment_assets="${platform_root}/environment/assets/reference_shallow_water_v1"
acceptance_environment_asset_id="reference-shallow-water-v1"
backend_python="${build_dir}/backend/venv/bin/python"
npm="${platform_root}/frontend/scripts/npm.sh"

usage() {
  echo "usage: $0 {prepare|preflight|start|stop|restart|restart-frontend|status}" >&2
  exit 64
}

pid_alive() {
  local file="$1"
  [[ -s "${file}" ]] && kill -0 -- "-$(<"${file}")" 2>/dev/null
}

preflight() {
  python3 "${platform_root}/scripts/platform_preflight.py" \
    --platform-root "${platform_root}" \
    --build-dir "${build_dir}" \
    --frontend-dist "${frontend_dist}" \
    --environment-repository "${environment_repository}" \
    --acceptance-environment-asset-id "${acceptance_environment_asset_id}" \
    --backend-port "${backend_port}" \
    --frontend-port "${frontend_port}"
}

prepare_ocean_authoring() {
  if "${backend_python}" -c 'import numpy, netCDF4, cftime' >/dev/null 2>&1; then
    return
  fi
  local wheel_dir="${PLATFORM_OCEAN_WHEELHOUSE:-${platform_root}/.runtime/ocean-wheels}"
  if [[ -d "${wheel_dir}" ]]; then
    PLATFORM_DEMO_BUILD_DIR="${build_dir}" \
      bash "${platform_root}/scripts/setup_ocean_authoring.sh"
  else
    echo "WOA_READER_UNAVAILABLE: 未提供离线科学计算 wheels；仍可复用已保存剖面、导入文件或明确选择参考案例。" >&2
    echo "可使用 scripts/setup_ocean_authoring.sh 配置 WOA 读取依赖。" >&2
  fi
}

prepare() {
  if [[ -z "${PLATFORM_NS3_PREFIX:-}" ]]; then
    echo "PREPARE_NS3_PREFIX_REQUIRED: set PLATFORM_NS3_PREFIX to the ns-3.47 install prefix" >&2
    exit 2
  fi
  cmake -S "${platform_root}" -B "${build_dir}" -G Ninja \
    -DBUILD_TESTING=ON -DPLATFORM_ENABLE_NS3=ON \
    -DCMAKE_PREFIX_PATH="${PLATFORM_NS3_PREFIX}"
  cmake --build "${build_dir}"
  prepare_ocean_authoring
  ctest --test-dir "${build_dir}" --output-on-failure
  (
    cd "${platform_root}/frontend"
    VITE_API_BASE_URL="http://127.0.0.1:${backend_port}" \
      "${npm}" ci --offline --cache "${platform_root}/third_party/npm_cache"
    VITE_API_BASE_URL="http://127.0.0.1:${backend_port}" "${npm}" run build
  )
  mkdir -p "${environment_repository}"
  "${asset_builder}" "${reference_environment_assets}" "${environment_repository}"
  preflight
}

start_frontend() {
  (
    cd "${platform_root}/frontend"
    nohup setsid "${npm}" run preview -- --host 127.0.0.1 --port "${frontend_port}" --strictPort --outDir "${frontend_dist}" \
      >"${log_dir}/frontend.log" 2>&1 &
    echo "$!" >"${pid_dir}/frontend.pid"
  )
}

start() {
  mkdir -p "${pid_dir}" "${log_dir}"
  if pid_alive "${pid_dir}/backend.pid" || pid_alive "${pid_dir}/frontend.pid"; then
    echo "START_ALREADY_RUNNING" >&2
    exit 2
  fi
  prepare_ocean_authoring
  preflight
  if [[ ! -f "${backend_source}/ns3_factory_backend/main.py" ]]; then
    echo "START_BACKEND_SOURCE_UNAVAILABLE: ${backend_source}" >&2
    exit 2
  fi
  # A delivery/worktree directory can legitimately be copied without its Git
  # administration directory.  The demo must remain runnable in that state:
  # source revision is provenance only and is not a runtime dependency.
  source_revision="${PLATFORM_SOURCE_REVISION:-}"
  if [[ -z "${source_revision}" ]]; then
    if git -C "${platform_root}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      source_revision="$(git -C "${platform_root}" rev-parse HEAD)"
      if ! git -C "${platform_root}" diff --quiet || \
         [[ -n "$(git -C "${platform_root}" ls-files --others --exclude-standard)" ]]; then
        source_revision="working-tree@${source_revision}"
      fi
    else
      source_revision="local-tree-without-git-metadata"
    fi
  fi
  PYTHONPATH="${backend_source}" \
  PLATFORM_BELLHOP_EXECUTABLE="${PLATFORM_BELLHOP_EXECUTABLE:-${platform_root}/.runtime/tools/bellhopcuda/bin/bellhopcxx2d}" \
  PYTHONDONTWRITEBYTECODE=1 \
  PLATFORM_SIM_WORKER="${worker}" \
  PLATFORM_ENVIRONMENT_REPOSITORY="${environment_repository}" \
  PLATFORM_RESOURCE_CATALOG_ADAPTER="${adapter}" \
  PLATFORM_TRAJECTORY_GENERATOR="${trajectory_generator}" \
  PLATFORM_ENVIRONMENT_ASSET_PUBLISHER="${environment_publisher}" \
  PLATFORM_ACCEPTANCE_BASELINE="${platform_root}/acceptance/acceptance4_baseline_v1.json" \
  PLATFORM_ACCEPTANCE_ENVIRONMENT_ASSET_ID="${acceptance_environment_asset_id}" \
  PLATFORM_SOURCE_REVISION="${source_revision}" \
  PLATFORM_BUILD_CONFIGURATION="ns3-on-offline-demo" \
  PLATFORM_FRONTEND_ORIGIN="http://127.0.0.1:${frontend_port}" \
    nohup setsid "${backend_python}" -m uvicorn ns3_factory_backend.main:app \
      --host 127.0.0.1 --port "${backend_port}" \
      >"${log_dir}/backend.log" 2>&1 &
  echo "$!" >"${pid_dir}/backend.pid"
  start_frontend

  if ! "${backend_python}" - "${backend_port}" "${PLATFORM_DEMO_READY_TIMEOUT_S:-60}" <<'PY'
import json, sys, time, urllib.request
url = f"http://127.0.0.1:{sys.argv[1]}/ready"
deadline = time.monotonic() + float(sys.argv[2])
while time.monotonic() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=1) as response:
            if json.load(response).get("status") == "ready":
                raise SystemExit(0)
    except Exception:
        time.sleep(0.1)
raise SystemExit(1)
PY
  then
    echo "START_READINESS_FAILED: see ${log_dir}/backend.log" >&2
    stop
    exit 2
  fi
  echo "PLATFORM_DEMO_READY http://127.0.0.1:${frontend_port}"
}

stop() {
  local name pid file
  local names=("$@")
  if [[ ${#names[@]} -eq 0 ]]; then names=(frontend backend); fi
  for name in "${names[@]}"; do
    file="${pid_dir}/${name}.pid"
    if [[ -f "${file}" ]]; then
      pid="$(<"${file}")"
      if kill -0 -- "-${pid}" 2>/dev/null; then
        kill -- "-${pid}"
        for _ in {1..50}; do
          kill -0 -- "-${pid}" 2>/dev/null || break
          sleep 0.1
        done
        if kill -0 -- "-${pid}" 2>/dev/null; then
          echo "STOP_TIMEOUT: ${name} process group ${pid}" >&2
          exit 2
        fi
      fi
      : >"${file}"
    fi
  done
  echo "PLATFORM_DEMO_STOPPED ${names[*]}"
}

restart_frontend() {
  # A UI-only snapshot update must not discard process-local Run events.
  [[ -f "${frontend_dist}/index.html" ]] || { echo "FRONTEND_DIST_UNAVAILABLE" >&2; exit 2; }
  pid_alive "${pid_dir}/backend.pid" || { echo "BACKEND_NOT_RUNNING" >&2; exit 2; }
  stop frontend
  start_frontend
}

status() {
  if pid_alive "${pid_dir}/backend.pid" && pid_alive "${pid_dir}/frontend.pid"; then
    echo "PLATFORM_DEMO_RUNNING"
  else
    echo "PLATFORM_DEMO_NOT_RUNNING"
    exit 1
  fi
}

case "${1:-}" in
  prepare) prepare ;;
  preflight) preflight ;;
  start) start ;;
  stop) stop ;;
  restart) stop; start ;;
  restart-frontend) restart_frontend ;;
  status) status ;;
  *) usage ;;
esac
