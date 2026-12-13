"""Shared read-through GitHub cache for the ops center server.

Purpose: Every cron, gate and the ops center server on one host spend one code host token and one hourly budget of REST calls.
A server re-reads the same pull request data over and over (issue comments, changed files, commits, one Actions variable, the
jobs of finished runs). This module is the one place those reads go through, so an unchanged answer costs nothing and a
restart does not start cold. Nothing in the core calls it yet: a module or a consumer opts in by importing it, and a host that
never does reads, writes and holds nothing.

Two read shapes:

conditional_get(path) and paginated_get(path)
    A REST GET sent as `gh api -i -H "If-None-Match: <etag>" <path>`. GitHub answers 304 for an unchanged
    resource and does not charge a 304 against the hourly limit, so the cached body is replayed for free. The
    cache is keyed by the exact path, so every page of a list has its own ETag. A paginated list is read page
    by page (page 1 is the path as given, page N adds &page=N, the Link header says whether a next page
    exists), because each page has its own validator and a new comment only changes the last page.

immutable_get(key, fetch)
    For data that cannot change once it exists (the jobs of a completed run, keyed by run id and attempt). The caller's fetch runs once per key, the value is kept in memory and on
    disk, and a restart reads it back.

Failure rules (fail closed):
  - A non-200 that is not a replayable 304, a 304 with nothing cached, an unreadable body, and a gh process
    that cannot run are errors. An error never replaces the cached body and never reads as an empty list.
  - An answer with no ETag drops the entry, so the next read is unconditional.
  - A rate limit (HTTP 403 or 429 whose text says "rate limit") is a held state, not a failure to retry. The
    hold is remembered until the reset time GitHub gives (or a short default), no gh process is started while
    it lasts, the failure is never cached, and a caller that passes allow_stale=True keeps getting the last
    good value.

Errors raise the class the caller passes as error= (so a caller keeps its own handler) with the attributes
status and rate_limited set, and GhCacheError (a RuntimeError) when none is passed. Replays are fresh copies,
so a caller cannot change the cache.

Disk persistence is off until configure() or configure_default() names a directory (a server does it at
startup, tests use a scratch directory), so a script or a test that imports a migrated module never writes to
the live cache. Entries are one file each, written atomically with mode 0600 in a 0700 directory. A replayed
entry is rewritten at most once an hour. Entries are pruned by age and capped by count. Python 3.9.
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import paths

ETAG_MAX_AGE_S = 86400  # an entry unused for a day is dropped
IMMUTABLE_MAX_AGE_S = 14 * 86400
ETAG_MAX_ENTRIES = 600
IMMUTABLE_MAX_ENTRIES = 3000
MEMORY_MAX_BYTES = 48 * 1024 * 1024  # per kind, counted on the stored JSON text
MAX_BODY_BYTES = 4 * 1024 * 1024  # a larger body is returned but never kept
REWRITE_EVERY_S = 3600  # a replayed entry is written back at most this often
PRUNE_EVERY_S = 600
MAX_PAGES = 40
PAGE_SIZE = 100  # the per_page the shared readers ask for
HOLD_DEFAULT_S = 60
HOLD_MIN_S = 30
HOLD_MAX_S = 3700
FORMAT = 1

_KINDS = ("etag", "imm")


def default_gh():
    """The gh binary: GH_CACHE_GH_BIN, else GH_BIN (the one ghview.py reads), else gh on PATH, else the bare name."""
    return (
        os.environ.get("GH_CACHE_GH_BIN") or os.environ.get("GH_BIN") or shutil.which("gh") or "gh"
    )


def default_dir():
    """The cache folder when nothing names one: a cache folder under the ops center root (OPSCENTER_ROOT)."""
    return paths.root() / "cache" / "gh-cache"


def _limits(kind):
    """(max age in seconds, max entries) of one store, read at use so a test can change the constants."""
    if kind == "etag":
        return ETAG_MAX_AGE_S, ETAG_MAX_ENTRIES
    return IMMUTABLE_MAX_AGE_S, IMMUTABLE_MAX_ENTRIES


class GhCacheError(RuntimeError):
    """A read that could not be trusted. status is the HTTP status when there was one, else None."""

    status = None
    rate_limited = False


class RateLimited(GhCacheError):
    """GitHub's hourly limit is spent (or a hold from an earlier limit is still running)."""

    rate_limited = True


_lock = threading.Lock()
_cfg = {"dir": None}
_mem = {k: collections.OrderedDict() for k in _KINDS}
_mem_bytes = {k: 0 for k in _KINDS}
_flight = {}
_hold = {"until": 0.0, "why": "", "loaded": False}
_pruned_at = {k: 0.0 for k in _KINDS}
_stats = collections.Counter()
_run = subprocess.run  # test hook: the function that starts gh
_now = time.time  # test hook: the clock


# ---- configuration --------------------------------------------------------------------------------------------


def configure(directory):
    """Turn disk persistence on (a path) or off (None). Memory entries stay, the hold is re-read."""
    with _lock:
        _cfg["dir"] = Path(directory) if directory else None
        _hold["loaded"] = False


def configure_default():
    """What a server calls at startup to turn the disk store on: GH_CACHE_DIR when set ('off' or empty disables), else the default."""
    env = os.environ.get("GH_CACHE_DIR")
    if env is None:
        configure(default_dir())
    else:
        configure(None if env.strip().lower() in ("", "off", "none") else env)


def _dir():
    d = _cfg["dir"]
    if d is not None:
        return d
    env = os.environ.get("GH_CACHE_DIR")
    if env and env.strip().lower() not in ("off", "none"):
        return Path(env)
    return None


def reset(disk=False):
    """Forget everything held in memory, the hold and the counters. disk=True also empties the directory."""
    with _lock:
        for k in _KINDS:
            _mem[k].clear()
            _mem_bytes[k] = 0
            _pruned_at[k] = 0.0
        _flight.clear()
        _hold.update(until=0.0, why="", loaded=False)
        _stats.clear()
    d = _dir()
    if disk and d is not None and d.exists():
        for p in d.rglob("*"):
            if p.is_file():
                _unlink(p)


def stats():
    """Counters since start: gh_calls, http_200, http_304, hits (immutable), misses, errors, rate_limited,
    held (a read refused while a hold ran), stale (a value served from cache during a hold), write_errors."""
    with _lock:
        return collections.Counter(_stats)  # a counter that was never hit reads 0


def _count(name, n=1):
    with _lock:
        _stats[name] += n


# ---- errors and the rate limit hold ---------------------------------------------------------------------------


def _err(error, msg, status=None, rate_limited=False):
    cls = error or (RateLimited if rate_limited else GhCacheError)
    exc = cls(msg)
    exc.status = status
    exc.rate_limited = rate_limited
    return exc


def is_rate_limited(exc):
    """True for an error this module raised because of the hourly limit (or a hold from one)."""
    return bool(getattr(exc, "rate_limited", False)) or isinstance(exc, RateLimited)


def looks_rate_limited(text):
    return "rate limit" in (text or "").lower()


def _hold_file():
    d = _dir()
    return d / "hold.json" if d is not None else None


def _load_hold():
    with _lock:
        if _hold["loaded"]:
            return
        _hold["loaded"] = True
    p = _hold_file()
    if p is None:
        return
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
        until = float(rec["until"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    with _lock:
        if until > _hold["until"]:
            _hold["until"], _hold["why"] = until, str(rec.get("why") or "")[:200]


def hold_state():
    """{'held': bool, 'until': epoch, 'why': text}."""
    _load_hold()
    with _lock:
        until, why = _hold["until"], _hold["why"]
    return {"held": until > _now(), "until": until, "why": why}


def release_hold():
    with _lock:
        _hold.update(until=0.0, why="", loaded=True)
    p = _hold_file()
    if p is not None:
        _unlink(p)


def _set_hold(seconds, why):
    until = _now() + max(HOLD_MIN_S, min(HOLD_MAX_S, int(seconds)))
    with _lock:
        _hold["until"], _hold["why"], _hold["loaded"] = until, (why or "rate limit")[:200], True
        _stats["rate_limited"] += 1
    p = _hold_file()
    if p is not None:
        _write_atomic(p, json.dumps({"until": until, "why": (why or "")[:200]}))


def note_rate_limit(text, seconds=None):
    """For a caller whose own fetch hit the limit (immutable_get fetches): start the hold."""
    _set_hold(HOLD_DEFAULT_S if seconds is None else seconds, text)


def _hold_seconds(headers):
    now = _now()
    retry = headers.get("retry-after", "")
    if retry.isdigit():
        return int(retry)
    reset_at = headers.get("x-ratelimit-reset", "")
    if headers.get("x-ratelimit-remaining") == "0" and reset_at.isdigit():
        return int(reset_at) - now + 2
    return HOLD_DEFAULT_S


def _check_hold(error):
    st = hold_state()
    if st["held"]:
        _count("held")
        when = time.strftime("%H:%M:%S", time.localtime(st["until"]))
        raise _err(error, f"GitHub rate limit held until {when}, no call made", 403, True)


# ---- disk and memory entries ----------------------------------------------------------------------------------


def _unlink(p):
    try:
        os.unlink(p)
    except FileNotFoundError:
        pass
    except OSError:
        _count("write_errors")


def _write_atomic(path, data):
    """Best effort: a cache that cannot write is slower, never wrong. Failures are counted in stats()."""
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        if path.parent.parent == _dir():
            os.chmod(path.parent.parent, 0o700)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError:
        _count("write_errors")
        if tmp is not None:
            _unlink(tmp)


def _path_of(kind, key):
    d = _dir()
    if d is None:
        return None
    return d / kind / (hashlib.sha256(key.encode("utf-8")).hexdigest()[:40] + ".json")


def _encode(kind, key, entry):
    meta = {"v": FORMAT, "kind": kind, "key": key, "at": entry["at"]}
    if kind == "etag":
        meta.update(etag=entry["etag"], next=entry["next"], full=bool(entry.get("full")))
    return json.dumps(meta, separators=(",", ":")) + "\n" + entry["text"]


def _decode(kind, key, raw):
    """The entry stored in raw, or None when the file is not exactly what _encode wrote for this key."""
    head, _, text = raw.partition("\n")
    try:
        meta = json.loads(head)
        json.loads(text)
        if meta["v"] != FORMAT or meta["kind"] != kind or meta["key"] != key:
            return None
        entry = {"at": float(meta["at"]), "text": text, "saved": float(meta["at"])}
        if kind == "etag":
            if not isinstance(meta["etag"], str) or not meta["etag"]:
                return None
            entry.update(etag=meta["etag"], next=bool(meta["next"]), full=bool(meta.get("full")))
    except (ValueError, KeyError, TypeError):
        return None
    return entry


def _mem_put(kind, key, entry):
    with _lock:
        table = _mem[kind]
        old = table.pop(key, None)
        if old is not None:
            _mem_bytes[kind] -= len(old["text"])
        table[key] = entry
        _mem_bytes[kind] += len(entry["text"])
        max_entries = _limits(kind)[1]
        while table and (len(table) > max_entries or _mem_bytes[kind] > MEMORY_MAX_BYTES):
            _, dropped = table.popitem(last=False)
            _mem_bytes[kind] -= len(dropped["text"])


def _mem_drop(kind, key):
    with _lock:
        old = _mem[kind].pop(key, None)
        if old is not None:
            _mem_bytes[kind] -= len(old["text"])


def _get(kind, key):
    """The entry for key from memory, else from disk (and then in memory), else None. Expired is None."""
    max_age = _limits(kind)[0]
    with _lock:
        entry = _mem[kind].get(key)
        if entry is not None:
            _mem[kind].move_to_end(key)
    if entry is not None:
        if _now() - entry["at"] > max_age:
            _mem_drop(kind, key)
            return None
        return entry
    p = _path_of(kind, key)
    if p is None:
        return None
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        _count("write_errors")
        return None
    entry = _decode(kind, key, raw)
    if entry is None or _now() - entry["at"] > max_age:
        _unlink(p)
        return None
    _mem_put(kind, key, entry)
    return entry


def _store(kind, key, entry):
    entry["saved"] = entry["at"]
    _mem_put(kind, key, entry)
    p = _path_of(kind, key)
    if p is not None:
        _write_atomic(p, _encode(kind, key, entry))
        _maybe_prune(kind)


def _forget(kind, key):
    _mem_drop(kind, key)
    p = _path_of(kind, key)
    if p is not None:
        _unlink(p)


def _touch(kind, key, entry):
    """A replayed entry counts as used. The file is rewritten (etag) or touched (immutable) at most hourly."""
    now = _now()
    entry["at"] = now
    if now - entry.get("saved", 0.0) < REWRITE_EVERY_S:
        return
    entry["saved"] = now
    p = _path_of(kind, key)
    if p is None:
        return
    if kind == "etag":
        _write_atomic(p, _encode(kind, key, entry))
    else:
        try:
            os.utime(p, None)
        except OSError:
            _write_atomic(p, _encode(kind, key, entry))


def _maybe_prune(kind, force=False):
    """Drop files unused for the max age and the oldest beyond the cap. At most every PRUNE_EVERY_S."""
    d = _dir()
    if d is None:
        return
    now = _now()
    with _lock:
        if not force and now - _pruned_at[kind] < PRUNE_EVERY_S:
            return
        _pruned_at[kind] = now
    max_age, max_entries = _limits(kind)
    folder = d / kind
    try:
        files = [(p.stat().st_mtime, p) for p in folder.iterdir() if p.is_file()]
    except OSError:
        return
    live = []
    for mtime, p in files:
        if p.name.endswith(".tmp"):
            if now - mtime > 3600:
                _unlink(p)
        elif now - mtime > max_age:
            _unlink(p)
        else:
            live.append((mtime, p))
    live.sort(key=lambda x: x[0])
    for _, p in live[: max(0, len(live) - max_entries)]:
        _unlink(p)


def prune(force=True):
    """Prune both stores now (tests and a manual run)."""
    for kind in _KINDS:
        _maybe_prune(kind, force=force)


# ---- single flight ----------------------------------------------------------------------------------------------


class _Slot:
    def __init__(self):
        self.lock = threading.Lock()
        self.users = 0
        self.gen = 0


class _Flight:
    """One reader per key at a time. A reader that waited and finds another completed a read meanwhile
    reuses it, so parallel threads asking for the same path make one gh call."""

    def __init__(self, key):
        self.key = key

    def __enter__(self):
        with _lock:
            slot = _flight.get(self.key)
            if slot is None:
                slot = _flight[self.key] = _Slot()
            slot.users += 1
            self.slot, self.gen = slot, slot.gen
        self.slot.lock.acquire()
        return self.slot.gen != self.gen

    def done(self):
        self.slot.gen += 1

    def __exit__(self, *exc):
        self.slot.lock.release()
        with _lock:
            self.slot.users -= 1
            if self.slot.users == 0 and _flight.get(self.key) is self.slot:
                del _flight[self.key]
        return False


# ---- conditional reads ------------------------------------------------------------------------------------------

_NEXT = re.compile(r'rel="next"')


def _parse(text):
    """(status code or '', {lower header: value}, body) from `gh api -i` output, CRLF normalised."""
    text = (text or "").replace("\r\n", "\n")
    head, _, body = text.partition("\n\n")
    lines = head.splitlines()
    code = ""
    if lines and lines[0].startswith("HTTP/") and len(lines[0].split()) > 1:
        code = lines[0].split()[1]
    headers = {}
    for ln in lines[1:]:
        k, sep, v = ln.partition(":")
        if sep:
            headers[k.strip().lower()] = v.strip()
    return code, headers, body


def _detail(p, body):
    err = (getattr(p, "stderr", "") or "").strip()
    if err:
        return err
    try:
        msg = json.loads(body).get("message")
        if msg:
            return str(msg)
    except (ValueError, AttributeError):
        pass
    return (body or "").strip() or "gh api failed"


def _resolve_bin(gh):
    return gh if isinstance(gh, str) and gh else default_gh()


def _fetch_page(path, gh, timeout, error, fresh, allow_stale):
    """One conditional GET. Returns (parsed body, more pages). Raises on anything that is not a 200 or a
    replayable 304. A fresh=True read sends no If-None-Match (a read after a write)."""
    entry = _get("etag", path)

    def stale():
        if allow_stale and entry is not None:
            _count("stale")
            return json.loads(entry["text"]), entry["next"]
        return None

    if hold_state()["held"]:
        got = stale()
        if got is not None:
            return got
        _check_hold(error)
    argv = [_resolve_bin(gh), "api", "-i"]
    # A full last page with no next link is read without a validator: a 304 would hide a page 2 that
    # appeared with the 101st item.
    validate = entry is not None and not fresh and not (entry.get("full") and not entry["next"])
    if validate:
        argv += ["-H", f"If-None-Match: {entry['etag']}"]
    argv.append(path)
    _count("gh_calls")
    try:
        p = _run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _count("errors")
        raise _err(error, f"gh failed: {exc}") from exc
    code, headers, body = _parse(p.stdout)
    if code == "304" and validate:
        _count("http_304")
        _touch("etag", path, entry)
        return json.loads(entry["text"]), entry["next"]
    if code != "200" or p.returncode != 0:
        _count("errors")
        status = int(code) if code.isdigit() else None
        blob = f"{p.stderr or ''}\n{p.stdout or ''}"
        if status in (403, 429) and looks_rate_limited(blob):
            _set_hold(_hold_seconds(headers), _detail(p, body))
            exc = _err(error, f"GitHub rate limit: {_detail(p, body)}"[:300], status, True)
            got = stale()
            if got is not None:
                return got
            raise exc
        if status in (404, 410):
            _forget("etag", path)  # the resource is gone, so its old body must not replay
        if code == "304":
            raise _err(error, f"gh api {path[:80]}: 304 with nothing cached", 304)
        raise _err(error, f"gh api {path[:80]}: {_detail(p, body)}"[:300], status)
    _count("http_200")
    try:
        parsed = json.loads(body)
    except ValueError as exc:
        _forget("etag", path)
        _count("errors")
        raise _err(error, f"gh api {path[:80]}: unreadable answer: {exc}", 200) from exc
    etag = headers.get("etag", "")
    more = bool(_NEXT.search(headers.get("link", "")))
    text = json.dumps(parsed, separators=(",", ":"))
    if not etag or len(text) > MAX_BODY_BYTES:
        _forget("etag", path)
        return parsed, more
    full = isinstance(parsed, list) and len(parsed) >= PAGE_SIZE and not more
    _store("etag", path, {"etag": etag, "next": more, "full": full, "text": text, "at": _now()})
    return parsed, more


def _read_page(path, gh, timeout, error, fresh, allow_stale):
    """_fetch_page behind a per-path single flight."""
    flight = _Flight(path)
    with flight as waited:
        if waited and not fresh:
            entry = _get("etag", path)
            if entry is not None:
                _count("coalesced")
                return json.loads(entry["text"]), entry["next"]
        result = _fetch_page(path, gh, timeout, error, fresh, allow_stale)
        flight.done()
        return result


def conditional_get(path, gh=None, timeout=60, error=None, fresh=False, allow_stale=False):
    """The parsed JSON of one REST path, read conditionally. See the module docstring for the failure rules.
    gh is the gh binary (default default_gh()). error is the exception class to
    raise. fresh=True skips If-None-Match (use it for the read that proves a write landed)."""
    body, _ = _read_page(path, gh, timeout, error, fresh, allow_stale)
    return body


def _page_path(path, n):
    if n == 1:
        return path
    return f"{path}{'&' if '?' in path else '?'}page={n}"


def paginated_get(
    path, gh=None, timeout=60, error=None, fresh=False, allow_stale=False, max_pages=MAX_PAGES
):
    """Every item of a list endpoint as one list, read page by page with one ETag per page. The path should
    carry per_page=100. Raises when a page is not a list or the list runs past max_pages (never a short list)."""
    items = []
    n = 1
    while True:
        body, more = _read_page(_page_path(path, n), gh, timeout, error, fresh, allow_stale)
        if not isinstance(body, list):
            raise _err(error, f"gh api {path[:80]}: expected a list")
        items.extend(body)
        if not more:
            return items
        n += 1
        if n > max_pages:
            raise _err(error, f"gh api {path[:80]}: more than {max_pages} pages")


# ---- immutable reads --------------------------------------------------------------------------------------------


def _ikey(key):
    return json.dumps(key, sort_keys=True, separators=(",", ":"), default=str)


def immutable_get(key, fetch, error=None, cacheable=None):
    """The value for an immutable key. A hit (memory, then disk) returns a copy and costs nothing. A miss runs
    fetch() once (parallel callers of the same key wait for it), keeps the result and returns it. fetch must
    return JSON data. cacheable(value) false returns the value without keeping it. An exception from fetch
    propagates and nothing is kept, and an exception that says rate limit starts the hold. While a hold runs
    a miss raises (error class or RateLimited) without calling fetch."""
    k = _ikey(key)
    entry = _get("imm", k)
    if entry is not None:
        _count("hits")
        _touch("imm", k, entry)
        return json.loads(entry["text"])
    flight = _Flight("imm:" + k)
    with flight as waited:
        if waited:
            entry = _get("imm", k)
            if entry is not None:
                _count("hits")
                return json.loads(entry["text"])
        _check_hold(error)
        _count("misses")
        try:
            value = fetch()
        except Exception as exc:
            if looks_rate_limited(str(exc)):
                note_rate_limit(str(exc))
            raise
        flight.done()
    if value is None or (cacheable is not None and not cacheable(value)):
        return value
    try:
        text = json.dumps(value, separators=(",", ":"))
    except (TypeError, ValueError):
        return value
    if len(text) <= MAX_BODY_BYTES:
        _store("imm", k, {"text": text, "at": _now()})
    return value


# ---- shared readers (the one place each shape is read) ----------------------------------------------------------


def bind(fn, gh_bin, error=None):
    """Mark a module's gh helper with its binary (a function returning the path) and error class, so a shared
    reader called with that helper reads through the cache. A test that swaps the helper for a fake has no
    mark and gets the fake called, with the old argv."""
    fn.gh_cache_bind = (gh_bin, error)
    return fn


def _binding(gh):
    """(binary, error class, legacy callable) for a gh argument: a path, a bound helper, or a bare callable."""
    if isinstance(gh, str) or gh is None:
        return _resolve_bin(gh), None, None
    bound = getattr(gh, "gh_cache_bind", None)
    if bound is not None:
        getter, error = bound
        return (getter() if callable(getter) else getter), error, None
    return None, None, gh


def _json_line(obj):
    """One JSON value on one line, like jq @json, and safe for str.splitlines (U+0085, U+2028 and U+2029 are
    escaped, they are line breaks to splitlines)."""
    return (
        json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
        .replace("\u0085", "\\u0085")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def issue_comment_lines(repo, pr, gh=None, timeout=60):
    """The issue comments of a pull request as JSON lines (one object per line, oldest first), the shape of
    `gh api --paginate .../issues/N/comments --jq '.[] | @json'`. The one reader behind the review verdict,
    the triage markers and the decision cards."""
    path = f"repos/{repo}/issues/{int(pr)}/comments?per_page=100"
    binary, error, legacy = _binding(gh)
    if legacy is not None:
        out = legacy(["api", "--paginate", path, "--jq", ".[] | @json"], raw=True)
        return (out or "").splitlines()
    return [_json_line(c) for c in paginated_get(path, gh=binary, timeout=timeout, error=error)]


def pr_file_names(repo, pr, gh=None, timeout=90, error=None):
    """The filenames a pull request changes, in the API's order (the shape of `.[].filename`)."""
    path = f"repos/{repo}/pulls/{int(pr)}/files?per_page=100"
    items = paginated_get(path, gh=gh, timeout=timeout, error=error)
    return [
        str(f.get("filename") or "") for f in items if isinstance(f, dict) and f.get("filename")
    ]


def pr_commit_shas(repo, pr, gh=None, timeout=60, error=None):
    """The commit shas of a pull request, oldest first (the shape of `.[].sha`)."""
    path = f"repos/{repo}/pulls/{int(pr)}/commits?per_page=100"
    items = paginated_get(path, gh=gh, timeout=timeout, error=error)
    return [str(c.get("sha") or "") for c in items if isinstance(c, dict) and c.get("sha")]
