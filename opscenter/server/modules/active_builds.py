"""
active_builds.py
Purpose: The active builds feed (a provider slot, read only): agent work that is running, stuck, failed or finished, so the Action Center can show
         what is being built and what needs a look. The consumer owns where the sessions come from (an agent runner's own database, a queue, a
         service) and how it knows one is alive. The core owns the row shape, the state vocabulary, the limits and the route. Nothing here starts
         or stops anything by itself: the Stop action is a separate route that exists only when the provider can stop (below).
Date:    2026-11-20
Notes:   Opt in: with no provider (`OPSCENTER_BUILDS_PROVIDER` unset) there is no route and the panel is hidden. Unlike the docs drift feed this
         is never cached: a build shown as running after it died is the wrong answer, so every GET asks the provider, under a short limit.
         A source that fails or is slow is reported as an error with no rows. It is never shown as an empty list, because "nothing is running"
         and "I could not tell" are different answers.

Provider (`path/to/file.py:ClassName`):
         active_builds(now) -> [<build>]                            the sessions as the consumer sees them, any order
         authorize(headers, action, key) -> actor | falsy           action active-builds.read; the null default refuses everything
Build:   {id, title, state, started, finished?, activity?, activity_at?, outcome?, url?, kind?, lane?, pr?}
         lane: the repo lane or area the work belongs to (up to 40 characters), for the Lane select of the Live tab. Absent is null, never guessed.
         state: running | stuck | failed | finished     An unknown state is kept and drawn neutral. `started` and the other times are epoch
         seconds or an ISO string with an offset. `url` is shown only when it is an http or https link.
         pr: {number, url?, state?, red?}   the pull request that carries the work. number is a positive whole number, state is open,
         merged or closed (anything else is dropped, never called open), red is the count of failing checks (a missing count stays
         missing, it is never turned into zero), url follows the same http or https rule. A malformed block is no block.
Stop:    stop_build(id) -> {signalled: [pid], errors: [text]}      optional. Present it and POST /api/active-builds/stop exists, absent and
         the route is a 404 and no row is ever drawn stoppable. authorize(headers, "active-builds.stop", id) must grant it, the read action
         never does. The provider stops by recorded process id only (procstop.py is the helper), never by a name pattern.
         A row may carry `stoppable: true`, set by the provider for a build it can stop. Only a running or stuck row can be stopped.
Summary: {fetched_utc, counts: {running, stuck, failed, finished, total}, builds (at most 50, newest first), truncated, error}
Route:   GET /api/active-builds
         POST /api/active-builds/stop {id, dry_run?, confirm?, approval?}    dry run unless dry_run is false. See `stop`.
API:     summarize(builds, now=None)  read(provider, now=None)  register(registry, provider)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
import time

import optional_provider as op
import paths

MAX_BUILDS = 50
MAX_TEXT = 200
MAX_RED = 999
PR_STATES = ("open", "merged", "closed")
TIMEOUT_SECONDS = 8
STATES = ("running", "stuck", "failed", "finished")
STOPPABLE_STATES = ("running", "stuck")
SETTLE_SECONDS = 5.0
SETTLE_STEP = 0.25
AUDIT_FILE = "active-builds-stop.jsonl"
_stop_lock = threading.Lock()


def _clip(value, limit=MAX_TEXT):
    text = " ".join(str(value).split()) if value is not None else ""
    return text[:limit]


def _when(value):
    """An epoch number or an ISO string with an offset, as epoch seconds. Anything else is None, never a guess."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str) and value.strip():
        try:
            parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.timestamp()
    return None


def _safe_url(value):
    text = _clip(value, 400)
    return text if text.startswith(("https://", "http://")) else None


def _whole(value):
    """A whole number from a real number type. A boolean, a string, a float with a fraction, NaN and infinity are not numbers here."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if (
        isinstance(value, float)
        and value == value
        and value not in (float("inf"), float("-inf"))
        and value == int(value)
    ):
        return int(value)
    return None


def _pr(raw):
    """The pull request block, or None. Each part is checked alone, so one bad part never takes the others down with it."""
    if not isinstance(raw, dict):
        return None
    number = _whole(raw.get("number"))
    if number is None or number <= 0:
        return None
    state = _clip(raw.get("state"), 20).lower() if isinstance(raw.get("state"), str) else ""
    red = _whole(raw.get("red"))
    return {
        "number": number,
        "url": _safe_url(raw.get("url")),
        "state": state if state in PR_STATES else None,
        "red": min(red, MAX_RED) if red is not None and red >= 0 else None,
    }


def _build(raw):
    if not isinstance(raw, dict) or raw.get("id") in (None, ""):
        return None
    state = _clip(raw.get("state"), 20).lower() or "running"
    return {
        "id": _clip(raw.get("id"), 80),
        "title": _clip(raw.get("title")) or "Untitled",
        "state": state,
        "started": _when(raw.get("started")),
        "finished": _when(raw.get("finished")),
        "activity": _clip(raw.get("activity")) or None,
        "activity_at": _when(raw.get("activity_at")),
        "outcome": _clip(raw.get("outcome")) or None,
        "url": _safe_url(raw.get("url")),
        "kind": _clip(raw.get("kind"), 40) or None,
        "lane": _clip(raw.get("lane"), 40) or None,
        "pr": _pr(raw.get("pr")),
        "stoppable": raw.get("stoppable") is True,
    }


def summarize(builds, now=None):
    """The rows a client draws: malformed ones dropped, newest first, capped, with the counts of what was seen before the cap."""
    now = now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp()
    rows = [b for b in (_build(x) for x in (builds if isinstance(builds, list) else [])) if b]
    counts = {s: 0 for s in STATES}
    for b in rows:
        if b["state"] in counts:
            counts[b["state"]] += 1
    counts["total"] = len(rows)
    rows.sort(key=lambda b: b["activity_at"] or b["started"] or 0, reverse=True)
    return {
        "fetched_utc": dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "counts": counts,
        "builds": rows[:MAX_BUILDS],
        "truncated": max(0, len(rows) - MAX_BUILDS),
        "error": None,
    }


def _failed(reason, now=None):
    out = summarize([], now)
    out["error"] = reason
    return out


def read(provider, now=None):
    """Ask the provider now, under a limit. A missing method, an exception or a slow source is an error with no rows."""
    fn = op.method(provider, "active_builds")
    if fn is None:
        return _failed("the provider has no active_builds method", now)
    box = {}

    def run():
        try:
            box["value"] = fn(
                now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp()
            )
        except Exception as exc:  # noqa: BLE001 a provider is consumer code, whatever it raises is a failed read and not a crash
            box["error"] = type(exc).__name__

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(TIMEOUT_SECONDS)
    if worker.is_alive():
        return _failed(f"the source did not answer within {TIMEOUT_SECONDS} s", now)
    if "error" in box:
        return _failed(f"the source failed ({box['error']})", now)
    value = box.get("value")
    if not isinstance(value, list):
        return _failed("the source did not return a list", now)
    return summarize(value, now)


def approval_of(row):
    """What an approval is bound to: the build as the person saw it. A restart, a new state or a new title changes it."""
    basis = json.dumps(
        [row["id"], row["title"], row["state"], row["started"], bool(row.get("stoppable"))]
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _audit(entry):
    """One JSON line per attempt in the state folder. A failed write goes to stderr and never hides the outcome."""
    try:
        f = paths.state_dir() / AUDIT_FILE
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
    except OSError as exc:
        import sys

        print(f"active-builds stop: audit line not written ({type(exc).__name__})", file=sys.stderr)


def _live_row(provider, key):
    """(row | None, error text | None) from a fresh read. An unreadable source is an error, never an absent build."""
    got = read(provider)
    if got["error"]:
        return None, got["error"]
    return next((b for b in got["builds"] if b["id"] == key), None), None


def stop(provider, headers, body, settle=SETTLE_SECONDS, step=SETTLE_STEP):
    """Stop one build. Returns (status, body). Fails closed at every step and signals nothing until the last.

    Order: authorise active-builds.stop for this id, read the source live (an unreadable source is a 502), find the build (404), refuse one
    that is not running or stuck or not marked stoppable (409), then a dry run unless dry_run is false, which names the build and gives an
    `approval` bound to the row as read now. A real stop needs the exact title typed as `confirm` and that approval, recomputed from a
    fresh read, so a row that changed since the person looked is refused (409, read again). Then the provider stops it. The result is
    read back: `stopped` is true only when the source no longer shows it running or stuck, never on the signal alone. One line is
    written to the audit file for every real attempt, and a second stop of an ended build sends nothing.
    """
    fn = op.method(provider, "stop_build")
    if fn is None:
        return 404, {"error": "stopping is not available"}
    payload = body if isinstance(body, dict) else {}
    key = payload.get("id")
    if not isinstance(key, str) or not key.strip():
        return 400, {"error": "id is required"}
    actor = op.actor_of(headers, provider, "active-builds.stop", key)
    dry = payload.get("dry_run") is not False
    with _stop_lock:
        row, err = _live_row(provider, key)
        if err:
            return 502, {"error": f"could not read the build source: {err}", "stopped": False}
        if row is None:
            return 404, {"error": "no such build", "stopped": False}
        if row["state"] not in STOPPABLE_STATES:
            return 409, {
                "error": f"that build already {row['state']}, nothing was sent",
                "stopped": False,
                "state": row["state"],
            }
        if not row["stoppable"]:
            return 409, {"error": "that build cannot be stopped from here", "stopped": False}
        approval = approval_of(row)
        plan = {
            "id": row["id"],
            "title": row["title"],
            "state": row["state"],
            "started": row["started"],
            "approval": approval,
        }
        if dry:
            return 200, {"dry_run": True, "would_stop": plan, "stopped": False}
        if payload.get("confirm") != row["title"]:
            return 400, {
                "error": "type the build title to confirm",
                "would_stop": plan,
                "stopped": False,
            }
        if payload.get("approval") != approval:
            return 409, {
                "error": "the build changed since it was reviewed, review it again",
                "would_stop": plan,
                "stopped": False,
            }
        entry = {
            "ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "actor": actor,
            "id": row["id"],
            "title": row["title"],
            "approval": approval,
        }
        try:
            sent = fn(key)
        except Exception as exc:  # noqa: BLE001 a provider is consumer code, whatever it raises is a failed stop and not a crash
            _audit({**entry, "outcome": "provider failed", "error": type(exc).__name__})
            return 502, {
                "error": f"the provider could not stop it ({type(exc).__name__})",
                "stopped": False,
            }
        sent = sent if isinstance(sent, dict) else {}
        pids = [
            p
            for p in (sent.get("signalled") or [])
            if isinstance(p, int) and not isinstance(p, bool)
        ]
        errors = [str(e)[:200] for e in (sent.get("errors") or [])][:5]
        deadline = time.monotonic() + settle
        stopped = None
        while True:
            after, rerr = _live_row(provider, key)
            stopped = None if rerr else after is None or after["state"] not in STOPPABLE_STATES
            if stopped or time.monotonic() >= deadline:
                break
            time.sleep(step)
        outcome = (
            "stopped" if stopped else "not confirmed" if stopped is False else "read back failed"
        )
        _audit({**entry, "outcome": outcome, "signalled": pids, "errors": errors})
        return 200, {
            "dry_run": False,
            "stopped": bool(stopped),
            "outcome": outcome,
            "signalled": pids,
            "errors": errors,
        }


def register(r, provider):
    def get(q):
        op.actor_of(q.headers, provider, "active-builds.read")
        return read(provider)

    r.add("GET", "/api/active-builds", get, name="active_builds.get")
    if op.method(provider, "stop_build") is not None:
        r.post(
            "/api/active-builds/stop",
            lambda q: stop(provider, q.headers, q.body),
            name="active_builds.stop",
        )
