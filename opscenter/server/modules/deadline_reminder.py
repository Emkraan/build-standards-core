#!/usr/bin/env python3
"""A dated reminder on the Action Center that closes itself when the work is done.

Date: 2026-12-18
Purpose: some work has a date after which something breaks (a certificate, a client minimum, a retired
         runtime, a grace period that ends). Nobody forgets it on purpose, the date just goes by. This
         raises one board item (automation_actions, key auto-<item_id>) on a date window, moves its
         priority in place as the date comes closer, and closes it when a check supplied by the
         consumer says the work is done. It reminds and nothing else: it holds no button, starts no
         build, makes no outward call of its own and imports no network or process module. The only
         outside read is the consumer's `check` callable.

         Phases, by the calendar day in the configured zone (the deadline day is the last warning day,
         overdue starts the day after):

           before deadline - lead_days            hidden, no item and the check is not called
           deadline - lead_days to deadline - urgent_days - 1   early   (priority medium)
           deadline - urgent_days to deadline     urgent  (priority high)
           after the deadline                     overdue (priority critical)

         The check returns {"state": "done" | "pending" | "unread", "detail": "...", "ref": "..."}:

           done     the work is finished: an open item is closed, in any phase
           pending  the work is not finished: the date reminder stays
           unread   the check could not tell (a failed read, a partial answer, an exception): the date
                    reminder stays. An unreadable check never closes the item.

         Any other answer, a missing key or an exception is read as unread. With no check the item
         stays until the owner resolves it on the board. The check is called at most once every
         `read_every_s` seconds (`retry_after_error_s` after an unread) and its answer is kept in a
         small cache file, so a refresh that runs every few minutes does not spend a read each time.
         A dry run reads the cache and may call the check but writes neither the cache nor the item.

         The item text is rewritten at most once a day (the days left change) and the priority changes
         in place, so one board entry moves from medium to high to critical and a Resolve on the board
         keeps holding. Raising an item that closed earlier reopens it: a later regression is raised
         again. Keep tickets and pull request numbers out of the card text if the consumer closes board
         items whose references are all finished.

Config example (a consumer script, run from its data refresh):

    import datetime as dt
    import deadline_reminder as dr

    def build_is_tagged():
        # read the consumer's own system here, return one of the three states
        return {"state": "pending", "detail": "the newest build carries no tag yet", "ref": "run 42"}

    reminder = dr.Reminder(
        item_id="tagged-build-due",             # the board key is auto-tagged-build-due
        subject="The tagged build",
        deadline=dt.date(2027, 1, 31),
        lead_days=21,                            # the item appears 21 days before the deadline
        urgent_days=7,                           # and turns urgent 7 days before it
        zone="America/New_York",                 # the day is counted in this zone, default UTC
        owner="Owner",
        source="Tagged build reminder",
        consequence="After the deadline the check goes red and users are blocked.",
        todo="Ask the session that owns the build to produce a tagged build, then roll it out.",
        links=[{"label": "Check runs", "url": "https://example.invalid/runs"}],
        check=build_is_tagged,
    )
    print(dr.sync(reminder, dry_run=True))       # what a sync would do, no write
    dr.sync(reminder)                            # raise, update or close the item

Usage:   dr.sync(reminder, now=None, dry_run=False) returns {"today", "phase", "deadline", "check", "action"}
         and, when an item is shown, "card". action is none, raise, update or close.
Exit:    this is a library, the consumer script owns the exit code. sync raises on a bad configuration
         (an unknown zone, an item id the store refuses) and never on a failing check.
Settings: none read from the environment. The zone and every value above are arguments, so the ops
         center settings table has no entry for it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

PHASES = ("hidden", "early", "urgent", "overdue")
PRIORITY = {"early": "medium", "urgent": "high", "overdue": "critical"}
STATES = ("done", "pending", "unread")
READ_EVERY_S = 1800
RETRY_AFTER_ERROR_S = 600


@dataclass
class Reminder:
    item_id: str
    subject: str
    deadline: dt.date
    lead_days: int = 21
    urgent_days: int = 7
    zone: str = "UTC"
    owner: str = ""
    source: str = ""
    consequence: str = ""
    todo: str = ""
    refs: list = field(default_factory=list)
    links: list = field(default_factory=list)
    check: object = None  # callable() -> {"state", "detail", "ref"}, or None for no check
    card: object = (
        None  # callable(reminder, phase, today, check) -> card dict, or None for the default
    )
    read_every_s: int = READ_EVERY_S
    retry_after_error_s: int = RETRY_AFTER_ERROR_S
    cache_path: object = None  # default: <dashboard dir>/deadline-reminder-<item_id>.json

    def __post_init__(self):
        if not isinstance(self.deadline, dt.date) or isinstance(self.deadline, dt.datetime):
            raise ValueError("deadline must be a date")
        if not 0 <= self.urgent_days <= self.lead_days:
            raise ValueError("urgent_days must be between 0 and lead_days")


# ---------------------------------------------------------------- dates


def local_today(now_utc, zone="UTC"):
    """The calendar day of an aware moment in the named zone. An unknown zone is an error, never UTC."""
    if now_utc.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if zone in ("UTC", "", None):
        return now_utc.astimezone(dt.timezone.utc).date()
    try:
        return now_utc.astimezone(ZoneInfo(zone)).date()
    except (KeyError, ValueError, OSError) as e:
        raise ValueError(f"unknown zone {zone!r}") from e


def phase(today, deadline, lead_days=21, urgent_days=7):
    """hidden, early, urgent or overdue for a day. The deadline day is the last warning day."""
    if today > deadline:
        return "overdue"
    if today >= deadline - dt.timedelta(days=urgent_days):
        return "urgent"
    if today >= deadline - dt.timedelta(days=lead_days):
        return "early"
    return "hidden"


# ---------------------------------------------------------------- the check and its cache


def _cache_file(rem):
    if rem.cache_path:
        return Path(rem.cache_path)
    import paths

    return Path(paths.dashboard_dir()) / f"deadline-reminder-{rem.item_id}.json"


def _load_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".deadline-reminder.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)
        f.write("\n")
    os.replace(tmp, path)


def _normalise(got):
    """A check answer in the three state shape. Anything else, and a missing state, is unread."""
    if not isinstance(got, dict) or got.get("state") not in STATES:
        return {"state": "unread", "detail": "the check gave no usable answer", "ref": None}
    return {"state": got["state"], "detail": str(got.get("detail") or ""), "ref": got.get("ref")}


def _call_check(check):
    try:
        return _normalise(check())
    except Exception as e:  # noqa: BLE001 - an unreadable check is unread, it never ends the reminder
        return {"state": "unread", "detail": f"the check raised {type(e).__name__}", "ref": None}


def check_state(rem, now, dry_run=False):
    """The check answer, read at most every read_every_s seconds (retry_after_error_s after an unread)."""
    if rem.check is None:
        return {"state": "pending", "detail": "", "ref": None, "cached": False}
    path = _cache_file(rem)
    cache = _load_cache(path)
    try:
        age = (now - dt.datetime.fromisoformat(cache["read_at"])).total_seconds()
    except (KeyError, ValueError, TypeError):
        age = None
    ttl = rem.read_every_s if cache.get("state") in ("done", "pending") else rem.retry_after_error_s
    if age is not None and 0 <= age < ttl and cache.get("state") in STATES:
        return {k: cache.get(k) for k in ("state", "detail", "ref")} | {"cached": True}
    got = _call_check(rem.check)
    if not dry_run:
        _save_cache(path, dict(got, read_at=now.replace(microsecond=0).isoformat()))
    return dict(got, cached=False)


# ---------------------------------------------------------------- the card


def default_card(rem, ph, today, check):
    """The card text for early, urgent or overdue. A consumer that wants its own words passes `card`."""
    left = (rem.deadline - today).days
    if ph == "overdue":
        title = f"{rem.subject} is overdue"
        when = "The deadline {} passed {} day{} ago.".format(
            rem.deadline.isoformat(), -left, "" if -left == 1 else "s"
        )
    else:
        title = f"{rem.subject} is due {rem.deadline.isoformat()}"
        when = "{} day{} left before the deadline {}.".format(
            left, "" if left == 1 else "s", rem.deadline.isoformat()
        )
    last = (check or {}).get("detail") or "the check has not been read"
    why = " ".join(x for x in (when, rem.consequence.strip(), f"Last read: {last}.") if x)
    action = " ".join(
        x
        for x in (
            rem.todo.strip(),
            "This item only reminds, nothing here acts. It closes itself when the check reports "
            "the work done. Resolve hides it for good.",
        )
        if x
    )
    return {"title": title, "why": why, "action": action}


def build(rem, ph, today, check):
    """The card for a phase, or None when hidden. Priority, refs and links come from the reminder."""
    if ph not in PRIORITY:
        return None
    text = (rem.card or default_card)(rem, ph, today, check)
    return {
        "title": text["title"],
        "why": text["why"],
        "action": text["action"],
        "priority": PRIORITY[ph],
        "refs": list(text.get("refs", rem.refs)),
        "links": list(text.get("links", rem.links)),
    }


def sync(rem, now=None, dry_run=False):
    """Raise, update or close the item for the day. Returns what happened and writes nothing on a dry run."""
    import automation_actions as aa

    now = now or dt.datetime.now(dt.timezone.utc)
    today = local_today(now, rem.zone)
    ph = phase(today, rem.deadline, rem.lead_days, rem.urgent_days)
    prev = aa._load()["items"].get(rem.item_id)
    is_open = bool(prev and not prev.get("closed"))
    res = {
        "today": today.isoformat(),
        "phase": ph,
        "deadline": rem.deadline.isoformat(),
        "check": None,
        "action": "none",
    }
    if ph == "hidden":
        if is_open:
            res["action"] = "close"
            if not dry_run:
                aa.close_item(rem.item_id, "Outside the reminder window.")
        return res
    check = check_state(rem, now, dry_run)
    res["check"] = {k: check.get(k) for k in ("state", "detail", "ref")}
    if check["state"] == "done":
        if is_open:
            res["action"] = "close"
            if not dry_run:
                aa.close_item(rem.item_id, "The check reports the work done.")
        return res
    card = build(rem, ph, today, check)
    res["card"] = card
    same = bool(
        is_open and all(prev.get(k) == aa._ascii(card[k]) for k in ("title", "why", "action"))
    )
    if same and prev.get("priority") == card["priority"]:
        return res
    res["action"] = "update" if is_open else "raise"
    if not dry_run:
        aa.raise_item(
            rem.item_id,
            title=card["title"],
            why=card["why"],
            action=card["action"],
            priority=card["priority"],
            owner=rem.owner,
            refs=card["refs"],
            links=card["links"],
            source=rem.source,
        )
    return res
