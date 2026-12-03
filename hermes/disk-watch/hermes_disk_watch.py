#!/usr/bin/env python3
"""Hermes disk watch: fail when the agent host is short of free disk space.

Purpose: A full disk is silent until it is total. The agent then fails every write (session store,
         logs, state files), the phone app loses its connection and the desktop app stops saving,
         and nothing says why until someone reads a log line that says "No space left on device".
         This script runs as a no-agent scheduled job and checks free space with no model and no
         network. A healthy host prints nothing.
         It checks the volume that holds the agent home. Free space under the limit fails, and a
         volume that cannot be read fails too: an unreadable disk is never taken as healthy. It is
         read only and never deletes, archives or moves anything, because what to clear is the
         owner's call.
Usage:   hermes_disk_watch.py
         HERMES_HOME             agent home (default ~/.hermes), the path whose volume is measured
         HERMES_DISK_WATCH_PATH  measure this path instead
         HERMES_DISK_LOW_GIB     free GiB under which the watch fails (default 10)
Exit:    0 healthy, 1 low on space or the volume could not be read (fail closed)
Python 3.9, stdlib only.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

GIB = 2**30
DEFAULT_LOW_GIB = 10.0


def low_limit():
    """The limit in GiB. A value that is not a positive number falls back to the default."""
    try:
        value = float(os.environ.get("HERMES_DISK_LOW_GIB") or DEFAULT_LOW_GIB)
    except ValueError:
        return DEFAULT_LOW_GIB
    return value if value > 0 else DEFAULT_LOW_GIB


def watched_path():
    home = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    return Path(os.environ.get("HERMES_DISK_WATCH_PATH") or home)


def check():
    """Problem lines, empty when healthy."""
    path = watched_path()
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent  # a path not created yet is on the volume of its nearest parent
    try:
        usage = shutil.disk_usage(probe)
    except OSError as exc:
        return [f"disk space could not be read for {path}: {exc}"]
    limit = low_limit()
    free = usage.free / GIB
    if free < limit:
        return [
            f"free disk space is {free:.1f} GiB of {usage.total / GIB:.0f} GiB on the volume of {path}, "
            f"under the {limit:g} GiB limit. At zero the agent fails every write and a phone app "
            "loses its connection. Find what grew with du -sh on the agent home and the work folders, "
            "and clear it."
        ]
    return []


def main():
    problems = check()
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
