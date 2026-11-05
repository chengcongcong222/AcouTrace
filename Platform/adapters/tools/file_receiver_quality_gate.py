"""Explicit file-reception release gate, separate from API/Worker completion.

Usage: python file_receiver_quality_gate.py public-results.json --receiver-version 2
Input is a single GET /file-experiments/{id} result or an array of those results.
Exit 1 means performance is NOT accepted. Never changes archives or services.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate(records, version=None):
    if isinstance(records, dict):
        records = [records]
    selected = [r for r in records if version is None or
                r.get("request", {}).get("receiver_version", 1) == version]
    failures = []
    if not selected:
        failures.append({"reason": "NoMatchingExperiments"})
    total = 0
    for record in selected:
        group = record.get("group_id")
        if record.get("state") != "Completed" or record.get("archive_failure"):
            failures.append({"group": group, "reason": "ExecutionOrArchiveIncomplete"})
        members = record.get("members", [])
        if not members or len(members) != len(record.get("request", {}).get("channels", [])):
            failures.append({"group": group, "reason": "ChannelCoverageIncomplete"})
        for member in members:
            total += 1
            report, metrics = member.get("report") or {}, member.get("metrics") or {}
            expected = report.get("expected_frames", 0)
            reasons = []
            if member.get("state") != "Completed" or member.get("failure"):
                reasons.append("MemberExecutionIncomplete")
            if report.get("status") != "Verified":
                reasons.append("FileNotVerified")
            if expected <= 0 or report.get("accepted_frames") != expected or report.get("missing_frames"):
                reasons.append("MissingFrames")
            if report.get("invalid_frames") != 0:
                reasons.append("InvalidFrames")
            identity = record.get("request", {}).get("file_sha256")
            if (not identity or report.get("received_sha256") != identity or
                    report.get("expected_sha256") != identity or
                    report.get("received_bytes") != report.get("expected_bytes") or
                    not report.get("expected_bytes")):
                reasons.append("FileIdentityMismatch")
            if (metrics.get("arrived_frames") != expected or metrics.get("crc_pass") != expected or
                    metrics.get("crc_fail") != 0 or metrics.get("no_decision") != 0 or
                    not metrics.get("compared_bits") or metrics.get("error_bits") != 0):
                reasons.append("UncodedReceptionIncomplete")
            if reasons:
                failures.append({"group": group, "member": member.get("member"),
                                 "channel": member.get("channel"), "reasons": reasons})
    return {"scope": "Selected uncoded file experiments, not universal channel reliability",
            "status": "PASS" if not failures else "BLOCKED", "experiments": len(selected),
            "channel_cases": total, "failures": failures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--receiver-version", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate(json.loads(args.results.read_text()), args.receiver_version)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["status"] == "PASS" else 1)
