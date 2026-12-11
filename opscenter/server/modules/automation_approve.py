#!/usr/bin/env python3
"""
automation_approve.py
Purpose: The answer to POST /api/automation/approve, the route the Action Center card buttons call. A card raised by an
         automation (automation_actions.py, key prefix auto-) can carry buttons (`actions`, each a {kind, label, ...}) or one
         Approve step (`approve`, a {kind, ...}). This module finds the stored card, never trusts the client for what a button
         does, and runs the handler for the stored kind.
Rules:   The card comes from the store and the client only names it (key, and kind for a button). A closed card or a button the
         card no longer carries answers 409 and writes nothing. The two image build buttons (image_watch.act, which re-reads the
         live run before it acts) are built in. Every other kind goes to the consumer's provider, and a kind nobody handles
         answers 400 with no side effect. Nothing here runs on a timer: a handler runs only from a click.
Provider: OPSCENTER_AUTOMATION_PROVIDER = path/to/file.py:ClassName. One optional method:
            handle(kind, card, button, payload) -> (status, body) | None
          `card` is the stored item, `button` the stored button or approve block, `payload` the request body. Returning None means
          "not my kind". A body with `resolve` true (and a request `fp`) also marks the board item handled through the handled
          store, with the body's `summary`. With no provider only the built-in kinds work and the route never errors on a card
          it does not know.
Date:    2026-12-11
API:     approve(payload) -> (status, body)
"""

import optional_provider
import stores

PREFIX = "auto-"
BUILT_IN = ("image-rerun", "image-close")


def _text_cells(cells):
    """None, or a dict of text. Anything else is a refused body."""
    return cells is None or (
        isinstance(cells, dict) and all(isinstance(v, str) for v in cells.values())
    )


def _consumer(kind, card, button, payload):
    """The provider's answer for this kind, or None when there is no provider or it declines the kind."""
    fn = optional_provider.method(optional_provider.load("OPSCENTER_AUTOMATION_PROVIDER"), "handle")
    return fn(kind, card, button, payload) if fn else None


def _mark_handled(fp, summary):
    if fp:
        stores.merge_handled(
            {"fp": fp, "act": "resolved", "via": "automation-approve", "summary": summary}
        )


def approve(payload):
    """Run the stored handler for one card. Returns (status, body)."""
    import automation_actions

    if not isinstance(payload, dict):
        return 400, {"error": "automation key required"}
    key = payload.get("key")
    if not isinstance(key, str) or not key.startswith(PREFIX):
        return 400, {"error": "automation key required"}
    if not _text_cells(payload.get("cells")):
        return 400, {"error": "cells must be text"}
    card = automation_actions._load()["items"].get(key[len(PREFIX) :]) or {}
    kind = payload.get("kind")
    fp = str(payload.get("fp") or "")
    if kind:
        # A button stored on the card. Its run id and attempt come from the card, never the client.
        button = next(
            (a for a in card.get("actions") or [] if isinstance(a, dict) and a.get("kind") == kind),
            None,
        )
        if card.get("closed") or not button:
            return 409, {"error": "this card no longer offers that action"}
        if kind in BUILT_IN:
            import image_watch

            code, body = image_watch.act(kind, button.get("run_id"), button.get("attempt"))
            if code == 200:
                _mark_handled(
                    fp, "I pressed {}. {}.".format(button.get("label"), body.get("summary", ""))
                )
            return code, body
    else:
        button = card.get("approve") or {}
        if card.get("closed") or not button:
            return 409, {"error": "this card has nothing left to approve"}
        kind = button.get("kind")
    out = _consumer(kind, card, button, payload)
    if out is None:
        return 400, {"error": "unsupported approve handler"}
    code, body = out
    if code == 200 and isinstance(body, dict) and body.get("resolve"):
        _mark_handled(fp, str(body.get("summary") or ""))
    return code, body
