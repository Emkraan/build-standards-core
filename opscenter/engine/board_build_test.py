"""The board composer: fingerprints, freeze status, monitors, the contract check, plug-in items, the team away
strip and the data files it writes."""

import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def item(**kw):
    base = {
        "key": "k1",
        "priority": "high",
        "title": "Do the thing",
        "why": "because",
        "action": "act",
        "owner": "",
        "refs": [],
        "sources": [],
        "cids": [],
    }
    base.update(kw)
    return base


class Board(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="board-build-test-"))
        self.state = self.d / "state"
        (self.state / "dashboard").mkdir(parents=True)
        self._env = dict(os.environ)
        self._mods = {m: sys.modules.get(m) for m in ("collect", "board_build", "contract")}
        os.environ.update(
            OPSCENTER_ROOT=str(self.d),
            OPSCENTER_STATE_DIR=str(self.state),
            OPSCENTER_AGENT_HOME=str(self.d / "agent"),
            OPSCENTER_COLLECT_CONFIG=str(self.d / "none.json"),
            OPSCENTER_BUNDLE_OUT=str(self.d / "out"),
            AC_GATE_STATE_DIR=str(self.d / "gates"),
            AC_WAKE_PATH=str(self.d / "gates" / "wake.json"),
        )
        for k in (
            "OPSCENTER_PEOPLE",
            "OPSCENTER_BOARD_SOURCES",
            "OPSCENTER_REF_STATUS",
            "OPSCENTER_TEAM_AWAY",
            "OPSCENTER_MONITORS",
            "OPSCENTER_BUNDLE_DATASETS",
            "OPSCENTER_SCHEDULE",
            "OPSCENTER_FREEZE_SYNC_STATUS",
            "OPSCENTER_FREEZE_SYNC_STALE_H",
            "OPSCENTER_BUNDLE_LOCK",
            "OPSCENTER_BUNDLE_WAIT_S",
        ):
            os.environ.pop(k, None)
        import routing

        self.R = routing
        self._rules = (routing.RULES_PATH, routing.LOCK_PATH)
        routing.RULES_PATH = self.state / "dashboard" / "ac-routing.json"
        routing.LOCK_PATH = routing.RULES_PATH.parent / ".ac-routing.lock"
        shutil.copy(HERE / "fixtures" / "routing-seed.json", routing.RULES_PATH)
        for m in self._mods:
            sys.modules.pop(m, None)
        import board_build

        self.B = board_build

    def tearDown(self):
        self.R.RULES_PATH, self.R.LOCK_PATH = self._rules
        for m, v in self._mods.items():
            if v is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = v
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.d, ignore_errors=True)

    def write_analysis(self, items):
        p = self.state / "dashboard" / "action-center.json"
        p.write_text(
            json.dumps(
                {
                    "generated_utc": "2099-01-01T00:00:00Z",
                    "headline": "h",
                    "items": items,
                    "dropped": [],
                }
            )
        )
        return p

    def test_fingerprint_is_stable_across_rewording_and_counters(self):
        fp = self.B.ac_fingerprint
        self.assertEqual(fp({"key": "Abc"}), fp({"key": " abc ", "title": "other"}))
        self.assertEqual(fp({"refs": ["x-1", "y-2"]}), fp({"refs": ["X-1"], "title": "changed"}))
        self.assertEqual(fp({"title": "Day 14 unshipped"}), fp({"title": "day 15 unshipped"}))
        self.assertTrue(fp({"title": "t"}).startswith("ac_"))

    def test_a_go_live_is_awareness_and_never_a_freeze(self):
        now = dt.datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)
        f = self.d / "freeze2.json"
        f.write_text(
            json.dumps(
                {
                    "windows": [
                        {
                            "name": "Launch",
                            "kind": "go-live",
                            "start": (now - dt.timedelta(hours=1)).isoformat(),
                            "end": (now + dt.timedelta(hours=2)).isoformat(),
                        },
                        {
                            "name": "Next launch",
                            "kind": "go_live",
                            "start": (now + dt.timedelta(days=2)).isoformat(),
                            "end": (now + dt.timedelta(days=2, hours=3)).isoformat(),
                        },
                        {
                            "name": "Old launch",
                            "kind": "go-live",
                            "start": (now - dt.timedelta(days=5)).isoformat(),
                            "end": (now - dt.timedelta(days=5) + dt.timedelta(hours=1)).isoformat(),
                        },
                    ]
                }
            )
        )
        out = self.B.freeze_status(f)
        self.assertEqual((out["in_freeze"], out["current"], out["next"]), (False, None, None))
        self.assertEqual([g["name"] for g in out["go_live"]], ["Launch", "Next launch"])
        self.assertEqual(out["go_live"][1]["days_out"], 2)

    def test_freeze_status_reads_offset_stamps_and_names_unreadable_windows(self):
        now = dt.datetime.now(dt.timezone.utc)
        f = self.d / "freeze3.json"
        offset = dt.timezone(dt.timedelta(hours=-5))
        f.write_text(
            json.dumps(
                {
                    "windows": [
                        {
                            "name": "offset",
                            "start": (now - dt.timedelta(hours=1)).astimezone(offset).isoformat(),
                            "end": (now + dt.timedelta(hours=1)).astimezone(offset).isoformat(),
                        },
                        {"name": "broken", "start": "soon", "end": None},
                    ]
                }
            )
        )
        out = self.B.freeze_status(f)
        self.assertEqual((out["in_freeze"], out["current"]["name"]), (True, "offset"))
        self.assertEqual(out["unreadable"], ["broken"])

    def test_freeze_status_reads_the_file_zone(self):
        zone = ZoneInfo("Pacific/Auckland")
        now = dt.datetime.now(zone).replace(tzinfo=None)
        f = self.d / "freeze.json"
        f.write_text(
            json.dumps(
                {
                    "timezone": "Pacific/Auckland",
                    "synced": "s",
                    "windows": [
                        {
                            "name": "now",
                            "start": (now - dt.timedelta(hours=1)).isoformat(),
                            "end": (now + dt.timedelta(hours=1)).isoformat(),
                        },
                        {
                            "name": "later",
                            "start": (now + dt.timedelta(days=3)).isoformat(),
                            "end": (now + dt.timedelta(days=4)).isoformat(),
                        },
                        {"name": "bad"},
                    ],
                }
            )
        )
        got = self.B.freeze_status(f)
        self.assertEqual(
            (
                got["in_freeze"],
                got["current"]["name"],
                got["next"]["name"],
                got["next"]["days_out"],
            ),
            (True, "now", "later", 3),
        )
        self.assertEqual(got["synced"], "s")
        self.assertFalse(self.B.freeze_status(self.d / "missing.json")["in_freeze"])

    def test_monitor_health_reads_the_listed_files(self):
        m = self.d / "mon.json"
        m.write_text(json.dumps({"updated": "2099-01-01T00:00:00Z"}))
        os.environ["OPSCENTER_MONITORS"] = json.dumps(
            [{"name": "Mail", "path": str(m)}, {"name": "Gone", "path": str(self.d / "x.json")}]
        )
        got = self.B.monitor_health()
        self.assertEqual(got[0], {"name": "Mail", "updated": "2099-01-01T00:00:00Z"})
        self.assertIsNone(got[1]["updated"])

    def test_a_good_analysis_gets_fingerprints_the_contract_and_first_seen(self):
        p = self.write_analysis([item(key="freeze-gate", title="Freeze gate")])
        os.utime(p, (1, 1))  # old enough that the contract check does not wait on a mid-write file
        ac = self.B.load_action_center(p)
        self.assertEqual([i["key"] for i in ac["items"]], ["freeze-gate"])
        self.assertTrue(ac["items"][0]["fp"].startswith("ac_"))
        self.assertIn("contract", ac)
        self.assertEqual(ac["team_away"], {"people": []})
        seen = json.loads((self.state / "dashboard" / "ac-first-seen.json").read_text())[
            "first_seen"
        ]
        self.assertIn(ac["items"][0]["fp"], seen)

    def test_a_bad_analysis_is_rejected_and_the_last_good_file_stays(self):
        p = self.write_analysis([item(key="good")])
        os.utime(p, (1, 1))
        self.B.load_action_center(p)
        p.write_text(
            json.dumps(
                {"generated_utc": "x", "headline": "h", "items": [{"key": "oo-bad"}], "dropped": []}
            )
        )
        os.utime(p, (2, 2))
        ac = self.B.load_action_center(p)
        self.assertEqual(ac["contract"]["status"], "rejected")
        self.assertEqual(
            sorted(i["key"] for i in ac["items"]), ["auto-ac-analysis-rejected", "good"]
        )  # the alert is a board item
        items = json.loads((self.state / "dashboard" / "automation-actions.json").read_text())[
            "items"
        ]
        self.assertIn("ac-analysis-rejected", items)

    def test_plugin_items_merge_once_by_key_and_a_broken_one_is_skipped(self):
        good = self.d / "src.py"
        good.write_text(
            "def action_items():\n    return [{'key': 'file-1', 'title': 'F', 'refs': []}, {'key': 'k1', 'title': 'dup'}]\n"
        )
        bad = self.d / "bad.py"
        bad.write_text("def action_items():\n    raise ValueError('boom')\n")
        os.environ["OPSCENTER_BOARD_SOURCES"] = json.dumps([str(good), str(bad)])
        p = self.write_analysis([item(key="k1")])
        os.utime(p, (1, 1))
        ac = self.B.load_action_center(p)
        self.assertEqual(sorted(i["key"] for i in ac["items"]), ["file-1", "k1"])

    def test_team_away_and_ref_status_plugins(self):
        away = self.d / "away.py"
        away.write_text("def snapshot():\n    return {'people': [{'name': 'x'}]}\n")
        os.environ["OPSCENTER_TEAM_AWAY"] = str(away)
        p = self.write_analysis([item(key="k1")])
        os.utime(p, (1, 1))
        self.assertEqual(self.B.load_action_center(p)["team_away"], {"people": [{"name": "x"}]})
        broken = self.d / "away_bad.py"
        broken.write_text("def snapshot():\n    raise RuntimeError('no')\n")
        os.environ["OPSCENTER_TEAM_AWAY"] = str(broken)
        got = self.B.load_action_center(p)["team_away"]
        self.assertEqual(got["people"], [])
        self.assertIn("not loaded", got["error"])

    def test_main_writes_the_datasets_and_the_extra_ones(self):
        extra = self.d / "extra.json"
        extra.write_text(json.dumps({"hello": 1}))
        os.environ["OPSCENTER_BUNDLE_DATASETS"] = json.dumps({"extra.json": str(extra)})
        p = self.write_analysis([item(key="k1")])
        os.utime(p, (1, 1))
        self.assertEqual(self.B.main(), 0)
        out = self.d / "out"
        self.assertEqual(
            sorted(f.name for f in out.iterdir()),
            ["action-center.json", "extra.json", "freeze.json", "manifest.json", "monitors.json"],
        )
        self.assertEqual(json.loads((out / "extra.json").read_text()), {"hello": 1})
        self.assertIn("generated_et", json.loads((out / "manifest.json").read_text()))

    # ---- schedule verdicts, freeze sync, the build lock (parity item 8) ----

    NY = {"tz": "America/New_York", "days": [0, 1, 2, 3, 4], "from": 7, "to": 20}

    def schedule_on(self, **kw):
        os.environ["OPSCENTER_SCHEDULE"] = json.dumps({**self.NY, **kw})

    @staticmethod
    def ny(y, m, d, hh, mm):
        """A New York winter wall time (UTC-5) as an aware UTC datetime."""
        return dt.datetime(y, m, d, hh, mm, tzinfo=dt.timezone.utc) + dt.timedelta(hours=5)

    def lapsed(self, read, now):
        return self.B.monitor_lapsed(None if read is None else read.isoformat(), now)

    def test_null_state_with_no_schedule_no_verdict_key_is_written(self):
        m = self.d / "mon.json"
        m.write_text(json.dumps({"updated": "2000-01-01T00:00:00Z"}))
        os.environ["OPSCENTER_MONITORS"] = json.dumps([{"name": "Mail", "path": str(m)}])
        self.assertIsNone(self.B.schedule())
        self.assertIsNone(self.B.monitor_lapsed("2000-01-01T00:00:00Z"))
        self.assertIsNone(self.B.synth_stale("2000-01-01T00:00:00Z"))
        self.assertEqual(
            self.B.monitor_health(), [{"name": "Mail", "updated": "2000-01-01T00:00:00Z"}]
        )
        self.assertNotIn("synth_stale", self.B.load_action_center(self.write_analysis([item()])))

    def test_a_bad_schedule_turns_the_verdicts_off_and_never_raises(self):
        for bad in (
            "nope",
            "[]",
            '{"days": []}',
            '{"days": [9]}',
            '{"from": 9, "to": 9}',
            '{"tz": "No/Such"}',
        ):
            os.environ["OPSCENTER_SCHEDULE"] = bad
            self.assertIsNone(self.B.schedule(), bad)
            self.assertIsNone(self.B.monitor_lapsed("x"), bad)

    def test_fresh_read_on_a_weekday_is_fine(self):
        self.schedule_on()
        self.assertFalse(self.lapsed(self.ny(2026, 11, 16, 9, 55), self.ny(2026, 11, 16, 10, 0)))

    def test_missed_weekday_slots_are_a_lapse(self):
        self.schedule_on()
        self.assertTrue(self.lapsed(self.ny(2026, 11, 16, 8, 0), self.ny(2026, 11, 16, 10, 0)))

    def test_a_quiet_weekend_or_night_is_never_a_lapse(self):
        self.schedule_on()
        friday = self.ny(2026, 11, 13, 19, 50)
        self.assertFalse(self.lapsed(friday, self.ny(2026, 11, 15, 23, 0)))  # Sunday night
        self.assertFalse(self.lapsed(friday, self.ny(2026, 11, 16, 6, 0)))  # Monday before open
        self.assertTrue(
            self.lapsed(self.ny(2026, 11, 10, 12, 0), self.ny(2026, 11, 15, 23, 0))
        )  # days stale

    def test_a_missing_or_garbled_stamp_fails_closed_and_a_naive_one_is_utc(self):
        self.schedule_on()
        now = self.ny(2026, 11, 16, 10, 0)
        self.assertTrue(self.lapsed(None, now))
        self.assertTrue(self.B.monitor_lapsed("not a date", now))
        self.assertFalse(self.B.monitor_lapsed(now.replace(tzinfo=None).isoformat(), now))

    def test_the_schedule_is_a_parameter_not_a_new_york_weekday_rule(self):
        # a seven day collector in Auckland, every 5 minutes, round the clock
        os.environ["OPSCENTER_SCHEDULE"] = json.dumps(
            {
                "tz": "Pacific/Auckland",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "slot_min": 5,
                "grace_min": 10,
            }
        )
        now = dt.datetime(2026, 11, 14, 3, 0, tzinfo=dt.timezone.utc)  # a Saturday
        self.assertFalse(self.B.monitor_lapsed((now - dt.timedelta(minutes=12)).isoformat(), now))
        self.assertTrue(self.B.monitor_lapsed((now - dt.timedelta(minutes=40)).isoformat(), now))
        # a Wednesday only schedule reaches back to the last Wednesday
        os.environ["OPSCENTER_SCHEDULE"] = json.dumps(
            {"tz": "UTC", "days": [2], "from": 9, "to": 10}
        )
        sat = dt.datetime(2026, 11, 14, 12, 0, tzinfo=dt.timezone.utc)
        wed = dt.datetime(2026, 11, 11, 9, 55, tzinfo=dt.timezone.utc)
        self.assertFalse(self.B.monitor_lapsed(wed.isoformat(), sat))

    def test_monitor_health_rows_carry_the_verdict_when_scheduled(self):
        self.schedule_on()
        m = self.d / "mon.json"
        m.write_text(json.dumps({"updated": self.ny(2026, 11, 16, 9, 55).isoformat()}))
        os.environ["OPSCENTER_MONITORS"] = json.dumps([{"name": "Mail", "path": str(m)}])
        rows = self.B.monitor_health(self.ny(2026, 11, 16, 10, 0))
        self.assertEqual([r["lapsed"] for r in rows], [False])

    def test_synth_stale_only_counts_inside_the_window(self):
        self.schedule_on()
        s = self.B.synth_stale
        self.assertTrue(s(self.ny(2026, 11, 16, 12, 0).isoformat(), self.ny(2026, 11, 16, 15, 0)))
        self.assertFalse(s(self.ny(2026, 11, 16, 14, 0).isoformat(), self.ny(2026, 11, 16, 15, 0)))
        old = self.ny(2026, 11, 10, 12, 0).isoformat()
        self.assertFalse(s(old, self.ny(2026, 11, 15, 12, 0)))  # weekend
        self.assertFalse(s(old, self.ny(2026, 11, 16, 3, 0)))  # night
        self.assertTrue(s(None, self.ny(2026, 11, 16, 10, 0)))  # unreadable, fail closed
        self.schedule_on(synth_stale_min=30)
        self.assertTrue(s(self.ny(2026, 11, 16, 14, 0).isoformat(), self.ny(2026, 11, 16, 15, 0)))

    def test_the_board_carries_synth_stale_when_scheduled(self):
        self.schedule_on(days=[0, 1, 2, 3, 4, 5, 6], to=24, **{"from": 0})
        ac = self.B.load_action_center(self.write_analysis([item()]))
        self.assertIs(ac["synth_stale"], False)  # the fixture says 2099

    def freeze_file(self, **extra):
        f = self.d / "freeze.json"
        f.write_text(json.dumps({"timezone": "UTC", "windows": [], **extra}))
        return f

    def test_null_state_freeze_with_no_sync_status_has_no_sync_key(self):
        self.assertNotIn("sync", self.B.freeze_status(self.freeze_file()))

    def test_freeze_sync_fresh_failed_old_and_unreadable(self):
        f = self.freeze_file()
        status = self.d / "freeze-sync-status.json"
        now = dt.datetime(2026, 11, 16, 12, 0, tzinfo=dt.timezone.utc)
        iso = lambda h: (now - dt.timedelta(hours=h)).isoformat()  # noqa: E731

        def sync(doc):
            status.write_text(json.dumps(doc))
            return self.B.freeze_status(f, now)["sync"]

        got = sync({"ok": True, "checked_at": iso(1), "last_ok": iso(1)})
        self.assertEqual((got["ok"], got["stale"], got["error"]), (True, False, None))
        got = sync(
            {"ok": False, "checked_at": iso(1), "last_ok": iso(2), "error": "sign-in expired"}
        )
        self.assertEqual((got["ok"], got["stale"], got["error"]), (False, True, "sign-in expired"))
        self.assertTrue(sync({"ok": True, "checked_at": iso(1), "last_ok": iso(40)})["stale"])
        self.assertTrue(sync({"ok": True, "checked_at": iso(1)})["stale"])  # no good read on record
        self.assertTrue(sync({"ok": True, "last_ok": "garbage"})["stale"])
        status.write_text("{}")
        self.assertNotIn("sync", self.B.freeze_status(f, now))
        status.write_text("not json")
        self.assertNotIn("sync", self.B.freeze_status(f, now))

    def test_freeze_sync_age_limit_and_path_are_parameters(self):
        f = self.freeze_file()
        now = dt.datetime(2026, 11, 16, 12, 0, tzinfo=dt.timezone.utc)
        other = self.d / "elsewhere.json"
        other.write_text(
            json.dumps({"ok": True, "last_ok": (now - dt.timedelta(hours=5)).isoformat()})
        )
        os.environ["OPSCENTER_FREEZE_SYNC_STATUS"] = str(other)
        self.assertFalse(self.B.freeze_status(f, now)["sync"]["stale"])
        os.environ["OPSCENTER_FREEZE_SYNC_STALE_H"] = "4"
        self.assertTrue(self.B.freeze_status(f, now)["sync"]["stale"])
        os.environ["OPSCENTER_FREEZE_SYNC_STALE_H"] = "bad"
        self.assertFalse(self.B.freeze_status(f, now)["sync"]["stale"])  # back to 36

    def test_freeze_window_follows_the_moment_given(self):
        f = self.freeze_file(
            windows=[{"name": "w", "start": "2026-11-16T00:00:00", "end": "2026-11-16T23:59:59"}]
        )
        inside = dt.datetime(2026, 11, 16, 12, 0, tzinfo=dt.timezone.utc)
        self.assertTrue(self.B.freeze_status(f, inside)["in_freeze"])
        self.assertFalse(self.B.freeze_status(f, inside + dt.timedelta(days=1))["in_freeze"])

    def test_a_second_bundler_is_refused_while_one_holds_the_lock(self):
        first = self.B.take_lock(0)
        try:
            self.assertIsNotNone(first)
            self.assertIsNone(self.B.take_lock(0))
            self.assertEqual(self.B.main([]), 0)  # skipped, nothing written
            self.assertFalse((self.d / "out").exists() and any((self.d / "out").iterdir()))
        finally:
            first.close()
        again = self.B.take_lock(0)
        self.assertIsNotNone(again)
        again.close()

    def test_the_lock_file_and_the_wait_are_parameters(self):
        os.environ["OPSCENTER_BUNDLE_LOCK"] = str(self.d / "locks" / "mine.lock")
        first = self.B.take_lock(0)
        self.assertTrue((self.d / "locks" / "mine.lock").exists())
        self.assertFalse((self.state / "dashboard" / ".bundle.lock").exists())
        os.environ["OPSCENTER_BUNDLE_WAIT_S"] = "0"
        self.assertEqual(self.B.main(["--wait"]), 0)  # waits 0 seconds, skips
        first.close()

    def test_write_if_changed_is_atomic_and_quiet_when_nothing_changed(self):
        p = self.d / "x.json"
        self.assertTrue(self.B.write_if_changed(p, "a"))
        mtime = p.stat().st_mtime_ns
        self.assertFalse(self.B.write_if_changed(p, "a"))
        self.assertEqual(p.stat().st_mtime_ns, mtime)
        self.assertTrue(self.B.write_if_changed(p, "b"))
        self.assertEqual(p.read_text(), "b")
        self.assertEqual([f.name for f in self.d.iterdir() if ".tmp-" in f.name], [])

    def test_a_second_main_writes_nothing_when_the_data_did_not_change(self):
        p = self.write_analysis([item(key="k1")])
        os.utime(p, (1, 1))
        self.assertEqual(self.B.main(), 0)
        out = self.d / "out"
        # the board file carries a time derived field, so the unchanged ones are freeze and monitors
        stamps = {
            f.name: f.stat().st_mtime_ns
            for f in out.iterdir()
            if f.name in ("freeze.json", "monitors.json")
        }
        self.assertEqual(self.B.main(), 0)
        self.assertEqual(
            {f.name: f.stat().st_mtime_ns for f in out.iterdir() if f.name in stamps}, stamps
        )


if __name__ == "__main__":
    unittest.main()
