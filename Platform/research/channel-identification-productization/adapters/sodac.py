"""Offline only. Supply one paired mono PCM slice per role and its reviewed v1 manifest."""

import sys, wave, zipfile, json, hashlib, io
from pathlib import Path
from ns3_factory_backend.identification.data import parse, semantics, decode, require


def pack(folder, dest):
    m = parse((folder / "pairing.json").read_bytes())
    require(
        m["source"]["kind"] == "public_raw_measurement"
        and m["source"]["original_files"]
        and "10.21227/3aa6-4k33" in m["source"]["uri"],
        "请提供 SODAC 原始文件身份和轮次",
    )
    require(
        not m["reference_cir"] and not m["validation_pairs"],
        "本适配器仅封装已配对训练片段",
    )
    pair = m["training"]
    blobs = {}
    for k in ("tx", "rx"):
        b = (folder / (k + ".wav")).read_bytes()
        s = pair[k]
        with wave.open(io.BytesIO(b), "rb") as w:
            s.update(
                encoding="wav_pcm",
                representation="real_passband",
                sample_count=w.getnframes(),
                sample_rate_hz=w.getframerate(),
            )
        path = "waveforms/" + k + ".wav"
        s["file"] = dict(path=path, bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
        decode(s, b)
        blobs[path] = b
    semantics(m)
    with zipfile.ZipFile(dest, "x") as z:
        z.writestr("manifest.json", json.dumps(m, ensure_ascii=False))
        for k, b in blobs.items():
            z.writestr(k, b)


if __name__ == "__main__":
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
