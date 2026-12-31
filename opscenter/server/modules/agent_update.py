#!/usr/bin/env python3
"""
agent_update.py
Purpose: The agent runtime update card as an optional slot: the installed version, whether an update is available, whether the operator's
         local customisation is in place (only when a check command is set), what the after-update step last recorded, and one guarded
         button that runs the update. Opt in: with OPSCENTER_AGENT_UPDATE off there is no route, nothing is imported and no file is created.
Date:    2026-12-31

Reads:   GET never waits on the network. It answers from a cache file and starts a short detached job (`agent_update.py refresh`) when the
         cached answer is old. The job reads the version (`<agent> --version`, first line), the update verdict (`<agent> update --check`,
         network, can take many seconds) and the local customisation check. A check that fails, times out or prints something this module
         does not recognise is stored as failed. It never reads as up to date.
         A cached verdict is trusted only for the install it was made against. It records the installed version and the checkout commit and
         is dropped, and made again, when either differs now or when it is older than the last update.
Check:   POST {action: "check"} starts that job now.
Update:  POST {action: "update", confirm: true, anyway: false, dry_run: false}. The update restarts the agent gateway and cuts off running
         chats, so it is refused (409) when
           - another update holds the marker <agent home>/.hermes-update-in-progress or one started from here still runs (kind running),
           - a restart or a compaction runs (kind restart),
           - the cached verdict is not "available" (kind not_available), so a failed check never allows an update,
           - something is running or what is running cannot be read (kind busy), unless anyway is exactly true. This is the explicit
             second confirm and the card asks it only after the first refusal lists what would be cut off.
         The running work is read from the runtime restart module (OPSCENTER_RUNTIME_RESTART_SCRIPT), live at the moment of the request. With
         no restart script nothing can be read, so the update is refused as busy until anyway is true. dry_run true runs every check and
         answers what it would start, and starts nothing. The update itself is `<agent> update --yes --gateway --keep-stash --channel <c>`
         run by a detached wrapper (`agent_update.py run`) in its own session, so a restart of this server does not reach it. The wrapper
         logs, records the exit code and refreshes the facts when it ends.
Writes:  Only POST starts anything, only from a client on the host itself (no proxy header), and one request at a time.

Settings (environment):
  OPSCENTER_AGENT_UPDATE               the opt in, a switch
  OPSCENTER_AGENT_UPDATE_BIN           the agent executable (default: `hermes` on PATH)
  OPSCENTER_AGENT_UPDATE_CHANNEL       the release channel the update installs (default stable)
  OPSCENTER_AGENT_UPDATE_PATCH_CHECK   the local customisation check command, split like a shell line and run with no shell. It exits 0 when
                                       the customisation is in place, 10 when it is missing, anything else when it cannot tell. Unset: the
                                       card has no such row and the watch raises nothing for it
  OPSCENTER_AGENT_UPDATE_DIR           where the cache, the run record and the log live (default <state dir>/agent-update)
  OPSCENTER_AGENT_UPDATE_TTL_S, OPSCENTER_AGENT_UPDATE_LOCAL_TTL_S   how long a verdict and the local facts are trusted
  HERMES_UPDATE_CHECKOUT               the agent's source checkout (default <agent home>/hermes-agent)
  HERMES_HOME                          the agent home (default OPSCENTER_AGENT_HOME)
  HERMES_AFTER_UPDATE_STATUS           the after-update record (default <agent home>/state/after-update.json, written by hermes/after-update)
Stdlib only, Python 3.9 compatible.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import paths

FLAG_ENV = "OPSCENTER_AGENT_UPDATE"
PATCHES_PRESENT, PATCHES_MISSING = 0, 10
CHECK_TTL_S = 6 * 3600  # an answer of "current" or "available" is trusted this long
FAILED_TTL_S = 30 * 60  # a failed or missing check is tried again sooner
LOCAL_TTL_S = 15 * 60  # version and local check are cheap, read again this often
EMPTY_MARKER_STALE_S = 600  # an empty marker this old is not one being written
LOST_AFTER_S = 6 * 3600  # a running record older than this with a dead wrapper is shown as lost
CHECK_TIMEOUT_S = 150
PATCH_TIMEOUT_S = 60
LOG_TAIL_BYTES = 3000
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "via")
_post_lock = threading.Lock()
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class UpdateRefused(Exception):
    """A request that cannot be honoured. status is the HTTP code the route answers with. detail carries the kind and the list of
    running work so the card can offer the second confirm. The kinds running, restart and not_available have no override."""

    def __init__(self, message, kind="refused", busy=None, unreadable=False, status=409):
        super().__init__(message)
        self.status = status
        self.detail = {"kind": kind, "busy": busy or [], "unreadable": unreadable}


# ---------------------------------------------------------------- settings, read at call time


def enabled():
    return os.environ.get(FLAG_ENV, "").strip().lower() not in ("", "0", "false", "off", "no")


def _home():
    return Path(os.path.expanduser(os.environ.get("HERMES_HOME") or str(paths.agent_home())))


def _dir():
    env = os.environ.get("OPSCENTER_AGENT_UPDATE_DIR", "").strip()
    return Path(os.path.expanduser(env)) if env else paths.state_dir() / "agent-update"


def _cache_path():
    return _dir() / "check.json"


def _run_path():
    return _dir() / "run.json"


def _lock_path():
    return _dir() / "refresh.json"


def _log_path():
    return _dir() / "update.log"


def _record_path():
    env = os.environ.get("HERMES_AFTER_UPDATE_STATUS", "").strip()
    return Path(os.path.expanduser(env)) if env else _home() / "state" / "after-update.json"


def _marker_path():
    return _home() / ".hermes-update-in-progress"


def _checkout():
    """The agent's source checkout, the same setting hermes/after-update reads."""
    return (
        Path(os.path.expanduser(os.environ.get("HERMES_UPDATE_CHECKOUT") or ""))
        if os.environ.get("HERMES_UPDATE_CHECKOUT")
        else _home() / "hermes-agent"
    )


def _bin():
    env = os.environ.get("OPSCENTER_AGENT_UPDATE_BIN", "").strip()
    return os.path.expanduser(env) if env else (shutil.which("hermes") or "hermes")


def channel():
    chan = os.environ.get("OPSCENTER_AGENT_UPDATE_CHANNEL", "").strip()
    return chan if re.fullmatch(r"[A-Za-z0-9._-]{1,40}", chan) else "stable"


def update_args():
    return ["update", "--yes", "--gateway", "--keep-stash", "--channel", channel()]


def patch_command():
    """The local customisation check as an argument list, or None when none is set (or it does not parse)."""
    raw = os.environ.get("OPSCENTER_AGENT_UPDATE_PATCH_CHECK", "").strip()
    if not raw:
        return None
    try:
        parts = shlex.split(raw)
    except ValueError:
        return None
    return [os.path.expanduser(p) if i == 0 else p for i, p in enumerate(parts)] or None


def _int_env(name, default):
    try:
        value = int(os.environ.get(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


def _child_env():
    env = dict(os.environ)
    env["HERMES_HOME"] = str(_home())
    env["PYTHONUNBUFFERED"] = "1"
    return env


# ---------------------------------------------------------------- small helpers


def _now():
    return time.time()


def _iso(ts=None):
    return dt.datetime.fromtimestamp(ts if ts is not None else _now(), dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _epoch(iso):
    try:
        return (
            dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
            .replace(tzinfo=dt.timezone.utc)
            .timestamp()
        )
    except (TypeError, ValueError):
        return None


def _clean(text, limit=600):
    """ASCII only, no colour codes, the last `limit` characters."""
    text = _ANSI.sub("", str(text or "")).replace("\r", "\n")
    text = text.replace("\u00b7", "-").replace("\u2192", "->")
    text = re.sub(r"[^\x20-\x7e\n]", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[-limit:]


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)
        f.write("\n")
    os.replace(tmp, path)


def _alive(pid):
    if not isinstance(pid, int) or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OverflowError:
        return False
    return True


def marker_live():
    """True while a live process holds the agent's update marker. The same reading as hermes/after-update: the first line is the owner's pid,
    the second is a start time and never a pid, and each later `delegate:<pid>` line names another holder. A marker left by a dead process
    is ignored. An unreadable one counts as held, and one with no pid does until it is clearly stale."""
    marker = Path(_marker_path())
    try:
        raw = marker.read_text(encoding="utf-8", errors="replace")
        age = _now() - marker.stat().st_mtime
    except FileNotFoundError:
        return False
    except OSError:
        return True
    lines = raw.splitlines()
    heads = [line.split()[0] for line in lines[:1] if line.split()]
    heads += [
        line.split()[0][len("delegate:") :] for line in lines[2:] if line.startswith("delegate:")
    ]
    pids = [int(h) for h in heads if h.isdigit() and int(h) > 1]
    if not pids:
        return age < EMPTY_MARKER_STALE_S
    return any(_alive(p) for p in pids)


def _run_cmd(cmd, timeout):
    """(returncode, output) and never raises. A command that cannot start or times out is rc -1."""
    try:
        p = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=_child_env()
        )
    except subprocess.TimeoutExpired:
        return -1, f"timed out after {timeout} seconds"
    except OSError as e:
        return -1, f"{type(e).__name__}: {e}"
    out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode(
        "utf-8", "replace"
    )
    return p.returncode, out


# ---------------------------------------------------------------- the three reads


def read_version():
    rc, out = _run_cmd([_bin(), "--version"], 30)
    line = _clean(out.strip().split("\n")[0] if out.strip() else "", 200)
    if rc != 0 or not line:
        return {
            "line": None,
            "version": None,
            "at": _iso(),
            "error": _clean(out, 200) or "no output",
        }
    m = re.search(r"\bv?(\d+\.\d+\.\d+[\w.+-]*)", line)
    return {"line": line, "version": m.group(1) if m else None, "at": _iso(), "error": None}


def read_patches():
    """The local customisation state, or None when no check command is set."""
    cmd = patch_command()
    if cmd is None:
        return None
    if not (os.path.isfile(cmd[0]) or shutil.which(cmd[0])):
        return {
            "state": "unknown",
            "rc": None,
            "detail": "The check command is not installed.",
            "at": _iso(),
        }
    rc, out = _run_cmd(cmd, PATCH_TIMEOUT_S)
    state = (
        "present" if rc == PATCHES_PRESENT else "missing" if rc == PATCHES_MISSING else "unknown"
    )
    detail = _clean(out, 400)
    if state == "unknown" and not detail:
        detail = f"The check ended with code {rc}."
    return {"state": state, "rc": rc, "detail": detail, "at": _iso()}


def parse_check(rc, out):
    """Turn the output of `<agent> update --check` into a verdict. Only a recognised verdict with a zero exit counts. Anything else is
    failed, never up to date."""
    text = _ANSI.sub("", out or "")
    base: dict = {
        "rc": rc,
        "at": _iso(),
        "channel": None,
        "target": None,
        "version": None,
        "sha": None,
    }
    chan = re.search(r"Update channel:\s*(\S+)", text)
    if chan:
        base["channel"] = _clean(chan.group(1), 40)
    detail = _clean(text, 500)
    if rc != 0:
        return dict(base, state="failed", detail=detail or (f"The check ended with code {rc}."))
    avail = re.search(r"Selected release available:\s*(.+)", text)
    if avail:
        label = _clean(avail.group(1), 120)
        base["target"] = label
        m = re.match(r"(?:(\S+)\s+)?(v?\d[\w.+-]*)(?:\s+\(([0-9a-f]{7,40})\))?\s*$", label)
        if m:
            base["version"], base["sha"] = m.group(2), m.group(3)
        return dict(base, state="available", detail=detail)
    behind = re.search(
        r"Update available(?::\s*(\d+) commits? behind (\S+)| \(behind (\S+)\))?", text
    )
    if behind:
        ref = behind.group(2) or behind.group(3) or "the branch"
        count = behind.group(1)
        base["target"] = (
            ("{} commit{} behind {}".format(count, "" if count == "1" else "s", ref))
            if count
            else ref
        )
        return dict(base, state="available", detail=detail)
    if re.search(r"newer than the selected release", text):
        return dict(base, state="ahead", detail=detail)
    if re.search(r"Holding at this build", text):
        return dict(base, state="held", detail=detail)
    if re.search(r"Already up to date|Up to date with the latest release|No newer release", text):
        return dict(base, state="current", detail=detail)
    return dict(
        base, state="failed", detail="The check ended without a verdict I recognise. " + detail
    )


def read_check():
    t0 = _now()
    rc, out = _run_cmd([_bin(), "update", "--check"], CHECK_TIMEOUT_S)
    res: dict = parse_check(rc, out)
    res["seconds"] = round(_now() - t0, 1)
    return res


# ---------------------------------------------------------------- the refresh job


def read_head():
    """The full commit id of the agent checkout, read from the git files (no subprocess, so GET stays cheap).
    None when it cannot be read. Handles a `.git` file, a detached HEAD, a branch and packed refs."""
    root = _checkout()
    try:
        git = root / ".git"
        if git.is_file():
            text = git.read_text(encoding="utf-8", errors="replace").strip()
            git = (root / text[len("gitdir:") :].strip()) if text.startswith("gitdir:") else git
        head = (git / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head):
            return head
        if not head.startswith("ref:"):
            return None
        ref = head[len("ref:") :].strip()
        common = git
        if (git / "commondir").is_file():
            common = git / (git / "commondir").read_text(encoding="utf-8").strip()
        for base in (git, common):
            loose = base / ref
            if loose.is_file():
                value = loose.read_text(encoding="utf-8", errors="replace").strip()
                return value if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) else None
        packed = (common / "packed-refs").read_text(encoding="utf-8", errors="replace")
        for line in packed.splitlines():
            parts = line.split()
            if (
                len(parts) == 2
                and parts[1] == ref
                and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", parts[0])
            ):
                return parts[0]
    except (OSError, ValueError):
        return None
    return None


def last_update_at():
    """Epoch of the newest update this machine knows of, from a run started here (its finish time) or the
    after-update record of an update (its time). None when there is none. An update made outside this page
    leaves only the second."""
    times = []
    run = _read_json(_run_path())
    if run.get("state") == "finished":
        times.append(_epoch(run.get("finished_at")))
    rec = _read_json(_record_path())
    if rec.get("trigger") == "update":
        times.append(_epoch(rec.get("at")))
    times = [t for t in times if t is not None]
    return max(times) if times else None


def check_verdict(cache):
    """(check, why). The cached check when it still describes this install, else (None, the reason).
    No check at all is (None, None). A check is dropped when the installed version or the checkout HEAD is
    not the one it was made against, or when it is older than the last update (the only test for a check
    cached before it recorded what it was made against)."""
    chk = cache.get("check")
    if not isinstance(chk, dict) or not chk:
        return None, None
    # a check made before this field existed has only its time to judge by
    against = chk.get("against") if isinstance(chk.get("against"), dict) else {}
    installed = (cache.get("version") or {}).get("version")
    made = against.get("version")
    if made and installed and made != installed:
        return (
            None,
            f"The last check was made against {made} and {installed} is installed, checking again.",
        )
    # Only for a check that does not say what it was made against. A current one is trusted: throwing it away
    # on its version number alone would check again forever when a release is re-cut under the same number.
    if (
        not against
        and chk.get("state") == "available"
        and installed
        and re.search(rf"(?<![\w.])v?{re.escape(installed)}(?![\w.])", chk.get("target") or "")
    ):
        return (
            None,
            f"The update the last check offered ({installed}) is the one installed, checking again.",
        )
    live, made_head = read_head(), against.get("head")
    if made_head and live and made_head != live:
        return None, "The last check was made before the agent checkout changed, checking again."
    check_at, updated = _epoch(cache.get("check_at")), last_update_at()
    if updated is not None and (check_at is None or check_at < updated):
        return None, "The last check was made before the last update, checking again."
    return chk, None


def drop_stale_check(cache):
    """The cache without its check when check_verdict refuses it. For readers that act on the verdict."""
    chk, why = check_verdict(cache)
    if chk is None and cache.get("check"):
        cache = {k: v for k, v in cache.items() if k != "check"}
    return cache


def refresh(network=True):
    """Gather the facts and write the cache. Local facts are written first so the card shows them while the network check runs. Run by
    `agent_update.py refresh`, never by a request."""
    cache = _read_json(_cache_path())
    cache["version"] = read_version()
    cache["patches"] = read_patches()
    cache["head"] = read_head()
    cache["local_at"] = _iso()
    _write_json(_cache_path(), cache)
    if network:
        # what the check is made against is read before it runs, so an update during it cannot pass for current
        against = {"version": (cache["version"] or {}).get("version"), "head": cache["head"]}
        cache["check"] = dict(read_check(), against=against)
        cache["check_at"] = _iso()
        _write_json(_cache_path(), cache)
    return cache


def read_cache():
    return _read_json(_cache_path())


def _refresh_running():
    lock = _read_json(_lock_path())
    if not lock:
        return False
    pid = lock.get("pid")
    at = _epoch(lock.get("at")) or 0
    if pid is None:
        return _now() - at < 30  # claimed, the child is being started
    return _alive(pid) and _now() - at < 15 * 60


def _claim_refresh():
    """True when this caller may start the refresh job. One at a time."""
    if _refresh_running():
        return False
    _write_json(_lock_path(), {"pid": None, "at": _iso()})
    return True


def _reap(proc):
    """Collect the exit status of a detached child so the server does not collect zombies. The child is in its own session and does not
    depend on this thread."""
    threading.Thread(target=proc.wait, daemon=True).start()


def _spawn_refresh(network):
    """Start `agent_update.py refresh` detached. The parent never waits for it."""
    cmd = [sys.executable, os.path.abspath(__file__), "refresh"] + ([] if network else ["--local"])
    p = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=_child_env(),
    )
    _write_json(_lock_path(), {"pid": p.pid, "at": _iso()})
    _reap(p)


def start_refresh(network=True):
    """Start the job unless one runs. Returns True when a job was started."""
    if not _claim_refresh():
        return False
    try:
        _spawn_refresh(network)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(_lock_path())
        raise
    return True


def _stale(cache, now):
    """(network_stale, local_stale)."""
    chk = cache.get("check") or {}
    ttl = _int_env("OPSCENTER_AGENT_UPDATE_TTL_S", CHECK_TTL_S)
    if chk.get("state") == "failed" or not chk:
        ttl = min(ttl, FAILED_TTL_S)
    at = _epoch(cache.get("check_at")) or 0
    local_at = _epoch(cache.get("local_at")) or 0
    refused = bool(chk) and check_verdict(cache)[0] is None
    live = read_head()
    moved = (
        bool(live) and cache.get("head") != live
    )  # the checkout changed since the version was read
    return (
        refused or now - at > ttl,
        moved or now - local_at > _int_env("OPSCENTER_AGENT_UPDATE_LOCAL_TTL_S", LOCAL_TTL_S),
    )


def ensure_fresh():
    """Start a refresh when the cached answer is old. Never waits. Skipped while an update runs."""
    if run_state().get("running") or marker_live():
        return False
    net, local = _stale(read_cache(), _now())
    if not (net or local):
        return False
    try:
        return start_refresh(network=net)
    except OSError:
        return False


# ---------------------------------------------------------------- the update run


def run_state():
    """The run record with `running` settled against reality, plus the log tail. Empty when none ran."""
    rec = _read_json(_run_path())
    if not rec:
        return {}
    out = dict(rec)
    running = rec.get("state") == "running"
    if running and not _alive(rec.get("pid")):
        started = _epoch(rec.get("started_at")) or 0
        # The wrapper wrote no result and is gone: killed, or the host restarted.
        out.update(state="lost", ok=False, finished_at=out.get("finished_at") or _iso())
        out["error"] = out.get("error") or (
            "The update process ended without recording a result (it was stopped or the host restarted)."
            if _now() - started < LOST_AFTER_S
            else "The update record is old and its process is gone."
        )
        running = False
    out["running"] = running
    out["log_tail"] = _log_tail(rec.get("log_offset") or 0)
    return out


def _log_tail(offset):
    try:
        with open(_log_path(), "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            start = (
                max(offset, size - LOG_TAIL_BYTES)
                if size >= offset
                else max(0, size - LOG_TAIL_BYTES)
            )
            f.seek(start)
            data = f.read()
    except OSError:
        return ""
    return _clean(data.decode("utf-8", "replace"), LOG_TAIL_BYTES)


def _log_size():
    try:
        return os.path.getsize(_log_path())
    except OSError:
        return 0


def _spawn_run(by, anyway):
    """Start the wrapper detached, in its own session, so a restart of this server does not touch it."""
    log = _log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    out = open(log, "ab")  # noqa: SIM115  (handed to the child, closed in the parent right after)
    try:
        cmd = [sys.executable, os.path.abspath(__file__), "run", "--by", by] + (
            ["--anyway"] if anyway else []
        )
        p = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
            env=_child_env(),
        )
    finally:
        out.close()
    _reap(p)
    return p.pid


def run_update(by="ops-center", anyway=False):
    """The wrapper. Runs the update, waits and records the result. Its exit code is 0 for a good update and 1 otherwise."""
    rec = _read_json(_run_path())
    rec.update(pid=os.getpid(), by=by, anyway=bool(anyway))
    _write_json(_run_path(), rec)
    cmd = [_bin()] + update_args()
    t0 = _now()
    print("--- {} update started by {}: {}".format(_iso(t0), by, " ".join(cmd)), flush=True)
    rc, error = None, None
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=_child_env())
        rec["child_pid"] = p.pid
        _write_json(_run_path(), rec)
        rc = p.wait()
    except OSError as e:
        error = f"{type(e).__name__}: {e}"
        print("update could not start: " + error, flush=True)
    rec.update(
        state="finished",
        exit_code=rc,
        ok=rc == 0,
        finished_at=_iso(),
        seconds=round(_now() - t0, 1),
        error=error,
    )
    _write_json(_run_path(), rec)
    print(f"--- {_iso()} update finished, exit code {rc}", flush=True)
    try:
        refresh(network=True)  # the version and the verdict changed
    except OSError as e:
        print(f"refresh after the update failed: {e}", flush=True)
    return 0 if rc == 0 else 1


# ---------------------------------------------------------------- GET and POST

RECORD_STATES = ("waiting", "ok", "attention")
RECORD_TRIGGERS = ("update", "drift", "release")


def read_record():
    """The after-update record (hermes/after-update), shaped and cleaned. None when there is none."""
    rec = _read_json(_record_path())
    if not rec:
        return None
    state = rec.get("state")
    return {
        "at": rec.get("at") if isinstance(rec.get("at"), str) else None,
        "state": state if state in RECORD_STATES else "unknown",
        "trigger": rec.get("trigger") if rec.get("trigger") in RECORD_TRIGGERS else None,
        "detail": _clean(rec.get("detail"), 600),
        "head": _clean(rec.get("head"), 40),
    }


def _engine_status():
    """What the runtime restart module knows, read live: safe, busy, running, error. With no restart script nothing can be read, and that
    is reported as an error, never as idle."""
    import runtime_restart

    st = runtime_restart.get()
    if st.get("configured") is False:
        return {
            "safe": False,
            "busy": [],
            "running": None,
            "error": "no runtime restart script is set, so what is running cannot be read",
        }
    return st


def _busy_labels(eng):
    out = []
    for b in eng.get("busy") or []:
        if isinstance(b, dict):
            out.append(_clean("{}: {}".format(b.get("kind", "unknown"), b.get("label", "")), 120))
    return out


def _why_not(chk, run, marker, discarded=None):
    """The reason the button is off, or None when an update can start."""
    if run.get("running"):
        return "An update started from here is running"
    if marker:
        return "Another update is running"
    if chk and chk.get("state") == "available":
        return None
    if not chk:
        return discarded or "No update check has finished yet"
    return {
        "failed": "The last update check failed, check again first",
        "current": "The agent is up to date",
        "ahead": "This install is newer than the selected release",
        "held": "The agent is holding at this build",
    }.get(chk.get("state"), "No update is available")


def get():
    """The card. Files only, so it answers at once. Starts a refresh when the answer is old."""
    try:
        started = ensure_fresh()
        cache = read_cache()
        run = run_state()
        marker = marker_live()
        chk, discarded = check_verdict(cache)
        check_at = _epoch(cache.get("check_at")) if chk else None
        reason = _why_not(chk, run, marker, discarded)
        return {
            "generated_at": _iso(),
            "channel": channel(),
            "installed": cache.get("version"),
            "check": chk,
            "check_discarded": discarded,
            "check_age_s": None if check_at is None else max(0, int(_now() - check_at)),
            "refreshing": bool(started or _refresh_running()),
            "patches": cache.get("patches") if patch_command() else None,
            "patches_checked": patch_command() is not None,
            "after_update": read_record(),
            "run": run or None,
            "marker": bool(marker),
            "can_update": reason is None,
            "update_reason": reason,
            "ttl_s": _int_env("OPSCENTER_AGENT_UPDATE_TTL_S", CHECK_TTL_S),
        }
    except (OSError, ValueError, KeyError, TypeError) as e:
        return {"error": _clean(e, 300), "can_update": False, "update_reason": "Status unreadable"}


def _check_now():
    if run_state().get("running") or marker_live():
        raise ValueError("an update is running, check again when it ends")
    start_refresh(network=True)
    return get()


def post(payload):
    if not isinstance(payload, dict):
        raise ValueError("an object is required")
    action = payload.get("action")
    if action == "check":
        return _check_now()
    if action != "update":
        raise ValueError("action must be check or update")
    if payload.get("confirm") is not True:
        raise ValueError(
            "an update restarts the agent and cuts off running chats, so confirm must be true"
        )
    anyway = payload.get("anyway") is True
    dry = payload.get("dry_run") is True
    with _post_lock:
        if run_state().get("running") or marker_live():
            raise UpdateRefused("An update is already running.", "running")
        if not (os.path.isfile(_bin()) or shutil.which(_bin())):
            raise UpdateRefused(
                "the agent command was not found, so nothing was started", "missing", status=501
            )
        chk, discarded = check_verdict(read_cache())
        if not chk or chk.get("state") != "available":
            raise UpdateRefused(
                "The last update check does not show an update (%s), so nothing was started."
                % ((chk or {}).get("state") or discarded or "not checked"),
                "not_available",
            )
        # Re-read what runs now, at the moment of the request, and refuse when it cannot be read.
        try:
            eng = _engine_status()
        except Exception as e:  # noqa: BLE001 - the restart script is consumer code, any failure means unreadable
            eng = {"safe": False, "busy": [], "error": f"{type(e).__name__}: {str(e)[:160]}"}
        if eng.get("running"):
            raise UpdateRefused(
                "A restart or compaction is running. Wait for it to finish.",
                "restart",
                _busy_labels(eng),
            )
        unreadable = bool(eng.get("error"))
        busy = _busy_labels(eng)
        if (unreadable or not eng.get("safe") or busy) and not anyway:
            if busy:
                why = f"{len(busy)} item{'' if len(busy) == 1 else 's'} running."
            elif unreadable:
                why = "What is running could not be read."
            else:
                why = "The agent is not idle."
            raise UpdateRefused(
                f"The agent is busy. {why} An update cuts it off.", "busy", busy, unreadable
            )
        command = " ".join(["<agent>"] + update_args())
        if dry:
            return {
                "dry_run": True,
                "would_run": command,
                "anyway": anyway,
                "busy": busy,
                "unreadable": unreadable,
            }
        rec = {
            "state": "running",
            "started_at": _iso(),
            "pid": None,
            "by": "ops-center",
            "anyway": anyway,
            "log_offset": _log_size(),
            "command": command,
        }
        _write_json(_run_path(), rec)
        try:
            rec["pid"] = _spawn_run("ops-center", anyway)
        except OSError as e:
            rec.update(
                state="finished", ok=False, exit_code=None, finished_at=_iso(), error=_clean(e, 200)
            )
            _write_json(_run_path(), rec)
            raise
        _write_json(_run_path(), rec)
    return dict(get(), starting=True)


def _loopback_only(headers):
    if {str(k).lower() for k in (headers or {})} & set(PROXY_HEADERS):
        raise UpdateRefused("an update can be started on the host itself only", "proxy", status=403)


def register(r):
    def read(q):
        return get()

    def write(q):
        _loopback_only(q.headers)
        return post(q.payload())

    def refused(fn):
        def run(q):
            try:
                return fn(q)
            except UpdateRefused as exc:
                return exc.status, dict(exc.detail, error=str(exc))

        return run

    r.add("GET", "/api/agent-update", read, name="agent_update.get")
    r.add("POST", "/api/agent-update", refused(write), name="agent_update.post")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "refresh":
        try:
            refresh(network="--local" not in argv)
        finally:
            with contextlib.suppress(OSError):
                os.remove(_lock_path())
        return 0
    if cmd == "run":
        by = argv[argv.index("--by") + 1] if "--by" in argv else "terminal"
        return run_update(by, "--anyway" in argv)
    print("usage: agent_update.py refresh [--local] | run [--by NAME] [--anyway]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
