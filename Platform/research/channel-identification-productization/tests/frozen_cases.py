"""Use read-only legacy definitions, temporary Worker output and the recorded target BER scope."""

from pathlib import Path
import os, json, hashlib, sqlite3, tempfile, subprocess


def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(x):
    return sha(json.dumps(x, sort_keys=True, separators=(",", ":")).encode())


root = Path(os.environ["RETAINED_DATA"])
db = sqlite3.connect(
    "file:" + str(root / "workspace/run-history.sqlite3") + "?immutable=1&mode=ro",
    uri=True,
)
worker = Path(os.environ["PLATFORM_SIM_WORKER_PATH"])
rows = []
for row in json.load(
    open("docs/acceptance/yellow-river-cases-20261105/browser-frozen-rerun.json")
)["reruns"]:
    run = row["run_id"]
    body, stamp = db.execute(
        "select body,sha256 from runs where id=?", (run,)
    ).fetchone()
    assert sha(body.encode()) == stamp
    historic = json.loads(body)
    cmd = historic["command"]
    ref = row["definition_sha256"]
    raw = (root / "workspace/run-definitions" / (ref + ".json")).read_bytes()
    assert sha(raw) == cmd["authored_definition_sha256"] == ref
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = folder / "run-definitions" / (ref + ".json")
        path.parent.mkdir()
        path.write_bytes(raw)
        res = subprocess.run(
            [worker, root / "environments"],
            input=json.dumps(dict(cmd, authored_definition_path=str(path))) + "\n",
            text=True,
            capture_output=True,
            timeout=300,
            env=dict(os.environ, PLATFORM_BEARING_EVIDENCE="1"),
        )
        assert res.returncode == 0, (res.stderr, res.stdout[:320])
        msgs = [json.loads(line) for line in res.stdout.splitlines()]
        print(run, len(msgs), str(msgs[1])[:220], str(msgs[-1])[:110], flush=True)
        frame = json.loads((folder / "bearing-evidence" / (run + ".json")).read_bytes())
        tx = {
            v["transmission_id"]: bytes.fromhex(v["frame_hex"])[:-4]
            for v in frame["tx_frames"]
        }
        target = [
            (tx[v["transmission_id"]], bytes.fromhex(v["frame_hex"])[:-4])
            for v in frame["rx_decisions"]
            if int(v["receiver_node_id"])
            == int(json.loads(raw)["experiment"]["fusion_receiver_node_id"])
        ]
        bits = 8 * sum(len(a) for a, b in target)
        errors = sum(
            (i ^ j).bit_count() for a, b in target for i, j in zip(a, b, strict=True)
        )
        print(
            bits,
            errors,
            len(historic["events"]),
            str(historic["events"][0])[:220],
            flush=True,
        )
        assert (bits, errors) == (row["bits"], row["errors"])
        assert [m["trace"] for m in msgs if "trace" in m] == [
            m["trace"] for m in historic["events"]
        ]
        assert msgs[-1]["result"] == historic["result"]
        rows.append(
            dict(
                name=row["name"],
                source_run_id=run,
                history_sha256=stamp,
                definition_sha256=ref,
                worker_sha256=sha(worker.read_bytes()),
                bits=bits,
                errors=errors,
                targets=len(target),
                messages=len(msgs),
                actual_sha256=digest(msgs),
                identical_events=len(historic["events"]),
                identical_result_sha256=digest(historic["result"]),
                fusions=len(historic["result"]["fusion_results"]),
            )
        )
Path(os.environ["SHOTS"], "cases.json").write_text(
    json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
)
