"""
procstop.py
Purpose: The one safe way for a provider to stop a build's process: by the process ids it recorded, never by a name pattern. It takes the ids,
         reads the process table again right now, checks that each id still runs a command line the caller accepts, then signals those ids and
         their direct children. Anything it cannot check it refuses to signal.
Date:    2026-12-11
API:     stop_pids(pids, accept, table=None, kill=None) -> {signalled: [pid], errors: [text]}
         accept(command_line) -> bool    the caller's own test that this id is still its build (for example it holds the build's own
                                         marker). An id that fails it is skipped with an error line, so a reused id is never signalled.
Notes:   No process-name kill and no match by program name exist in this module, and a test reads the source to keep it so. An empty or
         unreadable process table is an error and nothing is signalled, because "no process" and "could not tell" are different answers.
"""

from __future__ import annotations

import os
import signal
import subprocess

MAX_PIDS = 20


def read_table():
    """[(pid, ppid, command)] from the process table. Raises OSError when it cannot be read or is empty."""
    p = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,command="],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if p.returncode != 0:
        raise OSError("the process table could not be read")
    rows = []
    for line in p.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    if not rows:
        raise OSError("the process table is empty")
    return rows


def stop_pids(pids, accept, table=None, kill=None):
    errors = []
    signalled = []
    if (
        not isinstance(pids, (list, tuple))
        or not pids
        or len(pids) > MAX_PIDS
        or not all(isinstance(p, int) and not isinstance(p, bool) and p > 1 for p in pids)
    ):
        return {"signalled": [], "errors": ["pids must be a short list of real process ids"]}
    try:
        rows = (table or read_table)()
    except OSError as exc:
        return {"signalled": [], "errors": [str(exc)]}
    if not rows:
        return {"signalled": [], "errors": ["the process table is empty"]}
    send = kill or os.kill
    own = os.getpid()
    by_pid = {pid: (ppid, cmd) for pid, ppid, cmd in rows}
    for pid in pids:
        if pid == own:
            errors.append(f"{pid}: that is this server")
            continue
        found = by_pid.get(pid)
        if found is None:
            errors.append(f"{pid}: not running")
            continue
        if not accept(found[1]):
            errors.append(f"{pid}: no longer the build it was recorded for")
            continue
        kids = [c for c, (pp, _cmd) in by_pid.items() if pp == pid and c != own]
        for target in [*kids, pid]:
            try:
                send(target, signal.SIGTERM)
                signalled.append(target)
            except ProcessLookupError:
                continue
            except OSError as exc:
                errors.append(f"{target}: {type(exc).__name__}")
    return {"signalled": signalled, "errors": errors}
