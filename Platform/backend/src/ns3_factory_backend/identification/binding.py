"""One physical overlay; no rewriting of waveform settings or planner policy."""

import math, re, time
import numpy as np
from .assets import load, VERIFIED_INPUTS, RULES, PROFILE
from .data import validate, encode, require, sha
from ..catalog import CatalogError
from ..scenario_trajectories import compile_bindings

# MaximumAssetPropagationTail for the verified G6 field. G6 2.113882477 s slot
# minus actual 1.9 s frame. The executor independently scans the loaded field.
FIELD_TAIL = {"4b5c62785eed1508": 213882477}


def report(digest, issues):
    warn = any(i["severity"] == "WARN" for i in issues)
    ok = not any(i["severity"] == "BLOCK" for i in issues)
    out = dict(
        schema="acoutrace.channel_preflight/v1",
        fingerprint=digest,
        rules_revision=RULES,
        capability_profile=PROFILE,
        can_run_without_ack=ok and not warn,
        can_run_after_ack=ok,
        issues=issues,
    )
    validate("preflight", out)
    return out


def issue(code, field, actual, expected, reason, suggestion, severity="BLOCK"):
    return dict(
        code=code,
        field=field,
        actual=actual,
        expected=expected,
        reason=reason[:512],
        suggestion=suggestion,
        severity=severity,
        ack_required=severity == "WARN",
    )


def inspect(db, p, scene, field, links, assets, paired=False):
    b = p["channel_binding"]
    validate("binding", b)
    row, h = load(db, b["asset"])
    m = row["manifest"]
    r = m["response"]
    use = m["usage"]
    issues = []

    def block(code, field, value, need, why, fix, level="BLOCK"):
        issues.append(issue(code, field, value, need, why, fix, level))

    if (
        use["capability"] != "static_propagation"
        or use["profile_id"] != PROFILE
        or use["profile_revision"] != RULES
        or not r["absolute_first_arrival_ns"]
        or m["dataset"]["manifest_sha256"] not in VERIFIED_INPUTS
        or use["max_reuse_duration_ns"] != "60000000000"
    ):
        block(
            "CAPABILITY",
            "asset",
            use["capability"],
            PROFILE,
            "缺少受检的绝对传播参考或有效时窗",
            "选择已批准的静态传播版本",
        )
    if (
        paired
        or "static_channel" in p
        or p.get("capture_bearing_evidence")
        or p.get("detection_task_policy")
        or p.get("mac_algorithm")
        or p.get("bfsk_receiver")
        or p.get("execution_mode") != "PlanningV1"
        or p.get("workload") not in ("CommunicationOnly", "BearingFusion")
    ):
        block(
            "PROFILE",
            "execution_mode",
            p.get("execution_mode"),
            "PlanningV1",
            "仅支持普通规划业务中的一条有向覆盖",
            "关闭对照、旧绑定和独立探测",
        )
    for k, v in [
        ("physical_layer", "Channel2Waveform"),
        ("waveform_modulation", "Bfsk"),
        ("routing_mode", "Direct"),
        ("mac_mode", "AdaptiveTdma"),
    ]:
        if p.get(k) != v:
            block(
                "MODE",
                k,
                p.get(k),
                v,
                "当前协议或物理模式不支持静态覆盖",
                "选择单独模式 B、BFSK、直接发送、自适应 TDMA",
            )
    fc = float(p.get("center_frequency_hz", 25000))
    bw = float(p.get("occupied_bandwidth_hz", 4000))
    require(math.isfinite(fc) and math.isfinite(bw), "频率和带宽必须为有限数")
    grid = int(p["bit_rate_bits_per_second"]) * 100
    band = r["valid_frequency_interval_hz"]
    if grid != 8000 or grid != r["delay_grid_hz"]:
        block(
            "SAMPLE_GRID",
            "bit_rate_bits_per_second",
            grid,
            8000,
            "采样网格不匹配",
            "选择 80 bit/s 的 BFSK",
        )
    if fc != r["center_frequency_hz"]:
        block(
            "FC_MISMATCH",
            "center_frequency_hz",
            fc,
            r["center_frequency_hz"],
            "不能跨载频复用",
            "调整中心频率或改选资源",
        )
    if not 0 < bw or fc - bw / 2 < band[0] or fc + bw / 2 > band[1]:
        block(
            "BAND_OUTSIDE",
            "occupied_bandwidth_hz",
            bw,
            band,
            "工作频带超界",
            "调整波形带宽",
        )
    else:
        block(
            "BAND_WITHIN",
            "occupied_bandwidth_hz",
            bw,
            band,
            "业务频带落在有效范围内",
            "保持当前带宽",
            "INFO",
        )
    src = m["source_context"]["geometry"]
    if not src or field != src["environment_identity"] or field not in FIELD_TAIL:
        block(
            "FIELD",
            "environment_asset_id",
            field,
            src and src["environment_identity"],
            "基础声场与源记录不同",
            "选用配套的 5 m 声场",
        )
    nodes = {str(n["node_id"]): n for n in scene["nodes"]}
    ids = [str(b[k + "_node_id"]) for k in ("sender", "receiver")]
    require(
        ids[0] != ids[1]
        and all(re.fullmatch("0|[1-9][0-9]*", k) and k in nodes for k in ids),
        "请选择不同的现有收发节点",
    )
    geometry = []
    length = int(p["simulation_cycle_count"]) * int(p["planning_cycle_duration_ns"])
    for k, role in zip(ids, ("can_transmit", "can_receive")):
        node = nodes[k]
        if not node.get(role):
            block("ROLE", role, k, True, "端点收发能力未启用", "检查节点能力")
        l = next(a for a in links if str(a["node_id"]) == k)
        tr = next(
            t
            for t in assets[l["asset_id"], l["version"]].tracks
            if t.track_id == l["track_id"]
        )
        xyz = [node["initial_position"][axis + "_meters"] for axis in "xyz"]
        geometry.append(xyz)
        if not tr.points or any([v.x_m, v.y_m, v.z_m] != xyz for v in tr.points):
            block(
                "MOTION",
                role,
                k,
                "固定端点",
                "起点与轨迹不一致或存在移动",
                "绑定固定轨迹",
            )
        if not tr.points or round(tr.points[-1].time_s * 1e9) < length:
            block("TRACK_WINDOW", role, k, length, "轨迹覆盖不足", "延长轨迹")
    if src and geometry != [src["tx_xyz_m"], src["rx_xyz_m"]]:
        replay = b["policy"] == "counterfactual_static"
        block(
            "GEOMETRY_REPLAY" if replay else "GEOMETRY_NATIVE",
            "geometry",
            geometry,
            [src["tx_xyz_m"], src["rx_xyz_m"]],
            "将原响应施加于不同固定位置，保留原时延与增益"
            if replay
            else "位置与原信道不一致",
            "确认模型假设并填写目的" if replay else "恢复原位置或选择受控静态回放",
            "WARN" if replay else "BLOCK",
        )
    if src and (
        math.dist(*geometry) > 300
        or math.dist(*geometry) < 1
        or any(x[2] != -2 for x in geometry)
    ):
        block(
            "DOMAIN",
            "geometry",
            geometry,
            "1–300 m / 2 m 深度",
            "超出基础声场范围",
            "调整固定端点",
        )
    fusion = p["workload"] == "BearingFusion"
    flows = p.get("flows") or []
    used = (
        str(p.get("fusion_receiver_node_id")) == ids[1]
        if fusion
        else any(
            [str(f["source_node_id"]), str(f["destination_node_id"])] == ids
            for f in flows
        )
    )
    if not used:
        block(
            "DIRECTION",
            "flows",
            ids,
            "发送 → 业务接收",
            "未找到该方向的业务",
            "检查目的节点和路由",
        )
    count = (
        sum(1 for k, n in nodes.items() if n["can_transmit"] and k != ids[1])
        if fusion
        else sum(int(f["packets_per_cycle"]) for f in flows)
    )
    tail = int(r["absolute_first_arrival_ns"] or 0) + int(r["full_tail_ns"])
    slot = (
        (1900000000 if fusion else 800000000)
        + max(tail, FIELD_TAIL.get(field, 0))
        + int((p.get("adaptive_tdma") or {}).get("safety_margin_ns", 0))
    )
    if not 0 < length <= int(use["max_reuse_duration_ns"] or 0):
        block(
            "DURATION",
            "simulation_cycle_count",
            length,
            use["max_reuse_duration_ns"],
            "超出静态复用时窗",
            "缩短总时长",
        )
    if slot * count > int(p["planning_cycle_duration_ns"]):
        block(
            "TAIL",
            "planning_cycle_duration_ns",
            p["planning_cycle_duration_ns"],
            slot * count,
            "周期无法覆盖发射、完整传播与保护时间",
            "延长单周期或减少业务",
        )
    filtered = {
        k: v
        for k, v in p.items()
        if k
        not in ("channel_ack", "channel_preflight", "scenario_revision", "scenario_id")
    }
    digest = sha(
        encode(
            [
                RULES,
                PROFILE,
                filtered,
                scene,
                field,
                sorted(a.checksum_sha256 for a in assets.values()),
                paired,
            ]
        )
    )
    return report(digest, issues), dict(
        binding=b,
        geometry=geometry,
        slot_budget_ns=slot,
        manifest_utf8=encode(m).decode(),
        iq=np.frombuffer(h, dtype="<f8").tolist(),
    )


def freeze(db, p, scene, field, links, assets):
    try:
        with db.lock:
            check, frozen = inspect(db, p, scene, field, links, assets)
            require(
                check["can_run_after_ack"],
                "；".join(
                    i["reason"] for i in check["issues"] if i["severity"] == "BLOCK"
                ),
            )
            require(
                p.get("channel_preflight") == check["fingerprint"],
                "请重新核对当前场景的信道配置",
            )
            ack = None
            if not check["can_run_without_ack"]:
                a = p.get("channel_ack") or {}
                require(
                    isinstance(a, dict)
                    and set(a) == {"fingerprint", "accepted_codes", "purpose"}
                    and a["fingerprint"] == check["fingerprint"]
                    and a["accepted_codes"] == ["GEOMETRY_REPLAY"]
                    and isinstance(a["purpose"], str)
                    and 0 < len(a["purpose"].strip()) <= 240,
                    "请确认当前几何差异并填写试验目的",
                )
                ack = dict(**a, accepted_at=time.time())
            return dict(**frozen, preflight=check, ack=ack)
    except (
        ValueError,
        KeyError,
        TypeError,
        StopIteration,
        AttributeError,
        OSError,
        OverflowError,
    ) as exc:
        raise CatalogError("InvalidReference", str(exc) or "信道绑定无效") from exc


def references(db, id, version, snapshots):
    from .assets import checked, identity
    from .storage import read

    root = db.root.parent
    ref = identity(checked(db, id, version)[0])
    runs, drafts, unknown = [], [], 0
    for f in sorted((root / "drafts/experiment").glob("*.json")):
        try:
            entry = read(f)
            if (entry["payload"].get("channel_binding") or {}).get("asset") == ref:
                drafts.append(dict(id=entry["draft_id"], name=entry["name"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unknown += 1
    definitions = {}
    for run in snapshots:
        h = run.authored_definition_sha256
        if not h or not re.fullmatch("[0-9a-f]{64}", h):
            continue
        try:
            if h not in definitions:
                f = root / "run-definitions" / (h + ".json")
                if f.is_symlink() or sha(f.read_bytes()) != h:
                    raise ValueError()
                definitions[h] = (
                    read(f)
                    .get("identified_channel", {})
                    .get("binding", {})
                    .get("asset")
                    == ref
                )
            if definitions[h]:
                runs.append(run.run_id)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unknown += 1
    return dict(runs=runs, drafts=drafts, unverified=unknown)


def attach(app, db, trajectories, environment, catalog):
    @app.get("/channel-assets/{id}/{version}/references")
    async def usage(id: str, version: int):
        from starlette.concurrency import run_in_threadpool
        from fastapi import HTTPException

        try:
            return await run_in_threadpool(
                references, db, id, version, await catalog.list_runs()
            )
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise HTTPException(422, "无法核实信道版本") from exc

    @app.post("/channel-bindings/preflight")
    async def preflight(body: dict):
        from starlette.concurrency import run_in_threadpool

        try:
            s = body["scene"]
            env = await environment(s["environment_asset_id"])
            require(
                int(env.asset_format_version) == int(s.get("environment_version", 1)),
                "环境版本已变更",
            )
            links, a = await run_in_threadpool(
                compile_bindings, s["nodes"], s["trajectory_bindings"], trajectories
            )
            return (
                await run_in_threadpool(
                    inspect,
                    db,
                    body["experiment"],
                    s,
                    env.checksum.value,
                    links,
                    a,
                    body.get("paired", False),
                )
            )[0]
        except (
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            StopIteration,
            OSError,
            OverflowError,
            ArithmeticError,
        ) as exc:
            return report(
                sha(b"invalid"),
                [
                    issue(
                        "INVALID_INPUT",
                        "binding",
                        None,
                        "有效版本及场景",
                        str(exc) or "绑定缺失",
                        "核对环境、轨迹、收发节点和资源版本",
                    )
                ],
            )
