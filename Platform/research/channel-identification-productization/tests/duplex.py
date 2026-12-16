"""A direction is never inferred from its opposite. Exercise in-profile 3 kHz."""

from lab import setup, C, bind, check, run, save
import sys

s, p = setup("duplex" + "".join(sys.argv[1:]))
s["nodes"][0]["can_transmit"] = True
s.pop("fusion_center_node_id")
for k in [
    "target_x_m",
    "target_y_m",
    "fusion_receiver_node_id",
    "minimum_bearing_points",
    "maximum_fusion_period_ns",
]:
    p.pop(k)
p.update(
    scenario_id=C.draft("scenario", "双向核查", s),
    workload="CommunicationOnly",
    occupied_bandwidth_hz=3000,
    flows=[
        dict(source_node_id=str(n), destination_node_id=str(1 - n), packets_per_cycle=1)
        for n in (0, 1)
    ],
)
m = bind(p, loss=26)
v = check(s, m)
assert v["can_run_without_ack"], v
m["channel_preflight"] = v["fingerprint"]
base, trial = [run(q, "有向链路核验") for q in (p, m)]


def rows(bundle):
    obs = {}
    for event in bundle["history"]["events"]:
        t = event["trace"]
        if t["kind"] in ["Reception", "SignalArrival", "ChannelOutcome"]:
            d = t["payload"]
            obs.setdefault((d["transmission_id"], d["receiver_node_id"]), []).append(t)
    return obs


a, b = map(rows, [base, trial])
different = [k for k in a if a[k] != b[k]]
assert (
    a.keys() == b.keys()
    and len(a) == 40
    and len(different) == 4
    and all(int(k[1]) == 0 for k in different)
), different
reverse = [k for k in a if int(k[1]) == 1]
assert len(reverse) == 4 and all(a[k] == b[k] for k in reverse)
save(
    "direction.json",
    dict(
        preflight=v,
        runs=[w["history"]["command"]["run_id"] for w in (base, trial)],
        reverse_equal=reverse,
        unchanged=len(a) - len(different),
        different=different,
    ),
)
