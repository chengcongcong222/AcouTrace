"""Isolated API and event archive. Never write G6 inputs."""

import sys, os, json
from pathlib import Path

here = Path(__file__).resolve().parents[1]
sys.path.append(str(here.parent / "channel-identification-g6/scripts"))
import client as C

home = Path(os.environ["G6_HOME"])
assert (home / "env/ci-g6-5m-25k/manifest.txt").is_file()
C.LOCAL = home
out = Path(os.environ.get("SHOTS", str(home / "checks")))
out.mkdir(parents=True, exist_ok=True)


def save(name, d):
    (out / name).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")


def setup(label, tx=1, rx=0, distance=60, moving=False):
    a = "station-" + label
    points = ["track_id,time_s,x_m,y_m,z_m"]
    nodes = []
    links = []
    for n, (x, y, z) in enumerate(C.P["node_xyz_m"]):
        i = rx if n == 0 else tx if n == 1 else n
        if n == 1:
            x = distance
        for t in (0, 60):
            points.append(f"N{i},{t},{x + int(moving and t and n == 1)},{y},{z}")
        nodes.append(
            dict(
                node_id=str(i),
                can_transmit=n != 0,
                can_receive=True,
                duplex_mode="HalfDuplex",
                initial_position=dict(x_meters=x, y_meters=y, z_meters=z),
            )
        )
        links.append(dict(node_id=str(i), asset_id=a, version=1, track_id=f"N{i}"))
    C.post(
        "/authoring/trajectories/import-csv",
        asset_id=a,
        version=1,
        name="固定站位 " + label,
        content="\n".join(points) + "\n",
    )
    s = dict(
        environment_asset_id="ci-g6-5m-25k",
        environment_version=1,
        nodes=nodes,
        trajectory_bindings=links,
        fusion_center_node_id=str(rx),
    )
    id = C.draft("scenario", "浅水六节点 · " + label, s)
    (home / "scene").write_text(id)
    p = C.payload("geometry", 612161, 37.61)
    p["fusion_receiver_node_id"] = str(rx)
    return s, p


def bind(p, tx=1, rx=0, asset=None, loss=0, policy="native_geometry"):
    a = asset or next(
        a
        for a in C.checked(C.api.get("/channel-assets"))
        if a["manifest"]["usage"]["capability"] == "static_propagation"
        and not a["archived"]
    )
    return dict(
        p,
        channel_binding=dict(
            schema="acoutrace.channel_binding/v1",
            asset={k: a[k] for k in ("id", "version", "manifest_sha256")},
            sender_node_id=str(tx),
            receiver_node_id=str(rx),
            policy=policy,
            extra_loss_db=loss,
        ),
    )


def check(s, p, **kw):
    return C.post("/channel-bindings/preflight", scene=s, experiment=p, **kw)


def run(p, name):
    id = C.draft("experiment", name, p)
    r = C.post("/authoring/experiments/" + id + "/runs")["run_id"]
    return archive(r)


def archive(r):
    state = C.wait(r)
    print(r, state["lifecycle"], state.get("failure"), flush=True)
    if state["lifecycle"] != "Completed":
        save("failed-" + r + ".json", state)
        raise ValueError(state["failure"])
    return C.archive(r, out / "raw")


if __name__ == "__main__":
    s, p = setup("smoke")
    p = bind(p)
    v = check(s, p)
    print(v)
    p["channel_preflight"] = v["fingerprint"]
    run(p, "装配检验")
