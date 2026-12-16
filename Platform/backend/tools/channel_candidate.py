"""Run the real API, built SPA and Worker on a separate, loopback-only study workspace."""

from pathlib import Path
import os
import gzip
import fcntl
import subprocess
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from ns3_factory_backend.api import create_app, BackendSettings

platform = Path(__file__).resolve().parents[2]
home = Path(os.environ["G6_HOME"]).resolve()
worker = Path(os.environ["G6_BUILD"]).resolve() / "worker"
dist = platform / "frontend/dist"
port = 18673
home.mkdir(parents=True, exist_ok=True)
marker = home / ".channel-rc"
if not marker.exists() and any(home.iterdir()):
    raise SystemExit("请选择空的隔离工作区，不能使用已有服务数据目录")
marker.touch(exist_ok=True)
owner = marker.open("rb")
fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
if not (home / "env/ci-g6-5m-25k/manifest.txt").is_file():
    home.mkdir(exist_ok=True, parents=True)
    (home / "env").mkdir(exist_ok=True)
    arrival = home / "25000.arr"
    arrival.write_bytes(
        gzip.decompress(
            (
                platform / "research/channel-identification/results/known/25000.arr.gz"
            ).read_bytes()
        )
    )
    subprocess.run(
        [
            worker / "platform_environment_asset_publisher",
            arrival,
            home / "env",
            "ci-g6-5m-25k",
        ],
        check=True,
    )
os.environ.update(PLATFORM_BEARING_EVIDENCE="1", PLATFORM_GEOMETRY_RX_DIAGNOSTICS="1")
# Optional evidence executables are immutable, hash-pinned by old definitions.
# The live data directories are never supplied to these child processes.
def evidence_binary(key):
    if not os.getenv(key):
        return None
    return Path(os.environ[key]).resolve(strict=True)


app = create_app(
    BackendSettings(
        worker_executable=worker / "platform_sim_worker",
        bearing_evidence_worker=evidence_binary("PLATFORM_BEARING_EVIDENCE_WORKER"),
        detection_v2_worker=evidence_binary("PLATFORM_DETECTION_V2_WORKER"),
        detection_v31_worker=evidence_binary("PLATFORM_DETECTION_V31_WORKER"),
        detection_v2_fusion_ns=int(os.getenv("PLATFORM_DETECTION_V2_FUSION_NS", "0")) or None,
        environment_repository_root=home / "env",
        resource_catalog_adapter=worker / "platform_resource_catalog_adapter",
        trajectory_generator_executable=worker / "platform_trajectory_generator_bridge",
        authoring_reference_asset_root=platform
        / "environment/assets/reference_shallow_water_v1",
        authoring_workspace_root=home / "workspace",
        include_legacy_presets=False,
        frontend_origin=f"http://127.0.0.1:{port}",
        persist_run_history=True,
        source_revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=platform, text=True
        ).strip(),
        frontend_release="Channel RC",
        release_id="channel-rc-isolated",
    )
)
app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")


@app.middleware("http")
async def spa(request, call_next):
    if request.method == "GET" and "text/html" in request.headers.get("accept", ""):
        return FileResponse(
            dist / "index.html", headers={"Cache-Control": "no-store", "Vary": "Accept"}
        )
    return await call_next(request)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=port)
