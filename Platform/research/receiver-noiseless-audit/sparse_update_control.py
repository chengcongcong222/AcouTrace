"""Isolate sparse-update regression using static probe output.

The candidate uses received training/decisions only. Source bits are compared
afterward to count errors. This is offline diagnosis, not a deployed receiver.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def compare(directory):
    rx = np.fromfile(directory / "rx.c128", dtype="<c16")
    truth = np.fromfile(directory / "bits.u8", dtype="u1")
    n, cp, stride = 256, 128, 384
    training = np.exp(-1j * np.pi * np.arange(n)**2 / n)
    omega = [np.angle(np.vdot(rx[b*stride+80:b*stride+cp],
                             rx[b*stride+80+n:b*stride+cp+n])) / n for b in range(4)]
    results = []
    for tracking in (False, True):
        phase = np.cumsum(np.interp(np.arange(len(rx)), np.arange(4)*stride+232, omega))
        y = rx * np.exp(-1j*phase) if tracking else rx
        prior = np.fft.fft(y[cp:stride]) / np.fft.fft(training)
        h = np.fft.ifft(prior)
        taps = np.flatnonzero(abs(h[:cp+1]) >= .04 * max(abs(h)))
        taps = np.sort(taps[np.argsort(-abs(h[taps]), kind="stable")[:64]])
        dropped = float((np.linalg.norm(h)**2 - np.linalg.norm(h[taps])**2) / np.linalg.norm(h)**2)
        for preserve in (False, True):
            channel = prior.copy()
            recovered = []
            for b in range(3):
                at = cp + (b+1)*stride
                spectrum = np.fft.fft(y[at:at+n])
                floor = np.mean(abs(prior)**2) * .001
                for it in range(13):
                    z = np.fft.ifft(spectrum * channel.conj() / (abs(channel)**2 + floor))
                    d = np.fft.fft(z.reshape(16,16), axis=0).reshape(-1) / 4
                    if it == 12:
                        recovered.extend(np.column_stack((d.real>=0, d.imag>=0)).flatten())
                        break
                    q = ((d.real>=0)*2.-1 + 1j*((d.imag>=0)*2.-1)) / np.sqrt(2)
                    xd = np.fft.ifft(q.reshape(16,16), axis=0).reshape(-1) * 4
                    X = np.array([np.roll(xd,l) for l in taps]).T
                    weak = h.copy()
                    weak[taps] = 0
                    target = y[at:at+n]
                    if preserve:
                        target = target - np.fft.ifft(np.fft.fft(xd)*np.fft.fft(weak))
                    v = np.linalg.solve(X.conj().T@X + np.eye(len(taps))*.0001*np.linalg.norm(xd)**2,
                                        X.conj().T@target)
                    ht = weak.copy() if preserve else np.zeros(n,complex)
                    ht[taps] = v
                    channel = np.fft.fft(ht)
            results.append({"cp_tracking": tracking, "preserve_weak_estimates": preserve,
                "discarded_estimated_energy_fraction": dropped,
                "bits": len(truth), "errors": int(np.count_nonzero(np.array(recovered[:len(truth)]) != truth))})
    return {"scope": "One frozen synthetic control; NOT real-channel performance", "results": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("probe", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    result = compare(args.probe)
    encoded = json.dumps(result, indent=2)
    print(encoded)
    if args.output:
        args.output.write_text(encoded + "\n")
