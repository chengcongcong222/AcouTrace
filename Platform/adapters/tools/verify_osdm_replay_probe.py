"""Compare the actual OSDM probe passband with pinned upstream replay.

Usage: PYTHONPATH=<pinned uwa Python>/src python verify_osdm_replay_probe.py
       <installed channel directory> <probe output directory>
Requires the scientific test environment, never imported by the serving API.
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from uwa_channels import replay

root, probe = map(Path, sys.argv[1:])
manifest = json.loads((root / "manifest.json").read_text())
assert manifest["reference_revision"] == "dbf373ca7cd07ac4eb1b24a191d76bea18f73560"
for filename, info in manifest["files"].items():
    assert hashlib.sha256((root / filename).read_bytes()).hexdigest() == info["sha256"]
h = np.fromfile(root / "channel.f64le", dtype="<c16").reshape(manifest["snapshots"], 1, manifest["delay_taps"])
channel = {"version": np.array([[1.0]]), "h_hat": {"real": h.real, "imag": h.imag},
           "params": {k: np.array([[manifest[k]]]) for k in ("fc", "fs_delay", "fs_time")},
           "f_resamp": np.array([[manifest["resample_up"] / manifest["resample_down"]]])}
if manifest["tracking"] != "None":
    channel[manifest["tracking"]] = np.fromfile(root / "phase.f64le", dtype="<f8").reshape(-1, 1)
signal = np.fromfile(probe / "pass.f64", dtype="<f8")
actual = np.fromfile(probe / "replay.f64", dtype="<f8")
expected = replay(signal, int(np.ceil(4 * manifest["fc"])), [0], channel, start=0).ravel()
assert actual.shape == expected.shape
relative_error = np.linalg.norm(actual - expected) / np.linalg.norm(expected)
assert relative_error < 1e-6, relative_error
print(json.dumps({"asset_id": manifest["asset_id"], "samples": len(actual),
                  "relative_l2": relative_error, "alignment_fitted": False}))
