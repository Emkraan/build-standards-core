"""hermes/phone_access.py: the pinned plugin install and drift check, the key, the TLS files, the edge and the gateway check."""

import http.client
import io
import json
import socket
import ssl
import stat
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from support import ROOT, Work, load

pa = load("phone_access", "hermes/phone_access.py")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = pa.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def git(cwd, *args):
    r = subprocess.run(
        [
            "git",
            "-C",
            str(cwd),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@users.noreply.github.com",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return r.stdout.strip()


class Plugin(Work):
    def setUp(self):
        super().setUp()
        self.src = self.dir / "src"
        (self.src / "pkg" / "plug").mkdir(parents=True)
        (self.src / "pkg" / "plug" / "plugin.yaml").write_text("name: plug\nversion: 1.0.0\n")
        (self.src / "pkg" / "plug" / "__init__.py").write_text("X = 1\n")
        git(self.src, "init", "-q")
        git(self.src, "add", ".")
        git(self.src, "commit", "-q", "-m", "one")
        self.sha1 = git(self.src, "rev-parse", "HEAD")
        (self.src / "pkg" / "plug" / "plugin.yaml").write_text("name: plug\nversion: 1.1.0\n")
        git(self.src, "commit", "-q", "-am", "two")
        self.sha2 = git(self.src, "rev-parse", "HEAD")
        self.home = self.dir / "home"
        self.pin = self.dir / "plug.pin"
        self.reg = self.dir / "tools.json"
        self.reg.write_text(
            json.dumps(
                {
                    "tools": [
                        {
                            "id": "plug-id",
                            "plugin": "plug",
                            "pin": {
                                "repository": str(self.src),
                                "path": "pkg/plug",
                                "commit": self.sha1,
                                "version": "1.0.0",
                            },
                        }
                    ]
                }
            )
        )
        p = mock.patch.object(pa, "REGISTRY", self.reg)
        p.start()
        self.addCleanup(p.stop)

    def base(self, *more):
        return ["--home", str(self.home), "plugin", "--id", "plug-id", "--no-enable", *more]

    def test_check_before_install_is_drift_then_install_then_check_is_ok(self):
        self.assertEqual(run(*self.base("--check"))[0], 1)
        code, out, _ = run(*self.base())
        self.assertEqual(code, 0, out)
        self.assertTrue((self.home / "plugins" / "plug" / "plugin.yaml").is_file())
        self.assertEqual(
            (self.home / "plugins" / "plug" / ".pinned-sha").read_text().strip(), self.sha1
        )
        code, out, _ = run(*self.base("--check"))
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "ok"))

    def test_a_second_install_changes_nothing(self):
        run(*self.base())
        marker = self.home / "plugins" / "plug" / "marker"
        marker.write_text("keep")
        code, out, _ = run(*self.base())
        self.assertEqual(code, 0)
        self.assertIn("already at the pinned commit", out)
        self.assertTrue(marker.exists())

    def test_a_changed_installed_plugin_is_drift(self):
        run(*self.base())
        (self.home / "plugins" / "plug" / ".pinned-sha").write_text(self.sha2 + "\n")
        self.assertEqual(run(*self.base("--check"))[0], 1)

    def test_a_pin_file_and_a_parameter_override_the_registry_in_that_order(self):
        run(*self.base())
        self.pin.write_text(f"# comment\ncommit={self.sha2}\nversion=1.1.0\n")
        self.assertEqual(run(*self.base("--check", "--pin-file", str(self.pin)))[0], 1)
        code, _, _ = run(*self.base("--pin-file", str(self.pin)))
        self.assertEqual(code, 0)
        self.assertEqual(run(*self.base("--check", "--pin-file", str(self.pin)))[0], 0)
        self.assertEqual(
            run(*self.base("--check", "--pin-file", str(self.pin), "--commit", self.sha1))[0], 1
        )

    def test_a_branch_a_short_sha_and_a_missing_field_are_refused(self):
        for bad in ("main", self.sha1[:12]):
            code, _, err = run(*self.base("--check", "--commit", bad))
            self.assertEqual(code, 2, bad)
            self.assertIn("40 character", err)
        self.reg.write_text(json.dumps({"tools": [{"id": "plug-id", "plugin": "plug"}]}))
        code, _, err = run(*self.base("--check"))
        self.assertEqual(code, 2)
        self.assertIn("no repository, path, commit", err)

    def test_a_version_that_does_not_match_the_pin_is_not_installed(self):
        code, _, err = run(*self.base("--version", "9.9.9"))
        self.assertEqual(code, 1)
        self.assertIn("pin says 9.9.9", err)
        self.assertFalse((self.home / "plugins" / "plug").exists())

    def test_the_real_registry_pins_a_full_commit_with_every_field(self):
        shipped = json.loads((ROOT / "hermes" / "tools.json").read_text(encoding="utf8"))["tools"]
        pin = next(t for t in shipped if t["id"] == "phone-push")["pin"]
        self.assertEqual(set(pin), {"repository", "path", "commit", "version"})
        self.assertRegex(pin["commit"], r"^[0-9a-f]{40}$")


class Key(Work):
    def test_the_key_is_staged_once_with_mode_0600_and_never_printed(self):
        env = self.dir / ".env"
        env.write_text("OTHER=1")
        code, out, _ = run("key", "--env-file", str(env))
        self.assertEqual(code, 0)
        text = env.read_text()
        value = [x for x in text.splitlines() if x.startswith("API_SERVER_KEY=")][0].split("=", 1)[
            1
        ]
        self.assertNotIn(value, out)
        self.assertGreaterEqual(len(value), 16)
        self.assertIn("API_SERVER_ENABLED=true", text)
        self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
        run("key", "--env-file", str(env))
        self.assertEqual(env.read_text(), text)


class Gateway(Work):
    LOG = (
        "x INFO gateway.run: \u2713 api_server connected\n"
        "x INFO gateway.run: Gateway running with 1 platform(s)\n"
    )

    def check(self, text):
        log = self.dir / "agent.log"
        log.write_text(text)
        return run("gateway-check", "--log", str(log))[0]

    def test_only_the_api_server_connected_passes(self):
        self.assertEqual(self.check(self.LOG), 0)

    def test_a_bot_connected_fails(self):
        bad = self.LOG.replace(
            "x INFO gateway.run: Gateway running",
            "x INFO gateway.run: \u2713 chatbot connected\nx INFO gateway.run: Gateway running",
        ).replace("1 platform", "2 platform")
        self.assertEqual(self.check(bad), 1)

    def test_only_the_latest_start_counts(self):
        old = "x \u2713 chatbot connected\nx Gateway running with 2 platform(s)\n"
        stop = "x Shutdown phase: all adapters disconnected at +1s\n"
        self.assertEqual(self.check(old + stop + self.LOG), 0)

    def test_a_log_with_no_start_or_missing_is_exit_2(self):
        self.assertEqual(self.check("nothing\n"), 2)
        self.assertEqual(run("gateway-check", "--log", str(self.dir / "none.log"))[0], 2)


class Edge(Work):
    def test_the_edge_serves_tls_forwards_headers_and_the_body_and_needs_a_certificate(self):
        class Up(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps(
                    {"auth": self.headers.get("Authorization", ""), "path": self.path}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        up = HTTPServer(("127.0.0.1", 0), Up)
        threading.Thread(target=up.serve_forever, daemon=True).start()
        self.addCleanup(up.server_close)
        self.addCleanup(up.shutdown)
        tls = self.dir / "tls"
        code, out, _ = run("tls", "--dir", str(tls), "--host", "localhost", "--ip", "127.0.0.1")
        self.assertEqual(code, 0, out)
        before = (tls / "edge.crt").read_bytes()
        code, out, _ = run("tls", "--dir", str(tls), "--host", "localhost", "--ip", "127.0.0.1")
        self.assertIn("kept", out)
        self.assertEqual((tls / "edge.crt").read_bytes(), before)
        self.assertEqual(stat.S_IMODE((tls / "edge.key").stat().st_mode), 0o600)
        run(
            "tls",
            "--dir",
            str(tls),
            "--host",
            "localhost",
            "--host",
            "other.example",
            "--ip",
            "127.0.0.1",
        )
        self.assertNotEqual((tls / "edge.crt").read_bytes(), before)
        edge = pa.serve_edge("127.0.0.1", 0, f"http://127.0.0.1:{up.server_port}", tls)
        threading.Thread(target=edge.serve_forever, daemon=True).start()
        self.addCleanup(edge.server_close)
        self.addCleanup(edge.shutdown)
        url = f"https://localhost:{edge.server_port}/v1/x?q=1"
        trusted = ssl.create_default_context(cafile=str(tls / "ca.crt"))
        req = urllib.request.Request(url, headers={"Authorization": "Bearer k"})
        with urllib.request.urlopen(req, context=trusted, timeout=10) as r:
            self.assertEqual(json.loads(r.read()), {"auth": "Bearer k", "path": "/v1/x?q=1"})
        with self.assertRaises(OSError):  # a client without the authority fails closed
            urllib.request.urlopen(url, context=ssl.create_default_context(), timeout=10)

    def test_an_upgrade_request_is_tunnelled_both_ways(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)

        def echo():
            conn, _ = listener.accept()
            with conn:
                seen = b""
                while b"\r\n\r\n" not in seen:
                    seen += conn.recv(4096)
                conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n")
                conn.sendall(b"hello " + conn.recv(16))

        threading.Thread(target=echo, daemon=True).start()
        tls = self.dir / "tls"
        run("tls", "--dir", str(tls), "--host", "localhost")
        edge = pa.serve_edge("127.0.0.1", 0, f"http://127.0.0.1:{listener.getsockname()[1]}", tls)
        threading.Thread(target=edge.serve_forever, daemon=True).start()
        self.addCleanup(edge.server_close)
        self.addCleanup(edge.shutdown)
        ctx = ssl.create_default_context(cafile=str(tls / "ca.crt"))
        conn = socket.create_connection(("127.0.0.1", edge.server_port), timeout=10)
        with ctx.wrap_socket(conn, server_hostname="localhost") as s:
            s.sendall(
                b"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n"
            )
            got = b""
            while b"hello" not in got:
                s.sendall(b"phone")
                got += s.recv(4096)
        self.assertIn(b"101 Switching Protocols", got)
        self.assertIn(b"hello phone", got)

    def test_the_edge_refuses_a_non_loopback_upstream(self):
        code, _, err = run("edge", "--dir", str(self.dir), "--upstream", "http://10.0.0.5:8642")
        self.assertEqual(code, 2)


class EdgeAccessLog(unittest.TestCase):
    """The edge writes one line per answer with its status and never the query."""

    def serve(self, handler):
        server = HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_each_answer_logs_method_path_and_status_and_never_the_query(self):
        class Up(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(404 if self.path.startswith("/missing") else 200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        up = self.serve(Up)
        edge = self.serve(pa.make_handler(f"http://127.0.0.1:{up.server_port}", None))
        dead = self.serve(pa.make_handler("http://127.0.0.1:1", None))
        err = io.StringIO()
        real, sys.stderr = sys.stderr, err
        try:
            for server, path in (
                (edge, "/ok?key=SECRETVALUE"),
                (edge, "/missing"),
                (dead, "/down"),
            ):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                conn.request("GET", path)
                conn.getresponse().read()
                conn.close()
        finally:
            sys.stderr = real
        lines = [ln for ln in err.getvalue().splitlines() if ln.startswith("edge: ")]
        self.assertEqual(
            lines, ["edge: GET /ok -> 200", "edge: GET /missing -> 404", "edge: GET /down -> 502"]
        )
        self.assertNotIn("SECRETVALUE", err.getvalue())


def make_tls(d, *extra):
    code, out, err = run("tls", "--dir", str(d), "--host", "localhost", "--ip", "127.0.0.1", *extra)
    assert code == 0, out + err
    return d


def der_fingerprint(pem_file):
    import hashlib

    der = ssl.PEM_cert_to_DER_cert(pem_file.read_text())
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i : i + 2] for i in range(0, 64, 2))


class Certificate(Work):
    def test_the_facts_are_read_from_the_files_and_match_an_independent_fingerprint(self):
        tls = make_tls(self.dir / "tls")
        f = pa.certificate_facts(tls, ["127.0.0.1", "localhost"])
        self.assertTrue(f["ok"], f)
        self.assertEqual(f["ca_fingerprint"], der_fingerprint(tls / "ca.crt"))
        self.assertEqual((f["names"], f["ips"]), (["localhost"], ["127.0.0.1"]))
        self.assertRegex(f["server_expires"], r"^20\d\d-\d\d-\d\d$")
        self.assertRegex(f["ca_expires"], r"^20\d\d-\d\d-\d\d$")

    def test_an_address_the_certificate_lacks_reads_as_not_ok(self):
        tls = make_tls(self.dir / "tls")
        f = pa.certificate_facts(tls, ["127.0.0.1", "192.0.2.50"])
        self.assertFalse(f["ok"])
        self.assertEqual(f["uncovered"], ["192.0.2.50"])
        self.assertIn("192.0.2.50", " ".join(f["reasons"]))

    def test_a_missing_or_damaged_file_never_raises_and_never_reads_as_fine(self):
        self.assertFalse(pa.certificate_facts(self.dir / "none")["ok"])
        tls = make_tls(self.dir / "tls")
        (tls / "edge.crt").write_text("not a certificate")
        f = pa.certificate_facts(tls)
        self.assertFalse(f["ok"])
        self.assertIsNone(f["server_expires"])
        (tls / "ca.crt").unlink()
        self.assertIn(
            "the authority certificate cannot be read", pa.certificate_facts(tls)["reasons"]
        )

    def test_an_expired_certificate_is_not_ok(self):
        tls = make_tls(self.dir / "tls")
        real = subprocess.run

        def fake(cmd, *a, **k):
            if "-checkend" in cmd:
                return subprocess.CompletedProcess(cmd, 1, b"", b"")
            return real(cmd, *a, **k)

        with mock.patch.object(pa.subprocess, "run", fake):
            f = pa.certificate_facts(tls)
        self.assertFalse(f["ok"])
        self.assertIn("the edge certificate has expired", f["reasons"])

    def test_status_prints_json_and_exits_1_when_not_ok(self):
        tls = make_tls(self.dir / "tls")
        code, out, _ = run("status", "--dir", str(tls), "--address", "127.0.0.1")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["certificate"]["ok"])
        code, out, _ = run("status", "--dir", str(tls), "--address", "192.0.2.50")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["certificate"]["uncovered"], ["192.0.2.50"])
        self.assertNotIn("PRIVATE KEY", out)


class TrustPage(Work):
    def serve(self, tls, upstream_port):
        trust = {"dir": str(tls), "trust_port": 0, "edge_port": 0}
        edge = pa.serve_edge("127.0.0.1", 0, f"http://127.0.0.1:{upstream_port}", tls, trust)
        threading.Thread(target=edge.serve_forever, daemon=True).start()
        self.addCleanup(edge.server_close)
        self.addCleanup(edge.shutdown)
        trust["edge_port"] = edge.server_port
        plain = pa.serve_trust_listener("127.0.0.1", 0, trust)
        trust["trust_port"] = plain.server_port
        threading.Thread(target=plain.serve_forever, daemon=True).start()
        self.addCleanup(plain.server_close)
        self.addCleanup(plain.shutdown)
        return edge, plain

    def upstream(self):
        seen = []

        class Up(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization", "")))
                code = 200 if self.headers.get("Authorization") == "Bearer k" else 401
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()

        up = HTTPServer(("127.0.0.1", 0), Up)
        threading.Thread(target=up.serve_forever, daemon=True).start()
        self.addCleanup(up.server_close)
        self.addCleanup(up.shutdown)
        return up, seen

    def test_the_trust_page_needs_no_key_and_other_paths_still_do(self):
        tls = make_tls(self.dir / "tls")
        up, seen = self.upstream()
        edge, plain = self.serve(tls, up.server_port)
        ctx = ssl.create_default_context(cafile=str(tls / "ca.crt"))
        base = f"https://localhost:{edge.server_port}"
        with urllib.request.urlopen(base + "/lan-trust", context=ctx, timeout=10) as r:
            page = r.read().decode()
            self.assertEqual(r.status, 200)
        self.assertEqual(seen, [], "the trust page never reaches the upstream")
        self.assertIn(der_fingerprint(tls / "ca.crt"), page)
        for word in ("iPhone", "Android", "Certificate Trust Settings", "CA certificate", "ca.crt"):
            self.assertIn(word, page)
        self.assertIn(f"http://127.0.0.1:{plain.server_port}/lan-trust", page)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/v1/x", context=ctx, timeout=10)
        self.assertEqual(e.exception.code, 401)
        self.assertEqual(seen, [("/v1/x", "")])

    def test_only_the_public_authority_certificate_is_served_never_a_key(self):
        tls = make_tls(self.dir / "tls")
        up, _ = self.upstream()
        edge, plain = self.serve(tls, up.server_port)
        with urllib.request.urlopen(
            f"http://127.0.0.1:{plain.server_port}/lan-trust/ca.crt", timeout=10
        ) as r:
            body = r.read()
            self.assertEqual(r.headers["Content-Type"], "application/x-x509-ca-cert")
        self.assertEqual(body, (tls / "ca.crt").read_bytes())
        self.assertNotIn(b"PRIVATE KEY", body)
        for path in ("/ca.key", "/lan-trust/ca.key", "/edge.key", "/lan-trust/../ca.key"):
            conn = http.client.HTTPConnection("127.0.0.1", plain.server_port, timeout=10)
            conn.request("GET", path, headers={"Host": f"127.0.0.1:{plain.server_port}"})
            resp = conn.getresponse()
            self.assertNotEqual(resp.status, 200, path)
            self.assertNotIn(b"PRIVATE KEY", resp.read())
        (tls / "ca.crt").write_text(
            "-----BEGIN EC PRIVATE KEY-----\nx\n"
        )  # a key in the wrong file is never served
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(
                f"http://127.0.0.1:{plain.server_port}/lan-trust/ca.crt", timeout=10
            )
        self.assertEqual(e.exception.code, 404)

    def test_plain_http_redirects_to_the_host_typed_and_refuses_a_name_the_certificate_lacks(self):
        tls = make_tls(self.dir / "tls")
        up, _ = self.upstream()
        edge, plain = self.serve(tls, up.server_port)
        conn = http.client.HTTPConnection("127.0.0.1", plain.server_port, timeout=10)
        conn.request("GET", "/signin?next=%2F", headers={"Host": f"localhost:{plain.server_port}"})
        resp = conn.getresponse()
        self.assertEqual(resp.status, 308)
        self.assertEqual(
            resp.getheader("Location"), f"https://localhost:{edge.server_port}/signin?next=%2F"
        )
        resp.read()
        conn.request("GET", "/signin", headers={"Host": "evil.example"})
        resp = conn.getresponse()
        self.assertEqual(resp.status, 400)
        self.assertIsNone(resp.getheader("Location"))

    def test_the_default_route_address_comes_first(self):
        facts = {"ips": ["192.0.2.30", "192.0.2.10", "192.0.2.20"], "names": ["b.local", "a.local"]}
        with mock.patch.object(pa, "default_route_address", return_value="192.0.2.20"):
            self.assertEqual(
                pa.trust_addresses(facts),
                ["192.0.2.20", "192.0.2.10", "192.0.2.30", "a.local", "b.local"],
            )


class FakeLaunchctl:
    """A service manager: loaded labels, an unload that takes a few polls, and a log of calls."""

    def __init__(self, slow_unload=0, fail_bootstrap=False):
        self.loaded, self.calls, self.slow, self.pending = set(), [], slow_unload, {}
        self.fail_bootstrap = fail_bootstrap

    def __call__(self, *args):
        self.calls.append(args)
        verb = args[0]
        label = args[1].rsplit("/", 1)[-1] if verb in ("print", "bootout") else None
        ok = subprocess.CompletedProcess(args, 0, "", "")
        if verb == "print":
            if label in self.pending:
                self.pending[label] -= 1
                if self.pending[label] <= 0:
                    self.loaded.discard(label)
                    del self.pending[label]
            if label in self.loaded:
                return subprocess.CompletedProcess(args, 0, "state = running\n\tpid = 4242\n", "")
            return subprocess.CompletedProcess(args, 113, "", "not found")
        if verb == "bootout":
            if self.slow:
                self.pending[label] = self.slow
            else:
                self.loaded.discard(label)
            return ok
        if verb == "bootstrap":
            if self.fail_bootstrap:
                return subprocess.CompletedProcess(args, 5, "", "Bootstrap failed")
            self.loaded.add(plistlib_label(args[2]))
            return ok
        return ok

    def verbs(self):
        return [c[0] for c in self.calls if c[0] != "print"]


def plistlib_label(path):
    import plistlib

    with open(path, "rb") as fh:
        return plistlib.load(fh)["Label"]


class Install(Work):
    def args(self, tls, **extra):
        a = [
            "--home", str(self.dir / "home"),
            "install", "--dir", str(tls), "--label", "test.edge.one",
            "--agents-dir", str(self.dir / "agents"),
            "--env-file", str(self.dir / "home" / ".env"),
        ]  # fmt: skip
        for k, v in extra.items():
            a += [f"--{k.replace('_', '-')}"] + ([] if v is True else [str(v)])
        return a

    def go(self, fake, *argv):
        with (
            mock.patch.object(pa, "launchctl", fake),
            mock.patch.object(pa.time, "sleep", lambda s: None),
        ):
            return run(*argv)

    def test_a_second_run_leaves_one_definition_and_bounces_nothing(self):
        import plistlib

        tls = make_tls(self.dir / "tls")
        fake = FakeLaunchctl()
        code, out, err = self.go(fake, *self.args(tls))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(fake.verbs(), ["bootstrap"])
        code, out, _ = self.go(fake, *self.args(tls))
        self.assertEqual(code, 0)
        self.assertIn("unchanged", out)
        self.assertEqual(fake.verbs(), ["bootstrap"], "a second run neither unloads nor loads")
        self.assertEqual([p.name for p in (self.dir / "agents").iterdir()], ["test.edge.one.plist"])
        plist = plistlib.loads((self.dir / "agents" / "test.edge.one.plist").read_bytes())
        self.assertTrue(plist["RunAtLoad"], "starts after a reboot")
        self.assertTrue(plist["KeepAlive"], "restarts when it dies")
        self.assertEqual(plist["ProgramArguments"][2], "edge")
        self.assertIn("9124", plist["ProgramArguments"])
        self.assertNotIn("PRIVATE KEY", json.dumps(plist, default=str))

    def test_a_changed_setting_waits_for_the_unload_then_loads_the_new_definition(self):
        tls = make_tls(self.dir / "tls")
        fake = FakeLaunchctl(slow_unload=3)
        self.go(fake, *self.args(tls))
        code, out, err = self.go(fake, *self.args(tls, port=9200))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(fake.verbs(), ["bootstrap", "bootout", "bootstrap"])
        self.assertIn(
            "9200",
            pa.plistlib.loads((self.dir / "agents" / "test.edge.one.plist").read_bytes())[
                "ProgramArguments"
            ],
        )

    def test_it_exits_non_zero_when_the_service_is_not_loaded_at_the_end(self):
        tls = make_tls(self.dir / "tls")
        code, _, err = self.go(FakeLaunchctl(fail_bootstrap=True), *self.args(tls))
        self.assertEqual(code, 1)
        self.assertIn("not loaded", err)

    def test_an_older_definition_is_removed_and_a_local_override_is_merged(self):
        tls = make_tls(self.dir / "tls")
        agents = self.dir / "agents"
        agents.mkdir()
        (agents / "older.edge.plist").write_bytes(pa.plistlib.dumps({"Label": "older.edge"}))
        fake = FakeLaunchctl()
        fake.loaded.add("older.edge")
        override = self.dir / "override"
        override.write_text("# note\nNO_COLOR=1\nbad line\n")
        code, out, err = self.go(
            fake, *self.args(tls, override_file=override, replace_label="older.edge")
        )
        self.assertEqual(code, 0, out + err)
        self.assertEqual([p.name for p in agents.iterdir()], ["test.edge.one.plist"])
        self.assertNotIn("older.edge", fake.loaded)
        plist = pa.plistlib.loads((agents / "test.edge.one.plist").read_bytes())
        self.assertEqual(plist["EnvironmentVariables"], {"NO_COLOR": "1"})

    def test_it_stages_the_key_once_never_prints_it_and_refuses_bad_input(self):
        tls = make_tls(self.dir / "tls")
        code, out, _ = self.go(FakeLaunchctl(), *self.args(tls, no_load=True))
        env = (self.dir / "home" / ".env").read_text()
        key = [x for x in env.splitlines() if x.startswith("API_SERVER_KEY=")][0].split("=", 1)[1]
        self.assertNotIn(key, out)
        self.go(FakeLaunchctl(), *self.args(tls, no_load=True))
        self.assertEqual(
            (self.dir / "home" / ".env").read_text(), env, "the key is staged only when missing"
        )
        self.assertEqual(
            self.go(
                FakeLaunchctl(),
                "--home",
                str(self.dir / "home"),
                "install",
                "--dir",
                str(tls),
                "--label",
                "x",
            )[0],
            2,
        )
        self.assertEqual(self.go(FakeLaunchctl(), *self.args(self.dir / "empty"))[0], 2)
        self.assertEqual(
            self.go(FakeLaunchctl(), *self.args(tls, upstream="http://10.0.0.5:8642"))[0], 2
        )

    def test_the_service_state_is_read_from_the_manager_and_unknown_when_it_cannot_be(self):
        fake = FakeLaunchctl()
        fake.loaded.add("test.edge.one")
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        with mock.patch.object(pa, "launchctl", fake):
            st = pa.service_state("test.edge.one", listener.getsockname()[1])
            gone = pa.service_state("nope")
        self.assertEqual(
            (st["loaded"], st["running"], st["pid"], st["port_open"]), (True, True, 4242, True)
        )
        self.assertEqual((gone["loaded"], gone["running"]), (False, False))
        with mock.patch.object(pa, "launchctl", side_effect=FileNotFoundError):
            unknown = pa.service_state("test.edge.one", 1)
        self.assertEqual(
            (unknown["loaded"], unknown["running"], unknown["pid"]), (None, None, None)
        )


class ServiceCommands(Work):
    """Issue 404, item 3: start, stop, restart and health for the installed edge."""

    def go(self, fake, *argv):
        with (
            mock.patch.object(pa, "launchctl", fake),
            mock.patch.object(pa.time, "sleep", lambda s: None),
        ):
            return run(*argv)

    def base(self, verb, *extra):
        return [verb, "--label", "test.edge.one", "--agents-dir", str(self.dir / "agents"), *extra]

    def definition(self):
        (self.dir / "agents").mkdir(exist_ok=True)
        (self.dir / "agents" / "test.edge.one.plist").write_bytes(
            pa.plistlib.dumps({"Label": "test.edge.one"})
        )

    def test_start_loads_the_installed_definition_and_is_a_no_op_when_running(self):
        self.definition()
        fake = FakeLaunchctl()
        code, out, err = self.go(fake, *self.base("start"))
        self.assertEqual((code, fake.verbs()), (0, ["bootstrap"]), out + err)
        code, out, _ = self.go(fake, *self.base("start"))
        self.assertEqual((code, fake.verbs()), (0, ["bootstrap"]))
        self.assertIn("already running", out)

    def test_start_without_a_definition_is_a_usage_error_and_a_failed_load_exits_1(self):
        self.assertEqual(self.go(FakeLaunchctl(), *self.base("start"))[0], 2)
        self.definition()
        self.assertEqual(self.go(FakeLaunchctl(fail_bootstrap=True), *self.base("start"))[0], 1)

    def test_stop_unloads_and_keeps_the_definition(self):
        self.definition()
        fake = FakeLaunchctl()
        self.go(fake, *self.base("start"))
        code, out, _ = self.go(fake, *self.base("stop"))
        self.assertEqual(code, 0)
        self.assertNotIn("test.edge.one", fake.loaded)
        self.assertTrue((self.dir / "agents" / "test.edge.one.plist").is_file())
        self.assertIn("already stopped", self.go(fake, *self.base("stop"))[1])

    def test_restart_kicks_a_loaded_service_and_starts_one_that_is_not_loaded(self):
        self.definition()
        fake = FakeLaunchctl()
        code, _, _ = self.go(fake, *self.base("restart"))
        self.assertEqual((code, fake.verbs()), (0, ["bootstrap"]))
        code, out, _ = self.go(fake, *self.base("restart"))
        self.assertEqual(code, 0)
        self.assertEqual(fake.verbs(), ["bootstrap", "kickstart"])
        self.assertEqual([c for c in fake.calls if c[0] == "kickstart"][0][1], "-k")

    def test_health_is_ok_for_a_running_edge_and_fails_for_each_missing_part(self):
        tls = make_tls(self.dir / "tls")
        edge = pa.serve_edge("127.0.0.1", 0, "http://127.0.0.1:1", tls)
        threading.Thread(target=edge.serve_forever, daemon=True).start()
        self.addCleanup(edge.server_close)
        self.addCleanup(edge.shutdown)
        port = edge.server_address[1]
        fake = FakeLaunchctl()
        fake.loaded.add("test.edge.one")
        args = self.base("health", "--dir", str(tls), "--port", str(port), "--trust-port", "0")
        code, out, _ = self.go(fake, *args)
        got = json.loads(out)
        self.assertEqual((code, got["ok"]), (0, True), out)
        self.assertTrue(got["checks"]["tls_handshake"])
        code, out, _ = self.go(FakeLaunchctl(), *args)
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["checks"]["service_running"])
        closed = self.base("health", "--dir", str(tls), "--port", "1", "--trust-port", "0")
        code, out, _ = self.go(fake, *closed)
        checks = json.loads(out)["checks"]
        self.assertEqual(
            (code, checks["edge_port_open"], checks["tls_handshake"]), (1, False, False)
        )
        self.assertTrue(json.loads(out)["service"] is not None)
        (tls / "edge.crt").write_text("damaged")
        self.assertEqual(self.go(fake, *args)[0], 1, "an unreadable certificate reads as not ok")


if __name__ == "__main__":
    unittest.main()
