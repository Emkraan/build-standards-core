#!/usr/bin/env python3
"""Tests for deadline_reminder.py: the date phases, the zone day, the check states and the read throttle, the
in-place update, the self-closing, and the rule that the module makes no outward call of its own. A scratch
automation store and a fake check, no network."""

from __future__ import annotations

import ast
import datetime as dt
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODULES = ("paths", "automation_actions", "deadline_reminder")
ZONE = "America/New_York"
DEADLINE = dt.date(2027, 1, 31)


def at(day, hour=15):
    """A UTC moment. 15:00 UTC is 10 or 11 AM on the same day in New York."""
    y, m, d = (int(x) for x in day.split("-"))
    return dt.datetime(y, m, d, hour, 0, tzinfo=dt.timezone.utc)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self._env = {k: os.environ.get(k) for k in ("OPSCENTER_ROOT", "OPSCENTER_STATE_DIR")}
        self._mods = {m: sys.modules.get(m) for m in MODULES}
        os.environ["OPSCENTER_ROOT"] = str(root)
        os.environ["OPSCENTER_STATE_DIR"] = str(root / "state")
        for name in MODULES:
            sys.modules.pop(name, None)
        self.aa = importlib.import_module("automation_actions")
        self.dr = importlib.import_module("deadline_reminder")
        self.root = root
        self.reads = 0
        self.answer = {"state": "pending", "detail": "the build carries no tag yet", "ref": "run 7"}

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for name, mod in self._mods.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.tmp.cleanup()

    def fresh(self):
        """A new scratch store and a clean import, for a test that loops over cases."""
        self.tearDown()
        self.setUp()

    def check(self):
        self.reads += 1
        return dict(self.answer)

    def reminder(self, **kw):
        base = dict(
            item_id="tagged-build-due",
            subject="The tagged build",
            deadline=DEADLINE,
            zone=ZONE,
            owner="Owner",
            source="Tagged build reminder",
            consequence="After the deadline the check goes red.",
            todo="Ask the build owner for a tagged build, then roll it out.",
            refs=["REF-1"],
            links=[{"label": "Runs", "url": "https://example.invalid/runs"}],
            check=self.check,
            cache_path=self.root / "cache.json",
        )
        base.update(kw)
        return self.dr.Reminder(**base)

    def sync(self, day, hour=15, dry_run=False, **kw):
        return self.dr.sync(self.reminder(**kw), now=at(day, hour), dry_run=dry_run)

    def item(self, item_id="tagged-build-due"):
        return self.aa._load()["items"].get(item_id)

    def board(self):
        return [i for i in self.aa.action_items() if i["key"] == "auto-tagged-build-due"]


class Phases(Base):
    def test_phase_boundaries(self):
        d = dt.date.fromisoformat
        expect = {
            "2026-12-17": "hidden",
            "2027-01-09": "hidden",
            "2027-01-10": "early",  # 21 days before the deadline
            "2027-01-23": "early",
            "2027-01-24": "urgent",  # 7 days before
            "2027-01-31": "urgent",  # the deadline day is the last warning day
            "2027-02-01": "overdue",
            "2027-03-15": "overdue",
        }
        for day, want in expect.items():
            self.assertEqual(self.dr.phase(d(day), DEADLINE, 21, 7), want, day)

    def test_the_windows_are_parameters(self):
        d = dt.date.fromisoformat
        self.assertEqual(self.dr.phase(d("2027-01-20"), DEADLINE, 10, 3), "hidden")
        self.assertEqual(self.dr.phase(d("2027-01-21"), DEADLINE, 10, 3), "early")
        self.assertEqual(self.dr.phase(d("2027-01-28"), DEADLINE, 10, 3), "urgent")
        self.assertEqual(self.dr.phase(d("2027-01-28"), DEADLINE, 10, 0), "early")
        self.assertEqual(self.dr.phase(d("2027-01-31"), DEADLINE, 10, 0), "urgent")

    def test_a_bad_configuration_is_refused(self):
        with self.assertRaises(ValueError):
            self.reminder(lead_days=3, urgent_days=7)
        with self.assertRaises(ValueError):
            self.reminder(urgent_days=-1)
        with self.assertRaises(ValueError):
            self.reminder(deadline=dt.datetime(2027, 1, 31, 12, 0))
        with self.assertRaises(ValueError):
            self.reminder(deadline="2027-01-31")

    def test_the_zone_day_decides_not_the_utc_day(self):
        # 2027-01-10 03:00 UTC is still 10 PM on the 9th in New York
        late = dt.datetime(2027, 1, 10, 3, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(self.dr.sync(self.reminder(), now=late)["phase"], "hidden")
        morning = dt.datetime(2027, 1, 10, 6, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(self.dr.sync(self.reminder(), now=morning)["phase"], "early")
        # the same moments in UTC are the 10th both times
        self.assertEqual(self.dr.local_today(late, "UTC"), dt.date(2027, 1, 10))
        self.assertEqual(self.dr.local_today(late, ZONE), dt.date(2027, 1, 9))

    def test_an_unknown_zone_is_an_error_not_utc(self):
        with self.assertRaises(ValueError):
            self.dr.local_today(at("2027-01-12"), "Nowhere/Land")
        with self.assertRaises(ValueError):
            self.dr.local_today(dt.datetime(2027, 1, 12, 12, 0), "UTC")  # naive moment


class Raising(Base):
    def test_before_the_window_nothing_is_raised_and_the_check_is_not_called(self):
        out = self.sync("2027-01-09", hour=23)
        self.assertEqual((out["phase"], out["action"]), ("hidden", "none"))
        self.assertEqual(self.reads, 0)
        self.assertIsNone(self.item())
        self.assertEqual(self.board(), [])
        self.assertFalse((self.root / "cache.json").exists())

    def test_inside_the_window_it_shows_with_the_deadline_and_a_medium_priority(self):
        out = self.sync("2027-01-10")
        self.assertEqual(out["action"], "raise")
        (card,) = self.board()
        self.assertEqual(card["priority"], "medium")
        self.assertEqual(card["owner"], "Owner")
        self.assertEqual(card["title"], "The tagged build is due 2027-01-31")
        self.assertIn("21 days left", card["why"])
        self.assertIn("After the deadline the check goes red.", card["why"])
        self.assertIn("the build carries no tag yet", card["why"])
        self.assertIn("tagged build, then roll it out", card["action"])
        self.assertEqual(card["refs"], ["REF-1"])
        self.assertEqual(card["links"][0]["label"], "Runs")
        self.assertEqual(card["sources"], ["Automation", "Tagged build reminder"])

    def test_it_turns_urgent_in_place_and_keeps_its_first_raised_time(self):
        self.sync("2027-01-23")
        first = self.item()
        out = self.sync("2027-01-24")
        self.assertEqual(out["action"], "update")
        again = self.item()
        self.assertEqual(again["priority"], "high")
        self.assertIn("7 days left", again["why"])
        self.assertEqual(again["raised_at"], first["raised_at"])
        self.assertEqual(len(self.board()), 1)

    def test_deadline_day_is_urgent_and_the_day_after_is_overdue_and_critical(self):
        self.sync("2027-01-31")
        self.assertEqual(self.item()["priority"], "high")
        self.assertIn("0 days left", self.item()["why"])
        self.assertEqual(self.sync("2027-02-01")["action"], "update")
        late = self.item()
        self.assertEqual(late["priority"], "critical")
        self.assertEqual(late["title"], "The tagged build is overdue")
        self.assertIn("1 day ago", late["why"])
        self.sync("2027-02-03")
        self.assertIn("3 days ago", self.item()["why"])

    def test_a_second_sync_the_same_day_writes_nothing(self):
        self.sync("2027-01-12")
        stamp = self.item()["updated_at"]
        self.assertEqual(self.sync("2027-01-12", hour=20)["action"], "none")
        self.assertEqual(self.item()["updated_at"], stamp)

    def test_a_changed_priority_alone_updates_the_item(self):
        self.sync("2027-01-12", urgent_days=0)
        self.assertEqual(self.item()["priority"], "medium")
        # same text for the day, a different window turns the same day urgent
        out = self.sync("2027-01-12", urgent_days=21)
        self.assertEqual(out["action"], "update")
        self.assertEqual(self.item()["priority"], "high")

    def test_text_with_non_ascii_does_not_rewrite_the_item_every_run(self):
        kw = dict(consequence="Users are blocked \u2014 hard.")
        self.sync("2027-01-12", **kw)
        self.assertEqual(self.sync("2027-01-12", hour=20, **kw)["action"], "none")
        self.assertTrue(all(ord(c) < 128 for c in self.item()["why"]))

    def test_dry_run_writes_neither_the_item_nor_the_cache(self):
        out = self.sync("2027-01-25", dry_run=True)
        self.assertEqual(out["action"], "raise")
        self.assertEqual(out["card"]["priority"], "high")
        self.assertIsNone(self.item())
        self.assertFalse((self.root / "cache.json").exists())

    def test_an_item_open_outside_the_window_is_closed(self):
        self.sync("2027-01-12")
        out = self.sync("2027-01-12", deadline=dt.date(2027, 6, 30))  # the deadline moved out
        self.assertEqual((out["phase"], out["action"]), ("hidden", "close"))
        self.assertEqual(self.board(), [])
        self.assertEqual(self.item()["closed"]["reason"], "Outside the reminder window.")

    def test_a_custom_card_replaces_the_default_words_and_keeps_the_priority_map(self):
        def card(rem, ph, today, check):
            return {"title": f"custom {ph}", "why": "w", "action": "a", "refs": ["X-9"]}

        self.sync("2027-01-25", card=card)
        entry = self.item()
        self.assertEqual(
            (entry["title"], entry["priority"], entry["refs"]), ("custom urgent", "high", ["X-9"])
        )

    def test_no_check_keeps_the_item_until_the_owner_resolves_it(self):
        out = self.sync("2027-01-12", check=None)
        self.assertEqual(out["action"], "raise")
        self.assertEqual(out["check"]["state"], "pending")
        self.assertIn("the check has not been read", self.item()["why"])

    def test_the_item_has_no_button_approve_or_draft(self):
        self.sync("2027-01-26")
        for k in ("actions", "approve", "draft"):
            self.assertNotIn(k, self.item())


class CheckStates(Base):
    def test_done_closes_an_open_item_in_any_phase(self):
        for day in ("2027-01-12", "2027-01-26", "2027-02-10"):
            self.fresh()
            self.sync(day)
            self.assertEqual(len(self.board()), 1, day)
            self.answer = {"state": "done", "detail": "all good", "ref": None}
            out = self.sync(day, hour=20)  # past the half hour throttle
            self.assertEqual(out["action"], "close", day)
            self.assertEqual(self.board(), [], day)
            self.assertEqual(self.item()["closed"]["reason"], "The check reports the work done.")

    def test_done_before_it_ever_showed_raises_nothing(self):
        self.answer = {"state": "done", "detail": "", "ref": None}
        out = self.sync("2027-01-15")
        self.assertEqual(out["action"], "none")
        self.assertIsNone(self.item())

    def test_unread_keeps_the_date_reminder_and_never_closes_it(self):
        self.sync("2027-01-26")
        self.answer = {"state": "unread", "detail": "the source could not be read", "ref": None}
        out = self.sync("2027-01-26", hour=20)
        self.assertEqual(out["action"], "update")
        (card,) = self.board()
        self.assertIn("the source could not be read", card["why"])

    def test_an_exception_a_wrong_shape_and_an_unknown_state_are_unread_never_done(self):
        def boom():
            raise RuntimeError("secret detail that must not leak")

        for check in (
            boom,
            lambda: None,
            lambda: "done",
            lambda: {"state": "finished"},
            lambda: {},
        ):
            self.fresh()
            self.sync("2027-01-26")
            out = self.sync("2027-01-26", hour=20, check=check)
            self.assertEqual(out["check"]["state"], "unread")
            self.assertEqual(len(self.board()), 1)
        self.fresh()
        self.sync("2027-01-27", check=boom)
        self.assertIn("RuntimeError", self.item()["why"])
        self.assertNotIn("secret detail", self.item()["why"])

    def test_a_regression_after_done_raises_it_again(self):
        self.sync("2027-01-26")
        self.answer = {"state": "done", "detail": "", "ref": None}
        self.sync("2027-01-26", hour=20)
        self.assertEqual(self.board(), [])
        self.answer = {"state": "pending", "detail": "a new untagged build", "ref": None}
        self.assertEqual(self.sync("2027-01-27")["action"], "raise")
        self.assertEqual(len(self.board()), 1)

    def test_the_read_is_throttled_to_one_per_interval(self):
        now = at("2027-01-12")
        rem = self.reminder()
        self.dr.sync(rem, now=now)
        self.dr.sync(rem, now=now + dt.timedelta(minutes=10))
        self.assertEqual(self.reads, 1)
        self.dr.sync(rem, now=now + dt.timedelta(minutes=31))
        self.assertEqual(self.reads, 2)

    def test_an_unread_answer_is_retried_sooner(self):
        now = at("2027-01-12")
        rem = self.reminder()
        self.answer = {"state": "unread", "detail": "", "ref": None}
        self.dr.sync(rem, now=now)
        self.dr.sync(rem, now=now + dt.timedelta(minutes=5))
        self.assertEqual(self.reads, 1)
        self.answer = {"state": "done", "detail": "", "ref": None}
        self.dr.sync(rem, now=now + dt.timedelta(minutes=11))
        self.assertEqual(self.reads, 2)

    def test_the_intervals_are_parameters(self):
        now = at("2027-01-12")
        rem = self.reminder(read_every_s=60)
        self.dr.sync(rem, now=now)
        self.dr.sync(rem, now=now + dt.timedelta(seconds=90))
        self.assertEqual(self.reads, 2)

    def test_a_clock_that_went_back_and_a_damaged_cache_trigger_a_fresh_read(self):
        rem = self.reminder()
        self.dr.sync(rem, now=at("2027-01-12", 20))
        self.assertEqual(self.reads, 1)
        self.dr.sync(rem, now=at("2027-01-12", 15))  # the cache is newer than now
        self.assertEqual(self.reads, 2)
        (self.root / "cache.json").write_text("{not json")
        self.dr.sync(rem, now=at("2027-01-12", 15))
        self.assertEqual(self.reads, 3)

    def test_the_default_cache_lives_in_the_dashboard_folder_per_item(self):
        rem = self.reminder(cache_path=None)
        self.dr.sync(rem, now=at("2027-01-12"))
        cache = Path(self.dr._cache_file(rem))
        self.assertTrue(cache.is_file())
        self.assertEqual(cache.name, "deadline-reminder-tagged-build-due.json")
        self.assertEqual(cache.parent.name, "dashboard")
        self.assertTrue(str(cache).startswith(str(self.root)))

    def test_two_reminders_keep_separate_items_and_caches(self):
        a = self.reminder(cache_path=None)
        b = self.reminder(cache_path=None, item_id="other-thing-due", subject="Other thing")
        self.dr.sync(a, now=at("2027-01-12"))
        self.dr.sync(b, now=at("2027-01-12"))
        self.assertEqual(self.reads, 2)
        self.assertEqual(sorted(self.aa._load()["items"]), ["other-thing-due", "tagged-build-due"])


class Safety(Base):
    def test_the_module_imports_nothing_that_can_reach_out(self):
        tree = ast.parse((HERE / "deadline_reminder.py").read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add((node.module or "").split(".")[0])
        for bad in (
            "subprocess",
            "socket",
            "urllib",
            "http",
            "requests",
            "ssl",
            "smtplib",
            "ftplib",
        ):
            self.assertNotIn(bad, names, bad)

    def test_text_is_ascii_without_semicolons_or_dashes(self):
        self.sync("2027-02-02")
        (card,) = self.board()
        text = " ".join(str(card[k]) for k in ("title", "why", "action"))
        self.assertTrue(all(ord(c) < 128 for c in text))
        for bad in (";", "\u2014", "\u2013"):
            self.assertNotIn(bad, text)

    def test_the_module_reads_no_environment_setting(self):
        src = (HERE / "deadline_reminder.py").read_text(encoding="utf-8")
        code = src.split('"""', 2)[2]
        self.assertNotIn("os.environ", code)
        self.assertNotIn("getenv", code)


if __name__ == "__main__":
    unittest.main()
