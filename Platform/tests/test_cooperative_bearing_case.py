"""The supplied case's design contract, independently of its measured results."""
import runpy
from pathlib import Path


def test_five_mobile_sources_fixed_receiver_and_separate_target():
    module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/install_cooperative_bearing_case.py"))
    env, track, scene, experiment = module["inputs"]()
    assert len(scene["nodes"]) == 6
    assert sum(node["can_transmit"] for node in scene["nodes"]) == 5
    assert experiment["fusion_receiver_node_id"] == "0"
    assert experiment["physical_layer"] == "Channel2Waveform"
    assert experiment["mac_mode"] == "AdaptiveTdma"
    assert experiment["bit_rate_bits_per_second"] == "60"
    assert experiment["waveform_noise"] == "Awgn"
    assert int(experiment["simulation_cycle_count"]) > 5
    assert int(experiment["planning_cycle_duration_ns"]) <= 180_000_000_000
    rows = [r.split(",") for r in track["content"].splitlines()[1:]]
    for i in range(6):
        a, b = [row for row in rows if row[0] == f"N{i}"]
        assert float(b[1]) * 1e9 > int(experiment["planning_cycle_duration_ns"]) * int(experiment["simulation_cycle_count"])
        assert float(b[2]) - float(a[2]) == (24 if i else 0)
        assert a[3:] == b[3:]
    assert all(p["depth_meters"] == 5 for p in env["bathymetry"])
    assert [p["depth_meters"] for p in env["sound_speed_profile"]] == [0, 5]
    assert "reference-bellhop-arrivals" != env.get("build_source")
    assert env["bellhop"]["output"] == "Arrivals"
    assert env["bellhop"]["range_sample_count"] * len(env["bellhop"]["source_depths_meters"]) * len(env["bellhop"]["receiver_depths_meters"]) <= 200000
