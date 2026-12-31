"""chat-approvals: put what is waiting on a person where the ops center can show it and answer it.

Purpose: A Hermes process keeps its unanswered approvals and questions in its own memory, so nothing
         outside it can list them. This plugin runs a small reporter in every Hermes process that has
         the plugin loaded (the desktop backend that `hermes serve` starts, and the gateway). The
         reporter writes <HERMES_HOME>/chat-approvals/pending/<pid>.json, and applies an answer file
         that the ops center writes to answers/. See waiting.py for the rules it keeps.

         It also refuses agent tool calls that touch the answer folder or the answer route, so a chat
         cannot approve its own command by writing the answer file. That is a guard against a
         mistake or an instruction, not a security boundary (see the doc for its limits).

Date: 2026-12-31
"""

from __future__ import annotations

import atexit
import importlib.util
import logging
import os
import threading
from pathlib import Path

logger = logging.getLogger("chat-approvals")

TICK_S = 1.0
_state = {"reporter": None, "thread": None, "stop": threading.Event(), "pid": None}


def _core():
    spec = importlib.util.spec_from_file_location(
        "chat_approvals_waiting", Path(__file__).with_name("waiting.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _on_pre_tool_call(tool_name="", args=None, **_):
    core = _state.get("core")
    if core is None:
        return None
    message = core.guard_refusal(tool_name, args)
    return {"action": "block", "message": message} if message else None


def _loop(core, reporter, stop):
    while not stop.wait(TICK_S):
        try:
            reporter.tick()
        except Exception:
            logger.debug("chat-approvals tick failed", exc_info=True)


def start(core=None):
    """Start the reporter for this process once (a forked child starts its own)."""
    if os.environ.get("CHAT_APPROVALS_DISABLE"):
        return None
    pid = os.getpid()
    if _state["pid"] == pid and _state["thread"] is not None and _state["thread"].is_alive():
        return _state["reporter"]
    core = core or _state.get("core") or _core()
    _state["core"] = core
    stop = threading.Event()
    reporter = core.Reporter()
    thread = threading.Thread(
        target=_loop, args=(core, reporter, stop), name="chat-approvals", daemon=True
    )
    _state.update(reporter=reporter, thread=thread, stop=stop, pid=pid)
    thread.start()
    atexit.register(reporter.close)
    return reporter


def register(ctx):
    try:
        _state["core"] = _core()
        ctx.register_hook("pre_tool_call", _on_pre_tool_call)
        start(_state["core"])
    except Exception:
        logger.warning("chat-approvals could not start", exc_info=True)
