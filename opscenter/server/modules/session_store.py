"""
session_store.py
Purpose: The agent runtime's session database as an optional slot: how big it is, how fast it grows, what a compaction would give back, what
         is using it now, and one action that compacts it. A compaction stops the runtime until it ends, so the consumer does the work in a
         process of its own. The core owns the routes, the confirm, the refusals and the answer to a failed read.
Date:    2026-12-30

Opt in:  OPSCENTER_SESSION_STORE_PROVIDER  `path/to/file.py:ClassName` with
           status() -> dict          the fields below, every one optional except can_compact
           compact(by, reason)       starts the compaction detached and returns. It must bring the runtime back even when the compaction fails
           authorize(headers, action, key)   optional, for sessionstore.read and sessionstore.compact. When present it decides
Status:  {label, db_bytes, wal_bytes, free_bytes, need_bytes, layout_note, expected: {bytes, note}, estimate: {seconds, basis, note},
          warnings: [{kind, text}], busy: [{kind, label}], running: {since, label} | null, history: [{date, db_bytes}],
          last: {at, ok, seconds, before_bytes, after_bytes, returned_bytes, why} | null, can_compact, disabled_reason}
Safety:  reading never writes. A compaction needs confirm true, comes only from a client on the host itself (no proxy header), is refused while
         one runs or was started in the last START_GRACE_S seconds, and is refused unless a fresh status says can_compact is true.
         A status that cannot be read is an error with can_compact false, never an empty healthy card.
Routes:  GET  /api/session-store            the status, cached for CACHE_S seconds
         POST /api/session-store/compact    {confirm: true}
"""

from __future__ import annotations

import threading
import time

import optional_provider as op

CACHE_S = 20
START_GRACE_S = 60
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "via")

_lock = threading.Lock()
_state = {"at": None, "data": None, "started": None}


class Refused(Exception):
    """A request that cannot be honoured. status is the HTTP code the route answers with."""

    def __init__(self, msg, status=409):
        super().__init__(msg)
        self.status = status


def reset():
    """Forget the cached status and the last start (tests)."""
    with _lock:
        _state.update(at=None, data=None, started=None)


def _unreadable(why):
    why = str(why)[:300] or "no reason given"
    return {
        "error": why,
        "can_compact": False,
        "disabled_reason": f"Status unreadable: {why[:120]}",
    }


def _read(provider):
    fn = op.method(provider, "status")
    if fn is None:
        return _unreadable("the provider has no status()")
    try:
        got = fn()
    except Exception as exc:  # noqa: BLE001  consumer code: whatever it raises is an error on the card
        return _unreadable(f"{type(exc).__name__}: {exc}")
    if not isinstance(got, dict):
        return _unreadable("the provider's status() did not return an object")
    if got.get("error"):
        return _unreadable(got["error"])
    out = dict(got)
    out["can_compact"] = got.get("can_compact") is True and not got.get("running")
    if got.get("running"):
        out["disabled_reason"] = "A compaction is already running"
    elif not out["can_compact"]:
        out["disabled_reason"] = (
            got.get("disabled_reason") or "The provider does not allow a compaction now"
        )
    return out


def status(provider, fresh=False):
    now = time.monotonic()
    with _lock:
        if not fresh and _state["at"] is not None and now - _state["at"] < CACHE_S:
            return _state["data"]
    data = _read(provider)
    if "error" not in data:
        with _lock:
            _state.update(at=now, data=data)
    return data


def compact(provider, payload, by="ops-center"):
    if (payload or {}).get("confirm") is not True:
        raise Refused("a compaction stops the agent runtime, so confirm must be true", 400)
    fn = op.method(provider, "compact")
    if fn is None:
        raise Refused("the provider has no compact()", 501)
    st = status(provider, fresh=True)
    if not st["can_compact"]:
        raise Refused(st["disabled_reason"])
    now = time.monotonic()
    with _lock:
        if _state["started"] is not None and now - _state["started"] < START_GRACE_S:
            raise Refused("a compaction was just started")
        _state["started"] = now
    try:
        fn(by, "Compact the session database from the Ops Center")
    except Exception as exc:  # noqa: BLE001  consumer code: a failed start is an answer, not a crash
        with _lock:
            _state["started"] = None
        raise Refused(
            f"the compaction did not start: {type(exc).__name__}: {str(exc)[:160]}", 502
        ) from exc
    with _lock:
        _state.update(at=None, data=None)
    return dict(
        st, started=True, can_compact=False, disabled_reason="A compaction was just started"
    )


def _loopback_only(headers):
    if {str(k).lower() for k in (headers or {})} & set(PROXY_HEADERS):
        raise Refused("a compaction can be started on the host itself only", 403)


def register(r, provider):
    def guard(action, fn):
        def run(q):
            who = "ops-center"
            try:
                if op.method(provider, "authorize"):
                    who = op.actor_of(q.headers, provider, action)
                return fn(q, who)
            except PermissionError as exc:
                return 403, {"error": str(exc)}
            except Refused as exc:
                return exc.status, {"error": str(exc)}

        return run

    def get(q, who):
        return status(provider)

    def start(q, who):
        _loopback_only(q.headers)
        return compact(provider, q.payload(), who)

    r.add("GET", "/api/session-store", guard("sessionstore.read", get), name="session_store.get")
    r.add(
        "POST",
        "/api/session-store/compact",
        guard("sessionstore.compact", start),
        name="session_store.compact",
    )
