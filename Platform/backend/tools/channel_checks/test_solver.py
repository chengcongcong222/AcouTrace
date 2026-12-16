from test_data import ROOT, fixture, wait, demo, mutate, dataset, replace, api
import numpy as np
import pytest, csv, json
from scipy.signal import resample_poly

base = "/channel-identification/jobs"


def go(api, d, **kw):
    return api.post(base, json=dict(dataset_id=d["id"], config=kw))


def solve(api, b, **kw):
    t = wait(api, go(api, dataset(api, b), **kw).json())
    assert t["status"] == "completed", t
    return t, api.get(base + "/" + t["id"] + "/result").json()


def samples(api, t, name):
    return np.frombuffer(
        api.get(base + "/" + t["id"] + "/samples?name=" + name).content, "<c16"
    )


def rows(path):
    return list(csv.DictReader((ROOT.parent / path).open()))


@pytest.mark.parametrize("name", ["bellhop", "green"])
def test_archive(api, name):
    t, q = solve(api, demo(name))
    if name == "green":
        r = next(
            r
            for r in rows("channel-identification-g6/results/green/metrics.csv")
            if r["trial"] == "0" and r["snapshot"] == "18" and r["mode"] == "snapshot"
        )

        def real(n):
            x = resample_poly(np.r_[samples(api, t, n + "0"), 0j], 4, 1)
            return (x * np.exp(2j * np.pi * 6000 * np.arange(len(x)) / 36000)).real

        v = real("RX")
        pred = 20 * np.log10(np.linalg.norm(v - real("prediction")) / np.linalg.norm(v))
        expected = [r[k] for k in ("tap_nmse_db", "band_nmse_db", "prediction_nmse_db")]
    else:
        r = next(
            r
            for r in rows("channel-identification/results/known/metrics.csv")
            if r["seed"] == "20261215"
            and r["method"] == "ridge"
            and r["snr_db"] == "20"
        )
        expected = [r[k] for k in ("h_nmse_db", "inband_nmse_db", "down_nmse_db")]
        pred = q["validation"][0]["prediction_db"]
    actual = [q["reference"]["tap_db"], q["reference"]["band_db"], pred]
    print(
        json.dumps(
            dict(job=t, quality=q, observed=actual, archive=expected),
            ensure_ascii=False,
        )
    )
    np.testing.assert_allclose(actual, np.array(expected, float), atol=0.05, rtol=0)
    np.testing.assert_allclose(
        samples(api, t, "fit"),
        np.convolve(samples(api, t, "trainTX"), samples(api, t, "taps")),
        atol=1e-10,
    )


def test_separation(api):
    b = demo("bellhop")
    t, q = solve(api, b)

    def change(m, f):
        for s in (m["reference_cir"], m["validation_pairs"][0]["pair"]["rx"]):
            replace(s, f, (-np.frombuffer(f[s["file"]["path"]], "<c16")).tobytes())

    u, r = solve(api, mutate(change, b))
    assert (
        t["digest"] != u["digest"]
        and q["method"] == r["method"]
        and q["hashes"]["taps"] == r["hashes"]["taps"]
    )
    assert q["reference"] != r["reference"] and q["validation"] != r["validation"]


def test_absent(api):
    def remove(m, f):
        for s in [
            m["reference_cir"],
            *(m["validation_pairs"][0]["pair"][k] for k in ["tx", "rx"]),
        ]:
            f.pop(s["file"]["path"])
        m.update(reference_cir=None, validation_pairs=[])

    t, q = solve(api, mutate(remove))
    assert q["reference"]["band_db"] is None and q["holdout_state"] == "NotAvailable"
    t, r = solve(api, mutate(lambda m, f: replace(m["reference_cir"], f, bytes(128))))
    assert r["reference"]["tap_db"] is None


def test_jobs(api):
    d = dataset(api)
    for config in [
        dict(taps=9999999),
        dict(rx_stop=3333333),
        dict(alignment="magic"),
        dict(alpha=-0.01),
    ]:
        assert go(api, d, **config).status_code == 422
    for _ in range(2):
        t = wait(api, go(api, d, taps=10).json())
        assert t["status"] == "failed"
    for method in ("ls", "mf", "ridge"):
        t = go(api, d, method=method).json()
        u = go(api, d, method=method).json()
        assert t["id"] == u["id"] and u["cached"]
        assert wait(api, t)["status"] == "completed"
    assert go(api, d, alpha=0.001).json()["id"] != t["id"]
    g = dataset(api, demo("green"))
    t = go(api, g).json()
    api.post(base + "/" + t["id"] + "/cancel")
    assert wait(api, t)["status"] == "cancelled"


def test_nmse_exact_missing_and_threshold():
    from ns3_factory_backend.identification.solver import nmse
    from ns3_factory_backend.identification.assets import qualifies

    x = np.array([1.0 + 0j, 0j])
    exact = nmse("band", x, x.copy())
    assert exact == {"band_db": None, "band_state": "ExactMatch"}
    assert qualifies(exact, "band")
    zero = np.zeros_like(x)
    for y in (x, zero):
        result = nmse("band", zero, y)
        assert result == {"band_db": None, "band_state": "NotAvailable"}
        assert not qualifies(result, "band")
    assert not qualifies({"band_db": None}, "band")
    assert not qualifies(nmse("band", x, zero), "band")
    assert qualifies({"band_db": -20.0}, "band")
    assert not qualifies({"band_db": -19.99}, "band")
    almost = nmse("band", x, x + [0, 1e-15j])
    assert almost["band_state"] == "Finite" and almost["band_db"] == -300.0
    print("exact, unavailable, old null, near-zero and -20 dB threshold", exact, result, almost)
