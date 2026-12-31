#!/usr/bin/env python3
"""
agent_update_watch.py
Purpose: Puts the two agent update facts that need a person on the Action Center, each as one item that closes itself when the problem
         is gone:
           auto-agent-update-available  the update check found a newer release. The item points at the Update button on the agent
                                        update page.
           auto-agent-update-patches    the local customisation is not in place (or the check cannot tell) on 2 refreshes in a row.
                                        The after-update step puts it back within a minute of an update, so one miss is not a problem.
                                        The item carries what that step recorded. Raised only when a check command is set
                                        (OPSCENTER_AGENT_UPDATE_PATCH_CHECK).
         It also starts the cached update check when it is old (agent_update.ensure_fresh, detached, never waited for), so the answer is
         current when nobody has the ops center open. While an update runs it does nothing. A check that failed leaves the available item
         as it is, because a failed check proves nothing either way. Read only: it never starts an update.
         Opt in: with OPSCENTER_AGENT_UPDATE off it does nothing and writes nothing.
Date:    2026-12-31
Usage:   agent_update_watch.py sync [--dry-run]   raise, update or close the items (run it from the consumer's own refresh job)
         agent_update_watch.py show               print what it would do, no write
Exit:    0 on success, 1 on an unexpected error.
Links:   the items link to the page when OPSCENTER_BASE_URL is set, and carry no link otherwise.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

import agent_update as au

AVAILABLE_ID = "agent-update-available"
PATCHES_ID = "agent-update-patches"
PATCH_STREAK = 2
SOURCE = "Agent update watch"
PAGE = "/#/platform/host/agent-update"


def _file():
    return au._dir() / "watch.json"


def _load():
    try:
        with open(_file(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data):
    folder = au._dir()
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".watch.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)
        f.write("\n")
    os.replace(tmp, _file())


def build(cache, record, patches, updating, prior):
    """Returns (cards by id, streak state). A card is None when its problem is not there and "wait" when nothing should be raised or closed
    this time."""
    cards: dict = {AVAILABLE_ID: "wait", PATCHES_ID: "wait"}
    if updating:
        return cards, dict(prior)
    chk = cache.get("check") or {}
    installed = (cache.get("version") or {}).get("line") or "an unreadable version"
    if chk.get("state") == "available":
        target = chk.get("target") or "a newer release"
        cards[AVAILABLE_ID] = {
            "title": f"An agent update is available: {target}",
            "why": f"Installed: {installed}. The update check found {target}. Until it is installed the agent runs on the older release.",
            "action": "Open the agent update page and press Update. The button says what it will cut off and refuses while something is "
            "running. This item closes itself when the check no longer finds an update.",
            "priority": "medium",
        }
    elif chk.get("state") in ("current", "ahead", "held"):
        cards[AVAILABLE_ID] = None
    if patches is None:  # no check command is set, so there is nothing to watch
        cards[PATCHES_ID] = None
        return cards, {}
    state = patches.get("state")
    if state == "present":
        cards[PATCHES_ID] = None
        return cards, {}
    streak = int(prior.get("patch_streak") or 0) + 1
    if streak < PATCH_STREAK:
        return cards, {"patch_streak": streak}
    missing = state == "missing"
    rec = record or {}
    why = (
        "The local customisation is not in place."
        if missing
        else "I cannot tell whether the local customisation is in place."
    )
    why += " {}".format(str(patches.get("detail") or "").strip())
    if rec.get("state") == "attention":
        why += " The after-update step recorded: {}".format(
            str(rec.get("detail") or "no detail").strip()
        )
    cards[PATCHES_ID] = {
        "title": "The local customisation is not in place"
        if missing
        else "The local customisation check cannot tell",
        "why": why.strip()[:900],
        "action": "Open the agent update page and read the local customisation row. The after-update step already tried to put it back, so "
        "a change that no longer applies to this release needs an edit. This item closes itself when the check passes.",
        "priority": "high",
    }
    return cards, {"patch_streak": streak}


def sync(dry_run=False):
    if not au.enabled():
        return {"enabled": False, "raised_or_updated": [], "closed": [], "refresh_started": False}
    import automation_actions

    updating = bool(au.run_state().get("running") or au.marker_live())
    # a verdict made before the last update says nothing about this install, so it neither raises nor closes
    cache, record = au.drop_stale_check(au.read_cache()), au.read_record()
    patches = None if updating else au.read_patches()
    before = _load()
    cards, state = build(cache, record, patches, updating, before)
    if state != before and not dry_run:
        _save(state)
    started = False
    if not dry_run and not updating:
        started = au.ensure_fresh()
    store = automation_actions._load()["items"]
    res = {"enabled": True, "raised_or_updated": [], "closed": [], "refresh_started": started}
    reasons = {
        AVAILABLE_ID: "The update check no longer finds an update.",
        PATCHES_ID: "The customisation check passes again.",
    }
    base = os.environ.get("OPSCENTER_BASE_URL", "").strip().rstrip("/")
    links = (
        [{"label": "Open the agent update page", "url": base + PAGE}]
        if base.startswith("http")
        else []
    )
    for iid in (AVAILABLE_ID, PATCHES_ID):
        card = cards[iid]
        prev = store.get(iid) or {}
        is_open = bool(prev and not prev.get("closed"))
        if card == "wait":
            continue
        if card:
            if not (is_open and prev.get("why") == automation_actions._ascii(card["why"])):
                if not dry_run:
                    automation_actions.raise_item(
                        iid,
                        title=card["title"],
                        why=card["why"],
                        action=card["action"],
                        priority=card["priority"],
                        owner="owner",
                        refs=["agent_update.py"],
                        links=links,
                        source=SOURCE,
                    )
                res["raised_or_updated"].append(iid)
        elif is_open:
            if not dry_run:
                automation_actions.close_item(iid, reasons[iid])
            res["closed"].append(iid)
    if dry_run:
        res["cards"] = cards
    return res


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "show"
    try:
        if cmd == "sync":
            print(json.dumps(sync(dry_run="--dry-run" in argv)))
            return 0
        if cmd == "show":
            print(json.dumps(sync(dry_run=True), indent=1))
            return 0
    except Exception as e:  # noqa: BLE001 - report and exit non-zero, the refresh job prints it
        print(f"agent update watch failed: {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
