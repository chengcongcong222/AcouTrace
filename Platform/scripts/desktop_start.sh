#!/usr/bin/env bash
# Windows desktop entry: start only the existing, explicitly configured system.
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PLATFORM_LOCAL_PROFILE="${repository_root}/Platform/.runtime/current-system.env"
if [[ ! -f "${PLATFORM_LOCAL_PROFILE}" ]]; then
  echo "找不到本机启动配置，请恢复现有系统的启动配置后重试。" >&2
  exit 2
fi
source "${PLATFORM_LOCAL_PROFILE}"
: "${PLATFORM_FRONTEND_PORT:?启动配置缺少网页端口}"
: "${PLATFORM_BACKEND_PORT:?启动配置缺少服务端口}"

bash "${repository_root}/start-platform.sh" start

# The normal launcher checks backend readiness on a cold start. Check both
# endpoints here as well, including when it reports an already-running system.
python3 - "${PLATFORM_FRONTEND_PORT}" "${PLATFORM_BACKEND_PORT}" <<'PY'
import json
import sys
import time
import urllib.request

frontend_port, backend_port = map(int, sys.argv[1:])
if not all(1 <= port <= 65535 for port in (frontend_port, backend_port)):
    raise SystemExit("启动配置中的端口无效。")
frontend = f"http://127.0.0.1:{frontend_port}"
backend = f"http://127.0.0.1:{backend_port}"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
deadline = time.monotonic() + 30
while time.monotonic() < deadline:
    try:
        with opener.open(backend + "/ready", timeout=2) as response:
            ready = json.load(response).get("status") == "ready"
        with opener.open(frontend, timeout=2) as response:
            page = response.read(131072).decode("utf-8")
        if ready and 'id="root"' in page:
            print(f"PLATFORM_DESKTOP_URL={frontend}")
            print(f"PLATFORM_DESKTOP_READY={backend}/ready")
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.5)
else:
    raise SystemExit("系统尚未就绪。请查看启动窗口和服务日志后重试；不会自动重启已有服务。")
PY
