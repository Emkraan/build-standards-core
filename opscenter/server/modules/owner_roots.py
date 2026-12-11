"""
owner_roots.py
Purpose: Owner-applied Terraform roots (a root whose spec says applied_by owner: no pipeline identity can apply it, so the
         owner applies it from a saved plan). This module plans each root from origin/main in a private worktree, keeps the
         saved plan, and applies exactly that plan when the owner approves it in the Ops Center.

         CLI (run detached by the server, one operation at a time under a lock):
           owner_roots.py signin    (one interactive sign-in, then plan-all once signed in)
           owner_roots.py plan-all
           owner_roots.py plan <name> <tier>
           owner_roots.py apply <name> <tier> <plan_sha256>
           owner_roots.py plan-pr <name> <tier> <pr> <head>                  (a PR's own worktree, never main's)
           owner_roots.py apply-pr <name> <tier> <pr> <head> <plan_sha256>   (add or change only, leaves a hold)
           owner_roots.py guard <name> <tier> [--allow-pr N ...] [--allow-missing-status]
             read only: exit 3 when the saved plan would undo what a PR applied, and also (fail closed, the cause is
             printed) when the status file is corrupt or unreadable, or missing unless --allow-missing-status is given
             (an install that never recorded a hold). --allow-pr N skips PR N, for a PR meant to lose its objects.
           owner_roots.py --log-start --root <name>:<tier> --sha <sha> [--by <account>]
           owner_roots.py --log-done  --root <name>:<tier> --sha <sha> [--result <text>]
             for an owner apply run from a terminal: append owner_apply_started or owner_apply_done to the decisions log
             in the module's own record shape. Exit 0 logged, 2 bad arguments or a write error.
         Status: <cache>/status.json (OWNER_ROOTS_CACHE). Decisions: OWNER_ROOTS_DECISIONS (decision owner_apply_*).

         Nothing about a cloud is in this module. The roots spec is a JSON file in the clone (OWNER_ROOTS_SPEC, default
         .github/terraform-roots.json): {"roots": [{"name", "applied_by", "tiers": {tier: {"root", "vars", "key"}}}],
         "state_backend": {"tiers": {tier: {...}}, ...}}. Everything that depends on the cloud or on who is signed in is
         the consumer's provider (OWNER_ROOTS_PROVIDER=path/to/file.py:ClassName), every method optional:
           expected_identity (str) and identity() -> str   the signed-in account must equal it before a plan or an apply
           signin_cmd() -> [argv]                           the interactive sign-in the Sign in button runs
           backend_args(tier_spec, backend) -> [str]        extra `terraform init` arguments for the tier's state backend
           before_apply(deletes, log[, state_dir]) -> state e.g. lift the resource locks the plan's deletes need. Lift
                                                            only what covers a delete and raise before lifting anything
                                                            when a wider protection covers one. A third parameter gets a
                                                            private directory to record the lift in before the first lift.
                                                            An exception carrying a `state` attribute (what was already
                                                            lifted) still reaches after_apply
           after_apply(state, log) -> (restored, [errors])  restore them and verify; any error fails the apply loudly
           guarded_writes(show) -> (touched, managed), guard_parent(rec) -> parent id|None
                                                            a guard (a lock on an identity, say) that sits above what the plan
                                                            writes under, not deletes. The plan card lists the lift ahead of
                                                            the click (lock_lifts), and apply lifts only a guard of a parent
                                                            the card listed, then puts it back. See owner_protections.py
           is_protection(id) -> bool                        an id the plan deletes that is itself a protection (a lock):
                                                            left out of `deletes`, so it is never lifted or restored
           error_kinds() -> [(kind, regex, next step)]      extra failure classes, checked before the built-in ones
           retry_kinds() -> [kind]                          error kinds (from error_kinds) that mean a lift has not
                                                            settled yet: the apply is retried on them after a lift
           list_protections(groups, log), protection_group(id), lift_protection(rec, log), restore_protection(rec, log),
           liftable_kinds                                    the lock model (owner_protections.py): lift only the protection
                                                            that covers a planned delete, record it before the first lift,
                                                            put it back and read the list again to prove it. Used when the
                                                            provider has no before_apply of its own
           session(fresh) -> {state, user, error}           is the sign-in good right now. state is open (a token request
                                                            succeeds), closed (the account is right but a token request
                                                            fails), other (another account), none or unknown. Without it
                                                            a card that failed on a sign-in waits for a click, as before.
                                                            With it a card in state auth re-plans by itself once the
                                                            session is open (see auth heal below)
           open_prs() -> [{number, headRefOid, title, url, author, isDraft}], pr_files(number) -> [paths],
           own_author (str), pr_ref(number) -> refspec, ci_rerun(pr, head) -> text
                                                            pull request prerequisites: an open PR that changes an owner
                                                            root is planned from its head in its own worktree and, when
                                                            its author is own_author, applied from there. Without open_prs
                                                            there is no prerequisite, no worktree and no card
           update_branch(pr, head) -> (sent, detail)|None   bring main into the PR branch before it is planned, pinned to
                                                            head so a push in between is never overwritten. The provider
                                                            owns what makes that unsafe (draft, held, live session, not
                                                            the owner's, conflicts) and answers None to skip. Without it a
                                                            PR behind main is planned as before and the refusal says why
         Behind main: a PR head behind origin/main plans main's own applies as deletes. The owner's own non-draft PR that is
         behind main gets update_branch once per head (OWNER_ROOTS_NO_BRANCH_UPDATE=1 turns it off) and is planned on the next
         read, from the new head. A plan that still deletes objects main declares and the head lacks is refused with the
         cure (update the branch), and records behind_main {commits, addresses} on the card.
         Auth heal: a card whose plan failed on a sign-in is re-planned by itself once the provider's session says open, at most
         once per OWNER_ROOTS_AUTH_RETRY_GAP_S (default 600) per card, so a failure that is not the sign-in cannot loop. Only the
         owner's own non-draft pull requests plan by themselves, another author's PR runs unmerged code and waits for review.
           owner_roots.py heal     (re-plan every card a sign-in failure left, when the session is open)
         With no provider there is no identity check, no sign-in, no backend arguments, no lock handling and no prerequisite.
Date:    2026-10-12
"""

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import importlib.util
import inspect
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import owner_protections
import paths

HOME = Path.home()
CACHE = Path(os.environ.get("OWNER_ROOTS_CACHE", str(paths.agent_home() / "cache" / "owner-roots")))
STATUS = CACHE / "status.json"
LOCK = CACHE / "op.lock"
STATUS_LOCK = CACHE / "status.lock"
WT = CACHE / "wt"
WT_PR = CACHE / "wt-pr"
PR_FILES = CACHE / "pr-files.json"
PLANS = CACHE / "plans"
LOGS = CACHE / "logs"
SIGNIN = CACHE / "signin.json"
SIGNIN_TIMEOUT_S = int(os.environ.get("OWNER_ROOTS_SIGNIN_TIMEOUT_S", "600"))
SIGNIN_LOCK_WAIT_S = 1800
SIGNIN_POLL_S = float(os.environ.get("OWNER_ROOTS_SIGNIN_POLL_S", "10"))
SRC_REPO = Path(os.environ.get("OWNER_ROOTS_REPO", str(paths.repos_dir() / "infra")))
SPEC_FILE = os.environ.get("OWNER_ROOTS_SPEC", ".github/terraform-roots.json")
DECISIONS = Path(
    os.environ.get(
        "OWNER_ROOTS_DECISIONS", str(paths.state_dir() / "owner-roots" / "decisions.jsonl")
    )
)
TF = os.environ.get("OWNER_ROOTS_TF") or paths.which("terraform")
GIT = os.environ.get("OWNER_ROOTS_GIT") or paths.which("git")
SESSION_TTL_S = int(os.environ.get("OWNER_ROOTS_SESSION_TTL_S", "45"))
AUTH_RETRY_GAP_S = int(os.environ.get("OWNER_ROOTS_AUTH_RETRY_GAP_S", "600"))
REFRESH_S = 2 * 3600
STALE_S = 24 * 3600
MAIN_TTL_S = 30
AUTH_RE = re.compile(
    r"not signed in|sign-?in (has )?expired|login (has )?expired|token (has )?expired|expired token|unauthenticated|"
    r"please (run|log ?in)|InteractionRequired",
    re.I,
)
REPEAT_ALERT = (
    2  # the same failure this many times in a row on the same main raises an Action Center item
)
ALERT_PREFIX = "owner-apply-"
APPLY_TRIES = 3
KIND_PR = "pr_prereq"

_provider = {"spec": None, "obj": None}


class ProviderRefused(Exception):
    status = 403


def provider():
    """The configured provider object, or None (the null default)."""
    spec = os.environ.get("OWNER_ROOTS_PROVIDER", "").strip()
    if _provider["spec"] == spec:
        return _provider["obj"]
    obj = None
    if spec:
        path, _, cls_name = spec.rpartition(":")
        if not path or not cls_name:
            raise ProviderRefused("provider must be `path/to/file.py:ClassName`")
        file = Path(path)
        if not file.is_file():
            raise ProviderRefused(f"provider file not found: {file.name}")
        ms = importlib.util.spec_from_file_location(f"owner_roots_provider_{file.stem}", file)
        mod = importlib.util.module_from_spec(ms)
        try:
            ms.loader.exec_module(mod)
            obj = getattr(mod, cls_name)()
        except (OSError, ImportError, AttributeError, TypeError, SyntaxError) as exc:
            raise ProviderRefused(f"provider could not be loaded: {type(exc).__name__}") from exc
    _provider.update(spec=spec, obj=obj)
    return obj


def _hook(name, *args, default=None):
    p = provider()
    fn = getattr(p, name, None) if p is not None else None
    return fn(*args) if callable(fn) else default


def _expected_identity():
    return str(getattr(provider(), "expected_identity", "") or "")


def _own_author():
    return str(getattr(provider(), "own_author", "") or "")


def _identity():
    return str(_hook("identity", default="") or "")


_SESSION = {"at": 0.0, "v": None}


def session_state(fresh=False):
    """Is the sign-in good right now. The provider's session(fresh) answer ({state, user, error, checked}), cached
    SESSION_TTL_S while open and four times longer otherwise, or None when the provider has no session hook (nothing
    is concluded and no heal runs). A check that raises is state unknown, never a guess."""
    if not callable(getattr(provider(), "session", None)):
        return None
    cached = _SESSION["v"]
    ttl = SESSION_TTL_S if cached and cached.get("state") == "open" else 4 * SESSION_TTL_S
    if not fresh and cached is not None and time.time() - _SESSION["at"] < ttl:
        return cached
    try:
        got = _hook("session", fresh, default=None) or {}
        v = {
            "state": str(got.get("state") or "unknown"),
            "user": got.get("user"),
            "error": got.get("error"),
            "checked": _now(),
        }
    except Exception as e:  # noqa: BLE001 - a failed check concludes nothing
        v = {"state": "unknown", "user": None, "error": type(e).__name__, "checked": _now()}
    _SESSION.update(at=time.time(), v=v)
    return v


def session_cached():
    """The last session answer when it is recent, else None. The page GET reads this and never runs the provider, the
    server tick (maybe_refresh) is what refreshes it."""
    v = _SESSION["v"]
    return v if v is not None and time.time() - _SESSION["at"] < 3 * SESSION_TTL_S else None


# Failed plan or apply -> (kind, the next step the card shows). First match wins, so the worst
# outcome (a lock left off) is checked first. A re-plan only helps the last two.
ERROR_KINDS = (
    (
        "locks_not_restored",
        re.compile(r"LOCKS NOT RESTORED", re.I),
        "A protection the owner lifted for this apply is still off. Check what the error names and put it "
        "back before anything else. Re-plan does not fix this.",
    ),
    (
        "forbidden",
        re.compile(
            r"not authorized|does not have authori[sz]ation|\b403\b|Forbidden|permission denied",
            re.I,
        ),
        "The signed-in account was refused (a missing role, an expired elevation or a policy). "
        "Re-plan will not change that. Get the access named in the error, then Re-plan.",
    ),
    (
        "signin",
        AUTH_RE,
        "The sign-in expired. Press Sign in and sign in as the expected account. The re-plan starts by itself once the "
        "sign-in lands.",
    ),
    (
        "state_lock",
        re.compile(r"Error acquiring the state lock|state blob is already locked", re.I),
        "Another plan or apply holds this root's Terraform state lock. Wait for it to finish, then Re-plan. "
        "If no run is active, the lock is stale and needs a force-unlock.",
    ),
    (
        "plan_changed",
        re.compile(
            r"saved plan changed|does not match what the owner reviewed|worktree moved|Saved plan is stale",
            re.I,
        ),
        "The saved plan went out of date before the apply. Re-plan, review the fresh plan and apply it.",
    ),
)
ERROR_DEFAULT = (
    "other",
    "Re-plan once. If it fails the same way, a re-plan will not fix it, so read the error above and this root's log.",
)


def classify_error(msg):
    """(kind, next step) for a failed plan or apply message: the provider's kinds first, then the built-in ones."""
    for kind, rx, step in list(_hook("error_kinds", default=None) or []) + [
        (k, r.pattern, st) for k, r, st in ERROR_KINDS
    ]:
        if re.search(rx, msg or "", re.I):
            return kind, step
    return ERROR_DEFAULT


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env():
    env = dict(os.environ)
    env["TF_IN_AUTOMATION"] = "1"
    env["TF_INPUT"] = "0"
    env.setdefault("TF_PLUGIN_CACHE_DIR", str(HOME / ".terraform.d" / "plugin-cache"))
    Path(env["TF_PLUGIN_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)
    return env


def _run(args, cwd=None, timeout=1200, log=None):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=_env())
    if log:
        with open(log, "a") as fh:
            fh.write(f"\n$ {' '.join(args)}\n{p.stdout}\n{p.stderr}\nrc={p.returncode}\n")
    return p


def _pr_key(name, tier, pr, head):
    """A PR prerequisite is keyed by root, PR number and head, so a new head is a new item."""
    return f"{name}:{tier}#pr{int(pr)}@{str(head)[:8]}"


def _stem(name, tier, pr=None, head=None):
    return f"{name}-{tier}" + (f"-pr{int(pr)}-{str(head)[:8]}" if pr else "")


def _key(name, tier):
    return f"{name}:{tier}"


def _load_status():
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return {"items": {}}


def _read_status_strict():
    """(status, None) or (None, cause). For the guard, which fails closed: a missing, unreadable or corrupt status
    file is a cause, never an empty status. The cause starts with `missing` when the file is not there."""
    try:
        text = STATUS.read_text()
    except FileNotFoundError:
        return None, f"missing: no status file at {STATUS}"
    except OSError as e:
        return None, f"unreadable status file {STATUS}: {e}"
    try:
        st = json.loads(text)
    except ValueError as e:
        return None, f"corrupt status file {STATUS}: {e}"
    if not isinstance(st, dict) or not isinstance(st.get("items", {}), dict):
        return None, f"corrupt status file {STATUS}: not an object with items"
    if not isinstance(st.get("pr_applied") or {}, dict):
        return None, f"corrupt status file {STATUS}: pr_applied is not an object"
    return st, None


def _update(key, **fields):
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(STATUS_LOCK, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = _load_status()
        it = st.setdefault("items", {}).setdefault(key, {})
        it.update(fields)
        st["updated"] = _now()
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        os.replace(tmp, STATUS)
        return it


def _log(rec):
    rec = dict(rec, ts=_now(), lane="owner")
    with open(DECISIONS, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def _checkout(wt, sha):
    """Put a private worktree on a sha (created on first use)."""
    if not (wt / ".git").exists():
        _run([GIT, "-C", str(SRC_REPO), "worktree", "prune"])
        r = _run(
            [GIT, "-C", str(SRC_REPO), "worktree", "add", "-q", "--detach", str(wt), sha],
            timeout=120,
        )
        if r.returncode:
            raise RuntimeError(f"worktree add failed: {r.stderr.strip()[:200]}")
    r = _run([GIT, "-C", str(wt), "checkout", "-q", "--force", "--detach", sha], timeout=120)
    if r.returncode:
        raise RuntimeError(f"checkout failed: {r.stderr.strip()[:200]}")


def _checkout_main():
    """Fetch origin/main and put the private worktree on it. Returns the main sha."""
    r = _run([GIT, "-C", str(SRC_REPO), "fetch", "-q", "origin", "main"], timeout=120)
    if r.returncode:
        raise RuntimeError(f"git fetch failed: {r.stderr.strip()[:200]}")
    sha = _run([GIT, "-C", str(SRC_REPO), "rev-parse", "origin/main"]).stdout.strip()
    _checkout(WT, sha)
    return sha


def _checkout_pr(pr, head):
    """Fetch the PR head and put the PR worktree on it. The sha fetched must be the head the plan was asked for, so a
    push between the click and the plan never plans other code."""
    ref = _hook("pr_ref", int(pr), default=None) or f"refs/pull/{int(pr)}/head"
    r = _run([GIT, "-C", str(SRC_REPO), "fetch", "-q", "origin", str(ref)], timeout=180)
    if r.returncode:
        raise RuntimeError(f"git fetch of PR #{pr} failed: {r.stderr.strip()[:200]}")
    sha = _run([GIT, "-C", str(SRC_REPO), "rev-parse", "FETCH_HEAD"]).stdout.strip()
    if sha != head:
        raise RuntimeError(
            f"PR #{pr} head moved to {sha[:8]}, the plan was asked for {str(head)[:8]}. Refresh and plan again."
        )
    _checkout(WT_PR, sha)
    return sha


def owner_roots(wt=None):
    """[(name, tier, spec, tier_spec, backend)] for every applied_by owner root, from the worktree. The backend is the
    spec's state_backend with the tier's own settings merged in; what it means is the provider's business."""
    data = json.loads(((wt or WT) / SPEC_FILE).read_text())
    sb = data.get("state_backend") or {}
    out = []
    for r in data["roots"]:
        if r.get("applied_by", "tfapply" if r.get("apply") else "owner") != "owner":
            continue
        for tier, ts in sorted(r["tiers"].items()):
            b = {k: v for k, v in sb.items() if k != "tiers"}
            b.update((sb.get("tiers") or {}).get(tier) or {})
            out.append((r["name"], tier, r, ts, b))
    return out


def _summarize(show):
    """Counts and resource list from terraform show -json."""
    counts = {"add": 0, "change": 0, "destroy": 0, "replace": 0, "import": 0}
    resources = []
    for rc in show.get("resource_changes") or []:
        acts = (rc.get("change") or {}).get("actions") or []
        imp = bool((rc.get("change") or {}).get("importing"))
        if acts == ["no-op"] and not imp:
            continue
        if acts in (["delete", "create"], ["create", "delete"]):
            action = "replace"
        elif acts == ["create"]:
            action = "add"
        elif acts == ["update"]:
            action = "change"
        elif acts == ["delete"]:
            action = "destroy"
        elif imp:
            action = "import"
        else:
            action = "/".join(acts)
        if action in counts:
            counts[action] += 1
        if imp and action != "import":
            counts["import"] += 1
        resources.append({"address": rc.get("address"), "type": rc.get("type"), "action": action})
    return counts, resources


def plan(name, tier, sha=None, pr=None, head=None):
    """Plan one owner root. From origin/main by default. With pr and head, from that PR's head in its own worktree,
    saved under its own key and plan file, never touching the main plan."""
    key = _pr_key(name, tier, pr, head) if pr else _key(name, tier)
    stem = _stem(name, tier, pr, head)
    wt = WT_PR if pr else WT
    shaf = (lambda v: {"head_sha": v}) if pr else (lambda v: {"main_sha": v})
    log = LOGS / f"{stem}.log"
    LOGS.mkdir(parents=True, exist_ok=True)
    PLANS.mkdir(parents=True, exist_ok=True)
    os.chmod(PLANS, 0o700)
    log.write_text(f"plan {key} at {_now()}\n")
    _update(key, name=name, tier=tier, state="planning", started=_now(), error=None)
    try:
        sha = _checkout_pr(pr, head) if pr else (sha or _checkout_main())
        roots = {(n, t): (ts, b) for n, t, _, ts, b in owner_roots(wt)}
        if (name, tier) not in roots:
            _update(key, state="gone", finished=_now())
            return
        ts, b = roots[(name, tier)]
        want = _expected_identity()
        user = _identity() if want else ""
        if want and user.lower() != want.lower():
            _update(
                key,
                state="auth",
                finished=_now(),
                error=f"Signed in as {user or 'nobody'}, not {want}.",
                **shaf(sha),
            )
            return
        root = wt / ts["root"]
        planfile = PLANS / f"{stem}.tfplan"
        planfile.unlink(missing_ok=True)
        _init(root, ts, b, log)
        args = [
            TF,
            "plan",
            "-input=false",
            "-no-color",
            "-lock-timeout=120s",
            "-detailed-exitcode",
            f"-out={planfile}",
        ]
        if ts.get("vars"):
            args.append(f"-var-file={ts['vars']}")
        p = _run(args, cwd=root, log=log)
        if p.returncode == 0:
            planfile.unlink(missing_ok=True)
            _update(
                key,
                state="clean",
                finished=_now(),
                lock_lifts=None,
                counts=None,
                resources=[],
                plan_sha256=None,
                apply_failures=None,
                behind_main=None,
                error=None,
                **shaf(sha),
                **({} if pr else {"ahead_of_main": _hold_check(name, tier, [], sha)}),
            )
            if not pr:
                _close_alert(name, tier, "The root re-planned clean, nothing is left to apply.")
            return
        if p.returncode != 2:
            raise RuntimeError("terraform plan failed: " + _tail(p))
        show = _run([TF, "show", "-json", str(planfile)], cwd=root)
        show_json = json.loads(show.stdout)
        counts, resources = _summarize(show_json)
        # A guard the apply will lift for a write is listed on the card before the click. A failed read raises, so the
        # plan fails and never shows a card that hides a lift.
        lock_lifts = owner_protections.guard_preview(provider(), show_json, log)
        behind = _behind_main(sha, ts["root"], resources) if pr else None
        digest = hashlib.sha256(planfile.read_bytes()).hexdigest()
        os.chmod(planfile, 0o600)
        it = _update(
            key,
            state="pending",
            finished=_now(),
            counts=counts,
            resources=resources,
            plan_sha256=digest,
            planned_at=_now(),
            lock_lifts=lock_lifts,
            error=None,
            **({"behind_main": behind} if pr else {}),
            **shaf(sha),
            **({} if pr else {"ahead_of_main": _hold_check(name, tier, resources, sha)}),
        )
        if pr:
            _log(
                {
                    "decision": "owner_apply_pr_planned",
                    "root": key,
                    "pr": int(pr),
                    "head": sha,
                    "plan_sha256": digest,
                    "counts": counts,
                }
            )
        if not it.get("pending_since"):
            _update(key, pending_since=_now())
    except Exception as e:  # noqa: BLE001 - every failure lands on the card, never silent
        msg = str(e)[:600]
        _update(key, state="auth" if AUTH_RE.search(msg) else "error", finished=_now(), error=msg)


def _address_declaration(address):
    """The terraform source line that declares a resource address, or None: resource "type" "name"."""
    m = re.match(r"^([a-z0-9_]+)\.([A-Za-z0-9_-]+)", str(address or ""))
    return f'resource "{m.group(1)}" "{m.group(2)}"' if m else None


def _behind_main(head, root_path, resources):
    """For a plan from a PR head: how far the head is behind main, and which of its deletes are objects main declares and
    the head lacks. Those are main's own applies (the state holds them), not something the PR removes, and the cure is to
    bring the branch up to date. Best effort, None when git cannot say."""
    doomed = sorted({r["address"] for r in resources if r.get("action") in ("destroy", "replace")})
    if not doomed:
        return None
    try:
        if _run(
            [GIT, "-C", str(SRC_REPO), "fetch", "-q", "origin", "main"], timeout=180
        ).returncode:
            return None
        n = _run([GIT, "-C", str(SRC_REPO), "rev-list", "--count", f"{head}..origin/main"])
        if n.returncode:
            return None
        count = int(n.stdout.strip() or 0)
        if not count:
            return None
        from_main = []
        for addr in doomed:
            decl = _address_declaration(addr)
            if not decl:
                continue
            on_main = _run(
                [
                    GIT,
                    "-C",
                    str(SRC_REPO),
                    "grep",
                    "-q",
                    "-F",
                    "-e",
                    decl,
                    "origin/main",
                    "--",
                    root_path,
                ]
            )
            on_head = _run(
                [GIT, "-C", str(SRC_REPO), "grep", "-q", "-F", "-e", decl, head, "--", root_path]
            )
            if on_main.returncode == 0 and on_head.returncode == 1:
                from_main.append(addr)
        return {"commits": count, "addresses": from_main}
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _init(root, ts, b, log):
    """terraform init against the tier's state backend (both tiers of a root share the directory,
    so every plan and apply re-inits for its own backend first)."""
    extra = [str(a) for a in (_hook("backend_args", ts, b, default=None) or [])]
    init = _run(
        [
            TF,
            "init",
            "-input=false",
            "-reconfigure",
            "-no-color",
            *extra,
            *([f"-backend-config=key={ts['key']}"] if ts.get("key") else []),
        ],
        cwd=root,
        log=log,
    )
    if init.returncode:
        raise RuntimeError("terraform init failed: " + _tail(init))


def _tail(p):
    lines = [x for x in (p.stderr + "\n" + p.stdout).splitlines() if x.strip()]
    errs = [x for x in lines if "Error" in x]
    return " | ".join((errs or lines)[-4:])[:500]


def _plan_deletes(show):
    """The ids a saved plan deletes (replaces included), from terraform show -json: what a provider needs to
    decide what to protect or unprotect around the apply. An id the provider's is_protection names (a lock the plan
    itself deletes) is left out, so the lift never touches it and the restore never brings it back."""
    ids = set()
    for rc in show.get("resource_changes") or []:
        change = rc.get("change") or {}
        if "delete" not in (change.get("actions") or []):
            continue
        before = change.get("before") or {}
        for field in ("id", "resource_id"):
            val = before.get(field)
            if isinstance(val, str) and val:
                val = val.split("|")[0]
                if not _hook("is_protection", val, default=False):
                    ids.add(val)
    return sorted(ids)


def log_event(rec):
    """A decision-log line a provider hook can write (same file and shape as the module's own)."""
    _log(rec)


# ---------------------------------------------------------------------------------------------------------------------
# Ahead of main. A pull request can apply a root from its own branch before it merges (the consumer's PR apply flow records
# the hold with set_pr_hold). While it is ahead of main, main's plan of that root would destroy what the PR applied, so the
# card says "ahead of main, waiting on #N" and Apply is refused by the server and by the worker; the hold clears when main
# contains the PR merge commit or the PR closes unmerged. A PR left ahead of main for more than AHEAD_CARD_S becomes an
# Action Center item. Provider hooks (all optional, the null default keeps every hold):
#   pr_state(pr)        -> (state, merge_commit): "open", "merged", "closed" or "unknown"
#   contains(oid, sha)  -> True when commit oid is in sha's history
#   pr_url(pr)          -> the link of a pull request;  owner_name() -> who the item is for
#   detect_ahead(root)  -> {pr, head, addresses} | None: for a root with no hold record (a hand apply, or status from
#                          before holds were recorded), an open PR whose objects are live: the addresses it holds. Asked
#                          only when main's plan destroys something; a hit is recorded as a detected hold, a failed read
#                          changes nothing.
#   open_pr_addresses(root) -> [{number, addresses}] | None: the addresses each open PR declares for this root, read
#                          live. The guard then also refuses a delete of one of them; a failed read refuses.
# `root` is the `name:tier` key. An address matches with or without an index suffix on either side, so a hold of x.a
# covers a delete of x.a["k"] and a hold of x.a["k"] covers a delete of x.a.
# ---------------------------------------------------------------------------------------------------------------------
AHEAD_CARD_S = int(os.environ.get("OWNER_ROOTS_AHEAD_CARD_S", str(2 * 86400)))
AHEAD_PREFIX = "ahead-"
HOLD_TTL_S = int(os.environ.get("OWNER_ROOTS_HOLD_TTL_S", "120"))
_HOLD_CHECKED = {"at": 0.0}
_INDEX_RE = re.compile(r'\["(?:[^"\\]|\\.)*"\]|\[[^\]"]*\]')


def base_address(addr):
    """x.a["k"] -> x.a, module.m["a"].x.y[0] -> module.m.x.y (every index suffix dropped, the module path kept)."""
    return _INDEX_RE.sub("", str(addr or ""))


def _addr_hits(deleted, held):
    """The deleted addresses `held` covers: equal, or equal once the index suffix is dropped from one side (a base
    address covers each of its instances and an instance covers a delete of its base). Two different instances of
    the same base never match."""
    held = set(held or [])
    bases = {base_address(a) for a in held}
    return sorted(
        {
            d
            for d in deleted
            if d in held or base_address(d) in held or (d in bases and d == base_address(d))
        }
    )


def _deleted(resources):
    return [
        r["address"]
        for r in resources or []
        if r.get("action") in ("destroy", "replace") and r.get("address")
    ]


def _holds():
    return _load_status().get("pr_applied") or {}


def _set_hold(key, rec):
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(STATUS_LOCK, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = _load_status()
        d = st.setdefault("pr_applied", {})
        if rec is None:
            d.pop(key, None)
        else:
            d[key] = rec
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        os.replace(tmp, STATUS)


def set_pr_hold(name, tier, pr, head, digest, resources, applied_at=None, source=None):
    """Record that pull request `pr` applied this root from its branch at `head`: main's plan must not destroy what it applied
    until the PR merges. `resources` are the applied plan's resources ({address, action}); only add, change, replace and
    import addresses are held."""
    addrs = sorted(
        {
            r["address"]
            for r in resources
            if r.get("address") and r.get("action") in ("add", "change", "replace", "import")
        }
    )
    rec = {
        "pr": int(pr),
        "head": head,
        "plan_sha256": digest,
        "applied_at": applied_at or _now(),
        "addresses": addrs,
        "pr_state": "open",
        "merge_commit": None,
    }
    if source:
        rec["source"] = source
    _set_hold(_key(name, tier), rec)
    _log(
        {
            "decision": "owner_apply_pr_hold",
            "root": _key(name, tier),
            "pr": int(pr),
            "head": head,
            "resources": len(addrs),
        }
    )
    return rec


def _pr_state(pr):
    """(open|merged|closed|unknown, merge commit sha). An unreadable or unconfigured read is unknown, which keeps a hold."""
    try:
        d = _hook("pr_state", int(pr), default=None)
    except Exception:  # noqa: BLE001 - an unreadable PR keeps its hold
        return "unknown", None
    if not d:
        return "unknown", None
    state, oid = (list(d) + [None])[:2]
    return (str(state or "").lower() or "unknown"), oid


def _contains(oid, sha):
    if not oid or not sha:
        return False
    try:
        return bool(_hook("contains", oid, sha, default=False))
    except Exception:  # noqa: BLE001
        return False


def _hold_check(name, tier, resources, sha):
    """Main-side safety. While a root a PR applied is ahead of main, the main plan that would destroy what the PR applied is
    marked ahead of main (its Apply is refused). The hold clears once main contains the PR merge commit, or when the PR closes
    unmerged. Returns the ahead-of-main record or None."""
    key = _key(name, tier)
    rec = _holds().get(key)
    if not rec:
        return _detect_ahead(name, tier, resources)
    state, oid = _pr_state(rec["pr"])
    if (state == "merged" and _contains(oid, sha)) or state == "closed":
        _set_hold(key, None)
        _log(
            {
                "decision": "owner_apply_pr_released",
                "root": key,
                "pr": rec["pr"],
                "pr_state": state,
                "main": sha,
            }
        )
        return None
    hit = _addr_hits(_deleted(resources), rec.get("addresses"))
    if not hit:
        return None
    _log(
        {
            "decision": "owner_apply_pr_ahead",
            "root": key,
            "pr": rec["pr"],
            "head": rec["head"],
            "destroys": hit,
        }
    )
    return {"pr": rec["pr"], "head": rec["head"], "addresses": hit}


def _detect_ahead(name, tier, resources):
    """Ahead of main with no record of an apply (a hand apply, or status from before holds were recorded). Only when
    main's plan destroys something, the provider's detect_ahead names the open PR whose objects are live and the
    addresses it holds; the ones main would destroy become a detected hold, which survives restarts and clears by the
    same rules as a recorded one. A read that fails, or an answer of the wrong shape, changes nothing."""
    key = _key(name, tier)
    main_destroys = _deleted(resources)
    if not main_destroys:
        return None
    try:
        found = _hook("detect_ahead", key, default=None)
        if not found:
            return None
        pr, head = int(found["pr"]), found.get("head")
        addresses = found.get("addresses") or []
        if not isinstance(addresses, list):
            raise ValueError("addresses is not a list")
    except Exception as e:  # noqa: BLE001 - the card keeps showing its deletes
        _log({"decision": "owner_apply_pr_ahead_unread", "root": key, "detail": str(e)[:300]})
        return None
    hit = _addr_hits(main_destroys, [str(a) for a in addresses])
    if not hit:
        return None
    _set_hold(
        key,
        {
            "pr": pr,
            "head": head,
            "plan_sha256": found.get("plan_sha256"),
            "applied_at": None,
            "addresses": hit,
            "pr_state": "open",
            "merge_commit": None,
            "source": "detected",
            "detected_at": _now(),
        },
    )
    _log(
        {
            "decision": "owner_apply_pr_ahead",
            "root": key,
            "pr": pr,
            "head": head,
            "destroys": hit,
            "source": "detected",
        }
    )
    return {"pr": pr, "head": head, "addresses": hit}


def _ahead_text(ahead):
    addrs = ahead.get("addresses") or []
    first = f", for example {addrs[0]}" if addrs else ""
    return (
        f"Ahead of main, waiting on #{ahead.get('pr')}. This plan would destroy {len(addrs)} resource(s) that PR "
        f"#{ahead.get('pr')} applied from its head {str(ahead.get('head') or '')[:8]}{first}. Apply is refused until main "
        "contains the PR merge commit; the root is re-planned by itself then."
    )


def guard_refusal(name, tier, it, allow=(), holds=None):
    """The owner apply guard: why this saved plan may not be applied, or None. It refuses when any resource the plan deletes
    (a destroy or a replace) is an address a pull request that is still open (or unreadable) already applied from its branch,
    whether or not the card was marked, so a stale mark never lets a delete through. The apply on main then cannot undo a
    branch apply. With the provider's open_pr_addresses it also refuses a delete of an address an open PR declares for
    this root (read live, so a PR that never recorded an apply and a hand apply are covered too); that read failing
    refuses as well. `allow` holds PR numbers meant to lose their objects (the CLI's --allow-pr); `holds` is the
    already read hold map (the CLI passes the one it read strictly)."""
    key = _key(name, tier)
    allow = {int(x) for x in allow or ()}
    deleted = _deleted(it.get("resources"))
    rec = (_holds() if holds is None else holds).get(key)
    why = []
    if (
        rec
        and rec.get("pr_state") not in ("merged", "closed")
        and int(rec.get("pr") or 0) not in allow
    ):
        hit = _addr_hits(deleted, rec.get("addresses"))
        if hit:
            why.append(_ahead_text({"pr": rec["pr"], "head": rec.get("head"), "addresses": hit}))
    if deleted:
        why.extend(_open_pr_refusals(key, deleted, allow))
    return " ".join(why) or None


def _open_pr_refusals(key, deleted, allow):
    """Refusal lines from the provider's open_pr_addresses: none when there is no such hook (the null default)."""
    try:
        p = provider()
        fn = getattr(p, "open_pr_addresses", None) if p is not None else None
        if not callable(fn):
            return []
        prs = fn(key)
        if prs is None:
            return []
        rows = [(int(x["number"]), [str(a) for a in x.get("addresses") or []]) for x in prs]
    except Exception as e:  # noqa: BLE001 - fail closed: an unread open PR may hold what this plan deletes
        return [
            f"Refused: the open pull requests of {key} could not be read ({type(e).__name__}: {str(e)[:200]}), so "
            "this plan's deletes cannot be checked against them."
        ]
    out = []
    for pr, addrs in sorted(rows):
        if pr in allow:
            continue
        hit = _addr_hits(deleted, addrs)
        if hit:
            out.append(
                f"Refused: this plan deletes {len(hit)} resource(s) open PR #{pr} declares in {key}, for example "
                f"{hit[0]}. Apply from a tree that includes that PR's changes to this root, or merge it first; "
                f"--allow-pr {pr} only when that PR is meant to lose them."
            )
    return out


def _ahead_refusal(name, tier, it):
    ahead = it.get("ahead_of_main")
    if ahead and _holds().get(_key(name, tier)):
        return _ahead_text(ahead)
    return guard_refusal(name, tier, it)


def ahead_items(now=None):
    """Action Center items for roots an open PR holds ahead of main for more than AHEAD_CARD_S. The age runs from the apply
    (applied_at) or, for a hold found without a record, from when it was detected. A merged PR is skipped (the next main plan
    releases it); a hold with no time yet counts from now, so it shows up later instead of never."""
    now = time.time() if now is None else now
    out = []
    for key, rec in sorted(_holds().items()):
        if rec.get("pr_state") not in ("open", "unknown", None):
            continue
        since = rec.get("applied_at") or rec.get("detected_at")
        if not _epoch(since):
            _set_hold(key, dict(rec, detected_at=_now()))
            continue
        age = now - _epoch(since)
        if age < AHEAD_CARD_S:
            continue
        pr, days = int(rec["pr"]), int(age // 86400)
        n = len(rec.get("addresses") or [])
        how = "applied from its branch" if rec.get("applied_at") else "found live ahead of main"
        url = _hook("pr_url", pr, default=None)
        out.append(
            {
                "key": f"{AHEAD_PREFIX}{key.replace(':', '-')}-pr{pr}",
                "priority": "medium",
                "title": f"PR #{pr} has been live ahead of main for {days} days ({key})",
                "why": (
                    f"{n} resource(s) in {key} were {how} {days} days ago and PR #{pr} is still not merged. Main cannot "
                    "apply this root until the PR merges, and the cloud holds changes main does not describe."
                ),
                "action": f"Merge PR #{pr}, or close it and remove what it applied from {key}.",
                "owner": str(_hook("owner_name", default="") or ""),
                "refs": [f"PR #{pr}"],
                "sources": ["Owner roots"],
                "links": [{"label": f"PR #{pr}", "url": url}] if url else [],
            }
        )
    return out


def refresh_holds(force=False):
    """Re-read each held PR (every HOLD_TTL_S). A PR closed unmerged releases its hold and the ahead mark on main's item. A
    merged one is recorded and clears when main is planned at or past its merge commit."""
    if not force and time.time() - _HOLD_CHECKED["at"] < HOLD_TTL_S:
        return
    _HOLD_CHECKED["at"] = time.time()
    for key, rec in list(_holds().items()):
        state, oid = _pr_state(rec["pr"])
        if state == "closed":
            _set_hold(key, None)
            _update(key, ahead_of_main=None)
            _log(
                {
                    "decision": "owner_apply_pr_released",
                    "root": key,
                    "pr": rec["pr"],
                    "pr_state": state,
                }
            )
        elif state in ("open", "merged"):
            _set_hold(key, dict(rec, pr_state=state, merge_commit=oid, checked=_now()))


def _before_apply(deletes, log, lock_state, guarded=None, shown=None):
    """The provider's before_apply; one that takes a third parameter gets a private directory to record its lift in
    before the first lift."""
    p = provider()
    fn = getattr(p, "before_apply", None) if p is not None else None
    if not callable(fn) and owner_protections.configured(p):
        return owner_protections.Hooks(p, _log).before_apply(
            deletes, log, Path(lock_state), guarded=guarded, shown=shown
        )
    if not callable(fn):
        return None
    try:
        params = [
            x
            for x in inspect.signature(fn).parameters.values()
            if x.kind in (x.POSITIONAL_ONLY, x.POSITIONAL_OR_KEYWORD, x.VAR_POSITIONAL)
        ]
    except (TypeError, ValueError):
        params = []
    if len(params) >= 3 or any(x.kind == x.VAR_POSITIONAL for x in params):
        Path(lock_state).mkdir(parents=True, exist_ok=True)
        return fn(deletes, log, Path(lock_state))
    return fn(deletes, log)


def _lift_lag(output):
    """True when a failed apply after a lift looks like the lift has not settled: the output's error kind is one the
    provider's retry_kinds names (its own class for a protection still in force), or the output says retry."""
    kinds = {str(k) for k in (_hook("retry_kinds", default=None) or [])}
    if kinds and classify_error(output)[0] in kinds:
        return True
    return "retry" in (output or "").lower()


def _apply_with_hooks(key, root, planfile, deletes, lock_state, log, guarded=None, shown=None):
    """Run the provider's before_apply, apply the saved plan, then the provider's after_apply whatever happened. Returns
    (apply summary, restored). Raises when the apply fails, and also when after_apply reports an error (that one wins,
    it is worse)."""
    state, apply_err, summary = None, None, None
    try:
        try:
            state = _before_apply(deletes, log, lock_state, guarded=guarded, shown=shown)
        except Exception as e:  # noqa: BLE001 - a partial lift the provider reports is still restored
            state = getattr(e, "state", None)
            raise
        for attempt in range(APPLY_TRIES):
            p = _run(
                [TF, "apply", "-input=false", "-no-color", "-lock-timeout=120s", str(planfile)],
                cwd=root,
                log=log,
                timeout=3600,
            )
            if not p.returncode:
                summary = next(
                    (x for x in p.stdout.splitlines() if x.startswith("Apply complete!")),
                    "Apply complete.",
                )
                break
            # A lift can lag behind in the cloud. Terraform refuses a saved plan the state moved past, so a retry after
            # a transient refusal cannot apply anything twice.
            if state and _lift_lag(p.stderr + p.stdout) and attempt < APPLY_TRIES - 1:
                time.sleep(float(os.environ.get("OWNER_ROOTS_RETRY_S", "10")))
                continue
            raise RuntimeError("terraform apply failed: " + _tail(p))
    except Exception as e:  # noqa: BLE001 - re-raised below after the provider has restored what it lifted
        apply_err = e
    finally:
        planfile.unlink(missing_ok=True)
    restored, errs = 0, []
    p = provider()
    if (
        p is not None
        and not callable(getattr(p, "after_apply", None))
        and owner_protections.configured(p)
    ):
        got = owner_protections.Hooks(p, _log).after_apply(state, log) if state else None
    else:
        got = _hook("after_apply", state, log, default=None)
    if got:
        restored, errs = got
    if errs:
        _log({"decision": "owner_apply_lock_restore_failed", "root": key, "detail": errs})
        raise RuntimeError(
            "LOCKS NOT RESTORED, check them now: "
            + " | ".join(errs)
            + (f" (apply: {apply_err})" if apply_err else "")
        )
    if apply_err:
        raise apply_err
    return summary, restored


def _alert_id(name, tier):
    return re.sub(r"[^a-z0-9-]+", "-", f"{ALERT_PREFIX}{name}-{tier}".lower())[:81]


def _alert_repeat(name, tier, streak):
    """Raise one Action Center item once the same apply failure repeats on the same main.
    Never breaks the apply path: a store problem is only printed to the worker log."""
    if streak["count"] < REPEAT_ALERT and streak["kind"] != "locks_not_restored":
        return
    try:
        import automation_actions

        _, step = classify_error(streak["last"])
        automation_actions.raise_item(
            _alert_id(name, tier),
            title=f"Owner apply of {name} ({tier}) keeps failing the same way",
            why=(
                f"The Owner apply of {name} on {tier} failed {streak['count']} time(s) in a row on main "
                f"{(streak.get('main_sha') or '')[:8]} with the same {streak['kind']} error, so pressing Apply or Re-plan "
                f"again will not help. Last error: {streak['last'][:500]}"
            ),
            action=step,
            priority="high",
            owner="owner",
            refs=[f"owner root {name}:{tier}"],
            links=[{"label": "Open the reviews page", "url": base + "/#/platform"}]
            if (base := os.environ.get("OPSCENTER_BASE_URL", ""))
            else [],
            source="Alerts",
        )
    except Exception as e:  # noqa: BLE001 - the card already shows the failure
        print(f"owner apply alert not raised for {name}:{tier}: {e}", file=sys.stderr)


def _close_alert(name, tier, reason):
    try:
        import automation_actions

        automation_actions.close_item(_alert_id(name, tier), reason)
    except Exception as e:  # noqa: BLE001
        print(f"owner apply alert not closed for {name}:{tier}: {e}", file=sys.stderr)


def _apply_failed(key, msg, **extra):
    """One place an apply failure lands: state error, and last_apply_error that survives the
    re-plans that would otherwise turn the card back into a plain waiting Apply."""
    _update(
        key,
        state="error",
        finished=_now(),
        error=msg,
        last_apply_error={"at": _now(), "message": msg},
        **extra,
    )


# Terraform refuses a saved plan once the state moved after it was made (someone applied the root another way, or main
# moved under the worktree). Nothing failed, the plan is just old. Matches only the plan_changed kind, so a lock left
# off or any real error never takes this path (layout standard rule 12).
STALE_RE = re.compile(r"Saved plan is stale|worktree moved since the plan", re.I)
STALE_PENDING_MSG = (
    "The saved plan went stale before the apply (the state changed after it was made), so it was re-planned "
    "at once. The fresh plan below still has changes: review it and apply it."
)


def _replan_after_stale(name, tier, key, msg, pr=None, head=None):
    """Re-plan straight after a stale saved plan. True when it handled the failure: a clean plan means nothing is left
    to apply, so the card clears and the repeat alert closes; a plan with changes keeps one plain line asking for a
    review of the fresh plan. False (the normal failure path runs) when it is not a stale plan or the re-plan itself
    fails. A stale plan never counts toward the repeat alert."""
    if classify_error(msg)[0] != "plan_changed" or not STALE_RE.search(msg or ""):
        return False
    try:
        plan(name, tier, **({"pr": pr, "head": head} if pr else {}))
    except Exception as e:  # noqa: BLE001 - the normal failure path reports it
        print(f"re-plan after a stale plan failed for {key}: {e}", file=sys.stderr)
        return False
    state = (_load_status().get("items", {}).get(key) or {}).get("state")
    _log({"decision": "owner_apply_stale_replanned", "root": key, "detail": msg, "state": state})
    if state == "clean":
        _update(
            key,
            last_apply_error=None,
            apply_failures=None,
            stale_replanned={"at": _now(), "state": state},
        )
        if not pr:
            _close_alert(name, tier, "The saved plan was stale and the re-plan came back clean.")
        return True
    if state == "pending":
        _update(
            key,
            last_apply_error={"at": _now(), "message": STALE_PENDING_MSG},
            apply_failures=None,
            stale_replanned={"at": _now(), "state": state},
        )
        return True
    return False


def _pr_refusal(it):
    """Why a PR prerequisite plan may not be applied, or None. It only adds or changes, never destroys."""
    c = it.get("counts") or {}
    n = (c.get("destroy") or 0) + (c.get("replace") or 0)
    behind = it.get("behind_main") or {}
    if n and behind.get("addresses"):
        k = len(behind["addresses"])
        return (
            f"This plan from the PR head would destroy {n} resource(s), and {k} of them "
            f"({behind['addresses'][0]}{' and others' if k > 1 else ''}) are declared on main and missing from the PR "
            f"branch, which is {behind['commits']} commit(s) behind main. The state holds what main applied, so they "
            "are not the PR's changes. Update the PR branch from main, then plan again. Nothing was applied."
        )
    if n:
        return (
            f"This plan from the PR head would destroy or replace {n} resource(s). A PR prerequisite apply only "
            "adds or changes, so it is refused. Merge the PR and apply the destroy from main, where it is reviewed."
        )
    return None


def _ci_rerun(key, pr, head):
    """After a PR prerequisite apply, ask the provider to re-run the PR's failed check (ci_rerun). A failure is recorded
    on the card and never fails the apply."""
    try:
        said = _hook("ci_rerun", int(pr), head, default=None)
    except Exception as e:  # noqa: BLE001 - the apply already landed
        said = f"not re-run: {str(e)[:200]}"
    if said:
        _update(key, ci_rerun={"at": _now(), "result": str(said)[:300]})


def apply(name, tier, digest, pr=None, head=None):
    """Apply the saved plan of one owner root, exactly as pinned. With pr and head it is the plan made from that PR head:
    it never carries a destroy, it leaves a hold on main's plan of the root and it asks the provider to re-run the PR's
    failed check once the apply lands."""
    key = _pr_key(name, tier, pr, head) if pr else _key(name, tier)
    stem = _stem(name, tier, pr, head)
    wt = WT_PR if pr else WT
    dec = "owner_apply_pr_" if pr else "owner_apply_"
    plan_sha = (lambda x: x.get("head_sha")) if pr else (lambda x: x.get("main_sha"))
    extra = {"pr": int(pr), "head": head} if pr else {}
    it = _load_status().get("items", {}).get(key) or {}
    log = LOGS / f"{stem}.log"
    planfile = PLANS / f"{stem}.tfplan"
    if it.get("state") != "pending" or it.get("plan_sha256") != digest or not planfile.exists():
        _apply_failed(key, "The saved plan changed before apply. Re-plan and review it again.")
        return
    if hashlib.sha256(planfile.read_bytes()).hexdigest() != digest:
        _apply_failed(key, "The saved plan file does not match what the owner reviewed. Re-plan.")
        return
    refusal = _pr_refusal(it) if pr else _ahead_refusal(name, tier, it)
    if refusal:
        _apply_failed(key, refusal)
        planfile.unlink(missing_ok=True)
        return
    _update(key, state="applying", started=_now(), error=None)
    _log(
        {
            "decision": dec + "started",
            "root": key,
            "sha": plan_sha(it),
            "plan_sha256": digest,
            "counts": it.get("counts"),
            "by": _expected_identity(),
            **extra,
        }
    )
    try:
        wt_head = _run([GIT, "-C", str(wt), "rev-parse", "HEAD"]).stdout.strip()
        if wt_head != plan_sha(it):
            raise RuntimeError("the worktree moved since the plan. Re-plan.")
        roots = {(n, t): (ts, b) for n, t, _, ts, b in owner_roots(wt)}
        ts, b = roots[(name, tier)]
        root = wt / ts["root"]
        _init(root, ts, b, log)
        # The provider may need to unprotect what the plan deletes (a lock, a policy) and must always restore it.
        show = _run([TF, "show", "-json", str(planfile)], cwd=root)
        if show.returncode:
            raise RuntimeError("terraform show failed: " + _tail(show))
        show_json = json.loads(show.stdout)
        deletes = _plan_deletes(show_json)
        guarded, shown = None, [x.get("parent") for x in it.get("lock_lifts") or []]
        gw = _hook("guarded_writes", show_json, default=None)
        if gw is not None:
            guarded = gw
        lock_state = CACHE / "locks" / f"{stem}-{int(time.time())}"
        with open(log, "a") as fh:
            fh.write(f"\napply {key} at {_now()} plan {digest}\n")
        summary, locks = _apply_with_hooks(
            key, root, planfile, deletes, lock_state, log, guarded=guarded, shown=shown
        )
        _log(
            {
                "decision": dec + "done",
                "root": key,
                "sha": plan_sha(it),
                "result": summary,
                "locks_restored": locks,
                **extra,
            }
        )
        _update(
            key,
            last_apply={
                "at": _now(),
                "result": summary,
                "sha": plan_sha(it),
                "locks_restored": locks,
            },
            last_apply_error=None,
            pending_since=None,
        )
    except Exception as e:  # noqa: BLE001
        msg = str(e)[:600]
        planfile.unlink(missing_ok=True)
        if _replan_after_stale(name, tier, key, msg, pr=pr, head=head):
            return
        kind, _ = classify_error(msg)
        prev = it.get("apply_failures") or {}
        same = prev.get("kind") == kind and prev.get("main_sha") == plan_sha(it)
        streak = {
            "kind": kind,
            "main_sha": plan_sha(it),
            "count": (prev.get("count") or 0) + 1 if same else 1,
            "since": prev.get("since") if same else _now(),
            "last": msg,
        }
        _log(
            {
                "decision": dec + "failed",
                "root": key,
                "detail": msg,
                "kind": kind,
                "repeat": streak["count"],
                **extra,
            }
        )
        _apply_failed(key, msg, apply_failures=streak)
        planfile.unlink(missing_ok=True)
        # A PR prerequisite failure stays on its own card and never raises the main root's item. A protection left
        # off is the exception: it is a live gap whichever path lifted it.
        if not pr or kind == "locks_not_restored":
            _alert_repeat(name, tier, streak)
        return
    _update(key, apply_failures=None)
    if pr:
        set_pr_hold(name, tier, pr, head, digest, it.get("resources") or [])
        _ci_rerun(key, pr, head)
        # main's plan of this root now sees the PR's resources as extra, so re-plan it at once and let the hold mark
        # it ahead of main (best effort, the periodic refresh does it otherwise).
        try:
            plan(name, tier)
        except Exception as e:  # noqa: BLE001
            print(f"main re-plan after PR apply failed for {name}:{tier}: {e}", file=sys.stderr)
        plan(name, tier, pr=pr, head=head)
    else:
        _close_alert(name, tier, "The apply succeeded.")
        # Verify: a fresh plan of the same main must come back clean.
        plan(name, tier, sha=it.get("main_sha"))
    after = _load_status()["items"].get(key, {})
    verified = after.get("state") == "clean"
    _update(key, last_apply=dict(after.get("last_apply") or {}, verified=verified))
    _log(
        {
            "decision": dec + ("verified" if verified else "unverified"),
            "root": key,
            "state": after.get("state"),
            **extra,
        }
    )


def _touches(files, name, spec, ts):
    """True when any changed file sits under the tier's root or one of the root's watch paths."""
    base = (ts.get("root") or "").rstrip("/") + "/"
    return any(f.startswith(w) or f == w for f in files for w in [base, *(spec.get("watch") or [])])


def pr_prereqs():
    """The open pull requests that change an owner root: [(name, tier, pr, head, own, title, url, draft)]. Needs the provider's
    open_prs; without it, or when the read fails, there is none (the cards of earlier reads stay as they were)."""
    prs = _hook("open_prs", default=None)
    if prs is None:
        return None
    me = _own_author().lower()
    roots = owner_roots()
    out = []
    for x in prs:
        num, head = int(x["number"]), x.get("headRefOid")
        if not head:
            continue
        files = _hook("pr_files", num, default=None)
        if files is None:
            continue
        for n, t, spec, ts, _ in roots:
            if _touches(files, n, spec, ts):
                out.append(
                    (
                        n,
                        t,
                        num,
                        head,
                        bool(me) and str(x.get("author") or "").lower() == me,
                        x.get("title"),
                        x.get("url"),
                        bool(x.get("isDraft")),
                    )
                )
    return out


def _bring_main_in(key, name, tier, pr, head):
    """PUT update-branch (through the provider) for the owner's own PR whose head is behind origin/main, once per head, before
    it is planned. True when the update was sent (the plan waits for the new head, which the next read detects).

    Skips, and plans as before, when anything is unclear: no update_branch hook, a head that moved since the card was
    detected, a head that already contains main or that git cannot compare, an update already sent for this head, or any
    read or write failure. The provider answers None for what it owns (draft, held, a live session, not the owner's)."""
    if (
        not callable(getattr(provider(), "update_branch", None))
        or os.environ.get("OWNER_ROOTS_NO_BRANCH_UPDATE") == "1"
    ):
        return False
    if (_load_status().get("items", {}).get(key) or {}).get("branch_update_sent") == head:
        return False
    try:
        ref = _hook("pr_ref", int(pr), default=None) or f"refs/pull/{int(pr)}/head"
        if _run(
            [GIT, "-C", str(SRC_REPO), "fetch", "-q", "origin", "main", str(ref)], timeout=180
        ).returncode:
            return False
        if _run([GIT, "-C", str(SRC_REPO), "rev-parse", "FETCH_HEAD"]).stdout.strip() != head:
            return False
        # 0 = already contains main, 1 = behind, anything else = cannot tell
        if (
            _run(
                [GIT, "-C", str(SRC_REPO), "merge-base", "--is-ancestor", "origin/main", head]
            ).returncode
            != 1
        ):
            return False
        got = _hook("update_branch", int(pr), head, default=None)
        if not got:
            return False
        sent, detail = got
        # Marked before it counts, so a crash or a retry can never send two updates for one head.
        _update(key, branch_update_sent=head)
        _log(
            {
                "decision": "owner_prereq_update_branch"
                if sent
                else "owner_prereq_update_branch_failed",
                "pr": int(pr),
                "head": head,
                "detail": "brought main into the branch before the prerequisite plan"
                if sent
                else " ".join(str(detail or "").split())[:200],
            }
        )
        return bool(sent)
    except Exception as e:  # noqa: BLE001 - advisory: a failure here only means the plan runs as before
        print(f"branch update skipped for {key}: {e}", file=sys.stderr)
        return False


def plan_prereqs():
    """Plan each open PR that changes an owner root from its head. Only a PR by own_author is planned (and so applied);
    another author's PR gets a card that says so and is never planned. A PR that merged, closed or moved to a new
    head leaves its old card gone. A failed read changes nothing."""
    try:
        found = pr_prereqs()
    except Exception as e:  # noqa: BLE001 - the cards stay as they were
        print(f"pr prerequisite read failed: {e}", file=sys.stderr)
        return
    if found is None:
        return
    live = set()
    for n, t, pr, head, own, title, url, draft in found:
        key = _pr_key(n, t, pr, head)
        live.add(key)
        prev = _load_status().get("items", {}).get(key) or {}
        _update(
            key,
            kind=KIND_PR,
            name=n,
            tier=t,
            pr=pr,
            head=head,
            own=own,
            title=title,
            url=url,
            draft=draft,
        )
        if not own:
            _update(key, state="foreign", finished=_now(), error=None)
        elif prev.get("state") not in ("pending", "clean", "applying") and (
            draft or not _bring_main_in(key, n, t, pr, head)
        ):
            plan(n, t, pr=pr, head=head)
    for k, it in list(_load_status().get("items", {}).items()):
        if it.get("kind") == KIND_PR and k not in live and it.get("state") != "gone":
            _update(k, state="gone", finished=_now())
            (PLANS / f"{_stem(it['name'], it['tier'], it['pr'], it['head'])}.tfplan").unlink(
                missing_ok=True
            )


def plan_all():
    sha = _checkout_main()
    seen = set()
    for n, t, _, _, _ in owner_roots():
        seen.add(_key(n, t))
        plan(n, t, sha=sha)
    plan_prereqs()
    st = _load_status()
    for k, it in list(st.get("items", {}).items()):
        if k not in seen and it.get("kind") != KIND_PR:
            _update(k, state="gone")


# ---- auth heal ----
# A card whose plan failed on a sign-in used to stay "sign-in needed" until a click, and the sign-in worker only
# re-planned main's roots. A card in state auth is now re-planned by itself as soon as the provider's session says open,
# at most once per AUTH_RETRY_GAP_S per card so a failure that is not the sign-in cannot loop. Only the owner's own
# non-draft PRs plan by themselves: another author's PR runs unmerged code and waits for review. Without a provider
# session hook none of this runs.


def _heal_eligible(it):
    if it.get("state") != "auth":
        return False
    if it.get("kind") == KIND_PR:
        return bool(it.get("own")) and not it.get("draft")
    return True


def _heal_due(it, now=None):
    """True when this card has not been re-planned in the last AUTH_RETRY_GAP_S."""
    now = time.time() if now is None else now
    return now - _epoch(it.get("healed_at")) >= AUTH_RETRY_GAP_S


def _clear_heal_marks():
    """A sign-in that just landed makes every waiting card due at once."""
    with open(STATUS_LOCK, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = _load_status()
        for it in st.get("items", {}).values():
            it.pop("healed_at", None)
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        os.replace(tmp, STATUS)


def heal_candidates(st=None):
    """Keys of the cards a sign-in failure left that may be re-planned now, main roots before PR cards."""
    st = st or _load_status()
    keys = [k for k, it in st.get("items", {}).items() if _heal_eligible(it) and _heal_due(it)]
    keys.sort(key=lambda k: (st["items"][k].get("kind") == KIND_PR, k))
    return keys


def heal_items(main=True):
    """Re-plan every healable card. Runs under the operation lock (spawn heal, or the sign-in worker)."""
    keys = heal_candidates(_load_status())
    sha = None
    for k in keys:
        it = _load_status().get("items", {}).get(k) or {}
        if it.get("kind") == KIND_PR:
            _update(k, healed_at=_now())
            plan(it["name"], it["tier"], pr=int(it["pr"]), head=it["head"])
        elif main:
            _update(k, healed_at=_now())
            sha = sha or _checkout_main()
            plan(it["name"], it["tier"], sha=sha)


def heal_tick(sess=None):
    """Server tick: when the sign-in is good and a card waits on it, start the heal worker. True when started.
    Without a provider session hook, or with no waiting card, nothing runs and the provider is never asked."""
    st = _load_status()
    if not any(_heal_eligible(it) for it in st.get("items", {}).values()):
        return False
    sess = sess or session_state()
    if not sess or sess["state"] != "open" or not heal_candidates(st):
        return False
    return spawn("heal")


# ---- sign-in ----
# Every Sign in click used to start another background sign-in prompt and leave the last one waiting, so
# five prompts sat open at once and nothing told me whether one had landed (2026-10-23). Now one
# worker owns the prompt: a new click ends the previous worker (by its process group, after
# checking its command line), the worker waits for sign-in prompt, checks the account, and re-plans
# every root itself. signin.json carries the state the card shows.


def _signin_load():
    try:
        return json.loads(SIGNIN.read_text())
    except (OSError, ValueError):
        return {}


def _signin_set(**fields):
    CACHE.mkdir(parents=True, exist_ok=True)
    st = _signin_load()
    st.update(fields)
    tmp = SIGNIN.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    os.replace(tmp, SIGNIN)
    return st


def _is_signin_worker(pid):
    """True when pid is alive and is our sign-in worker (never kill a reused pid)."""
    if not pid:
        return False
    try:
        out = subprocess.run(
            ["ps", "-o", "command=", "-p", str(int(pid))],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    cmd = out.stdout.strip()
    return out.returncode == 0 and "owner_roots.py" in cmd and cmd.rstrip().endswith(" signin")


def _take_op_lock(fh, wait_s):
    """Wait up to wait_s for the operation lock (a running plan or apply finishes first)."""
    end = time.time() + wait_s
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.time() >= end:
                return False
            time.sleep(SIGNIN_POLL_S)


def signin_worker():
    """One sign-in prompt (the provider's command). On success as the expected account, re-plan every root under the
    operation lock."""
    LOGS.mkdir(parents=True, exist_ok=True)
    _signin_set(
        state="waiting", pid=os.getpid(), started=_now(), finished=None, user=None, error=None
    )
    argv = _hook("signin_cmd", default=None)
    if not argv:
        _signin_set(
            state="failed",
            finished=_now(),
            error="No sign-in is configured (OWNER_ROOTS_PROVIDER signin_cmd).",
        )
        return 1
    errlog = LOGS / "signin.log"
    with open(errlog, "w") as fh:
        # The prompt gets its own process group so ending it also ends anything it started.
        p = subprocess.Popen(
            [str(a) for a in argv],
            stdout=subprocess.DEVNULL,
            stderr=fh,
            stdin=subprocess.DEVNULL,
            env=_env(),
            preexec_fn=os.setpgrp,
        )

        def _end_prompt(*_):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGTERM)

        def _on_term(*_):
            _end_prompt()
            sys.exit(143)

        signal.signal(signal.SIGTERM, _on_term)
        try:
            code = p.wait(timeout=SIGNIN_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            _end_prompt()
            p.wait()
            _signin_set(
                state="failed",
                finished=_now(),
                error=f"The sign-in was not finished within {SIGNIN_TIMEOUT_S // 60} minutes. Press Sign in again.",
            )
            return 1
    if code != 0:
        tail = " ".join(errlog.read_text(errors="replace").split())[-400:]
        _signin_set(
            state="failed",
            finished=_now(),
            error=f"The sign-in failed (exit {code}). {tail}".strip(),
        )
        return 1
    want = _expected_identity()
    user = _identity()
    if want and user.lower() != want.lower():
        _signin_set(
            state="failed",
            finished=_now(),
            user=user,
            error=f"Signed in as {user or 'nobody'}, not {want}. Press Sign in and pick {want}.",
        )
        return 1
    _signin_set(state="replanning", user=user)
    with open(LOCK, "a") as lk:
        if not _take_op_lock(lk, SIGNIN_LOCK_WAIT_S):
            _signin_set(
                state="failed",
                finished=_now(),
                error="Signed in, but another plan or apply held the lock for 30 minutes. Press Re-plan.",
            )
            return 1
        _clear_heal_marks()
        plan_all()
        heal_items(
            main=False
        )  # the owner's PR cards that failed on the sign-in, plan_all only covers main's roots
    _signin_set(state="done", finished=_now())
    return 0


def signin_view():
    """What the card shows about the sign-in. A waiting or re-planning worker that died is failed."""
    st = _signin_load()
    if st.get("state") in ("waiting", "replanning") and not _is_signin_worker(st.get("pid")):
        st = dict(
            st, state="failed", error="The sign-in stopped before it finished. Press Sign in again."
        )
    return {k: st.get(k) for k in ("state", "started", "finished", "user", "error")} if st else None


def start_signin():
    """End our previous waiting sign-in worker (its whole process group, so its sign-in prompt too), then
    start one fresh prompt. A worker that already signed in and is re-planning is left alone."""
    sess = session_state(fresh=True)
    if sess and sess["state"] == "open" and heal_candidates():
        if spawn("heal"):
            return False, (
                "You are signed in and the sign-in is still open, so I did not open a prompt. "
                "I am re-planning the cards that asked for a sign-in."
            )
        return (
            False,
            "You are already signed in, and an Owner root operation is running. The cards re-plan right after it.",
        )
    prev = _signin_load()
    pid = prev.get("pid")
    if prev.get("state") == "replanning" and _is_signin_worker(pid):
        return False, "You are already signed in, and every Owner root is being re-planned now."
    ended = False
    if prev.get("state") == "waiting" and _is_signin_worker(pid):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(int(pid), signal.SIGTERM)
            ended = True
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / "worker.log", "a") as out:
        p = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "signin"],
            stdout=out,
            stderr=out,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=_env(),
        )
    threading.Thread(target=p.wait, daemon=True).start()  # reap it, the server is long-lived
    _signin_set(state="waiting", pid=p.pid, started=_now(), finished=None, user=None, error=None)
    note = " The earlier prompt was closed, so use the newest one." if ended else ""
    want = _expected_identity()
    who = f" as {want}" if want else ""
    return (
        True,
        f"Opened the sign-in. Sign in{who}. Every Owner root is re-planned by itself once it lands.{note}",
    )


# ---- server side ----


def _running():
    """True when a worker holds the operation lock."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(fh, fcntl.LOCK_UN)
    return False


def spawn(*args):
    """Start a detached worker (survives a server restart). Refuses while one is running."""
    if _running():
        return False
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / "worker.log", "a") as out:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), *args],
            stdout=out,
            stderr=out,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=_env(),
        )
    return True


_MAIN = {"at": 0.0, "sha": None, "busy": False}
_MAIN_LOCK = threading.Lock()


def _read_main():
    try:
        out = _run(
            [GIT, "-C", str(SRC_REPO), "ls-remote", "origin", "refs/heads/main"], timeout=30
        ).stdout.split()
        sha = out[0] if out else None
    except (OSError, subprocess.SubprocessError):
        sha = None
    with _MAIN_LOCK:
        if sha or time.time() - _MAIN["at"] > 3 * MAIN_TTL_S:
            _MAIN["sha"] = sha
        _MAIN["at"] = time.time()
        _MAIN["busy"] = False


def live_main():
    """origin/main sha from GitHub (ls-remote). Served from cache, refreshed in the background once it is
    MAIN_TTL_S old, so a page GET never waits on git. The first call blocks once. None when unknown."""
    with _MAIN_LOCK:
        cold = _MAIN["at"] == 0.0 and not _MAIN["busy"]
        stale = time.time() - _MAIN["at"] > MAIN_TTL_S and not _MAIN["busy"]
        if cold or stale:
            _MAIN["busy"] = True
    if cold:
        _read_main()
    elif stale:
        threading.Thread(target=_read_main, daemon=True).start()
    return _MAIN["sha"]


def get():
    """Items with a phase the UI renders as is: needs_me (the owner can act on it now), in_flight (a plan or
    apply runs, or main moved so the plan is being redone), idle (clean). A card is only actionable
    when the server could actually carry the action out. The server thread runs
    maybe_refresh() every 60 s, so this GET only reads."""
    st = _load_status()
    running = _running()
    live = live_main()
    items = []
    now = time.time()
    sess = session_cached()
    sess_open = bool(sess and sess["state"] == "open")
    for k, it in sorted(st.get("items", {}).items()):
        state = it.get("state")
        if state == "gone":
            continue
        healing = sess_open and _heal_eligible(it) and _heal_due(it, now)
        planned = it.get("planned_at") or it.get("finished")
        age = now - _epoch(planned) if planned else None
        moved = bool(
            live and it.get("main_sha") and it["main_sha"] != live and state in ("pending", "clean")
        )
        if (
            state in ("planning", "applying")
            or (state == "pending" and moved)
            or (running and state in ("pending", "error", "auth"))
            or healing
        ):
            phase = "in_flight"
        elif state in ("pending", "error", "auth"):
            phase = "needs_me"
        else:
            phase = "idle"
        kind, step = classify_error(it.get("error")) if state in ("error", "auth") else (None, None)
        ahead = it.get("ahead_of_main") if state == "pending" and _holds().get(k) else None
        items.append(
            dict(
                it,
                healing=healing,
                lock_lift_lines=(
                    owner_protections.guard_lines(it.get("lock_lifts"))
                    if state == "pending" and it.get("plan_sha256")
                    else []
                ),
                working_text=(
                    "The sign-in is good again, so I am re-planning this by myself."
                    if healing and state == "auth"
                    else None
                ),
                ahead_of_main=ahead,
                ahead_text=_ahead_text(ahead) if ahead else None,
                key=k,
                stale=bool(age and age > STALE_S),
                plan_file=None,
                main_moved=moved,
                phase=phase,
                error_kind=kind,
                error_next=step,
            )
        )
    return {
        "items": items,
        "running": running,
        "live_main": live,
        "updated": st.get("updated"),
        "signin": signin_view(),
        "session": sess
        if sess is not None or callable(getattr(provider(), "session", None))
        else None,
    }


def needs_me(view):
    """Cards the owner can act on right now (see get() for the phase rules)."""
    return [x for x in view["items"] if x.get("phase") == "needs_me"]


def configured():
    """True when the clone of the infrastructure repo exists, so there is something to plan."""
    return (SRC_REPO / ".git").exists()


def maybe_refresh():
    """Re-plan every root when main moved past any plan (once per main sha) or the newest plan is
    older than REFRESH_S. Called by the server thread every minute and on every GET."""
    if not configured():
        return
    refresh_holds()
    st = _load_status()
    try:
        if heal_tick():
            return
    except Exception as e:  # noqa: BLE001 - the heal check never stops the main refresh
        print(f"owner auth heal failed: {e}", file=sys.stderr)
    items = [
        i
        for i in st.get("items", {}).values()
        if i.get("state") != "gone" and i.get("kind") != KIND_PR
    ]
    newest = max((_epoch(i.get("finished")) for i in items if i.get("finished")), default=0)
    live = live_main()
    moved = bool(live and any(i.get("main_sha") and i["main_sha"] != live for i in items))
    if moved and st.get("auto_planned_sha") != live:
        if spawn("plan-all"):
            _set_top(auto_planned_sha=live)
        return
    if time.time() - newest > REFRESH_S:
        spawn("plan-all")


def _set_top(**fields):
    with open(STATUS_LOCK, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = _load_status()
        st.update(fields)
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        os.replace(tmp, STATUS)


def _epoch(s):
    try:
        return (
            dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
            .replace(tzinfo=dt.timezone.utc)
            .timestamp()
        )
    except (TypeError, ValueError):
        return 0


def request(payload, act):
    """Server entry for POST /api/owner-roots/<act>. Returns (code, body)."""
    st = _load_status().get("items", {})
    if act == "signin":
        _started, note = start_signin()
        return 202, {"done": [note]}
    if act == "plan-all":
        return (
            (202, {"done": ["re-planning every Owner root"]})
            if spawn("plan-all")
            else (409, {"error": "a plan or apply is already running"})
        )
    name, tier = str(payload.get("name") or ""), str(payload.get("tier") or "")
    pr, head = payload.get("pr"), str(payload.get("head") or "")
    if pr not in (None, ""):
        return _pr_request(st, act, name, tier, pr, head, payload)
    key = _key(name, tier)
    if key not in st:
        return 404, {"error": f"{key} is not an Owner-applied root I track"}
    if act == "plan":
        return (
            (202, {"done": [f"re-planning {key}"]})
            if spawn("plan", name, tier)
            else (409, {"error": "a plan or apply is already running"})
        )
    if act == "apply":
        it = st[key]
        if it.get("state") != "pending":
            return 409, {"error": f"{key} has nothing to apply ({it.get('state')})."}
        if payload.get("plan_sha256") != it.get("plan_sha256"):
            return 409, {
                "error": "The plan changed since you loaded it. Refresh and review it again."
            }
        ahead = _ahead_refusal(name, tier, it)
        if ahead:
            return 409, {"error": ahead}
        if str(payload.get("confirm") or "").strip() != name:
            return 400, {"error": f"Type {name} to confirm."}
        if time.time() - _epoch(it.get("planned_at")) > STALE_S:
            return 409, {"error": "The plan is more than a day old. Re-plan first."}
        live = _run(
            [GIT, "-C", str(SRC_REPO), "ls-remote", "origin", "refs/heads/main"], timeout=60
        ).stdout.split()
        if not live or live[0] != it.get("main_sha"):
            return 409, {"error": "main moved since this plan. Re-plan first."}
        if not spawn("apply", name, tier, it["plan_sha256"]):
            return 409, {"error": "a plan or apply is already running"}
        return 202, {"done": [f"applying the saved plan for {key}, then re-planning to verify"]}
    return 404, {"error": "unknown action"}


def _pr_request(st, act, name, tier, pr, head, payload):
    """POST /api/owner-roots/plan|apply with pr and head: the prerequisite card of a pull request."""
    try:
        pr = int(pr)
    except (TypeError, ValueError):
        return 400, {"error": "pr must be a number"}
    key = _pr_key(name, tier, pr, head)
    it = st.get(key)
    if not it or it.get("kind") != KIND_PR or it.get("state") == "gone":
        return 404, {"error": f"{key} is not a pull request prerequisite I track"}
    if not it.get("own"):
        return 403, {
            "error": f"PR #{pr} is not yours. Only a PR by {_own_author() or 'you'} is applied."
        }
    if act == "plan":
        return (
            (202, {"done": [f"re-planning {key}"]})
            if spawn("plan-pr", name, tier, str(pr), head)
            else (409, {"error": "a plan or apply is already running"})
        )
    if act != "apply":
        return 404, {"error": "unknown action"}
    if it.get("state") != "pending":
        return 409, {"error": f"{key} has nothing to apply ({it.get('state')})."}
    if payload.get("plan_sha256") != it.get("plan_sha256"):
        return 409, {"error": "The plan changed since you loaded it. Refresh and review it again."}
    why = _pr_refusal(it)
    if why:
        return 409, {"error": why}
    if str(payload.get("confirm") or "").strip() != name:
        return 400, {"error": f"Type {name} to confirm."}
    if time.time() - _epoch(it.get("planned_at")) > STALE_S:
        return 409, {"error": "The plan is more than a day old. Re-plan first."}
    state, _oid = _pr_state(pr)
    if state != "open":
        return 409, {"error": f"PR #{pr} is {state}, not open. Re-plan from main instead."}
    if not spawn("apply-pr", name, tier, str(pr), head, it["plan_sha256"]):
        return 409, {"error": "a plan or apply is already running"}
    return 202, {"done": [f"applying the saved plan for {key}, then re-planning to verify"]}


GUARD_REFUSED = 3
_ROOT_RE = re.compile(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+$")


class _Args(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def guard_main(argv):
    """`guard <name> <tier> [--allow-pr N ...] [--allow-missing-status]`. Exit 0 ok, 3 refused, with the cause printed.
    Fails closed: a status file that is corrupt or unreadable refuses, and so does a missing one unless
    --allow-missing-status says this install has never recorded a hold."""
    ap = _Args(prog="owner_roots.py guard")
    ap.add_argument("name")
    ap.add_argument("tier")
    ap.add_argument("--allow-pr", type=int, action="append", default=[])
    ap.add_argument("--allow-missing-status", action="store_true")
    try:
        a = ap.parse_args(argv)
    except ValueError as e:
        print(f"owner-roots guard: {e}", file=sys.stderr)
        return 2
    st, cause = _read_status_strict()
    if cause:
        if not (cause.startswith("missing") and a.allow_missing_status):
            print(f"REFUSED (fail closed): {cause}")
            return GUARD_REFUSED
        st = {"items": {}}
    try:
        it = (st.get("items") or {}).get(_key(a.name, a.tier)) or {}
        why = guard_refusal(a.name, a.tier, it, allow=a.allow_pr, holds=st.get("pr_applied") or {})
    except Exception as e:  # noqa: BLE001 - fail closed: a hold or plan record the guard cannot read refuses
        print(
            f"REFUSED (fail closed): the status could not be checked ({type(e).__name__}: {str(e)[:200]})"
        )
        return GUARD_REFUSED
    print(why or "ok")
    return GUARD_REFUSED if why else 0


def log_main(argv):
    """Terminal apply logging: --log-start or --log-done appends owner_apply_started or owner_apply_done to the
    decisions log in the module's own record shape, so an owner apply run from a terminal is attributed like one run
    from the Ops Center. Exit 0 logged, 2 bad arguments or a write error."""
    ap = _Args(prog="owner_roots.py")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--log-start", action="store_true")
    mode.add_argument("--log-done", action="store_true")
    ap.add_argument("--root", required=True, help="<root name>:<tier>")
    ap.add_argument("--sha", required=True)
    ap.add_argument("--by", default=None)
    ap.add_argument("--result", default="terminal apply")
    try:
        a = ap.parse_args(argv)
    except ValueError as e:
        print(f"owner-roots: {e}", file=sys.stderr)
        return 2
    if not _ROOT_RE.match(a.root):
        print("owner-roots: --root must look like name:tier", file=sys.stderr)
        return 2
    if a.log_start:
        try:
            by = a.by if a.by is not None else _expected_identity()
        except ProviderRefused as e:
            print(f"owner-roots: {e}", file=sys.stderr)
            return 2
        if not by:
            print(
                "owner-roots: --by is required when no provider names the expected identity",
                file=sys.stderr,
            )
            return 2
        rec = {"decision": "owner_apply_started", "root": a.root, "sha": a.sha, "by": by.lower()}
    else:
        rec = {
            "decision": "owner_apply_done",
            "root": a.root,
            "sha": a.sha,
            "result": a.result,
            "locks_restored": 0,
        }
    try:
        _log(rec)
    except OSError as e:
        print(f"owner-roots: could not write the log: {e}", file=sys.stderr)
        return 2
    print(f"owner-roots: logged {rec['decision']} for {a.root}")
    return 0


def main(argv):
    CACHE.mkdir(parents=True, exist_ok=True)
    if argv[:1] == ["signin"]:
        return signin_worker()  # takes the operation lock itself, only after the sign-in lands
    if any(x in ("--log-start", "--log-done") for x in argv):
        return log_main(argv)
    if argv[:1] == [
        "guard"
    ]:  # read only: exit 3 when the saved plan would undo a PR's branch apply
        return guard_main(argv[1:])
    with open(LOCK, "a") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("another owner-root operation is running")
            return 3
        if argv[:1] == ["plan-all"]:
            plan_all()
        elif argv[:1] == ["heal"]:
            heal_items()
        elif argv[:1] == ["plan"] and len(argv) == 3:
            plan(argv[1], argv[2])
        elif argv[:1] == ["apply"] and len(argv) == 4:
            apply(argv[1], argv[2], argv[3])
        elif argv[:1] == ["plan-pr"] and len(argv) == 5:
            plan(argv[1], argv[2], pr=int(argv[3]), head=argv[4])
        elif argv[:1] == ["apply-pr"] and len(argv) == 6:
            apply(argv[1], argv[2], argv[5], pr=int(argv[3]), head=argv[4])
        else:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
