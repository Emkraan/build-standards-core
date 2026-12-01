#!/usr/bin/env python3
"""Hermes update watch: fail when the last Desktop update hand-off failed or the install is far behind.

Purpose: The Desktop update hand-off writes <agent home>/logs/desktop-update-handoff.log and nothing
         reads it, so a hand-off that ends in a non-zero exit code leaves the install on an old release
         with no signal. This script runs as a no-agent scheduled job and checks two things with no
         model and no network:
           1. the newest finished hand-off in the log: a non-zero exit code fails, a start that never
              reported an exit code for 60 minutes fails, a later good run clears it
           2. the age of the install's current commit: older than the limit fails, which also catches
              updates started from a terminal that never reached the log
         A healthy install prints nothing. A missing log is healthy (no hand-off has run).
Usage:   hermes_update_watch.py
         HERMES_HOME             agent home (default ~/.hermes)
         HERMES_UPDATE_HANDOFF_LOG   hand-off log (default <agent home>/logs/desktop-update-handoff.log)
         HERMES_UPDATE_CHECKOUT      install checkout (default <agent home>/hermes-agent)
         HERMES_UPDATE_MAX_BEHIND_DAYS   days before the install counts as behind (default 14)
Exit:    0 healthy, 1 a problem was found or a source could not be read (fail closed)
Python 3.9, stdlib only.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
LOG = Path(
    os.environ.get("HERMES_UPDATE_HANDOFF_LOG") or HOME / "logs" / "desktop-update-handoff.log"
)
CHECKOUT = Path(os.environ.get("HERMES_UPDATE_CHECKOUT") or HOME / "hermes-agent")
MAX_BEHIND_DAYS = float(os.environ.get("HERMES_UPDATE_MAX_BEHIND_DAYS") or 14)
STUCK_MIN = 60  # a hand-off takes minutes, one open this long with no exit line is stuck
TAIL_BYTES = 600_000
GIT_TIMEOUT_S = 20

STAMP = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4})"
START_RE = re.compile(r"^" + STAMP + r" adopted the Desktop's update marker")
EXIT_RE = re.compile(r"^" + STAMP + r" hermes update exit code: (\d+)\s*$")
REFUSAL_RE = re.compile(
    r"^\s*\u2717 (.+)$"
)  # the cross glyph line the updater prints for a refusal
EXIT_MEANING = {2: "refused: another update (or its own hand-off) holds the install"}


def stamp(text):
    return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")


def local(t):
    return t.astimezone().strftime("%Y-%m-%d %I:%M %p %Z")


def read_lines(path):
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - TAIL_BYTES))
        return fh.read().decode("utf-8", "replace").splitlines()


def runs(lines):
    """[(start index, start time or None, exit index or None, exit time or None, exit code or None)], oldest first.

    A run opens at an adopted-marker line and closes at the next exit-code line. A tail that begins
    mid-run has an exit line with no start, which is kept so a failure is never dropped."""
    out = []
    open_start = None
    for i, line in enumerate(lines):
        m = START_RE.match(line)
        if m:
            if open_start is not None:
                out.append((open_start[0], open_start[1], None, None, None))
            open_start = (i, stamp(m.group(1)))
            continue
        m = EXIT_RE.match(line)
        if m:
            s_idx, s_at = open_start if open_start else (None, None)
            out.append((s_idx, s_at, i, stamp(m.group(1)), int(m.group(2))))
            open_start = None
    if open_start is not None:
        out.append((open_start[0], open_start[1], None, None, None))
    return out


def cause(lines, start_idx, exit_idx):
    """The refusal lines the updater printed inside the failed run."""
    lo = start_idx if start_idx is not None else max(0, exit_idx - 30)
    found = []
    for line in lines[lo:exit_idx]:
        m = REFUSAL_RE.match(line)
        if m:
            found.append(m.group(1).strip()[:200])
    return found[:3]


def check_handoff(lines, now):
    """(ok, message). The message is empty when the newest hand-off is good or none has run."""
    found = runs(lines)
    if not found:
        return True, ""
    s_idx, s_at, e_idx, e_at, code = found[-1]
    if code is None:
        age_min = (now - s_at).total_seconds() / 60
        if age_min > STUCK_MIN:
            return False, (
                f"Hermes Desktop update started {local(s_at)} and never reported an exit code "
                f"({age_min:.0f} minutes). Check for a stuck update process and the marker "
                f"<agent home>/.hermes-update-in-progress. Log: {LOG}"
            )
        return True, ""  # still running
    if code == 0:
        return True, ""
    streak = 0
    last_good = None
    for _, _, _, when, c in reversed(found):
        if c is not None and c != 0:
            streak += 1
        elif c == 0:
            last_good = when
            break
    msg = [f"Hermes Desktop update failed (exit code {code} at {local(e_at)})."]
    if code in EXIT_MEANING:
        msg.append(f"Exit {code} means {EXIT_MEANING[code]}.")
    good = local(last_good) if last_good else "none in the log tail"
    msg.append(f"Failed hand-offs in a row: {streak}. Last good one: {good}.")
    why = cause(lines, s_idx, e_idx)
    if why:
        msg.append("What it printed:")
        msg.extend("  " + w for w in why)
    msg.append(f"The install has not changed since the last good update. Log: {LOG}")
    return False, "\n".join(msg)


def git_head_time(checkout):
    """(commit time as aware datetime, error text). Exactly one of the two is None."""
    try:
        res = subprocess.run(
            ["git", "-C", str(checkout), "log", "-1", "--format=%ct"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return None, str(e)[:200]
    if res.returncode != 0 or not res.stdout.strip().isdigit():
        return None, (res.stderr.strip() or "no commit time returned")[:200]
    return dt.datetime.fromtimestamp(int(res.stdout.strip()), tz=dt.timezone.utc), None


def check_behind(head_time, err, now):
    """(ok, message) for the age of the install's current commit."""
    if head_time is None:
        return False, f"Hermes install: cannot read the current commit time in {CHECKOUT} ({err})."
    age_days = (now - head_time).total_seconds() / 86400
    if age_days > MAX_BEHIND_DAYS:
        return False, (
            f"Hermes install is {age_days:.0f} days behind (current commit from "
            f"{local(head_time)}, limit {MAX_BEHIND_DAYS:g}). Run the update from the Desktop or "
            f"`hermes update`, and read {LOG} if it refuses."
        )
    return True, ""


def main():
    now = dt.datetime.now(dt.timezone.utc)
    problems = []
    try:
        lines = read_lines(LOG)
    except FileNotFoundError:
        lines = []  # no Desktop hand-off has ever run on this machine
    except OSError as e:
        problems.append(f"Hermes update watch: cannot read the hand-off log {LOG} ({e}).")
        lines = []
    ok, msg = check_handoff(lines, now)
    if msg:
        problems.append(msg)
    head, err = git_head_time(CHECKOUT)
    ok_b, msg_b = check_behind(head, err, now)
    if msg_b:
        problems.append(msg_b)
    if problems:
        print("\n\n".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
