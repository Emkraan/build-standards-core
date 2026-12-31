"""
session_store_test.py
Purpose: The session database slot against a fixture provider: a compaction needs a confirm, a fresh status that allows it and a client on the
         host, a second click starts nothing, and a status that cannot be read is an error and never a healthy card.
Run:     python3 session_store_test.py
"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import registry as reg  # noqa: E402
import session_store as ss  # noqa: E402


class Provider:
    def __init__(self, **st):
        self.st = {"db_bytes": 10, "can_compact": True, **st}
        self.reads = 0
        self.starts = []

    def status(self):
        self.reads += 1
        return self.st

    def compact(self, by, reason):
        self.starts.append((by, reason))


class Guarded(Provider):
    def authorize(self, headers, action, key=None):
        return "reader" if action == "sessionstore.read" else None


class Req:
    def __init__(self, body=None, headers=None):
        self.headers = headers or {}
        self._body = body or {}

    def payload(self):
        return self._body


def call(provider, method, path, body=None, headers=None):
    r = reg.Registry()
    ss.register(r, provider)
    fn = next(x for x in r.routes if (x.method, x.path) == (method, path)).handler
    out = fn(Req(body, headers))
    return out if isinstance(out, tuple) else (200, out)


GET = ("GET", "/api/session-store")
POST = ("POST", "/api/session-store/compact")


class Case(unittest.TestCase):
    def setUp(self):
        ss.reset()


class Read(Case):
    def test_a_status_is_cached_and_a_fresh_read_is_not(self):
        p = Provider()
        ss.status(p)
        ss.status(p)
        self.assertEqual(p.reads, 1)
        ss.status(p, fresh=True)
        self.assertEqual(p.reads, 2)

    def test_a_failed_read_is_an_error_and_is_not_cached(self):
        p = Provider()
        p.status = lambda: 1 / 0
        got = ss.status(p)
        self.assertIn("ZeroDivisionError", got["error"])
        self.assertFalse(got["can_compact"])
        del p.status
        self.assertNotIn("error", ss.status(p))

    def test_an_answer_that_is_not_an_object_or_carries_an_error_is_an_error(self):
        for bad in (None, [], "ok"):
            p = Provider()
            p.st = bad
            self.assertIn("did not return an object", ss.status(p)["error"])
        self.assertEqual(ss.status(Provider(error="locked"))["error"], "locked")
        self.assertIn("no status()", ss.status(object())["error"])

    def test_only_a_plain_true_allows_a_compaction(self):
        for v in (1, "yes", None, False):
            got = ss.status(Provider(can_compact=v), fresh=True)
            self.assertFalse(got["can_compact"], v)
            self.assertTrue(got["disabled_reason"])

    def test_a_running_compaction_blocks_another_whatever_the_provider_allows(self):
        got = ss.status(Provider(running={"since": "x", "label": "y"}))
        self.assertFalse(got["can_compact"])
        self.assertIn("already running", got["disabled_reason"])


class Compact(Case):
    def test_without_a_plain_true_confirm_nothing_starts(self):
        for body in ({}, {"confirm": "yes"}, {"confirm": 1}, {"confirm": False}):
            p = Provider()
            self.assertEqual(call(p, *POST, body)[0], 400)
            self.assertEqual(p.starts, [])

    def test_a_confirmed_call_starts_once_and_a_second_click_is_refused(self):
        p = Provider()
        code, got = call(p, *POST, {"confirm": True})
        self.assertEqual((code, got["started"], got["can_compact"]), (200, True, False))
        self.assertEqual(call(p, *POST, {"confirm": True})[0], 409)
        self.assertEqual(len(p.starts), 1)

    def test_the_decision_uses_a_fresh_status_and_names_the_reason(self):
        p = Provider()
        ss.status(p)
        p.st = {"can_compact": False, "disabled_reason": "Not enough free disk"}
        self.assertEqual(
            call(p, *POST, {"confirm": True}), (409, {"error": "Not enough free disk"})
        )
        self.assertEqual(p.starts, [])

    def test_an_unreadable_status_starts_nothing(self):
        p = Provider(error="locked")
        self.assertEqual(call(p, *POST, {"confirm": True})[0], 409)
        self.assertEqual(p.starts, [])

    def test_a_start_that_fails_is_reported_and_can_be_tried_again(self):
        p = Provider()

        def boom(by, reason):
            raise OSError("no such file")

        p.compact = boom
        code, got = call(p, *POST, {"confirm": True})
        self.assertEqual(code, 502)
        self.assertIn("did not start", got["error"])
        del p.compact
        self.assertEqual(call(p, *POST, {"confirm": True})[0], 200)

    def test_a_relayed_request_is_refused(self):
        p = Provider()
        self.assertEqual(call(p, *POST, {"confirm": True}, {"X-Forwarded-For": "1.2.3.4"})[0], 403)
        self.assertEqual(p.starts, [])

    def test_a_provider_that_authorizes_decides(self):
        p = Guarded()
        self.assertEqual(call(p, *GET)[0], 200)
        self.assertEqual(call(p, *POST, {"confirm": True})[0], 403)
        self.assertEqual(p.starts, [])


if __name__ == "__main__":
    unittest.main()
