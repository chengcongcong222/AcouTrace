"""The authority is the evaluated job and approved source, never an upload flag."""

import math, subprocess, tempfile, uuid
import numpy as np
from scipy.signal import fftconvolve, firwin, resample_poly
from .data import encode, require, sha, validate, room, parse
from .solver import result, series, nmse
from .storage import key, read, write, now

# Canonical G2 evidence manifest, including every input hash and physical reference.
# Source qualification is separate from generated IDs, names and versions.
VERIFIED_INPUTS = {"3a3a7c4bf99b7fcae618c0caf819b140b29162afb0444e1f648683448f435ec8"}
PROFILE = "static-bfsk-8k"
RULES = "stationary-pressure-1"


def identity(d):
    return {k: d[k] for k in ("id", "version", "manifest_sha256")}


def derive(h, pilot):
    require(len(h) <= 3712, "转换长度超限")
    fir = firwin(865, 1 / 9, window=("kaiser", 10))

    def convert(x):
        return resample_poly(x, 8, 9, window=fir)

    raw = np.pad(h, 144)
    mapped = convert(raw) * 9 / 8
    bins = np.arange(-1000, 1001)
    a = np.fft.fft(raw, 4500)[bins]
    b = np.fft.fft(mapped, 4000)[bins]
    require(np.all(abs(a) > 0), "转换频带内存在零响应")
    before = convert(fftconvolve(pilot, raw))
    after = fftconvolve(convert(pilot), mapped)
    require(0 <= len(before) - len(after) <= 1, "转换边界不匹配")
    return mapped, dict(
        revision="fir865-kaiser10-8of9",
        origin_ms=-16,
        padding_each=144,
        gain=9 / 8,
        **nmse("band", a, b),
        phase_max_rad=float(max(abs(np.angle(b / a)))),
        gain_median_db=float(np.median(20 * np.log10(abs(b / a)))),
        **nmse("convolution", before, np.pad(after, (0, len(before) - len(after)))),
    )


def qualifies(row, metric):
    value = row[metric + "_db"]
    state = row.get(metric + "_state")
    if value is None:
        # Ambiguous nulls in legacy results never receive a new qualification.
        return state == "ExactMatch"
    return state in (None, "Finite") and math.isfinite(value) and value <= -20


def candidate(db, job, parent=None):
    t, q, p = result(db, job)
    folder, m, d = db.dataset(t["dataset_id"])
    require(
        t["digest"] == sha(encode([d["manifest_sha256"], q["method"], q["revision"]])),
        "任务摘要不一致",
    )
    from .data import records, read_signal

    for s in records(m):
        read_signal(folder, s)
    h = series(p, q, "taps")
    c = q["method"]
    amp = m["amplitude_reference"]
    context = m["source_context"]
    tm = m["training"]["time_reference"]
    fs = c["grid"]
    band = q["band"]
    require(band and band[1] > band[0], "有效频带未知，可保存辨识结果")
    transform = None
    if parent:
        old, _ = load(db, parent)
        require(
            old["manifest"]["job_id"] == job
            and old["manifest"]["provenance"]["parent_asset"] is None
            and fs == 9000
            and q["validation"]
            and q["validation"][0]["state"] == "available",
            "派生需要同一任务的 9 kHz 原件与独立验证波形",
        )
        h, transform = derive(h, series(p, q, "TX0"))
        fs = 8000
    require(
        np.isfinite(h).all()
        and np.isfinite(np.linalg.norm(h))
        and np.linalg.norm(h) > 0,
        "无效响应",
    )
    data = h.astype("<c16").tobytes()
    known = (
        tm["rx_window_origin"] == "first_arrival"
        and not transform
        and not c["tx_start"]
        and not c["rx_start"]
    )
    first = tm["absolute_first_arrival_ns"] if known else None
    response = dict(
        model="static",
        representation="complex_baseband",
        delay_grid_hz=fs,
        center_frequency_hz=q["fc"],
        valid_frequency_interval_hz=band,
        absolute_first_arrival_ns=first,
        first_arrival_basis=tm["first_arrival_basis"] if first else "unknown",
        full_tail_ns=str(math.ceil((len(h) - 1) * 1e9 / fs)),
        phase_reference=amp["phase_reference"],
        reference_plane=amp["reference_plane"],
        gain_reference=amp["gain_reference"],
        equipment_response=amp["equipment_response"],
        receiver_noise_convention=amp["noise_convention"],
        taps=dict(
            path="taps.c128le",
            encoding="c128le",
            tap_count=len(h),
            bytes=len(data),
            sha256=sha(data),
        ),
    )
    reasons = []
    if d["manifest_sha256"] not in VERIFIED_INPUTS:
        reasons.append("来源未获静态传播标定")
    if not first:
        reasons.append("绝对首达未知")
    if amp["gain_reference"] != "absolute_simulated_pressure_ratio":
        reasons.append("缺少绝对传播声压比")
    if fs != 8000 or transform or context["channel_temporal_model"] != "static":
        reasons.append("仅支持已验证的原生静态网格")
    if d["manifest_sha256"] in VERIFIED_INPUTS and (
        len(h) != m["training"]["rx"]["sample_count"] - m["training"]["tx"]["sample_count"] + 1
        or any(c[k + "_stop"] != m["training"][k]["sample_count"] for k in ("tx", "rx"))
    ):
        reasons.append("受检来源必须保留训练全窗及完整卷积拖尾")
    if not (qualifies(q["reference"], "band") and q["validation"]
            and all(qualifies(v, "prediction") for v in q["validation"])):
        reasons.append("独立预测或带内评价缺失或超出参考范围")
    native = None
    if not reasons:
        b = encode(dict(response=response, iq=h.view("<f8").tolist()))
        check = subprocess.run(
            [db.worker, "--check-identified-cir"],
            input=b + b"\n",
            capture_output=True,
            timeout=10,
        )
        require(check.returncode == 0, "Worker 未通过原生读回，请检查配套版本")
        native = parse(check.stdout)
        require(
            native["verified_sha256"] == sha(data) and native["tap_count"] == len(h),
            "原生样点不一致",
        )
    allowed = not reasons
    usage = dict(
        capability="static_propagation" if allowed else "analysis_only",
        profile_id=PROFILE if allowed else None,
        profile_revision=RULES if allowed else None,
        max_reuse_duration_ns="60000000000" if allowed else None,
        validity_basis="已验证 G6 静态场景的建模上限" if allowed else "无仿真时窗",
    )
    report = dict(
        job_id=job,
        dataset=identity(d),
        response=response,
        usage=usage,
        native=native,
        reasons=reasons,
        transform=transform,
        parent=parent,
        rules=RULES,
        quality_sha256=t["result"]["quality_sha256"],
        correlation_peak=q["correlation_peak"],
        tap_energy=float(np.vdot(h, h).real),
        tail_energy=float(abs(h[-1]) ** 2),
    )
    return report, m, t, q, data


def checked(db, id, version):
    require(type(version) is int and version >= 1, "版本无效")
    p = db.assets / key(id) / str(version)
    raw = (p / "manifest.json").read_bytes()
    require(read(p / "integrity.json")["manifest_sha256"] == sha(raw), "版本内容已变化")
    m = parse(raw)
    validate("asset", m)
    require(
        m["asset_id"] == id and m["version"] == version and m["state"] == "published",
        "版本不符",
    )
    h = (p / "taps.c128le").read_bytes()
    a = read(p / "approval.json")
    require(
        sha(encode(a)) == m["approval"]["report_sha256"]
        and a["response"] == m["response"]
        and a["usage"] == m["usage"]
        and a["dataset"] == m["dataset"]
        and a["job_id"] == m["job_id"]
        and sha(h) == m["response"]["taps"]["sha256"]
        and len(h) == m["response"]["taps"]["bytes"]
        and np.isfinite(np.frombuffer(h, "<c16")).all(),
        "资产完整性验证失败",
    )
    return dict(
        id=id,
        version=version,
        manifest_sha256=sha(raw),
        manifest=m,
        report=a,
        archived=(p / "archived.json").exists(),
    ), h


def load(db, ref):
    row, h = checked(db, ref["id"], ref["version"])
    require(identity(row) == ref and not row["archived"], "版本摘要变化或已归档")
    return row, h


def publish(db, body):
    require(
        body.keys() <= {"job_id", "name", "parent", "report_sha256", "capability"},
        "发布请求包含未授权字段",
    )
    job = body["job_id"]
    report, m, t, q, data = candidate(db, job, body.get("parent"))
    digest = sha(encode(report))
    cap = report["usage"]["capability"]
    require(
        body["report_sha256"] == digest and body["capability"] == cap,
        "请按实际评价报告重新确认资格",
    )
    parent = report["parent"]
    name = body["name"].strip()
    require(0 < len(name) <= 120, "资源名称须为 1 至 120 字")
    id = parent["id"] if parent else "cir-" + sha(encode([t["dataset_id"], name]))[:32]
    with db.lock:
        if parent:
            load(db, parent)
        root = db.assets / id
        root.mkdir(exist_ok=True)
        version = (
            max([0] + [int(p.name) for p in root.iterdir() if p.name.isdigit()]) + 1
        )
        context = {
            k: m["source_context"][k]
            for k in ("geometry", "observation_time", "record_index", "snapshot_index")
        }
        item = dict(
            schema="acoutrace.channel_asset/v1",
            asset_id=id,
            version=version,
            name=name,
            state="published",
            dataset=report["dataset"],
            job_id=job,
            source_kind=m["source"]["kind"],
            source_context=context,
            response=report["response"],
            usage=report["usage"],
            provenance=dict(
                algorithm_revision=q["version"],
                config_sha256=t["digest"],
                quality_report_sha256=report["quality_sha256"],
                transform_revision=report["transform"]["revision"] if parent else None,
                parent_asset=parent,
            ),
            approval=dict(
                report_id="report-" + digest,
                report_sha256=digest,
                approved_capability=cap,
                rules_revision=RULES,
            ),
        )
        validate("asset", item)
        room(root, len(data) + 65536)
        with tempfile.TemporaryDirectory(
            dir=db.staging, prefix="publish-" + uuid.uuid4().hex + "-"
        ) as temp:
            from pathlib import Path

            p = Path(temp)
            write(p / "manifest.json", item)
            write(p / "integrity.json", dict(manifest_sha256=sha(encode(item))))
            write(p / "approval.json", report)
            (p / "taps.c128le").write_bytes(data)
            p.rename(root / str(version))
        return checked(db, id, version)[0]


def install(router, db):
    @router.post("/channel-assets/candidates")
    def evaluate(body: dict):
        require(body.keys() <= {"job_id", "parent"}, "仅接收任务及可选原版本")
        report, *_ = candidate(db, body["job_id"], body.get("parent"))
        return dict(report=report, report_sha256=sha(encode(report)))

    @router.post("/channel-assets/publish")
    def save(body: dict):
        return publish(db, body)

    @router.get("/channel-assets")
    def listing(q: str = "", capability: str = "", offset: int = 0, limit: int = 100):
        require(offset >= 0 and 1 <= limit <= 500, "分页无效")
        entries = []
        for p in sorted(
            db.assets.glob("*/*/manifest.json"),
            key=lambda f: f.stat().st_mtime_ns,
            reverse=True,
        ):
            try:
                d, _ = checked(db, p.parents[1].name, int(p.parent.name))
                if q in d["manifest"]["name"] and (
                    not capability or d["manifest"]["usage"]["capability"] == capability
                ):
                    entries.append(d)
            except (KeyError, ValueError, TypeError, OSError):
                continue
        return entries[offset : offset + limit]

    @router.get("/channel-assets/{id}/{version}")
    def detail(id: str, version: int):
        row, h = checked(db, id, version)
        return dict(**row, iq=np.frombuffer(h, "<f8").tolist())

    @router.post("/channel-assets/{id}/{version}/archive")
    def archive(id: str, version: int):
        with db.lock:
            row, _ = checked(db, id, version)
            if not row["archived"]:
                write(db.assets / id / str(version) / "archived.json", dict(at=now()))
            return dict(row, archived=True)
