"""
extensions.py
Purpose: The extension manifest (a provider slot, read only): pages a consumer adds to the rail without a change to the core. The consumer
         declares each page as data and the core draws it, so a consumer page is never code in the shell. A page is either a list of rows the
         consumer serves, or a link to a tool the consumer runs. The core owns the shape, the limits, the safe id rule and the two routes
         (issue 308, item 22).
Date:    2026-11-19
Notes:   Opt in: with no provider (`OPSCENTER_EXTENSIONS_PROVIDER` unset) there are no routes and the rail shows nothing extra. Never
         cached, because a page that was removed must leave the rail at once. A source that fails or is slow is reported as an error with no
         pages and never as an empty manifest. A page cannot take a path the core already serves, cannot name a rail group the core does not
         have, and carries no markup: text is plain text and a link is shown only when it is http or https.

Provider (`path/to/file.py:ClassName`):
         extensions(now) -> [<page>]                      the pages as the consumer declares them
         extension_rows(page_id, now) -> [<row>]          the rows of a `list` page, asked only for a page the manifest named
         extension_action(page_id, row_id, action_id) -> {ok, detail?}   one action a row declared; optional, a missing method is a 501
         authorize(headers, action, key) -> actor | falsy actions extensions.read and extensions.act, the null default refuses everything
Page:    {id, title, group, kind, url?, lede?, count?, icon?}
         icon    one name from ICONS (the rail icon of the page); an unknown or missing name is none and the app draws the link icon
         count   a whole number 0 to 999: the badge the rail shows beside the page (zero draws none); anything else is dropped
         id      lower case letters, digits and hyphens, 2 to 40 characters, and not a name the core already uses
         group   Operate | People | Knowledge | Platform, anything else becomes Platform
         kind    list | link. An unknown kind drops the page, because the core cannot draw it
         url     required for a link page, http or https only
Row:     {id, title, detail?, state?, url?, doc?, at?, actions?, fields?, links?}
         links    up to 20 {label, url or doc} (earlier dated versions of a document, for example): each is checked like the row's own link and shown in
                  the drawer. An entry that is not allowed is dropped and counted in links_missing. A row that declares none has neither key
         doc      a path to a local document, relative to a folder in OPSCENTER_DOCUMENT_ROOTS or absolute inside one: the row links to it when the file is
                  there and allowed (documents.py), else the row carries doc = "missing". `url` wins when both are given
         actions  up to four {id, label, confirm?}: the buttons of the row, each needs a confirmation and the extensions.act authorisation
         fields   up to twelve {label, value}: the detail drawer, plain text          state is plain text drawn as a pill, url is http or https only
Routes:  POST /api/extensions/<id>/action {row, action, confirm: true} -> {ok, detail?}   404 for an action the row does not declare
         GET /api/extensions                              {fetched_utc, pages (at most 12), truncated, error}
         GET /api/extensions/<id>?offset=&limit=          {fetched_utc, page, rows (a window of at most 200), total (at most 5000), offset, truncated, error}, 404 for a page the
                                                          manifest does not name, 502 when the source failed
API:     summarize(pages, now=None)  read(provider, now=None)  read_rows(provider, page_id, now=None, offset=0, limit=200)  register(registry, provider)
         FileProvider(path)                               the data-only form: a JSON file `{pages: [...], rows: {<page id>: [...]}}`, read on every request
"""

from __future__ import annotations

import datetime as dt
import re
import threading
from pathlib import Path

import optional_provider as op

MAX_PAGES = 12
MAX_ROWS = 200
MAX_TOTAL = 5000
MAX_TEXT = 200
TIMEOUT_SECONDS = 8
GROUPS = ("Operate", "People", "Knowledge", "Platform")
KINDS = ("list", "link")
# The rail icons a page may name (issue 404, item 2h). The app maps each name to its own inline icon, so a manifest never carries markup.
ICONS = (
    "link", "zap", "kanban", "pull-request", "wrench", "message", "chart", "book", "server", "package", "file", "user", "palette",
)  # fmt: skip
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,38}[a-z0-9]$")
# Every first path segment the core app already serves. A consumer page under one of these would shadow a core page, so it is refused.
RESERVED_IDS = frozenset(
    {
        # Every first path segment the app serves today. extensions_test.py reads App.tsx and fails if one is missing here.
        "action", "backlog", "builds", "core", "debt", "drafts", "history", "infra", "jira", "knowledge", "links", "operations",
        "people", "planning", "plans", "platform", "reviews", "search", "team", "work",
        # The page prefix of this feature, and the paths the server and the static files use.
        "extensions", "api", "assets", "static", "login", "infrastructure",
    }
)  # fmt: skip


def _clip(value, limit=MAX_TEXT):
    text = " ".join(str(value).split()) if value is not None else ""
    return text[:limit]


def _safe_url(value):
    text = _clip(value, 400)
    return text if text.startswith(("https://", "http://")) else None


def _document_link(path):
    """The address that serves a local document, or None: the setting is off, the file is not there or it is outside every root."""
    try:
        import documents
    except ImportError:
        return None
    return documents.link_for(_clip(path, 400))


def _now(now):
    return now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp()


def _stamp(now):
    return dt.datetime.fromtimestamp(_now(now), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _count(v):
    """The number the rail shows beside a page: a whole number from 0 to 999, else none. A bool, a float and a string are not counts."""
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 999 else None


def _icon(v):
    """The rail icon name a page declared, only when the core has it, else None."""
    name = _clip(v, 20).lower()
    return name if name in ICONS else None


def _page(raw):
    """One declared page as the client draws it, or None when the core cannot draw it safely."""
    if not isinstance(raw, dict):
        return None
    page_id = _clip(raw.get("id"), 60).lower()
    if not ID_PATTERN.match(page_id) or page_id in RESERVED_IDS:
        return None
    kind = _clip(raw.get("kind"), 20).lower()
    if kind not in KINDS:
        return None
    url = _safe_url(raw.get("url"))
    if kind == "link" and url is None:
        return None
    group = _clip(raw.get("group"), 20)
    group = next((g for g in GROUPS if g.lower() == group.lower()), "Platform")
    return {
        "id": page_id,
        "title": _clip(raw.get("title"), 60) or page_id,
        "group": group,
        "kind": kind,
        "url": url if kind == "link" else None,
        "lede": _clip(raw.get("lede")) or None,
        "count": _count(raw.get("count")),
        "icon": _icon(raw.get("icon")),
    }


def _row(raw):
    if not isinstance(raw, dict) or raw.get("id") in (None, ""):
        return None
    url, doc = _safe_url(raw.get("url")), None
    if url is None and raw.get("doc"):
        # A local document: the path is checked against the consumer's document roots and becomes a link only when it is inside one (12.106).
        url = _document_link(raw.get("doc"))
        doc = "ok" if url else "missing"
    row = {
        "id": _clip(raw.get("id"), 80),
        "title": _clip(raw.get("title")) or "Untitled",
        "detail": _clip(raw.get("detail"), 400) or None,
        "state": _clip(raw.get("state"), 30) or None,
        "url": url,
        "at": _clip(raw.get("at"), 40) or None,
        "actions": _actions(raw.get("actions")),
        "fields": _fields(raw.get("fields")),
    }
    if doc:  # only a row that names a document carries the key, so every other row keeps the shape it always had
        row["doc"] = doc
    if isinstance(raw.get("links"), list) and raw["links"]:
        links, dropped = _links(raw["links"])
        if links:
            row["links"] = links
        if dropped:
            row["links_missing"] = dropped
    return row


ACTION_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,28}[a-z0-9]$")
MAX_ACTIONS = 4
MAX_FIELDS = 12
MAX_LINKS = 20


def _actions(raw):
    """The buttons a row declares: at most four of {id, label, confirm?}. A bad one is dropped, and a repeated id is kept once. They are only a menu: the provider decides what each does."""
    out, seen = [], set()
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict) or not ACTION_ID.match(str(a.get("id", ""))) or a["id"] in seen:
            continue
        seen.add(a["id"])
        out.append(
            {
                "id": a["id"],
                "label": _clip(a.get("label"), 40) or a["id"],
                "confirm": _clip(a.get("confirm"), 200) or None,
            }
        )
    return out[:MAX_ACTIONS]


def _links(raw):
    """(links, dropped) for a row's `links`: {label, url} for each entry whose web address or document is allowed, and how many were not (a bad
    entry, a document outside the roots or not there, and every entry past the twentieth)."""
    out, dropped = [], 0
    entries = raw if isinstance(raw, list) else []
    for e in entries[:MAX_LINKS]:
        href = None
        if isinstance(e, dict) and e.get("label"):
            href = _safe_url(e.get("url")) or (
                _document_link(e.get("doc")) if e.get("doc") else None
            )
        if href:
            out.append({"label": _clip(e.get("label"), 60), "url": href})
        else:
            dropped += 1
    return out, dropped + max(len(entries) - MAX_LINKS, 0)


def _fields(raw):
    """The label and value pairs of the detail drawer, plain text, at most twelve."""
    out = []
    for f in raw if isinstance(raw, list) else []:
        if isinstance(f, dict) and f.get("label"):
            out.append({"label": _clip(f.get("label"), 40), "value": _clip(f.get("value"), 400)})
    return out[:MAX_FIELDS]


def summarize(pages, now=None):
    """The manifest a client draws: pages that cannot be drawn dropped, a repeated id kept once, capped, with how many were cut."""
    seen, rows = set(), []
    for raw in pages if isinstance(pages, list) else []:
        page = _page(raw)
        if page and page["id"] not in seen:
            seen.add(page["id"])
            rows.append(page)
    return {
        "fetched_utc": _stamp(now),
        "pages": rows[:MAX_PAGES],
        "truncated": max(0, len(rows) - MAX_PAGES),
        "error": None,
    }


def _ask(fn, *args):
    """Run provider code under a limit. Returns (value, error) and never raises, a provider is consumer code."""
    box = {}

    def run():
        try:
            box["value"] = fn(*args)
        except Exception as exc:  # noqa: BLE001 whatever a provider raises is a failed read and not a crash
            box["error"] = type(exc).__name__

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(TIMEOUT_SECONDS)
    if worker.is_alive():
        return None, f"the source did not answer within {TIMEOUT_SECONDS} s"
    if "error" in box:
        return None, f"the source failed ({box['error']})"
    return box.get("value"), None


class Refused(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def _failed(reason, now=None):
    out = summarize([], now)
    out["error"] = reason
    return out


def read(provider, now=None):
    """Ask the provider now. A missing method, an exception or a slow source is an error with no pages."""
    fn = op.method(provider, "extensions")
    if fn is None:
        return _failed("the provider has no extensions method", now)
    value, error = _ask(fn, _now(now))
    if error:
        return _failed(error, now)
    if not isinstance(value, list):
        return _failed("the source did not return a list", now)
    return summarize(value, now)


def read_rows(provider, page_id, now=None, offset=0, limit=MAX_ROWS):
    """The rows of one `list` page, one window of at most 200 (`offset`, `limit`) of at most 5000 the source may hold. The page must be one the manifest names, so an id typed into the address bar asks the provider nothing."""
    manifest = read(provider, now)
    out = {
        "fetched_utc": manifest["fetched_utc"],
        "page": None,
        "rows": [],
        "truncated": 0,
        "total": 0,
        "offset": 0,
        "error": manifest["error"],
    }
    if manifest["error"]:
        return out, 502
    page = next((p for p in manifest["pages"] if p["id"] == page_id), None)
    if page is None:
        out["error"] = "no such page"
        return out, 404
    out["page"] = page
    if page["kind"] != "list":
        return out, 200
    fn = op.method(provider, "extension_rows")
    if fn is None:
        out["error"] = "the provider has no extension_rows method"
        return out, 502
    value, error = _ask(fn, page_id, _now(now))
    if error:
        out["error"] = error
        return out, 502
    if not isinstance(value, list):
        out["error"] = "the source did not return a list"
        return out, 502
    rows = [r for r in (_row(x) for x in value[:MAX_TOTAL]) if r]
    offset = max(0, min(int(offset), len(rows)))
    window = rows[offset : offset + max(1, min(int(limit), MAX_ROWS))]
    out["rows"] = window
    out["total"] = len(rows)
    out["offset"] = offset
    out["truncated"] = max(0, len(rows) - offset - len(window))
    return out, 200


def register(r, provider):
    def manifest(q):
        op.actor_of(q.headers, provider, "extensions.read")
        return read(provider)

    def page(q):
        op.actor_of(q.headers, provider, "extensions.read")
        try:
            offset, limit = int(q.arg("offset") or 0), int(q.arg("limit") or MAX_ROWS)
        except ValueError:
            raise ValueError("offset and limit must be whole numbers") from None
        body, status = read_rows(provider, q.groups[0], offset=offset, limit=limit)
        return body if status == 200 else (status, body)

    def act(q):
        """One declared action on one row. It needs `confirm: true`, an action the row itself declares, and the provider's `extensions.act` authorisation."""
        op.actor_of(q.headers, provider, "extensions.act")
        body = q.payload()
        row_id, action_id = str(body.get("row", "")), str(body.get("action", ""))
        if body.get("confirm") is not True:
            raise ValueError("confirm must be true")
        if not row_id or not ACTION_ID.match(action_id):
            raise ValueError("row and action are required")
        fn = op.method(provider, "extension_action")
        if fn is None:
            raise Refused("the provider has no extension_action method", 501)
        page_id = q.groups[0]
        data, status = read_rows(provider, page_id, offset=0, limit=MAX_ROWS)
        if status != 200:
            raise Refused(data.get("error") or "no such page", status)
        # The row may sit past the first window, so look through every window before refusing it.
        found, off = None, 0
        while found is None:
            found = next((r for r in data["rows"] if r["id"] == row_id), None)
            off += len(data["rows"])
            if found or data["truncated"] <= 0:
                break
            data, status = read_rows(provider, page_id, offset=off, limit=MAX_ROWS)
        if not found or action_id not in {a["id"] for a in found["actions"]}:
            raise Refused("that row does not declare that action", 404)
        value, error = _ask(fn, page_id, row_id, action_id)
        if error:
            raise Refused(error, 502)
        ok = bool(value.get("ok")) if isinstance(value, dict) else bool(value)
        out = {"ok": ok}
        if isinstance(value, dict) and value.get("detail"):
            out["detail"] = _clip(value["detail"], 200)
        return out

    r.add("GET", "/api/extensions", manifest, name="extensions.get")
    r.add(
        "POST",
        re.compile(r"/api/extensions/([a-z0-9][a-z0-9-]{0,38}[a-z0-9])/action"),
        act,
        name="extensions.act",
    )
    # The id pattern is in the route, so an address that is not a safe id never reaches the handler or the provider.
    r.add(
        "GET",
        re.compile(r"/api/extensions/([a-z0-9][a-z0-9-]{0,38}[a-z0-9])"),
        page,
        name="extensions.page",
    )


_DECISIONS_LOCK = threading.Lock()


class FileProvider:
    """The data-only form of the provider slot (`OPSCENTER_EXTENSIONS_FILE=<path>`): a consumer declares its pages and rows in one JSON file and
    writes no code. The file is `{"pages": [<page>], "rows": {"<page id>": [<row>]}}` with the same page and row shapes as above, read on every
    request so an edit shows at once. A missing or malformed file is an error the page shows, never an empty manifest. The server answers on the
    loopback only, so reading is allowed to the one who can reach it."""

    def __init__(self, path):
        self.path = path

    def _data(self):
        import json

        d = json.loads(Path(self.path).read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("the manifest file must be a JSON object")
        return d

    def authorize(self, headers, action, key=None):
        return "file"

    def extensions(self, now):
        pages = self._data().get("pages")
        if not isinstance(pages, list):
            raise ValueError("pages must be a list")
        return pages

    def extension_rows(self, page_id, now):
        rows = (self._data().get("rows") or {}).get(page_id) or []
        if not isinstance(rows, list):
            raise ValueError("rows must be a list")
        decided = self._decisions().get(page_id) or {}
        out = []
        for row in rows:
            d = decided.get(str(row.get("id"))) if isinstance(row, dict) else None
            if isinstance(d, dict):
                fields = [f for f in (row.get("fields") or []) if isinstance(f, dict)][
                    : MAX_FIELDS - 1
                ]
                fields.append(
                    {"label": "Decision", "value": f"{d.get('label', '')} ({d.get('at', '')})"}
                )
                row = {**row, "state": d.get("state") or row.get("state"), "fields": fields}
            out.append(row)
        return out

    # ---- per row actions in the data-only form: a decision is recorded, nothing is run ----

    @property
    def decisions_path(self):
        return Path(str(self.path) + ".decisions.json")

    def _decisions(self):
        import json

        try:
            d = json.loads(self.decisions_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def extension_action(self, page_id, row_id, action_id):
        """Record the decision an action stands for (Accept, Reject, Defer): `{action, label, state, at}` per page and row in the file beside the
        manifest, replacing an earlier decision on the same row. The action may declare `state` (the pill the row shows afterwards, default its label).
        The manifest file itself is never written, and no command is run, so a data-only page can decide but cannot do."""
        import json
        import os

        rows = (self._data().get("rows") or {}).get(page_id) or []
        row = next((r for r in rows if isinstance(r, dict) and str(r.get("id")) == row_id), None)
        action = next(
            (
                a
                for a in (row or {}).get("actions") or []
                if isinstance(a, dict) and a.get("id") == action_id
            ),
            None,
        )
        if not action:
            return {"ok": False, "detail": "that row does not declare that action"}
        label = _clip(action.get("label"), 40) or action_id
        entry = {
            "action": action_id,
            "label": label,
            "state": _clip(action.get("state"), 30) or label,
            "at": _stamp(None),
        }
        with _DECISIONS_LOCK:
            data = self._decisions()
            data.setdefault(page_id, {})[row_id] = entry
            tmp = Path(str(self.decisions_path) + ".tmp")
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
            os.replace(tmp, self.decisions_path)
        return {"ok": True, "detail": f"recorded: {label}"}
