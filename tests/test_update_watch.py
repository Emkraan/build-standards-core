import datetime as dt
import os
import subprocess
import sys
import unittest

from support import ROOT, Work, load

apply_setup = load("apply_setup_update_watch", "hermes/apply_setup.py")
WATCH = ROOT / "hermes" / "update-watch" / "hermes_update_watch.py"
w = load("hermes_update_watch", "hermes/update-watch/hermes_update_watch.py")

NOW = dt.datetime(2026, 12, 1, 15, 0, 0, tzinfo=dt.timezone.utc)
MARK = "\u2717"


def run_lines(day, hour, code, refusal=True):
    """One hand-off as the Desktop script logs it, ending in the exit-code line."""
    month, d = day
    at = f"2026-{month:02d}-{d:02d}T{hour:02d}:00"
    lines = [
        f"{at}:02-0500 adopted the Desktop's update marker (desktop pid 1 -> 2, run desk-x)",
        f"{at}:02-0500 hand-off start: root=/x branch=main",
        f"{at}:07-0500 running: hermes update --yes --gateway --keep-stash --branch main",
    ]
    if code == 2 and refusal:
        lines += [
            f"{MARK} Another Hermes update is already running (started 6s ago, process 3095).",
            "",
            "  Running two at once would corrupt the install.",
        ]
    lines.append(f"{at}:08-0500 hermes update exit code: {code}")
    return lines


class HandoffCheck(unittest.TestCase):
    def test_a_good_newest_run_is_silent(self):
        lines = run_lines((11, 10), 15, 2) + run_lines((12, 1), 9, 0)
        self.assertEqual(w.check_handoff(lines, NOW), (True, ""))

    def test_an_empty_log_is_healthy(self):
        self.assertEqual(w.check_handoff([], NOW), (True, ""))

    def test_a_failed_newest_run_fails_with_the_cause_the_streak_and_the_last_good(self):
        lines = run_lines((10, 6), 13, 0)
        for day in ((10, 9), (10, 17), (11, 10), (12, 1)):
            lines += run_lines(day, 9, 2)
        ok, msg = w.check_handoff(lines, NOW)
        self.assertFalse(ok)
        self.assertIn("exit code 2", msg)
        self.assertIn("Failed hand-offs in a row: 4.", msg)
        self.assertIn("Another Hermes update is already running", msg)
        self.assertIn("2026-10-06", msg)

    def test_a_failure_with_no_good_run_in_the_tail_says_so(self):
        ok, msg = w.check_handoff(run_lines((12, 1), 9, 2), NOW)
        self.assertFalse(ok)
        self.assertIn("Last good one: none in the log tail.", msg)

    def test_a_failure_followed_by_a_good_run_does_not_fail(self):
        lines = run_lines((12, 1), 9, 2) + run_lines((12, 1), 10, 0)
        self.assertTrue(w.check_handoff(lines, NOW)[0])

    def test_the_cause_never_reaches_into_the_run_before(self):
        lines = run_lines((11, 10), 15, 2) + run_lines((12, 1), 9, 2, refusal=False)
        ok, msg = w.check_handoff(lines, NOW)
        self.assertFalse(ok)
        self.assertNotIn("What it printed:", msg)

    def test_a_tail_that_starts_mid_run_still_reports_the_failure(self):
        tail = [
            "  Running two at once would corrupt the install.",
            "2026-12-01T09:12:06-0500 hermes update exit code: 2",
        ]
        ok, msg = w.check_handoff(tail, NOW)
        self.assertFalse(ok)
        self.assertIn("exit code 2", msg)

    def test_a_run_still_open_inside_the_window_is_not_a_failure(self):
        lines = run_lines((12, 1), 9, 0)[:-1]  # started 09:00 -0500 = 14:00 UTC, now is 15:00 UTC
        self.assertEqual(w.check_handoff(lines, NOW), (True, ""))

    def test_a_run_open_past_the_window_is_stuck(self):
        lines = run_lines((12, 1), 6, 0)[:-1]  # started 11:00 UTC, four hours before now
        ok, msg = w.check_handoff(lines, NOW)
        self.assertFalse(ok)
        self.assertIn("never reported an exit code", msg)

    def test_the_message_is_ascii_and_has_no_semicolon(self):
        ok, msg = w.check_handoff(run_lines((12, 1), 9, 2), NOW)
        self.assertTrue(all(ord(c) < 128 for c in msg))
        self.assertNotIn(";", msg)


class BehindCheck(unittest.TestCase):
    def test_a_recent_commit_is_silent(self):
        self.assertEqual(w.check_behind(NOW - dt.timedelta(days=3), None, NOW), (True, ""))

    def test_a_commit_past_the_limit_fails(self):
        ok, msg = w.check_behind(NOW - dt.timedelta(days=56), None, NOW)
        self.assertFalse(ok)
        self.assertIn("56 days behind", msg)

    def test_an_unreadable_commit_time_fails_closed(self):
        ok, msg = w.check_behind(None, "not a git repository", NOW)
        self.assertFalse(ok)
        self.assertIn("cannot read the current commit time", msg)


def make_repo(root, days_old):
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_old)).strftime(
        "%Y-%m-%dT%H:%M:%S+0000"
    )
    env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    cfg = ["-c", "user.name=t", "-c", "user.email=noreply"]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), *cfg, "commit", "-q", "--allow-empty", "-m", "x"],
        check=True,
        env=env,
    )


class EntryPoint(Work):
    def run_watch(self, log_text, repo_days, log_is_dir=False):
        repo = self.dir / "repo"
        make_repo(repo, repo_days)
        log = self.dir / "handoff.log"
        if log_is_dir:
            log.mkdir()
        elif log_text is not None:
            log.write_text(log_text, encoding="utf-8")
        env = dict(os.environ, HERMES_UPDATE_HANDOFF_LOG=str(log), HERMES_UPDATE_CHECKOUT=str(repo))
        return subprocess.run(
            [sys.executable, str(WATCH)], capture_output=True, text=True, env=env, timeout=60
        )

    def test_healthy_prints_nothing_and_exits_zero(self):
        good = "\n".join(run_lines((12, 1), 9, 0)) + "\n"
        res = self.run_watch(good, 2)
        self.assertEqual((res.returncode, res.stdout), (0, ""))

    def test_a_missing_log_on_a_fresh_install_is_healthy(self):
        res = self.run_watch(None, 2)
        self.assertEqual((res.returncode, res.stdout), (0, ""))

    def test_a_failed_hand_off_exits_one_with_the_reason(self):
        bad = "\n".join(run_lines((12, 1), 9, 2)) + "\n"
        res = self.run_watch(bad, 2)
        self.assertEqual(res.returncode, 1)
        self.assertIn("exit code 2", res.stdout)

    def test_an_old_checkout_exits_one(self):
        good = "\n".join(run_lines((12, 1), 9, 0)) + "\n"
        res = self.run_watch(good, 30)
        self.assertEqual(res.returncode, 1)
        self.assertIn("days behind", res.stdout)

    def test_both_problems_are_reported_together(self):
        bad = "\n".join(run_lines((12, 1), 9, 2)) + "\n"
        res = self.run_watch(bad, 30)
        self.assertEqual(res.returncode, 1)
        self.assertIn("exit code 2", res.stdout)
        self.assertIn("days behind", res.stdout)

    def test_an_unreadable_log_fails_closed(self):
        res = self.run_watch(None, 2, log_is_dir=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("cannot read the hand-off log", res.stdout)


class InstallJob(Work):
    """apply_setup.ensure_update_watch against a scratch agent home and a fake hermes CLI."""

    def setup_for(self, apply, listing=""):
        s = apply_setup.Setup(self.dir, apply=apply, binaries=False)
        self.calls = []

        def fake_run(cmd):
            self.calls.append(cmd)
            if cmd[:3] == ["hermes", "cron", "list"]:
                return 0, listing
            return 0, ""

        s.run = fake_run
        return s

    def created(self):
        return [c for c in self.calls if c[:3] == ["hermes", "cron", "create"]]

    def test_installs_the_script_and_creates_one_no_agent_job(self):
        s = self.setup_for(True)
        s.ensure_update_watch()
        self.assertEqual(
            (self.dir / "scripts" / "hermes_update_watch.py").read_text(encoding="utf8"),
            WATCH.read_text(encoding="utf8"),
        )
        made = self.created()
        self.assertEqual(len(made), 1)
        self.assertIn("--no-agent", made[0])
        self.assertEqual(made[0][made[0].index("--script") + 1], "hermes_update_watch.py")
        self.assertEqual(s.missing, [])
        self.assertEqual(len(s.changed), 2)

    def test_a_job_that_already_runs_the_script_is_left_alone_under_any_name(self):
        listing = (
            "  abc [active]\n    Name:      my own name\n    Script:    hermes_update_watch.py\n"
        )
        s = self.setup_for(True, listing)
        s.ensure_update_watch()
        self.assertEqual(self.created(), [])

    def test_a_second_run_changes_nothing(self):
        s = self.setup_for(True)
        s.ensure_update_watch()
        listing = "  abc [active]\n    Script:    hermes_update_watch.py\n"
        s2 = self.setup_for(True, listing)
        s2.ensure_update_watch()
        self.assertEqual((s2.changed, s2.missing, self.created()), ([], [], []))

    def test_check_mode_reports_and_writes_nothing(self):
        s = self.setup_for(False)
        s.ensure_update_watch()
        self.assertFalse((self.dir / "scripts").exists())
        self.assertEqual(self.created(), [])
        self.assertEqual(s.missing, ["update watch script is absent", "update watch job is absent"])

    def test_a_stale_script_is_replaced(self):
        (self.dir / "scripts").mkdir()
        (self.dir / "scripts" / "hermes_update_watch.py").write_text("old\n", encoding="utf8")
        s = self.setup_for(True, "    Script:    hermes_update_watch.py\n")
        s.ensure_update_watch()
        self.assertEqual(
            (self.dir / "scripts" / "hermes_update_watch.py").read_text(encoding="utf8"),
            WATCH.read_text(encoding="utf8"),
        )

    def test_a_cron_list_failure_is_reported_not_guessed(self):
        s = apply_setup.Setup(self.dir, apply=True, binaries=False)
        s.run = lambda cmd: (1, "boom")
        s.ensure_update_watch()
        self.assertTrue(any("cron list failed" in m for m in s.missing))


if __name__ == "__main__":
    unittest.main()
