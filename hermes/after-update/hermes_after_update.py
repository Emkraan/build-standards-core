#!/usr/bin/env python3
"""Hermes after update: run the operator's own step right after any Hermes update.

Purpose: An update replaces files in the agent install, which undoes any local customisation the
         operator keeps there (a patch, a setting, a file). This script waits while the update marker
         <agent home>/.hermes-update-in-progress is held by a live process, then runs the operator's
         step at once. The desktop app removes the marker before it relaunches the agent, so the step
         lands before the relaunch. It works the same for the app's update button and for a terminal
         `hermes update --keep-stash`: both hold the same marker.
         The operator supplies the step. With nothing supplied this script does nothing and writes
         nothing. Meant to be run about every 60 seconds by a scheduler that lets one run last as long
         as an update does (a launchd agent, see README.md), never by the agent's own cron.
Step:    A check command and an apply command, or a hook script. The check command exits 0 when the
         customisation is in place, 10 when it is missing and needs applying, anything else when it
         cannot tell. The apply command makes it so and exits 0.
           HERMES_AFTER_UPDATE_CHECK   check command (split like a shell line, run with no shell)
           HERMES_AFTER_UPDATE_APPLY   apply command
           HERMES_AFTER_UPDATE_HOOK    hook script (default <agent home>/scripts/after-update.sh),
                                       run as `bash <hook> check` and `bash <hook> apply`
         A command in the environment wins over the hook. Either command may be absent: without a check
         the apply command runs after each update and after any change of the install's commit.
Other:   HERMES_HOME                   agent home (default ~/.hermes)
         HERMES_UPDATE_CHECKOUT        install checkout (default <agent home>/hermes-agent)
         HERMES_AFTER_UPDATE_STATUS    status record (default <agent home>/state/after-update.json)
         HERMES_AFTER_UPDATE_WAIT_S    longest one run holds for an update (default 2700)
         HERMES_AFTER_UPDATE_POLL_S    marker poll interval while holding (default 0.5)
         HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S, HERMES_AFTER_UPDATE_APPLY_TIMEOUT_S (defaults 60, 300)
         The commands run with HERMES_HOME and HERMES_AFTER_UPDATE_TRIGGER (update, drift or release).
Exit:    0 when it did nothing or the step is in place, 1 when the step needs the operator. Prints the
         status record as one JSON line only when it acted.
Python 3.9, stdlib only.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

HOME = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()
MARKER = HOME / ".hermes-update-in-progress"
CHECKOUT = Path(os.environ.get("HERMES_UPDATE_CHECKOUT") or HOME / "hermes-agent")
HOOK = Path(os.environ.get("HERMES_AFTER_UPDATE_HOOK") or HOME / "scripts" / "after-update.sh")
STATUS = Path(os.environ.get("HERMES_AFTER_UPDATE_STATUS") or HOME / "state" / "after-update.json")
IN_PLACE, MISSING = 0, 10
EMPTY_MARKER_STALE_S = 600  # an empty marker this old is not one being written


def number(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


WAIT_S = number("HERMES_AFTER_UPDATE_WAIT_S", 2700)
POLL_S = number("HERMES_AFTER_UPDATE_POLL_S", 0.5)
CHECK_TIMEOUT_S = number("HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S", 60)
APPLY_TIMEOUT_S = number("HERMES_AFTER_UPDATE_APPLY_TIMEOUT_S", 300)


CHECK_CMD = os.environ.get("HERMES_AFTER_UPDATE_CHECK", "").strip()
APPLY_CMD = os.environ.get("HERMES_AFTER_UPDATE_APPLY", "").strip()


def commands() -> tuple[list[str] | None, list[str] | None]:
    """(check, apply). Each is None when the operator supplied none. The hook is looked for on every
    run, so one dropped in later is used without touching the scheduler."""
    hook = ["/bin/bash", str(HOOK)] if HOOK.is_file() else None
    return (
        shlex.split(CHECK_CMD) if CHECK_CMD else (hook + ["check"] if hook else None),
        shlex.split(APPLY_CMD) if APPLY_CMD else (hook + ["apply"] if hook else None),
    )


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it exists, it is another user's
    except (OverflowError, ValueError):
        return False
    return True


def updating() -> bool:
    """True while a live process holds the update marker. A marker left by a dead one is ignored.

    The marker body is the owner's pid, the start time (never read here), an optional creation time
    and optional `delegate:<pid> ...` lines. Any listed pid that is alive holds the install."""
    try:
        raw = MARKER.read_text(encoding="utf8", errors="replace")
        age = time.time() - MARKER.stat().st_mtime
    except FileNotFoundError:
        return False
    except OSError:
        return True  # present and unreadable: unjudgeable, so treated as held
    lines = raw.splitlines()
    heads = [ln.split()[0] for ln in lines[:1] if ln.split()]
    for ln in lines[2:]:
        if ln.startswith("delegate:") and ln.split():
            heads.append(ln.split()[0][len("delegate:") :])
    pids = [int(h) for h in heads if h.isdigit() and int(h) > 1]
    if not pids:
        return (
            age < EMPTY_MARKER_STALE_S
        )  # empty or odd: one being written, until it is clearly stale
    return any(alive(p) for p in pids)


def run(cmd: list[str], timeout: float, trigger: str) -> tuple[int, str]:
    env = dict(os.environ, HERMES_HOME=str(HOME), HERMES_AFTER_UPDATE_TRIGGER=trigger)
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout:g} seconds: {cmd[0]}"
    except (OSError, ValueError) as exc:
        return 127, f"{type(exc).__name__}: {exc}"
    return p.returncode, (p.stdout + p.stderr).strip()


def head() -> str:
    rc, out = run(["git", "-C", str(CHECKOUT), "rev-parse", "--short", "HEAD"], 10, "")
    return out if rc == 0 else ""


def read_status() -> dict:
    try:
        data = json.loads(STATUS.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_status(state: str, trigger: str, detail: str, at_head: str) -> dict:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = {
        "at": now,
        "state": state,
        "trigger": trigger,
        "detail": detail[-600:],
        "head": at_head,
    }
    tmp = STATUS.with_name(STATUS.name + ".tmp")
    tmp.write_text(json.dumps(record), encoding="utf8")
    os.replace(tmp, STATUS)
    return record


def hold_for_update() -> bool:
    """Wait for the marker to go. True when the update is over, False when the wait ran out."""
    deadline = time.time() + WAIT_S
    while updating():
        if time.time() > deadline:
            return False
        time.sleep(POLL_S)
    return True


def tick() -> dict | None:
    """Run once. Returns the record written, or None when there was nothing to do."""
    check, apply = commands()
    if check is None and apply is None:
        return None
    trigger = "drift"
    if updating():
        trigger = "update"
        write_status(
            "waiting", trigger, "An update is running. The step runs when it finishes.", head()
        )
        if not hold_for_update():
            return write_status(
                "waiting", trigger, "The update is still running. Looking again shortly.", head()
            )
    now_head = head()
    last = read_status()

    code, out = run(check, CHECK_TIMEOUT_S, trigger) if check else (MISSING, "")
    if check and code not in (IN_PLACE, MISSING):
        if last.get("state") == "attention" and last.get("head") == now_head:
            return None  # reported already for this release, not repeated every minute
        return write_status(
            "attention", trigger, out or f"The check ended with code {code}.", now_head
        )
    if check is None and trigger == "drift":
        # Without a check drift cannot be seen, but a changed commit shows an update that started
        # and ended between two runs. The first run only records where things stand.
        if not last:
            return write_status("ok", "baseline", "Recorded the install's commit.", now_head)
        if last.get("head") == now_head:
            return None
        trigger = "release"
    if code == IN_PLACE:
        # a record still at attention turns ok here, so a step put right by hand stops asking
        if trigger == "drift" and last.get("state") not in ("waiting", "attention"):
            return None
        return write_status("ok", trigger, "The step is in place.", now_head)
    if trigger == "drift" and last.get("state") == "attention" and last.get("head") == now_head:
        return None  # it failed on this release already, so it is not run again every minute
    if apply is None:
        return write_status(
            "attention",
            trigger,
            "The check says the step is missing and no apply command is set.",
            now_head,
        )
    code, out = run(apply, APPLY_TIMEOUT_S, trigger)
    if code != 0:
        return write_status(
            "attention", trigger, out or f"The apply command ended with code {code}.", now_head
        )
    if check:
        code, out = run(check, CHECK_TIMEOUT_S, trigger)
        if code != IN_PLACE:
            return write_status(
                "attention",
                trigger,
                out or f"The check still ended with code {code} after the apply.",
                now_head,
            )
    return write_status("ok", trigger, "The step was applied.", now_head)


def main() -> int:
    record = tick()
    if record is not None:
        print(json.dumps(record))
    return 1 if record is not None and record["state"] == "attention" else 0


if __name__ == "__main__":
    sys.exit(main())
