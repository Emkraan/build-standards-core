"""
runtime_restart.py
Purpose: The agent runtime restart card. GET shows whether the runtime needs a restart and what is running right now;
         POST queues a restart (mode now or idle) or cancels it. The restart itself is the consumer's: a script it supplies
         does the work (OPSCENTER_RUNTIME_RESTART_SCRIPT, a Python file exposing status(), request(mode, note, who) and
         cancel()), never this server, so a queued restart cannot take the backend down while work is running. With no script
         configured the card is empty (nothing to restart) and a POST answers 501.
Date:    2026-10-17

Force:   POST action force restarts at once and cuts off the running work. It needs confirm true (exactly) and a script that also exposes
         force(note, who), which starts the restart in a process of its own and returns. can_force in the status says whether it does, so
         the button shows only then. It is refused while a restart or a compaction runs, and when the status cannot be read.
Reboot:  POST action reboot restarts the whole host. It needs a script that exposes reboot(note, who) and reboot_info(), and confirm
         must be the text reboot_info gives as confirm_with. It is refused while reboot_info names a reason in blocked.
Running: running.kind "compaction" means the runtime is down for maintenance rather than restarting, and the card and banner say so.

alert is set when a restart is queued, a restart failed, or plugins or config changed after the runtime started (stale).
"""

import importlib.util
import os
from pathlib import Path

_mod = {"path": None, "obj": None}


class NotConfigured(Exception):
    status = 501


class Busy(Exception):
    status = 409


def _script():
    return os.environ.get("OPSCENTER_RUNTIME_RESTART_SCRIPT", "").strip()


def _engine():
    path = _script()
    if not path:
        raise NotConfigured(
            "no runtime restart script configured (OPSCENTER_RUNTIME_RESTART_SCRIPT)"
        )
    if _mod["path"] != path:
        file = Path(path).expanduser()
        spec = importlib.util.spec_from_file_location("runtime_restart_script", file)
        if not file.is_file() or spec is None or spec.loader is None:
            raise ImportError("cannot load the runtime restart script")
        obj = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(obj)
        _mod.update(path=path, obj=obj)
    return _mod["obj"]


def _shape(st):
    last = st.get("last") or {}
    failed = last and not last.get("ok") and not last.get("refused")
    alert = (
        "pending"
        if st.get("pending")
        else "failed"
        if failed
        else "stale"
        if st.get("stale")
        else None
    )
    return dict(st, alert=alert)


def _reboot_info(eng):
    """The host reboot card, or None when the script does not offer it. A failure here never hides the restart card."""
    if not callable(getattr(eng, "reboot", None)) or not callable(
        getattr(eng, "reboot_info", None)
    ):
        return None
    try:
        info = dict(eng.reboot_info())
    except Exception as e:  # noqa: BLE001 - consumer code, any failure becomes the reason on the card
        info = {"blocked": f"the reboot status could not be read: {str(e)[:200]}"}
    info.setdefault("name", "this host")
    info["confirm_with"] = str(info.get("confirm_with") or "REBOOT")
    return info


def get():
    if not _script():
        return {"alert": None, "busy": [], "safe": False, "configured": False}
    try:
        eng = _engine()
        return dict(
            _shape(eng.status()),
            can_force=callable(getattr(eng, "force", None)),
            reboot=_reboot_info(eng),
        )
    except (OSError, ImportError, AttributeError, ValueError, SyntaxError) as e:
        return {"alert": None, "error": str(e)[:300], "busy": [], "safe": False, "configured": True}


def _force(payload):
    if (payload or {}).get("confirm") is not True:
        raise ValueError("force cuts off running work, so confirm must be true")
    eng = _engine()
    if not callable(getattr(eng, "force", None)):
        raise NotConfigured("the runtime restart script has no force()")
    st = get()
    if st.get("error"):
        raise Busy("the runtime status could not be read, so nothing was restarted")
    if st.get("running"):
        raise Busy("a restart is already running")
    eng.force("Restart now from the Ops Center", "ops-center")
    return dict(get(), forcing=True)


def _reboot(payload):
    typed = (payload or {}).get("confirm")
    if not isinstance(typed, str) or not typed:
        raise ValueError("a reboot stops everything on the host, so confirm must be the typed text")
    eng = _engine()
    info = _reboot_info(eng)
    if info is None:
        raise NotConfigured("the runtime restart script has no reboot()")
    if typed != info["confirm_with"]:
        raise ValueError("the typed text does not match, so nothing was rebooted")
    if info.get("blocked"):
        raise Busy(info["blocked"])
    eng.reboot("Reboot from the Ops Center", "Ops Center")
    return get()


def post(payload):
    action = (payload or {}).get("action")
    if action == "reboot":
        return _reboot(payload)
    if action == "force":
        return _force(payload)
    if action not in ("now", "idle", "cancel"):
        raise ValueError("action must be now, idle, force, reboot or cancel")
    eng = _engine()
    if action == "cancel":
        eng.cancel()
    else:
        eng.request(action, "Requested from the Ops Center", "ops-center")
    return get()
