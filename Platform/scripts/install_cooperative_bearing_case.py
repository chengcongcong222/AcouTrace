#!/usr/bin/env python3
"""Install one auditable authored case through existing main-service APIs.

Additive and resumable: never overwrites user drafts, trajectories or environments.
No simulator, fake results or fallback acoustic paths are implemented here.
"""
import argparse
import csv
import hashlib
import json
import time
import urllib.request
from pathlib import Path

CASE_ID = "cooperative-bearing-5m-v2"
NAME = "浅水五移动节点协同通信与方位融合"
PLATFORM = Path(__file__).resolve().parents[1]


def inputs():
    source = PLATFORM / "environment/assets/reference_shallow_water_v1/source/ssp.csv"
    with source.open() as handle:
        ssp = [{"depth_meters": float(r["depth_m"]), "speed_meters_per_second": float(r["sound_speed_mps"])}
               for r in csv.DictReader(handle) if float(r["depth_m"]) <= 5]
    environment = {
        "center_frequency_hz": 25000, "sound_speed_profile": ssp,
        "bathymetry": [{"range_meters": 0, "depth_meters": 5}, {"range_meters": 300, "depth_meters": 5}],
        "bottom": {"sound_speed_meters_per_second": 1600, "density_grams_per_cubic_centimeter": 1.5,
                   "attenuation_db_per_wavelength": 0.8},
        "bellhop": {"beam_count": 4001, "range_sample_count": 301, "output": "Arrivals",
                    "source_depths_meters": [1, 1.5, 2, 2.5, 3, 3.5, 4],
                    "receiver_depths_meters": [1, 1.5, 2, 2.5, 3, 3.5, 4],
                    "minimum_launch_angle_degrees": -80, "maximum_launch_angle_degrees": 80},
        "sources": {"ssp": {"provider": "WOA23 April ocean climatology proxy", "month": 4,
                            "grid_coordinate": {"latitude": 17.5, "longitude": 109.5},
                            "source_file_sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
                    "bottom": {"source": "Explicit engineering assumption, not WOA"}},
        "description": "5 m 恒定水深工程假设；沿用 WOA23 浅海 0–5 m SSP，不是黄河淡水实测数据；不含水流、泥沙及三维河岸效应。",
        "preset_case_id": CASE_ID,
    }
    points = [(0, 180, 0), (1, 40, -40), (2, 60, -20), (3, 80, 0), (4, 60, 20), (5, 40, 40)]
    nodes, rows = [], ["track_id,time_s,x_m,y_m,z_m"]
    for node, x, y in points:
        nodes.append({"node_id": str(node), "can_transmit": node != 0, "can_receive": True,
                      "duplex_mode": "HalfDuplex", "initial_position": {"x_meters": x, "y_meters": y, "z_meters": -2.5}})
        rows += [f"N{node},0,{x},{y},-2.5", f"N{node},240,{x + (24 if node else 0)},{y},-2.5"]
    trajectory = {"asset_id": CASE_ID + "-tracks", "version": 1, "name": "五节点同向缓行 · 0.1 m/s · 240 s",
                  "content": "\n".join(rows) + "\n"}
    scenario = {"environment_version": 1, "fusion_center_node_id": None, "nodes": nodes,
                "trajectory_bindings": [{"node_id": str(node), "asset_id": trajectory["asset_id"], "version": 1, "track_id": f"N{node}"} for node, *_ in points],
                "spatial_domain": {"model": "ProfileExtrusion", "x_min_m": 0, "x_max_m": 300,
                                   "y_min_m": -100, "y_max_m": 100, "surface_clearance_m": 0.5, "bottom_clearance_m": 0.5},
                "preset_case_id": CASE_ID}
    experiment = {"execution_mode": "PlanningV1", "routing_mode": "Direct", "mac_mode": "AdaptiveTdma",
                  "planning_cycle_duration_ns": "30000000000", "adaptive_tdma": {"safety_margin_ns": "200000000"},
                  "workload": "BearingFusion", "flows": [], "fusion_receiver_node_id": "0",
                  "minimum_bearing_points": "5", "maximum_fusion_period_ns": "180000000000",
                  "maximum_ber": 0.0001, "target_x_m": 160, "target_y_m": 70,
                  "physical_layer": "Channel2Waveform", "waveform_modulation": "Bfsk", "waveform_noise": "Awgn",
                  "waveform_noise_psd_db_re_1upa2_per_hz": 0,
                  "bit_rate_bits_per_second": "60", "center_frequency_hz": 25000,
                  "occupied_bandwidth_hz": 4000, "source_level_db": 110,
                  "simulation_cycle_count": "6", "deterministic_seed": "20261104", "preset_case_id": CASE_ID}
    return environment, trajectory, scenario, experiment


def install(base, output, *, case_id=CASE_ID, name=NAME, case_inputs=None,
            environment_name="验收浅水环境 · 5 m · WOA 浅海替代",
            scenario_name="5 移动探测节点＋固定 N0 接收＋固定目标"):
    def api(path, body=None):
        request = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    runs = api("/runs")
    if any(run["lifecycle"] not in {"Completed", "Failed"} for run in runs):
        raise RuntimeError("主入口有活跃任务，未安装案例")
    output.mkdir(parents=True, exist_ok=True)
    state_path = output / "installation.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"case_id": case_id}
    assert state["case_id"] == case_id

    def save():
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")

    def draft(kind, name, payload):
        existing = [d for d in api("/authoring/drafts?kind=" + kind) if d["payload"].get("preset_case_id") == case_id]
        if existing:
            if len(existing) != 1 or existing[0]["payload"] != payload:
                raise RuntimeError(f"已有 {kind} 案例已修改或不唯一，未覆盖；请保留原数据并另定案例版本")
            return existing[0]
        created = api("/authoring/drafts", {"kind": kind, "name": name, "payload": payload})
        if created["validation_issues"]:
            raise RuntimeError(created["validation_issues"])
        return created

    environment, trajectory, scenario, experiment = case_inputs if case_inputs is not None else inputs()
    env = draft("environment", environment_name, environment)
    state["environment_draft_id"] = env["draft_id"]
    save()
    if "environment_asset_id" not in state:
        if "build_id" not in state:
            build = api("/authoring/environment-builds", {"draft_id": env["draft_id"], "expected_revision": env["revision"]})
            state["build_id"] = build["build_id"]
            save()
        for _ in range(300):
            build = api("/authoring/environment-builds/" + state["build_id"])
            if build["state"] in {"Completed", "Failed"}:
                break
            time.sleep(2)
        if build["state"] != "Completed":
            raise RuntimeError(build)
        published = api("/authoring/environment-builds/" + state["build_id"] + "/publish", {})
        state["environment_asset_id"] = published["environment_asset_id"]
        save()
    else:
        api("/environments/" + state["environment_asset_id"])
    existing_tracks = [a for a in api("/trajectories") if a["asset_id"] == trajectory["asset_id"] and a["version"] == trajectory["version"]]
    if not existing_tracks:
        api("/authoring/trajectories/import-csv", trajectory)
    else:
        expected = {(r.split(",")[0], float(r.split(",")[1])): tuple(map(float, r.split(",")[2:]))
                    for r in trajectory["content"].splitlines()[1:]}
        actual = {(t["track_id"], p["time_s"]): (p["x_m"], p["y_m"], p["z_m"])
                  for a in existing_tracks for t in a["tracks"] for p in t["points"]}
        if len(existing_tracks) != 1 or expected != actual:
            raise RuntimeError("已存在的轨迹内容不符，未覆盖")
    scene = draft("scenario", scenario_name, {**scenario, "environment_asset_id": state["environment_asset_id"]})
    state["scenario_draft_id"] = scene["draft_id"]
    exp = draft("experiment", name, {**experiment, "scenario_id": scene["draft_id"]})
    state["experiment_draft_id"] = exp["draft_id"]
    state["editor_url"] = "http://127.0.0.1:4182/workspace/experiment?draft=" + exp["draft_id"]
    save()
    print(json.dumps(state, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8012")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    install(args.base.rstrip("/"), args.output)
