import asyncio
import json
import os
from pathlib import Path
import subprocess

import httpx
import pytest

from helpers import resource_catalog
from file_experiments_test import identity_recording
from ns3_factory_backend.api import BackendSettings, create_app
from ns3_factory_backend.channel_analysis import AnalysisRequest, ChannelAnalysis
from ns3_factory_backend.catalog import CatalogError


def test_analysis_validation_and_resource_errors(tmp_path):
    for patch in ({"asset_id":"../bad"}, {"duration_s":0}, {"duration_s":121},
                  {"start_time_s":float("nan")}, {"probe":"decode"}, {"unknown":1}):
        with pytest.raises(ValueError): AnalysisRequest(**({"asset_id":"control"} | patch))
    identity_recording(tmp_path)
    service = ChannelAnalysis(tmp_path/"recorded-channels", tmp_path/"absent")
    with pytest.raises(CatalogError, match="超出"):
        asyncio.run(service.analyze(AnalysisRequest(asset_id="identity-control", start_time_s=98, duration_s=2)))
    with pytest.raises(CatalogError, match="尚未部署"):
        asyncio.run(service.analyze(AnalysisRequest(asset_id="identity-control")))
    data = tmp_path/"recorded-channels/identity-control/1/channel.f64le"
    content = bytearray(data.read_bytes()); content[4] ^= 1; data.write_bytes(content)
    with pytest.raises(CatalogError, match="损坏"):
        asyncio.run(service.analyze(AnalysisRequest(asset_id="identity-control")))


def test_analysis_busy_timeout_and_malformed_output(tmp_path, monkeypatch):
    aid = identity_recording(tmp_path)
    tool = tmp_path / "tool"
    tool.touch()
    service = ChannelAnalysis(tmp_path / "recorded-channels", tool)
    async def busy():
        async with service.lock:
            with pytest.raises(CatalogError, match="另一项"):
                await service.analyze(AnalysisRequest(asset_id=aid))
    asyncio.run(busy())
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 45)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(CatalogError, match="超时"):
        asyncio.run(service.analyze(AnalysisRequest(asset_id=aid)))
    assert not service.lock.locked()
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, "{}", ""))
    with pytest.raises(CatalogError, match="未完成"):
        asyncio.run(service.analyze(AnalysisRequest(asset_id=aid)))
    assert not service.lock.locked()


def test_analysis_input_errors_are_not_internal_server_failures(tmp_path):
    async def exercise():
        aid = identity_recording(tmp_path)
        app = create_app(BackendSettings(worker_executable=tmp_path/"no-worker",
            environment_repository_root=tmp_path/"empty", authoring_workspace_root=tmp_path),
            resource_catalog=resource_catalog())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await client.post("/recorded-channels/analyze", json={"asset_id":aid,"start_time_s":98,"duration_s":2})
            assert r.status_code == 400
            assert r.json()["error"]["code"] == "AnalysisCoverage"
            r = await client.post("/recorded-channels/analyze", json={"asset_id":aid})
            assert r.status_code == 503
            assert r.json()["error"]["code"] == "AnalysisUnavailable"
    asyncio.run(exercise())


@pytest.mark.skipif(not os.environ.get("PLATFORM_SIM_WORKER_PATH"), reason="Native analysis adapter required")
def test_native_analysis_without_run_or_file(tmp_path):
    async def exercise():
        aid = identity_recording(tmp_path)
        settings = BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
            environment_repository_root=tmp_path/"empty", authoring_workspace_root=tmp_path)
        app = create_app(settings, resource_catalog=resource_catalog())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for probe in ("None", "Chirp", "Tone"):
                r = await client.post("/recorded-channels/analyze", json={"asset_id":aid,"duration_s":5,"probe":probe})
                assert r.status_code == 200, r.text
                data = r.json()
                assert data["sampled_snapshots"] == 6
                assert data["rms_delay_spread_ms"] == 0
                assert data["has_energy"]
                assert len(data["power_db"]) == len(data["time_s"])
                assert "ber" not in json.dumps(data).lower()
                if probe != "None":
                    assert data["probe"]["sample_rate_hz"] == 52000
                    assert max(v[1] for v in data["probe"]["output_envelope"]) > 0
            assert (await client.get("/runs")).json() == []
            assert not (tmp_path/"file-inputs").exists()
    asyncio.run(exercise())
