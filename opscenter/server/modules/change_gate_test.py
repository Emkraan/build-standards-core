"""
change_gate_test.py
Purpose: The change gate switch and waiver. Off: with no provider nothing is registered and no file is created. On: a fixture code host, the switch
         (read, change, read back, case oddity, failed read), the waiver (guards, description cut, revoke, read back, who counts as active) and the writer rules.
Run:     python3 change_gate_test.py
"""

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

HEAD = "a" * 40
OTHER = "b" * 40
REPO = "org/gate"


class Host:
    """A fake code host: one repository variable, pull requests, and commit statuses."""

    gate_repo = REPO
    self_login = "me"

    def __init__(self):
        self.var = None  # None means absent
        self.writes = []
        self.statuses = {}
        self.allow = True
        self.fail_read = False
        self.drop_write = False
        self.prs = {
            5: {"state": "open", "head": HEAD, "author": "them"},
            6: {"state": "open", "head": HEAD, "author": "ME"},
            7: {"state": "closed", "merged": True, "head": HEAD, "author": "them"},
        }

    def authorize(self, headers, action, key=None):
        return "owner" if self.allow else None

    def read_variable(self, repo, name):
        if self.fail_read:
            raise OSError("down")
        return {"exists": self.var is not None, "value": self.var}

    def write_variable(self, repo, name, value, exists):
        self.writes.append(("var", name, value, exists))
        if not self.drop_write:
            self.var = value

    def read_pr(self, repo, number):
        return self.prs[number]

    def read_statuses(self, repo, sha):
        if self.fail_read:
            raise OSError("down")
        return self.statuses.get(sha, [])

    def write_status(self, repo, sha, state, context, description):
        self.writes.append(("status", sha, state, context, description))
        made = {
            "state": state,
            "context": context,
            "description": description,
            "updated_at": "2026-12-16T00:00:00Z",
        }
        self.statuses.setdefault(sha, []).insert(0, {**made, "creator": {"login": "me"}})
        return made


class Gate(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["OPSCENTER_STATE_DIR"] = self.tmp.name
        self.host = Host()
        for name in ("stores", "change_gate"):
            sys.modules.pop(name, None)
        import change_gate as m

        self.m = m
        self.r = reg.Registry()
        m.register(self.r, self.host)
        self.log = Path(self.tmp.name) / "dashboard" / "change-gate-log.jsonl"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def call(self, method, path, body=None, query=None):
        route, groups = self.r.match(method, path)
        self.assertIsNotNone(route, path)
        out = route.handler(
            reg.Request(method, path, query=query or {}, body=body, headers={}, groups=groups)
        )
        return out if isinstance(out, tuple) else (200, out)

    def bypass(self, on, **more):
        return self.call("POST", "/api/change-gate/bypass", {"on": on, "confirm": True, **more})

    def waiver(self, **body):
        return self.call("POST", "/api/change-gate/waiver", {"confirm": True, **body})

    def lines(self):
        return (
            [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        )

    # the routes and the null state of every write

    def test_the_four_routes_and_registering_writes_nothing(self):
        self.assertEqual(
            self.r.paths(),
            [
                ("GET", "/api/change-gate"),
                ("GET", "/api/change-gate/waivers"),
                ("POST", "/api/change-gate/bypass"),
                ("POST", "/api/change-gate/waiver"),
            ],
        )
        self.assertFalse(self.log.exists())

    def test_a_refused_authorizer_closes_every_route(self):
        self.host.allow = False
        for method, path in (
            ("GET", "/api/change-gate"),
            ("POST", "/api/change-gate/bypass"),
            ("POST", "/api/change-gate/waiver"),
        ):
            route, groups = self.r.match(method, path)
            with self.assertRaises(PermissionError):
                route.handler(
                    reg.Request(method, path, body={"confirm": True}, headers={}, groups=groups)
                )
        self.assertEqual((self.host.writes, self.log.exists()), ([], False))

    # the switch

    def test_an_absent_variable_reads_on_and_true_is_on_false_is_off(self):
        self.assertEqual(self.call("GET", "/api/change-gate")[1]["bypass"]["state"], "on")
        self.host.var = "false"
        b = self.call("GET", "/api/change-gate")[1]["bypass"]
        self.assertEqual(
            (b["state"], b["on"], b["variable"]), ("off", False, "CHANGE_GATE_OWNER_BYPASS")
        )

    def test_a_value_that_differs_from_false_only_by_case_is_unknown(self):
        self.host.var = "False"
        b = self.call("GET", "/api/change-gate")[1]["bypass"]
        self.assertEqual((b["state"], b["on"]), ("unknown", None))

    def test_an_unreadable_variable_shows_unknown_and_refuses_the_write(self):
        self.host.fail_read = True
        self.assertEqual(self.call("GET", "/api/change-gate")[1]["bypass"]["state"], "unknown")
        self.assertEqual(self.bypass(False)[0], 502)
        self.assertEqual(self.host.writes, [])

    def test_turning_it_off_creates_the_variable_reads_back_and_logs(self):
        st, out = self.bypass(False)
        self.assertEqual((st, out["state"], out["changed"]), (200, "off", True))
        self.assertEqual(self.host.writes, [("var", "CHANGE_GATE_OWNER_BYPASS", "false", False)])
        self.assertEqual(
            [(x["action"], x["value"], x["created"], x["who"]) for x in self.lines()],
            [("off", "false", True, "owner")],
        )

    def test_turning_it_on_again_updates_the_existing_variable(self):
        self.host.var = "false"
        st, out = self.bypass(True)
        self.assertEqual((st, out["state"]), (200, "on"))
        self.assertEqual(self.host.writes[-1], ("var", "CHANGE_GATE_OWNER_BYPASS", "true", True))

    def test_no_change_means_no_write(self):
        st, out = self.bypass(True)
        self.assertEqual((st, out["changed"], self.host.writes, self.lines()), (200, False, [], []))

    def test_a_dry_run_and_a_missing_confirm_write_nothing(self):
        st, out = self.bypass(False, dry_run=True)
        self.assertEqual((st, out["dry_run"]), (200, True))
        self.assertEqual(self.call("POST", "/api/change-gate/bypass", {"on": False})[0], 400)
        self.assertEqual(self.bypass("no")[0], 400)
        self.assertEqual((self.host.writes, self.host.var, self.lines()), ([], None, []))

    def test_a_change_that_does_not_read_back_is_a_502(self):
        self.host.drop_write = True
        self.assertEqual(self.bypass(False)[0], 502)

    # the waiver

    def test_set_writes_a_success_status_with_the_prefix_and_reads_back(self):
        st, out = self.waiver(action="set", pr=5, head_sha=HEAD, reason="  docs   only  ")
        self.assertEqual(
            (st, out["waiver"]["state"], out["waiver"]["reason"]), (200, "active", "docs only")
        )
        self.assertEqual(
            self.host.writes,
            [("status", HEAD, "success", "change-waiver", "Change not required: docs only")],
        )
        self.assertEqual(self.lines()[0]["head"], HEAD)
        got = self.call(
            "GET", "/api/change-gate/waivers", query={"heads": [HEAD + "," + OTHER + ",junk"]}
        )[1]["waivers"]
        self.assertEqual(
            (got[HEAD]["state"], got[OTHER]["state"], "junk" in got), ("active", "none", False)
        )

    def test_the_description_is_cut_at_140_with_the_prefix_kept(self):
        st, out = self.waiver(action="set", pr=5, head_sha=HEAD, reason="x" * 300)
        self.assertEqual(st, 200)
        self.assertEqual(len(out["waiver"]["description"]), 140)
        self.assertTrue(out["waiver"]["description"].startswith("Change not required: "))

    def test_revoke_is_a_newer_failure_status(self):
        self.waiver(action="set", pr=5, head_sha=HEAD, reason="docs only here")
        st, out = self.waiver(action="revoke", pr=5, head_sha=HEAD)
        self.assertEqual((st, out["waiver"]["state"]), (200, "revoked"))
        self.assertEqual(
            self.host.writes[-1],
            ("status", HEAD, "failure", "change-waiver", "Change waiver revoked"),
        )
        got = self.call("GET", "/api/change-gate/waivers", query={"heads": [HEAD]})[1]["waivers"]
        self.assertEqual(got[HEAD]["state"], "revoked")

    def test_the_guards_each_refuse_and_write_nothing(self):
        good = {"action": "set", "pr": 5, "head_sha": HEAD, "reason": "docs only here"}
        cases = (
            ({"reason": "short"}, 400),
            ({"head_sha": "abc"}, 400),
            ({"pr": 0}, 400),
            ({"pr": "5"}, 400),
            ({"action": "wipe"}, 400),
            ({"repo": "org/other"}, 403),
            ({"pr": 6}, 403),
            ({"pr": 7}, 409),
            ({"head_sha": OTHER}, 409),
        )
        for change, status in cases:
            self.assertEqual(self.waiver(**{**good, **change})[0], status, change)
        self.assertEqual((self.host.writes, self.lines()), ([], []))

    def test_a_failed_pull_request_read_fails_closed(self):
        st, _ = self.waiver(action="set", pr=99, head_sha=HEAD, reason="docs only here")
        self.assertEqual((st, self.host.writes), (502, []))

    def test_a_waiver_needs_confirm_and_a_dry_run_runs_the_guards_without_writing(self):
        body = {"action": "set", "pr": 5, "head_sha": HEAD, "reason": "docs only here"}
        self.assertEqual(self.call("POST", "/api/change-gate/waiver", body)[0], 400)
        st, out = self.waiver(**body, dry_run=True)
        self.assertEqual(
            (st, out["dry_run"], out["description"]),
            (200, True, "Change not required: docs only here"),
        )
        self.assertEqual(self.waiver(**{**body, "pr": 6, "dry_run": True})[0], 403)
        self.assertEqual((self.host.writes, self.lines()), ([], []))

    def test_only_the_owners_success_with_the_prefix_is_active(self):
        s = {
            "context": "change-waiver",
            "state": "success",
            "description": "Change not required: ok",
            "creator": {"login": "someone"},
        }
        self.host.statuses[HEAD] = [s]
        self.assertEqual(
            self.call("GET", "/api/change-gate/waivers", query={"heads": [HEAD]})[1]["waivers"][
                HEAD
            ]["state"],
            "none",
        )
        self.host.statuses[HEAD] = [{**s, "creator": {"login": "Me"}, "description": "no prefix"}]
        self.assertEqual(
            self.call("GET", "/api/change-gate/waivers", query={"heads": [HEAD]})[1]["waivers"][
                HEAD
            ]["state"],
            "none",
        )

    def test_a_failed_status_read_shows_unknown_and_heads_are_capped(self):
        self.host.fail_read = True
        w = self.call("GET", "/api/change-gate/waivers", query={"heads": [HEAD]})[1]["waivers"]
        self.assertEqual(w[HEAD]["state"], "unknown")
        self.host.fail_read = False
        heads = [f"{i:040x}" for i in range(15)]
        w = self.call("GET", "/api/change-gate/waivers", query={"heads": [",".join(heads)]})[1][
            "waivers"
        ]
        self.assertEqual(sum(1 for v in w.values() if v["state"] == "none"), 12)
        self.assertEqual(sum(1 for v in w.values() if v["state"] == "unknown"), 3)

    def test_a_status_the_host_does_not_echo_is_a_502(self):
        self.host.write_status = lambda *a: {"state": "pending", "context": "x", "description": "y"}
        self.assertEqual(
            self.waiver(action="set", pr=5, head_sha=HEAD, reason="docs only here")[0], 502
        )

    def test_a_provider_without_a_method_answers_501(self):
        class Bare:
            gate_repo, self_login = REPO, "me"

            def authorize(self, h, a, k=None):
                return "owner"

        r = reg.Registry()
        self.m.register(r, Bare())
        route, groups = r.match("POST", "/api/change-gate/bypass")
        out = route.handler(
            reg.Request(
                "POST",
                "/api/change-gate/bypass",
                body={"on": False, "confirm": True},
                headers={},
                groups=groups,
            )
        )
        self.assertEqual(out[0], 501)

    def test_a_failed_log_write_is_a_warning_not_a_failure(self):
        (Path(self.tmp.name) / "dashboard").mkdir(parents=True, exist_ok=True)
        self.m._log_path = lambda: (
            Path(self.tmp.name) / "dashboard"
        )  # a directory, so the append fails
        st, out = self.bypass(False)
        self.assertEqual((st, out["state"]), (200, "off"))
        self.assertIn("log line was not written", out["warning"])


class Off(unittest.TestCase):
    def test_with_no_provider_nothing_is_registered_or_created(self):
        env = dict(os.environ)
        os.environ.pop("OPSCENTER_CHANGE_GATE_PROVIDER", None)
        try:
            with tempfile.TemporaryDirectory() as d:
                os.environ["OPSCENTER_STATE_DIR"] = d
                sys.modules.pop("stores", None)
                r = reg.Registry()
                on = opt.register(r)
                self.assertNotIn("change_gate", on)
                self.assertFalse([p for _, p in r.paths() if "change-gate" in p])
                self.assertEqual(os.listdir(d), [])
        finally:
            os.environ.clear()
            os.environ.update(env)


if __name__ == "__main__":
    unittest.main()
