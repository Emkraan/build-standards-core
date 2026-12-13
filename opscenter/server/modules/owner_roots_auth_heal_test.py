"""
owner_roots_auth_heal_test.py
Purpose: A card whose plan failed on a sign-in re-plans by itself once the provider's session says open, at most once per
         retry gap, a click never opens a prompt while the session is open, the owner's own non-draft pull requests are
         the only ones that heal, and with no session hook nothing here ever runs. A fake provider and a scratch cache
         only, nothing reaches a cloud or a terraform binary.
Run:     python3 owner_roots_auth_heal_test.py
"""

from __future__ import annotations

import importlib
import os
import tempfile
import unittest
from pathlib import Path

S = Path(tempfile.mkdtemp(prefix="owner-roots-heal-test-"))
PROVIDER = S / "provider.py"
SESSION = S / "session"
CALLS = S / "calls"
PROVIDER.write_text(
    f"""
import pathlib


class P:
    expected_identity = "admin-account"
    own_author = "owner-login"

    def identity(self):
        return "admin-account"

    def session(self, fresh=False):
        with pathlib.Path({str(CALLS)!r}).open("a") as f:
            f.write("session\\n")
        state = pathlib.Path({str(SESSION)!r}).read_text().strip()
        return {{"state": state, "user": "admin-account", "error": "AADSTS70043 expired" if state == "closed" else None}}


class NoSession:
    expected_identity = "admin-account"

    def identity(self):
        return "admin-account"
"""
)
CLOSED = "ERROR: AADSTS70043: The refresh token has expired or is invalid due to sign-in frequency checks."
o = None
_saved = {}


def setUpModule():
    global o
    for k in ("OWNER_ROOTS_CACHE", "OWNER_ROOTS_PROVIDER"):
        _saved[k] = os.environ.get(k)
    os.environ["OWNER_ROOTS_CACHE"] = str(S / "cache")
    os.environ["OWNER_ROOTS_PROVIDER"] = f"{PROVIDER}:P"
    import owner_roots

    o = importlib.reload(owner_roots)


def tearDownModule():
    for k, v in _saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    import owner_roots

    importlib.reload(owner_roots)


MAIN_KEY = "ident:dev"
HEAD = "c" * 40
PR_KEY = None


def pr_item(pr=7, head=HEAD, own=True, draft=False, state="auth", **kw):
    return dict(
        name="ident",
        tier="dev",
        kind="pr_prereq",
        pr=pr,
        head=head,
        own=own,
        draft=draft,
        state=state,
        finished="2026-12-01T00:00:00Z",
        error=CLOSED,
        **kw,
    )


def main_item(state="auth", **kw):
    return dict(
        name="ident",
        tier="dev",
        kind=None,
        state=state,
        finished="2026-12-01T00:00:00Z",
        error=CLOSED,
        **kw,
    )


def seed(items, session="open"):
    os.environ["OWNER_ROOTS_PROVIDER"] = f"{PROVIDER}:P"
    SESSION.write_text(session)
    CALLS.write_text("")
    o._SESSION.update(at=0.0, v=None)
    o.CACHE.mkdir(parents=True, exist_ok=True)
    o.STATUS.write_text("{}")
    for k, fields in items.items():
        o._update(k, **fields)


def asked():
    return CALLS.read_text().count("session")


class Session(unittest.TestCase):
    def test_open_closed_other_and_none_come_from_the_provider(self):
        seed({}, "open")
        self.assertEqual(o.session_state(fresh=True)["state"], "open")
        SESSION.write_text("closed")
        v = o.session_state(fresh=True)
        self.assertEqual(v["state"], "closed")
        self.assertIn("AADSTS70043", v["error"])
        SESSION.write_text("other")
        self.assertEqual(o.session_state(fresh=True)["state"], "other")

    def test_result_is_cached(self):
        seed({})
        o.session_state(fresh=True)
        o.session_state()
        self.assertEqual(asked(), 1)

    def test_a_check_that_raises_is_unknown(self):
        seed({})
        SESSION.unlink()
        self.assertEqual(o.session_state(fresh=True)["state"], "unknown")

    def test_no_session_hook_is_the_null_state(self):
        seed({MAIN_KEY: main_item()})
        os.environ["OWNER_ROOTS_PROVIDER"] = f"{PROVIDER}:NoSession"
        self.assertIsNone(o.session_state(fresh=True))
        self.assertFalse(o.heal_tick())
        self.assertEqual(asked(), 0)


class Candidates(unittest.TestCase):
    def test_only_my_own_non_draft_cards_in_auth_are_healed_main_first(self):
        seed(
            {
                "ident:dev#pr7@cccccccc": pr_item(),
                MAIN_KEY: main_item(),
                "x:dev#pr8@aaaaaaaa": dict(pr_item(pr=8, head="a" * 40, own=False), name="x"),
                "y:dev#pr9@bbbbbbbb": dict(pr_item(pr=9, head="b" * 40, draft=True), name="y"),
                "z:dev": dict(main_item(state="clean"), name="z"),
            }
        )
        self.assertEqual(o.heal_candidates(), [MAIN_KEY, "ident:dev#pr7@cccccccc"])

    def test_a_card_retried_recently_waits_out_the_gap(self):
        seed({MAIN_KEY: main_item(healed_at=o._now())})
        self.assertEqual(o.heal_candidates(), [])
        o._update(MAIN_KEY, healed_at="2026-12-01T00:00:00Z")
        self.assertEqual(o.heal_candidates(), [MAIN_KEY])

    def test_a_sign_in_clears_the_marks(self):
        seed({MAIN_KEY: main_item(healed_at=o._now())})
        o._clear_heal_marks()
        self.assertEqual(o.heal_candidates(), [MAIN_KEY])


class Heal(unittest.TestCase):
    def setUp(self):
        self.planned = []
        self._plan, self._co = o.plan, o._checkout_main
        o.plan = lambda name, tier, sha=None, pr=None, head=None: self.planned.append(
            (name, tier, sha, pr, head)
        )
        o._checkout_main = lambda: "mainsha"

    def tearDown(self):
        o.plan, o._checkout_main = self._plan, self._co

    def test_replans_main_then_pr_and_marks_them(self):
        seed({MAIN_KEY: main_item(), "ident:dev#pr7@cccccccc": pr_item()})
        o.heal_items()
        self.assertEqual(
            self.planned, [("ident", "dev", "mainsha", None, None), ("ident", "dev", None, 7, HEAD)]
        )
        items = o._load_status()["items"]
        self.assertTrue(
            items[MAIN_KEY]["healed_at"] and items["ident:dev#pr7@cccccccc"]["healed_at"]
        )

    def test_the_sign_in_worker_path_leaves_main_to_plan_all(self):
        seed({MAIN_KEY: main_item(), "ident:dev#pr7@cccccccc": pr_item()})
        o.heal_items(main=False)
        self.assertEqual([p[3] for p in self.planned], [7])

    def test_a_card_that_fails_again_is_not_retried_until_the_gap_passes(self):
        seed({MAIN_KEY: main_item()})
        o.heal_items()
        o._update(MAIN_KEY, state="auth")
        self.planned.clear()
        self.assertEqual(o.heal_candidates(), [])
        o.heal_items()
        self.assertEqual(self.planned, [])


class Tick(unittest.TestCase):
    def setUp(self):
        self.spawned = []
        self._spawn = o.spawn
        o.spawn = lambda *a: self.spawned.append(a) or True

    def tearDown(self):
        o.spawn = self._spawn

    def test_open_session_starts_the_heal_worker(self):
        seed({MAIN_KEY: main_item()})
        self.assertTrue(o.heal_tick())
        self.assertEqual(self.spawned, [("heal",)])

    def test_closed_window_starts_nothing(self):
        seed({MAIN_KEY: main_item()}, "closed")
        self.assertFalse(o.heal_tick())
        self.assertEqual(self.spawned, [])

    def test_no_waiting_card_never_asks_the_provider(self):
        seed({MAIN_KEY: main_item(state="clean")})
        self.assertFalse(o.heal_tick())
        self.assertEqual(asked(), 0)


class View(unittest.TestCase):
    def test_open_session_shows_working_not_sign_in(self):
        seed({MAIN_KEY: main_item(), "ident:dev#pr7@cccccccc": pr_item()})
        o.session_state(fresh=True)
        v = o.get()
        self.assertEqual(v["session"]["state"], "open")
        self.assertEqual([i["phase"] for i in v["items"]], ["in_flight", "in_flight"])
        self.assertIn("sign-in is good", v["items"][0]["working_text"])

    def test_closed_window_still_asks_for_the_sign_in(self):
        seed({MAIN_KEY: main_item()}, "closed")
        o.session_state(fresh=True)
        v = o.get()
        self.assertEqual(v["items"][0]["phase"], "needs_me")
        self.assertIsNone(v["items"][0]["working_text"])

    def test_another_authors_pr_stays_out_of_the_heal(self):
        seed({"ident:dev#pr8@aaaaaaaa": pr_item(pr=8, head="a" * 40, own=False)})
        o.session_state(fresh=True)
        self.assertEqual(o.get()["items"][0]["phase"], "needs_me")


class Click(unittest.TestCase):
    def setUp(self):
        o.SIGNIN.unlink(missing_ok=True)
        self.spawned = []
        self._spawn = o.spawn
        o.spawn = lambda *a: self.spawned.append(a) or True

    def tearDown(self):
        o.spawn = self._spawn

    def test_an_open_session_opens_no_prompt(self):
        seed({MAIN_KEY: main_item()})
        started, note = o.start_signin()
        self.assertFalse(started)
        self.assertIn("did not open a prompt", note)
        self.assertEqual(self.spawned, [("heal",)])
        self.assertFalse(o._signin_load().get("pid"))

    def test_an_open_session_with_every_card_already_retried_still_opens_the_prompt(self):
        seed({MAIN_KEY: main_item(healed_at=o._now())})
        started = []
        real = o.subprocess.Popen

        class Fake:
            pid = 4242

            def __init__(self, *a, **k):
                started.append(a)

            def wait(self, *a, **k):
                return 0

        o.subprocess.Popen = Fake
        try:
            ok, _ = o.start_signin()
        finally:
            o.subprocess.Popen = real
        self.assertTrue(ok)
        self.assertEqual(len(started), 1)


if __name__ == "__main__":
    unittest.main()
