"""
agent_update_watch_test.py
Purpose: The Action Center items for an available agent update and for a missing local customisation (agent_update_watch.py). A fake agent
         and a scratch agent home, state folder and automation store. The real agent is never run and no real store is written.
Run:     python3 agent_update_watch_test.py
"""

import importlib
import json
import os
import shlex
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

FAKE = '#!/bin/sh\necho "$*" >> "$FAKE_AGENT_DIR/calls.log"\n[ "$1" = "--version" ] && echo \'Agent v0.23.6 (x)\'\nexit 0\n'
AVAILABLE = {
    "state": "available",
    "target": "stable v1.1.2 (0123456789ab)",
    "rc": 0,
    "at": "2026-12-31T15:00:00Z",
}


class Watch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agent-update-watch-"))
        fake_dir = self.tmp / "fake"
        fake_dir.mkdir()
        fake = fake_dir / "agent"
        fake.write_text(FAKE)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.patcher = fake_dir / "patch-check.py"
        self.patcher.write_text("import sys\nsys.exit(int(open(sys.argv[0] + '.rc').read()))\n")
        self.saved_env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith(("OPSCENTER_", "HERMES_"))]:
            os.environ.pop(k)
        os.environ.update(
            OPSCENTER_AGENT_UPDATE="1",
            OPSCENTER_AGENT_UPDATE_BIN=str(fake),
            OPSCENTER_AGENT_UPDATE_PATCH_CHECK=f"{shlex.quote(sys.executable)} {shlex.quote(str(self.patcher))}",
            OPSCENTER_AGENT_UPDATE_DIR=str(self.tmp / "state"),
            OPSCENTER_ROOT=str(self.tmp / "root"),
            HERMES_HOME=str(self.home),
            HERMES_AFTER_UPDATE_STATUS=str(self.tmp / "record.json"),
            FAKE_AGENT_DIR=str(fake_dir),
        )
        self.patch_rc(0)
        import agent_update
        import agent_update_watch
        import automation_actions

        self.aa = importlib.reload(automation_actions)
        self.au = importlib.reload(agent_update)
        self.w = importlib.reload(agent_update_watch)
        self.assertTrue(str(self.aa.STORE_PATH).startswith(str(self.tmp)))

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def patch_rc(self, rc):
        Path(str(self.patcher) + ".rc").write_text(str(rc))

    def cache(self, state="available", **extra):
        check = dict(AVAILABLE, state=state, **extra)
        self.au._write_json(
            self.au._cache_path(),
            {
                "version": {"line": "Agent v0.23.6 (2026.9.24)"},
                "check": check,
                "check_at": self.au._iso(),
                "local_at": self.au._iso(),
            },
        )

    def sync(self):
        with mock.patch.object(self.au, "_spawn_refresh"):
            return self.w.sync()

    def items(self):
        return self.aa._load()["items"]

    def open_ids(self):
        return sorted(i for i, e in self.items().items() if not e.get("closed"))

    def test_off_does_nothing_and_writes_nothing(self):
        os.environ["OPSCENTER_AGENT_UPDATE"] = "0"
        self.cache()
        self.patch_rc(10)
        self.assertEqual(self.w.sync()["enabled"], False)
        self.assertEqual(self.items(), {})
        self.assertFalse((self.au._dir() / "watch.json").exists())

    def test_nothing_wrong_raises_nothing(self):
        self.cache("current")
        res = self.sync()
        self.assertEqual((res["raised_or_updated"], res["closed"]), ([], []))
        self.assertEqual(self.items(), {})

    def test_an_available_update_raises_one_medium_item_pointing_at_the_button(self):
        self.cache()
        self.assertEqual(self.sync()["raised_or_updated"], ["agent-update-available"])
        it = self.items()["agent-update-available"]
        self.assertEqual(it["priority"], "medium")
        self.assertIn("stable v1.1.2 (0123456789ab)", it["title"])
        self.assertIn("press Update", it["action"])
        self.assertEqual(it["links"], [])
        self.assertNotIn(";", it["title"] + it["why"] + it["action"])
        self.assertTrue((it["title"] + it["why"] + it["action"]).isascii())

    def test_a_base_url_adds_the_link(self):
        os.environ["OPSCENTER_BASE_URL"] = "http://127.0.0.1:8766/"
        self.cache()
        self.sync()
        self.assertEqual(
            self.items()["agent-update-available"]["links"][0]["url"],
            "http://127.0.0.1:8766/#/platform/host/agent-update",
        )

    def test_the_same_update_does_not_rewrite_the_item(self):
        self.cache()
        self.sync()
        first = self.items()["agent-update-available"]["updated_at"]
        time.sleep(1.1)
        self.assertEqual(self.sync()["raised_or_updated"], [])
        self.assertEqual(self.items()["agent-update-available"]["updated_at"], first)

    def test_the_item_closes_when_the_check_finds_no_update(self):
        self.cache()
        self.sync()
        self.cache("current")
        self.assertEqual(self.sync()["closed"], ["agent-update-available"])
        self.assertEqual(self.open_ids(), [])

    def test_a_failed_check_leaves_the_item_as_it_is(self):
        self.cache()
        self.sync()
        self.cache("failed")
        res = self.sync()
        self.assertEqual((res["raised_or_updated"], res["closed"]), ([], []))
        self.assertEqual(self.open_ids(), ["agent-update-available"])

    def test_an_available_check_from_before_the_update_does_not_keep_the_item_raised(self):
        self.cache()
        self.sync()
        self.assertEqual(self.open_ids(), ["agent-update-available"])
        c = self.au.read_cache()
        c["check_at"] = self.au._iso(time.time() - 3 * 3600)
        c["version"] = {"line": "Agent v1.1.2 (2026.12.31)", "version": "1.1.2"}
        self.au._write_json(self.au._cache_path(), c)
        Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text(
            json.dumps(
                {
                    "at": self.au._iso(time.time() - 600),
                    "state": "ok",
                    "trigger": "update",
                    "detail": "",
                    "head": "x",
                }
            )
        )
        with mock.patch.object(self.au, "_spawn_refresh") as spawn:
            res = self.w.sync()
        spawn.assert_called_once_with(True)
        self.assertEqual(res["raised_or_updated"], [], "the old answer is not raised again")
        self.cache("current")
        self.assertEqual(self.sync()["closed"], ["agent-update-available"])

    def test_no_cache_raises_nothing(self):
        self.assertEqual(self.sync()["raised_or_updated"], [])

    def test_missing_customisation_waits_for_the_second_refresh(self):
        self.cache("current")
        self.patch_rc(10)
        self.assertEqual(self.sync()["raised_or_updated"], [])
        self.assertEqual(self.items(), {})
        self.assertEqual(self.sync()["raised_or_updated"], ["agent-update-patches"])
        it = self.items()["agent-update-patches"]
        self.assertEqual(it["priority"], "high")
        self.assertIn("not in place", it["title"])

    def test_the_after_update_record_is_carried_into_the_item(self):
        self.cache("current")
        self.patch_rc(10)
        Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text(
            json.dumps(
                {
                    "state": "attention",
                    "trigger": "update",
                    "detail": "hunk 3 does not apply",
                    "at": "x",
                    "head": "0123456",
                }
            )
        )
        self.sync()
        self.sync()
        self.assertIn("hunk 3 does not apply", self.items()["agent-update-patches"]["why"])

    def test_a_passing_check_between_misses_resets_the_count_and_closes(self):
        self.cache("current")
        self.patch_rc(10)
        self.sync()
        self.patch_rc(0)
        self.sync()
        self.patch_rc(10)
        self.assertEqual(self.sync()["raised_or_updated"], [])
        self.sync()
        self.assertEqual(self.open_ids(), ["agent-update-patches"])
        self.patch_rc(0)
        self.assertEqual(self.sync()["closed"], ["agent-update-patches"])
        self.assertEqual(self.open_ids(), [])

    def test_an_unreadable_check_raises_the_cannot_tell_item(self):
        self.cache("current")
        self.patch_rc(7)
        self.sync()
        self.sync()
        self.assertIn("cannot tell", self.items()["agent-update-patches"]["title"])

    def test_with_no_check_command_there_is_no_patches_item(self):
        os.environ.pop("OPSCENTER_AGENT_UPDATE_PATCH_CHECK")
        self.cache("current")
        for _ in range(3):
            res = self.sync()
        self.assertEqual((res["raised_or_updated"], res["closed"]), ([], []))
        self.assertEqual(self.items(), {})

    def test_nothing_happens_while_an_update_runs(self):
        self.cache()
        self.patch_rc(10)
        (self.home / ".hermes-update-in-progress").write_text(f"{os.getpid()}\n")
        for _ in range(3):
            res = self.sync()
            self.assertEqual(
                (res["raised_or_updated"], res["closed"], res["refresh_started"]), ([], [], False)
            )
        self.assertEqual(self.items(), {})

    def test_sync_starts_the_cached_check_when_it_is_old_and_never_runs_the_agent_itself(self):
        self.cache("current")
        c = self.au.read_cache()
        c["check_at"] = self.au._iso(time.time() - 7 * 3600)
        self.au._write_json(self.au._cache_path(), c)
        with mock.patch.object(self.au, "_spawn_refresh") as spawn:
            res = self.w.sync()
        spawn.assert_called_once_with(True)
        self.assertTrue(res["refresh_started"])
        self.assertFalse((Path(os.environ["FAKE_AGENT_DIR"]) / "calls.log").exists())

    def test_dry_run_writes_nothing(self):
        self.cache()
        self.patch_rc(10)
        with mock.patch.object(self.au, "_spawn_refresh"):
            res = self.w.sync(dry_run=True)
            self.w.sync(dry_run=True)
        self.assertEqual(res["raised_or_updated"], ["agent-update-available"])
        self.assertEqual(self.items(), {})
        self.assertFalse((self.au._dir() / "watch.json").exists())


if __name__ == "__main__":
    unittest.main()
