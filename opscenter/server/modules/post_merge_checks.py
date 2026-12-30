#!/usr/bin/env python3
"""
post_merge_checks.py
Purpose: A merged pull request leaves every page, so a check that can only run after the merge (the first live run of a changed job, a dashboard
         value, an apply that adds columns) leaves no trace. This store keeps one entry per merged pull request that still has a check pending, and
         the reviews page shows it until the check passes. A failed check stays until it is dealt with. Every check names an owner and a way to end:
         a due date, an automatic closer, or both. A check past its due date, or whose job closer is gone or disabled, is flagged, and `sync` keeps
         ONE Action Center item for the whole flagged set. The id of that item comes from the sorted keys, so the same set updates in place, a
         changed set is a new item and the old one closes, and a clean store closes everything.
Date:    2026-12-30
Notes:   Opt in. With no provider (`OPSCENTER_POST_MERGE_PROVIDER` unset) there is no route, nothing is imported and no file is created. The route
         only reads. This CLI is the one writer: writes are atomic and hold a file lock, and a store that cannot be read is never overwritten.
Provider (`path/to/file.py:ClassName`), every method optional:
         authorize(headers, "postmerge.read", None) -> actor | falsy     the null default refuses everything
         pr_url(repo, pr) -> url                                         the page of a pull request, used when `add` gets no --url
Settings: `OPSCENTER_POST_MERGE_FILE`         the store (default: the dashboard folder's post-merge-checks.json)
         `OPSCENTER_POST_MERGE_REPO`         the repository used when --repo is not given (default: none, --repo is then required)
         `OPSCENTER_POST_MERGE_TZ`           the time zone a due date is read in (default: UTC)
         `OPSCENTER_POST_MERGE_LINK`         the address of the reviews page put on the Action Center item (default: none, no link)
Route:   GET /api/post-merge       {items, open, failed, error}
Usage:   post_merge_checks.py add --pr N --title T --check TEXT --owner WHO (--due YYYY-MM-DD | --closer KIND:ID) [--repo R] [--url U]
         post_merge_checks.py amend --pr N [--repo R] [--owner WHO] [--due YYYY-MM-DD] [--closer KIND:ID] [--check TEXT]
         post_merge_checks.py pass --pr N [--repo R] [--note TEXT]
         post_merge_checks.py fail --pr N [--repo R] --note TEXT
         post_merge_checks.py list
         post_merge_checks.py sync [--dry-run]
         KIND is cron (a job id in the agent home's jobs.json) or workflow (a workflow file name, taken as given).
Exit:    0 on success, 1 on a refused value, an unknown pull request or a store that cannot be read.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import optional_provider as op  # noqa: E402
import paths  # noqa: E402

KEEP_PASSED_HOURS = 24  # a passed check stays on the page this long, then drops
STALE_HOURS = 48  # a pending check with no due date is flagged this long after it was added
ITEM_PREFIX = "post-merge-"
SOURCE = "Post-merge checks"
CLOSER_KINDS = ("cron", "workflow")
DUE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ORDER = {"failed": 0, "pending": 1, "passed": 2}


class StoreUnreadable(Exception):
    """The store exists and cannot be read. Unknown is never an empty list, and it is never written over."""


def store_path():
    return Path(
        os.environ.get("OPSCENTER_POST_MERGE_FILE")
        or paths.dashboard_dir() / "post-merge-checks.json"
    )


def _zone():
    name = os.environ.get("OPSCENTER_POST_MERGE_TZ", "").strip() or "UTC"
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"OPSCENTER_POST_MERGE_TZ is not a time zone: {name}") from exc


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s):
    try:
        return dt.datetime.strptime(s or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _load():
    try:
        doc = json.loads(store_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise StoreUnreadable(f"the store could not be read: {type(exc).__name__}") from exc
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        raise StoreUnreadable("the store has no items list")
    return [i for i in items if isinstance(i, dict)]


def _save(items):
    out = store_path()
    fd, tmp = tempfile.mkstemp(dir=str(out.parent), prefix=".post-merge.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"updated_utc": _iso(_now()), "items": items}, f, indent=2)
            f.write("\n")
        os.replace(tmp, out)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def _locked():
    """One writer at a time over the whole read, change and write, so two sessions never lose an entry."""
    out = store_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out.parent / f".{out.name}.lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _repo(repo):
    name = (repo or "").strip() or os.environ.get("OPSCENTER_POST_MERGE_REPO", "").strip()
    if not name:
        raise ValueError("name the repository with --repo, or set OPSCENTER_POST_MERGE_REPO")
    return name


def _key(repo, pr):
    return f"{repo}#{pr}"


def _jobs():
    """The scheduled job list, or None when it cannot be read."""
    try:
        doc = json.loads((paths.agent_home() / "cron" / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    jobs = doc.get("jobs") if isinstance(doc, dict) else None
    return jobs if isinstance(jobs, list) else None


def _cron_state(job_id, jobs):
    """live, dead or unknown. A job that is missing or disabled is dead. An unreadable list is unknown, which reads as neither dead nor fine."""
    if jobs is None:
        return "unknown"
    for j in jobs:
        if isinstance(j, dict) and j.get("id") == job_id:
            return "live" if j.get("enabled") else "dead"
    return "dead"


def _check_closer(closer):
    kind, _, ident = (closer or "").strip().partition(":")
    ident = ident.strip()
    if kind not in CLOSER_KINDS or not ident:
        raise ValueError("closer must be cron:<job id> or workflow:<workflow file name>")
    if kind == "cron" and _cron_state(ident, _jobs()) == "dead":
        raise ValueError(f"job {ident} does not exist or is disabled, name a closer that runs")
    return f"{kind}:{ident}"


def _check_due(due):
    if not DUE_RE.match(due):
        raise ValueError("due must be YYYY-MM-DD")
    try:
        dt.date.fromisoformat(due)
    except ValueError as exc:
        raise ValueError(f"due is not a real date: {due}") from exc
    return due


def _url(repo, pr, url, provider):
    text = (url or "").strip()
    if not text:
        fn = op.method(provider, "pr_url")
        text = str(fn(repo, pr) or "").strip() if fn else ""
    if text and not text.startswith(("https://", "http://")):
        raise ValueError("url must start with http or https")
    return text


def add(pr, title, check, repo="", url="", owner="", due="", closer="", provider=None):
    """Register a check. It must say who closes it and how it ends. Adding the same pull request again replaces its entry."""
    repo = _repo(repo)
    for name, val in (("title", title), ("check", check)):
        if not (val or "").strip():
            raise ValueError(f"{name} is required")
    if not (owner or "").strip():
        raise ValueError("owner is required: name the person or the job that closes this check")
    due, closer = (due or "").strip(), (closer or "").strip()
    if not due and not closer:
        raise ValueError("a check needs a due date (--due) or a closer (--closer)")
    entry = {
        "key": _key(repo, pr),
        "repo": repo,
        "pr": pr,
        "title": title.strip(),
        "check": check.strip(),
        "url": _url(repo, pr, url, provider),
        "owner": owner.strip(),
        "due": _check_due(due) if due else "",
        "closer": _check_closer(closer) if closer else "",
        "status": "pending",
        "note": "",
        "added_utc": _iso(_now()),
        "closed_utc": None,
    }
    with _locked():
        _save([i for i in _load() if i.get("key") != entry["key"]] + [entry])
    return entry


def amend(pr, repo="", owner="", due="", closer="", check=""):
    """Change a pending check. Only the fields given change, the entry keeps its added date, and the rules of `add` apply to the result."""
    given = {
        k: (v or "").strip()
        for k, v in (("owner", owner), ("due", due), ("closer", closer), ("check", check))
    }
    given = {k: v for k, v in given.items() if v}
    if not given:
        raise ValueError("name at least one of --owner, --due, --closer, --check")
    if "due" in given:
        _check_due(given["due"])
    if "closer" in given:
        given["closer"] = _check_closer(given["closer"])
    key = _key(_repo(repo), pr)
    with _locked():
        items = _load()
        for i in items:
            if i.get("key") != key:
                continue
            if i.get("status") != "pending":
                raise ValueError(
                    f"only a pending check can be amended, this one is {i.get('status')}"
                )
            new = {**i, **given}
            if not new.get("owner") or not (new.get("due") or new.get("closer")):
                raise ValueError("the result must keep an owner and a due date or a closer")
            i.update(given)
            _save(items)
            return i
    raise KeyError(key)


def close(pr, status, note="", repo=""):
    """Record the verdict, passed or failed. A failed check needs a note and stays open."""
    if status not in ("passed", "failed"):
        raise ValueError("status must be passed or failed")
    if status == "failed" and not (note or "").strip():
        raise ValueError("a failed check needs a note that says what failed")
    key = _key(_repo(repo), pr)
    with _locked():
        items = _load()
        for i in items:
            if i.get("key") == key:
                i["status"], i["note"] = status, (note or "").strip()
                i["closed_utc"] = _iso(_now()) if status == "passed" else None
                _save(items)
                return i
    raise KeyError(key)


def _problem(i, age_h, today, jobs):
    """Why an open entry needs attention, or an empty string."""
    if i.get("status") == "failed":
        return "failed, " + (i.get("note") or "no note")[:120]
    if i.get("status") != "pending":
        return ""
    closer = i.get("closer") or ""
    if closer.startswith("cron:") and _cron_state(closer[5:], jobs) == "dead":
        return f"its closer {closer} no longer exists or is disabled"
    due = i.get("due") or ""
    if due:
        return f"past its due date {due}" if today > due else ""
    if age_h is not None and age_h > STALE_HOURS:
        return f"open {int(age_h // 24)} days with no verdict and no due date"
    return ""


def view(now=None):
    """What the page shows. Ages are worked out at read time and a passed entry drops after KEEP_PASSED_HOURS. `problem` says why an entry needs
    attention, `stale` is true for a pending one that does. Raises StoreUnreadable, so a caller can never mistake unknown for empty."""
    now = now or _now()
    today = now.astimezone(_zone()).date().isoformat()
    items = _load()
    jobs = _jobs() if any(str(i.get("closer") or "").startswith("cron:") for i in items) else None
    out = []
    for i in items:
        added, closed = _parse(i.get("added_utc")), _parse(i.get("closed_utc"))
        age_h = round((now - added).total_seconds() / 3600, 1) if added else None
        if i.get("status") == "passed" and (
            closed is None or (now - closed).total_seconds() > KEEP_PASSED_HOURS * 3600
        ):
            continue
        problem = _problem(i, age_h, today, jobs)
        out.append(
            {
                **i,
                "age_hours": age_h,
                "problem": problem,
                "stale": i.get("status") == "pending" and bool(problem),
            }
        )
    out.sort(key=lambda r: (ORDER.get(r.get("status"), 3), r.get("added_utc") or ""))
    failed = sum(1 for r in out if r.get("status") == "failed")
    return {
        "items": out,
        "open": failed + sum(1 for r in out if r.get("status") == "pending"),
        "failed": failed,
        "error": None,
    }


def _set_id(keys):
    # An id, not a security use.
    return ITEM_PREFIX + hashlib.sha256("|".join(sorted(keys)).encode()).hexdigest()[:8]


def sync(dry_run=False, now=None):
    """Keep one Action Center item for the whole set that needs a verdict. An unreadable store leaves the board as it is."""
    import automation_actions as board

    try:
        rows = [r for r in view(now)["items"] if r.get("problem")]
    except StoreUnreadable as exc:
        return {"skipped": str(exc), "raised_or_updated": 0, "closed": 0, "dry_run": dry_run}
    store = board._load()["items"]
    open_ids = [k for k, e in store.items() if k.startswith(ITEM_PREFIX) and not e.get("closed")]
    keep, raised, closed = "", 0, 0
    if rows:
        keep = _set_id([r["key"] for r in rows])
        n = len(rows)
        lines = [
            f"{r['repo'].split('/')[-1]}#{r['pr']} {(r.get('title') or '')[:70]}: {r['problem']}"
            for r in sorted(rows, key=lambda x: (x["repo"], x["pr"]))
        ]
        title = f"{n} post-merge check{'' if n == 1 else 's'} need{'s' if n == 1 else ''} a verdict"
        why = f"A merged pull request has a check nobody has closed. {' | '.join(lines)}"
        prev = store.get(keep) or {}
        same = (
            bool(prev)
            and not prev.get("closed")
            and prev.get("why") == board._ascii(why)
            and prev.get("title") == board._ascii(title)
        )
        if not same:
            link = os.environ.get("OPSCENTER_POST_MERGE_LINK", "").strip()
            if not dry_run:
                board.raise_item(
                    keep,
                    title=title,
                    why=why,
                    action="Run each check, read the evidence live and close it with post_merge_checks.py pass or fail, or give it a closer.",
                    priority="high" if any(r["status"] == "failed" for r in rows) else "medium",
                    links=[{"label": "Open the checks", "url": link}]
                    if link.startswith(("https://", "http://"))
                    else [],
                    source=SOURCE,
                )
            raised = 1
    for iid in open_ids:
        if iid != keep:
            if not dry_run:
                board.close_item(
                    iid, "The set of checks needing a verdict changed or every check has one."
                )
            closed += 1
    return {
        "flagged": len(rows),
        "item": keep,
        "raised_or_updated": raised,
        "closed": closed,
        "dry_run": dry_run,
    }


def register(r, provider):
    def read(q):
        op.actor_of(q.headers, provider, "postmerge.read")
        try:
            return view()
        except StoreUnreadable as exc:
            return {"items": [], "open": None, "failed": None, "error": str(exc)}

    r.add("GET", "/api/post-merge", read, name="post_merge.get")


def main(argv=None):
    p = argparse.ArgumentParser(description="Checks that can only run after a pull request merged.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name, help_text, fields=(), required=()):
        c = sub.add_parser(name, help=help_text)
        c.add_argument("--pr", type=int, required=True)
        c.add_argument("--repo", default="")
        for f in fields:
            c.add_argument(f"--{f}", default="", required=f in required)

    command(
        "add",
        "register a check",
        ("title", "check", "url", "owner", "due", "closer"),
        ("title", "check", "owner"),
    )
    command("amend", "change a pending check", ("owner", "due", "closer", "check"))
    command("pass", "record that a check passed", ("note",))
    command("fail", "record that a check failed", ("note",), ("note",))
    sub.add_parser("list", help="print what the page shows")
    sub.add_parser("sync", help="keep the one Action Center item").add_argument(
        "--dry-run", action="store_true"
    )
    a = p.parse_args(argv)
    try:
        if a.cmd == "add":
            provider = op.load("OPSCENTER_POST_MERGE_PROVIDER")
            out = add(
                a.pr, a.title, a.check, a.repo, a.url, a.owner, a.due, a.closer, provider=provider
            )
        elif a.cmd == "amend":
            out = amend(a.pr, a.repo, a.owner, a.due, a.closer, a.check)
        elif a.cmd in ("pass", "fail"):
            out = close(a.pr, "passed" if a.cmd == "pass" else "failed", a.note, a.repo)
        elif a.cmd == "sync":
            out = sync(a.dry_run)
        else:
            out = view()
    except KeyError as exc:
        print(f"unknown entry {exc}", file=sys.stderr)
        return 1
    except (ValueError, StoreUnreadable, op.ProviderRefused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2))
    return 1 if out.get("skipped") else 0


if __name__ == "__main__":
    sys.exit(main())
