"""These test the release gate itself, NOT real-CIR reception performance."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("quality_gate", Path(__file__).parents[2] /
    "adapters/tools/file_receiver_quality_gate.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def valid():
    return {"group_id": "control", "state": "Completed", "request": {
        "receiver_version": 2, "channels": ["one"], "file_sha256": "a" * 64},
        "members": [{"member": "C01", "state": "Completed", "report": {
            "status": "Verified", "expected_frames": 2, "accepted_frames": 2,
            "missing_frames": [], "invalid_frames": 0, "expected_sha256": "a" * 64,
            "received_sha256": "a" * 64, "received_bytes": 200, "expected_bytes": 200},
            "metrics": {"arrived_frames": 2, "crc_pass": 2, "crc_fail": 0,
                "no_decision": 0, "compared_bits": 2944, "error_bits": 0}}]}


def test_complete_file_passes_but_completed_worker_with_one_error_does_not():
    record = valid()
    assert module.evaluate(record)["status"] == "PASS"
    record["members"][0]["metrics"].update(error_bits=1, crc_fail=1, crc_pass=1)
    record["members"][0]["report"].update(status="Incomplete", accepted_frames=1,
                                        missing_frames=[1], received_sha256=None)
    assert module.evaluate(record)["status"] == "BLOCKED"


def test_mismatch_empty_and_missing_channel_cannot_pass():
    assert module.evaluate([])["status"] == "BLOCKED"
    assert module.evaluate(valid(), version=1)["status"] == "BLOCKED"
    record = valid()
    record["request"]["channels"].append("missing")
    assert module.evaluate(record)["status"] == "BLOCKED"
    record = valid()
    record["members"][0]["report"]["received_sha256"] = "b" * 64
    assert module.evaluate(record)["status"] == "BLOCKED"


def test_small_ber_and_fake_verified_status_are_not_sufficient():
    record = valid()
    record["members"][0]["metrics"].update(error_bits=1, ber=.00000001)
    assert module.evaluate(record)["status"] == "BLOCKED"
    record = valid()
    record["members"][0]["metrics"].update(no_decision=1, error_bits=0, ber=None)
    assert module.evaluate(record)["status"] == "BLOCKED"
