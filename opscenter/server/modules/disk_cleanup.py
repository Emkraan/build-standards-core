"""
disk_cleanup.py
Purpose: Measures regenerable waste on a volume and removes it, as an optional slot. The core owns the engine (scan, the safety rules, the typed
         confirm, the read back, the state file, the routes). The consumer owns what counts as waste: every root, name pattern, age, protected
         name, busy process and threshold is data in a config, never code. With no config and no provider there is no route and no tab.
Date:    2026-12-11
Notes:   hermes/disk-watch only alerts on low free space and never deletes. This module is the cleanup that alert has no part in.

Opt in (either one):
  OPSCENTER_DISK_CONFIG    path to a JSON file (data only, no code), shape below
  OPSCENTER_DISK_PROVIDER  `path/to/file.py:ClassName` with config() -> the same dict, and optionally authorize(headers, action, key)
                           for the actions disk.read and disk.clean (a provider that has authorize decides, the rest is never open)

Config:
  {"volume": "/", "pressure_pct": 85, "emergency_pct": 95,
   "categories": [
     {"id": "run-folders", "label": "Test run folders", "why": "...", "policy": "auto|pressure|manual", "clean": true,
      "kind": "age_dirs", "roots": ["/path"], "name_glob": "run-*", "min_age_hours": 2, "emergency_age_hours": 0.25,
      "busy_process": ["worker"], "busy_age_hours": 6, "keep_newest": 3, "protected": ["keep-me"], "skip_git": true,
      "skip_if_cwd": true, "max_items": 100},
     {"id": "caches", "label": "Package caches", "why": "...", "policy": "pressure", "clean": true, "kind": "cache_dirs",
      "entries": [{"id": "tool-a", "path": "~/.cache/tool-a", "processes": ["tool-a"]}]}],
   "map_roots": [{"path": "~", "hint": "..."}]}
  `clean` defaults to false: a category the config does not approve for cleaning can be scanned and never cleaned (the approved operation).

Safety:  a scan only reads. A clean is a dry run unless dry_run is false AND confirm is the sorted category ids joined with commas. Every item is
         checked again against live state right before its delete. A path outside its category root is refused and symlinks are never followed.
         A process list that cannot be read refuses the run. A category with more eligible items than max_items removes none and lists them. One
         scan or clean runs at a time (a lock file). A real clean is read back: each removed path must be gone, and the rest is scanned again.
         A root that is the filesystem root, the home folder or a parent of it is refused at load. Clean is loopback only (no proxy header).
Routes:  GET  /api/disk         the last scan
         POST /api/disk/scan    {map?}
         POST /api/disk/clean   {categories, dry_run?, confirm?}
CLI:     python3 disk_cleanup.py --config FILE scan [--map] | clean [--auto] [--category ID ...] [--dry-run]    exit 0 ran, 1 a read or delete failed
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import optional_provider as op
import paths

ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
POLICIES = ("auto", "pressure", "manual")
KINDS = ("age_dirs", "cache_dirs")
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "via")
MAX_CATEGORIES = 20
DEFAULT_CAP = 100
DU_TIMEOUT_S = 150
FIND_TIMEOUT_S = 40
CMD_TIMEOUT_S = 30
MAP_BUDGET_S = 420


class DiskError(Exception):
    """A request that cannot be honoured. status is the HTTP code the route answers with."""

    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


class OverCap(DiskError):
    def __init__(self, category, rows, cap):
        super().__init__(
            f"{category} is over the change cap of {cap} ({len(rows)} items), nothing was removed",
            409,
        )
        self.rows, self.cap = rows, cap


# ---- config -----------------------------------------------------------------------------------------------


def _home():
    return os.path.realpath(os.path.expanduser("~"))


def _path(value, what):
    if not isinstance(value, str) or not value.strip():
        raise DiskError(f"{what} must be a path", 500)
    p = os.path.expanduser(value.strip())
    if not os.path.isabs(p):
        raise DiskError(f"{what} must be an absolute path", 500)
    real = os.path.realpath(p)
    home = _home()
    if real == os.sep or real == home or home.startswith(real + os.sep):
        raise DiskError(
            f"{what} may not be the filesystem root, the home folder or a parent of it", 500
        )
    return p


def _num(value, name, default, low, high):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise DiskError(f"{name} must be a number from {low} to {high}", 500)
    return float(value)


def _names(value, name):
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise DiskError(f"{name} must be a list of text", 500)
    return tuple(value)


def _category(raw):
    if not isinstance(raw, dict) or not ID.match(str(raw.get("id", ""))):
        raise DiskError("a category needs an id of lowercase letters, digits and dashes", 500)
    cid = raw["id"]
    policy, kind = raw.get("policy", "manual"), raw.get("kind", "age_dirs")
    if policy not in POLICIES or kind not in KINDS:
        raise DiskError(
            f"category {cid}: policy is one of {', '.join(POLICIES)} and kind one of {', '.join(KINDS)}",
            500,
        )
    cap = raw.get("max_items", DEFAULT_CAP)
    if isinstance(cap, bool) or not isinstance(cap, int) or cap < 1:
        raise DiskError(f"category {cid}: max_items must be a whole number of at least 1", 500)
    cat = {
        "id": cid,
        "label": str(raw.get("label") or cid)[:80],
        "why": str(raw.get("why") or "")[:300],
        "policy": policy,
        "kind": kind,
        "clean": raw.get("clean") is True,
        "max_items": cap,
    }
    if kind == "age_dirs":
        roots = raw.get("roots")
        if not isinstance(roots, list) or not roots:
            raise DiskError(f"category {cid}: roots must be a list of paths", 500)
        cat.update(
            roots=[_path(r, f"category {cid} root") for r in roots],
            name_glob=str(raw.get("name_glob") or "*"),
            min_age_hours=_num(raw.get("min_age_hours"), "min_age_hours", 24.0, 0.01, 24 * 365),
            emergency_age_hours=_num(
                raw.get("emergency_age_hours"), "emergency_age_hours", None, 0.01, 24 * 365
            ),
            busy_process=_names(raw.get("busy_process"), "busy_process"),
            busy_age_hours=_num(raw.get("busy_age_hours"), "busy_age_hours", None, 0.01, 24 * 365),
            keep_newest=int(_num(raw.get("keep_newest"), "keep_newest", 0, 0, 1000)),
            protected=_names(raw.get("protected"), "protected"),
            skip_git=raw.get("skip_git") is not False,
            skip_if_cwd=raw.get("skip_if_cwd") is not False,
        )
    else:
        entries = raw.get("entries")
        if not isinstance(entries, list) or not entries:
            raise DiskError(f"category {cid}: entries must be a list", 500)
        rows = []
        for e in entries:
            if not isinstance(e, dict) or not ID.match(str(e.get("id", ""))):
                raise DiskError(f"category {cid}: an entry needs an id", 500)
            rows.append(
                {
                    "id": e["id"],
                    "path": _path(e.get("path"), f"entry {e['id']}"),
                    "processes": _names(e.get("processes"), "processes"),
                }
            )
        cat["entries"] = rows
    return cat


def load_config(raw):
    """Validate a config dict. A bad config is a 500 with the reason, never a partial one."""
    if not isinstance(raw, dict):
        raise DiskError("the disk config must be an object", 500)
    cats = raw.get("categories")
    if not isinstance(cats, list) or not cats or len(cats) > MAX_CATEGORIES:
        raise DiskError(f"categories must be a list of 1 to {MAX_CATEGORIES}", 500)
    cats = [_category(c) for c in cats]
    if len({c["id"] for c in cats}) != len(cats):
        raise DiskError("category ids must be unique", 500)
    pressure = _num(raw.get("pressure_pct"), "pressure_pct", 85.0, 1, 100)
    emergency = _num(raw.get("emergency_pct"), "emergency_pct", 95.0, 1, 100)
    if emergency < pressure:
        raise DiskError("emergency_pct may not be below pressure_pct", 500)
    maps = []
    for m in raw.get("map_roots") or []:
        if not isinstance(m, dict):
            raise DiskError("a map root is an object with a path", 500)
        maps.append(
            {"path": _path(m.get("path"), "map root"), "hint": str(m.get("hint") or "")[:200]}
        )
    return {
        "volume": str(raw.get("volume") or os.sep),
        "pressure_pct": pressure,
        "emergency_pct": emergency,
        "categories": cats,
        "map_roots": maps,
    }


def config_for(provider=None):
    """The validated config from the file or the provider, or None when neither is set (the null slot)."""
    file = os.environ.get("OPSCENTER_DISK_CONFIG", "").strip()
    if file:
        try:
            return load_config(json.loads(Path(file).read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise DiskError(
                f"the disk config could not be read ({type(exc).__name__})", 500
            ) from exc
    fn = op.method(provider, "config")
    return load_config(fn()) if fn else None


# ---- host reads ---------------------------------------------------------------------------------------------


def _run(cmd, timeout=CMD_TIMEOUT_S):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def usage(cfg):
    u = shutil.disk_usage(cfg["volume"])
    return {
        "total_gb": round(u.total / 1e9, 1),
        "free_gb": round(u.free / 1e9, 1),
        "used_pct": round(100.0 * (u.total - u.free) / u.total, 1),
    }


def process_commands():
    """Command line of every process. An unreadable or empty list refuses the run (nothing can be shown idle)."""
    r = _run(["ps", "-axo", "command="])
    lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    if r.returncode or not lines:
        raise OSError("the process list is unreadable, so nothing can be shown as unused")
    return lines


def running_names(cmds):
    names = set()
    for c in cmds:
        parts = c.split()
        if parts:
            names.add(os.path.basename(parts[0]))
            names.update(os.path.basename(p) for p in parts[1:4])
    return names


def process_cwds():
    r = _run(["lsof", "-d", "cwd", "-Fn"], timeout=40)
    if r.returncode not in (0, 1) or not r.stdout:
        raise OSError("lsof could not list working directories")
    return sorted({ln[1:] for ln in r.stdout.splitlines() if ln.startswith("n/")})


def du_mb(path):
    try:
        return int(_run(["du", "-sk", path], timeout=DU_TIMEOUT_S).stdout.split()[0]) // 1024
    except (subprocess.SubprocessError, IndexError, ValueError):
        return -1


def measure(paths_):
    """Sizes in MB, in parallel. -1 means not measured (timeout), shown as unknown."""
    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(ex.map(du_mb, paths_))


def _inside(path, root):
    try:
        rp, rr = os.path.realpath(path), os.path.realpath(root)
    except OSError:
        return False
    return rp != rr and rp.startswith(rr + os.sep)


def _rmtree(path):
    """Delete a folder. Test runners leave read-only files, so write permission is restored on the way."""

    def fix(func, p, _exc):
        os.chmod(os.path.dirname(p), stat.S_IRWXU)
        if not os.path.islink(p):
            os.chmod(p, stat.S_IRWXU)
        func(p)

    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path, onerror=fix)


def _last_touched(path):
    newest = os.lstat(path).st_mtime
    with os.scandir(path) as it:
        for e in it:
            newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
    return newest


def _has(path, args):
    r = _run(["find", path, *args, "-print", "-quit"], timeout=FIND_TIMEOUT_S)
    if r.returncode:
        raise OSError(f"find failed in {os.path.basename(path)}")
    return bool(r.stdout.strip())


# ---- categories ----------------------------------------------------------------------------------------------


def _scan_age_dirs(cat, cmds, now, emergency):
    names = running_names(cmds)
    busy = any(b in names for b in cat["busy_process"])
    age_h = (
        cat["emergency_age_hours"]
        if emergency and cat["emergency_age_hours"]
        else cat["min_age_hours"]
    )
    if busy and cat["busy_age_hours"]:
        age_h = max(age_h, cat["busy_age_hours"])
    cwds = process_cwds() if cat["skip_if_cwd"] else []
    items = []
    for root in cat["roots"]:
        if not os.path.isdir(root):
            continue
        rows = []
        for name in os.listdir(root):
            p = os.path.join(root, name)
            if (
                os.path.islink(p)
                or not os.path.isdir(p)
                or not fnmatch.fnmatchcase(name, cat["name_glob"])
            ):
                continue
            rows.append((p, name, (now.timestamp() - _last_touched(p)) / 3600.0))
        newest = {r[1] for r in sorted(rows, key=lambda r: r[2])[: cat["keep_newest"]]}
        for p, name, age in sorted(rows, key=lambda r: r[1]):
            ok, note = True, f"quiet for {age:.1f} h"
            if name in cat["protected"] or name.startswith("."):
                ok, note = False, "kept: protected"
            elif age < age_h:
                ok, note = False, f"kept: touched {age:.1f} h ago, the bar is {age_h:.2g} h"
            elif busy and name in newest:
                ok, note = False, "kept: a busy process runs and this is one of the newest"
            elif any(c == p or c.startswith(p + os.sep) for c in cwds):
                ok, note = False, "kept: a process is working in it"
            elif cat["skip_git"] and _has(p, ["-maxdepth", "4", "-name", ".git"]):
                ok, note = False, "kept: holds a git checkout or worktree"
            items.append({"path": p, "name": name, "ok": ok, "note": note, "root": root})
    return items


def _scan_cache_dirs(cat, cmds):
    names = running_names(cmds)
    items = []
    for e in cat["entries"]:
        p = os.path.expanduser(e["path"])
        if not os.path.isdir(p) or os.path.islink(p):
            continue
        busy = sorted(t for t in e["processes"] if t in names)
        ok, note = (
            (False, f"kept: {busy[0]} is running") if busy else (True, "rebuilds on next use")
        )
        items.append(
            {"path": p, "name": e["id"], "ok": ok, "note": note, "root": p, "contents_only": True}
        )
    return items


def scan_category(cat, cmds, now, emergency, sizes=True):
    items = (
        _scan_age_dirs(cat, cmds, now, emergency)
        if cat["kind"] == "age_dirs"
        else _scan_cache_dirs(cat, cmds)
    )
    if sizes:
        todo = [i for i in items if "mb" not in i]
        for i, mb in zip(todo, measure([i["path"] for i in todo])):
            i["mb"] = mb
    return {
        "id": cat["id"],
        "label": cat["label"],
        "policy": cat["policy"],
        "why": cat["why"],
        "cleanable": cat["clean"],
        "items": [
            {k: v for k, v in i.items() if k not in ("root", "contents_only")} for i in items
        ],
        "total_mb": sum(max(0, i.get("mb", 0)) for i in items),
        "eligible_mb": sum(max(0, i.get("mb", 0)) for i in items if i["ok"]),
        "eligible": sum(1 for i in items if i["ok"]),
        "_raw": items,
    }


def _public(cat):
    return {k: v for k, v in cat.items() if k != "_raw"}


def build_map(cfg):
    t0 = time.monotonic()
    targets = []
    for m in cfg["map_roots"]:
        base = os.path.expanduser(m["path"])
        if os.path.isdir(base):
            targets += [
                (n, os.path.join(base, n), m["hint"])
                for n in sorted(os.listdir(base))
                if not os.path.islink(os.path.join(base, n))
            ]
    sizes = (
        measure([t[1] for t in targets])
        if time.monotonic() - t0 < MAP_BUDGET_S
        else [-1] * len(targets)
    )
    rows = sorted(
        ({"name": n, "path": p, "mb": mb, "hint": h} for (n, p, h), mb in zip(targets, sizes)),
        key=lambda r: -r["mb"],
    )
    return {
        "checked_utc": iso(now_utc()),
        "entries": rows[:30],
        "measured_mb": sum(max(0, r["mb"]) for r in rows),
    }


# ---- state ----------------------------------------------------------------------------------------------------


def state_file():
    return paths.dashboard_dir() / "disk-cleanup.json"


def read_state():
    empty = {"checked_utc": None, "disk": None, "categories": [], "map": None, "last_clean": None}
    try:
        st = json.loads(state_file().read_text())
    except (OSError, ValueError):
        return empty
    return {**empty, **st} if isinstance(st, dict) else empty


def write_state(state):
    p = state_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1))
    os.replace(tmp, p)


def _lock():
    lock = state_file().with_name(".disk-cleanup.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock, "w")  # noqa: SIM115 held across the run, closed by the caller
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        raise DiskError("a scan or clean is already running", 409) from None
    return fh


def scan(cfg, with_map=False, now=None):
    """Measure every category and write the state file. A category that failed is recorded with its error, never skipped."""
    fh = _lock()
    try:
        now = now or now_utc()
        disk = usage(cfg)
        emergency = disk["used_pct"] >= cfg["emergency_pct"]
        cmds = process_commands()
        cats = []
        for cat in cfg["categories"]:
            try:
                cats.append(_public(scan_category(cat, cmds, now, emergency)))
            except (OSError, subprocess.SubprocessError) as exc:
                cats.append(
                    {
                        "id": cat["id"],
                        "label": cat["label"],
                        "policy": cat["policy"],
                        "why": cat["why"],
                        "cleanable": cat["clean"],
                        "items": [],
                        "total_mb": 0,
                        "eligible_mb": 0,
                        "eligible": 0,
                        "error": str(exc)[:200],
                    }
                )
        prev = read_state()
        state = {
            "checked_utc": iso(now),
            "disk": disk,
            "pressure_pct": cfg["pressure_pct"],
            "emergency_pct": cfg["emergency_pct"],
            "categories": cats,
            "map": build_map(cfg) if with_map else prev.get("map"),
            "last_clean": prev.get("last_clean"),
        }
        write_state(state)
        return state
    finally:
        fh.close()


def _delete(cat, item, row, now, emergency):
    """Re-verify one item against live state, then delete it. Never raises for one item's failure."""
    p, root = item["path"], item["root"]
    try:
        if not item.get("contents_only") and not _inside(p, root):
            return dict(row, ok=False, message="refused: outside its category root", mb=0)
        again = scan_category(cat, process_commands(), now, emergency, sizes=False)
        live = next((i for i in again["_raw"] if i["path"] == p), None)
        if live is None or not live["ok"]:
            return dict(
                row, ok=False, message="kept: " + (live["note"] if live else "it is gone"), mb=0
            )
        if item.get("contents_only"):
            for child in os.listdir(p):
                _rmtree(os.path.join(p, child))
        else:
            _rmtree(p)
        left = os.listdir(p) if item.get("contents_only") and os.path.isdir(p) else []
        if (not item.get("contents_only") and os.path.lexists(p)) or left:
            return dict(row, ok=False, message="read back: still present after the delete", mb=0)
        return dict(row, ok=True, message="removed, read back gone")
    except (OSError, subprocess.SubprocessError) as exc:
        return dict(row, ok=False, message=str(exc)[:200], mb=0)


def clean(cfg, categories=None, auto=False, dry_run=True, now=None):
    """Remove the eligible items of the named categories (or the cron policy with auto). Returns {results, freed_mb, dry_run, after}.

    Each category is scanned again now, each item is re-verified immediately before its delete, a read error refuses the run, a category the
    config did not approve (`clean` false) is refused, and one with more eligible items than its cap removes none (OverCap)."""
    if categories is not None and (
        not isinstance(categories, list) or not all(isinstance(c, str) for c in categories)
    ):
        raise DiskError("categories must be a list of text")
    by_id = {c["id"]: c for c in cfg["categories"]}
    unknown = [c for c in categories or [] if c not in by_id]
    if unknown:
        raise DiskError(f"unknown category {unknown[0][:40]}, use one of: {', '.join(by_id)}")
    fh = _lock()
    try:
        now = now or now_utc()
        disk = usage(cfg)
        pressure, emergency = (
            disk["used_pct"] >= cfg["pressure_pct"],
            disk["used_pct"] >= cfg["emergency_pct"],
        )
        if auto:
            wanted = [
                c["id"]
                for c in cfg["categories"]
                if c["policy"] == "auto" or (c["policy"] == "pressure" and pressure)
            ]
        else:
            wanted = categories or []
        refused = [c for c in wanted if not by_id[c]["clean"]]
        if refused:
            if auto:
                wanted = [c for c in wanted if by_id[c]["clean"]]
            else:
                raise DiskError(
                    f"category {refused[0]} is not approved for cleaning in the config", 403
                )
        results = []
        for cid in wanted:
            cat = by_id[cid]
            scanned = scan_category(cat, process_commands(), now, emergency, sizes=False)
            raw = [i for i in scanned["_raw"] if i["ok"]]
            if len(raw) > cat["max_items"]:
                raise OverCap(
                    cid, [{"name": i["name"], "path": i["path"]} for i in raw], cat["max_items"]
                )
            todo = [i for i in raw if "mb" not in i]
            for i, mb in zip(todo, measure([i["path"] for i in todo])):
                i["mb"] = mb
            for i in raw:
                row = {
                    "category": cid,
                    "name": i["name"],
                    "path": i["path"],
                    "mb": max(0, i.get("mb", 0)),
                }
                results.append(
                    dict(row, ok=None, message="would remove")
                    if dry_run
                    else _delete(cat, i, row, now, emergency)
                )
        freed = sum(r["mb"] for r in results if r["ok"])
        after = []
        if not dry_run:
            for cid in wanted:
                again = scan_category(by_id[cid], process_commands(), now, emergency, sizes=False)
                after.append({"id": cid, "eligible": again["eligible"]})
            prev = read_state()
            prev["last_clean"] = {
                "at": iso(now),
                "freed_mb": freed,
                "removed": sum(1 for r in results if r["ok"]),
                "failed": sum(1 for r in results if r["ok"] is False),
                "auto": bool(auto),
            }
            write_state(prev)
        return {"results": results, "freed_mb": freed, "dry_run": dry_run, "after": after}
    finally:
        fh.close()


# ---- routes ---------------------------------------------------------------------------------------------------


def loopback_only(headers):
    """Cleaning goes only to a client on the host itself. A forwarding header means a proxy relayed the request."""
    low = {str(k).lower() for k in (headers or {})}
    if low & set(PROXY_HEADERS):
        raise DiskError("cleaning works on the host itself only", 403)


def _allow(provider, headers, action):
    if op.method(provider, "authorize"):
        op.actor_of(headers, provider, action)


def register(r, provider):
    def guard(action, fn):
        def run(q):
            try:
                _allow(provider, q.headers, action)
            except PermissionError as exc:
                return 403, {"error": str(exc)}
            try:
                if action == "disk.clean":
                    loopback_only(q.headers)
                cfg = config_for(provider)
                if cfg is None:
                    return 404, {"error": "no disk config"}
                return fn(q, cfg)
            except OverCap as exc:
                return exc.status, {"error": str(exc), "rows": exc.rows, "cap": exc.cap}
            except DiskError as exc:
                return exc.status, {"error": str(exc)}
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                return 502, {"error": f"disk step failed: {str(exc)[:160]}"}

        return run

    def get(q, cfg):
        return read_state()

    def do_scan(q, cfg):
        return scan(cfg, with_map=q.payload().get("map") is True)

    def do_clean(q, cfg):
        body = q.payload()
        cats = body.get("categories")
        dry = body.get("dry_run") is not False
        if not isinstance(cats, list) or not cats:
            raise DiskError("categories must name what to clean")
        if not dry and body.get("confirm") != ",".join(sorted(str(c) for c in cats)):
            raise DiskError("confirm must be the category ids, sorted and joined with commas")
        return clean(cfg, cats, dry_run=dry)

    r.add("GET", "/api/disk", guard("disk.read", get), name="disk.get")
    r.add("POST", "/api/disk/scan", guard("disk.read", do_scan), name="disk.scan")
    r.add("POST", "/api/disk/clean", guard("disk.clean", do_clean), name="disk.clean")


# ---- command line (the cron) ---------------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scan and clean regenerable disk waste.")
    ap.add_argument("--config", required=True, help="the JSON config file")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan").add_argument("--map", action="store_true")
    cl = sub.add_parser("clean")
    cl.add_argument("--auto", action="store_true")
    cl.add_argument("--category", action="append")
    cl.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        cfg = load_config(json.loads(Path(a.config).read_text(encoding="utf-8")))
        if a.cmd == "scan":
            d = scan(cfg, with_map=a.map)["disk"]
            print(f"disk {d['free_gb']:.1f} GB free, {d['used_pct']:.0f}% used")
            return 0
        if not a.auto and not a.category:
            print("clean needs --auto or --category")
            return 1
        res = clean(cfg, a.category, auto=a.auto, dry_run=a.dry_run)
    except OverCap as exc:
        print(f"disk clean skipped: {exc}")
        for row in exc.rows[:20]:
            print(f"Would remove: {row['name']}")
        return 0
    except DiskError as exc:
        print(f"disk clean skipped: {exc}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"disk clean failed: {exc}")
        return 1
    bad = 0
    for row in res["results"]:
        verb = (
            "Would remove" if row["ok"] is None else "Removed" if row["ok"] else "Could not remove"
        )
        bad += row["ok"] is False
        print(f"{verb} {row['category']}: {row['name']} ({row['mb']} MB) - {row['message']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
