"""Tests for the chat-approvals plugin.

Date: 2026-12-31
Run: python3 -m unittest test_chat_approvals_plugin (from tests/)

Two parts:
  1. Stand-alone checks of waiting.py that need no Hermes (file modes, the guard, a refused answer, and the rule
     that a Hermes internal that cannot be read is reported as unreadable and never as an empty list).
  2. Real-module checks. They run chat_approvals_real_driver.py once per Hermes tree, because two Hermes versions
     cannot share an interpreter. Each run builds synthetic requests with Hermes' own classes in a throwaway
     process with a scratch HERMES_HOME, so no real approval or question is ever touched. Trees come from
     CHAT_APPROVALS_HERMES_TREES (a path list separated by os.pathsep), default <HERMES_HOME>/hermes-agent.
     The python that has Hermes' dependencies comes from CHAT_APPROVALS_HERMES_PYTHON, default that tree's
     venv/bin/python. With no tree present this part is skipped and says so (CI has no Hermes checkout).
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent / "hermes" / "plugins" / "chat-approvals"
WAITING = PLUGIN / "waiting.py"
DRIVER = HERE / "chat_approvals_real_driver.py"


def load_waiting():
    spec = importlib.util.spec_from_file_location("chat_approvals_waiting_under_test", WAITING)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def hermes_trees():
    raw = os.environ.get("CHAT_APPROVALS_HERMES_TREES")
    if raw:
        found = [Path(p) for p in raw.split(os.pathsep) if p]
    else:
        home = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
        found = [home / "hermes-agent"]
    return [p for p in found if (p / "hermes_cli").is_dir()]


def hermes_python(tree):
    explicit = os.environ.get("CHAT_APPROVALS_HERMES_PYTHON")
    if explicit:
        return explicit
    venv = tree / "venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


class StandAlone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = os.environ.get("HERMES_HOME")
        os.environ["HERMES_HOME"] = self.tmp.name
        self.core = load_waiting()

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("HERMES_HOME", None)
        else:
            os.environ["HERMES_HOME"] = self.saved
        self.tmp.cleanup()

    def test_folders_are_private(self):
        dirs = self.core.folders()
        for path in [self.core.base_dir(), *dirs.values()]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700, path)
        target = dirs["pending"] / "1.json"
        self.core.write_private(target, {"a": 1})
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_the_guard_refuses_the_answer_folder_and_the_route(self):
        folder = self.core.guard_refusal(
            "terminal", {"command": f"cat {self.core.base_dir()}/answers/a.json"}
        )
        route = self.core.guard_refusal(
            "web_extract", {"url": "http://127.0.0.1:1/api/chat-approvals/answer"}
        )
        other = self.core.guard_refusal("terminal", {"command": "ls -la"})
        self.assertTrue(folder)
        self.assertTrue(route)
        self.assertIsNone(other)

    def test_guard_refuses_the_folder_when_home_is_spelled_as_a_variable(self):
        base = self.core.base_dir()
        command = f"cd $HOME/{base.parent.name}/{base.name} && echo x > answers$n/a.json"
        self.assertTrue(self.core.guard_refusal("terminal", {"command": command}))

    def test_guard_lets_source_work_name_the_route(self):
        note = "POST /api/chat-approvals/answer answers one waiting request"
        self.assertIsNone(
            self.core.guard_refusal("write_file", {"path": "docs/a.md", "content": note})
        )
        self.assertIsNone(
            self.core.guard_refusal("patch", {"path": "server.py", "new_string": note})
        )
        self.assertIsNone(
            self.core.guard_refusal(
                "terminal", {"command": "grep -rn chat-approvals/answer opscenter"}
            )
        )

    def test_guard_refuses_file_tools_and_calls_that_would_answer(self):
        target = f"{self.core.base_dir()}/answers/a.json"
        self.assertTrue(self.core.guard_refusal("write_file", {"path": target, "content": "{}"}))
        patch = f"*** Begin Patch\n*** Add File: {target}\n+x\n*** End Patch"
        self.assertTrue(self.core.guard_refusal("patch", {"mode": "patch", "patch": patch}))
        curl = {"command": "curl -X POST localhost:1/api/chat-approvals/answer"}
        self.assertTrue(self.core.guard_refusal("terminal", curl))

    def test_a_bad_answer_is_refused_not_raised(self):
        for doc in (
            None,
            [],
            {},
            {"id": "nocolon"},
            {"id": "gate:x", "issued": "soon", "expires": "later"},
        ):
            res = self.core.apply_answer(doc)
            self.assertIn(res["status"], ("refused", "expired"), doc)

    def test_a_late_or_unknown_request_reports_gone_never_applied(self):
        now = time.time()
        doc = {
            "id": "gate:nothing-here",
            "digest": "x" * 24,
            "choice": "once",
            "issued": now,
            "expires": now + 60,
        }
        self.assertEqual(self.core.apply_answer(doc, now)["status"], "gone")

    def test_an_expired_answer_is_refused(self):
        now = time.time()
        doc = {
            "id": "gate:r",
            "digest": "x" * 24,
            "choice": "once",
            "issued": now - 500,
            "expires": now - 380,
        }
        self.assertEqual(self.core.apply_answer(doc, now)["status"], "expired")

    def test_a_missing_internal_is_unreadable_not_empty(self):
        saved = dict(sys.modules)
        try:
            for name in (
                "approval",
                "approval.gate",
                "approval.clarify_gateway",
                "tui_gateway",
                "tui_gateway.server_requests",
            ):
                sys.modules.pop(name, None)
            core = load_waiting()
            items, sources = core.collect()
        finally:
            sys.modules.clear()
            sys.modules.update(saved)
        self.assertEqual(items, [])
        self.assertTrue(sources, "a source list is always reported")
        self.assertTrue(
            all(v.startswith("unreadable") for v in sources.values()),
            f"a source that cannot be read must say so: {sources}",
        )

    def test_the_plugin_manifest_is_complete(self):
        text = (PLUGIN / "plugin.yaml").read_text(encoding="utf-8")
        for key in ("name: chat-approvals", "kind: standalone", "pre_tool_call"):
            self.assertIn(key, text)
        self.assertTrue((PLUGIN / "__init__.py").exists())


class RealHermes(unittest.TestCase):
    """Runs the driver in a subprocess per tree. See the module doc for how trees are found."""

    def run_driver(self, tree, *args):
        with tempfile.TemporaryDirectory() as scratch:
            env = dict(os.environ, HERMES_HOME=scratch, PYTHONPATH=str(tree))
            env.pop("CHAT_APPROVALS_DISABLE", None)
            proc = subprocess.run(
                [hermes_python(tree), str(DRIVER), *args],
                cwd=scratch,  # outside the tree, so the tree is only on the path through PYTHONPATH
                env=env,
                capture_output=True,
                text=True,
                timeout=240,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
        self.assertTrue(lines, proc.stdout[-800:] + proc.stderr[-800:])
        return json.loads(lines[-1])

    def test_every_check_passes_on_every_tree(self):
        trees = hermes_trees()
        if not trees:
            self.skipTest(
                "no Hermes tree found, set CHAT_APPROVALS_HERMES_TREES to run the real-module checks"
            )
        for tree in trees:
            with self.subTest(tree=str(tree)):
                checks = self.run_driver(tree, str(WAITING))
                self.assertGreaterEqual(
                    len(checks), 30, "the driver ran fewer checks than it should"
                )
                failed = {k: v["detail"] for k, v in checks.items() if not v["ok"]}
                self.assertEqual(failed, {})

    def test_hermes_loads_the_plugin_when_enabled(self):
        trees = hermes_trees()
        if not trees:
            self.skipTest(
                "no Hermes tree found, set CHAT_APPROVALS_HERMES_TREES to run the real-module checks"
            )
        for tree in trees:
            with self.subTest(tree=str(tree)):
                checks = self.run_driver(tree, "--load", str(PLUGIN))
                failed = {k: v["detail"] for k, v in checks.items() if not v["ok"]}
                self.assertEqual(failed, {})
                self.assertIn("pre_tool_call hook registered", checks)


if __name__ == "__main__":
    unittest.main()
