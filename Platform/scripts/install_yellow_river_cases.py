#!/usr/bin/env python3
"""Install the versioned 5 m / 15 m engineering cases without overwriting drafts.

Requires the running platform, Bellhop and its scientific dependencies. Actual
sound fields are built through its normal API; no results are imported or made up.
"""
import argparse
import copy
import json
from pathlib import Path

from install_cooperative_bearing_case import install

PROFILES = Path(__file__).resolve().parents[1] / "acceptance/yellow_river_cases_v1.json"


def case_inputs(profile):
    return tuple(copy.deepcopy(profile[key]) for key in ("environment", "trajectory", "scenario", "experiment"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8012")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", choices=["5m", "15m", "all"], default="all")
    args = parser.parse_args()
    for profile in json.loads(PROFILES.read_text())["cases"]:
        if args.case not in {"all", profile["key"]}:
            continue
        install(args.base.rstrip("/"), args.output / profile["key"], case_id=profile["case_id"],
                name=profile["name"], case_inputs=case_inputs(profile),
                environment_name=profile["environment_name"], scenario_name=profile["scenario_name"])
