"""Byte pipeline tests: synthetic identity is a control, not sea-trial evidence."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct

import httpx
import pytest

from helpers import resource_catalog
from ns3_factory_backend.api import BackendSettings, create_app
from ns3_factory_backend.file_experiments import receive_file, diagnostic_file
from ns3_factory_backend.file_experiments import official_noise_name, pairing, FileExperiment, plan
from ns3_factory_backend.catalog import CatalogError


def frames(data, chunk=16):
    sha = hashlib.sha256(data).digest()
    count = (len(data) + chunk - 1) // chunk
    result = []
    for i in range(count):
        part = data[i*chunk:(i+1)*chunk]
        result.append(list(struct.pack("<4sIIIQ", b"CFT1", i, count, len(part), len(data))
                           + sha + part + bytes(chunk-len(part))))
    return {"sha256": sha.hex(), "bytes_hex": data.hex(), "chunk_bytes": chunk}, result


def test_receive_never_fills_missing_or_corrupt_data():
    data = bytes(range(47))
    source, sent = frames(data)
    report, received = receive_file(source, sent[::-1] + sent[:1])
    assert received == data and report["status"] == "Verified" and report["duplicate_frames"] == 1
    assert receive_file(source, sent[:2])[1] is None
    altered = [list(x) for x in sent]; altered[0][56] ^= 1
    assert receive_file(source, altered)[0]["status"] == "IntegrityFailed"
    altered = [list(x) for x in sent]; altered[0][4] = 255
    assert receive_file(source, altered)[0]["invalid_frames"] == 1
    altered = [list(x) for x in sent]; altered[-1][-1] = 1
    assert receive_file(source, altered)[1] is None
    assert receive_file(source, [[], [256]])[0]["invalid_frames"] == 2


def test_noise_correspondence_never_guessed_by_asset_id():
    assert official_noise_name("uwa-purple_11.mat") == "purple_noise_1"
    assert official_noise_name("yellow_6.mat") == "yellow_noise_4"
    assert official_noise_name("yellow_4.mat") == "yellow_noise_2"
    assert official_noise_name("blue_20.mat") == "blue_noise"
    assert official_noise_name("brown.mat") is None
    channel = {"source_name": "blue_1.mat", "fc": 13000, "element": 0}
    n = {"manifest": {"asset_id": "blue_noise", "center_frequency_hz": 13000, "elements": [0], "sample_rate_hz": 52000}}
    assert pairing(channel, [n])["asset_ids"] == []
    n["manifest"]["source_name"] = "blue_noise.mat"
    assert pairing(channel, [n])["asset_ids"] == ["blue_noise"]
    n["manifest"]["elements"] = [1]
    assert pairing(channel, [n])["asset_ids"] == []


def test_diagnostic_is_actual_decisions_not_delivery_or_truth_repair():
    source, sent = frames(bytes(range(47)))
    sent[0][56] ^= 128
    sent[0][0] = 0  # Corrupt header does not change simulation-based alignment.
    decisions = [{"frame_index": "0", "crc_ok": False, "bytes": sent[0]},
                 {"frame_index": "2", "crc_ok": True, "bytes": sent[2]}]
    report, data = diagnostic_file(source, decisions)
    assert data[0] == 128 and data[16:32] == bytes(16) and data[32:] == bytes(range(32,47))
    assert report["decided_bytes"] == 31
    assert [r["state"] for r in report["coverage"]] == ["CrcFailed", "NoDecision", "CrcPassed"]
    assert receive_file(source, [sent[2]])[1] is None
    assert diagnostic_file(source, None)[1] is None
    assert diagnostic_file(source, [])[0]["decided_bytes"] == 0
    changed = {**source, "bytes_hex": "ff"*47}
    assert diagnostic_file(changed, decisions)[1] == data
    with pytest.raises(CatalogError): diagnostic_file(source, decisions+decisions[:1])


def test_preflight_limits_and_missing_noise_preserve_file(tmp_path):
    aid = identity_recording(tmp_path)
    data = bytes(range(128))
    sha = hashlib.sha256(data).hexdigest()
    directory = tmp_path/"file-inputs"; directory.mkdir()
    (directory/f"{sha}.bin").write_bytes(data)
    body = dict(name="负测试", filename="x.bin", file_sha256=sha,
                channels=[dict(asset_id=aid)], request_key="negative")
    for patch in (
        {"receiver_version": 3},
        {"channels": [dict(asset_id=aid, start_time_s=99)]},
        {"channels": [dict(asset_id=aid, noise_asset_id="@recommended")]},
        {"bit_rate_bps": 12000},
        {"channels": [dict(asset_id=aid), dict(asset_id=aid)]},
        {"modulation": "Bpsk", "bit_rate_bps": 1000, "chunk_bytes": 2048},
    ):
        with pytest.raises(CatalogError):
            plan(tmp_path, FileExperiment.model_validate(body | patch))
    assert (directory/f"{sha}.bin").read_bytes() == data
    assert not (tmp_path/"run-definitions").exists()


def identity_recording(workspace, aid="identity-control", phase=0):
    directory = workspace / "recorded-channels" / aid / "1"
    directory.mkdir(parents=True)
    import cmath
    z = cmath.exp(1j * phase)
    samples = struct.pack("<" + "d"*400, *([z.real, z.imag, 0., 0.]*100))
    def info(data):
        fnv = 14695981039346656037
        for b in data: fnv = ((fnv ^ b) * 1099511628211) & (2**64-1)
        return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "fnv1a64": f"{fnv:016x}"}
    (directory/"channel.f64le").write_bytes(samples)
    (directory/"phase.f64le").write_bytes(b"")
    m = {"schema": "ns3-factory-recorded-channel-v1", "asset_id": aid, "version": 1,
         "name": aid + " · 合成控制，不是实录", "gain_reference": "Normalized", "geometry": "Unspecified",
         "reference_revision": "dbf373ca7cd07ac4eb1b24a191d76bea18f73560", "fc": 13000.,
         "fs_delay": 10000., "fs_time": 1., "usable_bandwidth_hz": 5000., "duration_s": 99.,
         "snapshots": 100, "delay_taps": 2, "phase_count": 0, "tracking": "None",
         "element": 0, "original_axis_count": 1, "axis_kind": "ReceiverElement",
         "resample_up": 1, "resample_down": 1,
         "source_sha256": hashlib.sha256(b"synthetic-not-a-measurement").hexdigest(),
         "files": {"channel.f64le": info(samples), "phase.f64le": info(b"")}}
    (directory/"manifest.json").write_text(json.dumps(m))
    return aid


async def terminal(client, gid):
    for _ in range(1200):
        r = await client.get(f"/file-experiments/{gid}")
        assert r.status_code == 200, r.text
        if r.json()["state"] not in {"Queued", "RunningC01", "RunningC02"}:
            return r.json()
        await asyncio.sleep(.05)
    raise AssertionError("file run timed out")


@pytest.mark.skipif(not os.environ.get("PLATFORM_SIM_WORKER_PATH"), reason="real Worker required")
@pytest.mark.parametrize("modulation,rate", [("Osdm", 6000), ("Bpsk", 1000), ("Bfsk", 1000)])
def test_real_file_worker_roundtrip_and_restart(tmp_path, modulation, rate):
    async def run():
        workspace = tmp_path/"workspace"
        aid = identity_recording(workspace)
        second = identity_recording(workspace, "identity-second")
        repo = tmp_path/"empty-repo"; repo.mkdir()
        settings = BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
                                   environment_repository_root=repo, authoring_workspace_root=workspace)
        app = create_app(settings, resource_catalog=resource_catalog())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                data = bytes(range(256)) + b"\x00file-tail\xff"
                upload = await c.post("/file-experiments/inputs?name=test.bin", content=data)
                assert upload.status_code == 201, upload.text
                assert (await c.post("/file-experiments/inputs?name=empty", content=b"")).status_code == 400
                body = {"name": "完整字节传输", "filename": "test.bin", "file_sha256": upload.json()["sha256"],
                        "channels": [{"asset_id": aid}, {"asset_id": second}], "chunk_bytes": 128,
                        "modulation": modulation, "bit_rate_bps": rate, "request_key": "first"}
                preview = await c.post("/file-experiments/preview", json=body)
                assert preview.status_code == 200, preview.text
                assert preview.json()["packet_count"] == 3
                started = await c.post("/file-experiments", json=body)
                assert started.status_code == 201, started.text
                gid = started.json()["group_id"]
                assert (await c.post("/file-experiments", json=body)).json()["group_id"] == gid
                result = await terminal(c, gid)
                assert result["state"] == "Completed", result
                for member in result["members"]:
                    assert member["report"]["status"] == "Verified", member
                    assert member["metrics"]["error_bits"] == 0, member
                    content = await c.get(f"/file-experiments/{gid}/members/{member['member']}/download")
                    assert content.content == data
                    diagnostic = await c.get(f"/file-experiments/{gid}/members/{member['member']}/diagnostic")
                    assert diagnostic.json()["decided_bytes"] == len(data), diagnostic.text
                    raw = await c.get(f"/file-experiments/{gid}/members/{member['member']}/diagnostic?output=bytes")
                    assert raw.content == data
                assert (await c.get(f"/file-experiments/{gid}/source")).content == data
                history = await c.get("/file-experiments/history?q=完整&outcome=verified&page_size=1")
                assert history.json()["total"] == 1 and len(history.json()["items"]) == 1, history.text
                assert (await c.get("/file-experiments/history?q=does-not-exist")).json()["total"] == 0
                assert (await c.delete(f"/file-experiments/{gid}")).status_code == 200
                assert (await c.get("/file-experiments/history")).json()["total"] == 0
                assert (await c.get("/file-experiments/history?deleted=true")).json()["total"] == 1
                assert (await c.post(f"/file-experiments/{gid}/restore")).status_code == 200
                again = await c.post(f"/file-experiments/{gid}/rerun", json={"request_key": "repeat"})
                assert again.status_code == 201, again.text
                repeated = await terminal(c, again.json()["group_id"])
                assert [m["report"] for m in repeated["members"]] == [m["report"] for m in result["members"]]
                assert (await c.delete(f"/file-experiments/{repeated['group_id']}")).status_code == 200
        restarted = create_app(settings, resource_catalog=resource_catalog())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted), base_url="http://test") as c:
            saved = await c.get(f"/file-experiments/{gid}")
            assert saved.json()["members"][0]["report"]["status"] == "Verified"
            assert (await c.get(f"/file-experiments/{gid}/members/C01/download")).content == data
            trash = (await c.get("/file-experiments/history?deleted=true")).json()
            assert [r["group_id"] for r in trash["items"]] == [repeated["group_id"]]
            assert (await c.post(f"/file-experiments/{repeated['group_id']}/restore")).status_code == 200
    asyncio.run(run())


@pytest.mark.skipif(not os.environ.get("PLATFORM_RECORDED_TEST_ASSET") or not os.environ.get("PLATFORM_SIM_WORKER_PATH"),
                    reason="real official CIR and Worker required")
@pytest.mark.parametrize("with_noise", [False, True])
def test_official_blue_not_assumed_successful(tmp_path, with_noise):
    if with_noise and not os.environ.get("PLATFORM_RECORDED_TEST_NOISE"):
        pytest.skip("installed official continuous noise required")
    async def run():
        workspace = tmp_path/"workspace"
        source = Path(os.environ["PLATFORM_RECORDED_TEST_ASSET"])
        m = json.loads((source/"manifest.json").read_bytes())
        shutil.copytree(source, workspace/"recorded-channels"/m["asset_id"]/"1")
        noise_id = None
        if with_noise:
            noise_source = Path(os.environ["PLATFORM_RECORDED_TEST_NOISE"])
            nm = json.loads((noise_source/"manifest.json").read_bytes())
            noise_id = nm["asset_id"]
            shutil.copytree(noise_source, workspace/"recorded-noise"/noise_id/"1")
        repo = tmp_path/"empty"; repo.mkdir()
        app = create_app(BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
            environment_repository_root=repo, authoring_workspace_root=workspace), resource_catalog=resource_catalog())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                uploaded = (await c.post("/file-experiments/inputs?name=blue.bin", content=bytes(range(200)))).json()
                body = dict(name="Blue 实录", filename="blue.bin", file_sha256=uploaded["sha256"],
                            channels=[dict(asset_id=m["asset_id"], noise_asset_id=noise_id)], request_key="blue")
                started = await c.post("/file-experiments", json=body)
                assert started.status_code == 201, started.text
                result = await terminal(c, started.json()["group_id"])
                assert result["state"] == "Completed", result
                member = result["members"][0]
                assert member["metrics"]["arrived_frames"] == 2
                for e in member["receptions"]:
                    if e["waveform"]:
                        assert (e["waveform"]["noise_power_relative"] > 0) == with_noise
                downloaded = await c.get(f"/file-experiments/{result['group_id']}/members/C01/download")
                diagnostic = (await c.get(f"/file-experiments/{result['group_id']}/members/C01/diagnostic")).json()
                assert diagnostic["available"]
                states = [v["state"] for v in diagnostic["coverage"]]
                assert states.count("CrcPassed") == member["metrics"]["crc_pass"]
                assert states.count("CrcFailed") == member["metrics"]["crc_fail"]
                raw = await c.get(f"/file-experiments/{result['group_id']}/members/C01/diagnostic?output=bytes")
                assert raw.status_code == 200 and len(raw.content) == 200
                if member["report"]["status"] == "Verified":
                    assert downloaded.content == bytes(range(200))
                else:
                    assert downloaded.status_code == 400
                print(json.dumps(member, ensure_ascii=False))
    asyncio.run(run())


@pytest.mark.skipif(not os.environ.get("PLATFORM_RECORDED_TEST_ASSET") or not os.environ.get("PLATFORM_SIM_WORKER_PATH"),
                    reason="real official CIR and Worker required")
def test_blue_receiver_diagnostic_controls(tmp_path):
    """Ablations are synthetic diagnostics, never installed as official CIRs."""
    async def run():
        source = Path(os.environ["PLATFORM_RECORDED_TEST_ASSET"])
        original = json.loads((source/"manifest.json").read_bytes())
        workspace = tmp_path/"workspace"
        aids = []
        for static, tracking in ((False, True), (True, True), (False, False), (True, False)):
            aid = f"diagnostic-{'frozen' if static else 'varying'}-{'tracking' if tracking else 'untracked'}"
            path = workspace/"recorded-channels"/aid/"1"
            path.mkdir(parents=True)
            m = json.loads(json.dumps(original))
            m.update(asset_id=aid, name=aid+" · 合成消融，非实测", source_name=aid+".synthetic",
                     diagnostic_original_sha256=original["source_sha256"])
            channel = (source/"channel.f64le").read_bytes()
            if static:
                channel = channel[:original["delay_taps"]*16] * original["snapshots"]
            phase = (source/"phase.f64le").read_bytes() if tracking else b""
            if not tracking:
                m.update(phase_count=0, tracking="None", duration_s=(m["snapshots"]-1)/m["fs_time"])
            for name, data in (("channel.f64le",channel),("phase.f64le",phase)):
                (path/name).write_bytes(data)
                fnv = 14695981039346656037
                for b in data: fnv = ((fnv ^ b) * 1099511628211) & (2**64-1)
                m["files"][name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "fnv1a64": f"{fnv:016x}"}
            m["source_sha256"] = hashlib.sha256(channel+phase).hexdigest()
            (path/"manifest.json").write_text(json.dumps(m))
            aids.append(aid)
        repo = tmp_path/"empty"; repo.mkdir()
        app = create_app(BackendSettings(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"]),
            environment_repository_root=repo, authoring_workspace_root=workspace), resource_catalog=resource_catalog())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                uploaded = (await c.post("/file-experiments/inputs?name=diagnostic.bin", content=bytes(range(200)))).json()
                body = dict(name="接收机消融诊断（不是实测性能）", filename="diagnostic.bin", file_sha256=uploaded["sha256"],
                            channels=[dict(asset_id=aid) for aid in aids], request_key="diagnostic")
                started = await c.post("/file-experiments", json=body)
                assert started.status_code == 201, started.text
                gid = started.json()["group_id"]
                for _ in range(2400):
                    result = (await c.get(f"/file-experiments/{gid}")).json()
                    if not result["state"].startswith("Running") and result["state"] != "Queued": break
                    await asyncio.sleep(.05)
                assert result["state"] == "Completed", result
                assert all(m["metrics"]["arrived_frames"] == 2 for m in result["members"])
                output = os.environ.get("FILE_DIAGNOSTIC_OUTPUT")
                if output:
                    Path(output).write_text(json.dumps({"kind": "synthetic_ablation_not_official_measurement",
                        "original_sha256": original["source_sha256"], "result": result}, ensure_ascii=False, indent=2))
                print(json.dumps([(m["channel"],m["metrics"]) for m in result["members"]], ensure_ascii=False))
    asyncio.run(run())
