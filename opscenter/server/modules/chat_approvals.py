"""
chat_approvals.py
Purpose: Everything a chat is waiting on a person for, in one list, with an answer that reaches the chat. Opt in: with
         OPSCENTER_CHAT_APPROVALS off there is no route, nothing is imported and no file is created.

         The list is built from what the chat-approvals Hermes plugin reports. Each Hermes process that loaded the plugin writes
         <folder>/pending/<pid>.json with its command approvals, its questions, and the password, secret and vault prompts (listed
         by kind only). An answer is a file in <folder>/answers/ that the same process applies in its own memory and reports in
         <folder>/results/. The folder is CHAT_APPROVALS_DIR, else <agent home>/chat-approvals (the plugin writes under
         HERMES_HOME/chat-approvals, so the two must name the same folder).

         The app card part is optional and lives behind a provider (OPSCENTER_APPROVALS_PROVIDER, see below). With no provider the
         list holds command approvals and questions only and no card code is imported.

Rules kept here (the plugin keeps the same ones on its side):
         - A command approval can only be approved once or denied. Never for the session, never always.
         - An answer names one request and the digest of what the person was shown, expires after ANSWER_TTL_S and is applied once.
           A request that is gone reports "gone", never "applied".
         - Password, secret and vault prompts are listed and linked, never read and never answered here.
         - Nothing in the plugin's files is trusted blindly. A stale file, a dead process or an unreadable file is reported as
           such, and "nothing waiting" is only said when at least one process is reporting and every source was readable.
         - Files are 0600 and folders 0700.

Provider (`path/to/file.py:ClassName`, OPSCENTER_APPROVALS_PROVIDER), every method optional:
         sessions(keys) -> {key: {id, title}}     chat titles and ids for the session keys the plugin reported, read only
         cards(now) -> [{session_id, message_id, index, card, created, title}]
                                                  app cards that ask (review, choice, checklist, form) in a chat the person has not
                                                  written in since. It raises when it cannot read, and that is reported, never shown as empty.
         chat_open(session_id) -> bool            true when an answer has somewhere to go
         deliver(session_id, text, title)         send one answered card into its chat, raises ValueError when the chat is not open
         authorize(headers, action, key) -> actor | falsy
                                                  actions chatapprovals.read and chatapprovals.answer. The null default allows both
                                                  on the host itself, the gate has already limited the request to the loopback host.
Record:  Every answer sent from here adds one line to <folder>/answered.jsonl (mode 0600, the newest LOG_KEEP kept): when, what was
         asked, what was chosen, which chat, how it ended and where it came from (this computer or another device). It is a history
         for the person, never evidence: answers given in a chat are not in it and the plugin's guard only stops chat tools. An
         answer to a password, secret or code prompt, or to a request that is not waiting, is stored with no text. A line that
         cannot be written never undoes the answer, the result says so. GET /api/chat-approvals adds the last day as `recent`.
Routes:  GET /api/chat-approvals          the list, with `recent` and `record_problem`
         POST /api/chat-approvals/answer  {id, digest, choice?|answers?|picks?|ticked?|values?}
Date:    2026-12-31
"""

from __future__ import annotations

import contextlib
import datetime as dt
import ipaddress
import json
import os
import re
import threading
import time
from pathlib import Path

import optional_provider as op
import paths

PROVIDER_ENV = "OPSCENTER_APPROVALS_PROVIDER"
FLAG_ENV = "OPSCENTER_CHAT_APPROVALS"
ANSWER_TTL_S = 60
WAIT_RESULT_S = 6.0
STALE_S = 20  # a pending file not rewritten for this long belongs to a process that went away
DEAD_FILE_S = 120  # and a dead process's file this old is removed
MAX_TEXT = 2000
ID_RE = re.compile(r"^[A-Za-z0-9:._-]{1,200}$")
LINK_RE = re.compile(r"[A-Za-z0-9._-]{1,200}")
HANDED_OFF_S = (
    180  # a card answer is not seen as a chat message for a moment, so a second send is refused
)

LOG_KEEP = 500  # lines of the record of answers that are kept
RECENT_WINDOW_S = 24 * 3600
RECENT_MAX = 10

_answering = set()
_handed_off = {}
_answering_lock = threading.Lock()
_log_lock = threading.Lock()


class ApprovalError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- paths


def base_dir():
    env = os.environ.get("CHAT_APPROVALS_DIR")
    return Path(env) if env else paths.agent_home() / "chat-approvals"


def _ensure(path):
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(
        OSError
    ):  # a folder the person owns but cannot chmod is still theirs, the files in it stay 0600
        os.chmod(path, 0o700)
    return path


def _write_private(path, doc):
    _write_private_bytes(
        path, json.dumps(doc, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    )


def _write_private_bytes(path, data):
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _stem(item_id):
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in str(item_id))[:120]


def _iso(epoch):
    return dt.datetime.fromtimestamp(float(epoch), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _text(value, n=MAX_TEXT):
    return " ".join(str(value if value is not None else "").split())[:n]


def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, ValueError, TypeError, OverflowError):
        return True
    return True


def _link(session_id):
    return f"hermes://open/{session_id}" if session_id and LINK_RE.fullmatch(session_id) else ""


# ---------------------------------------------------------------- the plugin's files


def read_processes(now=None, base=None, alive=_pid_alive):
    """([process docs], [problems]). A file that cannot be read is a problem, never a silent skip."""
    now = time.time() if now is None else now
    pending = Path(base) / "pending" if base else base_dir() / "pending"
    procs, problems = [], []
    if not pending.is_dir():
        return procs, problems
    try:
        files = sorted(pending.glob("*.json"))
    except OSError as exc:
        return procs, [f"cannot read the pending folder: {type(exc).__name__}"]
    for path in files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if (
                not isinstance(doc, dict)
                or doc.get("schema") != 1
                or not isinstance(doc.get("items"), list)
            ):
                raise ValueError("unknown layout")
            pid = int(doc["pid"])
            updated = float(doc["updated"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"cannot read {path.name}: {type(exc).__name__}")
            continue
        if not alive(pid):
            if now - updated > DEAD_FILE_S:
                with contextlib.suppress(OSError):  # only a stale file, the next read tries again
                    path.unlink()
            continue
        if now - updated > STALE_S:
            problems.append(
                f"process {pid} ({doc.get('process', '?')}) has not reported for {int(now - updated)} seconds"
            )
            continue
        procs.append(doc)
    return procs, problems


# ---------------------------------------------------------------- the optional provider


def _call(provider, name, *args):
    """(value, problem). A provider method that is missing is (None, ""), one that raises is a problem."""
    fn = op.method(provider, name)
    if fn is None:
        return None, ""
    try:
        return fn(*args), ""
    except Exception as exc:  # noqa: BLE001 - a consumer's code must never blank the list, it is reported instead
        return None, f"the approvals provider could not run {name}: {type(exc).__name__}"


def _sessions(keys, provider):
    """{key: {id, title}} for chats, by the session key the plugin reported. Display only, so a failure leaves the key bare."""
    keys = [k for k in {str(k) for k in keys if k}][:200]
    if not keys:
        return {}
    value, _problem = _call(provider, "sessions", keys)
    return value if isinstance(value, dict) else {}


def _cards(now, provider):
    """(items, problem). No provider or no cards method is an empty, complete answer. That is the optional part."""
    if op.method(provider, "cards") is None:
        return [], ""
    value, problem = _call(provider, "cards", now)
    if problem:
        return [], problem
    if not isinstance(value, list):
        return [], "the approvals provider cards method did not return a list"
    import chat_approval_cards as cards  # only imported when a provider supplies cards

    out = []
    for raw in value:
        try:
            out.append(cards.card_item(raw, answerable=op.method(provider, "deliver") is not None))
        except (KeyError, TypeError, ValueError):
            return [], "the approvals provider returned a card this page cannot read"
    return out, ""


# ---------------------------------------------------------------- the merged list


def build(now=None, base=None, provider=None, alive=_pid_alive):
    now = time.time() if now is None else now
    procs, problems = read_processes(now, base, alive)
    keys = [i.get("session_id") for p in procs for i in p["items"] if isinstance(i, dict)]
    sessions = _sessions(keys, provider)
    items = []
    for proc in procs:
        for raw in proc["items"]:
            if (
                not isinstance(raw, dict)
                or not isinstance(raw.get("id"), str)
                or not ID_RE.match(raw["id"])
            ):
                problems.append(f"process {proc['pid']} listed an item this page cannot read")
                continue
            key = raw.get("session_id") or ""
            found = sessions.get(key) if isinstance(sessions.get(key), dict) else None
            chat_id = str(
                (found or {}).get("id")
                or (key if not sessions and LINK_RE.fullmatch(str(key)) else "")
            )
            item = dict(raw)
            item["process"] = {"pid": proc["pid"], "kind": proc.get("process", "")}
            item["chat"] = {
                "id": chat_id,
                "title": str((found or {}).get("title") or "")[:140],
                "link": _link(chat_id),
            }
            items.append(item)
    cards, card_problem = _cards(now, provider)
    items.extend(cards)
    for item in items:
        created = item.get("created") or now
        item["created_utc"] = _iso(created)
        item["age_s"] = max(0, int(now - float(created)))
    items.sort(key=lambda i: i["created_utc"])
    unreadable = {
        f"{p['pid']}:{name}": status
        for p in procs
        for name, status in (p.get("sources") or {}).items()
        if str(status).startswith("unreadable")
    }
    if card_problem:
        problems.append(card_problem)
    return {
        "generated_utc": _iso(now),
        "items": items,
        "reporting": [
            {"pid": p["pid"], "kind": p.get("process", ""), "updated_utc": _iso(p["updated"])}
            for p in procs
        ],
        # "Nothing is waiting" is only true when a process is reporting and every source it reads was readable.
        "complete": bool(procs) and not unreadable and not problems,
        "unreadable": unreadable,
        "problems": problems,
    }


def get(provider=None):
    return build(provider=provider)


def get_with_record(provider=None):
    """The list for the page: the live list plus the answers of the last day. The work feed reads `get`, which stays free of the record."""
    feed = build(provider=provider)
    feed["recent"], feed["record_problem"] = recent()
    return feed


# ---------------------------------------------------------------- the record of answers


def log_file(base=None):
    # Inside the plugin folder on purpose: the plugin's guard already keeps a chat's tools out of it.
    return (Path(base) if base else base_dir()) / "answered.jsonl"


def origin_of(peer):
    """Where an answer came from, in words for the record. An address that cannot be read is not called this computer."""
    try:
        addr = ipaddress.ip_address(str(peer).split("%")[0])
        loopback = (getattr(addr, "ipv4_mapped", None) or addr).is_loopback
    except ValueError:
        loopback = False
    if loopback:
        return "this computer"
    return f"another device ({_text(peer, 60)})" if peer else "unknown"


def _asked(item):
    if item["kind"] == "command":
        return item.get("command")  # already redacted by the plugin
    if item["kind"] == "card":
        return (item.get("card") or {}).get("title")
    return " / ".join(
        str(q.get("question") or "") for q in item.get("questions") or [] if isinstance(q, dict)
    )


def _chosen(item, body):
    choice = body.get("choice")
    if choice == "once":
        return "approve once"
    if choice in ("deny", "approve", "decline"):
        return choice
    if isinstance(body.get("answers"), dict):
        return ", ".join(str(v) for v in body["answers"].values())
    card = (item or {}).get("card") or {}
    if isinstance(body.get("picks"), list):
        options = card.get("options") or []
        return ", ".join(
            str(options[i].get("title") or "")
            for i in body["picks"]
            if isinstance(i, int) and 0 <= i < len(options) and isinstance(options[i], dict)
        )
    if isinstance(body.get("ticked"), list):
        return f"ticked {len(body['ticked'])} of {len(card.get('items') or [])}"
    return "form sent" if isinstance(body.get("values"), dict) else ""


def _entry(item, item_id, body, res, now, via):
    # A request that was not found, that is never answered here, or that changed after the person looked, gets no words stored: the
    # words would be of something the person did not see.
    taken = (
        item is not None
        and item.get("kind") not in ("secret", "prompt")
        and res["status"] != "changed"
    )
    try:
        what = _text(_asked(item), 300) if taken else ""
        choice = _text(_chosen(item, body), 300) if taken else ""
    except (KeyError, TypeError, IndexError, AttributeError):
        what, choice = "", ""  # an item this page cannot read in full is recorded without its text
    return {
        "at": now,
        "id": item_id,
        "kind": item.get("kind", "") if item else "",
        "what": what,
        "choice": choice,
        "chat": _text((item.get("chat") or {}).get("title", ""), 140) if item else "",
        "status": res["status"],
        "via": _text(via, 80),
    }


def record(entry, base=None):
    """Append one answer to the record, keeping the last LOG_KEEP. Raises OSError when it cannot be written."""
    path = log_file(base)
    with _log_lock:
        _ensure(path.parent)
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            lines = []
        lines = lines[-(LOG_KEEP - 1) :] + [
            json.dumps(entry, ensure_ascii=True, separators=(",", ":"))
        ]
        _write_private_bytes(path, ("\n".join(lines) + "\n").encode("ascii", "replace"))


def recent(now=None, base=None):
    """(rows, problem): the newest answers of the last day. problem is "" when the record read cleanly."""
    now = time.time() if now is None else now
    try:
        lines = log_file(base).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return [], ""
    except OSError as exc:
        return [], f"cannot read the record of answers: {type(exc).__name__}"
    rows, bad = [], 0
    for line in reversed(lines):
        try:
            row = json.loads(line)
            at = float(row["at"])
        except (ValueError, KeyError, TypeError):
            bad += 1
            continue
        if now - at <= RECENT_WINDOW_S and len(rows) < RECENT_MAX:
            rows.append(dict(row, at_utc=_iso(at)))
    return rows, f"{bad} line(s) of the record of answers cannot be read" if bad else ""


# ---------------------------------------------------------------- answering


def _clean_body(body):
    if not isinstance(body, dict):
        raise ApprovalError("an object is required")
    item_id, digest = body.get("id"), body.get("digest")
    if not isinstance(item_id, str) or not ID_RE.match(item_id):
        raise ApprovalError("id is required")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{24}", digest):
        raise ApprovalError("digest is required")
    return item_id, digest


def _doc(item, body, now):
    doc = {"id": item["id"], "digest": item["digest"], "issued": now, "expires": now + ANSWER_TTL_S}
    if item["kind"] == "command":
        choice = body.get("choice")
        if choice not in ("once", "deny"):
            raise ApprovalError("a command is approved once or denied, nothing wider")
        doc["choice"] = choice
    else:
        answers = body.get("answers")
        if not isinstance(answers, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in answers.items()
        ):
            raise ApprovalError("answers must map each question to text")
        doc["answers"] = {k: v[:MAX_TEXT] for k, v in answers.items()}
    return doc


def _wait_result(dirs, stem, issued, timeout):
    path = dirs["results"] / f"{stem}.json"
    end = time.time() + timeout
    while time.time() < end:
        try:
            res = json.loads(path.read_text(encoding="utf-8"))
            if float(res.get("at", 0)) >= issued - 1:
                return res
        except (OSError, ValueError, TypeError):
            pass  # not written yet, or half written: look again until the time is up
        time.sleep(0.15)
    return None


def answer(
    body, provider=None, now=None, base=None, alive=_pid_alive, timeout=WAIT_RESULT_S, via=""
):
    """Apply one answer and record it. Returns {status, detail}. status: applied, handed_off (a card answer, sent by the desktop
    app), gone, changed, refused, failed. The live list is read again first, so an answer never acts on a stale view.
    via says where the answer came from, for the record."""
    item_id, digest = _clean_body(body)
    now = time.time() if now is None else now
    with _answering_lock:
        if item_id in _answering:
            return {"status": "refused", "detail": "that answer is already being applied"}
        _answering.add(item_id)
    try:
        item, res = _apply(item_id, digest, body, now, base, provider, alive, timeout)
    finally:
        with _answering_lock:
            _answering.discard(item_id)
    try:
        record(_entry(item, item_id, body, res, now, via), base)
    except OSError as exc:
        note = f"This answer could not be written to the record ({type(exc).__name__})."
        res = dict(res, detail=f"{res['detail']} {note}".strip())
    return res


def _apply(item_id, digest, body, now, base, provider, alive, timeout):
    """(the waiting item or None, the result)."""
    live = build(now, base, provider, alive)
    item = next((i for i in live["items"] if i["id"] == item_id), None)
    if item is None:
        return None, {"status": "gone", "detail": "that request is not waiting any more"}
    if item["digest"] != digest:
        return item, {
            "status": "changed",
            "detail": "what is waiting is not what you saw, reload and look again",
        }
    if item["kind"] in ("secret", "prompt") or not item.get("answerable"):
        return item, {
            "status": "refused",
            "detail": item.get("reason") or "this one is answered in the chat",
        }
    if item["kind"] != "card":
        return item, _answer_plugin(item, body, now, base, timeout)
    sent = _handed_off.get(item["id"])
    if sent and now - sent < HANDED_OFF_S:
        return item, {
            "status": "refused",
            "detail": "that answer was already handed to the chat, give it a minute",
        }
    res = _answer_card(item, body, provider)
    if res["status"] == "handed_off":
        _handed_off[item["id"]] = now
        for key in [k for k, t in _handed_off.items() if now - t > HANDED_OFF_S]:
            del _handed_off[key]
    return item, res


def _answer_card(item, body, provider):
    deliver = op.method(provider, "deliver")
    if deliver is None:
        return {"status": "failed", "detail": "no way to reach the chat from here"}
    import chat_approval_cards as cards

    try:
        text = cards.card_text(item["card"], body)
    except ValueError as exc:
        raise ApprovalError(str(exc)) from None
    opened = op.method(provider, "chat_open")
    try:
        if opened is not None and not opened(item["session_id"]):
            raise ValueError("that chat is not open any more, answer it in the app or in the chat")
        deliver(item["session_id"], text, item["card"]["title"] or "Card answer")
    except (ValueError, KeyError) as exc:
        return {"status": "failed", "detail": str(exc)[:200] or "the chat is not open any more"}
    except (OSError, RuntimeError) as exc:
        return {"status": "failed", "detail": str(exc)[:200]}
    # The ops center cannot see the chat take it, the desktop app sends it. So this is not "applied".
    return {
        "status": "handed_off",
        "detail": "Handed to the desktop app, which sends it into the chat. If that chat is busy it waits in its draft.",
    }


def _answer_plugin(item, body, now, base, timeout):
    root = Path(base) if base else base_dir()
    dirs = {name: _ensure(_ensure(root) / name) for name in ("pending", "answers", "results")}
    doc = _doc(item, body, now)
    stem = _stem(item["id"])
    result_file = dirs["results"] / f"{stem}.json"
    with contextlib.suppress(OSError):  # no earlier result to clear
        result_file.unlink()
    answer_file = dirs["answers"] / f"{stem}.json"
    _write_private(answer_file, doc)
    res = _wait_result(dirs, stem, now, timeout)
    if res is None:
        # Nobody applied it. Withdraw the file if it is still unclaimed so it cannot be applied later.
        withdrawn = answer_file.with_name(f"{stem}.withdrawn")
        try:
            os.rename(answer_file, withdrawn)
            withdrawn.unlink()
        except OSError:
            res = _wait_result(
                dirs, stem, now, 3.0
            )  # claimed in the same moment, so its result is coming
        if res is None:
            return {
                "status": "failed",
                "detail": "the Hermes process did not pick the answer up, nothing was applied",
            }
    return {
        "status": str(res.get("status") or "failed"),
        "detail": str(res.get("detail") or "")[:300],
    }


# ---------------------------------------------------------------- the needs-me feed


def now_items(feed=None, provider=None):
    """Items for the now feed: one row per waiting request. A feed that cannot be complete says so in the caller."""
    feed = get(provider) if feed is None else feed
    rows = []
    for it in feed["items"]:
        if it["kind"] == "command":
            title = "Approve a command: " + _text(it.get("command"), 90)
            what = _text(it.get("description") or "A command is waiting for approval.", 160)
            nxt = "Approve it once or deny it, here or in the chat."
        elif it["kind"] == "question":
            first = (it.get("questions") or [{}])[0]
            title = "Answer a question: " + _text(first.get("question"), 90)
            what = "A chat is waiting on my answer."
            nxt = "Answer here or in the chat."
        elif it["kind"] == "card":
            title = "Answer a card: " + _text(it["card"].get("title"), 90)
            what = "An app card is waiting on my answer."
            nxt = "Answer here or in the app."
        else:
            title = "A chat needs a password, secret or code"
            what = "It cannot be answered outside the chat."
            nxt = "Open the chat and type it there."
        chat = it.get("chat") or {}
        rows.append(
            {
                "id": "approval-" + _stem(it["id"]),
                "title": title,
                "what": what + (f" Chat: {chat['title']}." if chat.get("title") else ""),
                "next": nxt,
                "since": it["created_utc"],
                "links": [{"label": "Open the chat", "url": chat["link"]}]
                if chat.get("link")
                else [],
            }
        )
    return rows


def unreadable_reasons(feed):
    """Why a list cannot be called complete, as short strings, for a stuck row."""
    return list(feed.get("problems") or []) + [
        "{}: {}".format(*kv) for kv in (feed.get("unreadable") or {}).items()
    ]


# ---------------------------------------------------------------- the routes


def register(r, provider=None):
    def allowed(q, action):
        if op.method(provider, "authorize"):
            op.actor_of(q.headers, provider, action)

    def read(q):
        allowed(q, "chatapprovals.read")
        return get_with_record(provider)

    def write(q):
        allowed(q, "chatapprovals.answer")
        if "application/json" not in str(op.header(q.headers, "Content-Type")).lower():
            raise ApprovalError("json only", 415)
        return answer(q.payload(), provider, via=origin_of(q.peer))

    r.add("GET", "/api/chat-approvals", read, name="chat_approvals.get")
    r.add("POST", "/api/chat-approvals/answer", write, name="chat_approvals.answer")
