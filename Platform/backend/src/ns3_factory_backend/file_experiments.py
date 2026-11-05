"""C file bench: immutable byte inputs, preflight and receive-only reassembly.

No signal processing or simulation clock lives here. The Worker transmits CFT1
frames through the existing waveform/recorded-channel receiver.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import struct
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool

from .catalog import CatalogError
from .recorded_channels import freeze, inspect, list_noise, list_recordings
from .run_groups import canonical, digest
from .wire import StartRunCommand

MAX_FILE_BYTES = 65536
HEADER_BYTES = 56
OSDM = {"block_length": 256, "vector_length": 16, "cyclic_prefix": 128,
        "constellation": "Qpsk", "minimum_sync_correlation": .05, "maximum_sync_search": 256}


def official_noise_name(source):
    """Official correspondence table, not inference from frequency or asset ID.

    https://uwa-channels.github.io/noises/ checked 2026-10-20.
    Names identify the declared model; imported source SHA remains provenance.
    """
    name = Path(source).stem.removeprefix("uwa-")
    if re.fullmatch(r"blue_(?:[1-9]|1[0-9]|20)", name): return "blue_noise"
    if re.fullmatch(r"red_[1-4]", name): return "red_noise"
    if re.fullmatch(r"yellow_[1-6]", name):
        i = int(name.split("_")[-1])
        return f"yellow_noise_{1 if i <= 3 else i-2}"
    if re.fullmatch(r"purple_(?:[1-9]|1[0-5])", name):
        return f"purple_noise_{(int(name.split('_')[-1])-1)%5+1}"
    if re.fullmatch(r"pink_[1-3]", name): return "pink_noise_" + name[-1]
    return {"black": "black_noise", "green": "green_noise"}.get(name)


def pairing(channel, noises):
    expected = official_noise_name(channel.get("source_name", ""))
    candidates = [n["manifest"]["asset_id"] for n in noises if expected and
        Path(n["manifest"].get("source_name", "")).stem.removeprefix("uwa-") == expected and
        n["manifest"]["center_frequency_hz"] == channel["fc"] and
        n["manifest"]["sample_rate_hz"] == math.ceil(4 * channel["fc"]) and
        n["manifest"]["elements"] == [channel["element"]]]
    return {"source": expected, "asset_ids": candidates,
            "message": "按官方模型对应表推荐，仍需检查时长和带宽。" if candidates else
                       "未安装可核实来源的配套噪声实现；不会自动代用。"}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    asset_id: str = Field(min_length=1, max_length=80)
    version: Literal[1] = 1
    start_time_s: float = Field(default=0, ge=0)
    noise_asset_id: str | None = Field(default=None, max_length=80)


class FileExperiment(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = Field(min_length=1, max_length=100)
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    filename: str = Field(min_length=1, max_length=180)
    channels: list[Selection] = Field(min_length=1, max_length=8)
    chunk_bytes: int = Field(default=128, ge=16, le=2048, strict=True)
    modulation: Literal["Osdm", "Bpsk", "Bfsk"] = "Osdm"
    receiver_version: Literal[1, 2, 3, 4] = 1
    bit_rate_bps: int = Field(default=6000, ge=1, le=100000, strict=True)
    relative_amplitude: float = Field(default=1, gt=0, le=100)
    modeled_delay_s: float = Field(default=.1, ge=.001, le=10)
    deterministic_seed: int = Field(default=23, ge=0, le=2**32-1, strict=True)
    request_key: str = Field(min_length=1, max_length=120)

    @field_validator("receiver_version", mode="before")
    @classmethod
    def strict_receiver_version(cls, value):
        if type(value) is not int or value not in (1, 2, 3, 4):
            raise ValueError("接收方法版本无效。")
        return value


def fail(message):
    raise CatalogError("FileExperimentInvalid", message)


def file_bytes(root, identity):
    if not re.fullmatch(r"[0-9a-f]{64}", identity):
        fail("文件标识无效，请重新上传。")
    path = root / "file-inputs" / f"{identity}.bin"
    try:
        if path.is_symlink() or not 1 <= path.stat().st_size <= MAX_FILE_BYTES:
            raise ValueError()
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != identity:
            raise ValueError()
        return data
    except (ValueError, OSError) as error:
        raise CatalogError("FileInputUnavailable", "原始文件缺失或校验失败，请重新上传。") from error


def receive_file(source, delivered):
    """Never use source bytes to fill missing/corrupted receive data."""
    chunk = source["chunk_bytes"]
    size = len(source["bytes_hex"]) // 2
    count = math.ceil(size / chunk)
    identity = source["sha256"]
    parts, invalid, duplicates = {}, 0, 0
    for raw in delivered or []:
        try:
            frame = bytes(raw)
            magic, index, total, valid, length = struct.unpack("<4sIIIQ", frame[:24])
            expected = min(chunk, size - index * chunk)
            if (len(frame) != HEADER_BYTES + chunk or magic != b"CFT1"
                    or not 0 <= index < count or total != count or length != size
                    or valid != expected or frame[24:56].hex() != identity
                    or any(frame[56 + valid:])):
                raise ValueError()
            part = frame[56:56 + valid]
            if index in parts:
                duplicates += 1
                if parts[index] != part:
                    raise ValueError()
            parts[index] = part
        except (ValueError, TypeError, struct.error):
            invalid += 1
    missing = [i for i in range(count) if i not in parts]
    data = b"".join(parts[i] for i in range(count)) if not missing else None
    checksum = hashlib.sha256(data).hexdigest() if data is not None else None
    complete = not missing and invalid == 0 and checksum == identity
    return {"status": "Verified" if complete else "Incomplete" if missing else "IntegrityFailed",
            "expected_frames": count, "accepted_frames": len(parts),
            "missing_frames": missing, "invalid_frames": invalid, "duplicate_frames": duplicates,
            "received_bytes": sum(map(len, parts.values())), "expected_bytes": size,
            "received_sha256": checksum, "expected_sha256": identity}, data if complete else None


def transmission_seconds(chunk, modulation, rate):
    bits = (HEADER_BYTES + chunk + 4) * 8  # existing PHY CRC32
    if modulation == "Osdm":
        if rate % 2:
            fail("当前 OSDM 预设要求偶数比特率。")
        return (math.ceil(bits / 2 / 256) + 1) * (256 + 128) / (rate / 2)
    return bits / rate


def diagnostic_file(source, decisions):
    """Post-run inspection only. Never fill unknown bytes using source content.

    Position is simulation transmission order, not a successfully decoded CFT1
    header. Original bytes are read separately only for side-by-side inspection.
    """
    size, chunk = len(source["bytes_hex"]) // 2, source["chunk_bytes"]
    count = math.ceil(size / chunk)
    if decisions is None:
        return {"available": False, "message": "本次接收程序未记录未通过校验的原始字节，无法补出接收诊断。完整校验通过的文件仍可预览。"}, None
    output, coverage, seen = bytearray(size), [], set()
    for row in decisions:
        index = int(row["frame_index"])
        raw = bytes(row["bytes"])
        if index in seen or not 0 <= index < count or len(raw) != HEADER_BYTES + chunk:
            fail("接收诊断记录损坏，不能生成预览。")
        seen.add(index)
        begin, end = index * chunk, min((index + 1) * chunk, size)
        output[begin:end] = raw[HEADER_BYTES:HEADER_BYTES + end - begin]
        coverage.append({"frame_index": index, "start": begin, "end": end,
                         "state": "CrcPassed" if row["crc_ok"] else "CrcFailed"})
    for index in range(count):
        if index not in seen:
            coverage.append({"frame_index": index, "start": index * chunk,
                             "end": min((index + 1) * chunk, size), "state": "NoDecision"})
    coverage.sort(key=lambda r: r["frame_index"])
    return {"available": True, "bytes": size, "coverage": coverage,
            "decided_bytes": sum(r["end"]-r["start"] for r in coverage if r["state"] != "NoDecision"),
            "position_basis": "SimulationTransmissionOrder",
            "missing_byte_placeholder": 0,
            "notice": "未校验接收诊断，不是成功交付。按仿真发送顺序定位；无判决处用 00 占位，位置以覆盖清单为准。"}, bytes(output)


def frame_envelope(m, chunk, modulation, rate):
    """Integer size/clock calculation mirroring RecordedWaveformChannel::OutputCount.

    This estimates allocation/timing, not channel coefficients or decoded bits.
    """
    seconds = transmission_seconds(chunk, modulation, rate)
    fs = rate // 2 if modulation == "Osdm" else rate * 100
    samples = round(seconds * fs)
    fp = math.ceil(4 * m["fc"])
    ratio = Fraction(m["fs_delay"] / fp).limit_denominator(1_000_000)
    def convert(n, up, down):
        common = math.gcd(up, down)
        if max(up // common, down // common) > 100000:
            fail("当前重采样比例超出计算预算，请调整比特率。")
        count = (n * up + down - 1) // down
        if count > 10000000:
            fail("单帧波形超过当前服务采样预算，请减少每包字节数。")
        return count
    n = convert(samples, fp, fs)
    library = convert(n, ratio.numerator, ratio.denominator) + m["delay_taps"]
    if library * m["delay_taps"] > 100000000:
        fail("单帧 CIR 运算超过当前服务预算，请减少每包字节数。")
    n = convert(library, ratio.denominator, ratio.numerator)
    n = convert(n, m["resample_up"], m["resample_down"])
    received = convert(n, fs, fp)
    if max(samples, received) > 1000000:
        fail("单帧收发波形超过当前服务 100 万采样预算，请减少每包字节数。")
    return max(seconds, received / fs, library / m["fs_delay"])


def prepare_definition(root, body, data, selected, cycle_ns, count, *, verify):
    m = selected["manifest"]
    duration_ns = cycle_ns * count
    selection = next(c for c in body.channels if c.asset_id == m["asset_id"])
    if selection.start_time_s + duration_ns / 1e9 > m["duration_s"]:
        fail(f"{m['name']}：文件需要 {duration_ns/1e9:.3f} s，所选起点之后剩余 "
             f"{max(0, m['duration_s']-selection.start_time_s):.3f} s。请缩小文件或调整分包/速率；不会循环使用录音。")
    noise_id = selection.noise_asset_id
    if noise_id == "@recommended":
        candidates = pairing(m, list_noise(root / "recorded-noise"))["asset_ids"]
        if not candidates:
            fail(f"{m['name']}：未安装可核实来源的配套噪声，请选择不加噪声基线，或先导入配套实现。")
        if len(candidates) != 1:
            fail(f"{m['name']}：有多个配套噪声实现，请明确选择所需的种子和幅度版本。")
        noise_id = candidates[0]
    bandwidth = body.bit_rate_bps / 2 if body.modulation == "Osdm" else body.bit_rate_bps * (2 if body.modulation == "Bfsk" else 1)
    if bandwidth > m["usable_bandwidth_hz"]:
        fail(f"{m['name']}：所选波形的标称带宽 {bandwidth:g} Hz 超出信道带宽。")
    nodes = [{"node_id": i, "can_transmit": i == 0, "can_receive": i == 1,
              "duplex_mode": "HalfDuplex", "x_m": i, "y_m": 0, "z_m": -1} for i in (0, 1)]
    payload = {
        "physical_layer": "Channel3Recorded", "execution_mode": "PlanningV1",
        "workload": "CommunicationOnly", "routing_mode": "Direct", "mac_mode": "AdaptiveTdma",
        "waveform_noise": "None", "source_level_db": 0, "waveform_modulation": body.modulation,
        "center_frequency_hz": m["fc"], "occupied_bandwidth_hz": bandwidth,
        "bit_rate_bits_per_second": body.bit_rate_bps, "osdm": {**OSDM, "receiver_version": body.receiver_version},
        "planning_cycle_duration_ns": cycle_ns, "simulation_cycle_count": count,
        "recorded_channel": {"asset_id": m["asset_id"], "version": 1,
            "start_time_s": selection.start_time_s, "modeled_delay_s": body.modeled_delay_s,
            "relative_amplitude": body.relative_amplitude,
            "noise": {"mode": "ContinuousLibrary", "asset_id": noise_id, "version": 1}
                     if noise_id else {"mode": "None"}},
    }
    scenario = {"environment_source": "Recorded", "environment_asset_id": m["asset_id"],
                "environment_version": 1, "spatial_domain": None}
    # Freeze verifies binary hashes, noise clock, element, bandwidth and duration.
    recorded = freeze(root / "recorded-channels", payload, scenario,
                      [{**n, "node_id": str(n["node_id"])} for n in nodes], {}, verify=verify)
    if recorded["manifest_sha256"] != selected["manifest_sha256"]:
        fail("资源在检查过程中发生变化，请重新选择后检查。")
    tracks = [{"track_id": str(i), "points": [{"time_ns": t, "x_m": i, "y_m": 0, "z_m": -1}
               for t in (0, duration_ns)]} for i in (0, 1)]
    experiment = {
        "name": body.name, "routing_mode": "Direct", "mac_mode": "AdaptiveTdma",
        "adaptive_tdma": {"safety_margin_ns": 100000000},
        "planning_cycle_duration_ns": cycle_ns, "workload": "CommunicationOnly",
        "flows": [{"source_node_id": 0, "destination_node_id": 1, "packets_per_cycle": 1}],
        "fusion_receiver_node_id": None, "bit_rate_bps": body.bit_rate_bps,
        "center_frequency_hz": m["fc"], "occupied_bandwidth_hz": bandwidth, "source_level_db": 0,
        "network_update_interval_cycles": 1, "minimum_bearing_points": 5,
        "maximum_fusion_period_ns": 180000000000, "target_x_m": 0, "target_y_m": 0,
        "maximum_ber": .0001, "deterministic_seed": body.deterministic_seed,
        "physical_layer": "Channel3Recorded", "waveform_modulation": body.modulation,
        "waveform_noise": "None", "waveform_noise_psd_db_re_1upa2_per_hz": 0,
        **({"osdm": {**OSDM, "receiver_version": body.receiver_version}} if body.modulation == "Osdm" else {}),
    }
    sid = "file-scenario-" + body.file_sha256[:16]
    eid = "file-experiment-" + digest(body.model_dump(exclude={"request_key"}))[:16]
    return {"schema": "ns3-factory-authored-run-v6", "execution_mode": "PlanningV1",
        "scenario_id": sid, "scenario_name": "单向链路示意 · 非测量坐标",
        "scenario_source_revision": 1, "experiment_id": eid, "experiment_source_revision": 1,
        "version": 1, "environment": {"asset_id": m["asset_id"], "format_version": 1,
                                    "checksum": selected["manifest_sha256"]},
        "spatial_domain": None, "fusion_center_node_id": None, "nodes": nodes,
        "trajectory_assets": [{"asset_id": "file-layout", "version": 1, "source": "LogicalLayout",
                               "checksum_sha256": digest(tracks), "tracks": tracks}],
        "trajectory_bindings": [{"node_id": i, "asset_id": "file-layout", "version": 1, "track_id": str(i)} for i in (0, 1)],
        "experiment": experiment, "recorded_channel": recorded,
        "file_transfer": {"sha256": body.file_sha256, "bytes_hex": data.hex(), "chunk_bytes": body.chunk_bytes}}


def plan(root, body, *, verify=False):
    if body.receiver_version >= 3 and os.environ.get("PLATFORM_ENABLE_RECEIVER_CANDIDATE") != str(body.receiver_version):
        fail(f"v{body.receiver_version} 尚未通过实录文件接收门槛，仅供离线验证；请使用已有接收方法。")
    if not body.name.strip():
        fail("请填写实验名称。")
    data = file_bytes(root, body.file_sha256)
    if len({c.asset_id for c in body.channels}) != len(body.channels):
        fail("同一批次中请勿重复选择 CIR。")
    count = math.ceil(len(data) / body.chunk_bytes)
    if count > 512:
        fail("分包数超过本服务的 512 包预算，请增大每包字节数或缩小文件。")
    selected = [inspect(root / "recorded-channels", c.asset_id, c.version, verify=verify) for c in body.channels]
    if len({s["manifest"]["fc"] for s in selected}) != 1:
        fail("本批次请使用同一载频的 CIR；不同频段请分别建立实验，避免把载频变化混入信道对照。")
    # Same Tx timing for every member; account for full CIR tail and guard.
    airtime = transmission_seconds(body.chunk_bytes, body.modulation, body.bit_rate_bps)
    occupied = max(frame_envelope(m["manifest"], body.chunk_bytes, body.modulation, body.bit_rate_bps) for m in selected)
    cycle_ns = math.ceil((occupied + body.modeled_delay_s + .2) * 1e9)
    definitions = [prepare_definition(root, body, data, m, cycle_ns, count, verify=verify) for m in selected]
    return definitions, {"file_bytes": len(data), "packet_count": count, "frame_bytes": HEADER_BYTES + body.chunk_bytes,
        "airtime_per_frame_s": airtime, "cycle_s": cycle_ns / 1e9,
        "duration_per_channel_s": count * cycle_ns / 1e9, "channel_count": len(selected),
        "preset": ("osdm-file-v1" if body.receiver_version == 1 else f"osdm-file-rx-v{body.receiver_version}") if body.modulation == "Osdm" else "file-single-carrier-v1",
        "notice": "完整发送一次，不自动重传；接收失败或缺包会如实保留。"}


def command_for(root, definition, count, seed):
    checksum = digest(definition)
    directory = root / "run-definitions"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{checksum}.json"
    encoded = canonical(definition)
    if path.exists():
        if path.read_bytes() != encoded:
            fail("冻结定义校验失败，未覆盖已有文件。")
    else:
        with path.open("xb") as f:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
        path.chmod(0o444)
    return StartRunCommand.model_validate({
        "run_id": "capture-file", "preset": {"scenario_id": definition["scenario_id"],
            "experiment_id": definition["experiment_id"], "definition_version": "1", "acceptance_profile": "Acceptance4Node"},
        "environment": {"asset_id": definition["environment"]["asset_id"], "asset_format_version": "1"},
        "execution": {"simulation_cycle_count": str(count), "deterministic_seed": str(seed),
            "rx_quality_mode": "None", "equivalent_noise_power_db_re_1upa2": 45,
            "physical_layer": "Channel3Recorded", "waveform_modulation": definition["experiment"]["waveform_modulation"],
            "waveform_noise": "None", "waveform_noise_psd_db_re_1upa2_per_hz": 0},
        "authored_definition_path": str(path), "authored_definition_sha256": checksum})


def public_record(record, *, detail=True):
    """No source bytes or full per-frame byte arrays in ordinary page polls."""
    common = record["common_snapshot"]
    members = []
    for m in record["members"]:
        result = m.get("result")
        members.append({"member": m["member"], "run_id": m["run_id"], "state": m["state"],
            "channel": m["definition"]["recorded_channel"]["manifest"]["name"], "failure": m["failure"],
            "report": result.get("file_report") if result else None,
            "metrics": result.get("file_metrics") if result else None,
            "receptions": result.get("file_receptions", []) if result and detail else [],
            "noise": m["definition"]["recorded_channel"]["noise"],
            "start_sample": m["definition"]["recorded_channel"]["start_sample"]})
    return {"group_id": record["group_id"], "state": record["state"], "members": members,
            "created_at": record.get("created_at"), "deleted": record.get("deleted", False),
            "request": common["request"], "plan": common["plan"], "rerun_available": record["rerun_available"],
            "archive_failure": record.get("archive_failure")}


def attach_file_routes(app, root, groups, system_info):
    router = APIRouter(prefix="/file-experiments")

    @router.post("/inputs", status_code=201)
    async def upload(request: Request, name: str):
        if not name.strip() or len(name) > 180 or any(c in name for c in "\r\n\0"):
            fail("请输入有效文件名。")
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > MAX_FILE_BYTES:
                fail("当前服务文件上限为 64 KiB，请先使用小文件测试。")
            data.extend(part)
        if not data:
            fail("不能发送空文件。")
        identity = hashlib.sha256(data).hexdigest()
        directory = root / "file-inputs"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{identity}.bin"
        fd, temporary = tempfile.mkstemp(prefix=".upload-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            try:
                os.link(temporary, path)  # atomically publish without overwriting
            except FileExistsError:
                file_bytes(root, identity)
        finally:
            os.unlink(temporary)
        return {"sha256": identity, "bytes": len(data), "filename": name}

    @router.get("/resources")
    async def resources():
        channels = await run_in_threadpool(list_recordings, root / "recorded-channels")
        noises = await run_in_threadpool(list_noise, root / "recorded-noise")
        return {"channels": channels, "noise": noises,
                "noise_pairing": {c["manifest"]["asset_id"]: pairing(c["manifest"], noises) for c in channels},
                "max_file_bytes": MAX_FILE_BYTES, "max_channels": 8,
                "noise_notice": "噪声需明确选择匹配的统计实现；无对应资源时不自动代用。相对幅度不是绝对声压校准。"}

    @router.post("/preview")
    async def preview(body: FileExperiment):
        _, summary = await run_in_threadpool(plan, root, body)
        return summary

    @router.post("", status_code=201)
    async def create(body: FileExperiment):
        async def prepare():
            definitions, summary = await run_in_threadpool(plan, root, body, verify=True)
            commands = [command_for(root, d, summary["packet_count"], body.deterministic_seed) for d in definitions]
            common = {"family": "CFileTransfer", "request": body.model_dump(exclude={"request_key"}),
                      "plan": summary, "system_identity": system_info.model_dump(mode="json")}
            workload = {"format": "CFT1", "sha256": body.file_sha256, "chunk_bytes": body.chunk_bytes,
                        "packet_count": summary["packet_count"], "file_bytes": summary["file_bytes"]}
            return tuple(lambda rid, c=c: c.model_copy(update={"run_id": rid}, deep=True) for c in commands), common, definitions, workload
        return public_record(await groups.create(body.request_key, body.model_dump(exclude={"request_key"}), prepare))

    @router.get("")
    async def listing():
        return [public_record(await groups.view(k), detail=False) for k, v in reversed(list(groups.store.records.items()))
                if v["common_snapshot"].get("family") == "CFileTransfer" and not v.get("deleted")]

    @router.get("/history")
    async def history(q: str = Query(default="", max_length=180), channel: str = Query(default="", max_length=80),
                      outcome: Literal["all", "verified", "incomplete", "active", "failed"] = "all",
                      deleted: bool = False, page: int = Query(default=1, ge=1),
                      page_size: int = Query(default=15, ge=1, le=50)):
        matched, channel_names = [], {}
        records = sorted(groups.store.records.items(),
                         key=lambda item: (item[1].get("created_at") or "", item[0]), reverse=True)
        for k, v in records:
            if v["common_snapshot"].get("family") != "CFileTransfer" or bool(v.get("deleted")) != deleted:
                continue
            request = v["common_snapshot"]["request"]
            channels = [m["definition"]["recorded_channel"]["manifest"] for m in v["members"]]
            channel_names.update({c["asset_id"]: c["name"] for c in channels})
            if q.casefold() not in (request["name"] + " " + request["filename"]).casefold(): continue
            if channel and channel not in [c["asset_id"] for c in channels]: continue
            states = [m["state"] for m in v["members"]]
            active = any(s in ("Queued", "Running") for s in states)
            verified = all(((m.get("result") or {}).get("file_report") or {}).get("status") == "Verified" for m in v["members"])
            failed = k in groups.archive_errors or any(s in ("Failed", "Interrupted", "Canceled") for s in states)
            if outcome == "verified" and not verified: continue
            if outcome == "incomplete" and (active or verified or failed): continue
            if outcome == "active" and not active: continue
            if outcome == "failed" and not failed: continue
            matched.append(k)
        offset = (page - 1) * page_size
        rows = [public_record(await groups.view(k), detail=False) for k in matched[offset:offset+page_size]]
        return {"items": rows, "total": len(matched), "page": page, "page_size": page_size,
                "channels": [{"id": k, "name": v} for k, v in sorted(channel_names.items())]}

    async def checked(group_id):
        record = await groups.view(group_id)
        if record["common_snapshot"].get("family") != "CFileTransfer":
            fail("不是文件传输实验。")
        return record

    @router.get("/{group_id}")
    async def detail(group_id: str):
        return public_record(await checked(group_id))

    @router.delete("/{group_id}")
    async def delete(group_id: str):
        return await groups.trash_file(group_id, True)

    @router.post("/{group_id}/restore")
    async def restore(group_id: str):
        return await groups.trash_file(group_id, False)

    @router.get("/{group_id}/source")
    async def source(group_id: str):
        record = await checked(group_id)
        frozen = record["members"][0]["definition"]["file_transfer"]
        data = bytes.fromhex(frozen["bytes_hex"])
        if hashlib.sha256(data).hexdigest() != frozen["sha256"]:
            fail("冻结原文件校验失败。")
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="source.bin"',
                                 "X-Content-Type-Options": "nosniff"})

    @router.get("/{group_id}/members/{label}/diagnostic")
    async def diagnostic(group_id: str, label: str, output: Literal["manifest", "bytes", "bundle"] = "manifest"):
        record = await checked(group_id)
        member = next((m for m in record["members"] if m["member"] == label), None)
        if not member or not member["result"]: fail("此项尚无接收结果。")
        manifest, data = diagnostic_file(member["definition"]["file_transfer"],
                                         member["result"].get("file_decisions"))
        if output == "manifest": return manifest
        if data is None: fail(manifest["message"])
        if output == "bundle":
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("unverified-received.bin", data)
                archive.writestr("coverage.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            return Response(stream.getvalue(), media_type="application/zip", headers={
                "Content-Disposition": 'attachment; filename="receive-diagnostic.zip"',
                "X-Content-Type-Options": "nosniff"})
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="unverified-received.bin"',
                                 "X-Content-Type-Options": "nosniff"})

    @router.post("/{group_id}/cancel-pending")
    async def cancel(group_id: str):
        await checked(group_id)
        return public_record(await groups.cancel_pending(group_id))

    @router.post("/{group_id}/retry-archive")
    async def retry(group_id: str):
        await checked(group_id)
        return public_record(await groups.retry_archive(group_id))

    @router.post("/{group_id}/rerun", status_code=201)
    async def rerun(group_id: str, body: dict[str, str]):
        original = await checked(group_id)
        if not original["rerun_available"]:
            fail("请等待运行及归档完成。")
        from .group_repeat import restore_member
        async def prepare(record):
            commands, definitions = [], []
            for member in record["members"]:
                command, _ = restore_member(member, root / "run-definitions")
                definition = member["definition"]
                c = definition["recorded_channel"]
                loaded = inspect(root / "recorded-channels", c["manifest"]["asset_id"], verify=True)
                if loaded["manifest_sha256"] != c["manifest_sha256"]:
                    fail("信道资源已改变，不能按原配置重跑。")
                if c["noise"]["mode"] != "None":
                    from .recorded_channels import inspect_noise
                    noise = c["noise"]
                    n = inspect_noise(root / "recorded-noise", noise["manifest"]["asset_id"], verify=True)
                    if n != {k: noise[k] for k in ("manifest", "manifest_sha256")}:
                        fail("噪声资源已改变，不能按原配置重跑。")
                if hashlib.sha256(bytes.fromhex(definition["file_transfer"]["bytes_hex"])).hexdigest() != record["workload"]["sha256"]:
                    fail("冻结输入校验失败。")
                commands.append(command)
                definitions.append(definition)
            common = record["common_snapshot"]
            common["system_identity"] = system_info.model_dump(mode="json")
            return tuple(lambda rid, c=c: c.model_copy(update={"run_id": rid}, deep=True) for c in commands), common, definitions, record["workload"]
        key = body.get("request_key", "")
        if not 1 <= len(key) <= 120:
            fail("缺少重跑请求标识。")
        return public_record(await groups.rerun(group_id, key, prepare))

    @router.get("/{group_id}/members/{label}/download")
    async def download(group_id: str, label: str):
        record = await checked(group_id)
        member = next((m for m in record["members"] if m["member"] == label), None)
        if not member or not member["result"]:
            fail("此项尚无接收结果。")
        _, data = receive_file(member["definition"]["file_transfer"], member["result"].get("file_frames"))
        if data is None:
            fail("文件未完整通过 SHA-256 校验，不能下载为完整文件。")
        # Attachment/octet-stream even for HTML/executables; never execute uploads.
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="received.bin"',
                                 "X-Content-Type-Options": "nosniff"})

    app.include_router(router)
