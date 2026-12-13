import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import lan_login as ll  # noqa: E402

PW = "correct horse battery"
LAN = "192.0.2.50"


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.old = ll.MIN_ROUNDS
        ll.MIN_ROUNDS = (
            1000  # the production floor is 600000; the rounds are not what these tests check
        )
        self.addCleanup(setattr, ll, "MIN_ROUNDS", self.old)
        self.dir = Path(tempfile.mkdtemp())
        self.clock = Clock()
        self.lg = ll.LanLogin(
            self.dir / "login.json", self.dir / "state.json", self.clock, rounds=1000
        )
        self.lg.set_password("owner", PW)


class Login(Base):
    def test_the_file_is_mode_0600_holds_no_password_and_a_short_one_is_refused(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.dir / "login.json").st_mode), 0o600)
        self.assertNotIn(PW, (self.dir / "login.json").read_text())
        with self.assertRaises(ValueError):
            self.lg.set_password("owner", "short")
        with self.assertRaises(ValueError):
            self.lg.set_password("", PW)

    def test_a_missing_or_damaged_file_means_no_login_and_a_lan_peer_is_refused(self):
        (self.dir / "login.json").write_text("{not json")
        self.assertFalse(self.lg.enabled())
        self.assertEqual(self.lg.decide(LAN, "/"), "deny")
        (self.dir / "login.json").write_text(
            json.dumps({"v": 1, "user": "a", "salt": "00", "rounds": 10, "hash": "00"})
        )
        self.assertFalse(self.lg.enabled(), "rounds under the floor read as damaged")
        self.assertEqual(self.lg.decide("127.0.0.1", "/"), "allow", "the loopback is never gated")

    def test_the_floor_is_not_lowered_by_a_parameter(self):
        ll.MIN_ROUNDS = self.old
        self.assertEqual(ll.LanLogin(self.dir / "a", self.dir / "b", rounds=10).rounds, self.old)


class Gate(Base):
    def test_loopback_is_never_gated_and_the_decision_uses_the_peer_never_a_header(self):
        for p in ("127.0.0.1", "::1", "127.5.5.5"):
            self.assertEqual(self.lg.decide(p, "/api/x"), "allow")
        self.assertFalse(ll.is_loopback("not an ip"))
        self.assertFalse(ll.is_loopback("192.0.2.1"))

    def test_a_lan_peer_needs_a_token_a_page_goes_to_the_form_an_api_route_gets_401_and_health_is_open(
        self,
    ):
        self.assertEqual(self.lg.decide(LAN, "/infra"), "login")
        self.assertEqual(self.lg.decide(LAN, "/api/data"), "deny")
        self.assertEqual(self.lg.decide(LAN, "/api/health"), "allow")
        tok = self.lg.sign_in(LAN, "owner", PW)
        self.assertEqual(self.lg.decide(LAN, "/api/data", tok), "allow")
        self.assertEqual(self.lg.decide(LAN, "/api/data", "wrong"), "deny")

    def test_a_wrong_user_or_password_gets_no_token(self):
        self.assertIsNone(self.lg.sign_in(LAN, "owner", "wrong password!!"))
        self.assertIsNone(self.lg.sign_in(LAN, "someone", PW))
        self.assertIsNone(
            self.lg.sign_in("127.0.0.1", "owner", PW), "a loopback peer never needs to sign in"
        )

    def test_five_wrong_passwords_lock_the_address_for_five_minutes_and_not_another(self):
        for _ in range(5):
            self.lg.sign_in(LAN, "owner", "wrong password!!")
        self.assertIsNone(self.lg.sign_in(LAN, "owner", PW), "locked, even with the right password")
        self.assertEqual(self.lg.decide(LAN, "/x"), "locked")
        self.assertIsNotNone(self.lg.sign_in("192.0.2.51", "owner", PW))
        self.clock.t += ll.LOCK_SECONDS + 1
        self.assertIsNotNone(self.lg.sign_in(LAN, "owner", PW))

    def test_slips_far_apart_never_add_up_to_a_lock(self):
        for _ in range(4):
            self.lg.sign_in(LAN, "owner", "wrong password!!")
            self.clock.t += ll.LOCK_SECONDS + 1
        self.lg.sign_in(LAN, "owner", "wrong password!!")
        self.assertFalse(self.lg.locked(LAN), "five slips over twenty minutes is not an attack")
        self.assertIsNotNone(self.lg.sign_in(LAN, "owner", PW))

    def test_the_lock_ends_when_the_oldest_strike_ages_out_and_only_then(self):
        for _ in range(5):
            self.lg.sign_in(LAN, "owner", "wrong password!!")
            self.clock.t += 10
        self.assertTrue(self.lg.locked(LAN))
        self.clock.t += ll.LOCK_SECONDS - 50 + 1  # the first strike is now 301 seconds old
        self.assertFalse(self.lg.locked(LAN))

    def test_the_limit_and_the_window_are_parameters(self):
        lg = ll.LanLogin(
            self.dir / "login.json",
            self.dir / "state.json",
            self.clock,
            rounds=1000,
            lock_after=2,
            lock_seconds=60,
        )
        for _ in range(2):
            lg.sign_in(LAN, "owner", "wrong password!!")
        self.assertTrue(lg.locked(LAN))
        self.assertEqual(lg.decide(LAN, "/x"), "locked")
        self.clock.t += 61
        self.assertFalse(lg.locked(LAN))
        self.assertEqual(lg.lock_after, 2)
        self.assertEqual(
            ll.LanLogin(
                self.dir / "l.json", self.dir / "s.json", lock_after=0, lock_seconds=-5
            ).lock_after,
            1,
        )

    def test_the_strike_table_is_bounded(self):
        for i in range(ll.MAX_TRACKED + 50):
            self.lg.sign_in(f"192.0.2.{i % 250}-{i}", "owner", "wrong password!!")
        self.assertLessEqual(len(self.lg.fails), ll.MAX_TRACKED)


class Devices(Base):
    def test_a_session_lasts_twelve_hours_and_a_device_slides_180_days_from_each_use(self):
        s = self.lg.sign_in(LAN, "owner", PW)
        self.assertEqual(self.lg.devices(), [], "no trust without the https tick")
        d = self.lg.sign_in(LAN, "owner", PW, https=True, label="Phone  A", trust=True)
        self.clock.t += ll.SESSION_SECONDS + 1
        self.assertEqual(self.lg.decide(LAN, "/api/x", s), "deny")
        self.assertEqual(self.lg.decide(LAN, "/api/x", d), "allow")
        first = self.lg.devices()[0]
        self.assertEqual(first["label"], "Phone A")
        self.clock.t += 100 * 86400
        self.assertEqual(self.lg.decide(LAN, "/api/x", d), "allow")
        self.assertGreater(self.lg.devices()[0]["expires"], first["expires"], "each use extends it")
        self.clock.t += 181 * 86400
        self.assertEqual(self.lg.decide(LAN, "/api/x", d), "deny")
        self.assertEqual(self.lg.devices(), [])

    def test_a_busy_device_is_written_back_at_most_hourly(self):
        d = self.lg.sign_in(LAN, "owner", PW, https=True, label="Phone", trust=True)
        state = self.dir / "state.json"
        before = state.read_bytes()
        self.clock.t += 60
        for _ in range(20):
            self.assertEqual(self.lg.decide(LAN, "/api/x", d), "allow")
        self.assertEqual(state.read_bytes(), before, "twenty requests in a minute wrote nothing")
        self.clock.t += ll.TOUCH_SECONDS
        self.assertEqual(self.lg.decide(LAN, "/api/x", d), "allow")
        self.assertNotEqual(state.read_bytes(), before, "after an hour the use is recorded")

    def test_trust_is_not_given_over_plain_http(self):
        self.lg.sign_in(LAN, "owner", PW, https=False, trust=True)
        self.assertEqual(self.lg.devices(), [])

    def test_at_most_25_devices_and_the_least_recently_used_leaves(self):
        toks = []
        for i in range(26):
            self.clock.t += 1
            toks.append(self.lg.sign_in(LAN, "owner", PW, https=True, label=f"d{i}", trust=True))
        rows = self.lg.devices()
        self.assertEqual(len(rows), 25)
        self.assertNotIn("d0", [r["label"] for r in rows])
        self.assertEqual(self.lg.decide(LAN, "/api/x", toks[0]), "deny")

    def test_the_list_never_holds_a_token_or_a_hash_and_the_file_holds_only_hashes(self):
        tok = self.lg.sign_in(LAN, "owner", PW, https=True, trust=True)
        self.assertEqual(sorted(self.lg.devices()[0]), ["expires", "id", "label", "last_used"])
        self.assertNotIn(tok, (self.dir / "state.json").read_text())
        self.assertEqual(stat.S_IMODE(os.stat(self.dir / "state.json").st_mode), 0o600)

    def test_sign_out_one_all_and_a_new_password_end_devices(self):
        a = self.lg.sign_in(LAN, "owner", PW, https=True, label="a", trust=True)
        b = self.lg.sign_in(LAN, "owner", PW, https=True, label="b", trust=True)
        ident = self.lg.devices()[0]["id"]
        self.assertEqual(self.lg.sign_out(ident), {"ok": True})
        self.assertEqual(self.lg.sign_out(ident), {"ok": False})
        self.assertEqual(self.lg.decide(LAN, "/api/x", a), "deny")
        self.assertEqual(self.lg.decide(LAN, "/api/x", b), "allow")
        self.assertEqual(self.lg.sign_out_all(), {"ok": True, "count": 1})
        c = self.lg.sign_in(LAN, "owner", PW, https=True, trust=True)
        self.lg.set_password("owner", "another long password")
        self.assertEqual(
            self.lg.decide(LAN, "/api/x", c), "deny", "a new password signs every device out"
        )

    def test_the_provider_facts_are_the_lan_answer_the_card_draws(self):
        got = self.lg.provider_facts(True, dns="host.local")
        self.assertEqual(
            (got["lan_login"], got["https"], got["dns"], got["targets"]),
            (True, True, "host.local", []),
        )


if __name__ == "__main__":
    unittest.main()
