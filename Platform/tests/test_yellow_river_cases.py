"""Portable cases preserve the physical/input contract; no expected BER is fabricated."""
import csv
import io
import json
from pathlib import Path

PROFILES = Path(__file__).resolve().parents[1] / 'acceptance/yellow_river_cases_v1.json'


def test_portable_cases_have_valid_motion_coverage_and_sample_count():
    profiles = json.loads(PROFILES.read_text())['cases']
    assert {p['key'] for p in profiles} == {'5m', '15m'}
    for p in profiles:
        env, scene, exp, trajectory = (p[k] for k in ('environment', 'scenario', 'experiment', 'trajectory'))
        n, depth = (5, 5) if p['key'] == '5m' else (7, 15)
        nodes = {node['node_id']: node for node in scene['nodes']}
        assert len(nodes) == n + 1
        assert sum(node['can_transmit'] for node in nodes.values()) == n
        assert not nodes[exp['fusion_receiver_node_id']]['can_transmit']
        assert nodes[exp['fusion_receiver_node_id']]['can_receive']
        assert 'environment_asset_id' not in scene and 'scenario_id' not in exp
        assert exp['physical_layer'] == 'Channel2Waveform'
        assert exp['waveform_modulation'] == 'Bfsk' and exp['waveform_noise'] == 'Awgn'
        assert exp['waveform_noise_psd_db_re_1upa2_per_hz'] > 0
        assert exp['mac_mode'] == 'AdaptiveTdma' and exp['bit_rate_bits_per_second'] == '60'
        cycles = int(exp['simulation_cycle_count'])
        period = int(exp['planning_cycle_duration_ns']) / 1e9
        assert cycles == 30 and period <= 180
        assert n * cycles * 120 >= 10000
        assert all(point['depth_meters'] == depth for point in env['bathymetry'])
        assert max(point['depth_meters'] for point in env['sound_speed_profile']) == depth
        rows = list(csv.DictReader(io.StringIO(trajectory['content'])))
        for binding in scene['trajectory_bindings']:
            assert binding['asset_id'] == trajectory['asset_id'] and binding['version'] == trajectory['version']
            assert binding['placement_mode'] == 'RelativeToNodeStart'
            points = [r for r in rows if r['track_id'] == binding['track_id']]
            a, b = points
            assert float(a['time_s']) == 0 and float(b['time_s']) > period * cycles
            node = nodes[binding['node_id']]
            dx = float(b['x_m']) - float(a['x_m'])
            assert (dx > 0) == node['can_transmit']
            assert a['y_m'] == b['y_m'] and a['z_m'] == b['z_m']
            for point in points:
                pos = {axis: node['initial_position'][axis + '_meters'] + float(point[axis + '_m']) - float(a[axis + '_m']) for axis in 'xyz'}
                assert scene['spatial_domain']['x_min_m'] <= pos['x'] <= scene['spatial_domain']['x_max_m']
                assert scene['spatial_domain']['y_min_m'] <= pos['y'] <= scene['spatial_domain']['y_max_m']
                assert 0.5 <= -pos['z'] <= depth - 0.5
                assert min(env['bellhop']['source_depths_meters']) <= -pos['z'] <= max(env['bellhop']['source_depths_meters'])
