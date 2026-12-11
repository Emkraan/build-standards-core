#!/usr/bin/env python3
"""Tests for automation_approve.py: the null state (no provider), the stored-card rules, the built-in image buttons behind fake
gh and az binaries, and a provider that handles an approve block. A scratch state tree, no real run, VM or board."""

from __future__ import annotations

import importlib
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

FAKE_GH = r"""#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
if a[0] == "api" and "/workflows/" in a[1]:
    print(json.dumps({"workflow_runs": [{
        "id": 7, "run_attempt": 1, "conclusion": "failure", "status": "completed",
        "created_at": "2026-10-17T13:08:33Z", "updated_at": "2026-10-17T13:08:33Z",
        "event": "workflow_dispatch", "head_branch": "main", "head_sha": "abc1234",
        "html_url": "https://example.invalid/runs/7"}]}))
elif a[0] == "api" and "/compare/" in a[1]:
    print(json.dumps({"files": []}))
elif a[:2] == ["run", "rerun"]:
    open(os.environ["FAKE_CALLS"], "a").write(" ".join(a) + "\n")
else:
    sys.exit(2)
"""

PROVIDER = """
class P:
    def handle(self, kind, card, button, payload):
        if kind != "retro-row":
            return None
        if payload.get("cells") == {"boom": "x"}:
            return 422, {"error": "write failed"}
        return 200, {"ok": True, "resolve": True, "summary": "wrote page " + str(button.get("page"))}
"""


MODULES = ("stores", "automation_actions", "image_watch", "automation_approve", "optional_provider")


class ApproveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        gh = root / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        (root / "provider.py").write_text(PROVIDER)
        self.calls = root / "calls.txt"
        self._env = dict(os.environ)
        # The modules are re-imported against this scratch tree, so the originals are put back in tearDown and no other
        # test in the same process is left holding a deleted folder.
        self._mods = {m: sys.modules.get(m) for m in MODULES}
        os.environ.update(
            {
                "OPSCENTER_ROOT": str(root),
                "OPSCENTER_STATE_DIR": str(root / "state"),
                "IMAGE_WATCH_GH": str(gh),
                "IMAGE_WATCH_DASH": str(root / "state" / "dashboard"),
                "FAKE_CALLS": str(self.calls),
            }
        )
        os.environ.pop("OPSCENTER_AUTOMATION_PROVIDER", None)
        self.root = root
        for name in MODULES:
            sys.modules.pop(name, None)
        self.aa = importlib.import_module("automation_actions")
        self.stores = importlib.import_module("stores")
        self.m = importlib.import_module("automation_approve")

    def tearDown(self):
        for name, mod in self._mods.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def provider_on(self):
        os.environ["OPSCENTER_AUTOMATION_PROVIDER"] = f"{self.root / 'provider.py'}:P"

    def raise_card(self, **extra):
        self.aa.raise_item("retro-1", "A card", "why", "act", extra=extra)

    def test_a_bad_body_or_key_is_400_and_writes_nothing(self):
        for body in (None, [], {}, {"key": "x-1"}, {"key": 5}):
            self.assertEqual(self.m.approve(body)[0], 400, body)
        self.assertEqual(self.stores.load_handled(), {})

    def test_cells_must_be_text(self):
        self.assertEqual(self.m.approve({"key": "auto-retro-1", "cells": {"a": 1}})[0], 400)
        self.assertEqual(self.m.approve({"key": "auto-retro-1", "cells": "x"})[0], 400)

    def test_null_state_an_unknown_card_is_409_and_a_known_kind_is_400(self):
        # no provider: nothing a consumer owns is handled, the route never errors out of its set
        self.assertEqual(self.m.approve({"key": "auto-none", "kind": "retro-row"})[0], 409)
        self.assertEqual(self.m.approve({"key": "auto-none"})[0], 409)
        self.raise_card(approve={"kind": "retro-row", "page": "12"})
        code, body = self.m.approve({"key": "auto-retro-1", "fp": "ac_1"})
        self.assertEqual((code, body["error"]), (400, "unsupported approve handler"))
        self.assertEqual(self.stores.load_handled(), {})

    def test_a_closed_card_is_409(self):
        self.raise_card(approve={"kind": "retro-row", "page": "12"})
        self.aa.close_item("retro-1", "done")
        self.assertEqual(self.m.approve({"key": "auto-retro-1"})[0], 409)

    def test_a_button_the_card_does_not_carry_is_409(self):
        self.raise_card(
            actions=[{"kind": "image-rerun", "label": "Rerun", "run_id": 7, "attempt": 1}]
        )
        self.assertEqual(self.m.approve({"key": "auto-retro-1", "kind": "image-close"})[0], 409)
        self.assertEqual(self.m.approve({"key": "auto-retro-1", "kind": "rm-rf"})[0], 409)

    def test_on_state_the_provider_handles_the_approve_block_and_the_item_is_marked_handled(self):
        self.provider_on()
        self.raise_card(approve={"kind": "retro-row", "page": "12"})
        code, body = self.m.approve({"key": "auto-retro-1", "fp": "ac_1", "cells": {"well": "ok"}})
        self.assertEqual((code, body["summary"]), (200, "wrote page 12"))
        h = self.stores.load_handled()["ac_1"]
        self.assertEqual(
            (h["act"], h["via"], h["summary"]), ("resolved", "automation-approve", "wrote page 12")
        )

    def test_a_provider_failure_passes_through_and_marks_nothing(self):
        self.provider_on()
        self.raise_card(approve={"kind": "retro-row", "page": "12"})
        code, body = self.m.approve({"key": "auto-retro-1", "fp": "ac_1", "cells": {"boom": "x"}})
        self.assertEqual((code, body["error"]), (422, "write failed"))
        self.assertEqual(self.stores.load_handled(), {})

    def test_a_provider_that_declines_the_kind_is_400(self):
        self.provider_on()
        self.raise_card(approve={"kind": "other", "page": "1"})
        self.assertEqual(self.m.approve({"key": "auto-retro-1"})[0], 400)

    def test_a_missing_provider_file_is_refused_with_a_status(self):
        os.environ["OPSCENTER_AUTOMATION_PROVIDER"] = str(self.root / "nope.py") + ":P"
        self.raise_card(approve={"kind": "retro-row", "page": "12"})
        with self.assertRaises(Exception) as cm:
            self.m.approve({"key": "auto-retro-1"})
        self.assertEqual(cm.exception.status, 500)

    def test_the_built_in_rerun_button_runs_from_the_stored_ids_not_the_clients(self):
        self.raise_card(
            actions=[{"kind": "image-rerun", "label": "Rerun", "run_id": 7, "attempt": 1}]
        )
        # the client names other ids: they are ignored
        code, body = self.m.approve(
            {"key": "auto-retro-1", "kind": "image-rerun", "fp": "ac_2", "run_id": 99, "attempt": 5}
        )
        self.assertEqual(code, 200, body)
        self.assertIn("run rerun 7 --failed", self.calls.read_text())
        self.assertEqual(self.stores.load_handled()["ac_2"]["act"], "resolved")


if __name__ == "__main__":
    unittest.main()
