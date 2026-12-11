"""
sprint_close_gate.py

Purpose: Wake gate for the nightly sprint close-out. Runs the sprint evidence scanner once (read only,
         fingerprints not committed) and wakes the agent only when an open ticket of the owner's in the
         active sprint picked up new work evidence since the last committed scan, or when a backlog ticket
         (in no sprint) or a ticket stranded in a future or closed sprint picked up work, or when a parked
         ticket's proof time passed (the scanner names those in backlog_changed, rollover_changed and
         verify_due_new), or when the owner answered a Needs me ask on the work tracker page that the close-out has not applied yet. Quiet
         nights cost no model run.
Config:  SPRINT_CLOSE_SCANNER (the scanner script, default ~/.opscenter/scripts/sprint-close-scan.py),
         OPSCENTER_STATE_DIR (default ~/.opscenter/state).
"""

import datetime
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gatelib import clear_failures, failure_should_wake, gate_silent, run, wake  # noqa: E402

NAME = "sprint-close"
# A transient failure (a git fetch, the host CLI or the tracker having a blip) must not cost the one evaluation of a
# pass, so a failed scan is retried once after this pause (seconds) before it counts as a failure.
RETRY_S = int(os.environ.get("SPRINT_CLOSE_RETRY_S") or 20)
SCANNER = os.environ.get("SPRINT_CLOSE_SCANNER") or os.path.expanduser(
    "~/.opscenter/scripts/sprint-close-scan.py"
)
ROOT = os.environ.get("OPSCENTER_STATE_DIR") or os.path.expanduser("~/.opscenter/state")
PAYLOAD = os.path.join(ROOT, "sprint-close-payload.json")
STATE = os.path.join(ROOT, "sprint-close-state.json")
DECISIONS = os.path.join(ROOT, "dashboard", "tracker-needs-me.json")


def _load(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def pending_decisions(open_keys):
    """The owner's Needs me answers the close-out has not applied yet, for tickets still open."""
    tickets = _load(STATE).get("tickets") or {}
    out = []
    for key, dec in sorted(_load(DECISIONS).items()):
        if not isinstance(dec, dict) or key not in open_keys:
            continue
        rec = tickets.get(key) or {}
        nm = rec.get("needs_me") or {}
        if dec.get("question") != nm.get("question"):
            continue  # answered an older question, the Ops Center asks again
        if (rec.get("decision_applied") or {}).get("at") == dec.get("at"):
            continue
        out.append(dict(dec, key=key))
    return out


def _by_key(rows):
    return {r["key"]: r for r in rows or [] if isinstance(r, dict) and r.get("key")}


def backlog_lines(data):
    """Prompt lines for backlog tickets (in no sprint) that picked up commits or PRs."""
    by_key = _by_key(data.get("backlog"))
    keys = [
        k
        for k in data.get("backlog_changed") or []
        if k in by_key and not by_key[k].get("skip_reason")
    ]
    if not keys:
        return []
    lines = [
        "BACKLOG tickets in no sprint with new work evidence. Active sprint id %s. Put each one in the active sprint "  # noqa: UP031
        "(in progress), and close the finished ones the way the close-out normally does. Never touch a ticket that "
        "is already in a sprint." % data.get("sprint_id")
    ]
    for k in keys:
        t = by_key[k]
        lines.append(
            "- %s [%s] %s | commits %d | PRs %d (open %d)"  # noqa: UP031
            % (k, t["status"], t["summary"], len(t["commits"]), len(t["prs"]), len(t["open_prs"]))
        )
    return lines


def rollover_lines(data):
    """Prompt lines for open tickets stranded in a future or closed sprint after their PRs merged."""
    by_key = _by_key(data.get("rollover"))
    keys = [
        k
        for k in data.get("rollover_changed") or []
        if k in by_key and not by_key[k].get("skip_reason")
    ]
    if not keys:
        return []
    lines = [
        "ROLLOVER tickets still open in a future or completed sprint after every PR merged. Verify each acceptance "
        "criterion live. Finished means the normal close, and anything unmet gets a comment saying what is left. "
        "Never move the ticket between sprints, whoever grooms them does."
    ]
    for k in keys:
        t = by_key[k]
        prs = ", ".join(
            "{}#{}".format(p["repo"].split("/")[-1], p["number"]) for p in t.get("merged_prs") or []
        )
        lines.append("- {} [{}] {} | merged PRs {}".format(k, t["status"], t["summary"], prs))
    return lines


def verify_due_lines(data):
    """Prompt lines for parked tickets whose proof time has passed and that were not woken on yet."""
    by_key = _by_key(data.get("verify_due"))
    keys = [k for k in data.get("verify_due_new") or [] if k in by_key]
    if not keys:
        return []
    lines = [
        "VERIFY DUE tickets parked until their proof could be read. Read the proof named on each line. Proven means "
        "the normal close and delete the verify_due entry. Not proven yet means set a later verify_due after time "
        "and say why in the disposition. Never close on the merge alone."
    ]
    for k in keys:
        t = by_key[k]
        lines.append(
            "- {} [{}] {} | due {} | read: {}".format(
                k, t["status"], t["summary"], t.get("after"), t.get("check")
            )
        )
    return lines


def scan_once():
    """Run the scanner once. Returns (data, alert_title, detail), data is None on a failure.

    The detail keeps the tail of stderr, because a Python traceback names the failing line and the exception
    at the end."""
    rc, out, err = run([sys.executable, SCANNER], timeout=900)
    if rc != 0:
        detail = "scanner rc=%s %s" % (rc, (err or out).strip()[-600:])  # noqa: UP031
        return None, "[SPRINT-CLOSE GATE ALERT] The sprint evidence scanner is failing.", detail
    try:
        return json.loads(out), None, None
    except ValueError as exc:
        detail = "unparseable scanner output: %s :: %s" % (exc, out[-300:])  # noqa: UP031
        return None, "[SPRINT-CLOSE GATE ALERT] Scanner output is not JSON.", detail


def _pass_error(data, field, suffix, hint):
    """A failing extra pass (backlog, rollover, verify due) alerts after two in a row, never reads as nothing."""
    name = f"{NAME}-{suffix}"
    if data.get(field):
        if failure_should_wake(name, str(data[field]), backoff_first=2, cooldown=86400):
            wake(f"[SPRINT-CLOSE GATE ALERT] {data[field]}", hint)
    else:
        clear_failures(name)


def main():
    data, title, detail = scan_once()
    if data is None:
        time.sleep(RETRY_S)
        data, title, detail = scan_once()
    if data is None:
        if failure_should_wake(NAME, detail, backoff_first=2, cooldown=86400):
            wake(title, f"Detail: {detail}")
        gate_silent()
    if data.get("error"):
        time.sleep(RETRY_S)
        again, _, _ = scan_once()
        if again is not None:
            data = again
    if data.get("error"):
        detail = str(data["error"])
        if failure_should_wake(NAME, detail, backoff_first=2, cooldown=86400):
            wake(
                f"[SPRINT-CLOSE GATE ALERT] The tracker read failed: {detail}",
                "Check the tracker connector and the scanner's driver.",
            )
        gate_silent()
    clear_failures(NAME)
    _pass_error(
        data,
        "backlog_error",
        "backlog",
        "The backlog pass reads the owner's tickets that sit in no sprint.",
    )
    _pass_error(
        data,
        "rollover_error",
        "rollover",
        "The rollover pass reads the owner's tickets stranded in a future or completed sprint.",
    )
    _pass_error(
        data,
        "verify_due_error",
        "verify-due",
        "The verify due pass reads parked tickets whose proof time has passed.",
    )

    changed = [
        t
        for t in data.get("tickets", [])
        if t["key"] in data.get("fingerprint_changed", []) and not t.get("skip_reason")
    ]
    open_keys = {t["key"] for t in data.get("tickets", []) if not t.get("skip_reason")}
    decided = pending_decisions(open_keys)
    backlog, rollover, due = backlog_lines(data), rollover_lines(data), verify_due_lines(data)
    if not (changed or decided or backlog or rollover or due):
        gate_silent()
    data["needs_me_decisions"] = decided

    with open(PAYLOAD, "w") as fh:
        json.dump(data, fh, indent=2)
    lines = [
        "[SPRINT-CLOSE GATE] %s - sprint %s, %d ticket(s) with new evidence: %s"  # noqa: UP031
        % (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            data.get("sprint"),
            len(changed),
            ", ".join(t["key"] for t in changed) or "none",
        ),
        f"Full scan payload: {PAYLOAD} (read it, do not re-run the scanner before deciding).",
        "After every disposition is done, run: {} {} --commit".format("python3", SCANNER),
    ]
    for d in decided:
        lines.append(
            "- OWNER DECISION {}: {} (decided {}){}".format(
                d["key"],
                d.get("decision"),
                d.get("at"),
                (" | owner note: {}".format(d["note"])) if d.get("note") else "",
            )
        )
    for t in changed:
        cands = t.get("candidate_evidence") or []
        lines.append(
            "- %s [%s] %s | commits %d | PRs %d (open %d) | decision lines %d | last disposition: %s%s"  # noqa: UP031
            % (
                t["key"],
                t["status"],
                t["summary"],
                len(t["commits"]),
                len(t["prs"]),
                len(t["open_prs"]),
                len(t["decision_lines"]),
                t.get("last_disposition"),
                (
                    " | POSSIBLE EVIDENCE under other keys (verify, then add to evidence_from or candidate_ignore): {}".format(
                        ", ".join("%s (%d commits)" % (c["key"], c["commits"]) for c in cands)  # noqa: UP031
                    )
                )
                if cands
                else "",
            )
        )
    lines.extend(backlog)
    lines.extend(rollover)
    lines.extend(due)
    wake(*lines)


if __name__ == "__main__":
    main()
