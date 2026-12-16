"""
freeze_bypass_routes.py
Purpose: The thin route layer over the human freeze bypass engine (lanes/freeze_bypass.py): read what is bypassed, bypass one pull request for the
         current freeze window, or bypass all of the owner's own pull requests until the next midnight, and take either back. The engine owns the
         override store, the expiry and the fail closed read. This module adds the routes and the writer rules, nothing else. It is registered only
         when a consumer names a provider, so with none there is no route and no store file.
Date:    2026-12-16
Provider (`OPSCENTER_FREEZE_BYPASS_PROVIDER=path/to/file.py:ClassName`, every method optional):
         authorize(headers, action, key) -> actor | falsy     actions freeze.read and freeze.write, the null default refuses everything
         read_pr(key) -> {state, author, head}                 the code host read for one pull request key, the null default qualifies none
         self_login -> str                                     whose pull requests qualify, the null default qualifies none
         freeze_file() -> path                                 the plain windows file, the default is the engine's (`OWNPR_FREEZE_FILE`)
Routes:  GET  /api/freeze-bypass       {in_freeze, window, all: {on, until}, prs}
         POST /api/freeze-bypass/pr    {key, on, confirm: true, dry_run?}   one pull request, this window only
         POST /api/freeze-bypass/all   {on, confirm: true, dry_run?}        all own pull requests until the next local midnight, capped at the window end
Rules:   every write needs `confirm: true`. `dry_run: true` answers what would be written and writes nothing. A write is read back from the store and
         a switch that did not take is a 502, never a quiet success. Only an open pull request of `self_login` qualifies. A 4xx reason from the
         store reaches the caller as (status, body).
"""

import re
import sys
from pathlib import Path

import optional_provider as op

HERE = Path(__file__).resolve().parent
LANES = str(HERE.parent.parent / "lanes")
if LANES not in sys.path:
    sys.path.insert(0, LANES)

import freeze_bypass as engine  # noqa: E402
import override_store as ov  # noqa: E402

KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}#\d{1,7}$")


def _freeze_file(provider):
    fn = op.method(provider, "freeze_file")
    return fn() if fn else None


def _store(provider):
    return engine.make_store(
        read_pr=op.method(provider, "read_pr"),
        self_login=str(getattr(provider, "self_login", "") or ""),
    )


def _fail(status, message):
    return status, {"error": message}


def _need_confirm(body):
    if body.get("confirm") is not True:
        return _fail(400, "confirm: true is required")
    if not isinstance(body.get("on"), bool):
        return _fail(400, "on must be true or false")
    return None


def read(provider):
    return engine.status(_store(provider), _freeze_file(provider))


def _would(on, what, window):
    return {
        "dry_run": True,
        "would": "bypass" if on else "take back",
        "what": what,
        "window": (window or {}).get("id"),
    }


def set_pr(provider, who, body):
    bad = _need_confirm(body)
    if bad:
        return bad
    key = body.get("key")
    if not isinstance(key, str) or not KEY.match(key):
        return _fail(400, "key must look like repo#123")
    on, ff = body["on"], _freeze_file(provider)
    window = engine.active_window(ff)
    if on and not window:
        return _fail(409, "No change freeze is on, so there is nothing to bypass.")
    head = None
    if on:
        read_pr = op.method(provider, "read_pr")
        if read_pr is None:
            return _fail(
                409, "no pull request read is configured, so no single pull request can be bypassed"
            )
        try:
            head = (read_pr(key) or {}).get("head")
        except Exception as exc:  # noqa: BLE001 - a failed code host read fails closed
            return _fail(502, f"could not read {key}: {type(exc).__name__}")
    if body.get("dry_run") is True:
        return _would(on, key, window)
    try:
        out = engine.set_pr(key, on, who=who, head=head, store=_store(provider), freeze_file=ff)
    except ov.OverrideRefused as exc:
        return _fail(exc.code, str(exc))
    if (key in out["prs"]) != on:
        return _fail(502, "the change was not read back from the store, treat it as not applied")
    return out


def set_all(provider, who, body):
    bad = _need_confirm(body)
    if bad:
        return bad
    on, ff = body["on"], _freeze_file(provider)
    window = engine.active_window(ff)
    if on and not window:
        return _fail(409, "No change freeze is on, so there is nothing to bypass.")
    if body.get("dry_run") is True:
        return _would(on, "all own pull requests", window)
    try:
        out = engine.set_all(on, who=who, store=_store(provider), freeze_file=ff)
    except ov.OverrideRefused as exc:
        return _fail(exc.code, str(exc))
    if out["all"]["on"] != on:
        return _fail(502, "the change was not read back from the store, treat it as not applied")
    return out


def register(r, provider):
    def guard(action, fn):
        def run(q):
            who = op.actor_of(q.headers, provider, action)
            return fn(q, who)

        return run

    r.add(
        "GET",
        "/api/freeze-bypass",
        guard("freeze.read", lambda q, who: read(provider)),
        name="freeze_bypass.get",
    )
    r.add(
        "POST",
        "/api/freeze-bypass/pr",
        guard("freeze.write", lambda q, who: set_pr(provider, who, q.payload())),
        name="freeze_bypass.pr",
    )
    r.add(
        "POST",
        "/api/freeze-bypass/all",
        guard("freeze.write", lambda q, who: set_all(provider, who, q.payload())),
        name="freeze_bypass.all",
    )
