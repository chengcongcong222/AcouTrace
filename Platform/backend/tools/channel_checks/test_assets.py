from test_data import fixture, demo, mutate, api
from test_solver import solve
from ns3_factory_backend.identification.assets import identity, load
from ns3_factory_backend import static_channels
from concurrent.futures import ThreadPoolExecutor
import pytest, json

base = "/channel-assets"


def request(api, t, parent=None):
    b = dict(job_id=t["id"], parent=parent)
    c = api.post(base + "/candidates", json=b)
    assert c.is_success, c.text
    r = c.json()
    return dict(
        **b,
        report_sha256=r["report_sha256"],
        capability=r["report"]["usage"]["capability"],
        name="实测用例 · 模拟信道",
    )


def publish(api, b):
    r = api.post(base + "/publish", json=b)
    assert r.is_success, r.text
    print(r.text)
    return r.json()


def test_native(api):
    t, q = solve(api, demo("bellhop"))
    b = request(api, t)
    assert b["capability"] == "static_propagation"
    for change in [
        dict(passed=True),
        dict(report_sha256="0" * 64),
        dict(response={}),
        dict(source_kind="other"),
    ]:
        assert api.post(base + "/publish", json={**b, **change}).status_code == 422
    a = publish(api, b)
    assert a["report"]["native"]["verified_sha256"] == q["hashes"]["taps"]
    u, _ = solve(api, demo("bellhop"), alpha=0.006)
    with ThreadPoolExecutor(2) as pool:
        versions = list(
            pool.map(lambda _: publish(api, request(api, u))["version"], range(2))
        )
    assert sorted(versions) == [2, 3]
    folder = api.db.assets / a["id"] / "1"
    path = base + "/" + a["id"] + "/1"
    assert api.delete(path).status_code == 405
    api.post(path + "/archive")
    assert api.get(path).json()["archived"]
    with pytest.raises(ValueError):
        load(api.db, identity(a))
    for name in ["manifest.json", "taps.c128le", "approval.json"]:
        p = folder / name
        orig = p.read_bytes()
        p.write_bytes(
            orig.replace(b"absolute_simulated_pressure_ratio", b"normalized")
            if name.endswith("json")
            else b"\xff" * len(orig)
        )
        assert api.get(path).status_code == 422
        p.write_bytes(orig)
    for old in static_channels.PINS:
        static_channels.publish(api.db.root / "legacy", old, 1)
    assert len(static_channels.catalog(api.db.root / "legacy")) == 2


def test_grid(api):
    t, _ = solve(api, demo("green"))
    b = request(api, t)
    assert b["capability"] == "analysis_only"
    assert (
        api.post(
            base + "/publish", json=dict(b, capability="static_propagation")
        ).status_code
        == 422
    )
    a = publish(api, b)
    d = publish(api, request(api, t, identity(a)))
    assert d["version"] == 2 and d["report"]["transform"]["band_db"] < -50
    assert load(api.db, identity(a))[0] == a
    assert d["manifest"]["response"]["absolute_first_arrival_ns"] is None


def test_fixture(api):
    for b in (
        fixture,
        mutate(lambda m, f: m["source"].update(kind="bellhop_simulation")),
    ):
        t, _ = solve(api, b)
        assert request(api, t)["capability"] == "analysis_only"


def test_native_tail_length(api):
    """A synthetic weak final tap exercises the native reader only, never publication."""
    import hashlib
    import struct
    import subprocess

    task, _ = solve(api, demo("bellhop"))
    asset = publish(api, request(api, task))
    response = asset["manifest"]["response"]
    payload = (api.db.assets / asset["id"] / "1" / "taps.c128le").read_bytes()
    payload += struct.pack("<dd", 1e-13, -2e-14)
    n = len(payload) // 16
    digest = hashlib.sha256(payload).hexdigest()
    response["taps"].update(tap_count=n, bytes=len(payload), sha256=digest)

    def check():
        return subprocess.run(
            [api.db.worker, "--check-identified-cir"],
            input=json.dumps(dict(response=response, iq=struct.unpack(f"<{2*n}d", payload))) + "\n",
            text=True, capture_output=True, timeout=10,
        )

    assert check().returncode != 0  # The old physical tail is inconsistent.
    response["full_tail_ns"] = str((n - 1) * 125000)
    loaded = check()
    assert loaded.returncode == 0 and digest in loaded.stdout, loaded.stderr
    print("Synthetic adapter readback", n, loaded.stdout)
