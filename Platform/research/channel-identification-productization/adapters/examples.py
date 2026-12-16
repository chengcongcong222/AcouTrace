"""Build deterministic standard datasets. Never use the frozen estimates."""

import csv, json, os, sys, hashlib, zipfile
from pathlib import Path
import numpy as np
from scipy.signal import fftconvolve
import h5py

root = Path(__file__).resolve().parents[1]
g6 = root.parent / "channel-identification-g6"
sys.path.insert(0, str(g6 / "scripts"))
from green import P, probe, vhash, static_replay, baseband, sha
from common import real_wave

dest = root.parents[1] / "backend/src/ns3_factory_backend/identification/demos"


def file(path, b):
    return dict(path=path, bytes=len(b), sha256=hashlib.sha256(b).hexdigest())


def make(tag, src, files, context, amp, when, fs, fc, band, pairs, ref, note):
    blobs = {}

    def add(path, x):
        blobs[path] = x.astype("<c16").tobytes()
        return file(path, blobs[path])

    def signal(name, x):
        return dict(
            file=add("waveforms/" + name + ".c128le", x),
            encoding="c128le",
            representation="complex_baseband",
            sample_rate_hz=fs,
            sample_count=len(x),
            center_frequency_hz=fc,
            known_frequency_interval_hz=band,
            unit="dimensionless",
            scale_to_unit=1,
            source_sample_range=[0, len(x)],
        )

    def pair(name, x, y):
        return dict(
            pair_id=name,
            tx=signal(name + "_tx", x),
            rx=signal(name + "_rx", y),
            time_reference=when,
            pairing_evidence=note,
        )

    src.update(
        conversion_revision="acoutrace-iq-1",
        original_files=[
            dict(name=p.name, sha256=sha(p), bytes=p.stat().st_size) for p in files
        ],
        provenance_note=note,
    )
    m = dict(
        schema="acoutrace.channel_dataset/v1",
        name=src["title"],
        source=src,
        source_context=context,
        amplitude_reference=amp,
        training=pair(*pairs[0]),
        validation_pairs=[
            dict(kind="independent_reference_response", pair=pair(*p))
            for p in pairs[1:]
        ],
        reference_cir=dict(
            file=add("reference/cir.c128le", ref),
            encoding="c128le",
            tap_count=len(ref),
            delay_grid_hz=fs,
            center_frequency_hz=fc,
            valid_frequency_interval_hz=band,
            reference_kind="published_cir" if tag == "green" else "known_simulation",
            pairing_evidence=note,
            phase_reference=amp["phase_reference"],
            first_arrival_ns=when["absolute_first_arrival_ns"],
            gain_reference=amp["gain_reference"],
        ),
        notes="切片范围为各转换后序列的半开区间。" + note,
    )
    blobs["manifest.json"] = json.dumps(
        m, ensure_ascii=False, sort_keys=True, indent=2
    ).encode()
    path = dest / (tag + ".channel.zip")
    with zipfile.ZipFile(path, "w") as z:
        for k, v in sorted(blobs.items()):
            z.writestr(zipfile.ZipInfo(k), v, compress_type=zipfile.ZIP_DEFLATED)
    print(tag, sha(path), file("", blobs["manifest.json"])["sha256"])


def bellhop():
    d = root.parent / "channel-identification/results/known"
    run = json.loads((d / "run.json").read_text())

    def load(name):
        return np.loadtxt(d / (name + ".csv"), delimiter=",", skiprows=1).T[1:]

    pairs = []
    for k, v in [
        ("train", dict(tx=run["train_slice"], rx=run["train_rx_slice"])),
        *run["holdouts"].items(),
    ]:
        a, b, c, e = load(k)[:4]
        pairs.append((k, (a + 1j * b)[slice(*v["tx"])], (c + 1j * e)[slice(*v["rx"])]))
    h = load("cir")
    t = str(run["first_arrival_ns"])
    make(
        "bellhop",
        dict(
            kind="bellhop_simulation",
            title="浅水 5 m · BELLHOP",
            uri="git:638ea764/Platform/research/channel-identification/results/known",
            license="AcouTrace project simulation · internal use",
        ),
        [
            d / k
            for k in [
                "run.json",
                "engine.json",
                "25000.arr.gz",
                "25000.env",
                "train.csv",
                "cir.csv",
                "down.csv",
                "bfsk.csv",
            ]
        ]
        + [d.parents[1] / "configs/known.json"],
        dict(
            geometry=dict(
                coordinate_system="local XYZ, up positive",
                tx_xyz_m=[60, 0, -2],
                rx_xyz_m=[0, 0, -2],
                water_depth_m=5,
                environment_identity="4b5c62785eed1508",
            ),
            observation_time=None,
            record_index="20dB-20261215",
            snapshot_index=None,
            channel_temporal_model="static",
            snapshot_rate_hz=None,
        ),
        dict(
            reference_plane="propagation",
            gain_reference="absolute_simulated_pressure_ratio",
            equipment_response="none",
            phase_reference="G2 complex gains include carrier phase",
            noise_convention="20 dB 复高斯噪声仅在训练接收端加入。实验另配独立噪声。",
        ),
        dict(
            clock_relation="synchronized",
            rx_window_origin="first_arrival",
            rx_window_start_relative_to_tx_ns=t,
            absolute_first_arrival_ns=t,
            first_arrival_basis="known_simulation",
            basis_note="G2 25000.arr 的最早路径",
        ),
        8000,
        25000,
        [23000, 27000],
        pairs,
        h[0] + 1j * h[1],
        "G2 同一静态信道，训练种子 20261215。下扫频和 BFSK 独立留出，按 run.json 取有效区间。",
    )


def green():
    p = Path(os.environ["GREEN"])
    assert sha(p) == P["green_sha256"]
    with h5py.File(p) as f:
        v = f["h_hat"][18, 0, :]
        ref = (v["real"] + 1j * v["imag"]) * np.exp(1j * f["phi_hat"][36000, 0])
    row = next(
        r
        for r in csv.DictReader((g6 / "results/green/metrics.csv").open())
        if r["trial"] == "0" and r["snapshot"] == "18" and r["mode"] == "snapshot"
    )
    tx = probe(7200, 4400)
    test = probe(5400, -3600)
    rx = static_replay(tx, ref)
    y = fftconvolve(baseband(test), ref)
    assert (
        vhash(rx) == row["train_rx_sha256"]
        and vhash(real_wave(np.r_[y, 0j])) == row["test_rx_sha256"]
    )
    print("Green passband hashes", row["train_rx_sha256"], row["test_rx_sha256"])
    make(
        "green",
        dict(
            kind="measured_cir_replay",
            title="Green · 记录 0 / 快照 18",
            uri="https://doi.org/10.5281/zenodo.21287414",
            license="Zhengnan Li, Mandar Chitre, Diego Cuji, James Preisig, Andrew Singer, Milica Stojanovic, Paul van Walree. Underwater Acoustic Channel Repository v1.0 (Zenodo, 2026). CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · fixed phase rotation and simulated probes",
        ),
        [
            p,
            g6 / "configs/design.json",
            g6 / "scripts/common.py",
            g6 / "scripts/green.py",
        ],
        dict(
            geometry=None,
            observation_time=None,
            record_index="Green 0",
            snapshot_index=18,
            channel_temporal_model="static",
            snapshot_rate_hz=4.5,
        ),
        dict(
            reference_plane="unknown",
            gain_reference="normalized",
            equipment_response="unknown",
            phase_reference="initial phase phi_hat[36000,0] applied once",
            noise_convention="未叠加噪声，归一化响应",
        ),
        dict(
            clock_relation="relative_only",
            rx_window_origin="capture_origin",
            rx_window_start_relative_to_tx_ns="0",
            absolute_first_arrival_ns=None,
            first_arrival_basis="unknown",
            basis_note="相对记录原点，绝对首达未知",
        ),
        9000,
        6000,
        [4000, 8000],
        [("train", baseband(tx), baseband(rx)[:-1]), ("down", baseband(test), y)],
        ref,
        "Green 实测 CIR 驱动静态回放，源距 270 m，额定带宽 4.5 kHz。G6 36 kHz 训练回放下变频至 9 kHz，去末尾填充。留出为上变频前的完整参考卷积。无 SODAC 配对。",
    )


if __name__ == "__main__":
    bellhop()
    green()
