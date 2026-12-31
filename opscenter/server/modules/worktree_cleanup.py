"""
worktree_cleanup.py
Purpose: Finds the git worktrees that piled up under a repo, says which are safe to remove and removes them, as an optional slot. The core owns the
         engine (scan, classify, the safety rules, backup, read back, audit, the routes). The consumer owns what to look at: every repo, protected
         folder, protected branch, backup folder and limit is data in a config file, never code. With no config there is no route and no page.
Date:    2026-12-11
Notes:   Every worktree of a listed repo is sorted into one state:
           remove  clean, no process in it, no open PR, its newest PR merged, and the local tip equals that PR's merged head (a squash merge
                   leaves the branch commits off the default branch, so tip equality is the only proof nothing unpushed sits on it).
           review  its newest PR merged but it holds uncommitted files or commits beyond the merged head. Back up and remove saves a patch
                   bundle first.
           idle    no PR at all, clean, no process, and no commit or file change for more than idle_days. Nothing proves it landed. Same
                   backup as a review row. Never removed on its own.
           keep    an open PR, no PR and not idle, newest PR closed unmerged, a process using it, locked, a protected branch, or a protected
                   path (a worktree an automation owns).
         Each repo's main checkout is never listed. Remote branches are never touched. A request reaches a repo only by its key in the config,
         never by a path, and a worktree only by a path git itself lists for that repo. Processes are matched by working directory, never by name.
         One `gh pr list --state all` per repo per scan. A read that hits pr_limit or is under the repo's min_prs floor fails the scan: a short
         read is never "no PR", so nothing is classified, written or removed from it.

Opt in:  OPSCENTER_WORKTREE_CONFIG    path to a JSON file (data only, no code), shape below
         OPSCENTER_WORKTREE_PROVIDER  `path/to/file.py:ClassName` with config() -> the same dict, and optionally authorize(headers, action, key)
                                      for the actions worktrees.read and worktrees.clean (a provider that has authorize decides, the rest is
                                      never open)

Config:  {"repos": [{"key": "app", "path": "/abs/path/to/clone", "slug": "owner/name", "min_prs": 100}],
          "protected_paths": ["/abs/path"], "protected_branches": ["main", "master", "develop", "trunk"],
          "backup_dir": "/abs/path", "idle_days": 14, "auto_min_age_s": 3600, "max_changes": 25, "pr_limit": 5000,
          "regen_names": ["node_modules", ".terraform"], "strip_idle_hours": 24, "strip_max": 40, "gh_bin": "gh", "git_bin": "git"}
         The `repos` list is the only required part. With no `backup_dir` a review or idle row cannot be removed. The default branches are
         always protected, whatever the list says.

Routes:  GET  /api/worktrees?repo=KEY            the last scan of that repo (the first listed repo when omitted),
                                                 with `repo_key` and `repos`, every listed key
         POST /api/worktrees/scan    {repo}      scan and write the state file
         POST /api/worktrees/remove  {repo, paths, dry_run?, backup?, confirm?, approval?, counts?}
              dry run unless dry_run is false. A real removal needs `confirm` equal to the worktree folder names sorted and joined with commas,
              `approval` equal to the value the dry run gave for a fresh live read of those worktrees, and for a review or idle row `backup`
              true and `counts` {path: {dirty_files, ahead}} equal to what would be lost. One worktree with work in it per request.
         POST /api/worktrees/strip   {repo, paths?, dry_run?, approval?}   dry run unless dry_run is false, a real run needs the approval
         Every write is loopback only (no proxy header), authorises worktrees.clean, writes one audit line per real attempt to
         worktree-actions.jsonl in the state folder, and is read back (git must no longer list the path and the folder must be gone).
CLI:     python3 worktree_cleanup.py --config FILE scan [--repo-key KEY | --all] [--auto-remove] [--dry-run] [--strip] [--idle-days N]
              [--max-changes N] [--strip-idle-hours H] [--strip-max N]
         Prints one line per newly removable worktree (empty when nothing is new). With --auto-remove it also removes every `remove` row whose
         PR merged at least auto_min_age_s ago and never touches a review, idle or keep row. More due rows than max_changes removes none and
         prints the would-remove list. --dry-run prints what --auto-remove would remove. --strip also deletes the regenerable git-ignored
         folders (regen_names) of every worktree with no process in it and no activity for strip_idle_hours.
         Exit codes: 0 scan ran, 1 repo unreadable or git/gh failed.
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
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import optional_provider as op
import paths

KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DEFAULT_BRANCHES = ("main", "master", "develop", "trunk")
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "via")
ACTIONS_FILE = "worktree-actions.jsonl"

# The settings of the loaded config. Empty until configure() runs: no repo means nothing to scan and no route.
REPOS: list[dict] = []
PROTECTED: list[Path] = []
PROTECTED_BRANCHES: tuple[str, ...] = DEFAULT_BRANCHES
GH = "gh"
GIT = "git"
BACKUP_DIR: Path | None = None
PR_LIMIT = 5000
AUTO_MIN_AGE_S = 3600
MAX_CHANGES = 25
IDLE_DAYS = 14.0
REGEN_NAMES: tuple[str, ...] = (
    "node_modules",
    ".terraform",
    ".turbo",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
)
STRIP_IDLE_H = 24.0
STRIP_MAX_WORKTREES = 40
TIMEOUT_S = 60
# Names and subjects kept on a Review or Idle row so the operator can judge what a removal would lose.
DETAIL_CAP = 25
# du on a big tree is slow, so a size is cached by (path, tip, folder mtime) and a scan spends at most
# SIZE_BUDGET_S on new measurements. Rows past the budget keep their older size and fill in next scan.
DU_TIMEOUT_S = 90
SIZE_BUDGET_S = 240
SIZE_TTL_S = 7 * 86400
ACTIVITY_BUDGET_S = 20
SLUG_RE = re.compile(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$")
STATES = ("remove", "review", "idle", "keep")
NO_PR = "no PR for this branch, nothing proves it landed"


def state_dir() -> Path:
    return paths.dashboard_dir()


def _abs(value: object, what: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise CleanupError(f"{what} must be a path", 500)
    p = Path(os.path.expanduser(value.strip()))
    if not p.is_absolute():
        raise CleanupError(f"{what} must be an absolute path", 500)
    return p


def _num(raw: dict, name: str, default: float, low: float, high: float) -> float:
    v = raw.get(name)
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise CleanupError(f"{name} must be a number from {low} to {high}", 500)
    return v


def load_config(raw: object) -> dict:
    """Validate a config dict. A bad config is a 500 with the reason, never a partial one. Returns the settings, sets nothing."""
    if not isinstance(raw, dict):
        raise CleanupError("the worktree config must be an object", 500)
    repos_raw = raw.get("repos")
    if not isinstance(repos_raw, list) or not repos_raw or len(repos_raw) > 20:
        raise CleanupError("repos must be a list of 1 to 20", 500)
    repos: list[dict] = []
    for r in repos_raw:
        if not isinstance(r, dict) or not KEY_RE.match(str(r.get("key", ""))):
            raise CleanupError("a repo needs a key of lowercase letters, digits and dashes", 500)
        slug = r.get("slug")
        if not isinstance(slug, str) or not re.match(r"^[\w.-]+/[\w.-]+$", slug):
            raise CleanupError("repo {} needs a slug as owner/name".format(r["key"]), 500)
        mp = r.get("min_prs", 0)
        if isinstance(mp, bool) or not isinstance(mp, int) or mp < 0:
            raise CleanupError("repo {}: min_prs must be a whole number".format(r["key"]), 500)
        repos.append(
            {
                "name": r["key"],
                "path": _abs(r.get("path"), "repo {} path".format(r["key"])),
                "slug": slug,
                "min_prs": mp,
            }
        )
    if len({r["name"] for r in repos}) != len(repos):
        raise CleanupError("repo keys must be unique", 500)
    prot = raw.get("protected_paths") or []
    if not isinstance(prot, list):
        raise CleanupError("protected_paths must be a list of paths", 500)
    branches = raw.get("protected_branches")
    if branches is not None and (
        not isinstance(branches, list) or not all(isinstance(b, str) and b for b in branches)
    ):
        raise CleanupError("protected_branches must be a list of branch names", 500)
    regen = raw.get("regen_names")
    if regen is not None and (
        not isinstance(regen, list)
        or not all(
            isinstance(n, str) and n and "/" not in n and n not in (".", "..", ".git")
            for n in regen
        )
    ):
        raise CleanupError("regen_names must be a list of folder names", 500)
    backup = raw.get("backup_dir")
    return {
        "repos": repos,
        "protected": [_abs(p, "a protected path") for p in prot],
        "branches": tuple(dict.fromkeys([*DEFAULT_BRANCHES, *(branches or [])])),
        "backup_dir": _abs(backup, "backup_dir") if backup else None,
        "idle_days": float(_num(raw, "idle_days", 14, 0.01, 3650)),
        "auto_min_age_s": int(_num(raw, "auto_min_age_s", 3600, 0, 30 * 86400)),
        "max_changes": int(_num(raw, "max_changes", 25, 1, 1000)),
        "pr_limit": int(_num(raw, "pr_limit", 5000, 10, 100000)),
        "regen": tuple(regen) if regen is not None else REGEN_NAMES,
        "strip_idle_h": float(_num(raw, "strip_idle_hours", 24, 0, 24 * 365)),
        "strip_max": int(_num(raw, "strip_max", 40, 1, 1000)),
        "gh": str(raw.get("gh_bin") or paths.which("gh", "OPSCENTER_GH_BIN")),
        "git": str(raw.get("git_bin") or "git"),
    }


def configure(raw: object) -> dict:
    """Validate the config and make it the one in force. Returns the settings."""
    global \
        REPOS, \
        PROTECTED, \
        PROTECTED_BRANCHES, \
        BACKUP_DIR, \
        IDLE_DAYS, \
        AUTO_MIN_AGE_S, \
        MAX_CHANGES, \
        PR_LIMIT, \
        REGEN_NAMES
    global STRIP_IDLE_H, STRIP_MAX_WORKTREES, GH, GIT
    s = load_config(raw)
    REPOS, PROTECTED, PROTECTED_BRANCHES, BACKUP_DIR = (
        s["repos"],
        s["protected"],
        s["branches"],
        s["backup_dir"],
    )
    IDLE_DAYS, AUTO_MIN_AGE_S, MAX_CHANGES, PR_LIMIT = (
        s["idle_days"],
        s["auto_min_age_s"],
        s["max_changes"],
        s["pr_limit"],
    )
    REGEN_NAMES, STRIP_IDLE_H, STRIP_MAX_WORKTREES, GH, GIT = (
        s["regen"],
        s["strip_idle_h"],
        s["strip_max"],
        s["gh"],
        s["git"],
    )
    return s


def config_for(provider=None) -> dict | None:
    """Load the config from the file or the provider and put it in force. None when neither is set (the null slot)."""
    file = os.environ.get("OPSCENTER_WORKTREE_CONFIG", "").strip()
    if file:
        try:
            raw = json.loads(Path(file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CleanupError(
                f"the worktree config could not be read ({type(exc).__name__})", 500
            ) from exc
        return configure(raw)
    fn = op.method(provider, "config")
    return configure(fn()) if fn else None


class CleanupError(Exception):
    """A request that cannot be honoured. status is the HTTP code the server answers with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class OverCap(CleanupError):
    """An unattended run found more rows to remove than its change cap. rows is the would-remove list."""

    def __init__(self, rows: list[dict], cap: int):
        super().__init__(
            f"{len(rows)} safe rows is over the change cap of {cap}, nothing removed", 409
        )
        self.rows = rows


def state_name(key: str) -> str:
    return (
        "worktree-cleanup.json"
        if REPOS and key == REPOS[0]["name"]
        else f"worktree-cleanup-{key}.json"
    )


def target(key: object, dash: Path | None = None) -> tuple[Path, Path]:
    """The repo checkout and state file for a repo key. Anything but a listed key is refused (400)."""
    cfg = next((r for r in REPOS if isinstance(key, str) and r["name"] == key), None)
    if cfg is None:
        raise CleanupError(
            "unknown repo, use one of: {}".format(", ".join(sorted(r["name"] for r in REPOS)))
        )
    return Path(cfg["path"]), (dash or state_dir()) / state_name(cfg["name"])


def repo_cfg(repo: Path | str) -> dict | None:
    for r in REPOS:
        if Path(r["path"]) == Path(repo):
            return r
    return None


def _run(
    args: list[str], cwd: Path | str | None = None, timeout: int = TIMEOUT_S
) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def _git(path: Path | str, *args: str, timeout: int = TIMEOUT_S) -> subprocess.CompletedProcess:
    return _run([GIT, "-C", str(path), *args], timeout=timeout)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def repo_slug(repo: Path) -> str:
    """owner/name from the origin remote. A listed repo must match its configured slug, so a PR read can
    never come from another repo than the one whose worktrees are being judged."""
    r = _git(repo, "remote", "get-url", "origin")
    m = SLUG_RE.search(r.stdout.strip())
    if r.returncode or not m:
        raise OSError(f"cannot read the origin remote of {repo}")
    slug = f"{m.group(1)}/{m.group(2)}"
    cfg = repo_cfg(repo)
    if cfg and cfg["slug"].lower() != slug.lower():
        raise OSError("origin of {} is {}, expected {}".format(repo, slug, cfg["slug"]))
    return cfg["slug"] if cfg else slug


def list_worktrees(repo: Path) -> list[dict]:
    """Every worktree of the repo from `git worktree list --porcelain`, the main checkout first."""
    r = _git(repo, "worktree", "list", "--porcelain")
    if r.returncode:
        raise OSError(f"git worktree list failed: {r.stderr.strip()}")
    rows: list[dict] = []
    cur: dict = {}
    for line in r.stdout.splitlines() + [""]:
        if not line.strip():
            if cur:
                rows.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "HEAD":
            cur["head"] = val
        elif key == "branch":
            cur["branch"] = val.replace("refs/heads/", "", 1)
        elif key == "detached":
            cur["branch"] = ""
        elif key == "locked":
            cur["locked"] = val or "locked"
        elif key == "prunable":
            cur["prunable"] = val or "prunable"
    return rows


def fetch_prs(slug: str, min_prs: int = 0) -> dict[str, list[dict]]:
    """Every PR of the repo grouped by head branch. One gh call per scan, failing closed.

    A read that returns PR_LIMIT rows may have been cut off, and one under the repo's floor is short.
    Either raises, because a PR missing from the read would make a merged branch look like it has no PR.
    """
    r = _run(
        [
            GH,
            "pr",
            "list",
            "--repo",
            slug,
            "--state",
            "all",
            "--limit",
            str(PR_LIMIT),
            "--json",
            "number,state,headRefName,headRefOid,mergedAt",
        ],
        timeout=180,
    )
    if r.returncode:
        raise OSError(f"gh pr list failed: {r.stderr.strip() or r.returncode}")
    try:
        rows = json.loads(r.stdout or "[]")
        if not isinstance(rows, list):
            raise ValueError("not a list")
        by: dict[str, list[dict]] = {}
        for p in rows:
            by.setdefault(p["headRefName"], []).append(p)
            p["number"], p["state"], p["headRefOid"]  # noqa: B018  (a row missing a key is a bad read)
    except (ValueError, KeyError, TypeError) as e:
        raise OSError(f"gh pr list for {slug} returned an unreadable list: {e}") from e
    if len(rows) >= PR_LIMIT:
        raise OSError(f"gh pr list for {slug} hit the {PR_LIMIT} row limit, the read may be short")
    if len(rows) < min_prs:
        raise OSError(
            f"gh pr list for {slug} returned {len(rows)} PRs, under the floor of {min_prs}, the read is short"
        )
    return by


def process_cwds() -> list[str]:
    """Working directory of every process, so a worktree a session sits in is never removed."""
    r = _run(["lsof", "-d", "cwd", "-Fn"], timeout=30)
    return sorted({ln[1:] for ln in r.stdout.splitlines() if ln.startswith("n/")})


class Sizer:
    """Folder sizes cached by (path, tip, folder mtime) so du runs only on a changed worktree.

    A scan spends at most SIZE_BUDGET_S on new measurements. A timeout or the end of the budget falls back to
    the older cached size, or to unknown (0, size_known False) which the next scan retries.
    """

    def __init__(self, cache: Path | None, measure: bool = True, budget_s: float | None = None):
        self.cache, self.measure = cache, measure
        self.deadline = time.monotonic() + (SIZE_BUDGET_S if budget_s is None else budget_s)
        self.data: dict[str, dict] = {}
        self.changed = False
        if cache:
            try:
                loaded = json.loads(cache.read_text())
                self.data = loaded if isinstance(loaded, dict) else {}
            except (OSError, ValueError):
                self.data = {}

    def get(self, path: str, tip: str) -> tuple[int, bool]:
        try:
            key = f"{tip}:{int(os.stat(path).st_mtime)}"
        except OSError:
            return 0, False
        old = self.data.get(path)
        fresh = (
            isinstance(old, dict)
            and old.get("key") == key
            and time.time() - old.get("at", 0) < SIZE_TTL_S
        )
        if fresh:
            return int(old["mb"]), True
        left = self.deadline - time.monotonic()
        if self.measure and left > 1:
            try:
                r = _run(["du", "-sk", path], timeout=int(min(DU_TIMEOUT_S, left)))
                mb = int(r.stdout.split()[0]) // 1024
                self.data[path] = {"key": key, "mb": mb, "at": time.time()}
                self.changed = True
                return mb, True
            except (subprocess.SubprocessError, IndexError, ValueError):
                pass
        if isinstance(old, dict) and isinstance(old.get("mb"), int):
            return old["mb"], True
        return 0, False

    def save(self) -> None:
        if not (self.cache and self.changed):
            return
        self.data = {p: v for p, v in self.data.items() if os.path.isdir(p)}
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.cache.parent), prefix=".wt-sizes-", suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(self.data, fh)
        os.replace(tmp, self.cache)


def _size_cache() -> Path:
    return state_dir() / ".worktree-sizes.json"


class Ctx:
    """What one scan or one live re-check shares across rows."""

    def __init__(
        self,
        repo: str = "",
        idle_days: float | None = None,
        sizer: Sizer | None = None,
        now: dt.datetime | None = None,
    ):
        self.repo = repo
        self.idle_days = IDLE_DAYS if idle_days is None else idle_days
        self.sizer = sizer
        self.now = now or dt.datetime.now(dt.timezone.utc)


def _dirty(path: str) -> list[str]:
    # --no-optional-locks: a scan must not rewrite the index, or it would count as file activity.
    out = _git(path, "--no-optional-locks", "status", "--porcelain").stdout
    return [ln for ln in out.splitlines() if ln.strip()]


def _ahead(path: str, merged_head: str) -> int | None:
    """Commits in the worktree beyond the merged PR head, None when that head is not known locally."""
    r = _git(path, "rev-list", "--count", f"{merged_head}..HEAD")
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


def _commit_subjects(path: str, base: str) -> list[str]:
    """Short sha and subject of each commit in the worktree beyond base, newest first, capped."""
    r = _git(path, "log", "--format=%h %s", "-n", str(DETAIL_CAP), f"{base}..HEAD")
    return [ln for ln in r.stdout.splitlines() if ln.strip()] if r.returncode == 0 else []


def _unpushed(path: str) -> int | None:
    """Commits on HEAD that no remote branch has (merges excluded, as format-patch skips them). None when unreadable."""
    r = _git(path, "rev-list", "--count", "--no-merges", "HEAD", "--not", "--remotes")
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


def _unpushed_subjects(path: str) -> list[str]:
    r = _git(
        path,
        "log",
        "--format=%h %s",
        "--no-merges",
        "-n",
        str(DETAIL_CAP),
        "HEAD",
        "--not",
        "--remotes",
    )
    return [ln for ln in r.stdout.splitlines() if ln.strip()] if r.returncode == 0 else []


def _last_activity(path: str, last_commit: str | None) -> dt.datetime | None:
    """The newest of the last commit, the newest tracked file change and the last HEAD movement (checkout,
    commit, rebase). None when any of it cannot be read in time, so the row is never called idle on a guess."""
    if not last_commit:
        return None
    try:
        newest = dt.datetime.fromisoformat(last_commit.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    gd = _git(path, "rev-parse", "--absolute-git-dir")
    if gd.returncode:
        return None
    with contextlib.suppress(
        OSError
    ):  # a worktree that never moved HEAD has no reflog, the commit date still counts
        newest = max(newest, os.stat(Path(gd.stdout.strip()) / "logs" / "HEAD").st_mtime)
    ls = _git(path, "ls-files", "-z")
    if ls.returncode:
        return None
    deadline = time.monotonic() + ACTIVITY_BUDGET_S
    for i, name in enumerate(n for n in ls.stdout.split("\0") if n):
        if i % 500 == 0 and time.monotonic() > deadline:
            return None
        try:
            newest = max(newest, os.lstat(os.path.join(path, name)).st_mtime)
        except OSError:
            continue  # a tracked file that is gone shows as dirty, which already blocks idle
    return dt.datetime.fromtimestamp(newest, dt.timezone.utc)


def _protected(path: str) -> bool:
    p = Path(path)
    return any(p == q or q in p.parents for q in PROTECTED)


def _probe_idle(row: dict, wt: dict, ctx: Ctx) -> None:
    """Turn a no-PR Keep row into an Idle row when it is clean and nothing has touched it for idle_days."""
    path = row["path"]
    dirty = _dirty(path)
    if dirty:
        row["reasons"].append(
            "{} uncommitted file{}, so it is not idle".format(
                len(dirty), "" if len(dirty) == 1 else "s"
            )
        )
        return
    unpushed = _unpushed(path)
    if unpushed is None:
        return
    last = _last_activity(path, row["last_commit"])
    if last is None:
        return
    days = (ctx.now - last).total_seconds() / 86400
    row["idle_age_days"] = round(days, 1)
    row["last_activity"] = last.strftime("%Y-%m-%dT%H:%M:%SZ")
    if days <= ctx.idle_days:
        return
    row["state"] = "idle"
    row["ahead"] = unpushed
    row["reasons"] = [f"no PR, clean, no process, no commit or file change for {int(days)} days"]
    if unpushed:
        row["commit_subjects"] = _unpushed_subjects(path)


def _classify(wt: dict, prs: dict[str, list[dict]], cwds: list[str], ctx: Ctx) -> dict:
    path, branch, tip = wt["path"], wt.get("branch", ""), wt.get("head", "")
    row = {
        "repo": ctx.repo,
        "path": path,
        "name": Path(path).name,
        "branch": branch or "(detached)",
        "tip": tip[:7],
        "state": "keep",
        "reasons": [],
        "pr": None,
        "dirty_files": 0,
        "ahead": 0,
        "size_mb": 0,
        "size_known": False,
        "last_commit": None,
    }
    log = _git(path, "log", "-1", "--format=%cI")
    row["last_commit"] = log.stdout.strip() or None
    if wt.get("locked"):
        row["reasons"].append("locked")
    if wt.get("prunable"):
        row["reasons"].append("folder is gone, git can prune it")
    if _protected(path):
        row["reasons"].append("an automation owns this worktree")
    if branch and branch in PROTECTED_BRANCHES:
        row["reasons"].append(f"{branch} is a protected branch")
    in_use = [c for c in cwds if c == path or c.startswith(path + "/")]
    if in_use:
        row["reasons"].append("a process is running in it")
    ps = prs.get(branch, []) if branch else []
    open_pr = [p for p in ps if p["state"] == "OPEN"]
    newest = max(ps, key=lambda p: p["number"]) if ps else None
    if newest:
        row["pr"] = {"number": newest["number"], "state": newest["state"]}
    if open_pr:
        row["pr"] = {"number": open_pr[0]["number"], "state": "OPEN"}
        row["reasons"].append("PR #{} is open".format(open_pr[0]["number"]))
    elif not newest:
        row["reasons"].append(NO_PR)
    elif newest["state"] != "MERGED":
        row["reasons"].append("PR #{} was closed without merging".format(newest["number"]))
    if row["reasons"] or newest is None:
        if row["reasons"] == [NO_PR]:
            _probe_idle(row, wt, ctx)
        return row  # keep or idle: never removable without a backup and a confirmation
    row["merged_head"] = newest["headRefOid"]
    row["merged_at"] = newest.get("mergedAt")

    dirty = _dirty(path)
    row["dirty_files"] = len(dirty)
    ahead = _ahead(path, newest["headRefOid"]) if tip != newest["headRefOid"] else 0
    row["ahead"] = ahead if ahead is not None else -1
    if dirty:
        row["reasons"].append(
            "{} uncommitted file{}".format(len(dirty), "" if len(dirty) == 1 else "s")
        )
        row["dirty_names"] = [ln.strip() for ln in dirty[:DETAIL_CAP]]
    if tip != newest["headRefOid"]:
        if ahead is None:
            row["reasons"].append(
                "tip differs from merged PR #{} and its head is not local".format(newest["number"])
            )
        elif ahead:
            row["reasons"].append(
                "{} commit{} beyond merged PR #{}".format(
                    ahead, "" if ahead == 1 else "s", newest["number"]
                )
            )
        else:
            row["reasons"].append(
                "tip differs from merged PR #{} (behind it)".format(newest["number"])
            )
    if tip != newest["headRefOid"] and ahead != 0:
        # Beyond the merged head, or everything off origin/main when that head is not local.
        row["commit_subjects"] = _commit_subjects(
            path, newest["headRefOid"] if ahead else "origin/main"
        )
    if row["reasons"]:
        row["state"] = "review"
    else:
        row["state"] = "remove"
        row["reasons"].append("PR #{} merged, tip matches, clean".format(newest["number"]))
    return row


def classify(wt: dict, prs: dict[str, list[dict]], cwds: list[str], ctx: Ctx | None = None) -> dict:
    """One worktree row: state remove|review|idle|keep and the plain reasons behind it."""
    ctx = ctx or Ctx()
    row = _classify(wt, prs, cwds, ctx)
    if ctx.sizer:
        row["size_mb"], row["size_known"] = ctx.sizer.get(wt["path"], wt.get("head", ""))
    return row


def _lock(block: bool, repo: Path | str | None = None):
    """Exclusive lock for one repo's scans and removals. Another repo has its own lock file, so a long
    scan of one repo never holds up another repo."""
    path = state_dir() / ".worktree-cleanup.lock"
    if repo is not None and REPOS and Path(repo) != Path(REPOS[0]["path"]):
        path = path.with_name(f"{path.name}.{Path(repo).name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "w")  # noqa: SIM115  (held across the scan, closed by the caller)
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
    except OSError:
        fh.close()
        return None
    return fh


def _totals(rows: list[dict]) -> dict:
    by = {s: [r for r in rows if r["state"] == s] for s in STATES}
    out: dict = {"total": len(rows), **by}
    for s in STATES:
        out[f"{s}_mb"] = sum(r["size_mb"] for r in by[s])
    out["total_mb"] = sum(r["size_mb"] for r in rows)
    return out


def build_state(repo: Path, idle_days: float | None = None, now: dt.datetime | None = None) -> dict:
    cfg = repo_cfg(repo)
    key = cfg["name"] if cfg else Path(repo).name
    wts = list_worktrees(repo)
    main_path = wts[0]["path"] if wts else str(repo)
    slug = repo_slug(repo)
    prs = fetch_prs(slug, cfg["min_prs"] if cfg else 0)
    cwds = _cwds_or_refuse()
    ctx = Ctx(key, idle_days, Sizer(_size_cache()), now)
    rows = [classify(w, prs, cwds, ctx) for w in wts if w["path"] != main_path]
    if ctx.sizer:
        ctx.sizer.save()
    rows.sort(key=lambda r: r["last_commit"] or "")
    return {
        "checked_utc": _now(),
        "repo": str(repo),
        "repo_key": key,
        "slug": slug,
        "main": main_path,
        "idle_days": ctx.idle_days,
        **_totals(rows),
    }


def _write(state: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(out.parent), prefix=".wt-", suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, out)


def scan(
    repo: Path, out: Path, idle_days: float | None = None, now: dt.datetime | None = None
) -> dict:
    """Scan and write the state file. Raises CleanupError(409) when another scan or remove is running."""
    fh = _lock(block=False, repo=repo)
    if fh is None:
        raise CleanupError("a scan or removal is already running", 409)
    try:
        state = build_state(repo, idle_days, now)
        _write(state, out)
        return state
    finally:
        fh.close()


def read_state(out: Path) -> dict:
    empty: dict = {"checked_utc": None, "total": 0, "total_mb": 0}
    for s in STATES:
        empty[s] = []
        empty[f"{s}_mb"] = 0
    try:
        st = json.loads(out.read_text())
    except (OSError, ValueError):
        return empty
    return {**empty, **st} if isinstance(st, dict) else empty


def _backup(row: dict, full_tip: str = "") -> str:
    """Save everything unique in a worktree before a forced removal. Returns the backup folder.

    Each part is counted back before the folder is trusted, so a short backup stops the removal.
    Ignored files (node_modules, build output) are not saved.
    """
    if BACKUP_DIR is None:
        raise OSError(
            "no backup_dir is configured, so a worktree with work in it cannot be saved or removed"
        )
    stamp = dt.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = BACKUP_DIR / ("{}-{}".format(stamp, row["name"]))
    dest.mkdir(parents=True, exist_ok=True)
    path = row["path"]
    manifest = [
        f"path: {path}",
        "branch: {}".format(row["branch"]),
        "tip: {}".format(full_tip or row["tip"]),
        "pr: {}".format(row["pr"] or {}),
        "state: {}".format(row.get("state", "")),
    ]
    diff = _git(path, "diff", "HEAD", "--binary")
    if diff.returncode:
        raise OSError(f"could not save uncommitted changes: {diff.stderr.strip()}")
    (dest / "uncommitted.patch").write_text(diff.stdout)
    untracked = [
        ln
        for ln in _git(path, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
        if ln
    ]
    if untracked:
        tar = _run(["tar", "-czf", str(dest / "untracked.tgz"), "-C", path, *untracked])
        if tar.returncode:
            raise OSError(f"could not save untracked files: {tar.stderr.strip()}")
        listed = _run(["tar", "-tzf", str(dest / "untracked.tgz")]).stdout.splitlines()
        if len(listed) < len(untracked):
            raise OSError(f"untracked backup is short ({len(listed)} of {len(untracked)} entries)")
    if row.get("ahead", 0) != 0:
        if row.get("state") == "idle":
            # No PR: the commits to keep are the ones no remote branch has.
            rng = ["HEAD", "--not", "--remotes"]
        else:
            # Commits beyond the merged PR head. When that head is not local, fall back to everything off main.
            rng = [
                "{}..HEAD".format(row["merged_head"] if row.get("ahead", 0) > 0 else "origin/main")
            ]
        fp = _git(path, "format-patch", *rng, "-o", str(dest / "commits"))
        if fp.returncode:
            raise OSError(f"could not save commits: {fp.stderr.strip()}")
        saved = len(list((dest / "commits").glob("*.patch")))
        if row["ahead"] > 0 and saved != row["ahead"]:
            raise OSError("commit backup is short ({} of {} patches)".format(saved, row["ahead"]))
    manifest.append(f"untracked files: {len(untracked)}")
    (dest / "MANIFEST.txt").write_text("\n".join(manifest) + "\n")
    return str(dest)


def approval_for(key: str, rows: list[dict]) -> str:
    """A short hash of what a person reviewed: repo, path, tip, state and the counts that would be lost. A moved row changes it."""
    parts = sorted(
        (key, r["path"], r.get("tip", ""), r["state"], r.get("dirty_files", 0), r.get("ahead", 0))
        for r in rows
    )
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]


def plan(paths: list[str], *, repo: Path, out: Path) -> dict:
    """The dry run of a removal: a live read of each named worktree, what would go, and the approval a real request must repeat."""
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths):
        raise CleanupError("paths must be a non-empty list of text")
    fh = _lock(block=True, repo=repo)
    try:
        cfg = repo_cfg(repo)
        key = cfg["name"] if cfg else Path(repo).name
        wts = list_worktrees(repo)
        main_path = wts[0]["path"] if wts else str(repo)
        by_path = {w["path"]: w for w in wts if w["path"] != main_path}
        bad = [p for p in paths if p not in by_path]
        if bad:
            raise CleanupError(f"not a worktree of this repo: {bad[0]}")
        prs = fetch_prs(repo_slug(repo), cfg["min_prs"] if cfg else 0)
        cwds = _cwds_or_refuse()
        ctx = Ctx(key, read_state(out).get("idle_days"), Sizer(_size_cache(), measure=False))
        rows = [classify(by_path[p], prs, cwds, ctx) for p in paths]
        return {
            "dry_run": True,
            "repo": key,
            "rows": [
                dict(
                    live_detail(r),
                    path=r["path"],
                    name=Path(r["path"]).name,
                    branch=r["branch"],
                    removable=r["state"] != "keep",
                )
                for r in rows
            ],
            "confirm_with": ",".join(sorted(Path(r["path"]).name for r in rows)),
            "approval": approval_for(key, rows),
        }
    finally:
        if fh:
            fh.close()


def strip_approval(rows: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(sorted((r["path"], sorted(r["dirs"])) for r in rows)).encode()
    ).hexdigest()[:16]


def live_detail(row: dict) -> dict:
    """What a live re-scan found for one worktree, sent back with a refusal so the page can show it."""
    keys = (
        "state",
        "tip",
        "reasons",
        "dirty_files",
        "ahead",
        "dirty_names",
        "commit_subjects",
        "size_mb",
        "last_commit",
        "idle_age_days",
    )
    return {k: row[k] for k in keys if k in row}


def _lost(row: dict) -> str:
    n, m = row.get("dirty_files", 0), row.get("ahead", 0)
    if row.get("state") == "idle":
        return "{} commit{} that no remote branch has".format(m, "" if m == 1 else "s")
    commits = (
        "commits beyond the merged PR that cannot be counted here"
        if m < 0
        else "{} commit{}".format(m, "" if m == 1 else "s")
    )
    return "{} uncommitted file{} and {}".format(n, "" if n == 1 else "s", commits)


def _audit(entry: dict) -> None:
    """One JSON line per real attempt. A failed write goes to stderr and never hides the outcome."""
    line = {"ts": _now(), **entry}
    try:
        f = state_dir() / ACTIONS_FILE
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, sort_keys=True) + "\n")
    except OSError as e:
        print(f"worktree actions: audit line not written ({type(e).__name__})", file=sys.stderr)


def _cwds_or_refuse() -> list[str]:
    """The working directory of every process. An empty list is an unreadable table, so nothing can be shown as unused."""
    cwds = process_cwds()
    if not cwds:
        raise OSError("the process list is empty, so no worktree can be shown as unused")
    return cwds


def _in_use(path: str) -> bool:
    """Is a process working inside path, read again right now. An unreadable table counts as in use (fail closed)."""
    cwds = process_cwds()
    return not cwds or any(c == path or c.startswith(path + "/") for c in cwds)


def _same_count(a: object, b: int) -> bool:
    return isinstance(a, int) and not isinstance(a, bool) and a == b


def _drifted(live: dict, saved: dict) -> list[str]:
    """What differs between a live re-scan and the state file row the operator was looking at."""
    return [k for k in ("state", "tip", "dirty_files", "ahead") if live.get(k) != saved.get(k)]


def _patch_state(out: Path, drop: set[str], replace: dict[str, dict]) -> dict | None:
    """Apply a removal or a fresher row to the state file without a full scan. None when there is no scan to patch."""
    st = read_state(out)
    if not st.get("checked_utc"):
        return None
    rows = [r for k in STATES for r in st.get(k, []) if r["path"] not in drop]
    rows = [replace.get(r["path"], r) for r in rows]
    st.update(_totals(rows))
    _write(st, out)
    return st


def remove(
    paths: list[str],
    backup: bool = False,
    *,
    repo: Path,
    out: Path,
    confirm: dict | None = None,
    actor: str = "",
    approval: str | None = None,
) -> dict:
    """Remove the named worktrees after re-scanning each one live. With `approval` given, the live rows must hash to it or nothing is touched.

    The re-scan is of that worktree alone (one worktree list, one PR list, one process list), never the
    state file. A `keep` row, an unknown path, the main checkout and a worktree with a process in it are
    refused. A row that no longer matches the state file the operator was looking at is refused and the
    state file row is refreshed. A `remove` row is never forced. A `review` or `idle` row needs backup True
    and a confirm entry for its path, {"dirty_files": N, "ahead": M}, equal to the live counts, so the caller
    names what will be lost. It is saved to a backup folder first, one such row per request. A review row is
    then removed with force, an idle row without it (it is clean, so a refusal means something changed).
    """
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths):
        raise CleanupError("paths must be a non-empty list of text")
    confirm = confirm if isinstance(confirm, dict) else {}
    fh = _lock(block=True, repo=repo)
    try:
        cfg = repo_cfg(repo)
        wts = list_worktrees(repo)
        main_path = wts[0]["path"] if wts else str(repo)
        by_path = {w["path"]: w for w in wts if w["path"] != main_path}
        prs = fetch_prs(repo_slug(repo), cfg["min_prs"] if cfg else 0)
        cwds = _cwds_or_refuse()
        st0 = read_state(out)
        saved = {r["path"]: r for k in STATES for r in st0.get(k, [])}
        ctx = Ctx(
            cfg["name"] if cfg else Path(repo).name,
            st0.get("idle_days"),
            Sizer(_size_cache(), measure=False),
        )
        results: list[dict] = []
        drop: set[str] = set()
        fresher: dict[str, dict] = {}
        forced = 0
        if approval is not None:
            live_rows = [classify(by_path[p], prs, cwds, ctx) for p in paths if p in by_path]
            if len(live_rows) != len(paths) or approval != approval_for(ctx.repo, live_rows):
                raise CleanupError(
                    "the worktrees changed since the plan, run the dry run again", 409
                )
        for p in paths:
            wt = by_path.get(p)
            if wt is None:
                results.append({"path": p, "ok": False, "message": "not a worktree of this repo"})
                continue
            row = classify(wt, prs, cwds, ctx)
            live = live_detail(row)
            if row["state"] == "keep":
                results.append(
                    {
                        "path": p,
                        "ok": False,
                        "message": "kept: " + "; ".join(row["reasons"]),
                        "live": live,
                    }
                )
                continue
            old = saved.get(p)
            if old is None and row["state"] in ("review", "idle"):
                results.append(
                    {
                        "path": p,
                        "ok": False,
                        "message": "not in the last scan, scan again first",
                        "live": live,
                    }
                )
                fresher[p] = row
                continue
            if old is not None and _drifted(row, old):
                results.append(
                    {
                        "path": p,
                        "ok": False,
                        "message": "changed since the scan ({}), review it again".format(
                            ", ".join(_drifted(row, old))
                        ),
                        "live": live,
                    }
                )
                fresher[p] = row
                continue
            if row["state"] in ("review", "idle"):
                if not backup:
                    results.append(
                        {
                            "path": p,
                            "ok": False,
                            "message": "needs a backup first: " + ", ".join(row["reasons"]),
                        }
                    )
                    continue
                c = confirm.get(p)
                if not (
                    isinstance(c, dict)
                    and _same_count(c.get("dirty_files"), row["dirty_files"])
                    and _same_count(c.get("ahead"), row["ahead"])
                ):
                    results.append(
                        {
                            "path": p,
                            "ok": False,
                            "message": f"confirm what will be lost: {_lost(row)}",
                            "live": live,
                        }
                    )
                    continue
                if forced:
                    results.append(
                        {
                            "path": p,
                            "ok": False,
                            "message": "one worktree with work in it per request",
                        }
                    )
                    continue
                forced += 1
                if _in_use(p):
                    results.append(
                        {
                            "path": p,
                            "ok": False,
                            "message": "kept: a process is running in it",
                            "live": live,
                        }
                    )
                    continue
            entry = {
                "actor": actor,
                "repo": (repo_cfg(repo) or {}).get("name") or Path(repo).name,
                "path": p,
                "state": row["state"],
                "branch": row["branch"],
                "tip": row["tip"],
            }
            try:
                saved_to = (
                    _backup(row, wt.get("head", "")) if row["state"] in ("review", "idle") else None
                )
                args = ["worktree", "remove", p] + (["--force"] if row["state"] == "review" else [])
                r = _git(repo, *args)
                if r.returncode:
                    raise OSError(r.stderr.strip() or "git worktree remove failed")
                if row["branch"] != "(detached)" and row["branch"] not in PROTECTED_BRANCHES:
                    _git(
                        repo, "branch", "-D", row["branch"]
                    )  # the local branch only, never a remote one
                # Read back: git must no longer list the path and the folder must be gone. Removed is never claimed on the exit code alone.
                still = p in {w["path"] for w in list_worktrees(repo)} or os.path.exists(p)
                if still:
                    _audit({**entry, "outcome": "not confirmed", "backup": saved_to})
                    results.append(
                        {
                            "path": p,
                            "ok": False,
                            "message": "not confirmed: git says it was removed but the worktree or folder is still there",
                            "backup": saved_to,
                        }
                    )
                    continue
                drop.add(p)
                _audit({**entry, "outcome": "removed", "backup": saved_to})
                results.append(
                    {
                        "path": p,
                        "ok": True,
                        "message": "removed" + (f", backup at {saved_to}" if saved_to else ""),
                        "backup": saved_to,
                    }
                )
            except (OSError, subprocess.SubprocessError) as e:
                _audit({**entry, "outcome": "failed", "error": str(e)[:200]})
                results.append({"path": p, "ok": False, "message": str(e)})
        _git(repo, "worktree", "prune")
        fresh = _patch_state(out, drop, fresher)
        if fresh is None:
            fresh = build_state(repo)
            _write(fresh, out)
        return {"results": results, "state": fresh}
    finally:
        if fh:
            fh.close()


def _merged_age_s(row: dict, now: dt.datetime) -> float | None:
    raw = row.get("merged_at")
    if not raw:
        return None
    try:
        return (now - dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        return None


def auto_due(
    state: dict, min_age_s: int | None = None, now: dt.datetime | None = None
) -> list[dict]:
    """The Safe rows of a scan whose PR merged at least min_age_s ago. Review, idle and keep rows are never due."""
    now = now or dt.datetime.now(dt.timezone.utc)
    min_age_s = AUTO_MIN_AGE_S if min_age_s is None else min_age_s
    return [r for r in state.get("remove", []) if (_merged_age_s(r, now) or -1) >= min_age_s]


def auto_remove(
    state: dict,
    repo: Path,
    out: Path,
    min_age_s: int | None = None,
    now: dt.datetime | None = None,
    max_changes: int | None = None,
    dry_run: bool = False,
) -> list[dict]:
    """Remove the safe rows of a scan whose PR merged at least min_age_s ago. Returns one result per attempt.

    Only `remove` rows are passed on and backup stays False, so remove() refuses anything that changed since
    the scan (dirty, a process in it, a new commit). A row with no merge time is left for a click. More due
    rows than max_changes removes none of them and raises OverCap carrying the would-remove list. A dry run
    returns the rows it would remove, each with ok None, and removes nothing.
    """
    max_changes = MAX_CHANGES if max_changes is None else max_changes
    due = auto_due(state, min_age_s, now)
    if not due:
        return []
    if len(due) > max_changes:
        raise OverCap(due, max_changes)
    names = {r["path"]: r for r in due}
    if dry_run:
        res = [{"path": r["path"], "ok": None, "message": "would remove"} for r in due]
    else:
        res = remove([r["path"] for r in due], backup=False, repo=repo, out=out)["results"]
    return [
        dict(
            x,
            name=names[x["path"]]["name"],
            branch=names[x["path"]]["branch"],
            size_mb=names[x["path"]]["size_mb"],
        )
        for x in res
    ]


def regen_dirs(path: str) -> list[str]:
    """Top-most git-ignored folders of a worktree whose name is in REGEN_NAMES (paths relative to it).

    Only folders git ignores completely are listed (a folder holding a tracked file or an untracked file that
    is not ignored is never named, so nothing of mine can be in one). Symlinks and anything that resolves
    outside the worktree are skipped. Raises OSError when git cannot list them.
    """
    r = _git(
        path,
        "--no-optional-locks",
        "ls-files",
        "--others",
        "--ignored",
        "--exclude-standard",
        "--directory",
    )
    if r.returncode:
        raise OSError(f"git ls-files failed in {path}: {r.stderr.strip()}")
    base = os.path.realpath(path)
    found: list[str] = []
    for line in sorted(r.stdout.splitlines()):
        if not line.endswith("/"):
            continue
        rel = line.rstrip("/")
        if os.path.basename(rel) not in REGEN_NAMES or any(rel.startswith(f + "/") for f in found):
            continue
        full = os.path.join(path, rel)
        if (
            os.path.islink(full)
            or not os.path.isdir(full)
            or not os.path.realpath(full).startswith(base + os.sep)
        ):
            continue
        found.append(rel)
    return found


def _dir_mb(full: str) -> int:
    try:
        return int(_run(["du", "-sk", full], timeout=DU_TIMEOUT_S).stdout.split()[0]) // 1024
    except (subprocess.SubprocessError, IndexError, ValueError):
        return 0


def strip(
    repo: Path,
    paths: list[str] | None = None,
    dry_run: bool = True,
    min_idle_h: float | None = None,
    max_worktrees: int | None = None,
    now: dt.datetime | None = None,
    actor: str = "",
    approval: str | None = None,
) -> list[dict]:
    """Delete the regenerable dependency folders (REGEN_NAMES, git-ignored) of idle worktrees. Returns one row each.

    Frees the space of worktrees that cannot be removed (an open PR, a Review or Idle row) without touching a
    tracked file, an untracked file or a branch. A worktree is skipped when an automation owns it, it is locked,
    a process has it as its working directory (re-read right before its folders go), or it saw a commit, a tracked
    file change or a HEAD move within min_idle_h hours (default STRIP_IDLE_H), or when that cannot be read.
    An unreadable process list refuses the whole run. More worktrees than max_worktrees raises OverCap and
    strips none. dry_run measures and lists what would go and deletes nothing. A row is
    {path, name, branch, dirs, mb, ok, message}, ok None for a dry run.
    """
    min_idle_h = STRIP_IDLE_H if min_idle_h is None else min_idle_h
    cap = STRIP_MAX_WORKTREES if max_worktrees is None else max_worktrees
    now = now or dt.datetime.now(dt.timezone.utc)
    if paths is not None and (
        not isinstance(paths, list) or not all(isinstance(p, str) for p in paths)
    ):
        raise CleanupError("paths must be a list of text")
    key = (repo_cfg(repo) or {}).get("name") or Path(repo).name
    fh = _lock(block=False, repo=repo)
    if fh is None:
        raise CleanupError("a scan or removal is already running", 409)
    try:
        wts = list_worktrees(repo)
        main_path = wts[0]["path"] if wts else str(repo)
        cwds = process_cwds()
        if not cwds:
            raise OSError("the process list is empty, so no worktree can be shown as unused")
        picked = []
        for w in wts:
            p = w["path"]
            if p == main_path or (paths is not None and p not in paths):
                continue
            if w.get("locked") or w.get("prunable") or _protected(p) or not os.path.isdir(p):
                continue
            if any(c == p or c.startswith(p + "/") for c in cwds):
                continue
            log = _git(p, "log", "-1", "--format=%cI")
            last = _last_activity(p, log.stdout.strip() or None) if log.returncode == 0 else None
            if last is None or (now - last).total_seconds() < min_idle_h * 3600:
                continue
            dirs = regen_dirs(p)
            if dirs:
                picked.append((w, dirs))
        if len(picked) > cap:
            raise OverCap(
                [
                    {
                        "path": w["path"],
                        "name": Path(w["path"]).name,
                        "branch": w.get("branch", ""),
                        "size_mb": 0,
                    }
                    for w, _ in picked
                ],
                cap,
            )
        if (
            not dry_run
            and approval is not None
            and approval != strip_approval([{"path": w["path"], "dirs": d} for w, d in picked])
        ):
            raise CleanupError(
                "the folders to strip changed since the plan, run the dry run again", 409
            )
        out: list[dict] = []
        for w, dirs in picked:
            p = w["path"]
            row = {
                "path": p,
                "name": Path(p).name,
                "branch": w.get("branch") or "(detached)",
                "dirs": dirs,
                "mb": 0,
            }
            row["mb"] = sum(_dir_mb(os.path.join(p, d)) for d in dirs)
            if dry_run:
                out.append(dict(row, ok=None, message="would strip"))
                continue
            if _in_use(p):
                out.append(dict(row, ok=False, message="kept: a process is running in it", mb=0))
                continue
            entry = {"actor": actor, "repo": key, "path": p, "action": "strip", "dirs": dirs}
            try:
                for d in dirs:
                    shutil.rmtree(os.path.join(p, d))
                left = [d for d in dirs if os.path.lexists(os.path.join(p, d))]
                if left:
                    _audit({**entry, "outcome": "not confirmed"})
                    out.append(
                        dict(
                            row,
                            ok=False,
                            message=f"not confirmed: {left[0]} is still there",
                            mb=0,
                        )
                    )
                    continue
                _audit({**entry, "outcome": "stripped"})
                out.append(dict(row, ok=True, message="stripped"))
            except OSError as e:
                _audit({**entry, "outcome": "failed", "error": str(e)[:200]})
                out.append(dict(row, ok=False, message=str(e)))
        return out
    finally:
        fh.close()


# ---- routes ---------------------------------------------------------------------------------------------------


def loopback_only(headers: dict | None) -> None:
    """A removal goes only to a client on the host itself. A forwarding header means a proxy relayed the request."""
    low = {str(k).lower() for k in (headers or {})}
    if low & set(PROXY_HEADERS):
        raise CleanupError("removal works on the host itself only", 403)


def register(r, provider) -> None:
    """Add the worktree routes. Called only when OPSCENTER_WORKTREE_CONFIG or OPSCENTER_WORKTREE_PROVIDER is set."""

    def guard(action: str, write: bool, fn):
        def run(q):
            try:
                actor = ""
                if op.method(provider, "authorize") or write:
                    # A write is never open: with no authorizer there is no actor, so there is no write.
                    actor = op.actor_of(q.headers, provider, action)
            except PermissionError as exc:
                return 403, {"error": str(exc)}
            try:
                if write:
                    loopback_only(q.headers)
                if config_for(provider) is None:
                    return 404, {"error": "no worktree config"}
                body = q.payload() if write else {}
                key = body.get("repo") if write else (q.arg("repo") or None)
                repo, out = target(key if key is not None else REPOS[0]["name"])
                return fn(q, repo, out, body, actor)
            except OverCap as exc:
                return exc.status, {"error": str(exc), "rows": exc.rows, "cap": exc.cap}
            except CleanupError as exc:
                return exc.status, {"error": str(exc)}
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                return 502, {"error": f"worktree step failed: {str(exc)[:160]}"}

        return run

    def get(q, repo, out, body, actor):
        # The page picks a repo from `repos`; `repo_key` names this one even before its first scan.
        key = q.arg("repo") or REPOS[0]["name"]
        return {**read_state(out), "repo_key": key, "repos": [r["name"] for r in REPOS]}

    def do_scan(q, repo, out, body, actor):
        return scan(repo, out)

    def do_remove(q, repo, out, body, actor):
        paths_ = body.get("paths")
        if body.get("dry_run") is not False:
            return plan(paths_, repo=repo, out=out)
        expect = (
            ",".join(sorted(Path(p).name for p in paths_))
            if isinstance(paths_, list) and all(isinstance(p, str) for p in paths_)
            else None
        )
        if expect is None or body.get("confirm") != expect:
            raise CleanupError(
                "confirm must be the worktree folder names, sorted and joined with commas"
            )
        if not isinstance(body.get("approval"), str) or not body["approval"]:
            raise CleanupError("approval is missing, run the dry run first")
        return remove(
            paths_,
            body.get("backup") is True,
            repo=repo,
            out=out,
            confirm=body.get("counts") if isinstance(body.get("counts"), dict) else None,
            actor=actor,
            approval=body["approval"],
        )

    def do_strip(q, repo, out, body, actor):
        paths_ = body.get("paths")
        if body.get("dry_run") is not False:
            rows = strip(repo, paths_, dry_run=True)
            return {"dry_run": True, "rows": rows, "approval": strip_approval(rows)}
        if not isinstance(body.get("approval"), str) or not body["approval"]:
            raise CleanupError("approval is missing, run the dry run first")
        return {
            "dry_run": False,
            "rows": strip(repo, paths_, dry_run=False, actor=actor, approval=body["approval"]),
        }

    r.add("GET", "/api/worktrees", guard("worktrees.read", False, get), name="worktrees.get")
    r.add(
        "POST",
        "/api/worktrees/scan",
        guard("worktrees.clean", True, do_scan),
        name="worktrees.scan",
    )
    r.add(
        "POST",
        "/api/worktrees/remove",
        guard("worktrees.clean", True, do_remove),
        name="worktrees.remove",
    )
    r.add(
        "POST",
        "/api/worktrees/strip",
        guard("worktrees.clean", True, do_strip),
        name="worktrees.strip",
    )


def _cron_lines(before: dict, after: dict) -> list[str]:
    seen = {r["path"] for r in before.get("remove", [])}
    return [
        "Removable worktree: {} ({}, {} MB) - {}".format(
            r["name"], r["branch"], r["size_mb"], r["reasons"][0]
        )
        for r in after["remove"]
        if r["path"] not in seen
    ]


def _targets(args: argparse.Namespace) -> list[tuple[Path, Path]]:
    """(repo, state file) pairs for one invocation. --all skips a repo that is not cloned on this machine."""
    if args.all:
        return [t for t in (target(r["name"]) for r in REPOS) if (t[0] / ".git").exists()]
    return [target(args.repo_key or REPOS[0]["name"])]


def _run_strip(repo: Path, key: str, args: argparse.Namespace) -> int:
    try:
        done = strip(
            repo,
            dry_run=args.dry_run,
            min_idle_h=args.strip_idle_hours,
            max_worktrees=args.strip_max,
        )
    except OverCap as e:
        print(f"worktree strip skipped in {key}: {e}")
        for r in e.rows:
            print("Would strip worktree: {} ({})".format(r["name"], r["branch"]))
        return 0
    except CleanupError as e:
        print(f"worktree strip skipped: {e}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"worktree strip failed: {e}")
        return 1
    for r in done:
        verb = "Would strip" if r["ok"] is None else "Stripped" if r["ok"] else "Could not strip"
        print(
            "{} worktree: {} ({}, {} folder{}, {} MB) - {} [{}]".format(
                verb,
                r["name"],
                r["branch"],
                len(r["dirs"]),
                "" if len(r["dirs"]) == 1 else "s",
                r["mb"],
                r["message"],
                key,
            )
        )
    return 0


def _run_auto(repo: Path, out: Path, after: dict, key: str, args: argparse.Namespace) -> int:
    try:
        done = auto_remove(after, repo, out, max_changes=args.max_changes, dry_run=args.dry_run)
    except OverCap as e:
        print(f"worktree auto-remove skipped in {key}: {e}")
        for r in e.rows:
            print(
                "Would remove worktree: {} ({}, {} MB)".format(r["name"], r["branch"], r["size_mb"])
            )
        return 0
    except CleanupError as e:
        print(f"worktree auto-remove skipped: {e}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"worktree auto-remove failed: {e}")
        return 1
    for r in done:
        verb = (
            "Would auto-remove"
            if r["ok"] is None
            else "Auto-removed"
            if r["ok"]
            else "Could not auto-remove"
        )
        print(
            "{} worktree: {} ({}, {} MB) - {} [{}]".format(
                verb, r["name"], r["branch"], r["size_mb"], r["message"], key
            )
        )
    return 0


def _run_one(repo: Path, out: Path, args: argparse.Namespace) -> int:
    before = read_state(out)
    try:
        after = scan(repo, out, args.idle_days)
    except CleanupError as e:
        print(f"worktree scan skipped: {e}")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"worktree scan failed: {e}")
        return 1
    key = after.get("repo_key", "")
    if not (args.auto_remove or args.dry_run or args.strip):
        for line in _cron_lines(before, after):
            print(line)
        return 0
    rc = _run_auto(repo, out, after, key, args) if (args.auto_remove or args.dry_run) else 0
    # Strip after the removals, so a worktree that just went is not measured.
    return max(rc, _run_strip(repo, key, args)) if args.strip else rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Scan git worktrees and remove the ones whose work has landed."
    )
    ap.add_argument("--config", required=True, help="the JSON config file")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan")
    sc.add_argument("--repo-key", help="a repo key from the config (the first repo when omitted)")
    sc.add_argument(
        "--all",
        action="store_true",
        help="every listed repo that is cloned here, each with its own state file",
    )
    sc.add_argument(
        "--auto-remove",
        action="store_true",
        help="also remove safe rows merged longer ago than auto_min_age_s",
    )
    sc.add_argument(
        "--dry-run",
        action="store_true",
        help="print what --auto-remove would remove and remove nothing",
    )
    sc.add_argument(
        "--idle-days",
        type=float,
        default=None,
        help="days without a change before a no-PR row is idle",
    )
    sc.add_argument(
        "--max-changes", type=int, default=None, help="most removals one run may make per repo"
    )
    sc.add_argument(
        "--strip", action="store_true", help="also delete the regenerable folders of idle worktrees"
    )
    sc.add_argument(
        "--strip-idle-hours", type=float, default=None, help="hours of quiet before a strip"
    )
    sc.add_argument(
        "--strip-max", type=int, default=None, help="most worktrees one run may strip per repo"
    )
    args = ap.parse_args(argv)
    try:
        configure(json.loads(Path(args.config).read_text(encoding="utf-8")))
        targets = _targets(args)
    except (OSError, ValueError, CleanupError) as e:
        print(f"worktree scan failed: {e}")
        return 1
    worst = 0
    for repo, out in targets:
        worst = max(worst, _run_one(repo, out, args))
    return worst


if __name__ == "__main__":
    sys.exit(main())
