"""The server: the gate (Host, Origin, preflight, body cap), the registry and error mapping, static serving (jail, fallback, ETag,
gzip) and the route table against the real modules on a scratch state tree."""

import gzip
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import app  # noqa: E402
import gate  # noqa: E402
import registry as reg  # noqa: E402


class Boom(Exception):
    status = 418


class Served(unittest.TestCase):
    registry_factory = None

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="server-test-"))
        self.dist = self.d / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text("<html>app</html>")
        (self.dist / "assets" / "a.js").write_text("x" * 3000)
        (self.d / "secret.txt").write_text("secret")
        self._env = dict(os.environ)
        self.registry = self.make_registry()
        self.srv = app.make_server(self.registry, self.dist)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.d, ignore_errors=True)

    def make_registry(self):
        r = reg.Registry()
        r.get("/api/ok", lambda q: {"ok": True})
        r.get("/api/echo", lambda q: {"q": q.arg("q"), "n": q.query.get("n")})
        r.get("/api/boom", lambda q: (_ for _ in ()).throw(Boom("teapot")))
        r.get("/api/value", lambda q: (_ for _ in ()).throw(ValueError("bad value")))
        r.get("/api/key", lambda q: (_ for _ in ()).throw(KeyError("nope")))
        r.get("/api/crash", lambda q: (_ for _ in ()).throw(RuntimeError("secret detail")))
        r.get("/api/big", lambda q: {"rows": ["x" * 50] * 100})
        r.get("/api/one-on-ones", lambda q: {"private": True})
        r.get("/api/file", lambda q: (200, b"raw", "application/octet-stream", {"X-Extra": "1"}))
        r.post("/api/write", lambda q: {"got": q.body})
        r.post("/api/status", lambda q: (201, {"made": True}))
        return r

    def call(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        h.update(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        out = (r.status, dict(r.getheaders()), raw)
        c.close()
        return out

    def js(self, *a, **kw):
        s, h, raw = self.call(*a, **kw)
        if h.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return s, h, json.loads(raw or b"null")


class Gate(Served):
    def test_a_foreign_host_is_refused_and_a_loopback_one_served(self):
        self.assertEqual(self.js("GET", "/api/ok", host="evil.example:80")[0], 403)
        self.assertEqual(self.js("GET", "/api/ok", host=f"localhost:{self.port}")[0], 200)
        os.environ["OPSCENTER_ALLOWED_HOSTS"] = "ops.example.com"
        self.assertEqual(self.js("GET", "/api/ok", host="ops.example.com")[0], 200)

    def test_a_cross_origin_write_is_refused_and_a_same_origin_or_originless_one_passes(self):
        self.assertEqual(
            self.js("POST", "/api/write", {"a": 1}, {"Origin": "https://evil.example"})[0], 403
        )
        self.assertEqual(
            self.js("POST", "/api/write", {"a": 1}, {"Sec-Fetch-Site": "cross-site"})[0], 403
        )
        self.assertEqual(
            self.js("POST", "/api/write", {"a": 1}, {"Origin": f"http://127.0.0.1:{self.port}"})[2],
            {"got": {"a": 1}},
        )
        self.assertEqual(self.js("POST", "/api/write", {"a": 2})[2], {"got": {"a": 2}})

    def test_a_preflight_is_answered_only_for_a_listed_origin_and_never_with_a_wildcard(self):
        s, h, _ = self.call("OPTIONS", "/api/write", headers={"Origin": "https://plugin.example"})
        self.assertEqual(s, 403)
        os.environ["OPSCENTER_PLUGIN_ORIGINS"] = "https://plugin.example"
        s, h, _ = self.call("OPTIONS", "/api/write", headers={"Origin": "https://plugin.example"})
        self.assertEqual((s, h.get("Access-Control-Allow-Origin")), (204, "https://plugin.example"))
        s, h, _ = self.call("GET", "/api/ok")
        self.assertNotIn("Access-Control-Allow-Origin", h)

    def test_the_body_cap_and_a_bad_body(self):
        os.environ["OPSCENTER_MAX_BODY"] = "10"
        gate.MAX_BODY = 10
        try:
            self.assertEqual(self.js("POST", "/api/write", {"a": "x" * 50})[0], 413)
        finally:
            gate.MAX_BODY = 1_048_576
        self.assertEqual(self.js("POST", "/api/write", b"not json")[0], 400)

    def test_security_headers_and_cache_classes(self):
        s, h, _ = self.js("GET", "/api/ok")
        self.assertEqual(
            (h["X-Content-Type-Options"], h["X-Frame-Options"], h["Cache-Control"]),
            ("nosniff", "DENY", "no-cache"),
        )
        self.assertEqual(self.js("GET", "/api/one-on-ones")[1]["Cache-Control"], "no-store")
        self.assertEqual(self.js("POST", "/api/write", {})[1]["Cache-Control"], "no-store")


class Dispatch(Served):
    def test_unknown_and_wrong_method_paths(self):
        self.assertEqual(self.js("GET", "/api/missing")[0], 404)
        self.assertEqual(self.js("GET", "/api/write")[0], 405)
        self.assertEqual(self.js("POST", "/api/ok", {})[0], 405)

    def test_query_arguments_and_the_statuses_handlers_map_to(self):
        self.assertEqual(self.js("GET", "/api/echo?q=hi&n=1&n=2")[2], {"q": "hi", "n": ["1", "2"]})
        self.assertEqual(
            self.js("GET", "/api/boom")[0:1] + (self.js("GET", "/api/boom")[2],),
            (418, {"error": "teapot"}),
        )
        self.assertEqual(self.js("GET", "/api/value")[0], 400)
        self.assertEqual(self.js("GET", "/api/key")[0], 404)
        s, _, body = self.js("GET", "/api/crash")
        self.assertEqual(
            (s, body), (502, {"error": "read failed"})
        )  # no internal detail reaches the client

    def test_a_handler_may_answer_a_status_or_a_file(self):
        self.assertEqual(self.js("POST", "/api/status", {})[0:1], (201,))
        s, h, raw = self.call("GET", "/api/file")
        self.assertEqual((s, raw, h["X-Extra"]), (200, b"raw", "1"))

    def test_etag_304_and_gzip(self):
        s, h, raw = self.call("GET", "/api/big", headers={"Accept-Encoding": "gzip"})
        self.assertEqual((s, h.get("Content-Encoding")), (200, "gzip"))
        self.assertEqual(len(json.loads(gzip.decompress(raw))["rows"]), 100)
        s2, _, _ = self.call("GET", "/api/big", headers={"If-None-Match": h["ETag"]})
        self.assertEqual(s2, 304)

    def test_head_answers_like_get_without_a_body(self):
        s, h, raw = self.call("HEAD", "/api/ok")
        self.assertEqual((s, raw), (200, b""))

    def test_registry_refuses_a_write_declared_as_a_read(self):
        with self.assertRaises(ValueError):
            reg.Registry().add("POST", "/x", lambda q: 1, "read")
        with self.assertRaises(ValueError):
            reg.Registry().add("GET", "/x", lambda q: 1, "write")


class Static(Served):
    def test_the_app_assets_and_the_single_page_fallback(self):
        s, h, raw = self.call("GET", "/")
        self.assertEqual(
            (s, raw, h["Content-Type"]), (200, b"<html>app</html>", "text/html; charset=utf-8")
        )
        self.assertEqual(self.call("GET", "/reviews/42")[2], b"<html>app</html>")
        s, h, raw = self.call("GET", "/assets/a.js", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(
            (h["Content-Type"], h.get("Content-Encoding")),
            ("text/javascript; charset=utf-8", "gzip"),
        )
        self.assertEqual(self.call("GET", "/assets/missing.js")[0], 404)

    def test_traversal_and_symlink_escapes_are_refused(self):
        for p in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
            s, _, raw = self.call("GET", p)
            self.assertNotEqual(raw, b"secret", p)
        (self.dist / "link.txt").symlink_to(self.d / "secret.txt")
        s, _, raw = self.call("GET", "/link.txt")
        self.assertNotEqual(raw, b"secret")


class Routes(unittest.TestCase):
    """The route table against the real modules on a scratch state tree."""

    PEOPLE = False  # True turns the people slot on (OPSCENTER_PEOPLE), as a consumer that supplies it does
    TRACKER = False  # True turns the tracker slot on (OPSCENTER_TRACKER), as a consumer on the reference tracker does

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="routes-test-"))
        self._env = dict(os.environ)
        os.environ.update(
            OPSCENTER_ROOT=str(self.d),
            OPSCENTER_STATE_DIR=str(self.d / "state"),
            OPSCENTER_AGENT_HOME=str(self.d / "agent"),
            # The consumption feed defaults to a file in the real home, so a machine that has one would add a badge to every zero shape test.
            CORE_CONSUMPTION_FILE=str(self.d / "no-consumption.json"),
        )
        for k in (
            "OPSCENTER_PEOPLE_PARAMS",
            "BUILDS_CONFIG",
            "OPSCENTER_REWRITE_CMD",
            "OPSCENTER_SERVED_BOARD",
        ):
            os.environ.pop(k, None)
        os.environ.pop("OPSCENTER_PEOPLE", None)
        os.environ.pop("OPSCENTER_TRACKER", None)
        if self.TRACKER:
            os.environ["OPSCENTER_TRACKER"] = "1"
        if self.PEOPLE:
            os.environ["OPSCENTER_PEOPLE"] = str(HERE.parent / "people" / "one_on_ones.py")
        for m in ("stores", "routes"):
            sys.modules.pop(m, None)
        import routes

        self.routes = routes
        self.registry = routes.build()
        self.srv = app.make_server(self.registry, None)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.d, ignore_errors=True)

    def js(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request(
            method,
            path,
            body=json.dumps(body).encode() if body is not None else None,
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw or b"null")

    def test_every_registered_route_names_a_function_that_exists(self):
        names = {r.name for r in self.registry.routes}
        self.assertIn("builds.get", names)
        self.assertNotIn("one_on_ones.board", names)  # the people slot is off here
        self.assertNotIn("yearly_reviews.get_all", names)
        for r in self.registry.routes:
            if "." in r.name:
                mod, fn = r.name.split(".", 1)
                self.assertTrue(hasattr(sys.modules[mod], fn), r.name)
        # reads are GET only, writes are POST only
        self.assertTrue(
            all((r.method == "POST") == (r.kind == "write") for r in self.registry.routes)
        )

    def test_the_automation_approve_route_answers_with_no_provider(self):
        names = {r.name for r in self.registry.routes}
        self.assertIn("automation_approve.approve", names)
        self.assertEqual(self.js("POST", "/api/automation/approve", {})[0], 400)
        self.assertEqual(self.js("POST", "/api/automation/approve", {"key": "auto-none"})[0], 409)
        self.assertEqual(self.js("GET", "/api/automation/approve")[0], 405)

    def test_routes_reports_how_many_routes_loaded(self):
        status, body = self.js("GET", "/api/routes")
        self.assertEqual(status, 200)
        self.assertGreater(body["count"], 50)
        self.assertEqual(set(body), {"count"})

    def test_health_and_the_handled_store_round_trip_with_restore(self):
        self.assertEqual(self.js("GET", "/api/health"), (200, {"ok": True}))
        s, body = self.js(
            "POST", "/api/action-handled", {"fp": "ac_1", "act": "resolved", "summary": "done"}
        )
        self.assertEqual(body["handled"]["ac_1"]["act"], "resolved")
        self.assertEqual(body["handled"]["ac_1"]["via"], "ops-center")
        self.assertIn("ac_1", self.js("GET", "/api/action-handled")[1]["handled"])
        self.js(
            "POST",
            "/api/action-handled",
            {"fp": "ac_2", "act": "snoozed", "until": "2099-01-01T00:00:00Z"},
        )
        self.js("POST", "/api/action-handled", {"fp": "ac_1", "act": "restore"})
        self.assertEqual(sorted(self.js("GET", "/api/action-handled")[1]["handled"]), ["ac_2"])

    def test_the_item_is_snapshotted_from_the_served_board(self):
        board = self.d / "board.json"
        board.write_text(
            json.dumps(
                {"items": [{"fp": "ac_9", "key": "k", "title": "A title", "priority": "high"}]}
            )
        )
        os.environ["OPSCENTER_SERVED_BOARD"] = str(board)
        self.js("POST", "/api/action-handled", {"fp": "ac_9", "act": "ignored"})
        self.assertEqual(
            self.js("GET", "/api/action-handled")[1]["handled"]["ac_9"]["item"]["title"], "A title"
        )

    def test_approve_queues_approved_and_rejected_and_sends_changes_to_the_feedback_file(self):
        s, body = self.js(
            "POST",
            "/api/approve",
            {
                "decisions": [
                    {"fp": "a", "act": "approved", "body_sha": "s1", "title": "T"},
                    {"fp": "b", "act": "rejected", "reason": "no"},
                    {"fp": "c", "act": "changes", "reason": "reword", "title": "C"},
                    {"fp": "d", "act": "weird"},
                    {"act": "approved"},
                ]
            },
        )
        self.assertEqual(body, {"queued": 3})
        dash = self.d / "state" / "dashboard"
        rows = [json.loads(x) for x in (dash / "approve-inbox.jsonl").read_text().splitlines()]
        self.assertEqual(
            [(r["fp"], r["act"]) for r in rows], [("a", "approved"), ("b", "rejected")]
        )
        self.assertEqual(rows[1]["reason"], "no")
        self.assertEqual(
            json.loads((dash / "proposal-feedback.json").read_text())["feedback"]["c"]["status"],
            "open",
        )
        self.assertEqual(self.js("POST", "/api/approve", {"decisions": "x"})[0], 400)

    def test_modules_that_are_present_answer_with_an_empty_state(self):
        s, body = self.js("GET", "/api/builds")
        self.assertEqual(s, 200)
        self.assertIsInstance(body["pipelines"], list)
        s, body = self.js("GET", "/api/one-on-ones")
        self.assertEqual(
            s, 404
        )  # the people slot is off by default: no route, the people pages hide
        s, body = self.js("GET", "/api/ac-routing")
        self.assertEqual(s, 200)
        self.assertIn("rules", body)

    def test_model_accounts_with_no_provider_answer_empty_and_a_fallback_order_write_is_unsupported(
        self,
    ):
        for k in ("OPSCENTER_MODEL_ACCOUNTS_PROVIDER", "OPSCENTER_MODEL_ACCOUNTS_ALLOW_POOL_READ"):
            os.environ.pop(k, None)
        s, body = self.js("GET", "/api/infra/accounts")
        self.assertEqual((s, body["accounts"], body["ledger"]), (200, [], None))
        s, body = self.js("GET", "/api/llm-fallback")
        self.assertEqual((s, body["active"]), (200, None))
        self.assertEqual(
            self.js("GET", "/api/infra/fallback-order")[1], {"order": [], "writable": False}
        )
        self.assertEqual(self.js("POST", "/api/infra/fallback-order", {"ids": ["a"]})[0], 501)

    def test_the_restart_card_is_empty_with_no_script_and_a_write_is_501(self):
        os.environ.pop("OPSCENTER_RUNTIME_RESTART_SCRIPT", None)
        s, body = self.js("GET", "/api/hermes-restart")
        self.assertEqual((s, body["configured"], body["alert"]), (200, False, None))
        self.assertEqual(self.js("POST", "/api/hermes-restart", {"action": "now"})[0], 501)
        self.assertEqual(self.js("POST", "/api/hermes-restart", {"action": "x"})[0], 400)

    def test_privileged_reviews_with_no_review_config_answer_empty_and_a_decision_is_501(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        try:
            s, body = self.js("GET", "/api/privileged-reviews")
            self.assertEqual((s, body["pending"]), (200, []))
            body = {"key": "destroy:1", "head_sha": "a" * 40}
            self.assertEqual(
                self.js("POST", "/api/platform-reviews/deployment/approve", body)[0], 501
            )
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_repo_review_approve_is_501_with_no_approver_and_409_with_a_reason_when_refused(self):
        os.makedirs(os.environ["OPSCENTER_STATE_DIR"], exist_ok=True)
        cfg = os.path.join(os.environ["OPSCENTER_STATE_DIR"], "approve-cfg.json")
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = cfg
        payload = {"repo": "core", "pr": 1, "head_sha": "a" * 40}
        try:
            with open(cfg, "w") as f:
                json.dump(
                    {"owner": "o", "repo_reviews": ["acme/core"], "core_lane_repo": "acme/core"}, f
                )
            s, body = self.js("POST", "/api/repo-reviews/approve", payload)
            self.assertEqual(s, 501)
            self.assertIn("approver", str(body))
            with open(cfg, "w") as f:
                json.dump(
                    {
                        "owner": "o",
                        "repo_reviews": ["acme/core"],
                        "core_lane_repo": "acme/core",
                        "approver": {"login": "a1"},
                    },
                    f,
                )
            s, body = self.js("POST", "/api/repo-reviews/approve", dict(payload, repo="other"))
            self.assertEqual(s, 409)
            self.assertIn("only for the lane repo", str(body))
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_repo_reviews_with_no_config_answer_empty(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        try:
            s, body = self.js("GET", "/api/repo-reviews")
            self.assertEqual((s, body["repos"]), (200, []))
            self.assertEqual(
                self.js("POST", "/api/repo-reviews/rerun", {"repo": "x", "pr": 1})[0], 400
            )
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_the_brief_route_with_nothing_configured_is_a_400(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        os.environ.pop("APPROVAL_BRIEF_MODEL_CMD", None)
        try:
            self.assertEqual(
                self.js("POST", "/api/reviews/brief", {"repo": "plan", "pr": 1})[0], 400
            )
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_plan_reviews_with_no_config_answer_empty_and_a_decision_is_501(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        try:
            s, body = self.js("GET", "/api/tf-reviews")
            self.assertEqual((s, body["pending"]), (200, []))
            self.assertEqual(self.js("POST", "/api/tf-reviews/approve", {"pr": 1})[0], 501)
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_other_reviews_with_no_config_answer_empty_and_a_write_is_501(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        try:
            s, body = self.js("GET", "/api/team-reviews")
            self.assertEqual((s, body["needs_me"]), (200, []))
            payload = {"pr": 1, "head_sha": "a" * 40}
            self.assertEqual(self.js("POST", "/api/team-reviews/merge", payload)[0], 501)
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_the_plans_routes_read_the_folder_and_refuse_a_path_outside_it(self):
        s, body = self.js("GET", "/api/plans")
        self.assertEqual(s, 200)
        self.assertIn("projects", body)
        self.assertEqual(self.js("GET", "/api/plans/file?path=../../etc/passwd")[0], 403)
        self.assertEqual(self.js("POST", "/api/plans/archive", {})[0], 400)
        self.assertEqual(
            self.js("POST", "/api/plans/create", {"key": "nonsense", "slug": "x"})[0], 400
        )

    def test_follow_up_starts_one_session_for_the_tracker_and_a_second_press_returns_it(self):
        plans = sys.modules["plans"]
        root = Path(str(plans.PLANS))
        (root / "projects/synthetic").mkdir(parents=True)
        (root / "projects/synthetic/tracker.md").write_text(
            "---\ntitle: Synthetic\ntype: tracker\nstatus: active\nupdated: 2026-10-20\n---\n## Next steps\n- [ ] one\n",
            encoding="utf-8",
        )
        fake = self.d / "fake_rt.py"
        fake.write_text(
            "import json, sys\nif sys.argv[1] == 'start':\n    a = json.loads(sys.argv[2])\n"
            "    print(json.dumps({'session_id': 's-' + a['fp'], 'pid': 7, 'prompt_has_steps': 'Open steps (1)' in a['prompt']}))\n"
            "else:\n    print('{}')\n"
        )
        os.environ["OPSCENTER_RUNTIME_CMD"] = json.dumps([sys.executable, str(fake)])
        s, body = self.js("POST", "/api/plans/follow-up", {"slug": "synthetic"})
        self.assertEqual(
            (s, body["fp"], body["session_id"], body["live"]),
            (200, "plan-synthetic", "s-plan-synthetic", True),
        )
        s, again = self.js("POST", "/api/plans/follow-up", {"slug": "synthetic"})
        self.assertEqual((s, again["session_id"]), (200, "s-plan-synthetic"))
        self.assertEqual(self.js("POST", "/api/plans/follow-up", {"slug": "nope"})[0], 404)

    def test_the_plans_write_routes_answer_a_taken_name_with_both_copies(self):
        plans = sys.modules["plans"]
        root = Path(str(plans.PLANS))
        (root / "library").mkdir(parents=True)
        (root / "archive/library").mkdir(parents=True)
        (root / "library/a-plan.md").write_text("---\ntitle: New\n---\n", encoding="utf-8")
        (root / "archive/library/a-plan.md").write_text("---\ntitle: Old\n---\n", encoding="utf-8")
        s, body = self.js("POST", "/api/plans/archive", {"path": "library/a-plan.md"})
        self.assertEqual(s, 409)
        self.assertEqual(body["collision"]["keep_both_to"], "archive/library/a-plan-2.md")
        self.assertEqual(body["collision"]["existing"]["title"], "Old")
        self.assertEqual(
            self.js(
                "POST", "/api/plans/archive", {"path": "library/a-plan.md", "on_conflict": "x"}
            )[0],
            403,
        )
        s, body = self.js(
            "POST", "/api/plans/archive", {"path": "library/a-plan.md", "on_conflict": "keep_both"}
        )
        self.assertEqual((s, body["to"]), (200, "archive/library/a-plan-2.md"))
        s, body = self.js("POST", "/api/plans/delete", {"path": "archive/library/a-plan.md"})
        self.assertEqual((s, body["deleted"]), (200, True))
        s, idx = self.js("GET", "/api/plans")
        self.assertEqual([r["path"] for r in idx["trash"]], ["archive/library/a-plan.md"])
        self.assertEqual(self.js("POST", "/api/plans/delete", {})[0], 400)
        self.assertEqual(self.js("POST", "/api/plans/undelete", {})[0], 400)
        self.assertEqual(
            self.js("POST", "/api/plans/undelete", {"name": "20260101T000000Z__library__nope.md"})[
                0
            ],
            404,
        )
        self.assertEqual(self.js("POST", "/api/plans/undelete", {"name": "../x"})[0], 403)
        s, body = self.js("POST", "/api/plans/undelete", {"name": body["trash"]})
        self.assertEqual((s, body["to"]), (200, "archive/library/a-plan.md"))

    def test_the_infra_routes_answer_empty_with_nothing_configured(self):
        for k in ("INFRA_REPOS", "INFRA_RUNNER_REPO", "OPSCENTER_INFRA_PROVIDER"):
            os.environ.pop(k, None)
        for path, key in (
            ("/api/infra/spend", "months"),
            ("/api/infra/cron", "jobs"),
            ("/api/infra/github", "prs"),
            ("/api/infra/runners", "runners"),
            ("/api/infra/live-jobs", "runs"),
        ):
            s, body = self.js("GET", path)
            self.assertEqual((s, body[key]), (200, []), path)
        self.assertEqual(self.js("GET", "/api/infra/badge")[1]["count"], 0)
        self.assertEqual(self.js("GET", "/api/infra/job-log?runner=r1")[0], 501)
        self.assertEqual(self.js("GET", "/api/infra/job-log?runner=../x")[0], 400)

    def test_owner_roots_with_nothing_configured_answer_empty_and_refuse_writes(self):
        os.environ["OWNER_ROOTS_CACHE"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "owner-roots"
        )
        try:
            s, body = self.js("GET", "/api/owner-roots")
            self.assertEqual(
                (s, body["items"], body["running"], body["signin"]), (200, [], False, None)
            )
            self.assertEqual(
                self.js("POST", "/api/owner-roots/apply", {"name": "x", "tier": "y"})[0], 404
            )
            self.assertEqual(self.js("POST", "/api/owner-roots/nope", {})[0], 404)
        finally:
            os.environ.pop("OWNER_ROOTS_CACHE", None)

    def test_badges_answer_the_zero_shape_with_nothing_configured(self):
        s, body = self.js("GET", "/api/badges")
        self.assertEqual((s, body["action_open"], body["knowledge"]), (200, [], 0))
        self.assertEqual(body["infra"]["count"], 0)
        self.assertEqual(body["problems"]["items"], [])
        self.assertEqual(body["problems"]["counts"]["total"], 0)

    def test_platform_reviews_with_no_config_answer_empty_and_a_write_is_501(self):
        os.environ["OPSCENTER_REVIEWS_CONFIG"] = os.path.join(
            os.environ["OPSCENTER_STATE_DIR"], "none.json"
        )
        try:
            s, body = self.js("GET", "/api/platform-reviews")
            self.assertEqual((s, body["needs_me"], body["counts"]["needs_me"]), (200, [], 0))
            payload = {"pr": 1, "head_sha": "a" * 40}
            for path in ("approve", "request-changes", "approve-merge", "mark-ready"):
                self.assertEqual(self.js("POST", f"/api/platform-reviews/{path}", payload)[0], 501)
        finally:
            os.environ.pop("OPSCENTER_REVIEWS_CONFIG", None)

    def test_the_run_routes_refuse_what_is_not_configured(self):
        os.environ.pop("INFRA_TASKS", None)
        self.assertEqual(self.js("POST", "/api/builds/dispatch", {"pipeline": "nope"})[0], 404)
        self.assertEqual(self.js("POST", "/api/builds/dispatch", {})[0], 404)
        s, body = self.js("GET", "/api/infra/tasks")
        self.assertEqual((s, body), (200, []))
        self.assertEqual(self.js("POST", "/api/infra/backup/run", {"what": "backup"})[0], 404)

    def test_the_runtime_routes_answer_with_no_runtime_configured_by_default(self):
        os.environ.pop("OPSCENTER_RUNTIME_CMD", None)
        s, body = self.js("GET", "/api/tackle")
        self.assertEqual((s, body["runtime"]["configured"]), (200, False))
        for path, payload in (
            ("/api/tackle", {"fp": "x"}),
            ("/api/jira/tackle", {"key": "A-1"}),
            ("/api/pr/discuss", {"repo": "o/r", "pr": 1}),
            ("/api/eng-backlog/tackle", {"uid": "x"}),
            ("/api/doc-coverage/tackle", {"id": "x"}),
            ("/api/plans/follow-up", {"slug": "x"}),
        ):
            s, body = self.js("POST", path, payload)
            self.assertEqual((s, body["error"]), (501, "no runtime configured"), path)

    def test_a_curation_hint_dismiss_has_a_route_and_an_unknown_entry_is_a_404(self):
        for payload in ({}, {"uid": "no-such-entry", "key": "stale:"}):
            s, body = self.js("POST", "/api/eng-backlog/dismiss", payload)
            self.assertEqual(s, 404)
            self.assertNotEqual(body.get("error"), "not found")

    def test_the_sessions_route_is_absent_without_the_verb(self):
        os.environ["OPSCENTER_RUNTIME_CMD"] = json.dumps([sys.executable, "-c", "print('{}')"])
        self.assertEqual(self.js("GET", "/api/runtime/sessions")[0], 404)
        self.assertNotIn("runtime_slot.get_chats", {r.name for r in self.registry.routes})

    def test_the_documentation_coverage_page_answers_empty_without_files(self):
        s, body = self.js("GET", "/api/doc-coverage")
        self.assertEqual((s, body["things"], body["open_count"]), (200, [], 0))
        self.assertEqual(
            self.js("POST", "/api/doc-coverage/handle", {"id": "x", "act": "snooze"})[0], 404
        )

    def test_a_refused_provider_answers_403_with_the_reason(self):
        os.environ["OPSCENTER_MODEL_ACCOUNTS_PROVIDER"] = "nocolon"
        s, body = self.js("GET", "/api/infra/accounts")
        self.assertEqual(s, 403)
        self.assertIn("provider must be", body["error"])

    def test_a_module_error_keeps_its_own_status(self):
        self.assertEqual(
            self.js("POST", "/api/one-on-ones/topic", {"person": "nobody", "title": "x"})[0], 404
        )

    def test_the_tracker_routes_are_a_404_with_the_slot_off_never_a_502(self):
        names = {r.name for r in self.registry.routes}
        self.assertFalse({n for n in names if n.startswith(("work.", "needs_me."))})
        for method, path in (
            ("GET", "/api/jira/sprint"),
            ("GET", "/api/jira/sprints"),
            ("GET", "/api/jira/sprint-trend"),
            ("GET", "/api/jira/backlog"),
            ("GET", "/api/jira/approvals"),
            ("GET", "/api/jira/transitions?key=A-1"),
            ("GET", "/api/jira/needs-me"),
            ("POST", "/api/sprint-move"),
            ("POST", "/api/jira/sprint-remove"),
            ("POST", "/api/jira/transition"),
            ("POST", "/api/jira/needs-me/decide"),
        ):
            body = {} if method == "POST" else None
            self.assertEqual(self.js(method, path, body)[0], 404, path)
        self.assertEqual(self.js("GET", "/api/health")[0], 200)


class RoutesWithPeople(unittest.TestCase):
    """The people slot turned on (OPSCENTER_PEOPLE): the 1:1 board, its writes and the yearly store answer."""

    def setUp(self):
        self.inner = Routes("test_modules_that_are_present_answer_with_an_empty_state")
        self.inner.PEOPLE = True
        self.inner.setUp()

    def tearDown(self):
        self.inner.tearDown()

    def test_the_people_routes_answer_with_an_empty_state(self):
        js = self.inner.js
        s, body = js("GET", "/api/one-on-ones")
        self.assertEqual((s, body["people"]), (200, []))
        self.assertEqual(js("GET", "/api/yearly-reviews")[0], 200)
        names = {r.name for r in self.inner.registry.routes}
        self.assertIn("one_on_ones.board", names)
        self.assertEqual(js("GET", "/api/action-center/replied")[0], 200)
        self.assertEqual(
            js("POST", "/api/one-on-ones/topic", {"person": "nobody", "title": "x"})[0], 400
        )


class RoutesWithTracker(unittest.TestCase):
    """The tracker slot turned on (OPSCENTER_TRACKER): the work routes exist and keep their own statuses."""

    def setUp(self):
        self.inner = Routes("test_modules_that_are_present_answer_with_an_empty_state")
        self.inner.TRACKER = True
        self.inner.setUp()

    def tearDown(self):
        self.inner.tearDown()

    def test_the_tracker_routes_are_registered_and_a_module_error_keeps_its_own_status(self):
        names = {r.name for r in self.inner.registry.routes}
        self.assertIn("work.sprint", names)
        self.assertIn("needs_me.items", names)
        s, body = self.inner.js(
            "POST", "/api/jira/needs-me/decide", {"key": "not a key", "decision": "close"}
        )
        self.assertEqual(s, 400)


class RoutesWithDataFiles(unittest.TestCase):
    """The data file form of the slots (modules/data_slots.py, DESIGN.md 12.74): the pages' reads come from plain files, read only."""

    def setUp(self):
        self.inner = Routes("test_modules_that_are_present_answer_with_an_empty_state")
        os.environ["OPSCENTER_TRACKER_FILES"] = "1"
        os.environ["OPSCENTER_PEOPLE_FILES"] = "1"
        self.inner.setUp()
        self.slots = Path(os.environ["OPSCENTER_STATE_DIR"]) / "slots"

    def tearDown(self):
        self.inner.tearDown()
        os.environ.pop("OPSCENTER_TRACKER_FILES", None)
        os.environ.pop("OPSCENTER_PEOPLE_FILES", None)

    def put(self, rel, text):
        f = self.slots / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def test_the_slots_are_on_and_a_missing_file_is_an_empty_page_not_a_404(self):
        for path, key in (
            ("/api/jira/sprint", "items"),
            ("/api/jira/backlog", "items"),
            ("/api/jira/approvals", "pending"),
            ("/api/jira/needs-me", "items"),
            ("/api/one-on-ones", "people"),
        ):
            s, body = self.inner.js("GET", path)
            self.assertEqual(s, 200, path)
            self.assertEqual(body[key], [], path)
            self.assertTrue(body["generated_utc"], path)
        s, body = self.inner.js("GET", "/api/jira/needs-me")
        self.assertEqual((body["count"], body["live_ok"]), (0, True))
        self.assertEqual(self.inner.js("GET", "/api/action-center/replied"), (200, {"replied": []}))

    def test_the_replied_chips_come_from_their_file_and_have_no_reopen_write(self):
        self.put("people/replied.json", json.dumps({"replied": [{"id": "a", "first": "Sam"}]}))
        s, body = self.inner.js("GET", "/api/action-center/replied")
        self.assertEqual((s, body["replied"][0]["id"]), (200, "a"))
        self.put("people/replied.json", json.dumps({"replied": "x"}))
        self.assertEqual(self.inner.js("GET", "/api/action-center/replied")[0], 502)
        s, _ = self.inner.js("POST", "/api/action-center/replied/reopen", {"id": "a"})
        self.assertEqual(s, 404)

    def test_a_file_is_served_with_its_own_rows_and_a_derived_count(self):
        self.put("tracker/backlog.json", json.dumps({"items": [{"key": "A-1"}, {"key": "A-2"}]}))
        self.put(
            "tracker/needs-me.json",
            json.dumps(
                {"items": [{"key": "A-1", "phase": "needs_me"}, {"key": "A-2", "phase": "closing"}]}
            ),
        )
        s, body = self.inner.js("GET", "/api/jira/backlog")
        self.assertEqual((s, body["count"], body["items"][0]["key"]), (200, 2, "A-1"))
        s, body = self.inner.js("GET", "/api/jira/needs-me")
        self.assertEqual(body["count"], 1)

    def test_a_bad_file_is_an_error_the_page_shows_never_an_empty_page(self):
        self.put("tracker/sprint.json", "{not json")
        s, _ = self.inner.js("GET", "/api/jira/sprint")
        self.assertEqual(s, 502)
        self.put("tracker/approvals.json", "[]")
        s, _ = self.inner.js("GET", "/api/jira/approvals")
        self.assertEqual(s, 502)
        self.put("people/board.json", json.dumps({"people": "x"}))
        s, _ = self.inner.js("GET", "/api/one-on-ones")
        self.assertEqual(s, 502)

    def test_every_tracker_answer_says_it_is_read_only_and_a_file_cannot_claim_otherwise(self):
        paths = ("sprint", "backlog", "approvals", "needs-me")
        for name in paths:
            self.assertIs(self.inner.js("GET", f"/api/jira/{name}")[1]["read_only"], True, name)
            self.put(f"tracker/{name}.json", json.dumps({"read_only": False}))
            self.assertIs(self.inner.js("GET", f"/api/jira/{name}")[1]["read_only"], True, name)

    def test_a_pending_change_says_whether_the_decision_route_takes_its_key(self):
        self.put(
            "tracker/approvals.json",
            json.dumps({"pending": [{"key": "ABC-12"}, {"key": "C0001"}, {}], "inflight": []}),
        )
        rows = self.inner.js("GET", "/api/jira/approvals")[1]["pending"]
        self.assertEqual([r["can_decide"] for r in rows], [True, False, False])

    def test_no_tracker_write_has_a_route(self):
        for path in ("transition", "issue", "issue/update", "sprint-move", "sprint-remove"):
            s, _ = self.inner.js("POST", f"/api/jira/{path}", {"key": "A-1"})
            self.assertEqual(s, 404, path)
        self.assertEqual(self.inner.js("GET", "/api/jira/transitions?key=A-1")[0], 404)

    def test_it_is_read_only_and_the_provider_routes_are_not_registered(self):
        names = {r.name for r in self.inner.registry.routes}
        self.assertNotIn("work.sprint", names)
        self.assertNotIn("one_on_ones.board", names)
        self.assertNotIn("needs_me.decide", names)
        s, _ = self.inner.js(
            "POST", "/api/jira/needs-me/decide", {"key": "A-1", "decision": "close"}
        )
        self.assertEqual(s, 404)


class RoutesWithChats(unittest.TestCase):
    """The runtime declares the optional `sessions` verb: the picker route exists and a follow up can target a chat."""

    def setUp(self):
        self.fake = Path(tempfile.mkdtemp(prefix="chats-fake-")) / "rt.py"
        self.fake.write_text(
            "import json, sys\na = json.loads(sys.argv[2])\n"
            "if sys.argv[1] == 'sessions':\n"
            "    rows = [{'id': 'chat-1', 'title': 'Alpha', 'source': 'cli', 'last_active': ''}]\n"
            "    print(json.dumps({'sessions': [r for r in rows if a.get('id') in (None, r['id'])]}))\n"
            "elif sys.argv[1] == 'start':\n"
            "    print(json.dumps({'session_id': a.get('target_session') or 's-new'}))\n"
            "else:\n    print('{}')\n"
        )
        self.pre = dict(os.environ)
        os.environ["OPSCENTER_RUNTIME_CMD"] = json.dumps([sys.executable, str(self.fake)])
        os.environ["OPSCENTER_RUNTIME_VERBS"] = "sessions"
        self.inner = Routes("test_modules_that_are_present_answer_with_an_empty_state")
        self.inner.setUp()
        os.environ["OPSCENTER_RUNTIME_CMD"] = json.dumps([sys.executable, str(self.fake)])
        os.environ["OPSCENTER_RUNTIME_VERBS"] = "sessions"

    def tearDown(self):
        self.inner.tearDown()
        os.environ.clear()
        os.environ.update(self.pre)
        shutil.rmtree(self.fake.parent, ignore_errors=True)

    def test_the_route_lists_chats_and_a_follow_up_goes_into_the_picked_one(self):
        js = self.inner.js
        s, body = js("GET", "/api/runtime/sessions?q=alp")
        self.assertEqual((s, [c["id"] for c in body["sessions"]]), (200, ["chat-1"]))
        self.assertTrue(js("GET", "/api/tackle")[1]["runtime"]["sessions"])
        root = Path(str(sys.modules["plans"].PLANS))
        (root / "projects/pickerplan").mkdir(parents=True, exist_ok=True)
        (root / "projects/pickerplan/tracker.md").write_text(
            "---\ntitle: Synthetic\ntype: tracker\nstatus: active\nupdated: 2026-10-20\n---\n## Next steps\n- [ ] one\n",
            encoding="utf-8",
        )
        s, body = js("POST", "/api/plans/follow-up", {"slug": "pickerplan", "session_id": "gone"})
        self.assertEqual(s, 400)
        self.assertIn("not open any more", body["error"])
        s, body = js("POST", "/api/plans/follow-up", {"slug": "pickerplan", "session_id": "chat-1"})
        self.assertEqual((s, body["session_id"]), (200, "chat-1"))


if __name__ == "__main__":
    unittest.main()
