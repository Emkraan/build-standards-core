#!/usr/bin/env python3
"""
Bundle the ops center state into the app's data directory: the board composer.

Purpose: The app reads a set of small JSON files under data/ that this script assembles from the live state
         files. Run on every refresh tick (and before an app build) so the app reflects current state. The
         most important file is action-center.json: the analysis job's file after the item contract check
         (contract.py), the items the ops center adds itself, the routing filter (routing.py), the handled
         aliasing (handled.py), the first seen stamps (first_seen.py) and every item's stable fingerprint.
         Pure stdlib.

This is the single seam between the markdown and JSON state world and the app. The design's direction is live
reads with no bundle (DESIGN.md 2.4); this step is the migration path a consumer still on a bundle runs, and
it stays correct on its own.

Config:  OPSCENTER_ROOT, OPSCENTER_STATE_DIR (paths.py), OPSCENTER_AGENT_HOME
         OPSCENTER_BUNDLE_OUT       directories the data files are written to, separated by the path separator
                                    (default <state>/public-data)
         OPSCENTER_BUNDLE_DATASETS  JSON {file name: source JSON file}: further datasets copied through as they are
         OPSCENTER_MONITORS         JSON [{"name", "path"}]: monitor state files whose last run time the board shows
         OPSCENTER_SCHEDULE         JSON {"tz", "days", "from", "to", "slot_min", "grace_min", "synth_stale_min"}: when the
                                    collectors and the analysis are expected to run. Unset means no schedule: no monitor
                                    verdict (`lapsed`) and no `synth_stale` is written
         OPSCENTER_FREEZE_SYNC_STATUS  the freeze sync status file (default freeze-sync-status.json beside the freeze file)
         OPSCENTER_FREEZE_SYNC_STALE_H hours after the last good freeze sync that the header calls it stale (default 36)
         OPSCENTER_BUNDLE_LOCK      the one-bundler lock file (default <state>/dashboard/.bundle.lock)
         OPSCENTER_BUNDLE_WAIT_S    how long --wait waits for the lock (default 60)
         OPSCENTER_TZ               the zone of the "refreshed" stamp (default UTC)
         OPSCENTER_PEOPLE           plug-in with agenda_action_items() and harvest(force): the 1:1 board
         OPSCENTER_BOARD_SOURCES    JSON list of plug-ins with action_items() (and harvest_feeds()): extra items
         OPSCENTER_REF_STATUS       plug-in with finished(items): closes an auto item whose references are all done
         OPSCENTER_TEAM_AWAY        plug-in with snapshot(): who is out today, shown above the list
"""

import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect  # noqa: E402
import freeze_stamp  # noqa: E402

STATE = collect.STATE
OUT_DIRS = [
    Path(p)
    for p in (os.environ.get("OPSCENTER_BUNDLE_OUT") or str(STATE / "public-data")).split(
        os.pathsep
    )
    if p
]


def _tz():
    try:
        return ZoneInfo(os.environ.get("OPSCENTER_TZ") or "UTC")
    except Exception:  # noqa: BLE001
        return ZoneInfo("UTC")


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8")
    except OSError:
        return ""


def load_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default if default is not None else {}


def _int_env(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def _freeze_sync(status_path, now_utc=None):
    """How fresh the freeze mirror is, from the freeze sync status file ({"checked_at", "last_ok", "ok", "error"}).
    None when no sync has ever written one (nothing is shown). stale is true when the last run failed or the last
    good read is older than OPSCENTER_FREEZE_SYNC_STALE_H hours (default 36), so a job that stopped or a lapsed
    sign-in shows on the header instead of a quiet old calendar. A missing or unreadable last_ok is stale."""
    st = load_json(status_path, None)
    if not isinstance(st, dict) or not st:
        return None
    try:
        last_ok = dt.datetime.fromisoformat(str(st.get("last_ok")).replace("Z", "+00:00"))
        now = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(
            last_ok.tzinfo or dt.timezone.utc
        )
        old = (now - last_ok).total_seconds() > _int_env("OPSCENTER_FREEZE_SYNC_STALE_H", 36) * 3600
    except (TypeError, ValueError):
        old = True  # no good read on record (fail closed)
    failed = st.get("ok") is False
    return {
        "checked_at": st.get("checked_at"),
        "last_ok": st.get("last_ok"),
        "ok": not failed,
        "error": str(st.get("error"))[:300] if failed and st.get("error") else None,
        "stale": failed or old,
    }


def freeze_status(p, now_utc=None, sync_status=None):
    """Current and next change-freeze window from the freeze file ({"timezone", "windows": [{name, start, end,
    exception, kind?}], "synced"}). Window times are wall clock in the file's zone (default UTC);
    freeze_stamp.py reads them, and `unreadable` names the windows it cannot. A window of kind
    go-live is not a freeze: it goes to `go_live` (awareness) and never moves in_freeze, current or next. When the
    freeze sync status file exists (sync_status, else OPSCENTER_FREEZE_SYNC_STATUS, else freeze-sync-status.json
    beside the freeze file) the answer also carries `sync` (see _freeze_sync). With no status file the answer has no
    `sync` key. now_utc is for tests."""
    cf = load_json(p, {})
    try:
        zone = ZoneInfo(cf.get("timezone") or "UTC")
    except Exception:  # noqa: BLE001
        zone = ZoneInfo("UTC")
    now = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(zone).replace(tzinfo=None)
    current, upcoming = None, None
    go_live, unreadable = [], []
    windows = cf.get("windows") or []
    for w in sorted(
        (w for w in windows if isinstance(w, dict)), key=lambda w: str(w.get("start") or "")
    ):
        try:
            start, end = freeze_stamp.read_window(w, zone)
        except ValueError:
            unreadable.append(freeze_stamp.window_name(w))
            continue
        # A go-live is awareness, never a freeze: it is listed on its own and takes no part in current, next or in_freeze.
        if freeze_stamp.is_go_live(w):
            if (end or start) >= now:
                go_live.append(
                    {
                        "name": w.get("name"),
                        "start": w["start"],
                        "end": w.get("end"),
                        "days_out": max(0, (start.date() - now.date()).days),
                    }
                )
            continue
        rec = {
            "name": w.get("name"),
            "start": w["start"],
            "end": w.get("end"),
            "exception": w.get("exception"),
        }
        if start <= now and (end is None or now <= end):
            current = rec
        elif start > now and upcoming is None:
            upcoming = {**rec, "days_out": (start.date() - now.date()).days}
    out = {
        "in_freeze": current is not None,
        "current": current,
        "next": upcoming,
        "go_live": go_live[:5],
        "unreadable": unreadable,
        "synced": cf.get("synced") or (cf.get("source_workbook") or {}).get("last_synced"),
    }
    status = (
        sync_status
        or os.environ.get("OPSCENTER_FREEZE_SYNC_STATUS")
        or Path(p).parent / "freeze-sync-status.json"
    )
    sync = _freeze_sync(status, now_utc)
    if sync is not None:
        out["sync"] = sync
    return out


# The schedule the collectors and the analysis are expected to keep (OPSCENTER_SCHEDULE). The server owns the rule, so a
# page only shows the verdict and a quiet weekend or night never reads as a failure. A lapse is a last read older than the
# newest slot that had a full grace period to finish, with one more slot of grace.


def schedule():
    """The parsed OPSCENTER_SCHEDULE, or None when it is unset or not usable (a note is printed for a bad one).
    Keys: tz (default UTC), days (weekday numbers, Monday 0, default 0-4), from and to (hours, default 0 and 24, the
    window is from <= hour < to), slot_min (10), grace_min (30), synth_stale_min (120)."""
    raw = os.environ.get("OPSCENTER_SCHEDULE")
    if not raw:
        return None
    try:
        c = json.loads(raw)
        if not isinstance(c, dict):
            raise ValueError("not an object")
        days = c.get("days", [0, 1, 2, 3, 4])
        lo, hi = int(c.get("from", 0)), int(c.get("to", 24))
        if not (
            isinstance(days, list)
            and days
            and all(isinstance(d, int) and 0 <= d <= 6 for d in days)
        ):
            raise ValueError("days must be a list of weekday numbers 0 to 6")
        if not 0 <= lo < hi <= 24:
            raise ValueError("from and to must satisfy 0 <= from < to <= 24")
        return {
            "zone": ZoneInfo(c.get("tz") or "UTC"),
            "days": sorted(set(days)),
            "from": lo,
            "to": hi,
            "slot_min": int(c.get("slot_min", 10)),
            "grace_min": int(c.get("grace_min", 30)),
            "synth_stale_min": int(c.get("synth_stale_min", 120)),
        }
    except Exception as e:  # noqa: BLE001 - a bad schedule turns the verdicts off, it never breaks the board
        print(f"OPSCENTER_SCHEDULE ignored: {e}")
        return None


def _in_window(t, sch):
    return t.weekday() in sch["days"] and sch["from"] <= t.hour < sch["to"]


def last_expected_read(now_utc, sch):
    """The newest moment in the schedule that is at least grace_min old, as an aware datetime in the schedule zone."""
    t = now_utc.astimezone(sch["zone"]) - dt.timedelta(minutes=sch["grace_min"])
    end = {"hour": sch["to"] - 1, "minute": 59, "second": 0, "microsecond": 0}
    for _ in range(15):
        if _in_window(t, sch):
            return t
        if t.weekday() in sch["days"] and t.hour >= sch["to"]:
            t = t.replace(**end)
        else:
            t = (t - dt.timedelta(days=1)).replace(**end)
    return t


def _aware(stamp):
    """The stamp as an aware datetime (no zone means UTC), or None when it is missing or unreadable."""
    try:
        got = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return got if got.tzinfo else got.replace(tzinfo=dt.timezone.utc)


def monitor_lapsed(updated, now_utc=None, sch=None):
    """True when a collector missed its schedule, False when it kept it, None when there is no schedule. A missing or
    unreadable stamp is a lapse (fail closed)."""
    sch = sch or schedule()
    if sch is None:
        return None
    read_at = _aware(updated)
    if read_at is None:
        return True
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    return read_at < last_expected_read(now_utc, sch) - dt.timedelta(minutes=sch["slot_min"])


def synth_stale(generated, now_utc=None, sch=None):
    """True when the analysis is older than synth_stale_min inside the schedule window (days and hours). Outside the
    window nothing is expected to run, so an old analysis is not a problem then. None when there is no schedule. A
    missing or unreadable stamp inside the window counts as stale (fail closed)."""
    sch = sch or schedule()
    if sch is None:
        return None
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    if not _in_window(now_utc.astimezone(sch["zone"]), sch):
        return False
    made = _aware(generated)
    if made is None:
        return True
    return now_utc - made > dt.timedelta(minutes=sch["synth_stale_min"])


def monitor_health(now_utc=None):
    """Last run time of each monitor named in OPSCENTER_MONITORS ([{"name", "path"}]). A monitor state writes its
    last run under "updated", and the legacy keys are read as a fallback. With OPSCENTER_SCHEDULE set each carries
    `lapsed` (monitor_lapsed). With none the answer is the name and the time only."""
    sch = schedule()
    try:
        listed = json.loads(os.environ.get("OPSCENTER_MONITORS") or "[]")
    except ValueError:
        listed = []
    out = []
    for m in listed if isinstance(listed, list) else []:
        if not isinstance(m, dict) or not m.get("path"):
            continue
        d = load_json(m["path"])
        updated = d.get("updated") or d.get("last_check_utc") or d.get("updated_utc")
        rec = {"name": m.get("name") or Path(m["path"]).stem, "updated": updated}
        if sch is not None:
            rec["lapsed"] = monitor_lapsed(updated, now_utc, sch)
        out.append(rec)
    return out


def ac_fingerprint(item):
    """Stable id for an action item so Resolve/Ignore survives rebuilds even
    when the LLM rewords the title or regroups the related tickets. Basis, in
    priority order:
      1. explicit item["key"] (a stable slug the cron sets per underlying issue)
      2. the PRIMARY ref (first ref as emitted, uppercased) - anchoring on the
         one ticket the item is really about survives the cron adding or
         dropping *related* refs run to run (e.g. [CHN-4139] one run,
         [CHN-4139,CHN-4037,CHN-4071] the next both anchor on CHN-4139)
      3. the title with volatile counter tokens removed (bare digits and
         "day N" / "occurrence N" style counters) so "day 14+ unshipped" and
         "day 15+ unshipped" collapse to one id
    MUST stay byte-identical to the fingerprint spec in the Action Center
    analysis cron prompt and documented in action-suppressions.json.
    """
    import hashlib

    key = str(item.get("key", "")).strip().lower()
    if key:
        basis = "key:" + key
    else:
        refs = [str(r).upper().strip() for r in item.get("refs", []) if r]
        if refs:
            basis = "ref:" + refs[0]
        else:
            title = (item.get("title", "")).lower()
            # drop counter tokens ("day 14", "occurrence 15", "occ 3", "#7")
            title = re.sub(
                r"\b(day|occurrence|occ|attempt|round|iteration|week|hour|hr|instance|count|no|number|#)\s*#?\d+\b",
                "",
                title,
            )
            title = re.sub(r"[^a-z ]", "", title)  # strips remaining digits + punct
            title = re.sub(r"\s+", " ", title).strip()
            basis = "title:" + title
    return "ac_" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]


def routing_summary():
    """Counts the Action Center shows next to its list: rules in force, candidates the
    collector considered, routed away, and the analysis's own drop reasons."""
    rules = load_json(STATE / "dashboard" / "ac-routing.json", {}).get("rules", [])
    rep = load_json(STATE / "dashboard" / "ac-routing-report.json", {})
    return {
        "rules": sum(1 for r in rules if not r.get("disabled")),
        "considered": rep.get("considered", 0),
        "routed_away": len(rep.get("routed_away", [])),
        "report_utc": rep.get("generated_utc"),
        "collector_errors": rep.get("errors", []),
        "unregistered": rep.get("unregistered", []),
    }


def close_finished_auto_items(items):
    """Drop (and retire in the automation store) auto- items whose linked PRs are all merged and linked tickets
    all done. The ref check (the OPSCENTER_REF_STATUS plug-in) never closes an item with no resolvable ref or on a
    failed read, and any error here keeps the board whole (unknown never hides). With no plug-in nothing closes."""
    try:
        ref_status = collect.plugin("OPSCENTER_REF_STATUS")
        if ref_status is None:
            return items
        automation_actions = collect.automation()
        verdict = ref_status.finished(items)
        if not verdict:
            return items
        kept = []
        for it in items:
            why = verdict.get(it.get("key"))
            if why is None:
                kept.append(it)
                continue
            key = str(it["key"])
            automation_actions.close_item(
                key[len(automation_actions.PREFIX) :], "closed by the live ref check: " + why
            )
            print(f"auto card closed: {key} ({why})")
        return kept
    except Exception as e:  # noqa: BLE001 - any failure keeps the board whole
        print(f"auto card close skipped: {e}")
        return items


ANALYSIS_ALERT_ID = "ac-analysis-rejected"  # shown on the board as auto-ac-analysis-rejected


def settle_analysis(dash):
    """Enforce the item contract on the analysis job's file before anything else reads it.

    The job writes one file (action-center.json). contract.settle validates it (required
    fields, priority values, every must-consider candidate covered or dropped). A file that fails
    is swapped for the last good one, so the board keeps its last good items, and one Action
    Center item (automation_actions, the same alert path the failing crons use) names the errors.
    The item closes itself when a later file passes. Returns the verdict for the board summary.
    Any failure of the check itself is reported on the board data and never hides the board."""
    try:
        import contract

        verdict = contract.settle(dash)
    except Exception as e:  # noqa: BLE001 - the board stays whole, the summary says the check did not run
        print(f"analysis contract check did not run: {e}")
        return {"status": "error", "errors": [str(e)], "coverage_checked": False, "streak": 0}
    try:
        automation_actions = collect.automation()
        if verdict["status"] in ("rejected", "unchanged") and verdict["errors"]:
            shown = "; ".join(verdict["errors"][:5]) + (
                " and %d more" % (len(verdict["errors"]) - 5) if len(verdict["errors"]) > 5 else ""  # noqa: UP031
            )
            automation_actions.raise_item(
                ANALYSIS_ALERT_ID,
                title="The Action Center analysis was rejected",
                why="The last analysis file failed the item contract (%d rejections in a row), so the board is still on the last good analysis. Errors: %s"  # noqa: UP031
                % (verdict["streak"], shown),
                action="The next run retries on its own (20 minutes, then at most every 4 hours after 3 in a row). The rejected file is kept as action-center.rejected.json in the dashboard folder.",
                priority="high",
                owner=collect.cfg()["owner_name"],
                source="Action Center analysis",
            )
            print(f"analysis rejected: {shown}")
        elif verdict["status"] == "accepted":
            automation_actions.close_item(
                ANALYSIS_ALERT_ID, "A later analysis passed the item contract."
            )
    except Exception as e:  # noqa: BLE001 - the alert is best effort, the rejection already held the board
        print(f"analysis rejection alert not raised: {e}")
    return verdict


def load_action_center(p):
    """Load action-center.json and stamp each item with its stable fingerprint
    so the app can persist Resolve/Snooze/Ignore decisions client-side. Also
    merges the owner's open 1:1 agenda actions (key oo-<id>) so anything that needs the owner
    is on the Action Center, linked back to the person's 1:1."""
    contract = settle_analysis(Path(p).parent)
    ac = load_json(p, {})
    sch = schedule()
    if sch is not None:
        ac["synth_stale"] = synth_stale(ac.get("generated_utc"), sch=sch)
    ac["contract"] = {k: contract[k] for k in ("status", "errors", "coverage_checked", "streak")}
    items = ac.setdefault("items", []) or []
    # Items the ops center raises by itself (1:1 agenda oo-, files file-, automations auto-), deterministic, merged
    # once each by key. A source that fails is reported and skipped.
    people = collect.plugin("OPSCENTER_PEOPLE") if os.environ.get("OPSCENTER_PEOPLE") else None
    sources = (
        [people] if people and hasattr(people, "agenda_action_items") else []
    ) + collect.board_sources()
    for mod in sources:
        try:
            if hasattr(mod, "harvest_feeds"):
                mod.harvest_feeds()
            fn = getattr(mod, "action_items", None) or mod.agenda_action_items
            have = {str(i.get("key", "")).lower() for i in items}
            for extra in fn():
                if extra["key"].lower() not in have:
                    items.append(extra)
        except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"items from {getattr(mod, '__name__', '?')} merge skipped: {e}")
    # An auto- card closes itself once every PR and ticket it names is finished.
    items[:] = close_finished_auto_items(items)
    # Routing is data: the same ac-routing.json rules the collector applies to
    # candidates decide which items stay. This replaced hardcoded filters.
    # A missing or broken routing file keeps every item visible (unknown never hides).
    ac["routing"] = routing_summary()
    try:
        import routing

        items[:], away = routing.filter_items(items, routing.load())
        ac["routing"]["items_routed_away"] = away
        ac["routing"]["routed_away"] += len(away)
    except Exception as e:  # noqa: BLE001 - any failure keeps the board whole
        ac["routing"]["error"] = "routing not applied: %s" % e  # noqa: UP031
        print(f"routing filter skipped: {e}")
    ac["items"] = items
    for it in items:
        it["fp"] = ac_fingerprint(it)
    # A re-keyed or reworded repeat of something the owner resolved, ignored or snoozed takes that decision's
    # fp, so the owner's Ignore holds when the analysis drifts the key (handled.py). A broken
    # handled store keeps every item visible (unknown never hides).
    try:
        import handled as handled_mod

        decisions = load_json(STATE / "dashboard" / "action-handled.json", {}).get("handled", {})
        # Source evidence (newest message per cid) decides whether a repeat is a real
        # recurrence, and first-seen keeps a second ask already on the board from aliasing.
        evidence = handled_mod.evidence_from_report(
            load_json(STATE / "dashboard" / "ac-routing-report.json", None)
        )
        first_seen = load_json(STATE / "dashboard" / "ac-first-seen.json", {}).get("first_seen", {})
        ac["aliased"] = [
            {"fp": old, "to": new, "reason": why}
            for old, new, why in handled_mod.alias_items(
                items, decisions, evidence=evidence, first_seen=first_seen
            )
        ]
    except Exception as e:  # noqa: BLE001 - any failure keeps the board whole
        print(f"handled alias skipped: {e}")
    # When each item first reached the board, so age is data, not model prose.
    try:
        import fcntl

        import first_seen

        store = STATE / "dashboard" / "ac-first-seen.json"
        lock = collect.AGENT_HOME / "cache" / "ac-first-seen.lock"  # outside the repo
        lock.parent.mkdir(parents=True, exist_ok=True)
        with open(lock, "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            seen = first_seen.load(store)
            if first_seen.stamp(items, seen):
                first_seen.save(store, seen)
    except Exception as e:  # noqa: BLE001 - a broken store leaves the column blank
        print(f"first-seen stamp skipped: {e}")
    # Who on the owner's team is out today and soon, shown above the list (plug-in, optional).
    try:
        away = collect.plugin("OPSCENTER_TEAM_AWAY")
        ac["team_away"] = away.snapshot() if away else {"people": []}
    except Exception as e:  # noqa: BLE001 - the strip says unknown, the board stays whole
        ac["team_away"] = {"error": "team availability not loaded: %s" % e, "people": []}  # noqa: UP031
    return ac


def bundle_lock_path():
    return Path(os.environ.get("OPSCENTER_BUNDLE_LOCK") or STATE / "dashboard" / ".bundle.lock")


def take_lock(wait_s=0):
    """One bundler at a time (a refresh tick, a live state watch and a card action can all start one). Returns the
    open lock file, or None when another run holds it and wait_s ran out. A host with no fcntl runs unlocked and
    gets a dummy that closes."""
    try:
        import fcntl
    except ImportError:
        return open(os.devnull)  # noqa: SIM115 - the caller closes it
    path = bundle_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+")  # noqa: SIM115 - held open for the lock, closed by the caller
    end = time.time() + wait_s
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            if time.time() >= end:
                fh.close()
                return None
            time.sleep(0.5)


def write_if_changed(path, text):
    """Atomic write (temp file, then rename) and no write at all when the content is the same, so a reader never
    sees half a file and a watcher sees no change for an unchanged dataset. True when written."""
    path = Path(path)
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return True


def main(argv=None):
    """Compose and write the data files. One run at a time: a second run exits at once (or waits up to
    OPSCENTER_BUNDLE_WAIT_S with --wait) and writes nothing."""
    argv = sys.argv[1:] if argv is None else argv
    lock = take_lock(_int_env("OPSCENTER_BUNDLE_WAIT_S", 60) if "--wait" in argv else 0)
    if lock is None:
        print("bundle skipped: another run holds the lock")
        return 0
    try:
        return _bundle()
    finally:
        lock.close()


def _bundle():
    for d in OUT_DIRS:
        d.mkdir(parents=True, exist_ok=True)
    # Keep the 1:1 topic ledger current even when no browser is open (people plug-in, pure parsing).
    try:
        people = collect.plugin("OPSCENTER_PEOPLE")
        if people is not None and hasattr(people, "harvest"):
            people.harvest(force=True)
    except Exception as e:  # noqa: BLE001
        print(f"people harvest skipped: {e}")

    now = dt.datetime.now(dt.timezone.utc)
    local = now.astimezone(_tz())
    manifest = {
        "generated_utc": now.isoformat(),
        "generated_et": local.strftime("%a %Y-%m-%d %I:%M %p ") + (local.tzname() or "UTC"),
    }
    datasets = {
        "manifest.json": manifest,
        "action-center.json": load_action_center(STATE / "dashboard" / "action-center.json"),
        "freeze.json": freeze_status(STATE / "change-freeze.json"),
        "monitors.json": {"monitors": monitor_health()},
    }
    try:
        extra = json.loads(os.environ.get("OPSCENTER_BUNDLE_DATASETS") or "{}")
    except ValueError:
        extra = {}
    for fname, src in (extra if isinstance(extra, dict) else {}).items():
        datasets[str(fname)] = load_json(src)
    written = 0
    for out in OUT_DIRS:
        for fname, data in datasets.items():
            if write_if_changed(out / fname, json.dumps(data, indent=2)):
                written += 1
    print(f"bundled {len(datasets)} datasets x {len(OUT_DIRS)} targets ({written} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
