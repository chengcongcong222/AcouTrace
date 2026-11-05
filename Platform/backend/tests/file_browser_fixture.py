"""Ephemeral real-Worker browser test server; never a deployment entrypoint."""
import os
import json
import shutil
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from helpers import resource_catalog
from file_experiments_test import identity_recording
from ns3_factory_backend.api import BackendSettings, create_app

root = Path(os.environ["FILE_BROWSER_ROOT"])
workspace = root/"workspace"
identity_recording(workspace)
source = Path(os.environ["PLATFORM_RECORDED_TEST_ASSET"])
manifest = json.loads((source/"manifest.json").read_bytes())
shutil.copytree(source, workspace/"recorded-channels"/manifest["asset_id"]/"1")
(root/"repository").mkdir()
(root/"upload.bin").write_bytes(bytes(range(200)))
app = create_app(BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
    environment_repository_root=root/"repository", authoring_workspace_root=workspace,
    source_revision="ed1a4dd+c-file-workbench-test"), resource_catalog=resource_catalog())
dist = Path(__file__).resolve().parents[2]/"frontend/dist"
app.mount("/assets", StaticFiles(directory=dist/"assets"), name="frontend-assets")

@app.get("/workspace/channel-test")
@app.get("/channel-tests/{group_id}")
@app.get("/")
def page(group_id: str | None = None):
    return FileResponse(dist/"index.html")
