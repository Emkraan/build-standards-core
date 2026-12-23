#!/usr/bin/env python3
"""
freeze_stamp.py

Purpose: The one reader of change-freeze window stamps, shared by the board (board_build.py) and the merge side
         (freeze_gate.py, own_pr_merge.py, freeze_bypass.py), so they cannot disagree about whether a freeze is on.

Stamps are wall clock times in the freeze file's `timezone`. A stamp that carries a UTC offset (the shape most
change calendars export) is converted to that zone and compared as wall clock too. A missing or null end is an
open ended window: it stays on. A window of kind go-live is awareness and never a freeze. A window whose stamps
cannot be read, and that cannot be shown to be in the past or the future, raises UnreadableWindow: the merge
side holds, the board names it.
"""

import datetime as dt

# Used only when tzdata is missing or the zone name is unknown.
FALLBACK_ZONE = dt.timezone(dt.timedelta(hours=-4))


class UnreadableWindow(ValueError):
    """A window that may cover now and whose stamps cannot be read."""

    def __init__(self, window):
        self.window = window
        self.name = window_name(window)
        super().__init__(f"freeze window {self.name} has a stamp that cannot be read")


def window_name(window):
    if not isinstance(window, dict):
        return "(not an object)"
    return str(window.get("name") or window.get("id") or "(unnamed)")


def zone(name, default="UTC"):
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name or default)
    except Exception:  # noqa: BLE001 - tzdata missing or unknown zone
        return FALLBACK_ZONE


def is_go_live(window):
    return (
        isinstance(window, dict)
        and str(window.get("kind") or "").lower().replace("_", "-") == "go-live"
    )


def parse_stamp(value, tz):
    """The stamp as a naive wall time in `tz`, or None when it is empty. Raises ValueError when unreadable."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"stamp is not text: {value!r}")
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    stamp = dt.datetime.fromisoformat(text)
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(tz).replace(tzinfo=None)
    return stamp


def _try(value, tz):
    try:
        return parse_stamp(value, tz)
    except ValueError:
        return None


def read_window(window, tz):
    """(start, end) of a window, end None when open ended. Raises ValueError when it cannot be read."""
    if not isinstance(window, dict):
        raise ValueError("window is not an object")
    start = parse_stamp(window.get("start"), tz)
    if start is None:
        raise ValueError("window has no start")
    return start, parse_stamp(window.get("end"), tz)


def active(windows, local, tz):
    """The freeze window covering `local` (a naive wall time in `tz`) as (window, open_ended), else (None, False).
    Raises UnreadableWindow first: a readable window must never hide one that cannot be read."""
    found = (None, False)
    for window in windows or []:
        if is_go_live(window):
            continue
        try:
            start, end = read_window(window, tz)
        except ValueError:
            if isinstance(window, dict):
                first, last = _try(window.get("start"), tz), _try(window.get("end"), tz)
                if (first is not None and first > local) or (last is not None and last < local):
                    continue
            raise UnreadableWindow(window) from None
        if found[0] is None and start <= local and (end is None or local <= end):
            found = (window, end is None)
    return found


def held_window(error):
    """The stand-in window the lanes hold on when a window cannot be read. It has no bypass."""
    return {"id": "unreadable", "name": error.name, "end": None, "unreadable": True}
