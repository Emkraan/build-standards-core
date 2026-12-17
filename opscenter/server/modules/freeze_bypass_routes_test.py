"""
freeze_bypass_routes_test.py
Purpose: The freeze bypass routes. Off: with no provider nothing is imported, no route exists and no file is written. On: against a fixture
         provider, one pull request and the all switch, the writer rules (confirm, dry run, read back), qualification and the fail closed answers.
Run:     python3 freeze_bypass_routes_test.py
"""

import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import optional as opt  # noqa: E402
import registry as reg  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)
FMT = "%Y-%m-%dT%H:%M:%S"
WINDOW = {
    "id": "w1",
    "name": "Month end",
    "start": (NOW - dt.timedelta(hours=1)).strftime(FMT),
    "end": (NOW + dt.timedelta(hours=30)).strftime(FMT),
}


class Provider:
    self_login = "me"

    def __init__(self, freeze_file, allow=True):
        self._ff, self.allow = freeze_file, allow
        self.prs = {
            "o/r#7": {"state": "open", "author": "me", "head": "abc"},
            "o/r#8": {"state": "open", "author": "them", "head": "d"},
            "o/r#9": {"state": "closed", "author": "me", "head": "e"},
        }

    def authorize(self, headers, action, key=None):
        return "owner" if self.allow else None

    def read_pr(self, key):
        return self.prs[key]

    def freeze_file(self):
        return self._ff


class Routes(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        os.environ["OPSCENTER_STATE_DIR"] = str(d / "state")
        os.environ["OWNPR_FREEZE_BYPASS_FILE"] = str(d / "bypass.json")
        self.freeze = d / "freeze.json"
        self.freeze.write_text(json.dumps({"timezone": "UTC", "windows": [WINDOW]}))
        self.store = d / "bypass.json"
        self.prov = Provider(str(self.freeze))
        self.r = reg.Registry()
        import freeze_bypass_routes as m

        self.m = m
        m.register(self.r, self.prov)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def call(self, method, path, body=None):
        route, groups = self.r.match(method, path)
        self.assertIsNotNone(route, path)
        out = route.handler(reg.Request(method, path, body=body, headers={}, groups=groups))
        return out if isinstance(out, tuple) else (200, out)

    def test_the_routes_are_the_three_and_nothing_is_written_by_registering(self):
        self.assertEqual(
            self.r.paths(),
            [
                ("GET", "/api/freeze-bypass"),
                ("POST", "/api/freeze-bypass/all"),
                ("POST", "/api/freeze-bypass/pr"),
            ],
        )
        self.assertFalse(self.store.exists())

    def test_status_in_a_freeze_lists_nothing_bypassed(self):
        st, out = self.call("GET", "/api/freeze-bypass")
        self.assertEqual(
            (st, out["in_freeze"], out["all"]["on"], out["prs"]), (200, True, False, [])
        )

    def test_one_pull_request_on_then_off_with_a_read_back(self):
        st, out = self.call(
            "POST", "/api/freeze-bypass/pr", {"key": "o/r#7", "on": True, "confirm": True}
        )
        self.assertEqual((st, out["prs"]), (200, ["o/r#7"]))
        entry = json.loads(self.store.read_text())["keys"]["o/r#7"]
        self.assertEqual(entry["extra"]["head"], "abc")
        st, out = self.call(
            "POST", "/api/freeze-bypass/pr", {"key": "o/r#7", "on": False, "confirm": True}
        )
        self.assertEqual((st, out["prs"]), (200, []))

    def test_the_all_switch_on_then_off(self):
        st, out = self.call("POST", "/api/freeze-bypass/all", {"on": True, "confirm": True})
        self.assertEqual((st, out["all"]["on"]), (200, True))
        self.assertTrue(out["all"]["until"])
        st, out = self.call("POST", "/api/freeze-bypass/all", {"on": False, "confirm": True})
        self.assertEqual((st, out["all"]["on"]), (200, False))

    def test_every_write_needs_confirm_and_a_boolean_and_a_good_key(self):
        for path, body in (
            ("/api/freeze-bypass/pr", {"key": "o/r#7", "on": True}),
            ("/api/freeze-bypass/pr", {"key": "o/r#7", "on": "yes", "confirm": True}),
            ("/api/freeze-bypass/pr", {"key": "not a key", "on": True, "confirm": True}),
            ("/api/freeze-bypass/all", {"on": True}),
        ):
            self.assertEqual(self.call("POST", path, body)[0], 400, body)
        self.assertFalse(self.store.exists())

    def test_a_dry_run_writes_nothing(self):
        st, out = self.call(
            "POST",
            "/api/freeze-bypass/pr",
            {"key": "o/r#7", "on": True, "confirm": True, "dry_run": True},
        )
        self.assertEqual((st, out["dry_run"], out["window"]), (200, True, "w1"))
        st, out = self.call(
            "POST", "/api/freeze-bypass/all", {"on": True, "confirm": True, "dry_run": True}
        )
        self.assertEqual((st, out["dry_run"]), (200, True))
        self.assertFalse(self.store.exists())

    def test_only_an_open_pull_request_of_the_owner_qualifies(self):
        for key, status in (("o/r#8", 403), ("o/r#9", 409)):
            st, out = self.call(
                "POST", "/api/freeze-bypass/pr", {"key": key, "on": True, "confirm": True}
            )
            self.assertEqual(st, status, key)
            self.assertIn("error", out)
        self.assertFalse(self.store.exists())

    def test_a_failing_code_host_read_fails_closed(self):
        st, out = self.call(
            "POST", "/api/freeze-bypass/pr", {"key": "o/r#99", "on": True, "confirm": True}
        )
        self.assertEqual(st, 502)
        self.assertFalse(self.store.exists())

    def test_outside_a_freeze_there_is_nothing_to_bypass(self):
        self.freeze.write_text(json.dumps({"timezone": "UTC", "windows": []}))
        for path, body in (
            ("/api/freeze-bypass/pr", {"key": "o/r#7", "on": True, "confirm": True}),
            ("/api/freeze-bypass/all", {"on": True, "confirm": True}),
        ):
            self.assertEqual(self.call("POST", path, body)[0], 409)
        self.assertEqual(self.call("GET", "/api/freeze-bypass")[1]["in_freeze"], False)

    def test_a_provider_with_no_read_cannot_bypass_one_pull_request(self):
        class Bare:
            def authorize(self, h, a, k=None):
                return "owner"

            def freeze_file(self):
                return str(self_freeze)

        self_freeze = self.freeze
        r = reg.Registry()
        self.m.register(r, Bare())
        route, groups = r.match("POST", "/api/freeze-bypass/pr")
        out = route.handler(
            reg.Request(
                "POST",
                "/api/freeze-bypass/pr",
                body={"key": "o/r#7", "on": True, "confirm": True},
                headers={},
                groups=groups,
            )
        )
        self.assertEqual(out[0], 409)

    def test_a_store_that_does_not_read_back_is_a_502(self):
        real = self.m.engine.set_all
        self.m.engine.set_all = lambda on, **k: {"all": {"on": False, "until": None}, "prs": []}
        try:
            st, out = self.call("POST", "/api/freeze-bypass/all", {"on": True, "confirm": True})
        finally:
            self.m.engine.set_all = real
        self.assertEqual(st, 502)

    def test_no_authorizer_means_every_route_is_refused(self):
        self.prov.allow = False
        for method, path, body in (
            ("GET", "/api/freeze-bypass", None),
            ("POST", "/api/freeze-bypass/all", {"on": True, "confirm": True}),
        ):
            route, groups = self.r.match(method, path)
            with self.assertRaises(PermissionError):
                route.handler(reg.Request(method, path, body=body, headers={}, groups=groups))
        self.assertFalse(self.store.exists())


class Off(unittest.TestCase):
    def test_with_no_provider_nothing_is_registered_or_created(self):
        env = dict(os.environ)
        os.environ.pop("OPSCENTER_FREEZE_BYPASS_PROVIDER", None)
        try:
            with tempfile.TemporaryDirectory() as d:
                os.environ["OPSCENTER_STATE_DIR"] = d
                r = reg.Registry()
                on = opt.register(r)
                self.assertNotIn("freeze_bypass", on)
                self.assertFalse([p for _, p in r.paths() if "freeze-bypass" in p])
                self.assertEqual(os.listdir(d), [])
        finally:
            os.environ.clear()
            os.environ.update(env)


if __name__ == "__main__":
    unittest.main()
