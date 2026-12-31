"""
chat_approval_cards.py
Purpose: The optional app card part of the chat approvals list. A consumer with a phone or desktop app that shows cards (review,
         choice, checklist, form) can have the cards that ask listed beside the command approvals and questions, and answer them
         from the same list. This file only shapes a card and builds the message that answers it. It reads nothing and sends
         nothing: the provider (chat_approvals.py) finds the cards and delivers the answer.
         It is imported only when a provider supplies cards, so a consumer without an app never loads it.
Date:    2026-12-31
API:     card_item(raw, answerable) -> list item       raw is {session_id, message_id, index, card, created, title}
         card_text(card, body) -> str                  the chat message for one answered card, raises ValueError on a bad answer
         card_digest(session_id, message_id, index, card) -> 24 hex characters
"""

from __future__ import annotations

import hashlib
import json
import re

MAX_TEXT = 2000
CARD_ASKS = ("review", "choice", "checklist", "form")
LINK_RE = re.compile(r"[A-Za-z0-9._-]{1,200}")
NOTE = "(answered in the ops center)"


def _text(value, n=MAX_TEXT):
    return " ".join(str(value if value is not None else "").split())[:n]


def card_digest(session_id, message_id, index, card):
    h = hashlib.sha256(
        json.dumps([session_id, message_id, index, card], sort_keys=True, default=str).encode(
            "ascii", "replace"
        )
    )
    return h.hexdigest()[:24]


def _shape(card):
    kind = str(card.get("type")).lower()
    if kind not in CARD_ASKS:
        raise ValueError("not a card that asks")
    shape: dict = {
        "type": kind,
        "title": _text(card.get("title"), 300),
        "subtitle": _text(card.get("subtitle"), 300),
    }
    if kind == "review":
        shape["action"] = _text(card.get("action") or "Approve", 60)
        shape["fields"] = [
            {"label": _text(f.get("label"), 120), "value": _text(f.get("value"), 1200)}
            for f in (card.get("fields") or [])[:12]
            if isinstance(f, dict)
        ]
    elif kind == "choice":
        shape["options"] = [
            {"title": _text(o.get("title"), 200), "detail": _text(o.get("detail"), 400)}
            for o in (card.get("options") or [])[:12]
            if isinstance(o, dict)
        ]
        shape["multiple"] = bool(card.get("multiple"))
    elif kind == "checklist":
        shape["verb"] = _text(card.get("verb") or "done", 30)
        shape["items"] = [
            {
                "text": _text(i.get("text"), 300),
                "section": _text(i.get("section"), 80),
                "done": bool(i.get("done")),
            }
            for i in (card.get("items") or [])[:40]
            if isinstance(i, dict)
        ]
    else:
        shape["fields"] = [
            {
                "label": _text(f.get("label"), 120),
                "kind": f.get("kind")
                if f.get("kind") in ("text", "long", "number", "date", "time", "toggle", "choice")
                else "text",
                "options": [_text(o, 120) for o in (f.get("options") or [])[:20]],
                "value": _text(f.get("value"), 400),
                "required": bool(f.get("required")),
            }
            for f in (card.get("fields") or [])[:20]
            if isinstance(f, dict)
        ]
    return shape


def card_item(raw, answerable=True):
    """One list item for one card that asks. Raises when the provider's card is not shaped as documented."""
    session_id, msg_id, index = str(raw["session_id"]), raw["message_id"], int(raw["index"])
    shape = _shape(raw["card"])
    return {
        "id": f"card:{session_id}:{msg_id}:{index}",
        "kind": "card",
        "source": "app card",
        "session_id": session_id,
        "chat": {
            "id": session_id,
            "title": str(raw.get("title") or "")[:140],
            "link": f"hermes://open/{session_id}" if LINK_RE.fullmatch(session_id) else "",
        },
        "answerable": bool(answerable),
        "reason": "" if answerable else "this card is answered in the app or in the chat",
        "created": float(raw["created"]),
        "digest": card_digest(session_id, msg_id, index, shape),
        "card": shape,
    }


def _int_list(value, message):
    if not isinstance(value, list) or not all(
        isinstance(i, int) and not isinstance(i, bool) for i in value
    ):
        raise ValueError(message)
    return value


def card_text(card, body):
    """The message that goes into the chat for one answered card, built from the card's own words."""
    kind = card["type"]
    title = card["title"] or "the card"
    if kind == "review":
        verdict = body.get("choice")
        if verdict == "approve":
            return f"Approved: {title}. Go ahead with it as shown. {NOTE}"
        if verdict == "decline":
            return f"Declined: {title}. Do none of it. {NOTE}"
        raise ValueError("choose approve or decline")
    if kind == "choice":
        picks = _int_list(body.get("picks"), "pick an option")
        if not picks:
            raise ValueError("pick an option")
        if any(not 0 <= i < len(card["options"]) for i in picks) or len(set(picks)) != len(picks):
            raise ValueError("that option is not on the card")
        if len(picks) > 1 and not card.get("multiple"):
            raise ValueError("this card takes one option")
        names = " and ".join(card["options"][i]["title"] for i in picks)
        return f'My answer to "{title}": {names}. {NOTE}'
    if kind == "checklist":
        ticked = _int_list(body.get("ticked"), "send the ticked items")
        if any(not 0 <= i < len(card["items"]) for i in ticked):
            raise ValueError("that item is not on the card")
        done = [it["text"] for n, it in enumerate(card["items"]) if n in ticked]
        left = [it["text"] for n, it in enumerate(card["items"]) if n not in ticked]
        lines = [
            f'My answer to "{title}":',
            f"{card['verb'].capitalize()}: " + (", ".join(done) if done else "nothing"),
        ]
        if left:
            lines.append("Not yet: " + ", ".join(left))
        return "\n".join(lines + [NOTE])
    values = body.get("values")
    if not isinstance(values, dict):
        raise ValueError("send the form values")
    lines = [f'My answer to "{title}":']
    for n, field in enumerate(card["fields"]):
        raw = values.get(str(n))
        if field["kind"] == "toggle":
            text = "yes" if raw is True else "no"
        else:
            text = _text(raw if raw is not None else "", MAX_TEXT)
        if not text and field["required"]:
            raise ValueError(f"{field['label'] or 'a field'} is required")
        if field["kind"] == "choice" and text and field["options"] and text not in field["options"]:
            raise ValueError(f"{field['label']}: pick one of the choices")
        if field["kind"] == "number" and text:
            try:
                float(text)
            except ValueError:
                raise ValueError(f"{field['label']} must be a number") from None
        lines.append(f"{field['label'] or 'Field ' + str(n + 1)}: {text or '(blank)'}")
    return "\n".join(lines + [NOTE])
