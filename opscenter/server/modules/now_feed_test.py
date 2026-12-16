import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import now_feed as nf  # noqa: E402
import registry as reg  # noqa: E402
import swr  # noqa: E402

NOW = 1_800_000_000.0


def row(i, **over):
    return {"id": f"r{i}", "state": "running", "title": f"Work {i}", "since": NOW - i, **over}


class Provider:
    def __init__(self, items=None, lanes=None, boom=None):
        self.items = items if items is not None else {}
        self._lanes = lanes if lanes is not None else [{"key": "build", "label": "Builds"}]
        self.boom = boom
        self.asked = []

    def lanes(self):
        return self._lanes

    def lane_items(self, key, now):
        self.asked.append(key)
        if self.boom:
            raise self.boom
        return self.items.get(key, [])


class Base(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        os.environ["OPSCENTER_NOW_LANES"] = "none"
        swr.invalidate(nf.CACHE_KEY)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        swr.invalidate(nf.CACHE_KEY)


class Items(Base):
    def test_a_good_row_keeps_its_parts_and_a_bad_part_is_left_out(self):
        got = nf.item(
            row(
                1,
                what="  a   b ",
                links=[
                    {"label": "Run", "url": "https://x.test/r"},
                    {"label": "Bad", "url": "javascript:1"},
                    "no",
                ],
                app="//evil",
                since="nope",
            ),
            "build",
        )
        self.assertEqual(got["what"], "a b")
        self.assertEqual(got["links"], [{"label": "Run", "url": "https://x.test/r"}])
        self.assertIsNone(got["app"])
        self.assertIsNone(got["since"])
        self.assertEqual(got["lane"], "build")

    def test_an_app_path_inside_the_app_is_kept(self):
        self.assertEqual(nf.item(row(1, app="/action/alerts"), "x")["app"], "/action/alerts")

    def test_a_row_with_no_id_no_title_or_an_unknown_state_is_dropped(self):
        for bad in (
            {"title": "t", "state": "running"},
            row(1, title=""),
            row(1, state="paused"),
            "text",
            None,
            row(1, id=""),
        ):
            self.assertIsNone(nf.item(bad, "x"), bad)

    def test_since_needs_an_offset(self):
        self.assertIsNone(nf.item(row(1, since="2026-12-16T10:00:00"), "x")["since"])
        self.assertTrue(nf.item(row(1, since="2026-12-16T10:00:00Z"), "x")["since"].endswith("Z"))


class Build(Base):
    def test_states_lanes_counts_and_order(self):
        p = Provider(
            {
                "build": [
                    row(1),
                    row(2, state="needs_you"),
                    row(3, state="stuck"),
                    row(4, state="needs_you", since=NOW - 1),
                    row(5, state="waiting"),
                ]
            }
        )
        out = nf.build(p, NOW)
        self.assertEqual([s["key"] for s in out["states"]], list(nf.STATES))
        self.assertEqual(out["lanes"], [{"key": "build", "label": "Builds"}])
        self.assertEqual(
            out["counts"], {"needs_you": 2, "running": 1, "waiting": 1, "stuck": 1, "finished": 0}
        )
        self.assertEqual([i["id"] for i in out["items"]][:2], ["r4", "r2"])
        self.assertEqual(out["lane_counts"]["build"]["stuck"], 1)
        self.assertEqual(nf.badge(out), 3)
        self.assertEqual(out["errors"], [])

    def test_a_finished_item_leaves_after_a_day(self):
        p = Provider(
            {
                "build": [
                    row(1, state="finished", since=NOW - 3600),
                    row(2, state="finished", since=NOW - 90000),
                    row(3, state="finished", since=None),
                ]
            }
        )
        ids = [i["id"] for i in nf.build(p, NOW)["items"]]
        self.assertIn("r1", ids)
        self.assertNotIn("r2", ids)

    def test_a_lane_that_raises_is_an_error_and_the_others_still_answer(self):
        class P(Provider):
            def lane_items(self, key, now):
                if key == "bad":
                    raise RuntimeError("x")
                return [row(1)]

        p = P(lanes=[{"key": "bad", "label": "Bad"}, {"key": "good", "label": "Good"}])
        out = nf.build(p, NOW)
        self.assertEqual([i["lane"] for i in out["items"]], ["good"])
        self.assertEqual(out["errors"], [{"source": "bad", "error": "failed: RuntimeError"}])
        self.assertEqual(len(out["lanes"]), 2)

    def test_a_slow_lane_is_an_error_not_a_hang(self):
        import time

        class P(Provider):
            def lane_items(self, key, now):
                time.sleep(0.5)
                return [row(1)]

        nf.TIMEOUT_SECONDS = 0.05
        self.addCleanup(setattr, nf, "TIMEOUT_SECONDS", 8)
        out = nf.build(P(), NOW)
        self.assertEqual(out["items"], [])
        self.assertIn("in time", out["errors"][0]["error"])

    def test_dropped_rows_are_counted_in_errors(self):
        out = nf.build(
            Provider({"build": [row(1), {"id": "z", "title": "t", "state": "weird"}]}), NOW
        )
        self.assertEqual(len(out["items"]), 1)
        self.assertIn("1 item(s)", out["errors"][0]["error"])

    def test_bad_and_duplicate_lane_keys_are_left_out(self):
        p = Provider(
            lanes=[{"key": "Bad Key"}, {"key": "ok"}, {"key": "ok"}, "x", {"key": "alerts"}]
        )
        os.environ["OPSCENTER_NOW_LANES"] = "alerts"
        out = nf.build(p, NOW)
        self.assertEqual([lane["key"] for lane in out["lanes"]], ["alerts", "ok"])
        self.assertEqual(
            sum(1 for e in out["errors"] if e["source"] in ("lanes", "ok", "alerts")) >= 3, True
        )

    def test_a_provider_with_no_methods_has_no_lanes(self):
        out = nf.build(object(), NOW)
        self.assertEqual((out["lanes"], out["items"], out["errors"]), ([], [], []))

    def test_the_list_is_capped_with_the_remainder_reported(self):
        out = nf.build(Provider({"build": [row(i) for i in range(1, nf.MAX_ITEMS + 6)]}), NOW)
        self.assertEqual((len(out["items"]), out["truncated"]), (nf.MAX_ITEMS, 5))

    def test_the_same_id_in_two_lanes_is_two_items_and_in_one_lane_is_one(self):
        p = Provider({"a": [row(1), row(1)], "b": [row(1)]}, lanes=[{"key": "a"}, {"key": "b"}])
        self.assertEqual(len(nf.build(p, NOW)["items"]), 2)


class CoreLanes(Base):
    def test_none_keeps_no_core_lane_and_unset_keeps_both(self):
        self.assertEqual(nf.core_lanes(), [])
        os.environ.pop("OPSCENTER_NOW_LANES")
        self.assertEqual([k for k, _ in nf.core_lanes()], ["alerts", "platform"])
        os.environ["OPSCENTER_NOW_LANES"] = "platform, nope"
        self.assertEqual([k for k, _ in nf.core_lanes()], ["platform"])

    def test_alert_items(self):
        alerts = {
            "alerts": [
                {
                    "id": "j:1",
                    "name": "Nightly",
                    "open": True,
                    "needs_ack": True,
                    "acked": None,
                    "body": "Boom\nmore",
                    "since": "2026-12-16T01:00:00Z",
                },
                {
                    "id": "j:2",
                    "name": "Other",
                    "open": False,
                    "needs_ack": True,
                    "acked": None,
                    "body": "",
                    "at": "2026-12-16T02:00:00Z",
                },
                {
                    "id": "j:3",
                    "name": "Done",
                    "open": False,
                    "needs_ack": True,
                    "acked": "x",
                    "body": "",
                },
                {
                    "id": "j:4",
                    "name": "Report",
                    "open": False,
                    "needs_ack": False,
                    "acked": None,
                    "body": "",
                },
                "junk",
            ]
        }
        got = nf.alert_items(alerts)
        self.assertEqual(
            [(g["id"], g["state"]) for g in got],
            [("alert:j:1", "stuck"), ("alert:j:2", "needs_you")],
        )
        self.assertEqual(got[0]["what"], "Boom")
        self.assertEqual(nf.alert_items(None), [])

    def test_platform_items_take_only_what_needs_me(self):
        problems = {
            "items": [
                {
                    "id": "a",
                    "tone": "needs_me",
                    "hub": "operations",
                    "section": "builds",
                    "item": "app",
                    "label": "App",
                    "headline": "H",
                    "details": ["one", "two", "three"],
                    "url": "https://x.test/r",
                },
                {"id": "b", "tone": "worth_a_look", "label": "B"},
                {"id": "c", "tone": "healthy", "label": "C"},
            ]
        }
        got = nf.platform_items(problems)
        self.assertEqual(len(got), 1)
        out = nf.item(got[0], "platform")
        self.assertEqual(
            (out["state"], out["app"], out["what"]), ("stuck", "/operations/builds/app", "one two")
        )
        self.assertEqual(out["links"][0]["url"], "https://x.test/r")

    def test_a_core_lane_that_cannot_read_is_named_in_errors(self):
        os.environ["OPSCENTER_NOW_LANES"] = "alerts"
        saved = nf._CORE_READERS["alerts"]
        nf._CORE_READERS["alerts"] = lambda: (_ for _ in ()).throw(OSError("x"))
        self.addCleanup(nf._CORE_READERS.__setitem__, "alerts", saved)
        out = nf.build(object(), NOW)
        self.assertEqual(out["items"], [])
        self.assertEqual(out["errors"][0]["source"], "alerts")


class Route(Base):
    def registry(self, provider):
        r = reg.Registry()
        nf.register(r, provider)
        return r

    def call(self, r, headers=None):
        route, groups = r.match("GET", "/api/now")
        self.assertIsNotNone(route)
        return route.handler(reg.Request("GET", "/api/now", {}, None, headers or {}, groups))

    def test_the_only_route_is_one_read(self):
        r = self.registry(Provider())
        self.assertEqual(r.paths(), [("GET", "/api/now")])
        route, known = r.match("POST", "/api/now")
        self.assertIsNone(route)
        self.assertTrue(known)

    def test_it_refuses_without_an_authorizer(self):
        with self.assertRaises(PermissionError):
            self.call(self.registry(Provider()))

    def test_it_answers_when_authorised_and_reads_once_per_window(self):
        seen = []

        class P(Provider):
            def authorize(self, headers, action, key):
                seen.append(action)
                return "me"

        p = P({"build": [row(1)]})
        r = self.registry(p)
        a = self.call(r)
        self.call(r)
        self.assertEqual(seen, ["now.read", "now.read"])
        self.assertEqual(len(a["items"]), 1)
        self.assertEqual(p.asked, ["build"], "the second read came from the cache")


if __name__ == "__main__":
    unittest.main()
