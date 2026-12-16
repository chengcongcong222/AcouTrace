"""Independent matrix reconciliation. Reads only saved data, never simulates a packet."""

import gzip
import itertools
import struct
import zlib
import hashlib
import json
from collections import defaultdict
import numpy as np

# Extended from G6 scripts/audit.py at 638ea76 for v8 and a single fixed cell.
import csv, os, sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "channel-identification-g6/scripts")
)
from common import P, OUT, sha, table, dump

D = Path(os.environ["SHOTS"])
C = P["worker"]
period = C["period_s"] * 10**9


def digest(o):
    return hashlib.sha256(
        json.dumps(
            o, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def unpack(file):
    with gzip.open(file) as stream:
        obj = json.load(stream)
    h, d, w = obj["history"], obj["definition"], obj["waveform"]
    assert h["lifecycle"] == "Completed" and h["failure"] is None
    assert not w["capture_incomplete"]
    assert (
        h["command"]["run_id"]
        == w["run_id"]
        == obj["context"]["run_id"]
        == h["result"]["run_id"]
    )
    assert (
        digest(d)
        == h["command"]["authored_definition_sha256"]
        == w["definition_sha256"]
    )
    return h, d, w


def by_link(rows):
    result = {(r["transmission_id"], r["receiver_node_id"]): r for r in rows}
    assert len(result) == len(rows)
    return result


def crc(frame):
    return zlib.crc32(frame[:-4]) == int.from_bytes(frame[-4:], "little")


def summarize(records):
    bits = sum(r["compared"] for r in records)
    errors = sum(r["errors"] for r in records)
    return dict(
        attempts=len(records),
        compared=bits,
        errors=errors,
        ber=errors / bits if bits else "",
        crc_pass=sum(r["crc_ok"] for r in records),
        deliveries=sum(r["delivered"] for r in records),
    )


def solve(obs):
    xy = np.array([[a["x_m"], a["y_m"]] for a in obs])
    theta = np.deg2rad([a["bearing_cdeg"] / 100 for a in obs])
    a = np.column_stack((-np.sin(theta), np.cos(theta)))
    point, _, rank, _ = np.linalg.lstsq(a, np.sum(a * xy, axis=1), rcond=None)
    assert rank == 2
    return point


def check(entry, base, all_rx, tasks, features, solutions):
    run = entry["run_id"]
    file = D / "raw" / (run + ".json.gz")
    assert sha(file) == entry["bundle_sha256"]
    h, d, w = unpack(file)
    assert digest(d) == entry["definition_sha256"] and run == w["run_id"]
    name = entry["variant"]
    key = {k: entry[k] for k in ("seed", "noise_psd_db", "variant", "run_id")}
    mode = d.get("static_channel") or d.get("identified_channel", {}).get("binding")
    assert (mode is None) == (name == "geometry")
    if mode:
        if "asset" in mode:
            ident = d["identified_channel"]
            text = ident["manifest_utf8"]
            assert (
                hashlib.sha256(text.encode()).hexdigest()
                == mode["asset"]["manifest_sha256"]
            )
            assert mode["asset"]["id"] == json.loads(text)["asset_id"]
            assert name.startswith("estimate")
        else:
            assert mode["asset_id"] == "ci-5m-60m-" + name.split("_")[0]
        assert mode["extra_loss_db"] == (26 if name.endswith("26dB") else 0)
    config = d["experiment"]
    assert int(entry["seed"]) == config["deterministic_seed"]
    assert (
        float(entry["noise_psd_db"]) == config["waveform_noise_psd_db_re_1upa2_per_hz"]
    )
    assert (
        config["minimum_bearing_points"] == 5
        and config["planning_cycle_duration_ns"] == period
    )
    assert config["source_level_db"] == 120 and config["bit_rate_bps"] == 80
    assert (
        config["waveform_noise"] == "Awgn" and config["waveform_modulation"] == "Bfsk"
    )
    assert (
        config["center_frequency_hz"] == 25000
        and config["occupied_bandwidth_hz"] == 4000
    )
    assert d["environment"]["checksum"] == "4b5c62785eed1508"
    assert [[n[a + "_m"] for a in "xyz"] for n in d["nodes"]] == C["node_xyz_m"]
    common = digest(
        [
            config,
            d["nodes"],
            d["environment"],
            d["trajectory_bindings"],
            d["trajectory_assets"],
            h["command"]["execution"],
            w["tx_frames"],
        ]
    )
    events = defaultdict(dict)
    commits = []
    for num, evt in enumerate(h["events"], 1):
        assert evt["run_id"] == run and int(evt["sequence"]) == num
        t = evt["trace"]
        kind, p = t["kind"], t["payload"]
        if kind in ("Reception", "SignalArrival", "ChannelOutcome"):
            link = (p["transmission_id"], p["receiver_node_id"])
            assert kind not in events[link]
            events[link][kind] = t
        if kind == "CycleCommit":
            commits.append(int(t["occurred_at_ns"]))
    assert commits == [period * i for i in range(1, 5)]
    tx = {r["transmission_id"]: r for r in w["tx_frames"]}
    accepted = {r["transmission_id"]: r for r in w["accepted_features"]}
    assert len(accepted) == len(w["accepted_features"])
    dec = by_link(w["rx_decisions"])
    diag = by_link(w["geometry_reception_diagnostics"])
    viz = h["result"]["visualization"]
    reported = by_link(viz["waveform"])
    assert (
        len(tx) == 20
        and len(events) == 100
        and dec.keys() == diag.keys() == reported.keys() == events.keys()
    )
    records, unbound, seen = [], {}, {}
    for (ident, receiver), ev in events.items():
        info = tx[ident]
        sender = info["sender_node_id"]
        rx = ev["Reception"]
        p = rx["payload"]
        v = p["waveform"]
        link = (ident, receiver)
        comparison = dec[link]
        source = bytes.fromhex(info["frame_hex"])
        demod = bytes.fromhex(comparison["frame_hex"])
        assert crc(source) and len(source) == len(demod) == 19
        errors = sum((a ^ b).bit_count() for a, b in zip(source[:-4], demod[:-4]))
        ok = crc(demod)
        assert (
            errors
            == int(v["bit_error_count"])
            == int(reported[link]["bit_error_count"])
        )
        assert (
            int(v["payload_bit_count"])
            == int(reported[link]["payload_bit_count"])
            == 120
        )
        assert ok == v["crc_ok"] == comparison["crc_ok"] == reported[link]["crc_ok"]
        delivered = p["disposition"] == "LocalDelivery"
        target = receiver == "0"
        overridden = target and sender == "1"
        assert delivered == (ok and target)
        assert (
            info["packet_id"] == p["packet_id"] and int(info["sample_count"]) == 15200
        )
        arrival = int(ev["SignalArrival"]["occurred_at_ns"])
        end = int(rx["occurred_at_ns"])
        outcome = ev["ChannelOutcome"]["payload"]["outcome"]
        assert arrival == int(info["started_at_ns"]) + int(
            outcome["first_arrival_delay_ns"]
        )
        if overridden and mode:
            assert end - arrival == 1900000000 + (
                8000000 if name == "reference" else 15875000
            )
            assert int(outcome["first_arrival_delay_ns"]) == 39059162
        if not overridden:
            unbound[link] = digest([ev, comparison, diag[link]])
        if target:
            assert delivered == (ident in accepted)
        if delivered:
            feat = accepted[ident]
            assert (
                feat["reception_id"] == p["reception_id"]
                and feat["payload_hex"] == demod[:-4].hex()
            )
            version, seq, ms, x, y, angle, confidence, flags = struct.unpack(
                "<BHIhhhBB", demod[:-4]
            )
            assert (
                version == 17
                and seq == feat["observation_sequence"]
                and sender == feat["source_node_id"]
            )
            assert ms * 10**6 <= end <= int(feat["ingested_at_ns"])
            seen[sender, str(seq)] = dict(
                **key,
                sender=sender,
                sequence=seq,
                tx_id=ident,
                sampled_ns=ms * 10**6,
                received_ns=end,
                accepted_ns=int(feat["ingested_at_ns"]),
                x_m=x,
                y_m=y,
                bearing_cdeg=angle,
                confidence=confidence,
                flags=flags,
                fusion="",
            )
        rec = dict(
            **key,
            cycle=int(info["started_at_ns"]) // period + 1,
            tx_id=ident,
            rx_id=p["reception_id"],
            sender=int(sender),
            receiver=int(receiver),
            target=target,
            designated=overridden,
            sent_ns=info["started_at_ns"],
            air_end_ns=info["ended_at_ns"],
            arrival_ns=arrival,
            end_ns=end,
            paths=outcome["path_count"],
            signal_upa2=v["signal_power_upa2"],
            noise_upa2=v["noise_power_upa2"],
            snr_db=10 * np.log10(v["signal_power_upa2"] / v["noise_power_upa2"]),
            compared=120,
            errors=errors,
            crc_ok=ok,
            delivered=delivered,
            disposition=p["disposition"],
            crc_field_errors=sum(
                (a ^ b).bit_count() for a, b in zip(source[-4:], demod[-4:])
            ),
            crc_tx=source[-4:].hex(),
            crc_rx=demod[-4:].hex(),
            payload_xor=bytes(a ^ b for a, b in zip(source[:-4], demod[:-4])).hex(),
        )
        records.append(rec)
    all_rx.extend(records)
    assert len(unbound) == 96 and len(seen) == len(accepted) == int(
        h["result"]["projection"]["local_delivery_count"]
    )
    pair = (entry["seed"], entry["noise_psd_db"])
    if not mode:
        base[pair] = common, unbound
    inputs, others = base[pair]
    same = sum(others[k] == value for k, value in unbound.items())
    assert inputs == common and same == 96, (run, inputs == common, same)
    fused = h["result"]["fusion_results"]
    pending = {}
    for n, stop in enumerate(commits, 1):
        batch = {k: v for k, v in seen.items() if v["accepted_ns"] == stop}
        pending.update(batch)
        result = [s for s in fused if int(s["completed_at_ns"]) == stop]
        assert len(result) == int(len(pending) >= 5)
        s = result[0] if result else None
        if s:
            keys = [
                (f["node_id"], f["observation_sequence"])
                for f in viz["fusion_sources"]
                if f["fusion_sequence"] == s["fusion_sequence"]
            ]
            assert len(keys) == len(pending) == int(s["observation_count"]) and set(
                keys
            ) == set(pending)
            obs = [pending[k] for k in keys]
            for row in obs:
                row["fusion"] = s["fusion_sequence"]
            start = min(r["sampled_ns"] for r in obs)
            assert int(s["started_at_ns"]) == start and stop - start == int(
                s["fusion_period_ns"]
            )
            point = solve(obs)
            delta = np.linalg.norm(
                point - [s["estimated_target_x_meters"], s["estimated_target_y_meters"]]
            )
            assert delta < 1e-9
            solutions.append(
                dict(
                    **key,
                    fusion=s["fusion_sequence"],
                    start_ns=start,
                    end_ns=stop,
                    window_s=(stop - start) / 1e9,
                    points=len(obs),
                    sources=len({o["sender"] for o in obs}),
                    x_m=point[0],
                    y_m=point[1],
                    delta_m=delta,
                    position_error_m=np.linalg.norm(point - C["target_xy_m"]),
                )
            )
        current = [r for r in records if r["cycle"] == n and r["target"]]
        assert len(batch) == sum(r["delivered"] for r in current)
        tasks.append(
            dict(
                **key,
                cycle=n,
                commit_ns=stop,
                **summarize(current),
                n1_delivered=next(x["delivered"] for x in current if x["sender"] == 1),
                accepted=len(batch),
                observations_at_commit=len(pending),
                distinct_sources=len({k[0] for k in pending}),
                fusion=s["fusion_sequence"] if s else "",
                window_s=int(s["fusion_period_ns"]) / 1e9 if s else "",
                remaining=0 if s else len(pending),
            )
        )
        if s:
            pending.clear()
    features.extend(seen.values())
    summary = dict(
        **key,
        common_sha256=common,
        events=len(h["events"]),
        unbound_identical=same,
        **summarize([r for r in records if r["target"]]),
        accepted=len(seen),
        fusions=len(fused),
        unused=len(pending),
    )
    summary.update(
        {
            "n1_" + k: v
            for k, v in summarize([r for r in records if r["designated"]]).items()
        }
    )
    return summary


def main():
    entries = list(csv.DictReader((D / "index.csv").open()))
    assert [r["variant"] for r in entries] == C["variants"] and len(
        {e["run_id"] for e in entries}
    ) == 4
    base, rx, cycles, features, solutions = {}, [], [], [], []
    rows = [check(e, base, rx, cycles, features, solutions) for e in entries]
    for name, data in [
        ("summary", rows),
        ("receptions", rx),
        ("cycles", cycles),
        ("accepted", features),
        ("fusion", solutions),
    ]:
        table(D / (name + ".csv"), data)
    g6 = list(csv.DictReader((OUT / "matrix/summary.csv").open()))
    for row in rows:
        old = next(
            a
            for a in g6
            if all(a[k] == row[k] for k in ["seed", "noise_psd_db", "variant"])
        )
        for k in old.keys() - {"run_id", "common_sha256"}:
            assert str(row[k]) == old[k], (k, row[k], old[k])
    groups = []
    for psd, variant in itertools.product([37.61], C["variants"]):
        records = [
            r
            for r in rx
            if float(r["noise_psd_db"]) == psd
            and r["variant"] == variant
            and r["target"]
        ]
        designated = [r for r in records if r["designated"]]
        outputs = [
            r
            for r in solutions
            if float(r["noise_psd_db"]) == psd and r["variant"] == variant
        ]
        groups.append(
            dict(
                noise_psd_db=psd,
                variant=variant,
                **summarize(records),
                n1_mean_snr_db=np.mean([r["snr_db"] for r in designated]),
                n1_pass=sum(r["crc_ok"] for r in designated),
                n1_errors=sum(r["errors"] for r in designated),
                fusions=len(outputs),
                windows_s="|".join(str(r["window_s"]) for r in outputs),
                sources="|".join(str(r["sources"]) for r in outputs),
            )
        )
    table(D / "groups.csv", groups)
    dump(
        D / "verified.json",
        dict(
            runs=len(rows),
            cycles=len(cycles),
            events=sum(r["events"] for r in rows),
            unique_nonbaseline_comparisons=sum(
                r["unbound_identical"] for r in rows if r["variant"] != "geometry"
            ),
            crc_only_target_failures=sum(
                r["target"] and not r["crc_ok"] and not r["errors"] for r in rx
            ),
            receptions=len(rx),
            target=summarize([r for r in rx if r["target"]]),
            accepted=len(features),
            fusions=len(solutions),
            maximum_solver_difference_m=max(r["delta_m"] for r in solutions),
        ),
    )


if __name__ == "__main__":
    main()
    print((D / "verified.json").read_text())
