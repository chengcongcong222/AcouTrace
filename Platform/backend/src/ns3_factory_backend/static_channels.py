"""Publish vetted propagation-only assets and freeze their exact binary64 IQ."""
import hashlib
import json
import math
import struct
import tempfile
from pathlib import Path

from .catalog import CatalogError

SOURCE = Path(__file__).resolve().parents[3] / "research/channel-identification/assets"
FIELD = "4b5c62785eed1508"
PINS = {
    "ci-5m-60m-reference": "61bf2d4edc0fb20c46105b635af04805377c1d40d1bfb99a9d93e0774fcf9187",
    "ci-5m-60m-estimate": "c9b8ffc0492937455b91428014b4820e1cb08fd4c8a02b92fec5d0dc05a51628",
}


def _read(folder, asset):
    try:
        files = {name: (folder / name).read_bytes()
                 for name in ("provenance.json", "external.json", "taps.c128le")}
        if hashlib.sha256(files["provenance.json"]).hexdigest() != PINS[asset]:
            raise ValueError
        meta = json.loads(files["provenance.json"])
        for name, key in (("external.json", "descriptor_sha256"), ("taps.c128le", "samples_sha256")):
            if hashlib.sha256(files[name]).hexdigest() != meta[key]:
                raise ValueError
        return meta, files
    except (OSError, ValueError, KeyError) as exc:
        raise CatalogError("InvalidReference", "静态信道未发布或校验失败，无法用于当前链路。") from exc


def catalog(root):
    entries = []
    for asset in PINS:
        dest = root / asset / "1"
        published = dest.exists()
        try:
            meta, _ = _read(dest if published else SOURCE / asset / "1", asset)
        except CatalogError:
            if not published and not (SOURCE / asset / "1").exists():
                continue
            entries.append(dict(asset_id=asset, version=1, state="Invalid", solver="", tail_ms=0))
        else:
            entries.append(dict(asset_id=asset, version=1, state="Published" if published else "Available",
                                solver=meta["solver"], tail_ms=meta["active_tail_ns"] / 1e6))
    return entries


def publish(root, asset, version):
    if asset not in PINS or version != 1:
        raise CatalogError("InvalidReference", "该信道版本未通过发布验证。")
    dest = root / asset / "1"
    if not dest.exists():
        _, files = _read(SOURCE / asset / "1", asset)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            for name, data in files.items():
                (Path(tmp) / name).write_bytes(data)
            try:
                Path(tmp).rename(dest)
            except OSError:
                if not dest.is_dir():
                    raise
    _read(dest, asset)
    return catalog(root)


def require_mode(payload, paired):
    if (paired or payload.get("physical_layer") != "Channel2Waveform" or
            payload.get("waveform_modulation") != "Bfsk" or payload.get("execution_mode") != "PlanningV1" or
            payload.get("routing_mode") != "Direct" or payload.get("mac_mode") != "AdaptiveTdma" or
            payload.get("capture_bearing_evidence") or payload.get("detection_task_policy")):
        raise CatalogError("InvalidRequest", "静态信道限模式 B 单独运行、BFSK、直接路由与自适应 TDMA。请关闭独立探测或解除绑定。")


def freeze(root, payload, checksum, nodes, bindings, assets):
    selected = payload["static_channel"]
    if (not isinstance(selected, dict) or set(selected) != {"asset_id", "version", "sender", "receiver", "extra_loss_db"}
            or not isinstance(selected["asset_id"], str) or selected["asset_id"] not in PINS
            or any(type(selected[k]) is not int or selected[k] != value
                   for k, value in (("version", 1), ("sender", 1), ("receiver", 0)))):
        raise CatalogError("InvalidReference", "请选择已验证的信道版本和 N1 → N0 链路。")
    loss = selected["extra_loss_db"]
    if type(loss) not in (float, int) or not 0 <= loss <= 60 or not math.isfinite(loss):
        raise CatalogError("InvalidRequest", "附加传播损耗须在 0 至 60 dB 之间。")
    if (checksum != FIELD or int(payload["bit_rate_bits_per_second"]) != 80 or
            float(payload.get("center_frequency_hz", 25000)) != 25000 or
            float(payload.get("occupied_bandwidth_hz", 4000)) != 4000 or
            int(payload["simulation_cycle_count"]) * int(payload["planning_cycle_duration_ns"]) > 60_000_000_000):
        raise CatalogError("InvalidReference", "须使用配套 5 m 声场、80 bit/s、25 kHz 中心频率及 4 kHz 带宽，总时长不超过 60 秒。")
    if payload["workload"] == "BearingFusion":
        used = str(payload.get("fusion_receiver_node_id")) == "0"
    else:
        used = any(str(f["source_node_id"]) == "1" and str(f["destination_node_id"]) == "0"
                   for f in payload.get("flows", []))
    if not used:
        raise CatalogError("InvalidReference", "业务需包含 N1 发往 N0 的数据。")
    asset = selected["asset_id"]
    meta, files = _read(root / asset / "1", asset)
    for index, key, role in ((1, "tx", "can_transmit"), (0, "rx", "can_receive")):
        node = next((n for n in nodes if str(n["node_id"]) == str(index)), None)
        if node is None or not node[role]:
            raise CatalogError("InvalidReference", "需启用 N1 发送和 N0 接收。")
        binding = next(b for b in bindings if str(b["node_id"]) == str(index))
        track = next(t for t in assets[binding["asset_id"], binding["version"]].tracks
                     if t.track_id == binding["track_id"])
        xyz = meta["geometry_m"][key]
        if (xyz != [node["initial_position"][f"{a}_meters"] for a in "xyz"] or
                any([p.x_m, p.y_m, p.z_m] != xyz for p in track.points)):
            raise CatalogError("InvalidReference", "仅支持固定 N1 (60, 0, −2) → N0 (0, 0, −2) m。请检查起点及全部轨迹。")
    return {**selected, "provenance_sha256": PINS[asset], "iq": struct.unpack("<256d", files["taps.c128le"])}
