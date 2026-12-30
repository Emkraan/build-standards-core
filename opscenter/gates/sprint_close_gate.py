"""
sprint_close_gate.py

Purpose: Wake gate for the nightly sprint close-out. Runs the sprint evidence scanner once (read only,
         fingerprints not committed) and wakes the agent only when an open ticket of the owner's in the
         active sprint picked up new work evidence since the last committed scan, or when a backlog ticket
         (in no sprint) or a ticket stranded in a future or closed sprint picked up work, or when a parked
         ticket's proof time passed (the scanner names those in backlog_changed, rollover_changed and
         verify_due_new), or when the owner answered a Needs me ask on the work tracker page that the close-out has not applied yet. Quiet
         nights cost no model run.
         Two backstops keep a hold from going silent. A ticket held on an open blocker with no Needs me ask
         (`open_blockers` on the scanner's row) wakes once per set of blockers and statuses. An ask with no
         answer wakes again every SPRINT_CLOSE_STALE_ASK_DAYS days, and an ask whose ticket left the scan is
         listed once. What was already woken on is kept beside the gate's own state.
Config:  SPRINT_CLOSE_SCANNER (the scanner script, default ~/.opscenter/scripts/sprint-close-scan.py),
         OPSCENTER_STATE_DIR (default ~/.opscenter/state).
         SPRINT_CLOSE_STALE_ASK_DAYS (default 3).
"""

import datetime
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gatelib  # noqa: E402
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

STALE_ASK_DAYS = int(os.environ.get("SPRINT_CLOSE_STALE_ASK_DAYS") or 3)
_ASK_DATE = re.compile(r"^(?:held|needs me)\s+(\d{4}-\d{2}-\d{2})", re.IGNORECASE)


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


def _seen_file(name):
    return os.path.join(gatelib.STATE_DIR, f"{NAME}-{name}.json")


def _seen(name):
    """What was already woken on. An unreadable file only costs one extra wake."""
    try:
        got = _load(_seen_file(name))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _record_seen(name, marks):
    """Merge marks into a seen file. Atomic write, this gate is its only writer."""
    if not marks:
        return
    path = _seen_file(name)
    seen = dict(_seen(name), **marks)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as fh:
        json.dump(seen, fh, indent=2)
    os.replace(path + ".tmp", path)


def _today():
    return datetime.date.today()


def blocked_lines(data, changed_keys):
    """Prompt lines for tickets an open blocker holds, and the marks to record: (lines, {key: signature}).

    A ticket woken on new evidence carries its blockers. A sleeping ticket whose last disposition was a
    plain hold with no needs_me ask wakes once per signature (blocker keys and statuses)."""
    blocked = [
        t for t in data.get("tickets", []) if t.get("open_blockers") and not t.get("skip_reason")
    ]
    if not blocked:
        return [], {}
    tickets, seen = _load(STATE).get("tickets") or {}, _seen("blocked")
    rows, marks = [], {}
    for t in blocked:
        sig = ",".join(sorted(f"{b.get('key')}={b.get('status')}" for b in t["open_blockers"]))
        last = str(t.get("last_disposition") or "")
        asked = bool((tickets.get(t["key"]) or {}).get("needs_me"))
        if t["key"] in changed_keys:
            rows.append((t, ""))
        elif last.startswith("held") and not asked and seen.get(t["key"]) != sig:
            rows.append((t, f" | asleep on a plain hold with no needs_me ask: {last[:140]}"))
            marks[t["key"]] = sig
    if not rows:
        return [], {}
    lines = [
        "BLOCKED-BY RULE: an open blocker is never a silent hold. For each ticket below, read the blocker and "
        "the tickets related to it for the deliverable this ticket waits on, and run the matching live read. "
        "Deliverable live means the blocker is superseded: close the ticket by the normal rules and say so in "
        "the decisions log. Work not done means hold. Unsure means write needs_me naming the blocker."
    ]
    for t, note in rows:
        by = ", ".join(
            f"{b.get('key')} [{b.get('status')}] {b.get('summary') or ''}".rstrip()
            for b in t["open_blockers"]
        )
        lines.append(
            f"- BLOCKED {t['key']} [{t.get('status')}] {t.get('summary')} | blocked by {by}{note}"
        )
    return lines, marks


def _ask_age(rec, today):
    """Days a Needs me ask has waited, or None when it has no readable date."""
    since = str(rec["needs_me"].get("since") or "")
    if not since:
        m = _ASK_DATE.match(str(rec.get("disposition") or ""))
        since = m.group(1) if m else ""
    try:
        return max(0, (today - datetime.date.fromisoformat(since[:10])).days)
    except ValueError:
        return None


def _woken_within(stamp, today):
    try:
        return (today - datetime.date.fromisoformat(str(stamp))).days < STALE_ASK_DAYS
    except ValueError:
        return False


def stale_ask_lines(data, open_keys):
    """Prompt lines for unanswered Needs me asks, and the marks to record: (lines, {seen key: today}).

    An ask is a snapshot of one pass, so after days it can describe work that has since changed. One on a
    ticket still open wakes every STALE_ASK_DAYS days. One whose ticket left the scan is listed once."""
    tickets = _load(STATE).get("tickets") or {}
    asked = {
        k: r
        for k, r in tickets.items()
        if isinstance(r, dict) and r.get("needs_me") and isinstance(r["needs_me"], dict)
    }
    if not asked:
        return [], {}
    today, seen, decisions = _today(), _seen("stale-ask"), _load(DECISIONS)
    scanned = {t["key"] for t in data.get("tickets", [])}
    stale, orphans, marks = [], [], {}
    for key, rec in sorted(asked.items()):
        ask = rec["needs_me"]
        question = str(ask.get("question") or "")
        if key not in scanned:
            if "orphan:" + key not in seen:
                orphans.append(f"- ORPHAN ASK {key} | since {ask.get('since')} | {question[:160]}")
                marks["orphan:" + key] = today.isoformat()
            continue
        dec = decisions.get(key)
        answered = isinstance(dec, dict) and dec.get("question") == ask.get("question")
        if key not in open_keys or answered:
            continue  # skipped, or the decision path owns it
        days = _ask_age(rec, today)
        if days is None or days < STALE_ASK_DAYS or _woken_within(seen.get(key), today):
            continue
        stale.append(f"- STALE ASK {key} | waiting {days} days | {question[:300]}")
        marks[key] = today.isoformat()
    lines = []
    if stale:
        lines = [
            f"STALE ASK RULE: each ticket below has waited on the owner for {STALE_ASK_DAYS} days or more with "
            "no answer. The ask is a snapshot, so do not repeat it. Re-read the ticket and run the matching live "
            "read. Work done means close it by the normal rules. Ask outdated means rewrite needs_me with today's "
            "facts and keep its since date. Still true means leave it. Never close it on the ask's age alone.",
            *stale,
        ]
    if orphans:
        lines += [
            "ORPHAN ASK: these tickets carry a needs_me but are not in the sprint scan. Read each one live. Closed, "
            "reassigned or out of the sprint means delete its needs_me and set its disposition to say so. Still "
            "open and the owner's means leave it and name the scan gap in the reply.",
            *orphans,
        ]
    return lines, marks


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
    blocked, blocked_marks = blocked_lines(data, {t["key"] for t in changed})
    stale, stale_marks = stale_ask_lines(data, open_keys)
    if not (changed or decided or backlog or rollover or due or blocked or stale):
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
    for extra in (blocked, stale, backlog, rollover, due):
        lines.extend(extra)
    _record_seen("blocked", blocked_marks)
    _record_seen("stale-ask", stale_marks)
    wake(*lines)


if __name__ == "__main__":
    main()
