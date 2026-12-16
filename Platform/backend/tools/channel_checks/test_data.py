import io, os, json, hashlib, zipfile, stat, threading, time, wave
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ns3_factory_backend.identification.routes import install
from ns3_factory_backend.identification.data import HERE, LIMITS

ROOT = (
    Path(__file__).resolve().parents[3]
    / "research"
    / "channel-identification-productization"
)
fixture = next((ROOT / "fixtures").glob("*.zip")).read_bytes()


@pytest.fixture
def api(tmp_path):
    app = FastAPI()
    db = install(
        app,
        tmp_path,
        SimpleNamespace(worker_executable=Path(os.environ["PLATFORM_SIM_WORKER_PATH"])),
    )
    with TestClient(app) as c:
        c.db = db
        yield c
    db.executor.shutdown()


def post(c, b):
    return c.post(
        "/channel-datasets/imports",
        headers={"Content-Type": "application/zip"},
        content=b,
    ).json()


def wait(c, t):
    for _ in range(1200):
        t = c.get("/channel-identification/jobs/" + t["id"]).json()
        if t["status"] not in ("queued", "running"):
            return t
        time.sleep(0.02)
    raise AssertionError(t)


def dataset(c, b=fixture):
    t = wait(c, post(c, b))
    assert t["status"] == "completed", t
    p = "/channel-datasets/" + t["result"]["dataset_id"] + "/1"
    assert c.get(p + "/preview").is_success
    return c.get(p).json()


def demo(name):
    return (HERE / "demos" / (name + ".channel.zip")).read_bytes()


def mutate(change, base=fixture):
    z = zipfile.ZipFile(io.BytesIO(base))
    files = {k: z.read(k) for k in z.namelist()}
    m = json.loads(files.pop("manifest.json"))
    change(m, files)
    files.setdefault("manifest.json", json.dumps(m).encode())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, b in files.items():
            if b is not None:
                z.writestr(k, b)
    return buf.getvalue()


def replace(s, f, b):
    spec = s["file"]
    spec.update(sha256=hashlib.sha256(b).hexdigest(), bytes=len(b))
    f[spec["path"]] = b


@pytest.mark.parametrize("name", ["fixture", "bellhop", "green"])
def test_examples(api, name):
    d = dataset(api, fixture if name == "fixture" else demo(name))
    print(d["source"], d["id"], d["manifest"]["training"]["tx"]["sample_rate_hz"])
    assert "node_id" not in str(d)


def test_pcm(api):
    def pcm(m, f):
        for k, fs in [("tx", 64000), ("rx", 96000)]:
            s = m["training"][k]
            f.pop(s["file"]["path"])
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setparams((1, 3, fs, 0, "NONE", "NONE"))
                w.writeframes(bytes(s["sample_count"] * 3))
            s.update(
                sample_rate_hz=fs,
                encoding="wav_pcm",
                representation="real_passband",
                unit="pcm_full_scale_fraction",
            )
            s["file"]["path"] = "waveforms/" + k + ".wav"
            replace(s, f, buf.getvalue())

    d = dataset(api, mutate(pcm))
    assert d["manifest"]["training"]["rx"]["sample_rate_hz"] == 96000


def symlink(m, f):
    i = zipfile.ZipInfo("README.md")
    i.external_attr = stat.S_IFLNK << 16
    f.pop("README.md")
    f[i] = b"abc"


@pytest.mark.parametrize(
    "change",
    [
        lambda m, f: f.update({"manifest.json": None}),
        lambda m, f: m.update(schema="xx"),
        lambda m, f: f.update({"manifest.json": b"\xff"}),
        lambda m, f: m.pop("training"),
        lambda m, f: f.update({"manifest.json": b'{"x":1,"x":1}'}),
        lambda m, f: m["training"]["rx"].update(sample_count=9),
        lambda m, f: m["training"]["rx"]["file"].update(sha256="0" * 64),
        lambda m, f: m["training"]["rx"].update(sample_rate_hz=float("nan")),
        lambda m, f: m["training"]["rx"].update(
            encoding="wav_pcm", representation="real_passband", sample_rate_hz=96000
        ),
        lambda m, f: m["source"].update(license="unknown"),
        symlink,
        *[
            lambda m, f, name=name: f.update({name: b"foo"})
            for name in (
                "../outside",
                "/tmp/o",
                "waveforms/TRAIN_RX.c128le",
                "waveforms/x.exe",
                "C:\\tmp",
            )
        ],
    ],
)
def test_reject(api, change):
    outside = api.db.root / "outside"
    outside.write_text("protected")
    t = wait(api, post(api, mutate(change)))
    print(t.get("error"))
    assert t["status"] == "failed" and not api.get("/channel-datasets").json()
    assert not list(api.db.staging.iterdir()) and outside.read_text() == "protected"


@pytest.mark.parametrize(
    "k", ["upload", "expanded", "entries", "samples", "file", "manifest"]
)
def test_budgets(api, monkeypatch, k):
    monkeypatch.setitem(LIMITS, k, 1)
    t = post(api, fixture)
    if "id" in t:
        t = wait(api, t)
    assert api.db.history()[0]["status"] == "failed"


def test_cancel_duplicate(api):
    e = threading.Event()
    api.db.executor.submit(e.wait, 2)
    ts = [post(api, fixture) for _ in range(3)]
    api.post("/channel-identification/jobs/" + ts[0]["id"] + "/cancel")
    e.set()
    assert wait(api, ts[0])["status"] == "cancelled"
    a, b = [wait(api, t)["result"] for t in ts[1:]]
    assert b["reused"] and a["dataset_id"] == b["dataset_id"]
    d = dataset(
        api,
        mutate(lambda m, f: m["source"].update(provenance_note="Another format test")),
    )
    assert d["id"] != a["dataset_id"]
    assert (api.db.datasets / d["id"] / "reference/cir.c128le").samefile(
        api.db.datasets / a["dataset_id"] / "reference/cir.c128le"
    )
