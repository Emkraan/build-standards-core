"""
change_gate.py
Purpose: The owner's two levers on a change gate that lives outside the app: a switch that turns the gate's author exemption off for the owner's own pull
         requests, and a per head waiver that says one engineer pull request needs no change. The gate itself (a workflow on the code host) reads both and
         stays with the consumer. This module owns the guards, the read back and the log, over a code host that the consumer supplies as a provider.
         It is registered only when a consumer names a provider, so with none there is no route, no import and no file.
Date:    2026-12-16
Provider (`OPSCENTER_CHANGE_GATE_PROVIDER=path/to/file.py:ClassName`, every method optional, a missing one is a 501):
         gate_repo -> str                      the one repository the gate runs in (a request for any other is a 403)
         self_login -> str                     the owner's login, whose own pull requests are exempt and who may not waive their own
         gate_variable -> str                  the repository variable that is the switch (default CHANGE_GATE_OWNER_BYPASS)
         waiver_context -> str                 the commit status context of a waiver (default change-waiver)
         authorize(headers, action, key) -> actor | falsy      actions change_gate.read and change_gate.write, the null default refuses everything
         read_variable(repo, name) -> {exists, value}          raises when the answer cannot be trusted
         write_variable(repo, name, value, exists)             create or update, raises on failure
         read_pr(repo, number) -> {state, merged?, head, author}      live, never cached, it decides a write
         read_statuses(repo, sha) -> [{context, state, description, creator, updated_at}]   newest first, one per context
         write_status(repo, sha, state, context, description) -> {state, context, description, updated_at?}   the status as the host stored it
Routes:  GET  /api/change-gate                     {repo, bypass: {state on|off|unknown, on, value, error?, variable}}
         GET  /api/change-gate/waivers?heads=a,b   {waivers: {sha: {state active|revoked|none|unknown, reason, by, at, description}}}   at most 12 heads
         POST /api/change-gate/bypass              {on, confirm: true, dry_run?}
         POST /api/change-gate/waiver              {action set|revoke, pr, head_sha, reason?, confirm: true, dry_run?}
Rules:   Acting routes follow the writer rules: `confirm: true` on every write, `dry_run: true` runs every guard and writes nothing, the result is read back
         and a change that did not take is a 502, every failure answers closed (nothing is written when a read before the write failed).
         The switch: the variable is the toggle. The exact value `false` is off, absent or anything else is on. A value that differs from `false` only by
         case reads as unknown and is never guessed. A write happens only when the state changes.
         The waiver guards, set and revoke alike: the repository is the gate's, the pull request number is a positive integer, the head is 40 hex, the pull
         request is read live and is open, the head is its current head, and the author is not the owner. Setting also needs a typed reason of 8 or more
         characters after whitespace is tidied. The description is `Change not required: ` and the reason, at most 140 characters, cut with no ellipsis.
         A revoke is a newer `failure` status described `Change waiver revoked`. A waiver belongs to one head: a new push has a new head and no waiver.
         Only a `success` status written by the owner with the exact prefix counts as active.
Log:     <state>/dashboard/change-gate-log.jsonl, one line per successful change: at (UTC), action, who, repo, and the variable and value or the pr, head,
         reason and description. A failed log write is a warning on the answer, the change is already made.
"""

import datetime as dt
import json
import os
import re

import optional_provider as op
import stores

DEFAULT_VARIABLE = "CHANGE_GATE_OWNER_BYPASS"
DEFAULT_CONTEXT = "change-waiver"
PREFIX = "Change not required: "
REVOKED = "Change waiver revoked"
MAX_DESC = 140
MIN_REASON = 8
MAX_HEADS = 12
SHA = re.compile(r"[0-9a-f]{40}")


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _need(provider, name):
    fn = op.method(provider, name)
    if fn is None:
        raise Refused(f"the provider does not supply {name}", 501)
    return fn


def _attr(provider, name, default=""):
    v = getattr(provider, name, None)
    return str(v).strip() if isinstance(v, str) and v.strip() else default


def _repo(provider):
    repo = _attr(provider, "gate_repo")
    if not repo:
        raise Refused("the provider names no gate repository", 501)
    return repo


def _variable(provider):
    return _attr(provider, "gate_variable", DEFAULT_VARIABLE)


def _context(provider):
    return _attr(provider, "waiver_context", DEFAULT_CONTEXT)


def _self(provider):
    who = _attr(provider, "self_login").lower()
    if not who:
        raise Refused("the provider names no owner login", 501)
    return who


def _log_path():
    return stores.dash() / "change-gate-log.jsonl"


def _log(line):
    """Append one line. Returns a warning text when it could not be written, never raises."""
    try:
        p = _log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": _now(), **line}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return None
    except OSError as exc:
        return f"the change is made but the log line was not written: {type(exc).__name__}"


def _confirmed(body):
    if body.get("confirm") is not True:
        raise Refused("confirm must be true", 400)


# ---- the switch ------------------------------------------------------------------------------------------------


def _read_var(provider, repo):
    try:
        got = _need(provider, "read_variable")(repo, _variable(provider))
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001 - an unreadable switch is never a guess
        raise Refused(f"could not read the setting: {type(exc).__name__}", 502) from None
    if not isinstance(got, dict) or not isinstance(got.get("exists"), bool):
        raise Refused("could not read the setting: unreadable answer", 502)
    value = got.get("value")
    if got["exists"] and not isinstance(value, str):
        raise Refused("could not read the setting: unreadable answer", 502)
    return got["exists"], (value if got["exists"] else "")


def _shape(provider, exists, value):
    base = {"variable": _variable(provider), "value": value if exists else None, "error": None}
    if exists and value != "false" and value.strip().lower() == "false":
        return {
            **base,
            "state": "unknown",
            "on": None,
            "error": f"The variable holds {value!r}. Set it to exactly true or false.",
        }
    off = exists and value == "false"
    return {**base, "state": "off" if off else "on", "on": not off}


def read(provider):
    repo = _repo(provider)
    try:
        bypass = _shape(provider, *_read_var(provider, repo))
    except Refused as exc:
        bypass = {
            "state": "unknown",
            "on": None,
            "value": None,
            "variable": _variable(provider),
            "error": str(exc),
        }
    return {"repo": repo, "bypass": bypass}


def set_bypass(provider, who, body):
    _confirmed(body)
    on = body.get("on")
    if not isinstance(on, bool):
        raise Refused("on must be true or false", 400)
    repo = _repo(provider)
    exists, value = _read_var(provider, repo)  # a failed read refuses the write
    now_on = not (exists and value == "false")
    odd_case = exists and value != "false" and value.strip().lower() == "false"
    if on == now_on and not odd_case:
        return {**_shape(provider, exists, value), "repo": repo, "changed": False}
    want = "true" if on else "false"
    if body.get("dry_run") is True:
        return {
            "dry_run": True,
            "would": f"set {_variable(provider)} to {want}",
            "repo": repo,
            "changed": False,
        }
    try:
        _need(provider, "write_variable")(repo, _variable(provider), want, exists)
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise Refused(f"could not change the setting: {type(exc).__name__}", 502) from None
    warning = _log(
        {
            "action": "on" if on else "off",
            "who": who,
            "repo": repo,
            "variable": _variable(provider),
            "value": want,
            "created": not exists,
        }
    )
    shape = _shape(provider, *_read_var(provider, repo))
    if shape["state"] != ("on" if on else "off"):
        raise Refused(
            "the change was sent but the setting does not read back as expected, check it again",
            502,
        )
    out = {**shape, "repo": repo, "changed": True}
    if warning:
        out["warning"] = warning
    return out


# ---- the waiver ------------------------------------------------------------------------------------------------


def clean_reason(reason):
    text = " ".join(str(reason or "").split())
    if len(text) < MIN_REASON:
        raise Refused(f"a reason of at least {MIN_REASON} characters is required", 400)
    return text


def describe(reason):
    return (PREFIX + reason)[:MAX_DESC].rstrip()


def _view(state, **extra):
    return {"state": state, "reason": None, "by": None, "at": None, "description": None, **extra}


def waiver_of(statuses, context, owner):
    """The waiver of one head from its statuses (newest first). Active needs success, the owner's login and the exact prefix."""
    for s in statuses or []:
        if not isinstance(s, dict) or s.get("context") != context:
            continue
        desc = s.get("description") or ""
        creator = s.get("creator")
        who = (creator.get("login") if isinstance(creator, dict) else creator) or ""
        at = s.get("updated_at") or s.get("created_at")
        if s.get("state") == "success" and desc.startswith(PREFIX) and str(who).lower() == owner:
            return _view("active", reason=desc[len(PREFIX) :], by=who, at=at, description=desc)
        if s.get("state") == "failure":
            return _view("revoked", by=who or None, at=at, description=desc)
        return _view("none", by=who or None, at=at, description=desc)
    return _view("none")


def read_waivers(provider, heads):
    repo, owner, context = _repo(provider), _self(provider), _context(provider)
    fn = _need(provider, "read_statuses")
    wanted = [h for h in dict.fromkeys(heads) if isinstance(h, str) and SHA.fullmatch(h)]
    out = {}
    for sha in wanted[:MAX_HEADS]:
        try:
            out[sha] = waiver_of(fn(repo, sha), context, owner)
        except Exception as exc:  # noqa: BLE001 - a failed read shows unknown, never a guess
            out[sha] = _view("unknown", error=f"could not read the statuses: {type(exc).__name__}")
    for sha in wanted[MAX_HEADS:]:
        out[sha] = _view("unknown", error="not read, the list is long")
    return {"waivers": out}


def _guard(provider, body):
    """The guards set and revoke share. Returns (number, head) after a live read of the pull request."""
    repo, owner = _repo(provider), _self(provider)
    named = str(body.get("repo") or "").strip().lower()
    if named and named != repo.lower() and named != repo.lower().rsplit("/", 1)[-1]:
        raise Refused("the change waiver is only for the gate's repository", 403)
    pr = body.get("pr")
    if isinstance(pr, bool) or not isinstance(pr, int) or pr <= 0:
        raise Refused("pr must be a positive number", 400)
    head = body.get("head_sha")
    if not isinstance(head, str) or not SHA.fullmatch(head):
        raise Refused("head_sha must be 40 hex", 400)
    try:
        live = _need(provider, "read_pr")(repo, pr)
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise Refused(f"could not read PR #{pr}: {type(exc).__name__}", 502) from None
    if not isinstance(live, dict):
        raise Refused(f"could not read PR #{pr}: unreadable answer", 502)
    if live.get("state") != "open":
        raise Refused(
            f"PR #{pr} is {'merged' if live.get('merged') else 'closed'}, a waiver is for an open PR",
            409,
        )
    now_head = str(live.get("head") or "").lower()
    if not SHA.fullmatch(now_head):
        raise Refused(f"could not read the head of PR #{pr}", 502)
    if now_head != head:
        raise Refused(
            f"PR #{pr} head moved to {now_head[:8]} since it was read, refresh first", 409
        )
    if str(live.get("author") or "").lower() == owner:
        raise Refused(
            f"PR #{pr} is the owner's own, own pull requests are already exempt at the gate", 403
        )
    return pr, head


def _write_status(provider, repo, head, state, description):
    context = _context(provider)
    try:
        made = _need(provider, "write_status")(repo, head, state, context, description)
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise Refused(f"could not write the waiver: {type(exc).__name__}", 502) from None
    if (
        not isinstance(made, dict)
        or made.get("state") != state
        or made.get("context") != context
        or made.get("description") != description
    ):
        raise Refused(
            "the waiver was sent but the host did not answer with it, check the pull request", 502
        )
    return made


def act_waiver(provider, who, body):
    _confirmed(body)
    action = body.get("action")
    if action not in ("set", "revoke"):
        raise Refused("action must be set or revoke", 400)
    reason = clean_reason(body.get("reason")) if action == "set" else ""
    pr, head = _guard(provider, body)
    repo = _repo(provider)
    state, desc = ("success", describe(reason)) if action == "set" else ("failure", REVOKED)
    if body.get("dry_run") is True:
        return {
            "dry_run": True,
            "would": f"{action} the waiver",
            "pr": pr,
            "head_sha": head,
            "description": desc,
            "changed": False,
        }
    made = _write_status(provider, repo, head, state, desc)
    warning = _log(
        {
            "action": action,
            "who": who,
            "repo": repo,
            "pr": pr,
            "head": head,
            "reason": reason,
            "description": desc,
        }
    )
    at = made.get("updated_at") or made.get("created_at")
    view = (
        _view("active", reason=desc[len(PREFIX) :], by=_self(provider), at=at, description=desc)
        if action == "set"
        else _view("revoked", by=_self(provider), at=at, description=desc)
    )
    out = {"pr": pr, "head_sha": head, "action": action, "changed": True, "waiver": view}
    if warning:
        out["warning"] = warning
    return out


def register(r, provider):
    def guard(action, fn):
        def run(q):
            who = op.actor_of(q.headers, provider, action)
            try:
                return fn(q, who)
            except Refused as exc:
                return exc.status, {"error": str(exc)}

        return run

    r.add(
        "GET",
        "/api/change-gate",
        guard("change_gate.read", lambda q, who: read(provider)),
        name="change_gate.get",
    )
    r.add(
        "GET",
        "/api/change-gate/waivers",
        guard("change_gate.read", lambda q, who: read_waivers(provider, q.arg("heads").split(","))),
        name="change_gate.waivers",
    )
    r.add(
        "POST",
        "/api/change-gate/bypass",
        guard("change_gate.write", lambda q, who: set_bypass(provider, who, q.payload())),
        name="change_gate.bypass",
    )
    r.add(
        "POST",
        "/api/change-gate/waiver",
        guard("change_gate.write", lambda q, who: act_waiver(provider, who, q.payload())),
        name="change_gate.waiver",
    )
