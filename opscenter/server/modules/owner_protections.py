"""
owner_protections.py
Purpose: The protection model of the owner apply flow: a protection (a lock, a policy, a hold) sits on a scope, and an
         apply that deletes something under that scope needs it lifted first and put back after. This module owns the
         rules and nothing about any cloud. The consumer's provider supplies the reads and writes:
           list_protections(scopes, log) -> [{id, name, level, notes, scope, kind}]   every protection in the given scope
                                              groups. A failed read raises, it never returns an empty list
           protection_group(id) -> str|None   the scope group an id belongs to (what list_protections is asked for)
           lift_protection(rec, log)          remove one protection
           restore_protection(rec, log)       put one protection back with its name, level and notes
           liftable_kinds -> [str]            the kinds of scope a protection may be lifted on (default ["resource"]).
                                              A protection on any other kind that covers a delete blocks the apply
           restore_tries / restore_wait_s     how often and how long to wait when a restore fails (defaults 6 and 5)
           settle_tries / settle_wait_s       how long to wait for a lifted protection to leave the list (6 and 5)
           gone_pattern -> regex              a restore error that means the protected thing no longer exists
         With none of these the model does nothing: no read, no lift, no file.

         The rules, all enforced here and tested with a fake provider:
           1. Only a protection whose scope is a deleted id, or a parent of one, is lifted.
           2. A protection of a kind that is not liftable and covers a delete blocks the apply before anything is lifted.
           3. What is about to be lifted is recorded in a file before the first lift, so a partial lift is still restored.
           4. After the apply, whatever happened, every lifted protection is restored and the list is read again to prove
              nothing from before is missing or changed. A failed restore wins over an apply result and is reported loud.
Date:    2026-12-11
"""

import json
import re
import time
from pathlib import Path


class ProtectionBlocked(RuntimeError):
    """A planned delete sits under a protection that is never lifted."""


def _attr(provider, name, default):
    v = getattr(provider, name, None)
    return default if v is None else v


def configured(provider):
    return provider is not None and callable(getattr(provider, "list_protections", None))


def covers(scope, target, sep="/"):
    s = str(scope or "").lower().rstrip(sep)
    t = str(target or "").lower()
    return bool(s) and (t == s or t.startswith(s + sep))


def plan_lifts(deletes, protections, liftable=("resource",), sep="/"):
    """The protections to lift for these deletes. Raises ProtectionBlocked when a protection of a kind that is not
    liftable covers one, naming it. Returns records sorted by id."""
    lift, blocked = {}, []
    for pr in protections:
        scope = pr.get("scope") or ""
        hit = [d for d in deletes if covers(scope, d, sep)]
        if not hit:
            continue
        kind = pr.get("kind") or "resource"
        if kind not in liftable:
            blocked.append(f"{pr.get('name')} on the {str(kind).replace('_', ' ')} {scope}")
            continue
        lift[str(pr["id"]).lower()] = dict(pr, covers=hit, reason=pr.get("reason") or "delete")
    if blocked:
        raise ProtectionBlocked(
            "A protection that is never lifted covers a planned delete: "
            + " | ".join(blocked)
            + ". Nothing was applied."
        )
    return sorted(lift.values(), key=lambda x: str(x["id"]).lower())


def _key(p):
    return (str(p["id"]).lower(), p.get("level"), p.get("notes") or "")


def _groups(provider, ids):
    """The scope groups to list, one per distinct group of a deleted id. With no protection_group hook there is one
    unnamed group (None), which the provider reads as everything."""
    fn = getattr(provider, "protection_group", None)
    if not callable(fn):
        return [None]
    return sorted({str(g) for g in (fn(i) for i in ids) if g is not None})


class Hooks:
    """before_apply and after_apply for owner_roots, built on a provider that has list_protections. `log_event` writes the
    decision log line the flow always writes (owner_lock_lifted, owner_lock_restored)."""

    def __init__(self, provider, log_event, sleep=time.sleep):
        self.p = provider
        self.log_event = log_event
        self.sleep = sleep

    def before_apply(self, deletes, log, state_dir):
        p = self.p
        state = {"before": [], "lifted": [], "groups": []}
        if not deletes:
            return state
        liftable = list(_attr(p, "liftable_kinds", ["resource"]))
        groups = _groups(p, deletes)
        before = list(p.list_protections(groups, log))
        lifted = plan_lifts(deletes, before, liftable, _attr(p, "separator", "/"))
        state.update(before=before, groups=groups)
        if not lifted:
            return state
        state_dir = Path(state_dir)
        state_dir.mkdir(parents=True, exist_ok=True)
        # Recorded before the first lift, so a partial lift is still restored.
        (state_dir / "lifted.json").write_text(
            json.dumps({"before": before, "lifted": lifted}, indent=1)
        )
        try:
            for x in lifted:
                state["lifted"].append(x)
                p.lift_protection(x, log)
                self.log_event(
                    {
                        "decision": "owner_lock_lifted",
                        "lock": x.get("name"),
                        "scope": x.get("scope"),
                        "level": x.get("level"),
                        "notes": x.get("notes"),
                        "covers": x.get("covers"),
                        "reason": x.get("reason"),
                    }
                )
            gone = {str(x["id"]).lower() for x in lifted}
            tries = int(_attr(p, "settle_tries", 6))
            for _ in range(tries):
                self.sleep(float(_attr(p, "settle_wait_s", 5)))
                if not gone & {str(x["id"]).lower() for x in p.list_protections(groups, log)}:
                    break
        except Exception as e:  # noqa: BLE001 - what was lifted so far still reaches after_apply
            e.state = state  # type: ignore[attr-defined]
            raise
        return state

    def after_apply(self, state, log):
        p = self.p
        lifted = (state or {}).get("lifted") or []
        if not lifted:
            return 0, []
        errs, restored = [], 0
        tries = int(_attr(p, "restore_tries", 6))
        wait = float(_attr(p, "restore_wait_s", 5))
        gone_rx = _attr(p, "gone_pattern", r"not found|does not exist|no longer exists|is gone")
        for x in lifted:
            for attempt in range(tries):
                try:
                    p.restore_protection(x, log)
                    restored += 1
                    self.log_event(
                        {
                            "decision": "owner_lock_restored",
                            "lock": x.get("name"),
                            "scope": x.get("scope"),
                            "level": x.get("level"),
                        }
                    )
                    break
                except Exception as e:  # noqa: BLE001 - every failure is retried then reported
                    if re.search(gone_rx, str(e), re.I):
                        errs.append(
                            f"protected thing is gone, nothing to protect: {x.get('scope')}"
                        )
                        break
                    if attempt < tries - 1:
                        self.sleep(wait)
                    else:
                        errs.append(
                            f"could not restore {x.get('name')} on {x.get('scope')}: {str(e)[:200]}"
                        )
        try:
            now = {_key(pr) for pr in p.list_protections(state.get("groups") or [], log)}
            missing = [pr["id"] for pr in state.get("before") or [] if _key(pr) not in now]
            if missing:
                errs.append(
                    "protection list differs from before the apply: " + ", ".join(map(str, missing))
                )
        except Exception as e:  # noqa: BLE001 - an unverifiable restore is a restore failure
            errs.append(f"could not verify the protections: {str(e)[:200]}")
        return restored, errs
