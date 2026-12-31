"""
now_feed.py
Purpose: The data behind the Live tab of the Action Center: one list of every moving piece, whatever lane it belongs to. A lane is a source that
         already answers "what is in flight" (a consumer's pull requests, its pipelines, the failing jobs, the platform problem list). Each
         lane is read on its own and every item comes out in the same shape, so the tab draws one list with one state control and one lane
         filter. The core owns the item shape, the five states, the limits, the cache, the counts and the route. A consumer owns its lanes.
         Nothing here writes anything: it only reads and reshapes.
Date:    2026-12-16
Notes:   Opt in: with no provider (`OPSCENTER_NOW_PROVIDER` unset) there is no route, nothing is imported and the tab draws what it drew before.
         The core ships two lanes of its own, for data it already reads: `alerts` (a failing scheduled job is stuck, a report that asks
         for an acknowledgement needs me) and `platform` (each line of the problem list that needs me is stuck). `OPSCENTER_NOW_LANES`
         is a comma list of the core lanes to keep, `none` keeps none, unset keeps both. A third lane, `approvals` (a command or a question a chat
         waits on me for is needs me, a list that cannot be read in full is one stuck row), exists only while OPSCENTER_CHAT_APPROVALS is on. A lane whose source cannot be read contributes no
         rows and is named in `errors`, never shown as quiet, because "nothing is moving" and "I could not tell" are different answers.

Provider (`path/to/file.py:ClassName`), every method optional:
         lanes() -> [{key, label}]                      the lanes the provider owns (key: lowercase letters, digits, - and _, up to 40)
         lane_items(key, now) -> [<item>]               the items of one lane, any order, `now` is epoch seconds
         authorize(headers, "now.read", None) -> actor | falsy      the null default refuses everything
Item:    {id, state, title, what?, next?, since?, links?, app?, repo?}
         state: needs_you | running | waiting | stuck | finished. An item with another state is dropped and counted in `errors`, never guessed.
         since: epoch seconds or an ISO string with an offset. links: [{label, url}] with an http or https url only. app: a path inside this
         app (starts with one slash). A malformed item is dropped, a malformed part of an item is left out.
Summary: {fetched_utc, states, lanes, counts, lane_counts, badge, items (at most 300, needs me first then newest), truncated, errors}
Route:   GET /api/now
API:     build(provider, now=None, lane_filter=None)  get(provider)  badge(feed)  register(registry, provider)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import threading

import optional_provider as op
import swr

STATES = ("needs_you", "running", "waiting", "stuck", "finished")
STATE_LABELS = {
    "needs_you": "Needs me",
    "running": "Running",
    "waiting": "Waiting",
    "stuck": "Stuck",
    "finished": "Just finished",
}
MAX_ITEMS = 300
MAX_LANES = 30
MAX_LINKS = 6
MAX_TEXT = 200
TIMEOUT_SECONDS = 8
CACHE_SECONDS = 10
FINISHED_HOURS = 24
LANE_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
CORE_LANES = (("alerts", "Scheduled jobs"), ("platform", "Platform health"))
APPROVALS_LANE = ("approvals", "Approvals and questions")
CACHE_KEY = "now:feed"


def _clip(value, limit=MAX_TEXT):
    return " ".join(str(value).split())[:limit] if value is not None else ""


def _when(value):
    """An epoch number or an ISO string with an offset, as epoch seconds. Anything else is None, never a guess."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str) and value.strip():
        try:
            parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed.timestamp() if parsed.tzinfo is not None else None
    return None


def _iso(epoch):
    return (
        dt.datetime.fromtimestamp(epoch, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if epoch
        else None
    )


def _url(value):
    text = _clip(value, 400)
    return text if text.startswith(("https://", "http://")) else None


def _app(value):
    text = _clip(value, 200)
    return text if text.startswith("/") and not text.startswith("//") and "\\" not in text else None


def _links(raw):
    out = []
    for link in raw if isinstance(raw, list) else []:
        if not isinstance(link, dict):
            continue
        url = _url(link.get("url"))
        if url:
            out.append({"label": _clip(link.get("label"), 60) or "Open", "url": url})
    return out[:MAX_LINKS]


def item(raw, lane):
    """One row as a client draws it, or None for a row that is not an object, has no id or no title, or has a state the core does not know."""
    if not isinstance(raw, dict) or raw.get("id") in (None, ""):
        return None
    state = _clip(raw.get("state"), 20).lower()
    title = _clip(raw.get("title"), 140)
    if state not in STATES or not title:
        return None
    return {
        "id": _clip(raw.get("id"), 120),
        "lane": lane,
        "state": state,
        "title": title,
        "what": _clip(raw.get("what"), 240) or None,
        "next": _clip(raw.get("next"), 240) or None,
        "since": _iso(_when(raw.get("since"))),
        "links": _links(raw.get("links")),
        "app": _app(raw.get("app")),
        "repo": _clip(raw.get("repo"), 80) or None,
    }


def _bounded(fn, *args):
    """Call fn under a limit. Returns (value, None) or (None, reason). A slow or raising source is a reason, never a hang."""
    box = {}

    def run():
        try:
            box["value"] = fn(*args)
        except Exception as exc:  # noqa: BLE001 - one dead lane must not blank the tab
            box["error"] = type(exc).__name__

    t = threading.Thread(target=run, daemon=True, name="now-lane")
    t.start()
    t.join(TIMEOUT_SECONDS)
    if t.is_alive():
        return None, "did not answer in time"
    if "error" in box:
        return None, f"failed: {box['error']}"
    return box["value"], None


# ---- the core lanes ------------------------------------------------------------------------------------


def alert_items(alerts):
    """A failing job (open) is stuck, a report that asks for an acknowledgement and has none needs me. A plain report is not work."""
    out = []
    for a in (alerts or {}).get("alerts") or []:
        if not isinstance(a, dict):
            continue
        if a.get("open"):
            state, nxt = "stuck", "Open Alerts and fix the job. It clears on the next green run."
        elif a.get("needs_ack") and not a.get("acked"):
            state, nxt = "needs_you", "Open Alerts, read the report and acknowledge it."
        else:
            continue
        lines = str(a.get("body") or "").strip().splitlines()
        out.append(
            {
                "id": f"alert:{a.get('id')}",
                "state": state,
                "title": a.get("name"),
                "what": lines[0] if lines else "A scheduled job reported a problem.",
                "next": nxt,
                "since": a.get("since") or a.get("at"),
                "app": "/action/alerts",
            }
        )
    return out


def platform_items(problems):
    """One stuck item per problem that needs me, from the same list the rail badge reads, so the tab and the badge cannot disagree."""
    out = []
    for p in (problems or {}).get("items") or []:
        if not isinstance(p, dict) or p.get("tone") != "needs_me":
            continue
        hub, section, name = p.get("hub"), p.get("section"), p.get("item")
        app = f"/{hub}/{section}/{name}" if hub and section and name else None
        details = [str(d) for d in p.get("details") or []]
        out.append(
            {
                "id": f"platform:{p.get('id') or hashlib.sha1(str(p.get('headline')).encode()).hexdigest()[:10]}",
                "state": "stuck",
                "title": p.get("label") or p.get("headline"),
                "what": " ".join(details[:2]) or p.get("headline"),
                "next": "Open the item, read what failed and fix the cause.",
                "app": app,
                "links": [{"label": "Source", "url": p.get("url")}] if p.get("url") else [],
            }
        )
    return out


def _core_alerts():
    import alerts

    return alert_items(alerts.get())


def _core_platform():
    import problems

    return platform_items(problems.collect())


_CORE_READERS = {"alerts": _core_alerts, "platform": _core_platform}


def _approvals_on():
    return os.environ.get("OPSCENTER_CHAT_APPROVALS", "").strip().lower() not in (
        "",
        "0",
        "false",
        "off",
        "no",
    )


def approval_items(feed):
    """One needs_you row per command approval or question waiting on me, from the chat approvals list. A list that could not be read in
    full is one stuck row too, so a quiet lane is never mistaken for an empty one."""
    import chat_approvals as ca

    out = [
        {
            "id": r["id"],
            "state": "needs_you",
            "title": r["title"],
            "what": r["what"],
            "next": r["next"],
            "since": r["since"],
            "links": r["links"],
            "app": "/",
        }
        for r in ca.now_items(feed)
    ]
    why = ca.unreadable_reasons(feed)
    if why:
        out.append(
            {
                "id": "approvals:unreadable",
                "state": "stuck",
                "title": "The approvals list cannot be read in full",
                "what": ". ".join(why),
                "next": "Open the Action Center. Answer in the chat until it reads again.",
                "app": "/",
            }
        )
    return out


def _core_approvals():
    import chat_approvals as ca

    return approval_items(ca.get(op.load(ca.PROVIDER_ENV)))


_CORE_READERS["approvals"] = _core_approvals


def core_lanes():
    """The core lanes this consumer keeps: all of them unless OPSCENTER_NOW_LANES names some, or says `none`. The approvals lane is
    added only when chat approvals are on, so a consumer that did not turn them on reads exactly the lanes it read before."""
    raw = os.environ.get("OPSCENTER_NOW_LANES", "").strip().lower()
    wanted = {x.strip() for x in raw.split(",") if x.strip()}
    lanes = [(k, label) for k, label in CORE_LANES if not raw or k in wanted]
    if _approvals_on() and (not raw or "approvals" in wanted):
        lanes.insert(0, APPROVALS_LANE)
    return lanes


# ---- assembly ------------------------------------------------------------------------------------------


def _provider_lanes(provider, taken, errors):
    fn = op.method(provider, "lanes")
    if fn is None:
        return []
    value, why = _bounded(fn)
    if why:
        errors.append({"source": "lanes", "error": why})
        return []
    out = []
    for lane in value if isinstance(value, list) else []:
        key = lane.get("key") if isinstance(lane, dict) else None
        if not isinstance(key, str) or not LANE_KEY.match(key):
            errors.append({"source": "lanes", "error": "a lane with no usable key was left out"})
        elif key in taken:
            errors.append(
                {
                    "source": key,
                    "error": "the lane key is already taken, the provider lane was left out",
                }
            )
        elif len(taken) < MAX_LANES:
            taken.add(key)
            out.append((key, _clip(lane.get("label"), 60) or key))
    return out


def _fresh(items, now):
    """A finished item leaves the list a day after it ended, the rule of the tab ('it leaves this list by itself')."""
    out = []
    for i in items:
        since = _when(i["since"])
        if (
            i["state"] == "finished"
            and since is not None
            and (now - since) / 3600.0 > FINISHED_HOURS
        ):
            continue
        out.append(i)
    return out


def build(provider, now=None):
    now = now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp()
    errors = []
    lanes = list(core_lanes())
    taken = {k for k, _ in lanes}
    lanes += _provider_lanes(provider, taken, errors)
    items, seen = [], set()
    for key, _label in lanes:
        if key in _CORE_READERS:
            rows, why = _bounded(_CORE_READERS[key])
        else:
            fn = op.method(provider, "lane_items")
            rows, why = (
                _bounded(fn, key, now) if fn else (None, "the provider has no lane_items method")
            )
        if why:
            errors.append({"source": key, "error": why})
            continue
        dropped = 0
        for raw in rows if isinstance(rows, list) else []:
            row = item(raw, key)
            if row is None:
                dropped += 1
            elif (key, row["id"]) not in seen:
                seen.add((key, row["id"]))
                items.append(row)
        if dropped:
            errors.append(
                {
                    "source": key,
                    "error": f"{dropped} item(s) were left out (no id or title, or an unknown state)",
                }
            )
    items = _fresh(items, now)
    order = {s: n for n, s in enumerate(STATES)}
    items.sort(key=lambda i: i["since"] or "", reverse=True)
    items.sort(key=lambda i: order[i["state"]])
    counts = {s: sum(1 for i in items if i["state"] == s) for s in STATES}
    lane_counts = {
        k: {s: sum(1 for i in items if i["lane"] == k and i["state"] == s) for s in STATES}
        for k, _ in lanes
    }
    return {
        "fetched_utc": _iso(now),
        "states": [{"key": s, "label": STATE_LABELS[s]} for s in STATES],
        "lanes": [{"key": k, "label": label} for k, label in lanes],
        "counts": counts,
        "lane_counts": lane_counts,
        "badge": {
            "needs_you": counts["needs_you"],
            "stuck": counts["stuck"],
            "running": counts["running"],
        },
        "items": items[:MAX_ITEMS],
        "truncated": max(0, len(items) - MAX_ITEMS),
        "errors": errors,
    }


def get(provider):
    """The cached read the route and the badge share. Every lane is read at most once per CACHE_SECONDS."""
    return swr.cached(CACHE_KEY, CACHE_SECONDS, lambda: build(provider))


def badge(feed):
    """The tab count: what needs me plus what is stuck. Running and waiting work needs nothing from me."""
    b = feed["badge"]
    return b["needs_you"] + b["stuck"]


def register(r, provider):
    def route(q):
        op.actor_of(q.headers, provider, "now.read")
        return get(provider)

    r.add("GET", "/api/now", route, name="now_feed.get")
