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


class Alerts:
    """A provider for the notifications group: pairing states, cancel, and a test that can fail for one device."""

    def __init__(self, state=None, devices=None, fail=()):
        self.state, self.devs, self.fail, self.calls, self.asked = (
            state,
            devices or [],
            fail,
            [],
            [],
        )

    def authorize(self, headers, action, key):
        self.asked.append(action)
        return "me"

    def devices(self):
        return self.devs

    def pair_status(self):
        if isinstance(self.state, Exception):
            raise self.state
        return self.state

    def pair_cancel(self):
        self.calls.append("cancel")
        return {"ok": True}

    def test(self, ident):
        self.calls.append(("test", ident))
        if ident in self.fail:
            raise RuntimeError("no route to the device")
        return {"ok": ident != "d3", "detail": "sent" if ident != "d3" else "device offline"}


TWO = [{"id": "d1", "name": "Phone A", "kind": " ios "}, {"id": "d2", "name": "Phone B"}]


class AlertPairing(unittest.TestCase):
    def test_a_device_keeps_its_kind(self):
        out = pp.read(Source(TWO))
        self.assertEqual([d["kind"] for d in out["devices"]], ["ios", None])

    def test_the_pairing_state_is_one_of_the_known_words_or_unknown(self):
        for word in pp.PAIR_STATES:
            self.assertEqual(pp.read_pair_status(Alerts({"state": word}))["state"], word)
        self.assertIsNone(pp.read_pair_status(Alerts({"state": "weird"}))["state"])
        self.assertIsNone(pp.read_pair_status(Alerts("not a dict"))["state"])
        self.assertEqual(
            pp.read_pair_status(Alerts({"state": "failed", "detail": " no  code "}))["detail"],
            "no code",
        )

    def test_a_provider_that_cannot_say_gives_unknown_and_a_failing_one_is_failed(self):
        self.assertEqual(pp.read_pair_status(Source()), {"state": None})
        out = pp.read_pair_status(Alerts(RuntimeError("x")))
        self.assertEqual(out["state"], "failed")
        self.assertTrue(out["detail"])

    def test_the_status_route_needs_the_read_action(self):
        src = Alerts({"state": "waiting"})
        self.assertEqual(handler(src, "pair_status")(req())["state"], "waiting")
        self.assertEqual(src.asked, ["phone.read"])

    def test_cancel_is_host_only_and_a_proxied_request_gets_403_before_the_provider(self):
        src = Alerts()
        cancel = handler(src, "pair_cancel")
        self.assertEqual(cancel(req()), {"ok": True})
        for h in PROXIED:
            with self.assertRaises(pp.Refused) as e:
                cancel(req(headers={h: "192.0.2.7"}))
            self.assertEqual(e.exception.status, 403)
        self.assertEqual(src.calls, ["cancel"])

    def test_cancel_without_a_provider_method_is_a_501(self):
        with self.assertRaises(pp.Refused) as e:
            handler(Source(), "pair_cancel")(req())
        self.assertEqual(e.exception.status, 501)

    def test_a_test_alert_goes_to_every_device_and_counts_what_failed(self):
        src = Alerts(devices=[{"id": "d1"}, {"id": "d2"}, {"id": "d3"}], fail=("d2",))
        out = handler(src, "test_alert")(req({"confirm": True}))
        self.assertEqual((out["total"], out["sent"]), (3, 1))
        self.assertEqual(
            {f["id"]: f["detail"] for f in out["failed"]},
            {"d2": "the test failed (RuntimeError)", "d3": "device offline"},
        )
        self.assertEqual(src.calls, [("test", "d1"), ("test", "d2"), ("test", "d3")])

    def test_test_remove_and_the_test_alert_are_host_only_and_a_proxied_request_gets_403_before_the_provider(
        self,
    ):
        src = Alerts(devices=TWO)
        for name, body in (
            ("test", {"id": "d1", "confirm": True}),
            ("remove", {"id": "d1", "confirm": True}),
            ("test_alert", {"confirm": True}),
        ):
            run = handler(src, name)
            for h in PROXIED:
                with self.assertRaises(pp.Refused) as e:
                    run(req(body, headers={h: "192.0.2.7"}))
                self.assertEqual(e.exception.status, 403, (name, h))
            with self.assertRaises(pp.Refused):
                run(req(body, headers={"via": "1.1 proxy"}))
        self.assertEqual(src.calls, [], "a refused request never reached the provider")
        self.assertEqual(src.asked, [], "a refused request never asked for an actor")

    def test_a_test_alert_needs_confirm_true_and_the_test_action(self):
        src = Alerts(devices=TWO)
        for bad in ({}, {"confirm": "yes"}, {"confirm": False}):
            with self.assertRaises(ValueError):
                handler(src, "test_alert")(req(bad))
        self.assertEqual(src.calls, [], "nothing was sent")
        handler(src, "test_alert")(req({"confirm": True}))
        self.assertEqual(set(src.asked), {"phone.test"})

    def test_a_test_alert_with_no_devices_is_zero_of_zero_and_a_missing_method_is_a_501(self):
        out = handler(Alerts(devices=[]), "test_alert")(req({"confirm": True}))
        self.assertEqual((out["total"], out["sent"], out["failed"]), (0, 0, []))

        class NoTest:
            def authorize(self, h, a, k):
                return "me"

            def devices(self):
                return TWO

        with self.assertRaises(pp.Refused) as e:
            handler(NoTest(), "test_alert")(req({"confirm": True}))
        self.assertEqual(e.exception.status, 501)


LAN = {
    "lan_login": True,
    "https": True,
    "dns": "host.local",
    "server_expires": "2027-02-01",
    "ca_fingerprint": ":".join(["AB"] * 32),
    "open_url": "https://host.local:8443/",
    "named_trust_url": "http://host.local:8080/lan-trust",
    "targets": [
        {
            "host": "192.0.2.10",
            "trust_url": "http://192.0.2.10:8080/lan-trust",
            "open_url": "https://192.0.2.10:8443/",
        },
        {
            "host": "host.local",
            "trust_url": "http://host.local:8080/lan-trust",
            "open_url": "https://host.local:8443/",
        },
    ],
}


class LanSource:
    def __init__(self, lan=None, boom=None, allow=True):
        self.value, self.boom, self.allow, self.asked = lan, boom, allow, []

    def authorize(self, headers, action, key):
        self.asked.append(action)
        return "me" if self.allow else None

    def lan(self):
        if self.boom:
            raise self.boom
        return self.value


class LanAccess(unittest.TestCase):
    def test_the_answer_keeps_booleans_clean_links_and_one_row_per_address(self):
        dirty = dict(
            LAN,
            lan_login="yes",
            https=None,
            ca_fingerprint="not a fingerprint",
            open_url="javascript:alert(1)",
            named_trust_url="http://host.local:8080/lan-trust",
            targets=[
                LAN["targets"][0],
                LAN["targets"][0],
                {"host": "bad host", "trust_url": "http://x/", "open_url": "http://x/"},
                {"host": "a.test", "trust_url": "ftp://a.test/", "open_url": "https://a.test/"},
                {"host": "b.test", "trust_url": "http://b.test/", "open_url": "https://b.test/"},
                "x",
            ],
        )
        got = pp.read_lan(LanSource(dirty))["lan"]
        self.assertEqual((got["lan_login"], got["https"]), (None, None))
        self.assertEqual((got["ca_fingerprint"], got["open_url"]), (None, None))
        self.assertEqual([t["host"] for t in got["targets"]], ["192.0.2.10", "b.test"])
        clean = pp.read_lan(LanSource(LAN))["lan"]
        self.assertEqual(
            (clean["lan_login"], clean["https"], clean["dns"]), (True, True, "host.local")
        )
        self.assertEqual(clean["ca_fingerprint"], LAN["ca_fingerprint"])
        self.assertEqual(len(clean["targets"]), 2)

    def test_no_method_is_nothing_new_and_a_failing_source_is_an_error_not_login_off(self):
        self.assertIsNone(pp.read_lan(object())["lan"])
        out = pp.read_lan(LanSource(boom=RuntimeError("x")))
        self.assertIsNone(out["lan"])
        self.assertTrue(out["error"])

    def test_the_route_asks_for_its_own_action_and_is_refused_until_authorised(self):
        src = LanSource(LAN)
        self.assertEqual(handler(src, "lan")(req())["lan"]["https"], True)
        self.assertEqual(src.asked, ["lan.read"])
        with self.assertRaises(PermissionError):
            handler(LanSource(LAN, allow=False), "lan")(req())

    def test_a_proxied_request_gets_host_only_and_nothing_else_and_the_provider_is_not_read(self):
        src = LanSource(LAN)
        for h in PROXIED:
            out = handler(src, "lan")(req(headers={h: "192.0.2.7"}))
            self.assertEqual((out["host_only"], out["lan"], out["error"]), (True, None, None))
        self.assertNotIn("targets", str(out))


TRUSTED = [
    {
        "id": "t1",
        "label": "iPhone Safari from 192.0.2.7",
        "last_used": "2026-11-30T12:00:00Z",
        "expires": "2027-05-29T12:00:00Z",
    },
    {
        "id": "t2",
        "label": "Laptop Chrome from 192.0.2.8",
        "last_used": "2026-11-29T08:00:00Z",
        "expires": "2027-05-28",
    },
]


class TrustSource:
    def __init__(self, rows=None, boom=None, allow=True):
        self.rows, self.boom, self.allow, self.asked, self.calls = rows, boom, allow, [], []

    def authorize(self, headers, action, key):
        self.asked.append(action)
        return "me" if self.allow else None

    def trusted(self):
        if self.boom:
            raise self.boom
        return self.rows

    def signout(self, ident):
        self.calls.append(("signout", ident))
        return {"ok": True}

    def signout_all(self):
        self.calls.append(("signout_all",))
        return {"ok": True, "count": 2}


class TrustedDevices(unittest.TestCase):
    def test_the_list_keeps_clean_rows_with_known_times_and_caps_at_25(self):
        dirty = TRUSTED + [
            {"id": "bad id"},
            "x",
            {"id": "t3", "label": " ", "last_used": "yesterday", "expires": 5},
        ]
        got = pp.read_trusted(TrustSource(dirty))
        self.assertEqual([d["id"] for d in got["devices"]], ["t1", "t2", "t3"])
        self.assertEqual(
            got["devices"][2], {"id": "t3", "label": "t3", "last_used": None, "expires": None}
        )
        many = [{"id": f"d{i}", "label": "x"} for i in range(30)]
        out = pp.read_trusted(TrustSource(many))
        self.assertEqual((len(out["devices"]), out["truncated"]), (25, 5))

    def test_a_failing_source_is_an_error_never_an_empty_list_and_no_method_is_unavailable(self):
        out = pp.read_trusted(TrustSource(boom=RuntimeError("x")))
        self.assertTrue(out["error"])
        self.assertEqual(pp.read_trusted(TrustSource("not a list"))["error"] is None, False)
        self.assertFalse(pp.read_trusted(object())["available"])

        class Bare:
            def authorize(self, h, a, k):
                return "me"

        with self.assertRaises(pp.Refused) as e:
            handler(Bare(), "trusted")(req())
        self.assertEqual(e.exception.status, 404)

    def test_the_list_asks_for_the_read_action_and_a_proxied_request_gets_host_only_and_no_rows(
        self,
    ):
        src = TrustSource(TRUSTED)
        self.assertEqual(len(handler(src, "trusted")(req())["devices"]), 2)
        self.assertEqual(src.asked, ["lan.read"])
        for h in PROXIED:
            out = handler(src, "trusted")(req(headers={h: "192.0.2.7"}))
            self.assertEqual((out["host_only"], out["devices"]), (True, []))

    def test_sign_out_and_sign_out_all_are_host_only_and_a_forwarded_request_never_reaches_the_provider(
        self,
    ):
        src = TrustSource(TRUSTED)
        for name, body in (
            ("signout", {"id": "t1", "confirm": True}),
            ("signout_all", {"confirm": True}),
        ):
            for h in PROXIED:
                with self.assertRaises(pp.Refused) as e:
                    handler(src, name)(req(body, headers={h: "192.0.2.7"}))
                self.assertEqual(e.exception.status, 403, (name, h))
        self.assertEqual((src.calls, src.asked), ([], []))

    def test_sign_out_needs_a_device_id_and_confirm_true_and_the_signout_action(self):
        src = TrustSource(TRUSTED)
        for bad in (
            {},
            {"id": "t1"},
            {"id": "t1", "confirm": "yes"},
            {"id": "../x", "confirm": True},
        ):
            with self.assertRaises(ValueError):
                handler(src, "signout")(req(bad))
        for bad in ({}, {"confirm": 1}):
            with self.assertRaises(ValueError):
                handler(src, "signout_all")(req(bad))
        self.assertEqual(src.calls, [])
        self.assertEqual(handler(src, "signout")(req({"id": "t1", "confirm": True})), {"ok": True})
        self.assertEqual(
            handler(src, "signout_all")(req({"confirm": True})), {"ok": True, "count": 2}
        )
        self.assertEqual(src.calls, [("signout", "t1"), ("signout_all",)])
        self.assertEqual(set(src.asked[-2:]), {"lan.signout"})
        with self.assertRaises(PermissionError):
            handler(TrustSource(allow=False), "signout_all")(req({"confirm": True}))

    def test_a_missing_method_is_a_501(self):
        class Bare:
            def authorize(self, h, a, k):
                return "me"

        for name, body in (
            ("signout", {"id": "t1", "confirm": True}),
            ("signout_all", {"confirm": True}),
        ):
            with self.assertRaises(pp.Refused) as e:
                handler(Bare(), name)(req(body))
            self.assertEqual(e.exception.status, 501)


class BasePageHostOnly(unittest.TestCase):
    def test_a_proxied_request_to_the_page_gets_host_only_with_no_status_and_no_device_and_the_provider_is_not_read(
        self,
    ):
        src = Source([{"id": "d1", "name": "Phone A"}])
        out = handler(src, "get")(req())
        self.assertNotIn("host_only", out)
        self.assertEqual(len(out["devices"]), 1)
        for h in PROXIED:
            out = handler(src, "get")(req(headers={h: "192.0.2.7"}))
            self.assertEqual((out["host_only"], out["devices"], out["error"]), (True, [], None))
            self.assertEqual(set(out["status"].values()), {None})
        self.assertNotIn("Phone A", str(out))


class ConnectionIssue404(unittest.TestCase):
    """Issue 404, items 2b, 2d, 2e and 2f: the .local name, the version, provider errors that say what is missing, and the link format."""

    def test_the_local_name_is_one_more_address_only_when_it_resolves(self):
        got = pp._connection(dict(RUNNING, local_name="host.local"), resolver=lambda n: True)
        self.assertEqual(got["addresses"], ["host.example.test", "192.0.2.10", "host.local"])
        got = pp._connection(dict(RUNNING, local_name="host.local"), resolver=lambda n: False)
        self.assertEqual(got["addresses"], ["host.example.test", "192.0.2.10"])
        for bad in ("host", "bad name.local", "../x.local", "", None, 5):
            got = pp._connection(dict(RUNNING, local_name=bad), resolver=lambda n: True)
            self.assertEqual(len(got["addresses"]), 2, repr(bad))
        got = pp._connection(dict(RUNNING, local_name="192.0.2.10"), resolver=lambda n: True)
        self.assertEqual(len(got["addresses"]), 2, "a name that is already listed is kept once")

    def test_a_resolver_that_raises_means_not_resolved(self):
        self.assertFalse(pp.resolves("nonexistent-host.invalid.local"))

    def test_the_version_is_kept_only_as_a_plain_token(self):
        self.assertEqual(pp._connection(dict(RUNNING, version="1.4.2"))["version"], "1.4.2")
        for bad in ("<b>1</b>", "x" * 50, "", None):
            self.assertIsNone(pp._connection(dict(RUNNING, version=bad))["version"])

    def test_a_provider_that_raises_shows_its_own_reason_with_502_and_never_the_generic_read_failure(
        self,
    ):
        class Boom(Host):
            def connect(self, address):
                raise RuntimeError("no connection link command is set for this host")

        with self.assertRaises(pp.Refused) as e:
            handler(Boom(RUNNING), "connect")(req({"address": "192.0.2.10"}))
        self.assertEqual(e.exception.status, 502)
        self.assertIn("no connection link command is set for this host", str(e.exception))
        self.assertNotIn("read failed", str(e.exception))

    def test_a_connect_test_that_raises_shows_its_own_reason(self):
        class Boom(Host):
            def connect_test(self):
                raise RuntimeError("the probe port is not set")

        with self.assertRaises(pp.Refused) as e:
            handler(Boom(RUNNING), "connect_test")(req())
        self.assertEqual(e.exception.status, 502)
        self.assertIn("the probe port is not set", str(e.exception))

    def test_a_connect_blocker_is_shown_up_front_and_a_code_request_answers_409_with_it(self):
        src = Host(dict(RUNNING, connect_blocker="No connection link format is set. Set X."))
        got = pp.read_connection(src)["connection"]
        self.assertEqual(got["connect_blocker"], "No connection link format is set. Set X.")
        with self.assertRaises(pp.Refused) as e:
            handler(src, "connect")(req({"address": "192.0.2.10"}))
        self.assertEqual((e.exception.status, str(e.exception)), (409, got["connect_blocker"]))
        self.assertEqual(src.codes, [], "the provider was never asked")
        self.assertIsNone(pp.read_connection(Host(RUNNING))["connection"]["connect_blocker"])


class ConnectionLink(unittest.TestCase):
    """Issue 404, item 2f: the documented link format and the hook a provider calls."""

    def setUp(self):
        import tempfile

        self.dir = tempfile.mkdtemp()
        self.keyfile = f"{self.dir}/env"
        with open(self.keyfile, "w", encoding="utf8") as fh:
            fh.write('OTHER=1\nAPI_SERVER_KEY="k e/y+1"\n')
        self.env = {
            pp.LINK_TEMPLATE_ENV: "app://connect?host={host}&port={port}&key={key}",
            pp.LINK_KEY_FILE_ENV: self.keyfile,
            pp.LINK_PORT_ENV: "8443",
        }

    def test_every_missing_piece_has_a_sentence_that_says_what_to_set(self):
        self.assertIsNone(pp.link_blocker(self.env))
        for drop, name in (
            (pp.LINK_TEMPLATE_ENV, pp.LINK_TEMPLATE_ENV),
            (pp.LINK_KEY_FILE_ENV, pp.LINK_KEY_FILE_ENV),
            (pp.LINK_PORT_ENV, pp.LINK_PORT_ENV),
        ):
            env = {k: v for k, v in self.env.items() if k != drop}
            self.assertIn(name, pp.link_blocker(env))
        self.assertIn(
            "{key}", pp.link_blocker({**self.env, pp.LINK_TEMPLATE_ENV: "app://x?h={host}"})
        )
        self.assertIn(
            "only {host}", pp.link_blocker({**self.env, pp.LINK_TEMPLATE_ENV: "a://{key}{other}"})
        )
        self.assertIn(
            "only {host}", pp.link_blocker({**self.env, pp.LINK_TEMPLATE_ENV: "a://{key}{0.x}"})
        )
        no_port = {k: v for k, v in self.env.items() if k != pp.LINK_PORT_ENV}
        self.assertIsNone(
            pp.link_blocker({**no_port, pp.LINK_TEMPLATE_ENV: "a://{host}?key={key}"}),
            "a template with no port needs none",
        )

    def test_the_link_is_the_template_with_host_port_and_key_percent_encoded(self):
        self.assertEqual(
            pp.build_link("192.0.2.10", self.env),
            "app://connect?host=192.0.2.10&port=8443&key=k%20e%2Fy%2B1",
        )

    def test_a_missing_key_or_file_raises_a_sentence_and_never_a_partial_link(self):
        with open(self.keyfile, "w", encoding="utf8") as fh:
            fh.write("OTHER=1\n")
        with self.assertRaises(RuntimeError) as e:
            pp.build_link("192.0.2.10", self.env)
        self.assertIn("API_SERVER_KEY", str(e.exception))
        with self.assertRaises(RuntimeError):
            pp.build_link("192.0.2.10", {**self.env, pp.LINK_KEY_FILE_ENV: f"{self.dir}/none"})
        with self.assertRaises(RuntimeError):
            pp.build_link("192.0.2.10", {})

    def test_an_address_that_is_not_a_plain_host_is_refused(self):
        with self.assertRaises(ValueError):
            pp.build_link("a b&key=x", self.env)

    def test_the_link_never_reaches_a_message(self):
        with self.assertRaises(RuntimeError) as e:
            pp.build_link("192.0.2.10", {**self.env, pp.LINK_PORT_ENV: "0"})
        self.assertNotIn("k e", str(e.exception))


if __name__ == "__main__":
    unittest.main()
