import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import phone_pairing as pp  # noqa: E402
import registry as reg  # noqa: E402


class Source:
    def __init__(self, devices=None, boom=None, allow=True):
        self.devs, self.boom, self.allow, self.calls = devices, boom, allow, []

    def authorize(self, headers, action, key):
        return "me" if self.allow else None

    def status(self):
        return {
            "api_reachable": True,
            "edge_covers_host": False,
            "plugin_pinned": "yes",
            "only_api_connected": None,
        }

    def devices(self):
        if self.boom:
            raise self.boom
        return self.devs

    def pair(self):
        return {"link": "app://pair?code=SECRET"}

    def test(self, ident):
        self.calls.append(("test", ident))
        return {"ok": True, "detail": "sent"}

    def remove(self, ident):
        self.calls.append(("remove", ident))
        return {"ok": True}


def handler(provider, name):
    r = reg.Registry()
    pp.register(r, provider)
    return next(x.handler for x in r.routes if x.name == f"phone_pairing.{name}")


def req(body=None, headers=None):
    return reg.Request("POST", "/x", body=body, headers=headers or {})


class Pairing(unittest.TestCase):
    def test_read_keeps_known_status_as_true_false_or_unknown_and_cleans_devices(self):
        out = pp.read(Source([{"id": "d1", "name": " Phone  A "}, {"id": "bad id"}, "x"]))
        self.assertEqual(out["status"]["api_reachable"], True)
        self.assertEqual(out["status"]["edge_covers_host"], False)
        self.assertIsNone(out["status"]["plugin_pinned"])
        self.assertEqual([d["id"] for d in out["devices"]], ["d1"])
        self.assertEqual(out["devices"][0]["name"], "Phone A")

    def test_a_failing_source_is_an_error_never_an_empty_list(self):
        out = pp.read(Source(boom=RuntimeError("x")))
        self.assertTrue(out["error"])
        self.assertEqual(pp.read(Source("not a list"))["error"] is None, False)

    def test_no_provider_methods_is_an_all_unknown_empty_answer(self):
        out = pp.read(object())
        self.assertEqual((out["devices"], out["error"]), ([], None))
        self.assertTrue(all(v is None for v in out["status"].values()))

    def test_the_link_is_issued_on_the_host_only_with_no_store_and_a_proxied_request_gets_403(self):
        pair = handler(Source(), "pair")
        status, body, ctype, headers = pair(req())
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-store"))
        self.assertIn(b'"expires_in": 60', body)
        for h in ("X-Forwarded-For", "x-real-ip", "Forwarded", "Via"):
            with self.assertRaises(pp.Refused) as e:
                pair(req(headers={h: "192.0.2.7"}))
            self.assertEqual(e.exception.status, 403)

    def test_everything_is_refused_until_the_provider_authorises(self):
        for name in ("get", "pair"):
            with self.assertRaises(PermissionError):
                handler(Source(allow=False), name)(req())

    def test_test_and_remove_need_a_device_id_and_confirm_true(self):
        src = Source()
        for name in ("test", "remove"):
            h = handler(src, name)
            for bad in (
                {},
                {"id": "d1"},
                {"id": "d1", "confirm": "yes"},
                {"id": "../x", "confirm": True},
            ):
                with self.assertRaises(ValueError):
                    h(req(bad))
            self.assertEqual(h(req({"id": "d1", "confirm": True}))["ok"], True)
        self.assertEqual(src.calls, [("test", "d1"), ("remove", "d1")])

    def test_a_provider_without_pair_is_a_501(self):
        class NoPair:
            def authorize(self, h, a, k):
                return "me"

        with self.assertRaises(pp.Refused) as e:
            handler(NoPair(), "pair")(req())
        self.assertEqual(e.exception.status, 501)


class Host:
    """A provider for the host connection group only. It records the actions it was asked to authorise."""

    def __init__(self, conn=None, allow=True, boom=None):
        self.conn, self.allow, self.boom, self.asked, self.codes = conn, allow, boom, [], []

    def authorize(self, headers, action, key):
        self.asked.append(action)
        return "me" if self.allow else None

    def connection(self):
        if self.boom:
            raise self.boom
        return self.conn

    def connect(self, address):
        self.codes.append(address)
        return {"link": "app://connect?key=SECRET"}

    def connect_test(self):
        return {"ok": True, "detail": "reached from the phone network"}


RUNNING = {
    "state": "running",
    "api_up": True,
    "front_up": True,
    "front_port": 8443,
    "alerts": "ready",
    "alerts_plugin": "push-plugin",
    "addresses": ["host.example.test", "192.0.2.10"],
}
PROXIED = ("X-Forwarded-For", "x-real-ip", "Forwarded", "Via")


class Connection(unittest.TestCase):
    def test_the_answer_keeps_known_words_and_clean_addresses_only(self):
        dirty = dict(
            RUNNING,
            state="weird",
            alerts="nope",
            front_port=70000,
            addresses=["ok.test", "ok.test", "bad address", 5, "x" * 90],
        )
        got = pp.read_connection(Host(dirty))["connection"]
        self.assertEqual((got["state"], got["alerts"], got["front_port"]), ("down", None, None))
        self.assertEqual(got["addresses"], ["ok.test", "5"])
        self.assertEqual(pp.read_connection(Host(RUNNING))["connection"]["front_port"], 8443)

    def test_a_provider_with_no_connection_method_adds_nothing(self):
        out = pp.read_connection(Source())
        self.assertEqual((out["connection"], out["error"], out["host_only"]), (None, None, False))

    def test_a_failing_connection_source_is_an_error_never_a_quiet_not_set_up(self):
        out = pp.read_connection(Host(boom=RuntimeError("x")))
        self.assertTrue(out["error"])
        self.assertIsNone(out["connection"])

    def test_the_connection_read_gives_a_proxied_request_nothing_but_host_only(self):
        read = handler(Host(RUNNING), "connection")
        out = read(req(headers={"X-Forwarded-For": "192.0.2.7"}))
        self.assertEqual((out["host_only"], out["connection"], out["error"]), (True, None, None))
        self.assertEqual(read(req())["connection"]["state"], "running")

    def test_the_code_goes_to_the_host_only_with_no_store_and_a_proxied_request_gets_403(self):
        src = Host(RUNNING)
        code = handler(src, "connect")
        status, body, ctype, headers = code(req({"address": "192.0.2.10"}))
        self.assertEqual(
            (status, headers["Cache-Control"], src.codes), (200, "no-store", ["192.0.2.10"])
        )
        self.assertIn(b'"expires_in": 60', body)
        self.assertIn(b'"address": "192.0.2.10"', body)
        for h in PROXIED:
            with self.assertRaises(pp.Refused) as e:
                code(req({"address": "192.0.2.10"}, headers={h: "192.0.2.7"}))
            self.assertEqual(e.exception.status, 403)
        self.assertEqual(src.codes, ["192.0.2.10"], "a refused request never reached the provider")

    def test_the_test_is_host_only_and_a_proxied_request_gets_403(self):
        run = handler(Host(RUNNING), "connect_test")
        self.assertEqual(run(req())["ok"], True)
        self.assertEqual(run(req())["detail"], "reached from the phone network")
        for h in PROXIED:
            with self.assertRaises(pp.Refused) as e:
                run(req(headers={h: "192.0.2.7"}))
            self.assertEqual(e.exception.status, 403)

    def test_a_code_needs_a_listed_address_and_a_running_connection(self):
        code = handler(Host(RUNNING), "connect")
        for bad in ({}, {"address": ""}, {"address": "other.test"}, {"address": "../x"}):
            with self.assertRaises(ValueError):
                code(req(bad))
        with self.assertRaises(pp.Refused) as e:
            handler(Host(dict(RUNNING, state="down")), "connect")(req({"address": "192.0.2.10"}))
        self.assertEqual(e.exception.status, 409)

    def test_the_group_asks_for_its_own_actions_and_is_refused_until_authorised(self):
        src = Host(RUNNING)
        handler(src, "connection")(req())
        handler(src, "connect")(req({"address": "192.0.2.10"}))
        handler(src, "connect_test")(req())
        self.assertEqual(src.asked, ["host.read", "host.connect", "host.test"])
        for name, body in (
            ("connection", None),
            ("connect", {"address": "192.0.2.10"}),
            ("connect_test", None),
        ):
            with self.assertRaises(PermissionError):
                handler(Host(RUNNING, allow=False), name)(req(body))

    def test_missing_methods_are_a_501_and_the_notifications_group_is_unchanged(self):
        class Bare:
            def authorize(self, h, a, k):
                return "me"

            def connection(self):
                return RUNNING

        for name, body in (("connect", {"address": "192.0.2.10"}), ("connect_test", None)):
            with self.assertRaises(pp.Refused) as e:
                handler(Bare(), name)(req(body))
            self.assertEqual(e.exception.status, 501)
        self.assertEqual(handler(Source(), "get")(req())["status"]["api_reachable"], True)


if __name__ == "__main__":
    unittest.main()
