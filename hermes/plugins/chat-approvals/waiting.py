"""chat-approvals core: what a Hermes process is waiting on a person for, and applying one answer.

Purpose: Hermes keeps every unanswered prompt in memory of the process that raised it, so only that
         process can list it or settle it. This module reads those in-memory queues (never writes to
         them except through Hermes' own settle functions), writes one small file per process that the
         ops center reads, and applies an answer file that the ops center writes.

Layout under <HERMES_HOME>/chat-approvals (folders 0700, files 0600):
  pending/<pid>.json   what this process is waiting on, rewritten while it changes, removed on exit
  answers/<id>.json    one answer written by the ops center, claimed by rename, applied once
  results/<id>.json    what happened to that answer: applied, gone, expired, refused, changed, failed

Rules this module keeps:
  - A command approval offers only "once" and "deny". Never session or always.
  - An answer names one request id and the digest of what the person was shown, expires, and is
    applied once. A request that is gone reports "gone", never "applied".
  - Sudo, secret and vault prompts are listed by kind only (their parameters are never read) and are
    never answered here.
  - Command and question text is redacted the way Hermes redacts approval text. When the redaction
    helper is missing the text is withheld, not shown raw.
  - A Hermes internal this reads that has moved is reported as "unreadable: <why>" in that source's
    status. It is never reported as an empty list.

Works with the approval queues of Hermes 0.23.x and 1.1.x (approval.gate, approval.clarify_gateway,
tui_gateway.server_requests, gateway.session_server_requests). Nothing here names a person, a host
or a path: the folder comes from HERMES_HOME, or from CHAT_APPROVALS_DIR when that is set.

Date: 2026-12-31
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import importlib.machinery
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

logger = logging.getLogger("chat-approvals")

SCHEMA = 1
ANSWER_TTL_S = 120  # an answer older than this is refused as expired
STALE_S = 20  # a pending file not rewritten for this long is a process that went away
KEEP_S = 600  # answers and results older than this are removed
HEARTBEAT_S = 5.0  # rewrite an unchanged file this often so a reader can tell it is alive
MAX_TEXT = 4000
MAX_ANSWER = 2000

# Prompts that need a typed secret. Listed by kind only, never read, never answered.
SECRET_METHODS = frozenset({"sudo", "secret", "display.install.sudo"})
# Requests the app raises and settles by itself (drawing a card, applying a theme, reading a window).
# They are not waiting on a person, so they are not listed. Every other unknown method is listed as a link.
AUTOMATIC_METHODS = frozenset(
    {"approval", "preview.act", "tour", "theme.apply", "theme.pick", "window.read", "setup_beat"}
)
APPROVAL_CHOICES = ("once", "deny")


class Unreadable(Exception):
    """A Hermes internal this module reads is not where it expects it."""


# ---------------------------------------------------------------- folders and files


def hermes_home():
    env = os.environ.get("HERMES_HOME")
    if env:
        return Path(env)
    try:
        # The agent's own module: it runs in the agent's interpreter, so it is not a dependency this plugin installs or can pin.
        get_hermes_home = importlib.import_module("hermes_constants").get_hermes_home

        return Path(get_hermes_home())
    except Exception:
        return Path.home() / ".hermes"


def base_dir():
    env = os.environ.get("CHAT_APPROVALS_DIR")
    return Path(env) if env else hermes_home() / "chat-approvals"


def _ensure(path):
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(path, 0o700)
    return path


def folders(base=None):
    root = Path(base) if base else base_dir()
    _ensure(root)
    return {name: _ensure(root / name) for name in ("pending", "answers", "results")}


def write_private(path, doc):
    """Atomic 0600 write: temp file in the same folder, then rename."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    data = json.dumps(doc, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def file_stem(item_id):
    """Answer and result file name for a request id: a fixed set of safe characters, no path parts."""
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in str(item_id))[:120]


# ---------------------------------------------------------------- redaction


def _redactor():
    try:
        # The agent's own redactor, not a dependency this plugin installs or can pin.
        return importlib.import_module("agent.redact").redact_approval_display
    except Exception:
        return None


def shown(text, limit=MAX_TEXT):
    """(text, complete). Redacted text, cut at limit. Text is withheld when redaction is unavailable."""
    fn = _redactor()
    raw = "" if text is None else str(text)
    if fn is None:
        return "(withheld: the redaction helper is unavailable, open the chat)", False
    try:
        out = fn(raw)
    except Exception:
        return "(withheld: the redaction helper failed, open the chat)", False
    out = out if isinstance(out, str) else str(out)
    if len(out) > limit:
        return out[:limit], False
    return out, True


def digest(*parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(json.dumps(part, sort_keys=True, ensure_ascii=True, default=str).encode("ascii"))
        h.update(b"\x00")
    return h.hexdigest()[:24]


# ---------------------------------------------------------------- locating Hermes internals

_findable = {}


def _module_file_exists(name):
    """True when a dotted module is on the path, found without importing its parent package."""
    if name in _findable:
        return _findable[name]
    parts = name.split(".")
    ok = False
    try:
        top = importlib.machinery.PathFinder.find_spec(parts[0])
        if top is not None and top.submodule_search_locations:
            for loc in top.submodule_search_locations:
                rel = Path(loc).joinpath(*parts[1:])
                if rel.with_suffix(".py").is_file() or (rel / "__init__.py").is_file():
                    ok = True
                    break
    except Exception:
        ok = False
    _findable[name] = ok
    return ok


def _internal(name):
    """The loaded module, None when it exists but this process never loaded it, Unreadable when gone."""
    mod = sys.modules.get(name)
    if mod is not None:
        return mod
    if not _module_file_exists(name):
        raise Unreadable(f"{name} is not installed")
    return None


def _attr(mod, name, why):
    try:
        return getattr(mod, name)
    except AttributeError:
        raise Unreadable(f"{mod.__name__}.{name} is gone ({why})") from None


# ---------------------------------------------------------------- collectors
# Each returns a list of items. Each item: id, kind, source, session_id, text fields, answerable, reason.


def _item(item_id, kind, source, session_id, **fields):
    out = {
        "id": item_id,
        "kind": kind,
        "source": source,
        "session_id": session_id or "",
        "answerable": False,
        "reason": "",
    }
    out.update(fields)
    return out


def _question_list(raw_questions):
    """Wire questions -> [{qid, question, choices, multi_select}] with redacted text."""
    out = []
    for q in raw_questions or []:
        if not isinstance(q, dict):
            continue
        text, _ = shown(q.get("question"), 1500)
        choices = [shown(c, 300)[0] for c in (q.get("choices") or [])[:20]]
        out.append(
            {
                "qid": str(q.get("qid") or "q0")[:60],
                "question": text,
                "choices": choices,
                "raw_choices": [str(c) for c in (q.get("choices") or [])[:20]],
                "multi_select": bool(q.get("multi_select")),
            }
        )
    return out


def _clarify_answerable(questions):
    if not questions:
        return False, "the question could not be read"
    for q in questions:
        if q["multi_select"]:
            return False, "a multi-select question is answered in the chat"
        if q["choices"] and q["choices"] != [shown(c, 300)[0] for c in q["raw_choices"]]:
            return False, "a choice could not be shown whole"
    return True, ""


def collect_gate():
    """Command approvals waiting in approval.gate's gateway queues."""
    gate = _internal("approval.gate")
    if gate is None:
        return []
    lock = _attr(gate, "_lock", "the approval lock")
    queues = _attr(gate, "_gateway_queues", "the approval queue")
    snap = []
    with lock:
        for session_key, entries in list(queues.items()):
            for entry in list(entries):
                data = getattr(entry, "data", None)
                if not isinstance(data, dict):
                    raise Unreadable("approval.gate entries no longer carry a data dict")
                snap.append(
                    (session_key, dict(data), bool(getattr(entry, "text_deny_only", False)))
                )
    out = []
    for session_key, data, text_deny_only in snap:
        rid = str(data.get("request_id") or "")
        if not rid:
            continue
        command, complete = shown(data.get("command"))
        description, _ = shown(data.get("description"), 1000)
        kind = str(data.get("kind") or "command")
        deny_only = text_deny_only or not complete
        reason = ""
        if text_deny_only:
            reason = "Hermes marked this prompt deny only"
        elif not complete:
            reason = "the command is too long to show whole, approve it in the chat"
        if data.get("jobs"):
            deny_only, reason = True, "a batched card is approved in the chat"
        item = _item(
            f"gate:{rid}",
            "command",
            "approval.gate",
            session_key,
            command=command,
            description=description,
            approval_kind=kind[:40],
            choices=list(APPROVAL_CHOICES) if not deny_only else ["deny"],
            optional=_is_optional(data),
        )
        item["answerable"] = True
        item["reason"] = reason
        item["digest"] = digest("gate", rid, session_key, command, description)
        out.append(item)
    return out


def _is_optional(data):
    mod = sys.modules.get("approval.schedule_card")
    fn = getattr(mod, "is_optional_card", None) if mod else None
    if fn is None:
        return False
    try:
        return bool(fn(data))
    except Exception:
        return False


def collect_clarify_gateway():
    """Questions raised through chat platforms and the API (approval.clarify_gateway)."""
    cg = _internal("approval.clarify_gateway")
    if cg is None:
        return []
    lock = _attr(cg, "_lock", "the clarify lock")
    entries = _attr(cg, "_entries", "the clarify table")
    snap = []
    with lock:
        for cid, entry in list(entries.items()):
            event = getattr(entry, "event", None)
            if event is None or event.is_set():
                continue
            snap.append(
                (
                    str(cid),
                    str(getattr(entry, "session_key", "")),
                    getattr(entry, "question", ""),
                    list(getattr(entry, "choices", None) or []),
                    bool(getattr(entry, "multi_select", False)),
                )
            )
    out = []
    for cid, session_key, question, choices, multi in snap:
        questions = _question_list(
            [{"qid": "q0", "question": question, "choices": choices, "multi_select": multi}]
        )
        ok, reason = _clarify_answerable(questions)
        item = _item(
            f"clarify:{cid}",
            "question",
            "approval.clarify_gateway",
            session_key,
            questions=questions,
        )
        item["answerable"], item["reason"] = ok, reason
        item["digest"] = digest(
            "clarify", cid, session_key, [q["question"] for q in questions], choices
        )
        out.append(item)
    return out


def _runtime_session_key(sid):
    """Desktop backend: the runtime session id of a request -> the stored session id."""
    srv = sys.modules.get("tui_gateway.server")
    sessions = getattr(srv, "_sessions", None) if srv else None
    if not isinstance(sessions, dict):
        return ""
    lock = getattr(srv, "_sessions_lock", None)
    try:
        if lock is not None:
            with lock:
                rec = sessions.get(sid)
        else:
            rec = sessions.get(sid)
    except Exception:
        return ""
    return str((rec or {}).get("session_key") or "") if isinstance(rec, dict) else ""


def _request_items(layer, rows):
    """rows: [(request_id, session_id, method, params, qids)]. Shared by both server-request layers."""
    out = []
    for rid, session_id, method, params, qids in rows:
        if method == "clarify":
            questions = _question_list((params or {}).get("questions"))
            ok, reason = _clarify_answerable(questions)
            if not qids:
                ok, reason = False, "the question has no answer slots"
            elif sorted(str(q) for q in qids) != sorted(q["qid"] for q in questions):
                ok, reason = False, "the question ids do not match"
            item = _item(f"{layer}:{rid}", "question", layer, session_id, questions=questions)
            item["answerable"], item["reason"] = ok, reason
            item["digest"] = digest(layer, rid, session_id, [q["question"] for q in questions])
            out.append(item)
        elif method in AUTOMATIC_METHODS or method.startswith(("window.", "theme.")):
            continue
        else:
            secret = method in SECRET_METHODS or method.startswith("vault.")
            item = _item(
                f"{layer}:{rid}",
                "secret" if secret else "prompt",
                layer,
                session_id,
                reason=(
                    "needs a password, secret or code typed in the chat, never answered here"
                    if secret
                    else "this kind of prompt is answered in the chat"
                ),
            )
            item["digest"] = digest(layer, rid, session_id, method)
            if not secret:
                item["method"] = method[:60]
            out.append(item)
    return out


def collect_server_requests():
    """Desktop questions (tui_gateway.server_requests, the backend that runs `hermes serve`)."""
    srq = _internal("tui_gateway.server_requests")
    if srq is None:
        return []
    lock = _attr(srq, "_lock", "the request lock")
    table = _attr(srq, "_open", "the open request table")
    rows = []
    with lock:
        for rid, req in list(table.items()):
            sid = str(getattr(req, "sid", ""))
            rows.append(
                (
                    str(rid),
                    sid,
                    str(getattr(req, "method", "")),
                    dict(getattr(req, "params", None) or {})
                    if getattr(req, "method", "") == "clarify"
                    else {},
                    list(getattr(req, "qids", None) or []),
                )
            )
    # The runtime id is mapped to the stored session id after the request lock is released, so the two
    # locks are never held together.
    rows = [
        (rid, _runtime_session_key(sid) or sid, method, params, qids)
        for rid, sid, method, params, qids in rows
    ]
    return _request_items("srq", rows)


def collect_session_owner():
    """Questions the session owner sent to its viewers (gateway.session_server_requests)."""
    sso = _internal("gateway.session_server_requests")
    if sso is None:
        return []
    lock = _attr(sso, "_lock", "the request lock")
    table = _attr(sso, "_open", "the open request table")
    rows = []
    with lock:
        for rid, pend in list(table.items()):
            if getattr(pend, "target", None) is not None:
                continue  # a request to one device, not to a person
            method = str(getattr(pend, "method", ""))
            rows.append(
                (
                    str(rid),
                    str(getattr(pend, "session_id", "")),
                    method,
                    dict(getattr(pend, "params", None) or {}) if method == "clarify" else {},
                    list(getattr(pend, "qids", None) or []),
                )
            )
    return _request_items("sso", rows)


COLLECTORS = (
    ("approval.gate", collect_gate),
    ("approval.clarify_gateway", collect_clarify_gateway),
    ("tui_gateway.server_requests", collect_server_requests),
    ("gateway.session_server_requests", collect_session_owner),
)


def collect():
    """(items, sources). sources[name] is "ok", "not loaded" or "unreadable: <why>"."""
    items, sources = [], {}
    for name, fn in COLLECTORS:
        try:
            got = fn()
            sources[name] = "ok" if sys.modules.get(name) is not None else "not loaded"
            items.extend(got)
        except Unreadable as exc:
            sources[name] = f"unreadable: {exc}"
        except Exception as exc:
            sources[name] = f"unreadable: {type(exc).__name__}"
            logger.debug("collector %s failed", name, exc_info=True)
    return items, sources


# ---------------------------------------------------------------- applying an answer


def _gone(detail="the request is not waiting any more"):
    return {"status": "gone", "detail": detail}


def _refused(detail):
    return {"status": "refused", "detail": detail}


def _find_live(item_id):
    items, _ = collect()
    return next((i for i in items if i["id"] == item_id), None)


def _apply_gate(item, doc):
    choice = doc.get("choice")
    if choice not in APPROVAL_CHOICES:
        return _refused("only once and deny can be answered here")
    if choice == "once" and "once" not in item.get("choices", []):
        return _refused(item.get("reason") or "this prompt can only be denied here")
    gate = _internal("approval.gate")
    if gate is None:
        return _gone()
    rid = item["id"].split(":", 1)[1]
    with _attr(gate, "_lock", "the approval lock"):
        key = next(
            (
                k
                for k, entries in _attr(gate, "_gateway_queues", "the approval queue").items()
                if any(getattr(e, "data", {}).get("request_id") == rid for e in entries)
            ),
            None,
        )
    if key is None:
        return _gone()
    try:
        count = _attr(gate, "resolve_gateway_approval", "the settle call")(
            key, choice, request_id=rid
        )
    except ValueError as exc:
        return _refused(str(exc)[:200])
    if not count:
        return _gone()
    return {"status": "applied", "detail": "approved once" if choice == "once" else "denied"}


def _clean_answers(item, doc):
    """{qid: text} validated against the live questions, or an error string."""
    answers = doc.get("answers")
    if not isinstance(answers, dict):
        return None, "answers must be an object"
    out = {}
    for q in item.get("questions", []):
        text = answers.get(q["qid"])
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_ANSWER:
            return None, "every question needs an answer"
        out[q["qid"]] = text  # a listed choice or my own words, the chat accepts both
    if set(answers) - set(out):
        return None, "an answer names a question that is not asked"
    return out, ""


def _apply_clarify_gateway(item, doc):
    answers, err = _clean_answers(item, doc)
    if answers is None:
        return _refused(err)
    cg = _internal("approval.clarify_gateway")
    if cg is None:
        return _gone()
    cid = item["id"].split(":", 1)[1]
    if not _attr(cg, "resolve_gateway_clarify", "the settle call")(cid, answers["q0"]):
        return _gone()
    return {"status": "applied", "detail": "answered"}


def _lock_all(mod, rid, answers, **kw):
    lock_answer = _attr(mod, "lock_answer", "the answer call")
    remaining = None
    for qid, text in answers.items():
        try:
            remaining = lock_answer(rid, qid, text, **kw)
        except ValueError:
            return _refused("a question id is not part of the request")
        if remaining is None:
            return _gone()
    if remaining:
        return {
            "status": "failed",
            "detail": "the request is still waiting on " + ", ".join(remaining),
        }
    return {"status": "applied", "detail": "answered"}


def _apply_srq(item, doc):
    answers, err = _clean_answers(item, doc)
    if answers is None:
        return _refused(err)
    srq = _internal("tui_gateway.server_requests")
    if srq is None:
        return _gone()
    return _lock_all(srq, item["id"].split(":", 1)[1], answers)


def _apply_sso(item, doc):
    answers, err = _clean_answers(item, doc)
    if answers is None:
        return _refused(err)
    sso = _internal("gateway.session_server_requests")
    if sso is None:
        return _gone()
    rid = item["id"].split(":", 1)[1]
    with _attr(sso, "_lock", "the request lock"):
        pend = _attr(sso, "_open", "the open request table").get(rid)
        bound = (
            (getattr(pend, "session_id", None), getattr(pend, "events", None))
            if pend is not None
            else None
        )
    if bound is None:
        return _gone()
    # The session owner refuses an answer from anything but an attached viewer. This answer comes from
    # the local operator through the ops center, so it is bound to the exact request instead: the same
    # session id and the very event stream the request went out on.
    return _lock_all(
        sso,
        rid,
        answers,
        session_ok=lambda sid, events: (sid, events) == bound and events is bound[1],
    )


APPLIERS = {
    "gate": _apply_gate,
    "clarify": _apply_clarify_gateway,
    "srq": _apply_srq,
    "sso": _apply_sso,
}


def apply_answer(doc, now=None):
    """Apply one answer document. Returns {status, detail}. Never raises for a bad document."""
    now = time.time() if now is None else now
    if not isinstance(doc, dict) or not isinstance(doc.get("id"), str) or ":" not in doc["id"]:
        return _refused("not an answer document")
    try:
        if now > float(doc.get("expires", 0)) or now < float(doc.get("issued", now)) - 5:
            return {"status": "expired", "detail": "the answer is older than it is allowed to be"}
    except (TypeError, ValueError):
        return _refused("bad times in the answer")
    item = _find_live(doc["id"])
    if item is None:
        return _gone()
    if doc.get("digest") != item.get("digest"):
        return {
            "status": "changed",
            "detail": "what is waiting is not what was shown, reload and look again",
        }
    if item["kind"] in ("secret", "prompt") or not item.get("answerable"):
        return _refused(item.get("reason") or "this prompt is answered in the chat")
    try:
        return APPLIERS[item["id"].split(":", 1)[0]](item, doc)
    except Unreadable as exc:
        return {"status": "failed", "detail": f"unreadable: {exc}"}
    except Exception as exc:
        logger.exception("applying an answer failed")
        return {"status": "failed", "detail": type(exc).__name__}


# ---------------------------------------------------------------- the per-process reporter


def process_kind():
    argv = [str(a) for a in (sys.argv or [])]
    for word in ("serve", "gateway", "dashboard"):
        if word in argv:
            return word
    return "other"


class Reporter:
    """Writes this process's pending file and applies answers addressed to its own requests."""

    def __init__(self, base=None, pid=None):
        self.dirs = folders(base)
        self.pid = pid or os.getpid()
        self.path = self.dirs["pending"] / f"{self.pid}.json"
        self.kind = process_kind()
        self._seen = {}
        self._vanished = {}
        self._last_write = 0.0
        self._last_doc = None
        self._lock = threading.Lock()

    def _stamp(self, items, now):
        for item in items:
            item["created"] = self._seen.setdefault(item["id"], now)
        for gone in set(self._seen) - {i["id"] for i in items}:
            del self._seen[gone]
            self._vanished[gone] = (
                now  # an answer that arrives late for it is told "gone", not left unread
            )
        for old in [k for k, t in self._vanished.items() if now - t > KEEP_S]:
            del self._vanished[old]

    def tick(self, now=None):
        """One pass: snapshot, write if changed (or on the heartbeat), apply addressed answers."""
        now = time.time() if now is None else now
        with self._lock:
            items, sources = collect()
            self._stamp(items, now)
            doc = {
                "schema": SCHEMA,
                "pid": self.pid,
                "process": self.kind,
                "home": str(hermes_home()),
                "sources": sources,
                "items": [{k: v for k, v in i.items() if k != "raw_choices"} for i in items],
            }
            body = json.dumps(doc, sort_keys=True)
            quiet = not items and self.kind not in ("serve", "gateway", "dashboard")
            quiet = quiet and not any(v.startswith("unreadable") for v in sources.values())
            if quiet:
                self.close()  # a short-lived command with nothing waiting leaves no file behind
                self._last_doc = None
            elif body != self._last_doc or now - self._last_write >= HEARTBEAT_S:
                doc["updated"] = now
                write_private(self.path, doc)
                self._last_doc, self._last_write = body, now
            self._answers(items, now)
            self._prune(now)

    def _answers(self, items, now):
        mine = {file_stem(k): k for k in self._vanished}
        mine.update({file_stem(i["id"]): i["id"] for i in items})
        if not mine:
            return
        for path in sorted(self.dirs["answers"].glob("*.json")):
            if path.stem not in mine:
                continue
            claimed = path.with_name(f"{path.stem}.claimed-{self.pid}")
            try:
                os.rename(
                    path, claimed
                )  # first process to rename it owns it, a second finds nothing
            except OSError:
                continue
            try:
                try:
                    doc = json.loads(claimed.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    doc = None
                if isinstance(doc, dict) and doc.get("id") != mine[path.stem]:
                    result = _refused("the file name and the request do not match")
                else:
                    result = apply_answer(doc, now)
            finally:
                with contextlib.suppress(OSError):
                    claimed.unlink()
            result.update(id=mine[path.stem], pid=self.pid, at=now)
            write_private(self.dirs["results"] / f"{path.stem}.json", result)

    def _prune(self, now):
        for name in ("answers", "results"):
            for path in self.dirs[name].iterdir():
                try:
                    if now - path.stat().st_mtime > KEEP_S:
                        path.unlink()
                except OSError:
                    pass

    def close(self):
        with contextlib.suppress(OSError):
            self.path.unlink()


# ---------------------------------------------------------------- the guard


def guard_needles():
    """Spellings of the approvals folder. A command that names it never needs to."""
    base = base_dir()
    needles = {
        str(base).lower(),
        str(hermes_home() / "chat-approvals").lower(),
        "chat-approvals/answers",
        # the folder by its last two parts, so a command that spells home as a variable is caught too
        f"/{base.parent.name}/{base.name}".lower(),
    }
    with contextlib.suppress(
        ValueError
    ):  # outside the home folder there is no short spelling of the folder
        needles.add("~/" + base.relative_to(Path.home()).as_posix().lower())
    return needles


ROUTE_NEEDLE = "chat-approvals/answer"
# The route only matters when the call could reach it. Source files and notes may name it.
REQUEST_HINTS = (
    "http:",
    "https:",
    "localhost",
    "127.0.0.1",
    "curl",
    "wget",
    "urlopen",
    "requests.",
    "fetch(",
)
FILE_TOOLS = frozenset({"write_file", "patch", "read_file", "search_files"})


def _file_targets(args):
    """The paths a file tool acts on, never the text it writes."""
    if not isinstance(args, dict):
        return str(args)
    found = [str(args.get(k) or "") for k in ("path", "file_path")]
    for line in str(args.get("patch") or "").splitlines():
        if line.startswith("*** ") and " File: " in line:
            found.append(line.split(" File: ", 1)[1])
    return "\n".join(found)


def guard_refusal(tool_name, args):
    """A message when an agent tool call touches the answer folder or calls the answer route, else None.

    This is a guard against a chat approving itself by accident or by instruction. It is not an
    isolation boundary: the agent and Hermes run as the same user."""
    if tool_name in FILE_TOOLS:
        text = _file_targets(args)
    else:
        try:
            text = json.dumps(args, ensure_ascii=True, default=str)
        except (TypeError, ValueError):
            text = str(args)
    low = text.lower().replace("\\/", "/")
    touched = any(needle and needle in low for needle in guard_needles())
    if not touched and tool_name not in FILE_TOOLS and ROUTE_NEEDLE in low:
        touched = any(hint in low for hint in REQUEST_HINTS)
    if touched:
        return (
            "BLOCKED: approvals are answered by the person, in the ops center or in the chat. "
            f"The tool {tool_name or 'call'} touches the approval answer folder or route, so it was not run."
        )
    return None
