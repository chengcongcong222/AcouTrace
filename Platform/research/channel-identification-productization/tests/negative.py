"""Exercise service enforcement and independently corrupted sealed Worker inputs."""

from lab import C, setup, bind, check, out, home, save
import json, hashlib, gzip, os, subprocess, tempfile, sys
from pathlib import Path

log = []


def note(name, layer, reason):
    log.append(dict(case=name, layer=layer, result=reason))
    save("negative.json", log)


def block(name, scene, p, code=None, **flags):
    v = check(scene, p, **flags)
    assert not v["can_run_after_ack"] and any(
        i["severity"] == "BLOCK" and (not code or i["code"] == code)
        for i in v["issues"]
    ), (name, v)
    note(name, "preflight", v)


def reject(name, p):
    before = len(C.checked(C.api.get("/runs")))
    draft = C.post(
        "/authoring/drafts", kind="experiment", name="负对照 " + name, payload=p
    )
    r = C.api.post("/authoring/experiments/" + draft["draft_id"] + "/runs")
    assert (
        400 <= r.status_code < 500 and len(C.checked(C.api.get("/runs"))) == before
    ), (name, r.text[:300])
    note(name, "submit", r.json())


suffix = "".join(sys.argv[1:])
s, p = setup("negative" + suffix)
p = bind(p)
v = check(s, p)
for k, val, code in [
    ("center_frequency_hz", 6000, "FC_MISMATCH"),
    ("occupied_bandwidth_hz", 4100, "BAND_OUTSIDE"),
    ("bit_rate_bits_per_second", "60", "SAMPLE_GRID"),
    ("simulation_cycle_count", "5", "DURATION"),
    ("planning_cycle_duration_ns", "10000000000", "TAIL"),
    ("waveform_modulation", "Osdm", "MODE"),
    ("physical_layer", "Channel1Abstract", "MODE"),
    ("mac_mode", "FixedTdma", "MODE"),
    ("static_channel", {}, "PROFILE"),
]:
    block(k, s, dict(p, **{k: val}), code)
block("pair", s, p, "PROFILE", paired=True)
for name, override in [
    ("gain", dict(extra_loss_db=-1)),
    ("loss", dict(extra_loss_db=60.1)),
    ("nonfinite", dict(extra_loss_db="NaN")),
    ("self", dict(receiver_node_id="1")),
    ("disabled", dict(sender_node_id="0", receiver_node_id="1")),
    ("unused", dict(receiver_node_id="2")),
    ("duplicate", dict(second={})),
    ("unknown", dict(asset=dict(p["channel_binding"]["asset"], version=999))),
]:
    block(name, s, dict(p, channel_binding=dict(p["channel_binding"], **override)))
green = next(
    a
    for a in C.checked(C.api.get("/channel-assets"))
    if a["manifest"]["usage"]["capability"] == "analysis_only"
)
block("relative-only", s, bind(p, asset=green))
reject("bypass", p)
reject("stale", dict(p, channel_preflight=v["fingerprint"], deterministic_seed="26"))
reject(
    "foreign-band",
    dict(p, channel_preflight=v["fingerprint"], center_frequency_hz=6000),
)
sm, m = setup("motion" + suffix, moving=True)
block("motion", sm, bind(m), "MOTION")
sr, r = setup("warning" + suffix, distance=80)
block("strict", sr, bind(r), "GEOMETRY_NATIVE")
r = bind(r, policy="counterfactual_static")
v = check(sr, r)
assert v["can_run_after_ack"] and not v["can_run_without_ack"]
r["channel_preflight"] = v["fingerprint"]
reject("no-ack", r)
r["channel_ack"] = dict(
    fingerprint=v["fingerprint"],
    accepted_codes=["GEOMETRY_REPLAY"],
    purpose="距离敏感性",
)
reject(
    "change-after-ack",
    dict(r, channel_binding=dict(r["channel_binding"], extra_loss_db=9)),
)
reject("blank", dict(r, channel_ack=dict(r["channel_ack"], purpose=" ")))
ui = json.loads((out / "assembly.json").read_text())["runs"]
for name in (
    "missing",
    "extra",
    "iq",
    "ack",
    "policy",
    "role",
    "direction",
    "field",
    "slot",
    "geometry",
    "time",
    "duration",
    "gain",
    "reference",
    "spectrum",
):
    data = json.loads(
        gzip.decompress((out / "raw" / (ui["controlled"] + ".json.gz")).read_bytes())
    )
    d = data["definition"]
    b = d["identified_channel"]
    cmd = data["history"]["command"]
    if name == "missing":
        del d["identified_channel"]
    if name == "extra":
        d["static_channel"] = {}
    if name == "iq":
        b["iq"][8] += 0.01
    if name == "ack":
        b["ack"] = None
    if name == "policy":
        b["binding"]["policy"] = "native_geometry"
    if name == "role":
        d["nodes"][0]["can_receive"] = False
    if name == "direction":
        b["binding"].update(sender_node_id="10", receiver_node_id="11")
    if name == "field":
        d["environment"]["checksum"] = "0" * 16
    if name == "slot":
        b["slot_budget_ns"] -= 1
    if name == "geometry":
        b["geometry"][0][0] = 76
    if name == "gain":
        b["binding"]["extra_loss_db"] = -1
    if name in ("time", "duration", "reference", "spectrum"):
        m = json.loads(b["manifest_utf8"])
        if name == "time":
            m["response"]["absolute_first_arrival_ns"] = None
        if name == "duration":
            m["usage"]["max_reuse_duration_ns"] = "1"
        if name == "reference":
            m["response"]["gain_reference"] = "normalized"
        if name == "spectrum":
            m["response"]["valid_frequency_interval_hz"] = [5000, 7000]
        b["manifest_utf8"] = json.dumps(
            m, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        b["binding"]["asset"]["manifest_sha256"] = hashlib.sha256(
            b["manifest_utf8"].encode()
        ).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        body = json.dumps(d, separators=(",", ":")).encode()
        digest = hashlib.sha256(body).hexdigest()
        path = Path(tmp) / "run-definitions" / (digest + ".json")
        path.parent.mkdir()
        path.write_bytes(body)
        altered = dict(
            cmd, authored_definition_path=str(path), authored_definition_sha256=digest
        )
        res = subprocess.run(
            [os.environ["PLATFORM_SIM_WORKER_PATH"], home / "env"],
            text=True,
            capture_output=True,
            input=json.dumps(altered) + "\n",
            timeout=10,
        )
        assert res.returncode != 0 and "WorkerFailed" in res.stdout, (
            name,
            res.stdout[:240],
            res.stderr,
        )
        note(name, "Worker", json.loads(res.stdout))
print(len(log), "rejections")
