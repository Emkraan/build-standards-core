"""
runtime_restart_test.py
Purpose: The restart card against a scratch script: no script is an empty card and a 501 on a write; a configured script's
         status is shaped into an alert (pending, failed, stale), a request and a cancel reach it, a bad action is
         refused, and an unloadable script degrades to an error on the card instead of raising.
Run:     python3 runtime_restart_test.py
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runtime_restart as rr  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="runtime-restart-"))
SCRIPT = TMP / "restart.py"
SCRIPT.write_text(
    "STATE = {'pending': None, 'last': None, 'stale': False, 'busy': [], 'safe': True}\n"
    "CALLS = []\n"
    "def status():\n    return dict(STATE)\n"
    "def request(mode, note, who):\n    CALLS.append((mode, note, who)); STATE['pending'] = mode\n"
    "def cancel():\n    CALLS.append('cancel'); STATE['pending'] = None\n"
)


class Card(unittest.TestCase):
    def setUp(self):
        os.environ.pop("OPSCENTER_RUNTIME_RESTART_SCRIPT", None)
        rr._mod.update(path=None, obj=None)

    def test_no_script_is_an_empty_card_and_a_501(self):
        self.assertEqual(rr.get(), {"alert": None, "busy": [], "safe": False, "configured": False})
        with self.assertRaises(rr.NotConfigured) as e:
            rr.post({"action": "now"})
        self.assertEqual(e.exception.status, 501)

    def test_a_bad_action_is_refused_before_anything_loads(self):
        with self.assertRaises(ValueError):
            rr.post({"action": "reboot"})

    def test_request_cancel_and_the_alert_shapes(self):
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(SCRIPT)
        self.assertIsNone(rr.get()["alert"])
        self.assertEqual(rr.post({"action": "idle"})["alert"], "pending")
        self.assertIsNone(rr.post({"action": "cancel"})["alert"])
        mod = rr._mod["obj"]
        self.assertEqual(
            mod.CALLS, [("idle", "Requested from the Ops Center", "ops-center"), "cancel"]
        )
        mod.STATE["last"] = {"ok": False}
        self.assertEqual(rr.get()["alert"], "failed")
        mod.STATE["last"] = {"ok": False, "refused": True}
        mod.STATE["stale"] = True
        self.assertEqual(rr.get()["alert"], "stale")

    def test_force_needs_a_script_that_offers_it(self):
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(SCRIPT)
        self.assertFalse(rr.get()["can_force"])
        with self.assertRaises(rr.NotConfigured):
            rr.post({"action": "force", "confirm": True})

    def test_force_needs_a_plain_true_confirm_and_is_refused_while_one_runs(self):
        script = TMP / "force.py"
        script.write_text(
            SCRIPT.read_text() + "def force(note, who):\n    CALLS.append(('force', note, who))\n"
        )
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(script)
        self.assertTrue(rr.get()["can_force"])
        mod = rr._mod["obj"]
        for bad in ({}, {"confirm": "yes"}, {"confirm": 1}):
            with self.assertRaises(ValueError):
                rr.post({"action": "force", **bad})
        mod.STATE["running"] = {"since": "x", "kind": "compaction"}
        with self.assertRaises(rr.Busy) as e:
            rr.post({"action": "force", "confirm": True})
        self.assertEqual(e.exception.status, 409)
        self.assertEqual(mod.CALLS, [])
        mod.STATE["running"] = None
        self.assertTrue(rr.post({"action": "force", "confirm": True})["forcing"])
        self.assertEqual(mod.CALLS, [("force", "Restart now from the Ops Center", "ops-center")])

    def test_force_is_refused_when_the_status_cannot_be_read(self):
        script = TMP / "blind.py"
        script.write_text(
            "CALLS = []\ndef status():\n    raise OSError('gone')\n"
            "def force(note, who):\n    CALLS.append(1)\n"
        )
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(script)
        with self.assertRaises(rr.Busy):
            rr.post({"action": "force", "confirm": True})
        self.assertEqual(rr._mod["obj"].CALLS, [])

    def _use(self, script):
        p = mock.patch.object(rr, "_script", lambda: str(script))
        p.start()
        self.addCleanup(p.stop)

    def _reboot_script(self, info):
        script = TMP / f"reboot{len(list(TMP.iterdir()))}.py"
        script.write_text(
            SCRIPT.read_text()
            + f"def reboot_info():\n    return {info}\n"
            + "def reboot(note, who):\n    CALLS.append(('reboot', note, who))\n"
        )
        self._use(script)

    def test_reboot_needs_a_script_that_offers_it(self):
        self._use(SCRIPT)
        self.assertIsNone(rr.get()["reboot"])
        with self.assertRaises(rr.NotConfigured):
            rr.post({"action": "reboot", "confirm": "REBOOT"})

    def test_reboot_needs_the_typed_text(self):
        self._reboot_script("{'name': 'box', 'confirm_with': 'REBOOT'}")
        for bad in ({}, {"confirm": True}, {"confirm": ""}, {"confirm": "reboot"}):
            with self.assertRaises(ValueError):
                rr.post({"action": "reboot", **bad})
        self.assertEqual(rr._mod["obj"].CALLS, [])
        rr.post({"action": "reboot", "confirm": "REBOOT"})
        self.assertEqual(
            rr._mod["obj"].CALLS, [("reboot", "Reboot from the Ops Center", "Ops Center")]
        )

    def test_a_blocked_or_unreadable_reboot_is_refused_and_the_restart_card_stays(self):
        for info in ("{'blocked': 'not allowed'}", "1 / 0"):
            self._reboot_script(info)
            got = rr.get()
            self.assertTrue(got["safe"])
            self.assertTrue(got["reboot"]["blocked"])
            with self.assertRaises(rr.Busy):
                rr.post({"action": "reboot", "confirm": "REBOOT"})
            self.assertEqual(rr._mod["obj"].CALLS, [])

    def test_an_unloadable_script_is_an_error_on_the_card(self):
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(TMP / "missing.py")
        got = rr.get()
        self.assertEqual((got["alert"], got["configured"]), (None, True))
        self.assertIn("cannot load", got["error"])


if __name__ == "__main__":
    unittest.main()
