#!/usr/bin/env python3
"""
backlog_group_gate.py

Purpose: Wake gate for the Debt and improvements grouping session. Runs `eng_curate.py pending` and wakes the
         model only when new open single entries have arrived (3 or more, or 1 or more once the last pass is
         48 hours old, or a workstream over its size limit grew), so quiet ticks cost no model run.
Config:  BACKLOG_GROUP_TOOL (the curation script, default server/modules/eng_curate.py next to this folder).
         The candidate list is written to <GATE_STATE_DIR>/backlog-group-pending.json.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gatelib  # noqa: E402
from gatelib import clear_failures, failure_should_wake, gate_silent, run, wake  # noqa: E402

NAME = "backlog-group"
TOOL = os.environ.get("BACKLOG_GROUP_TOOL") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "server",
    "modules",
    "eng_curate.py",
)


def out_path():
    return os.path.join(gatelib.STATE_DIR, "backlog-group-pending.json")


def main():
    rc, out, err = run([sys.executable, TOOL, "pending"], timeout=120)
    try:
        data = json.loads(out)
    except ValueError:
        data = None
    if rc != 0 or not isinstance(data, dict) or "wake" not in data:
        detail = (err or out or "no output")[:300]
        if failure_should_wake(NAME, detail, backoff_first=3, cooldown=86400):
            wake(
                f"[BACKLOG-GROUP GATE ALERT] eng_curate.py pending is failing: {detail}",
                "Raise one Action Center item with the error, then reply [SILENT]. Do not group anything this run.",
            )
        gate_silent()
    clear_failures(NAME)
    if not data["wake"]:
        gate_silent()
    path = out_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
    new_ids = [x["id"] for x in data.get("entries", []) if x.get("new")]
    big = [x["id"] for x in data.get("oversized", []) if x.get("grew")]
    wake(
        "[BACKLOG-GROUP GATE] {} new open single entries (of {} eligible), last grouping pass {}.".format(
            data.get("new", 0), data.get("eligible", 0), data.get("last_pass") or "never"
        ),
        "New: {}".format(", ".join(new_ids) or "none"),
        "Workstreams over the size limit that grew: {}".format(", ".join(big) or "none"),
        f"Full candidate list with match hints, duplicate pairs and the open workstreams: {path} (read it, do not re-run pending).",
    )


if __name__ == "__main__":
    main()
