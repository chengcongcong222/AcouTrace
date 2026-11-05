"""Formal Worker comparison; real-CIR failures are retained, never asserted away."""
import asyncio
import json
import os
from pathlib import Path
import shutil

import httpx
import pytest

from helpers import resource_catalog
from ns3_factory_backend.api import BackendSettings, create_app
from file_experiments_test import identity_recording, terminal
from ns3_factory_backend.file_experiments import FileExperiment


@pytest.fixture(autouse=True)
def allow_candidate_in_isolated_tests(monkeypatch):
    monkeypatch.setenv("PLATFORM_ENABLE_RECEIVER_CANDIDATE", os.environ.get("RECEIVER_TEST_VERSION", "3"))


def test_receiver_version_validation():
    body = dict(name="test", filename="test", file_sha256="a" * 64,
                channels=[dict(asset_id="test")], request_key="test")
    assert FileExperiment(**body).receiver_version == 1
    assert FileExperiment(**body, receiver_version=3).receiver_version == 3
    assert FileExperiment(**body, receiver_version=4).receiver_version == 4
    for value in (True, False, "2", 2.0, 0, 5):
        with pytest.raises(ValueError): FileExperiment(**body, receiver_version=value)


@pytest.mark.skipif(not os.environ.get("PLATFORM_SIM_WORKER_PATH"), reason="Worker required")
def test_tracked_receiver_identity_and_frozen_versions(tmp_path):
    asyncio.run(exercise(tmp_path, False))


@pytest.mark.skipif(not os.environ.get("RECEIVER_CIR_ROOT") or not os.environ.get("PLATFORM_SIM_WORKER_PATH"), reason="installed CIRs and Worker required")
def test_tracked_receiver_real_matrix(tmp_path):
    asyncio.run(exercise(tmp_path, True))


@pytest.mark.skipif(not os.environ.get("RECEIVER_ORIGINAL_GROUP") or not os.environ.get("PLATFORM_SIM_WORKER_PATH"), reason="archived user case required")
def test_original_failed_file_receiver_comparison(tmp_path):
    asyncio.run(exercise(tmp_path, True, True))


async def exercise(tmp_path, real, original=False):
    workspace = tmp_path / "workspace"
    if real:
        source = Path(os.environ["RECEIVER_CIR_ROOT"])
        shutil.copytree(source, workspace / "recorded-channels")
        ids = sorted(p.name for p in source.iterdir() if p.is_dir())
    else:
        ids = [identity_recording(workspace)]
    repo = tmp_path / "empty"; repo.mkdir()
    settings = BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
        environment_repository_root=repo, authoring_workspace_root=workspace)
    app = create_app(settings, resource_catalog=resource_catalog())
    evidence = []
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            archived = json.loads(Path(os.environ["RECEIVER_ORIGINAL_GROUP"]).read_text())["record"] if original else None
            data = bytes.fromhex(archived["members"][0]["definition"]["file_transfer"]["bytes_hex"]) if original else bytes(range(200))
            upload = await client.post("/file-experiments/inputs?name=receiver-control.bin", content=data)
            for offset in ([0, 4, 15] if real and not original else [0]):
                for version in ((int(os.environ["RECEIVER_TEST_VERSION"]),) if os.environ.get("RECEIVER_TEST_VERSION") else (1, 2, 3)):
                    body = dict(name=f"Receiver v{version} at {offset}s", filename="receiver-control.bin",
                        file_sha256=upload.json()["sha256"], request_key=f"rx-{version}-{offset}",
                        receiver_version=version, channels=[dict(asset_id=i, start_time_s=offset) for i in ids])
                    if original:
                        body = dict(archived["common_snapshot"]["request"], receiver_version=version, request_key=f"original-{version}")
                    started = await client.post("/file-experiments", json=body)
                    assert started.status_code == 201, started.text
                    gid = started.json()["group_id"]
                    for _ in range(2400):
                        result = (await client.get(f"/file-experiments/{gid}")).json()
                        if result["state"] != "Queued" and not result["state"].startswith("Running"): break
                        await asyncio.sleep(.05)
                    assert result["state"] == "Completed", result
                    evidence.append(result)
                    for member in result["members"]:
                        assert member["metrics"]["arrived_frames"] == result["plan"]["packet_count"]
                        downloaded = await client.get(f"/file-experiments/{gid}/members/{member['member']}/download")
                        if member["report"]["status"] == "Verified": assert downloaded.content == data
                        else: assert real and downloaded.status_code == 400
                    if not real:
                        repeat = await client.post(f"/file-experiments/{gid}/rerun", json={"request_key": f"repeat-{version}"})
                        repeated = await terminal(client, repeat.json()["group_id"])
                        assert repeated["request"]["receiver_version"] == version
                        assert repeated["members"][0]["metrics"] == result["members"][0]["metrics"]
    if real:
        output = os.environ.get("RECEIVER_EVIDENCE_OUTPUT")
        if output: Path(output).write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        for r in evidence:
            print(r["request"]["receiver_version"], r["request"]["channels"][0]["start_time_s"],
                  [(m["channel"],m["metrics"]) for m in r["members"]])
