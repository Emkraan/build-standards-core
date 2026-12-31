"""
agent_update_test.py
Purpose: The agent update card (agent_update.py): the check parser, the cached read, the refresh job, the guarded Update button, the
         detached wrapper and the routes. Every test runs against a FAKE agent executable in a scratch folder with a scratch agent home
         and a scratch state folder. No test runs a real update or a real update check, and setUp refuses to run if the fake is not the
         one in use.
Run:     python3 agent_update_test.py
"""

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
sys.path.insert(0, str(HERE.parent))

import agent_update as au  # noqa: E402
import registry  # noqa: E402

# The fake answers from files in FAKE_AGENT_DIR so a test changes its behaviour without a new script. It records every call and writes its
# pid to the update marker while a fake update runs, as the real agent does.
FAKE_AGENT = r"""#!/bin/sh
d="$FAKE_AGENT_DIR"
echo "$*" >> "$d/calls.log"
if [ "$1" = "--version" ]; then
  cat "$d/version.out"
  exit 0
fi
if [ "$1" = "update" ] && [ "$2" = "--check" ]; then
  [ -f "$d/check.sleep" ] && exec sleep "$(cat "$d/check.sleep")"
  cat "$d/check.out"
  exit "$(cat "$d/check.rc" 2>/dev/null || echo 0)"
fi
if [ "$1" = "update" ]; then
  echo $$ > "$HERMES_HOME/.hermes-update-in-progress"
  echo "Updating the agent"
  sleep "$(cat "$d/update.sleep" 2>/dev/null || echo 0)"
  echo "Update step finished"
  rm -f "$HERMES_HOME/.hermes-update-in-progress"
  exit "$(cat "$d/update.rc" 2>/dev/null || echo 0)"
fi
exit 64
"""

PATCH_SCRIPT = "import sys\nsys.exit(int(open(sys.argv[0] + '.rc').read()))\n"
CHECK_AVAILABLE = "-> Update channel: stable\n-> Selected release available: stable v1.1.2 (0123456789ab)\n  Run the update to install it.\n"
CHECK_CURRENT = (
    "-> Update channel: stable\n-> Up to date with the latest release (stable v0.23.6).\n"
)
VERSION = "Agent v0.23.6 (2026.9.24) - stable - local fedcba987654\nInstall directory: /x\n"


def idle():
    return {"safe": True, "busy": [], "running": None, "pending": None, "error": None}


def busy(*labels):
    return {
        "safe": False,
        "busy": [{"kind": "session", "label": x, "where": "gateway"} for x in labels],
        "running": None,
        "pending": None,
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agent-update-"))
        self.fake_dir = self.tmp / "fake"
        self.fake_dir.mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.state = self.tmp / "state"
        self.fake = self.fake_dir / "agent"
        self.fake.write_text(FAKE_AGENT)
        self.fake.chmod(self.fake.stat().st_mode | stat.S_IXUSR)
        (self.fake_dir / "version.out").write_text(VERSION)
        (self.fake_dir / "check.out").write_text(CHECK_AVAILABLE)
        self.patcher = self.fake_dir / "patch-check.py"
        self.patcher.write_text(PATCH_SCRIPT)
        self.patch_rc(0)
        self.saved_env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith(("OPSCENTER_", "HERMES_"))]:
            os.environ.pop(k)
        os.environ.update(
            OPSCENTER_AGENT_UPDATE="1",
            OPSCENTER_AGENT_UPDATE_BIN=str(self.fake),
            OPSCENTER_AGENT_UPDATE_PATCH_CHECK=f"{shlex.quote(sys.executable)} {shlex.quote(str(self.patcher))}",
            OPSCENTER_AGENT_UPDATE_DIR=str(self.state),
            HERMES_HOME=str(self.home),
            HERMES_AFTER_UPDATE_STATUS=str(self.tmp / "record.json"),
            FAKE_AGENT_DIR=str(self.fake_dir),
        )
        # Guard: nothing here may reach a real agent.
        self.assertEqual(au._bin(), str(self.fake))
        self.assertTrue(str(au._home()).startswith(str(self.tmp)))
        self.assertTrue(str(au._dir()).startswith(str(self.tmp)))

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def patch_rc(self, rc):
        Path(str(self.patcher) + ".rc").write_text(str(rc))

    def calls(self):
        try:
            return (self.fake_dir / "calls.log").read_text().splitlines()
        except OSError:
            return []

    def write_cache(self, check_state="available", age_s=60, **extra):
        stamp = au._iso(time.time() - age_s)
        check = {
            "state": check_state,
            "rc": 0,
            "at": stamp,
            "target": "stable v1.1.2 (0123456789ab)",
            "detail": "",
        }
        check.update(extra)
        au._write_json(
            au._cache_path(),
            {
                "version": {"line": "Agent v0.23.6 (2026.9.24) - stable", "version": "0.23.6"},
                "patches": {"state": "present", "rc": 0, "detail": "", "at": stamp},
                "local_at": stamp,
                "check": check,
                "check_at": stamp,
            },
        )


class ParseCheck(unittest.TestCase):
    def test_a_selected_release_is_available_with_its_version_and_sha(self):
        r = au.parse_check(0, CHECK_AVAILABLE)
        self.assertEqual(
            (r["state"], r["version"], r["sha"], r["channel"]),
            ("available", "v1.1.2", "0123456789ab", "stable"),
        )
        self.assertEqual(r["target"], "stable v1.1.2 (0123456789ab)")

    def test_a_branch_behind_is_available(self):
        r = au.parse_check(0, "Update available: 3 commits behind origin/main.\n")
        self.assertEqual((r["state"], r["target"]), ("available", "3 commits behind origin/main."))

    def test_up_to_date_verdicts(self):
        for out in (CHECK_CURRENT, "Already up to date.\n", "No newer release: stable v0.23.6.\n"):
            self.assertEqual(au.parse_check(0, out)["state"], "current", out)

    def test_ahead_and_held(self):
        self.assertEqual(
            au.parse_check(0, "This checkout is newer than the selected release: stable v0.1.0.\n")[
                "state"
            ],
            "ahead",
        )
        self.assertEqual(
            au.parse_check(0, "Holding at this build: stable v1 predates the gateway runtime.\n")[
                "state"
            ],
            "held",
        )

    def test_a_nonzero_exit_is_failed_even_when_the_text_says_up_to_date(self):
        r = au.parse_check(
            1, "Already up to date.\nCould not resolve the stable source channel: network down\n"
        )
        self.assertEqual(r["state"], "failed")

    def test_unrecognised_output_with_exit_zero_is_failed_never_current(self):
        r = au.parse_check(0, "something new that the agent now prints\n")
        self.assertEqual(r["state"], "failed")
        self.assertIn("without a verdict", r["detail"])
        self.assertEqual(au.parse_check(0, "")["state"], "failed")

    def test_detail_is_ascii_without_colour_codes(self):
        r = au.parse_check(1, "\x1b[31m\u2717 Could not resolve\x1b[0m the channel \u2192 here\n")
        self.assertTrue(r["detail"].isascii())
        self.assertNotIn("\x1b", r["detail"])


class Settings(Base):
    def test_the_channel_is_a_setting_and_a_bad_value_falls_back(self):
        self.assertEqual(au.update_args()[-2:], ["--channel", "stable"])
        os.environ["OPSCENTER_AGENT_UPDATE_CHANNEL"] = "beta-2"
        self.assertEqual(au.update_args()[-1], "beta-2")
        os.environ["OPSCENTER_AGENT_UPDATE_CHANNEL"] = "x; rm -rf /"
        self.assertEqual(au.update_args()[-1], "stable")

    def test_no_patch_check_command_means_no_row_and_no_run(self):
        os.environ.pop("OPSCENTER_AGENT_UPDATE_PATCH_CHECK")
        self.assertIsNone(au.patch_command())
        self.assertIsNone(au.read_patches())
        self.write_cache()
        with mock.patch.object(au, "_spawn_refresh"):
            d = au.get()
        self.assertIsNone(d["patches"])
        self.assertFalse(d["patches_checked"])

    def test_the_flag_reads_as_a_switch(self):
        for v, want in (("1", True), ("true", True), ("0", False), ("off", False), ("", False)):
            os.environ["OPSCENTER_AGENT_UPDATE"] = v
            self.assertEqual(au.enabled(), want, v)


class Refresh(Base):
    def test_refresh_reads_version_patches_and_check_from_the_fake(self):
        au.refresh()
        c = au.read_cache()
        self.assertEqual(c["version"]["version"], "0.23.6")
        self.assertTrue(c["version"]["line"].startswith("Agent v0.23.6"))
        self.assertNotIn("Install directory", c["version"]["line"])
        self.assertEqual(c["patches"]["state"], "present")
        self.assertEqual((c["check"]["state"], c["check"]["version"]), ("available", "v1.1.2"))
        self.assertEqual(self.calls(), ["--version", "update --check"])

    def test_local_refresh_never_runs_the_network_check(self):
        au.refresh(network=False)
        self.assertEqual(self.calls(), ["--version"])
        self.assertNotIn("check", au.read_cache())

    def test_patch_exit_codes(self):
        for rc, state in ((0, "present"), (10, "missing"), (3, "unknown"), (1, "unknown")):
            self.patch_rc(rc)
            self.assertEqual(au.read_patches()["state"], state, rc)

    def test_a_missing_patch_command_is_unknown_not_present(self):
        os.environ["OPSCENTER_AGENT_UPDATE_PATCH_CHECK"] = str(self.tmp / "nope")
        p = au.read_patches()
        self.assertEqual(p["state"], "unknown")
        self.assertIn("not installed", p["detail"])

    def test_the_patch_command_runs_with_no_shell(self):
        os.environ["OPSCENTER_AGENT_UPDATE_PATCH_CHECK"] = "{} {} ; touch {}".format(
            shlex.quote(sys.executable),
            shlex.quote(str(self.patcher)),
            shlex.quote(str(self.tmp / "pwned")),
        )
        au.read_patches()
        self.assertFalse((self.tmp / "pwned").exists())

    def test_a_failing_check_is_stored_as_failed(self):
        (self.fake_dir / "check.rc").write_text("1")
        (self.fake_dir / "check.out").write_text(
            "Could not resolve the stable source channel: no route to host\n"
        )
        au.refresh()
        self.assertEqual(au.read_cache()["check"]["state"], "failed")

    def test_a_check_that_hangs_is_failed_after_the_timeout(self):
        (self.fake_dir / "check.sleep").write_text("30")
        with mock.patch.object(au, "CHECK_TIMEOUT_S", 1):
            au.refresh()
        c = au.read_cache()["check"]
        self.assertEqual(c["state"], "failed")
        self.assertIn("timed out", c["detail"])

    def test_a_missing_agent_binary_is_failed_not_current(self):
        os.environ["OPSCENTER_AGENT_UPDATE_BIN"] = str(self.tmp / "nope")
        au.refresh()
        c = au.read_cache()
        self.assertEqual(c["check"]["state"], "failed")
        self.assertIsNone(c["version"]["line"])
        self.assertTrue(c["version"]["error"])


class Get(Base):
    def test_get_never_runs_the_agent_and_never_waits(self):
        self.write_cache()
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            d = au.get()
        self.assertEqual(self.calls(), [])
        spawn.assert_not_called()
        self.assertEqual(d["check"]["state"], "available")
        self.assertTrue(d["can_update"])
        self.assertIsNone(d["update_reason"])
        self.assertIsNone(d["run"])
        self.assertTrue(d["patches_checked"])

    def test_no_cache_starts_one_refresh_and_says_not_checked_yet(self):
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            d1 = au.get()
            d2 = au.get()
        spawn.assert_called_once_with(True)
        self.assertTrue(d1["refreshing"] and d2["refreshing"])
        self.assertIsNone(d1["check"])
        self.assertFalse(d1["can_update"])
        self.assertIn("No update check", d1["update_reason"])

    def test_an_old_answer_starts_a_refresh_and_a_fresh_one_does_not(self):
        self.write_cache(age_s=7 * 3600)
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.get()
        spawn.assert_called_once_with(True)
        os.remove(au._lock_path())
        self.write_cache(age_s=600)
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.get()
        spawn.assert_not_called()

    def test_old_local_facts_alone_start_a_local_refresh(self):
        self.write_cache()
        c = au.read_cache()
        c["local_at"] = au._iso(time.time() - 3600)
        au._write_json(au._cache_path(), c)
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.get()
        spawn.assert_called_once_with(False)

    def test_a_failed_check_shows_as_failed_and_blocks_the_button(self):
        self.write_cache("failed", detail="no route to host")
        with mock.patch.object(au, "_spawn_refresh"):
            d = au.get()
        self.assertEqual(d["check"]["state"], "failed")
        self.assertFalse(d["can_update"])
        self.assertIn("failed", d["update_reason"])

    def test_a_failed_check_is_tried_again_after_30_minutes_not_6_hours(self):
        self.write_cache("failed", age_s=40 * 60)
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.get()
        spawn.assert_called_once()

    def test_current_blocks_the_button_with_its_reason(self):
        self.write_cache("current")
        with mock.patch.object(au, "_spawn_refresh"):
            d = au.get()
        self.assertFalse(d["can_update"])
        self.assertEqual(d["update_reason"], "The agent is up to date")

    def test_the_after_update_record_is_shown_and_cleaned(self):
        self.write_cache()
        Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text(
            json.dumps(
                {
                    "at": "2026-12-31T15:00:00Z",
                    "state": "attention",
                    "trigger": "update",
                    "detail": "step 7 \u2014 failed",
                    "head": "0123456",
                }
            )
        )
        with mock.patch.object(au, "_spawn_refresh"):
            rec = au.get()["after_update"]
        self.assertEqual(
            (rec["state"], rec["trigger"], rec["head"]), ("attention", "update", "0123456")
        )
        self.assertTrue(rec["detail"].isascii())

    def test_the_record_default_is_the_after_update_step_file_in_the_agent_home(self):
        os.environ.pop("HERMES_AFTER_UPDATE_STATUS")
        self.assertEqual(au._record_path(), self.home / "state" / "after-update.json")
        (self.home / "state").mkdir()
        (self.home / "state" / "after-update.json").write_text(
            json.dumps({"state": "ok", "trigger": "release", "at": "x"})
        )
        rec = au.read_record()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "release"))

    def test_a_missing_or_broken_record_is_none_or_unknown(self):
        self.write_cache()
        with mock.patch.object(au, "_spawn_refresh"):
            self.assertIsNone(au.get()["after_update"])
            Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text("not json")
            self.assertIsNone(au.get()["after_update"])
            Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text(
                json.dumps({"state": "banana"})
            )
            self.assertEqual(au.get()["after_update"]["state"], "unknown")

    def test_a_live_marker_blocks_the_button_and_a_dead_one_does_not(self):
        self.write_cache()
        marker = self.home / ".hermes-update-in-progress"
        marker.write_text(f"{os.getpid()}\n2026-12-31T15:00:00Z\n")
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            d = au.get()
            self.assertTrue(d["marker"])
            self.assertFalse(d["can_update"])
            self.assertIn("Another update", d["update_reason"])
            marker.write_text("999999\n")  # no such process
            d = au.get()
        self.assertFalse(d["marker"])
        self.assertTrue(d["can_update"])
        spawn.assert_not_called()

    def test_the_marker_is_read_by_line(self):
        marker = self.home / ".hermes-update-in-progress"
        dead, live = 999999, os.getpid()
        cases = {
            f"{dead}\n{live}\n": False,  # line 2 is a start time, even when it equals a live pid
            f"{dead}\n1798733391000000\n": False,  # and it never overflows a pid
            f"{dead}\n1798733391\nct:1798733390.123\n": False,
            f"{dead}\n1798733391\nct:1798733390.123\ndelegate:{live} ct:1798733395.000\n": True,
            f"{live}\n1798733391\n": True,
        }
        for text, held in cases.items():
            with self.subTest(text=text):
                marker.write_text(text)
                self.assertEqual(au.marker_live(), held)

    def test_an_empty_marker_holds_until_it_is_stale(self):
        marker = self.home / ".hermes-update-in-progress"
        marker.write_text("")
        self.assertTrue(au.marker_live())
        old = time.time() - 3600
        os.utime(marker, (old, old))
        self.assertFalse(au.marker_live())

    def test_no_refresh_starts_while_an_update_holds_the_marker(self):
        (self.home / ".hermes-update-in-progress").write_text(f"{os.getpid()}\n")
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.get()
        spawn.assert_not_called()

    def test_a_dead_wrapper_with_no_result_is_lost_not_running(self):
        au._write_json(
            au._run_path(),
            {"state": "running", "started_at": au._iso(), "pid": 999999, "log_offset": 0},
        )
        run = au.run_state()
        self.assertFalse(run["running"])
        self.assertEqual((run["state"], run["ok"]), ("lost", False))
        self.assertIn("without recording a result", run["error"])


SHA_A = "a" * 40
SHA_B = "b" * 40


class StaleCheck(Base):
    """A cached update check is only good for the install it was made against."""

    def checkout(self, head=SHA_A, how="detached"):
        git = self.home / "hermes-agent" / ".git"
        git.mkdir(parents=True, exist_ok=True)
        if how == "detached":
            (git / "HEAD").write_text(head + "\n")
        elif how == "branch":
            (git / "HEAD").write_text("ref: refs/heads/main\n")
            (git / "refs" / "heads").mkdir(parents=True, exist_ok=True)
            (git / "refs" / "heads" / "main").write_text(head + "\n")
        elif how == "packed":
            (git / "HEAD").write_text("ref: refs/heads/main\n")
            (git / "packed-refs").write_text(f"# pack-refs\n{head} refs/heads/main\n")

    def cache(self, version="1.1.2", age_s=3600, **check):
        """A cache whose check was made age_s ago and says an update to 1.2.0 is available."""
        check.setdefault("target", "stable v1.2.0 (0123456789ab)")
        self.write_cache(age_s=age_s, **check)
        cache = au._read_json(au._cache_path())
        cache["version"] = {"line": f"Agent v{version}", "version": version}
        cache["local_at"] = au._iso()
        au._write_json(au._cache_path(), cache)

    def record(self, trigger="update", ago_s=60):
        Path(os.environ["HERMES_AFTER_UPDATE_STATUS"]).write_text(
            json.dumps(
                {
                    "at": au._iso(time.time() - ago_s),
                    "state": "ok",
                    "trigger": trigger,
                    "detail": "",
                    "head": "x",
                }
            )
        )

    def get(self):
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            card = au.get()
        return card, spawn

    def test_a_check_made_before_the_last_update_is_discarded_and_made_again(self):
        self.cache(version="1.1.2", age_s=4 * 3600)  # still says "update available v1.1.2"
        self.record("update", ago_s=600)
        card, spawn = self.get()
        self.assertIsNone(card["check"])
        self.assertIn("before the last update", card["check_discarded"])
        self.assertFalse(card["can_update"])
        self.assertIn("before the last update", card["update_reason"])
        spawn.assert_called_once_with(True)

    def test_a_check_made_after_the_update_is_kept(self):
        self.cache(version="1.1.2", age_s=60, **{"against": {"version": "1.1.2", "head": SHA_A}})
        self.checkout(SHA_A)
        self.record("update", ago_s=600)
        card, spawn = self.get()
        self.assertEqual(card["check"]["state"], "available")
        self.assertIsNone(card["check_discarded"])
        self.assertNotIn(
            mock.call(True), spawn.call_args_list, "no network check for a check that still holds"
        )

    def test_a_check_made_against_another_version_is_discarded(self):
        self.cache(version="1.1.2", age_s=60, against={"version": "0.23.6", "head": SHA_A})
        card, spawn = self.get()
        self.assertIsNone(card["check"])
        self.assertIn("against 0.23.6 and 1.1.2 is installed", card["check_discarded"])
        spawn.assert_called_once_with(True)

    def test_a_check_made_against_another_head_is_discarded(self):
        self.cache(version="0.23.6", age_s=60, against={"version": "0.23.6", "head": SHA_A})
        self.checkout(SHA_B)
        card, spawn = self.get()
        self.assertIsNone(card["check"])
        self.assertIn("checkout changed", card["check_discarded"])
        spawn.assert_called_once_with(True)

    def test_a_check_for_this_head_is_kept_and_an_unreadable_head_never_discards(self):
        self.cache(version="0.23.6", age_s=60, against={"version": "0.23.6", "head": SHA_A})
        self.checkout(SHA_A)
        self.assertEqual(self.get()[0]["check"]["state"], "available")
        os.remove(self.home / "hermes-agent" / ".git" / "HEAD")
        self.assertEqual(self.get()[0]["check"]["state"], "available")

    def test_an_old_check_that_offers_the_installed_release_is_discarded(self):
        # a check cached before it recorded what it was made against, and an update that left no record
        self.cache(version="1.1.2", age_s=60, target="stable v1.1.2 (d8778557d325)")
        card, spawn = self.get()
        self.assertIsNone(card["check"])
        self.assertIn("is the one installed", card["check_discarded"])
        spawn.assert_called_once_with(True)

    def test_a_current_check_that_offers_the_installed_number_is_kept(self):
        # a release re-cut under the same number: discarding it would check again on every read
        self.cache(
            version="1.1.2",
            age_s=60,
            target="stable v1.1.2 (0123456789ab)",
            against={"version": "1.1.2", "head": SHA_A},
        )
        self.checkout(SHA_A)
        card, spawn = self.get()
        self.assertEqual(card["check"]["state"], "available")
        self.assertNotIn(mock.call(True), spawn.call_args_list)

    def test_a_longer_version_is_not_mistaken_for_the_installed_one(self):
        self.cache(version="1.1.2", age_s=60, target="stable v1.1.2.1 (d8778557d325)")
        self.assertEqual(self.get()[0]["check"]["state"], "available")

    def test_a_check_older_than_a_run_started_here_is_discarded(self):
        self.cache(version="1.1.2", age_s=3600)
        au._write_json(
            au._run_path(),
            {"state": "finished", "ok": True, "finished_at": au._iso(time.time() - 600)},
        )
        card, _ = self.get()
        self.assertIsNone(card["check"])

    def test_a_drift_record_is_not_an_update(self):
        self.cache(version="0.23.6", age_s=3600)
        self.record("drift", ago_s=60)
        self.assertEqual(self.get()[0]["check"]["state"], "available")

    def test_a_moved_head_starts_a_local_refresh(self):
        self.cache(version="0.23.6", age_s=60, against={"version": "0.23.6", "head": SHA_A})
        self.checkout(SHA_A)
        au.refresh(network=False)
        self.assertEqual(au.read_cache()["head"], SHA_A)
        self.checkout(SHA_B)
        self.assertEqual(au._stale(au.read_cache(), time.time())[1], True)

    def test_the_new_check_records_what_it_was_made_against_and_is_then_kept(self):
        self.checkout(SHA_A)
        (self.fake_dir / "version.out").write_text("Agent v1.1.2 (2026.12.31)\n")
        (self.fake_dir / "check.out").write_text(CHECK_CURRENT)
        au.refresh(network=True)
        cache = au.read_cache()
        self.assertEqual(cache["check"]["against"], {"version": "1.1.2", "head": SHA_A})
        card, spawn = self.get()
        self.assertEqual(card["check"]["state"], "current")
        spawn.assert_not_called()

    def test_read_head_reads_a_branch_a_packed_ref_a_gitdir_file_and_rejects_junk(self):
        self.checkout(SHA_A, "branch")
        self.assertEqual(au.read_head(), SHA_A)
        (self.home / "hermes-agent" / ".git" / "refs" / "heads" / "main").unlink()
        self.assertIsNone(au.read_head())
        self.checkout(SHA_B, "packed")
        self.assertEqual(au.read_head(), SHA_B)
        git = self.home / "hermes-agent" / ".git"
        moved = self.home / "elsewhere"
        git.rename(moved)
        (self.home / "hermes-agent" / ".git").write_text(f"gitdir: {moved}\n")
        self.assertEqual(au.read_head(), SHA_B)
        (moved / "HEAD").write_text("not a commit\n")
        self.assertIsNone(au.read_head())

    def test_the_button_refuses_a_stale_available_check(self):
        self.cache(version="1.1.2", age_s=4 * 3600)
        self.record("update", ago_s=600)
        with (
            mock.patch.object(au, "_engine_status", return_value=idle()),
            mock.patch.object(au, "_spawn_run") as run,
            mock.patch.object(au, "_spawn_refresh"),
            self.assertRaises(au.UpdateRefused) as e,
        ):
            au.post({"action": "update", "confirm": True})
        self.assertIn("before the last update", str(e.exception))
        run.assert_not_called()

    def test_the_checkout_setting_is_read(self):
        self.checkout(SHA_A)
        (self.home / "hermes-agent").rename(self.home / "source")
        self.assertIsNone(au.read_head())
        os.environ["HERMES_UPDATE_CHECKOUT"] = str(self.home / "source")
        self.assertEqual(au.read_head(), SHA_A)


class Update(Base):
    def post(self, payload, eng=None, cache="available"):
        if cache:
            self.write_cache(cache)
        with (
            mock.patch.object(au, "_engine_status", return_value=eng or idle()),
            mock.patch.object(au, "_spawn_run", return_value=4242) as spawn,
            mock.patch.object(au, "_spawn_refresh"),
        ):
            try:
                return au.post(payload), spawn
            except (ValueError, au.UpdateRefused) as exc:
                return exc, spawn

    def test_without_confirm_is_refused(self):
        for payload in (
            {"action": "update"},
            {"action": "update", "confirm": "yes"},
            {"action": "update", "confirm": False},
        ):
            err, spawn = self.post(payload)
            self.assertIsInstance(err, ValueError)
            spawn.assert_not_called()

    def test_unknown_action_and_bad_payloads_are_refused(self):
        for payload in ({"action": "nuke", "confirm": True}, {}, None, [], "update"):
            err, spawn = self.post(payload)
            self.assertIsInstance(err, ValueError)
            spawn.assert_not_called()

    def test_idle_agent_starts_one_detached_run_and_records_it(self):
        out, spawn = self.post({"action": "update", "confirm": True})
        spawn.assert_called_once_with("ops-center", False)
        self.assertTrue(out["starting"])
        rec = au._read_json(au._run_path())
        self.assertEqual(
            (rec["state"], rec["pid"], rec["by"], rec["anyway"]),
            ("running", 4242, "ops-center", False),
        )
        self.assertEqual(
            rec["command"], "<agent> update --yes --gateway --keep-stash --channel stable"
        )

    def test_a_dry_run_runs_every_check_and_starts_nothing(self):
        out, spawn = self.post({"action": "update", "confirm": True, "dry_run": True})
        spawn.assert_not_called()
        self.assertEqual(out["dry_run"], True)
        self.assertIn("update --yes", out["would_run"])
        self.assertFalse(au._run_path().exists())
        err, spawn = self.post(
            {"action": "update", "confirm": True, "dry_run": True}, busy("Fixture chat")
        )
        self.assertIsInstance(
            err, au.UpdateRefused, "a dry run is refused for the same reasons as the real one"
        )

    def test_busy_agent_is_refused_with_the_list_and_nothing_starts(self):
        err, spawn = self.post(
            {"action": "update", "confirm": True}, busy("Fixture chat", "Fixture cron")
        )
        self.assertIsInstance(err, au.UpdateRefused)
        self.assertEqual((err.status, err.detail["kind"]), (409, "busy"))
        self.assertEqual(len(err.detail["busy"]), 2)
        self.assertIn("Fixture chat", err.detail["busy"][0])
        spawn.assert_not_called()
        self.assertFalse(au._run_path().exists())

    def test_update_anyway_is_the_explicit_second_confirm(self):
        out, spawn = self.post(
            {"action": "update", "confirm": True, "anyway": True}, busy("Fixture chat")
        )
        spawn.assert_called_once_with("ops-center", True)
        self.assertTrue(out["starting"])
        self.assertTrue(au._read_json(au._run_path())["anyway"])

    def test_anyway_must_be_exactly_true(self):
        for anyway in ("true", 1, "yes"):
            err, spawn = self.post(
                {"action": "update", "confirm": True, "anyway": anyway}, busy("x")
            )
            self.assertIsInstance(err, au.UpdateRefused)
            spawn.assert_not_called()

    def test_an_unreadable_engine_counts_as_busy(self):
        eng = {"safe": False, "busy": [], "error": "gateway health unreadable"}
        err, spawn = self.post({"action": "update", "confirm": True}, eng)
        self.assertIsInstance(err, au.UpdateRefused)
        self.assertTrue(err.detail["unreadable"])
        self.assertIn("could not be read", str(err))
        spawn.assert_not_called()
        out, spawn = self.post({"action": "update", "confirm": True, "anyway": True}, eng)
        spawn.assert_called_once()

    def test_an_engine_that_raises_counts_as_unreadable(self):
        self.write_cache()
        with (
            mock.patch.object(au, "_engine_status", side_effect=RuntimeError("boom")),
            mock.patch.object(au, "_spawn_run", return_value=1) as spawn,
            self.assertRaises(au.UpdateRefused) as ctx,
        ):
            au.post({"action": "update", "confirm": True})
        self.assertTrue(ctx.exception.detail["unreadable"])
        spawn.assert_not_called()

    def test_with_no_restart_script_the_engine_is_unreadable_not_idle(self):
        os.environ.pop("OPSCENTER_RUNTIME_RESTART_SCRIPT", None)
        st = au._engine_status()
        self.assertTrue(st["error"])
        self.assertFalse(st["safe"])

    def test_the_engine_status_comes_from_the_restart_script_read_live(self):
        script = self.tmp / "restart.py"
        script.write_text("def status():\n    return {'safe': True, 'busy': [], 'running': None}\n")
        os.environ["OPSCENTER_RUNTIME_RESTART_SCRIPT"] = str(script)
        import runtime_restart

        runtime_restart._mod.update(path=None, obj=None)
        self.addCleanup(runtime_restart._mod.update, path=None, obj=None)
        st = au._engine_status()
        self.assertTrue(st["safe"])
        self.assertFalse(st.get("error"))

    def test_a_restart_or_compaction_in_progress_has_no_override(self):
        eng = dict(idle(), running={"since": "2026-12-31T15:00:00Z", "kind": "compaction"})
        err, spawn = self.post({"action": "update", "confirm": True, "anyway": True}, eng)
        self.assertEqual((err.status, err.detail["kind"]), (409, "restart"))
        spawn.assert_not_called()

    def test_one_at_a_time_marker_and_own_run_have_no_override(self):
        marker = self.home / ".hermes-update-in-progress"
        marker.write_text(f"{os.getpid()}\n")
        err, spawn = self.post({"action": "update", "confirm": True, "anyway": True})
        self.assertEqual(err.detail["kind"], "running")
        spawn.assert_not_called()
        marker.unlink()
        au._write_json(
            au._run_path(),
            {"state": "running", "started_at": au._iso(), "pid": os.getpid(), "log_offset": 0},
        )
        err, spawn = self.post({"action": "update", "confirm": True, "anyway": True})
        self.assertEqual(err.detail["kind"], "running")
        spawn.assert_not_called()

    def test_a_cached_verdict_that_is_not_available_has_no_override(self):
        for state in ("failed", "current", "ahead", "held"):
            err, spawn = self.post(
                {"action": "update", "confirm": True, "anyway": True}, cache=state
            )
            self.assertEqual(err.detail["kind"], "not_available", state)
            spawn.assert_not_called()
        err, spawn = self.post({"action": "update", "confirm": True}, cache=None)
        self.assertEqual(err.detail["kind"], "not_available")

    def test_a_finished_run_does_not_block_the_next_one(self):
        au._write_json(
            au._run_path(),
            {"state": "finished", "ok": True, "pid": 1, "exit_code": 0, "started_at": au._iso()},
        )
        out, spawn = self.post({"action": "update", "confirm": True})
        spawn.assert_called_once()
        self.assertEqual(au._read_json(au._run_path())["state"], "running")

    def test_a_missing_agent_binary_is_refused(self):
        os.environ["OPSCENTER_AGENT_UPDATE_BIN"] = str(self.tmp / "nope")
        err, spawn = self.post({"action": "update", "confirm": True})
        self.assertIsInstance(err, au.UpdateRefused)
        self.assertEqual(err.status, 501)
        spawn.assert_not_called()

    def test_the_wrapper_is_started_detached_with_the_log_as_its_output(self):
        with mock.patch.object(au.subprocess, "Popen") as popen:
            popen.return_value.pid = 777
            self.assertEqual(au._spawn_run("ops-center", False), 777)
        args, kwargs = popen.call_args
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(args[0][1:3], [os.path.abspath(au.__file__), "run"])
        self.assertTrue(au._log_path().exists())

    def test_check_now_starts_a_refresh_and_refuses_during_an_update(self):
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            out = au.post({"action": "check"})
        spawn.assert_called_once_with(True)
        self.assertTrue(out["refreshing"])
        (self.home / ".hermes-update-in-progress").write_text(f"{os.getpid()}\n")
        with mock.patch.object(au, "_spawn_refresh") as spawn, self.assertRaises(ValueError):
            au.post({"action": "check"})
        spawn.assert_not_called()

    def test_check_now_while_a_check_runs_starts_no_second_one(self):
        with mock.patch.object(au, "_spawn_refresh") as spawn:
            au.post({"action": "check"})
            au.post({"action": "check"})
        spawn.assert_called_once()


class WrapperEndToEnd(Base):
    """The real wrapper process with the fake agent. The only place a subprocess is started for real."""

    def wait_done(self, seconds=30):
        end = time.time() + seconds
        while time.time() < end:
            run = au.run_state()
            if run and not run["running"]:
                return run
            time.sleep(0.1)
        self.fail(f"the wrapper did not finish: {au.run_state()!r}")

    def start(self):
        self.write_cache()
        with (
            mock.patch.object(au, "_engine_status", return_value=idle()),
            mock.patch.object(au, "_spawn_refresh"),
        ):
            return au.post({"action": "update", "confirm": True})

    def test_a_good_update_runs_the_exact_command_logs_and_records_exit_zero(self):
        (self.fake_dir / "check.out").write_text(CHECK_CURRENT)
        out = self.start()
        self.assertTrue(out["starting"])
        run = self.wait_done()
        self.assertEqual((run["state"], run["ok"], run["exit_code"]), ("finished", True, 0))
        update_calls = [c for c in self.calls() if c.startswith("update --yes")]
        self.assertEqual(update_calls, ["update --yes --gateway --keep-stash --channel stable"])
        self.assertIn("Updating the agent", run["log_tail"])
        self.assertIn("update finished, exit code 0", run["log_tail"])
        end = time.time() + 20
        while time.time() < end and au.read_cache().get("check", {}).get("state") != "current":
            time.sleep(0.1)
        self.assertEqual(au.read_cache()["check"]["state"], "current")
        self.assertFalse((self.home / ".hermes-update-in-progress").exists())

    def test_a_failed_update_records_its_exit_code(self):
        (self.fake_dir / "update.rc").write_text("3")
        self.start()
        run = self.wait_done()
        self.assertEqual((run["ok"], run["exit_code"]), (False, 3))
        self.assertIn("exit code 3", run["log_tail"])

    def test_a_second_press_during_a_run_is_refused(self):
        (self.fake_dir / "update.sleep").write_text("3")
        self.start()
        end = time.time() + 10
        while time.time() < end and not (self.home / ".hermes-update-in-progress").exists():
            time.sleep(0.05)
        d = au.get()
        self.assertTrue(d["run"]["running"])
        self.assertTrue(d["marker"])
        self.assertFalse(d["can_update"])
        with (
            mock.patch.object(au, "_engine_status", return_value=idle()),
            self.assertRaises(au.UpdateRefused) as ctx,
        ):
            au.post({"action": "update", "confirm": True, "anyway": True})
        self.assertEqual(ctx.exception.detail["kind"], "running")
        self.assertEqual(len([c for c in self.calls() if c.startswith("update --yes")]), 1)
        self.assertTrue(self.wait_done()["ok"])

    def test_a_log_from_an_earlier_run_is_not_shown_as_this_run(self):
        au._log_path().parent.mkdir(parents=True, exist_ok=True)
        au._log_path().write_text("old run line\n")
        self.start()
        self.assertNotIn("old run line", self.wait_done()["log_tail"])

    def test_the_wrapper_survives_the_parent_by_running_in_its_own_session(self):
        (self.fake_dir / "update.sleep").write_text("2")
        self.start()
        pid = au._read_json(au._run_path())["pid"]
        self.assertEqual(
            os.getsid(pid),
            pid,
            "the wrapper leads its own session, so a server restart does not reach it",
        )
        self.wait_done()


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.reg = registry.Registry()
        au.register(self.reg)

    def call(self, method, payload=None, headers=None):
        route, _ = self.reg.match(method, "/api/agent-update")
        self.assertIsNotNone(route, method)
        return route.handler(
            registry.Request(method, "/api/agent-update", body=payload, headers=headers or {})
        )

    def test_two_routes_and_no_background_task(self):
        self.assertEqual(
            self.reg.paths(), [("GET", "/api/agent-update"), ("POST", "/api/agent-update")]
        )
        self.assertEqual(self.reg.background, [])
        self.assertEqual({r.kind for r in self.reg.routes}, {"read", "write"})

    def test_get_answers_the_card(self):
        self.write_cache()
        with mock.patch.object(au, "_spawn_refresh"):
            d = self.call("GET")
        self.assertEqual((d["channel"], d["can_update"]), ("stable", True))

    def test_a_refusal_is_a_409_with_the_list(self):
        self.write_cache()
        with (
            mock.patch.object(au, "_engine_status", return_value=busy("Fixture chat")),
            mock.patch.object(au, "_spawn_run") as spawn,
        ):
            code, body = self.call("POST", {"action": "update", "confirm": True})
        self.assertEqual(
            (code, body["kind"], body["busy"]), (409, "busy", ["session: Fixture chat"])
        )
        self.assertIn("busy", body["error"])
        spawn.assert_not_called()

    def test_a_request_through_a_proxy_is_refused_before_anything_runs(self):
        self.write_cache()
        with (
            mock.patch.object(au, "_engine_status", return_value=idle()) as eng,
            mock.patch.object(au, "_spawn_run") as spawn,
        ):
            code, body = self.call(
                "POST", {"action": "update", "confirm": True}, {"X-Forwarded-For": "10.0.0.9"}
            )
        self.assertEqual((code, body["kind"]), (403, "proxy"))
        eng.assert_not_called()
        spawn.assert_not_called()

    def test_bad_input_raises_a_value_error_the_registry_maps_to_400(self):
        with self.assertRaises(ValueError):
            self.call("POST", {"action": "nuke"})


class Off(unittest.TestCase):
    def test_importing_and_registering_create_no_file(self):
        tmp = Path(tempfile.mkdtemp(prefix="agent-update-off-"))
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ["OPSCENTER_STATE_DIR"] = str(tmp / "state")
        os.environ["OPSCENTER_AGENT_HOME"] = str(tmp / "home")
        os.environ.pop("OPSCENTER_AGENT_UPDATE", None)
        os.environ.pop("OPSCENTER_AGENT_UPDATE_DIR", None)
        self.assertFalse(au.enabled())
        au.register(registry.Registry())
        self.assertEqual(list(tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
