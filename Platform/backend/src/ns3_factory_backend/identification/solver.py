"""Full linear convolution on declared windows. Only training data enters estimate()."""

from fractions import Fraction
from pathlib import Path
import numpy as np
import scipy
from scipy.linalg import convolution_matrix, qr, solve_triangular
from scipy.signal import fftconvolve, resample_poly
from scipy.sparse.linalg import LinearOperator, lsmr
from .data import encode, read_signal, require, sha, room, LIMITS
from .storage import read, write

VERSION = "full-convolution-1"
REVISION = dict(
    numpy=np.__version__,
    scipy=scipy.__version__,
    solver=sha(Path(__file__).read_bytes()),
    preprocess=sha(Path(__file__).with_name("data.py").read_bytes()),
)


def nmse(metric, x, y):
    """Keep the existing nullable dB value. Exact zero has no finite logarithm."""
    ref = np.linalg.norm(x)
    error = np.linalg.norm(y - x)
    value, state = None, "NotAvailable"
    if ref > 0 and np.isfinite(ref) and np.isfinite(error):
        if np.array_equal(x, y):
            state = "ExactMatch"
        elif error > 0:
            ratio = error / ref
            if np.isfinite(ratio) and ratio > 0:
                value, state = float(20 * np.log10(ratio)), "Finite"
    return {metric + "_db": value, metric + "_state": state}


def options(m, args):
    t = m["training"]
    tx, rx = t["tx"], t["rx"]
    fs = tx["sample_rate_hz"]
    taps = max(
        1,
        round(rx["sample_count"] * fs / rx["sample_rate_hz"]) - tx["sample_count"] + 1,
    )
    c = dict(
        method="ridge",
        alpha=0.005,
        grid=fs,
        taps=taps,
        alignment="declared",
        tx_start=0,
        tx_stop=tx["sample_count"],
        rx_start=0,
        rx_stop=rx["sample_count"],
    )
    require(isinstance(args, dict) and args.keys() <= c.keys(), "不支持的辨识参数")
    c.update(args)
    require(
        c["method"] in ("mf", "ls", "ridge") and c["alignment"] == "declared",
        "仅支持声明对齐的静态估计",
    )
    require(type(c["alpha"]) in (int, float) and 0 < c["alpha"] <= 1, "α 应在 (0,1] 内")
    require(type(c["grid"]) in (int, float) and 1 <= c["grid"] <= 10**7, "无效网格")
    require(
        type(c["taps"]) is int and 1 <= c["taps"] <= LIMITS["taps"],
        "响应长度须在 1–4096 内",
    )
    for k in ["tx", "rx"]:
        a, b = c[k + "_start"], c[k + "_stop"]
        require(
            type(a) is int and type(b) is int and 0 <= a < b <= t[k]["sample_count"],
            "训练区间须为有效半开区间",
        )
    return c


def prepare(folder, pair, c, training=False):
    fs = c["grid"]
    x = []
    log = []
    for role in ("tx", "rx"):
        s = pair[role]
        fc = s["center_frequency_hz"]
        rate = s["sample_rate_hz"]
        band = s["known_frequency_interval_hz"]
        require(fc == pair["tx"]["center_frequency_hz"], "收发载频不相容")
        if band:
            require(
                max(abs(fc - v) for v in band) <= fs / 2, "辨识网格无法容纳工作频带"
            )
        a, b = (
            (c[role + "_start"], c[role + "_stop"])
            if training
            else (0, s["sample_count"])
        )
        q = Fraction(float(fs / rate)).limit_denominator(512)
        require(
            q.numerator <= 512
            and abs(float(q) - fs / rate) < 1e-12
            and (b - a) * q <= LIMITS["samples"],
            "重采样比例或样点超限",
        )
        v = read_signal(folder, s)[a:b] * (s["scale_to_unit"] or 1.0)
        pcm = s["encoding"] == "wav_pcm"
        if pcm:
            require(
                band and fs / 2 < min(fc, rate / 2 - fc),
                "PCM 需声明通带并设置可隔离镜像的低速复基带网格",
            )
            v = 2 * v * np.exp(-2j * np.pi * fc * np.arange(a, b) / rate)
        if q != 1:
            v = resample_poly(v, q.numerator, q.denominator)
        require(np.isfinite(v).all() and np.max(abs(v)) < 1e50, "无效信号尺度")
        x.append(v)
        log.append(
            dict(
                role=role,
                source_sha256=s["file"]["sha256"],
                slice=[a, b],
                iq_sha256=sha(v.astype("<c16").tobytes()),
                downconvert_hz=fc if pcm else None,
                ratio=str(q),
                filter="scipy resample_poly Kaiser 5" if q != 1 else None,
            )
        )
    return *x, log


def estimate(x, y, c, step):
    n = c["taps"]
    require(
        len(y) == len(x) + n - 1, "接收区间须包含完整卷积，长度为发送样点数加抽头数减一"
    )
    energy = float(np.vdot(x, x).real)
    require(energy > 1e-100 and np.vdot(y, y).real > 1e-100, "训练信号能量不足")
    method = c["method"]
    lam = energy * c["alpha"] if method == "ridge" else 0.0
    diag = dict(energy=energy, regularization=lam)
    if method == "mf":
        h = fftconvolve(y, x[::-1].conj(), "valid") / energy
        diag.update(engine="matched")
    elif (len(y) + n) * n <= 1500000 and n <= 512:
        a = convolution_matrix(x, n, mode="full")
        if method == "ridge":
            q, r = qr(np.vstack([a, np.sqrt(lam) * np.eye(n)]), mode="economic")
            h = solve_triangular(r, q[: len(y)].conj().T @ y)
            diag.update(engine="augmented QR")
        else:
            h, _, rank, _ = np.linalg.lstsq(a, y, rcond=None)
            require(rank == n, "LS 数值秩不足，请使用正则化")
            diag.update(engine="SVD", rank=int(rank))
    else:
        require(len(y) <= 131072, "迭代卷积超预算，请缩短训练片段")

        def forward(v):
            step()
            return fftconvolve(x, v)

        a = LinearOperator(
            (len(y), n),
            dtype=complex,
            matvec=forward,
            rmatvec=lambda v: fftconvolve(v, x[::-1].conj(), "valid"),
        )
        h, stop, it, *_ = lsmr(
            a, y, damp=np.sqrt(lam), atol=1e-10, btol=1e-10, maxiter=500
        )
        require(stop in (1, 2), f"LSMR 未收敛，停止码 {stop}")
        diag.update(engine="LSMR", stop=stop, iterations=it)
    require(np.isfinite(h).all() and np.linalg.norm(h) > 0, "估计结果无效")
    return h, diag


def save(folder, name, v):
    b = v.astype("<c16").tobytes()
    (folder / name).write_bytes(b)
    return sha(b)


def calculate(folder, m, c, dst, step):
    room(
        dst,
        sum(
            s["file"]["bytes"]
            for p in [m["training"]] + [v["pair"] for v in m["validation_pairs"]]
            for s in [p["tx"], p["rx"]]
        )
        * 8
        + (16 << 20),
    )
    step("预处理训练波形")
    t = m["training"]
    x, y, log = prepare(folder, t, c, True)
    step("求解完整响应")
    h, diag = estimate(x, y, c, step)
    step("独立评价")
    fs = c["grid"]
    fc = t["tx"]["center_frequency_hz"]
    bands = [s["known_frequency_interval_hz"] for s in (t["tx"], t["rx"])]
    band = [max(b[0] for b in bands), min(b[1] for b in bands)] if all(bands) else None
    if band:
        require(band[0] < band[1], "收发频带无交集")
    nfft = 4500 if fs == 9000 and len(h) <= 4500 else 8192
    f = np.fft.fftfreq(nfft, 1 / fs) + fc
    hashes = {}

    def put(k, v):
        hashes[k] = save(dst, k, v)

    pred = fftconvolve(x, h)
    put("taps", h)
    put("trainTX", x)
    put("trainRX", y)
    put("fit", pred)
    put("residual", y - pred)
    put("frequency", np.fft.fftshift(np.fft.fft(h, nfft)))
    peak = int(abs(fftconvolve(y, x[::-1].conj(), "valid")).argmax())
    resp = m["reference_cir"]
    ref = dict(state="NotAvailable", reason="未提供参考响应", band_db=None, tap_db=None,
               band_state="NotAvailable", tap_state="NotAvailable")
    if resp:
        r = read_signal(folder, resp)
        if not (
            band
            and resp["center_frequency_hz"] == fc
            and resp["delay_grid_hz"] == fs
            and len(r) == len(h)
            and resp["first_arrival_ns"]
            == t["time_reference"]["absolute_first_arrival_ns"]
            and resp["gain_reference"] == m["amplitude_reference"]["gain_reference"]
        ):
            ref.update(reason="参考网格、时延、增益、频带或长度不匹配")
        elif not np.linalg.norm(r):
            ref.update(reason="参考能量为零")
        else:
            a, b = resp["valid_frequency_interval_hz"]
            keep = (f >= max(a, band[0])) & (f <= min(b, band[1]))
            require(keep.any(), "无可比较频率点")
            put("reference", r)
            put("referenceF", np.fft.fftshift(np.fft.fft(r, nfft)))
            ref = dict(
                state="available",
                **nmse("band", np.fft.fft(r, nfft)[keep], np.fft.fft(h, nfft)[keep]),
                **nmse("tap", r, h),
                bins=int(keep.sum()),
                band=[float(f[keep].min()), float(f[keep].max())],
            )
    validation = []
    for i, v in enumerate(m["validation_pairs"]):
        step()
        p = v["pair"]
        summary = dict(
            pair=p["pair_id"], kind=v["kind"], state="NotAvailable",
            prediction_db=None, prediction_state="NotAvailable"
        )
        try:
            require(p["tx"]["center_frequency_hz"] == fc, "留出载频不相容")
            require(
                p["tx"]["file"]["sha256"] != t["tx"]["file"]["sha256"],
                "训练发送文件重复",
            )
            u, z, ops = prepare(folder, p, c)
            predicted = fftconvolve(u, h)
            require(
                len(z) == len(predicted) and np.linalg.norm(z) > 0,
                "留出长度不符或能量为零",
            )
            room(dst, (len(z) * 4) * 16)
            for k, d in [
                ("TX", u),
                ("RX", z),
                ("prediction", predicted),
                ("error", z - predicted),
            ]:
                put(k + str(i), d)
            summary.update(
                state="available",
                **nmse("prediction", z, predicted),
                samples=len(z),
                processing=ops,
            )
        except ValueError as e:
            summary.update(reason=str(e))
        validation.append(summary)
    report = dict(
        version=VERSION,
        revision=REVISION,
        method=c,
        training=log,
        solver=diag,
        correlation_peak=peak,
        **nmse("training", y, pred),
        reference=ref,
        validation=validation,
        holdout_state="available"
        if any(v["state"] == "available" for v in validation)
        else "NotAvailable",
        band=band,
        fc=fc,
        hashes=hashes,
        fft=nfft,
    )
    write(dst / "quality.json", report)
    return sha(encode(report))


def result(db, id):
    t = db.task(id)
    require(t["kind"] == "solve" and t["status"] == "completed", "任务尚无可用结果")
    folder = db.root / "results" / id
    q = read(folder / "quality.json")
    require(sha(encode(q)) == t["result"]["quality_sha256"], "质量报告损坏")
    return t, q, folder


def series(folder, q, name):
    require(name in q["hashes"], "缺少该序列")
    v = (folder / name).read_bytes()
    require(sha(v) == q["hashes"][name], "序列摘要不一致")
    return np.frombuffer(v, dtype="<c16")


def install(router, db):
    @router.post("/channel-identification/jobs", status_code=202)
    def start(body: dict):
        require(
            body.keys() <= {"dataset_id", "name", "config", "force"}, "未知任务字段"
        )
        id = body["dataset_id"]
        folder, m, d = db.dataset(id)
        c = options(m, body.get("config", {}))
        digest = sha(encode([d["manifest_sha256"], c, REVISION]))
        name = body.get("name") or m["name"]
        require(isinstance(name, str) and len(name) <= 120, "请缩短任务名")

        def solve(dst, step):
            h = calculate(folder, m, c, dst, step)

            def commit():
                p = db.root / "results"
                p.mkdir(exist_ok=True)
                dst.rename(p / t["id"])
                return dict(quality_sha256=h)

            return commit

        with db.lock:
            if not body.get("force"):
                for old in db.history():
                    if (
                        old.get("digest") == digest
                        and old["status"] in ("queued", "running", "completed")
                        and old["id"] not in db.cancelled
                    ):
                        if old["status"] == "completed":
                            _, q, p = result(db, old["id"])
                            for k in q["hashes"]:
                                series(p, q, k)
                        return dict(old, cached=True)
            t = db.begin(
                "solve",
                dataset_id=id,
                name=name,
                config=c,
                digest=digest,
                revision=REVISION,
            )
            db.executor.submit(db.run, t["id"], solve)
            return dict(t, cached=False)

    @router.get("/channel-identification/jobs/{id}/result")
    def quality(id: str):
        return result(db, id)[1]

    @router.get("/channel-identification/jobs/{id}/plots")
    def plots(id: str, name: str, limit: int = 8192):
        _, q, p = result(db, id)
        x = series(p, q, name)
        require(16 <= limit <= 16384, "预览点数超限")
        ix = np.linspace(0, len(x) - 1, min(limit, len(x)), dtype=int)
        return dict(index=ix.tolist(), i=x.real[ix].tolist(), q=x.imag[ix].tolist())

    @router.get("/channel-identification/jobs/{id}/samples")
    def samples(id: str, name: str):
        from fastapi.responses import Response

        _, q, p = result(db, id)
        return Response(
            series(p, q, name).tobytes(), media_type="application/octet-stream"
        )
