"""Four comparisons with G6. No write access to its saved matrix."""

from lab import C, setup, bind, check, run, archive, out, save
from common import table, sha
import json, sys


def same(a, b):
    assert a["definition"] == b["definition"]
    assert a["waveform"]["rx_decisions"] == b["waveform"]["rx_decisions"]
    assert [e["trace"] for e in a["history"]["events"]] == [
        e["trace"] for e in b["history"]["events"]
    ]


if __name__ == "__main__":
    ui = {
        k: archive(v)
        for k, v in json.loads((out / "assembly.json").read_text())["runs"].items()
    }
    same(ui["native"], ui["repeat"])
    a, b = [ui[k]["definition"]["identified_channel"] for k in ("native", "controlled")]
    assert a["iq"] == b["iq"] and b["ack"]["purpose"] and not a["ack"]
    assert a["geometry"][0][0] == 60 and b["geometry"][0][0] == 80
    for name in ("reference", "estimate"):
        C.post("/static-channels/ci-5m-60m-" + name + "/1/publish")
    s, p = setup("matrix" + "".join(sys.argv[1:]))
    index = []
    for variant in C.P["variants"]:
        data = p
        if variant == "reference":
            data = C.payload(variant, 612161, 37.61)
        elif variant.startswith("estimate"):
            data = bind(p, loss=26 if variant.endswith("26dB") else 0)
            data["channel_preflight"] = check(s, data)["fingerprint"]
        result = run(data, "浅水固定站位 · 信道复用对照")
        cmd = result["history"]["command"]
        r = cmd["run_id"]
        if variant == "reference":
            rep = archive(C.post("/runs/" + r + "/rerun")["run_id"])
            same(result, rep)
            save(
                "legacy.json",
                {
                    "original": r,
                    "repeat": rep["history"]["command"]["run_id"],
                    "equal_events": len(result["history"]["events"]),
                },
            )
        index.append(
            dict(
                seed=612161,
                noise_psd_db=37.61,
                variant=variant,
                run_id=r,
                definition_sha256=cmd["authored_definition_sha256"],
                bundle_sha256=sha(out / "raw" / (r + ".json.gz")),
            )
        )
    table(out / "index.csv", index)
