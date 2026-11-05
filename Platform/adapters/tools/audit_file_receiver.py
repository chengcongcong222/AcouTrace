"""Read-only scientific audit of a frozen file batch and imported MAT resources.

Writes a redacted report, never file bytes or receiver waveforms. Raw source
validation needs the offline numpy/h5py environment, not the serving API.
"""
import argparse
import hashlib
import json
from pathlib import Path


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def audit(archive, channels, raw_dir=None):
    envelope = json.loads(archive.read_bytes())
    record = envelope["record"]
    assert digest(record) == envelope["sha256"], "Archive checksum mismatch"
    request = record["common_snapshot"]["request"]
    results = []
    for member in record["members"]:
        definition = member["definition"]
        assert digest(definition) == member["definition_sha256"]
        data = bytes.fromhex(definition["file_transfer"]["bytes_hex"])
        assert hashlib.sha256(data).hexdigest() == request["file_sha256"]
        result = member["result"]
        receptions = result["file_receptions"]
        decided = [r["waveform"] for r in receptions if r.get("waveform")]
        metrics = result["file_metrics"]
        assert sum(int(r["bit_error_count"]) for r in decided) == metrics["error_bits"]
        assert sum(int(r["payload_bit_count"]) for r in decided) == metrics["compared_bits"]
        assert sum(r["crc_ok"] for r in decided) == metrics["crc_pass"]
        asset = definition["environment"]["asset_id"]
        root = channels / asset / "1"
        m = json.loads((root / "manifest.json").read_bytes())
        for filename, info in m["files"].items():
            with (root / filename).open("rb") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == info["sha256"]
        source_status = "UNKNOWN_RAW_MAT_NOT_AVAILABLE"
        raw = raw_dir / m["source_name"] if raw_dir else None
        if raw and raw.is_file():
            import h5py
            import numpy as np
            with raw.open("rb") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == m["source_sha256"]
            with h5py.File(raw, "r") as f:
                h = f["h_hat"][:, m["element"], :]
                target = np.fromfile(root / "channel.f64le", dtype="<c16").reshape(h.shape)
                assert np.array_equal(target, h["real"] + 1j * h["imag"])
                if m["tracking"] != "None":
                    assert np.array_equal(np.fromfile(root / "phase.f64le", dtype="<f8"),
                                          f[m["tracking"]][:, m["element"]])
                for key in ("fc", "fs_delay", "fs_time"):
                    assert float(f["params"][key][0, 0]) == m[key]
            source_status = "SOURCE_HASH_AND_SELECTED_ELEMENT_EXACT_MATCH"
        config = definition["experiment"]["osdm"]
        fs = definition["experiment"]["bit_rate_bps"] / (2 if config["constellation"] == "Qpsk" else 1)
        results.append({"asset": asset, "run_id": member["run_id"], "state": member["state"],
            "metrics": metrics, "file_report": result["file_report"],
            "reception_rows": len(receptions), "all_observed_noise_zero": bool(decided) and
                all(r["noise_power_relative"] == 0 for r in decided),
            "frozen_receiver_version": config.get("receiver_version", 1),
            "sample_rate_hz": fs, "cp_duration_ms": 1000 * config["cyclic_prefix"] / fs,
            "stored_delay_window_ms": 1000 * m["delay_taps"] / m["fs_delay"],
            "delay_note": "Stored window is not a measurement of significant delay spread",
            "source_validation": source_status,
            "frames": [{"transmission_id": r["transmission_id"], "at_ns": r["at_ns"],
                "disposition": r["disposition"], "waveform": r.get("waveform")} for r in receptions]})
    return {"group_id": record["group_id"], "archive_checksum_verified": True,
            "request": request, "members": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--channels", type=Path, required=True)
    p.add_argument("--raw-dir", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    report = audit(a.archive, a.channels, a.raw_dir)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"group": report["group_id"], "members": len(report["members"]),
                      "output": str(a.output)}, ensure_ascii=False))
