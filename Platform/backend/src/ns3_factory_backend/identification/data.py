"""The only input format is a declared, bounded channel_dataset v1 ZIP."""

import hashlib, io, json, os, re, shutil, stat, wave, zipfile
from functools import lru_cache
from pathlib import Path
import numpy as np
from jsonschema import Draft202012Validator

HERE = Path(__file__).parent
LIMITS = dict(
    upload=128 << 20,
    expanded=512 << 20,
    entries=64,
    manifest=256 << 10,
    file=32 << 20,
    samples=2_000_000,
    taps=4096,
    queue=8,
    timeout_s=120,
)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def parse(b):
    def unique(items):
        obj = dict(items)
        require(len(items) == len(obj), "JSON 含重复字段")
        return obj

    x = json.loads(b.decode("utf8"), object_pairs_hook=unique)
    encode(x)
    return x


@lru_cache
def schema(name):
    return Draft202012Validator(
        parse((HERE / "contracts" / (name + ".schema.json")).read_bytes())
    )


def validate(name, obj):
    encode(obj)
    err = next(schema(name).iter_errors(obj), None)
    if err:
        raise ValueError(f"{err.json_path} · {err.message[:220]}")


def room(folder, size):
    require(
        shutil.disk_usage(folder).free >= size + (64 << 20),
        "暂存空间不足，请释放空间后重试",
    )


def pairs(m):
    return [m["training"]] + [v["pair"] for v in m["validation_pairs"]]


def records(m):
    return [p[k] for p in pairs(m) for k in ("tx", "rx")] + (
        [m["reference_cir"]] if m["reference_cir"] else []
    )


def decode(s, b):
    f = s["file"]
    require(
        len(b) == f["bytes"] and sha(b) == f["sha256"],
        f["path"] + " 长度或 SHA-256 校验失败",
    )
    count = s.get("sample_count", s.get("tap_count"))
    require(type(count) is int and 0 < count <= LIMITS["samples"], "样点数超限")
    if s["encoding"] == "c128le":
        require(
            len(b) == count * 16 and f["path"].endswith(".c128le"),
            "IQ 编码或样点数不符",
        )
        x = np.frombuffer(b, dtype="<c16")
        require(np.isfinite(x).all(), "非有限 IQ")
    else:
        require(
            f["path"].endswith(".wav")
            and len(b) >= 44
            and int.from_bytes(b[4:8], "little") == len(b) - 8,
            "WAV 文件头不符",
        )
        with wave.open(io.BytesIO(b), "rb") as w:
            n = w.getsampwidth()
            require(
                w.getnchannels() == 1
                and w.getcomptype() == "NONE"
                and n in (2, 3, 4)
                and w.getframerate() == s["sample_rate_hz"]
                and w.getnframes() == count,
                "仅支持与清单一致的单声道 PCM 16/24/32 位",
            )
            raw = w.readframes(count)
            require(len(raw) == n * count, "PCM 帧不完整")
            if n == 3:
                raw = np.pad(
                    np.frombuffer(raw, "u1").reshape(-1, 3), ((0, 0), (1, 0))
                ).tobytes()
            x = np.frombuffer(raw, "<i2" if n == 2 else "<i4") / (
                2.0 ** (15 if n == 2 else 31)
            )
    return x


def semantics(m):
    validate("dataset", m)
    src = m["source"]
    require(
        src["license"].strip().lower()
        not in ("", "unknown", "none", "n/a", "未知", "无")
        and src["provenance_note"].strip(),
        "请提供来源和使用许可",
    )
    if src["kind"] in ("measured_cir_replay", "public_raw_measurement"):
        require(
            src["uri"] and src["uri"].strip() and m["source_context"]["record_index"],
            "须注明资料出处和记录编号",
        )
    ids = set()
    for p in pairs(m):
        require(
            p["pair_id"] not in ids and p["pairing_evidence"].strip(),
            "配对编号重复或配对依据缺失",
        )
        ids.add(p["pair_id"])
        t = p["time_reference"]
        require(
            (t["absolute_first_arrival_ns"] is None)
            == (t["first_arrival_basis"] == "unknown"),
            "首达与依据矛盾",
        )
        if t["rx_window_origin"] == "first_arrival":
            require(
                t["absolute_first_arrival_ns"]
                == t["rx_window_start_relative_to_tx_ns"],
                "首达时间原点矛盾",
            )
    paths = set()
    for s in records(m):
        path = s["file"]["path"]
        require(
            path not in paths
            and ".." not in path
            and path.startswith("reference/" if "tap_count" in s else "waveforms/"),
            "样点路径重复或目录不正确",
        )
        paths.add(path)
        fs = s.get("sample_rate_hz", s.get("delay_grid_hz"))
        fc = s["center_frequency_hz"]
        band = s.get(
            "known_frequency_interval_hz", s.get("valid_frequency_interval_hz")
        )
        require(1 <= fs <= 10**7 and 0 < fc <= 10**9, "采样率或载频越界")
        if band:
            require(
                band[0] < band[1]
                and (
                    band[1] <= fs / 2
                    if s["encoding"] == "wav_pcm"
                    else max(abs(f - fc) for f in band) <= fs / 2
                ),
                "信号超出采样频带",
            )
        rr = s.get("source_sample_range")
        if rr:
            require(rr[1] - rr[0] == s["sample_count"], "样点切片区间不符")
    return paths


def unpack(archive, folder, step):
    require(archive.stat().st_size <= LIMITS["upload"], "上传超限")
    # Bound the central directory before ZipFile allocates one object per member.
    with archive.open("rb") as raw:
        raw.seek(max(0, archive.stat().st_size - 22))
        end = raw.read()
        require(
            end[:4] == b"PK\x05\x06"
            and int.from_bytes(end[10:12], "little") <= LIMITS["entries"]
            and int.from_bytes(end[12:16], "little") <= 1 << 20,
            "ZIP 文件数超限、注释或目录无效",
        )
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) <= LIMITS["entries"], "ZIP 文件数超限")
        size = sum(i.file_size for i in entries)
        require(size <= LIMITS["expanded"], "解包总量超限")
        room(folder, size)
        names = set()
        for i in entries:
            name = i.orig_filename
            require(
                re.fullmatch(
                    r"(manifest\.json|README\.md|(?:waveforms|reference)/[a-zA-Z0-9_.-]+)",
                    name,
                )
                and ".." not in name
                and i.filename == name
                and name.casefold() not in names,
                "非法或重复 ZIP 路径",
            )
            names.add(name.casefold())
            require(
                stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG)
                and not i.flag_bits & 1
                and i.compress_type in (0, 8),
                "禁止链接、特殊文件、加密或不支持的压缩",
            )
            require(
                i.file_size
                <= (LIMITS["manifest"] if "/" not in name else LIMITS["file"]),
                "单文件超限",
            )
        require("manifest.json" in z.namelist(), "缺少 manifest.json")
        m = parse(z.read("manifest.json"))
        paths = semantics(m)
        require(
            set(z.namelist()) - {"manifest.json", "README.md"} == paths,
            "含未声明文件或缺少样点",
        )
        if "README.md" in z.namelist():
            (folder / "README.md").write_text(z.read("README.md").decode("utf8"))
        actual = 0
        for s in records(m):
            path = s["file"]["path"]
            dest = folder / path
            dest.parent.mkdir(exist_ok=True)
            with z.open(path) as src, dest.open("xb") as out:
                while chunk := src.read(1 << 20):
                    step("校验 " + path)
                    actual += len(chunk)
                    require(
                        actual <= LIMITS["expanded"]
                        and out.tell() + len(chunk) <= LIMITS["file"],
                        "实际解包大小超限",
                    )
                    out.write(chunk)
            try:
                decode(s, dest.read_bytes())
            except Exception as exc:
                raise ValueError(f"{path} · {exc}") from exc
        (folder / "manifest.json").write_bytes(encode(m))
        with archive.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        archive.unlink()
        return m, digest


def read_signal(folder, s):
    return decode(s, (folder / s["file"]["path"]).read_bytes())


def preview(folder, m, index, limit):
    require(0 <= index < len(pairs(m)) and 16 <= limit <= 16384, "预览区间无效")
    result = {}
    for k in ["tx", "rx"]:
        s = pairs(m)[index][k]
        x = read_signal(folder, s)
        fs = s["sample_rate_hz"]
        indices = np.linspace(0, len(x) - 1, min(len(x), limit), dtype=int)
        f = np.fft.fftshift(np.fft.fftfreq(len(x), 1 / fs))
        result[k] = dict(
            index=indices.tolist(),
            i=x.real[indices].tolist(),
            q=x.imag[indices].tolist(),
            hz=f[indices].tolist(),
            spectrum=(abs(np.fft.fftshift(np.fft.fft(x / len(x)))[indices])).tolist(),
        )
    return result
