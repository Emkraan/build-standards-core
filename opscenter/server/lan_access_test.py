"""LAN access of the server (section 22): the bind decision, the gate by peer address, the form, the cookie, the Host list and the provider."""

import http.client
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "modules"))

import app  # noqa: E402
import gate  # noqa: E402
import lan_access as la  # noqa: E402
import lan_login as ll  # noqa: E402
import registry as reg  # noqa: E402

PW = "correct horse battery"
LAN = "192.0.2.50"


class Fast(unittest.TestCase):
    def setUp(self):
        self.old = ll.MIN_ROUNDS
        ll.MIN_ROUNDS = 1000
        self.d = Path(tempfile.mkdtemp(prefix="lan-access-"))
        self.env = {
            "OPSCENTER_LAN_LOGIN_FILE": str(self.d / "login.json"),
            "OPSCENTER_LAN_STATE_FILE": str(self.d / "state.json"),
        }
        self._env = dict(os.environ)

    def tearDown(self):
        ll.MIN_ROUNDS = self.old
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.d, ignore_errors=True)

    def login(self):
        return la.make_login(self.env)


class LockParameters(Fast):
    def test_unset_or_bad_values_keep_the_defaults(self):
        for env in (
            {},
            {"OPSCENTER_LAN_LOCK_AFTER": "x"},
            {"OPSCENTER_LAN_LOCK_AFTER": "-3", "OPSCENTER_LAN_LOCK_SECONDS": "0"},
        ):
            lg = la.make_login({**self.env, **env})
            self.assertEqual((lg.lock_after, lg.lock_seconds), (ll.LOCK_AFTER, ll.LOCK_SECONDS))

    def test_the_environment_sets_the_limit_and_the_window(self):
        lg = la.make_login(
            {**self.env, "OPSCENTER_LAN_LOCK_AFTER": "3", "OPSCENTER_LAN_LOCK_SECONDS": "90"}
        )
        self.assertEqual((lg.lock_after, lg.lock_seconds), (3, 90))


class BindDecision(Fast):
    def test_no_file_binds_loopback(self):
        self.assertEqual(la.bind_host(self.env), "127.0.0.1")

    def test_damaged_file_binds_loopback(self):
        (self.d / "login.json").write_text("{not json")
        self.assertEqual(la.bind_host(self.env), "127.0.0.1")
        (self.d / "login.json").write_text(
            json.dumps({"v": 1, "user": "a", "salt": "00", "rounds": 5, "hash": "00"})
        )
        self.assertEqual(la.bind_host(self.env), "127.0.0.1")

    def test_valid_file_binds_wide_and_is_private(self):
        self.login().set_password("owner", PW)
        self.assertEqual(la.bind_host(self.env), "0.0.0.0")
        self.assertEqual(stat.S_IMODE((self.d / "login.json").stat().st_mode), 0o600)

    def test_environment_bind_wins(self):
        self.login().set_password("owner", PW)
        self.assertEqual(la.bind_host({**self.env, "OPSCENTER_HOST": "127.0.0.1"}), "127.0.0.1")
        self.assertEqual(la.bind_host({**self.env, "OPSCENTER_HOST": "192.0.2.9"}), "192.0.2.9")


class HostList(unittest.TestCase):
    def test_lan_hosts(self):
        port = 8766
        ok = lambda v, lan: gate.host_value_ok(v, port, lan)  # noqa: E731
        self.assertTrue(ok(f"127.0.0.1:{port}", False))
        self.assertFalse(ok(f"{LAN}:{port}", False))  # off: loopback only
        self.assertTrue(ok(f"{LAN}:{port}", True))  # an IPv4 literal on the port
        self.assertFalse(ok(f"{LAN}:9999", True))
        self.assertFalse(ok(LAN, True))
        self.assertFalse(
            ok(f"rebind.example.com:{port}", True)
        )  # a name that only resolves to the host
        name = sorted(gate.local_names())[-1]
        self.assertTrue(ok(f"{name}:{port}", True))
        self.assertFalse(ok(f"{name}:{port}", False))

    def test_listed_name(self):
        os.environ["OPSCENTER_ALLOWED_HOSTS"] = "ops.example.test:8766"
        try:
            self.assertTrue(gate.host_value_ok("ops.example.test:8766", 8766, True))
        finally:
            del os.environ["OPSCENTER_ALLOWED_HOSTS"]


class Served(Fast):
    https = False

    def setUp(self):
        super().setUp()
        self.lg = self.login()
        self.lg.set_password("owner", PW)
        r = reg.Registry()
        r.get("/api/ok", lambda q: {"ok": True})
        r.get("/api/health", lambda q: {"up": True})
        r.post("/api/write", lambda q: {"wrote": True})
        dist = self.d / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<html>app</html>")
        gate_ = la.LanGate(
            self.lg,
            https=self.https,
            peer_of=lambda h: h.headers.get("X-Test-Peer") or h.client_address[0],
        )
        self.srv = app.make_server(r, dist, lan=gate_)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def call(self, method, path, peer=LAN, host=None, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"{LAN}:{self.port}", "X-Test-Peer": peer, **(headers or {})}
        if body is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        out = (r.status, dict(r.getheaders()), data)
        c.close()
        return out

    def sign_in(self, password=PW, extra="", peer=LAN):
        return self.call(
            "POST",
            "/login",
            peer=peer,
            body=urllib.parse.urlencode({"user": "owner", "password": password}) + extra,
        )

    def cookie_of(self, headers):
        return headers["Set-Cookie"].split(";", 1)[0]


class Gate(Served):
    def test_loopback_peer_is_never_gated(self):
        code, _, _ = self.call("GET", "/api/ok", peer="127.0.0.1", host=f"127.0.0.1:{self.port}")
        self.assertEqual(code, 200)
        code, _, body = self.call("GET", "/", peer="::1", host=f"127.0.0.1:{self.port}")
        self.assertEqual(code, 200)

    def test_page_redirects_and_api_is_401(self):
        code, h, _ = self.call("GET", "/")
        self.assertEqual((code, h["Location"]), (303, "/login"))
        self.assertEqual(self.call("GET", "/api/ok")[0], 401)
        self.assertEqual(self.call("POST", "/api/write", body="")[0], 401)

    def test_only_health_is_open(self):
        self.assertEqual(self.call("GET", "/api/health")[0], 200)

    def test_forged_headers_change_nothing(self):
        for hdrs in (
            {"X-Forwarded-For": "127.0.0.1"},
            {"Forwarded": "for=127.0.0.1"},
            {"X-Real-IP": "127.0.0.1"},
        ):
            self.assertEqual(self.call("GET", "/api/ok", headers=hdrs)[0], 401)

    def test_forged_host_is_refused(self):
        self.assertEqual(self.call("GET", "/api/ok", host="evil.example.test")[0], 403)
        self.assertEqual(
            self.call("GET", "/login", host=f"rebind.example.test:{self.port}")[0], 403
        )

    def test_form_is_served_without_a_session(self):
        code, h, body = self.call("GET", "/login")
        self.assertEqual(code, 200)
        self.assertIn(b'name="password"', body)
        self.assertNotIn(b"Trust this device", body)  # only over https
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertEqual(h["X-Frame-Options"], "DENY")

    def test_sign_in_sets_a_session_cookie_and_opens_the_gate(self):
        code, h, _ = self.sign_in()
        self.assertEqual((code, h["Location"]), (303, "/"))
        cookie = h["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertNotIn("Secure", cookie)
        self.assertIn(f"Max-Age={ll.SESSION_SECONDS}", cookie)
        self.assertEqual(self.call("GET", "/api/ok", headers={"Cookie": self.cookie_of(h)})[0], 200)
        self.assertEqual(self.call("GET", "/", headers={"Cookie": self.cookie_of(h)})[0], 200)
        self.assertEqual(self.lg.devices(), [])  # no trust over plain http

    def test_wrong_password_and_lockout(self):
        for _ in range(5):
            self.assertEqual(self.sign_in("wrong wrong wrong")[0], 401)
        code, h, _ = self.sign_in(PW)  # the sixth, even with the right one
        self.assertEqual(code, 429)
        self.assertNotIn("Set-Cookie", h)
        self.assertEqual(self.call("GET", "/api/ok")[0], 429)
        self.assertEqual(
            self.sign_in(PW, peer="192.0.2.77")[0], 303
        )  # another address is not locked

    def test_cross_origin_login_post_is_refused(self):
        body = urllib.parse.urlencode({"user": "owner", "password": PW})
        code, _, _ = self.call(
            "POST", "/login", body=body, headers={"Origin": "http://evil.example.test"}
        )
        self.assertEqual(code, 403)

    def test_oversized_form_is_refused(self):
        self.assertEqual(self.call("POST", "/login", body="a=" + "x" * 5000)[0], 413)

    def test_logout_ends_the_session(self):
        _, h, _ = self.sign_in()
        cookie = self.cookie_of(h)
        code, h2, _ = self.call("POST", "/logout", headers={"Cookie": cookie})
        self.assertEqual(code, 303)
        self.assertIn("Max-Age=0", h2["Set-Cookie"])
        self.assertEqual(self.call("GET", "/api/ok", headers={"Cookie": cookie})[0], 401)

    def test_new_password_signs_everything_out(self):
        _, h, _ = self.sign_in()
        cookie = self.cookie_of(h)
        self.lg.set_password("owner", PW + " two")
        self.assertEqual(self.call("GET", "/api/ok", headers={"Cookie": cookie})[0], 401)

    def test_no_login_file_refuses_a_lan_peer(self):
        (self.d / "login.json").unlink()
        self.assertEqual(self.call("GET", "/api/ok")[0], 403)
        self.assertEqual(
            self.call("GET", "/api/ok", peer="127.0.0.1", host=f"127.0.0.1:{self.port}")[0], 200
        )


class Trusted(Served):
    https = True

    def test_trust_needs_https_and_sets_secure_long_cookie(self):
        code, h, _ = self.sign_in(extra="&trust=1")
        self.assertEqual(code, 303)
        self.assertIn("Secure", h["Set-Cookie"])
        self.assertIn(f"Max-Age={ll.DEVICE_DAYS * 86400}", h["Set-Cookie"])
        rows = self.lg.devices()
        self.assertEqual(len(rows), 1)
        self.assertIn(LAN, rows[0]["label"])
        self.assertNotIn(
            self.cookie_of(h).split("=", 1)[1], json.dumps((self.d / "state.json").read_text())
        )  # a hash, never the token
        self.assertIn(b"Trust this device", self.call("GET", "/login")[2])

    def test_untrusted_sign_in_is_a_session(self):
        _, h, _ = self.sign_in()
        self.assertIn(f"Max-Age={ll.SESSION_SECONDS}", h["Set-Cookie"])
        self.assertEqual(self.lg.devices(), [])


class Provider(Fast):
    def test_provider_wires_the_store(self):
        lg = self.login()
        p = la.LanProvider(lg, https=True, targets=[{"host": LAN}])
        self.assertFalse(p.lan()["lan_login"])
        lg.set_password("owner", PW)
        got = p.lan()
        self.assertTrue(got["lan_login"])
        self.assertTrue(got["https"])
        self.assertEqual(got["targets"], [{"host": LAN}])
        t1 = lg.sign_in(LAN, "owner", PW, https=True, label="A", trust=True)
        lg.sign_in(LAN, "owner", PW, https=True, label="B", trust=True)
        rows = p.trusted()
        self.assertEqual({r["label"] for r in rows}, {"A", "B"})
        self.assertTrue(all(set(r) == {"id", "label", "last_used", "expires"} for r in rows))
        self.assertTrue(p.signout(rows[0]["id"])["ok"])
        self.assertEqual(len(p.trusted()), 1)
        self.assertEqual(p.signout_all()["ok"], True)
        self.assertEqual(p.trusted(), [])
        self.assertEqual(lg.decide(LAN, "/api/ok", t1), "deny")

    def test_env_targets_drop_junk(self):
        os.environ["OPSCENTER_LAN_TARGETS"] = f"{LAN}, host.local, bad host!, "
        self.assertEqual(
            [t["host"] for t in la.LanProvider(self.login()).targets], [LAN, "host.local"]
        )

    def test_label_is_bounded(self):
        self.assertEqual(la.device_label("Mozilla iPhone Safari/604", LAN), f"iPhone Safari {LAN}")
        self.assertLessEqual(len(la.device_label("x" * 9999, "a" * 500)), ll.MAX_LABEL)


if __name__ == "__main__":
    unittest.main()
