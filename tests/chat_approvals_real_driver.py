"""Driver for test_chat_approvals_plugin.py: runs inside ONE Hermes tree and exercises the plugin on synthetic requests.

Purpose: The real Hermes modules cannot share an interpreter (two versions, same module names), so the
         test starts this file once per tree with that tree first on sys.path and a scratch HERMES_HOME.
         It creates synthetic requests with Hermes' own classes in a throwaway process, never touches a
         real session, and prints one JSON object of named checks.

Usage: HERMES_HOME=<scratch> PYTHONPATH=<tree> python chat_approvals_real_driver.py <path to waiting.py>
Date: 2026-12-31
"""

import importlib.util
import json
import os
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

checks = {}


def check(name, ok, detail=""):
    checks[name] = {"ok": bool(ok), "detail": str(detail)[:300]}


def load(path):
    spec = importlib.util.spec_from_file_location("chat_approvals_waiting", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def answer_doc(item, **extra):
    now = time.time()
    doc = {"id": item["id"], "digest": item["digest"], "issued": now, "expires": now + 60}
    doc.update(extra)
    return doc


def drop_answer(core, doc):
    core.write_private(core.folders()["answers"] / f"{core.file_stem(doc['id'])}.json", doc)


def main():
    core = load(sys.argv[1])
    import approval.clarify_gateway as cg
    import approval.gate as gate
    import tui_gateway.server_requests as srq
    from approval.gateway_wait import _ApprovalEntry

    try:
        import gateway.session_server_requests as sso
    except Exception:
        sso = None

    check("hermes version", True, getattr(__import__("hermes_cli"), "__version__", "?"))
    core.base_dir()
    reporter = core.Reporter(pid=424242)
    root = core.base_dir()
    check(
        "folders are 0700",
        all(stat.S_IMODE(p.stat().st_mode) == 0o700 for p in [root, *root.iterdir()]),
    )

    # --- synthetic requests, built with Hermes' own classes
    token = (
        "sk-" + "abcdefghijklmnop" + "qrstuvwxyz123456"
    )  # built here so no secret-shaped literal sits in the repo
    secret_cmd = f"curl -H 'Authorization: Bearer {token}' https://example.invalid"
    entry = _ApprovalEntry(
        {"command": secret_cmd, "description": "network call", "request_id": "rq-once"}
    )
    entry2 = _ApprovalEntry(
        {"command": "rm -rf /tmp/x", "description": "delete", "request_id": "rq-deny"}
    )
    entry3 = _ApprovalEntry({"command": "ls", "description": "list", "request_id": "rq-always"})
    key = "20261230_000000_abc123"
    with gate._lock:
        gate._gateway_queues[key] = [entry, entry2, entry3]
    ce = cg._ClarifyEntry(
        clarify_id="cl1",
        session_key="20261230_000001_def456",
        question="Which one?",
        choices=["red", "blue"],
    )
    with cg._lock:
        cg._entries["cl1"] = ce
    req = srq.ServerRequest(
        "sid00001",
        "clarify",
        {
            "questions": [
                {"qid": "q0", "question": "Name it", "choices": []},
                {"qid": "q1", "question": "Pick", "choices": ["x", "y"]},
            ]
        },
        qids=["q0", "q1"],
    )
    sudo = srq.ServerRequest(
        "sid00001", "sudo", {"command": "sudo whoami", "password_hint": "TOPSECRET"}
    )
    with srq._lock:
        srq._open[req.id] = req
        srq._open[sudo.id] = sudo
    owner_events = object()
    pend = None
    if sso is not None:
        pend = sso._Pending(
            "20261230_000002_aaa111",
            qids=["q0"],
            events=owner_events,
            method="clarify",
            params={
                "questions": [{"qid": "q0", "question": "Owner asks", "choices": ["go", "stop"]}]
            },
        )
        vault = sso._Pending(
            "20261230_000002_aaa111",
            events=owner_events,
            method="vault.code",
            params={"site": "s", "hint": "ONETIMECODE"},
        )
        with sso._lock:
            sso._open["so1"] = pend
            sso._open["so2"] = vault

    items, sources = core.collect()
    byid = {i["id"]: i for i in items}
    check("sources all ok", all(v == "ok" for v in sources.values()), sources)
    check("three approvals listed", {"gate:rq-once", "gate:rq-deny", "gate:rq-always"} <= set(byid))
    shown = byid["gate:rq-once"]["command"]
    check(
        "secret redacted in command",
        token not in shown and "qrstuvwxyz" not in shown and "curl" in shown,
        shown,
    )
    check("approval offers only once and deny", byid["gate:rq-once"]["choices"] == ["once", "deny"])
    check(
        "clarify gateway listed", byid["clarify:cl1"]["questions"][0]["choices"] == ["red", "blue"]
    )
    check("desktop question listed", byid[f"srq:{req.id}"]["answerable"] is True)
    secret = byid[f"srq:{sudo.id}"]
    blob = json.dumps(secret)
    check("sudo is link only", secret["kind"] == "secret" and not secret["answerable"])
    check("sudo parameters never read", "sudo whoami" not in blob and "TOPSECRET" not in blob, blob)
    if sso is not None:
        check("owner question listed", byid["sso:so1"]["answerable"] is True)
        check(
            "vault prompt is link only",
            byid["sso:so2"]["kind"] == "secret"
            and "ONETIMECODE" not in json.dumps(byid["sso:so2"]),
        )

    # --- the reporter writes a private file
    reporter.tick()
    pfile = reporter.path
    check("pending file is 0600", stat.S_IMODE(pfile.stat().st_mode) == 0o600)
    doc = json.loads(pfile.read_text())
    check("pending file carries items", len(doc["items"]) >= 6 and doc["sources"] == sources)
    check(
        "pending file holds no raw secret",
        "sk-abcdefghijklmnopqrstuvwxyz123456" not in pfile.read_text(),
    )

    def run(item_id, **extra):
        before = byid.get(item_id) or {}
        items_now, _ = core.collect()
        live = next((i for i in items_now if i["id"] == item_id), None) or before
        rf = core.folders()["results"] / f"{core.file_stem(item_id)}.json"
        if rf.exists():
            rf.unlink()
        drop_answer(core, answer_doc(live, **extra))
        reporter.tick()
        return json.loads(rf.read_text()) if rf.exists() else None

    # --- approvals
    res = run("gate:rq-once", choice="once")
    check(
        "approve once applied", res and res["status"] == "applied" and entry.result == "once", res
    )
    check(
        "result file is 0600",
        stat.S_IMODE((core.folders()["results"] / "gate-rq-once.json").stat().st_mode) == 0o600,
    )
    res = run("gate:rq-once", choice="once")
    check("second answer reports gone", res and res["status"] == "gone", res)
    res = run("gate:rq-deny", choice="deny")
    check("deny applied", res and res["status"] == "applied" and entry2.result == "deny", res)
    res = run("gate:rq-always", choice="always")
    check(
        "always refused and still waiting",
        res and res["status"] == "refused" and entry3.result is None,
        res,
    )
    res = run("gate:rq-always", choice="session")
    check(
        "session refused and still waiting",
        res and res["status"] == "refused" and entry3.result is None,
        res,
    )
    live = next(i for i in core.collect()[0] if i["id"] == "gate:rq-always")
    now = time.time()
    drop_answer(
        core,
        {
            "id": live["id"],
            "digest": live["digest"],
            "issued": now - 300,
            "expires": now - 100,
            "choice": "once",
        },
    )
    reporter.tick()
    res = json.loads((core.folders()["results"] / "gate-rq-always.json").read_text())
    check("expired answer refused", res["status"] == "expired" and entry3.result is None, res)
    drop_answer(
        core,
        {
            "id": live["id"],
            "digest": "0" * 24,
            "issued": now,
            "expires": now + 60,
            "choice": "once",
        },
    )
    reporter.tick()
    res = json.loads((core.folders()["results"] / "gate-rq-always.json").read_text())
    check("changed request refused", res["status"] == "changed" and entry3.result is None, res)

    # --- questions
    res = run("clarify:cl1", answers={"q0": "  "})
    check(
        "clarify blank answer refused",
        res and res["status"] == "refused" and not ce.event.is_set(),
        res,
    )
    res = run("clarify:cl1", answers={"q0": "green, and why"})
    check(
        "clarify own words applied",
        res and res["status"] == "applied" and ce.response == "green, and why",
        res,
    )
    res = run(f"srq:{req.id}", answers={"q0": "Bob"})
    check(
        "batch needs every question",
        res and res["status"] == "refused" and not req.event.is_set(),
        res,
    )
    res = run(f"srq:{req.id}", answers={"q0": "Bob", "q1": "y"})
    check(
        "desktop batch applied",
        res
        and res["status"] == "applied"
        and req.event.is_set()
        and req.result["answers"] == {"q0": "Bob", "q1": "y"},
        res,
    )
    if sso is not None:
        res = run("sso:so1", answers={"q0": "go"})
        check(
            "owner question applied",
            res
            and res["status"] == "applied"
            and pend.event.is_set()
            and pend.result["answers"] == {"q0": "go"},
            res,
        )
        res = run("sso:so2", answers={"q0": "123456"})
        check(
            "vault prompt refused",
            res and res["status"] == "refused" and not vault.event.is_set(),
            res,
        )
    res = run(f"srq:{sudo.id}", answers={"q0": "hunter2"})
    check(
        "sudo prompt refused", res and res["status"] == "refused" and not sudo.event.is_set(), res
    )

    # --- an internal that moved is reported, never an empty list
    saved = gate._gateway_queues
    del gate._gateway_queues
    items2, sources2 = core.collect()
    gate._gateway_queues = saved
    check(
        "moved internal reported unreadable",
        sources2["approval.gate"].startswith("unreadable"),
        sources2,
    )
    check("other sources still read", sources2["approval.clarify_gateway"] == "ok", sources2)

    # --- the guard
    msg = core.guard_refusal("terminal", {"command": f"cat {core.base_dir()}/answers/x.json"})
    check("guard refuses the answer folder", bool(msg), msg)
    check(
        "guard refuses the route",
        bool(
            core.guard_refusal(
                "web_extract", {"url": "http://127.0.0.1:1/api/chat-approvals/answer"}
            )
        ),
    )
    check(
        "guard lets other calls through",
        core.guard_refusal("terminal", {"command": "ls -la"}) is None,
    )

    reporter.close()
    check("pending file removed on close", not pfile.exists())
    print(json.dumps(checks))


def load_through_hermes(plugin_dir):
    """Discover and load the plugin with Hermes' own plugin manager, then use what it registered."""
    import shutil

    home = Path(os.environ["HERMES_HOME"])
    dest = home / "plugins" / "chat-approvals"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(plugin_dir, dest, ignore=shutil.ignore_patterns("__pycache__"))
    (home / "config.yaml").write_text("plugins:\n  enabled:\n    - chat-approvals\n")
    sys.argv = [sys.argv[0], "serve"]  # the process kind the file reports
    from hermes_cli import plugins as hp

    manager = hp.get_plugin_manager()
    manager.discover_and_load(force=True)
    loaded = manager._plugins.get("chat-approvals")
    check(
        "plugin enabled and loaded",
        loaded is not None and loaded.enabled and not loaded.error,
        getattr(loaded, "error", "not discovered"),
    )
    check(
        "pre_tool_call hook registered",
        "pre_tool_call" in (getattr(loaded, "hooks_registered", None) or []),
        getattr(loaded, "hooks_registered", None),
    )
    blocked = hp.get_pre_tool_call_block_message(
        "terminal", {"command": f"echo '{{}}' > {home}/chat-approvals/answers/x.json"}
    )
    check("hermes blocks a call at the answer folder", bool(blocked), blocked)
    check(
        "hermes lets an ordinary call through",
        hp.get_pre_tool_call_block_message("terminal", {"command": "ls"}) is None,
    )
    pending = home / "chat-approvals" / "pending" / f"{os.getpid()}.json"
    for _ in range(40):
        if pending.exists():
            break
        time.sleep(0.1)
    check("reporter wrote its pending file", pending.exists())
    if pending.exists():
        doc = json.loads(pending.read_text())
        check("process kind is reported", doc["process"] == "serve", doc.get("process"))
        check(
            "every source readable",
            all(v in ("ok", "not loaded") for v in doc["sources"].values()),
            doc["sources"],
        )
        check("pending file is 0600", stat.S_IMODE(pending.stat().st_mode) == 0o600)
    print(json.dumps(checks))


if __name__ == "__main__":
    scratch = os.environ.get("HERMES_HOME") or tempfile.mkdtemp(prefix="chat-approvals-")
    os.environ["HERMES_HOME"] = scratch
    threading.current_thread().name = "driver"
    if len(sys.argv) > 2 and sys.argv[1] == "--load":
        load_through_hermes(sys.argv[2])
    else:
        main()
