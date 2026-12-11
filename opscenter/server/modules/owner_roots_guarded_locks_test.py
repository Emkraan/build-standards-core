"""
owner_roots_guarded_locks_test.py
Purpose: A plan that writes under a guarded parent (a locked identity, say) lists the lift on the card before the click, and
         apply lifts only the guard of a parent the card listed, never one the plan manages, never a guard above or
         beside it, then restores and verifies it whatever happened. A fake provider only, nothing reaches a cloud.
Run:     python3 owner_roots_guarded_locks_test.py
"""

from __future__ import annotations

import importlib
import os
import tempfile
import unittest
from pathlib import Path

import owner_protections as op

PARENT = "/g/a/ident-one"
OTHER = "/g/a/ident-two"
GUARD = "pipeline-guard"
ADDR = "x_credential.one"


def prot(scope, name=GUARD, level="ReadOnly", kind="resource"):
    return {
        "id": f"{scope}/locks/{name}",
        "name": name,
        "level": level,
        "notes": "n",
        "scope": scope,
        "kind": kind,
    }


class Fake:
    liftable_kinds = ["resource"]
    restore_tries = 2
    restore_wait_s = 0
    settle_tries = 1
    settle_wait_s = 0

    def __init__(self, protections, touched=None, managed=()):
        self.live = {p["id"]: dict(p) for p in protections}
        self.touched = (
            touched if touched is not None else {PARENT: {"id": PARENT, "addresses": [ADDR]}}
        )
        self.managed = set(managed)
        self.lifted, self.restored, self.reads = [], [], 0

    def protection_group(self, i):
        return "g"

    def list_protections(self, groups, log):
        self.reads += 1
        return [dict(p) for p in self.live.values()]

    def guarded_writes(self, show):
        return self.touched, self.managed

    def guard_parent(self, rec):
        if (
            rec.get("name") == GUARD
            and rec.get("level") == "ReadOnly"
            and rec.get("kind") == "resource"
        ):
            return rec["scope"].lower()
        return None

    def lift_protection(self, rec, log):
        self.lifted.append(rec["id"])
        self.live.pop(rec["id"])

    def restore_protection(self, rec, log):
        self.restored.append(rec["id"])
        self.live[rec["id"]] = {
            k: rec[k] for k in ("id", "name", "level", "notes", "scope", "kind")
        }


class Lifts(unittest.TestCase):
    def test_only_the_named_guard_of_a_touched_parent_is_lifted(self):
        locks = [
            prot(PARENT),
            prot(OTHER),
            prot(PARENT, name="other"),
            prot(PARENT, level="CanNotDelete"),
            prot("/g/a"),
        ]
        p = Fake(locks)
        got = op.plan_guard_lifts(*p.guarded_writes(None), locks, p.guard_parent)
        self.assertEqual([x["id"] for x in got], [prot(PARENT)["id"]])
        self.assertEqual((got[0]["covers"], got[0]["reason"]), ([ADDR], "guarded_parent"))

    def test_a_managed_parent_is_left_to_the_plan(self):
        p = Fake([prot(PARENT)], managed={PARENT})
        self.assertEqual(
            op.plan_guard_lifts(*p.guarded_writes(None), [prot(PARENT)], p.guard_parent), []
        )

    def test_a_parent_the_card_did_not_list_is_skipped(self):
        p = Fake([prot(PARENT)])
        args = (*p.guarded_writes(None), [prot(PARENT)], p.guard_parent)
        self.assertEqual(op.plan_guard_lifts(*args, shown=[]), [])
        self.assertEqual(len(op.plan_guard_lifts(*args, shown=[PARENT.upper()])), 1)

    def test_a_differently_cased_parent_still_matches(self):
        p = Fake([prot(PARENT.upper())], touched={PARENT: {"id": PARENT, "addresses": [ADDR]}})
        self.assertEqual(
            len(
                op.plan_guard_lifts(*p.guarded_writes(None), list(p.live.values()), p.guard_parent)
            ),
            1,
        )


class Preview(unittest.TestCase):
    def test_lists_the_lift_in_plain_words(self):
        lifts = op.guard_preview(Fake([prot(PARENT), prot(OTHER)]), {})
        self.assertEqual(
            lifts,
            [
                {
                    "parent": PARENT,
                    "name": "ident-one",
                    "guard": GUARD,
                    "covers": [ADDR],
                    "covers_total": 1,
                }
            ],
        )
        self.assertEqual(
            op.guard_lines(lifts),
            [f"Apply lifts the {GUARD} lock on ident-one for {ADDR} and puts it back."],
        )
        self.assertEqual(op.guard_lines(None), [])

    def test_the_count_of_more_is_the_real_total(self):
        touched = {PARENT: {"id": PARENT, "addresses": [f"x.c{i}" for i in range(14)]}}
        lifts = op.guard_preview(Fake([prot(PARENT)], touched=touched), {})
        self.assertEqual((len(lifts[0]["covers"]), lifts[0]["covers_total"]), (10, 14))
        self.assertIn("and 13 more and puts it back.", op.guard_lines(lifts)[0])

    def test_nothing_touched_or_no_guard_lists_nothing_and_reads_nothing(self):
        p = Fake([prot(PARENT)], touched={})
        self.assertEqual(op.guard_preview(p, {}), [])
        self.assertEqual(p.reads, 0)
        self.assertEqual(op.guard_preview(Fake([]), {}), [])

    def test_a_plan_that_manages_the_guard_lists_nothing(self):
        self.assertEqual(op.guard_preview(Fake([prot(PARENT)], managed={PARENT}), {}), [])

    def test_a_provider_without_the_hooks_does_nothing(self):
        class Bare:
            def list_protections(self, groups, log):
                raise AssertionError("read")

        self.assertEqual(op.guard_preview(Bare(), {}), [])
        self.assertEqual(op.guard_preview(None, {}), [])

    def test_an_unreadable_list_fails_closed(self):
        p = Fake([prot(PARENT)])
        p.list_protections = lambda g, log: (_ for _ in ()).throw(RuntimeError("lock list failed"))
        with self.assertRaisesRegex(RuntimeError, "lock list"):
            op.guard_preview(p, {})


class Apply(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="guard-test-"))
        self.logged = []
        self.p = Fake([prot(PARENT), prot(OTHER), prot("/g/a")])
        self.before = {k: dict(v) for k, v in self.p.live.items()}
        self.h = op.Hooks(self.p, self.logged.append, sleep=lambda s: None)

    def go(self, deletes=(), shown=(PARENT,)):
        st = self.h.before_apply(
            list(deletes), None, self.tmp, guarded=self.p.guarded_writes(None), shown=shown
        )
        return st, self.h.after_apply(st, None)

    def test_lifts_restores_and_verifies_only_the_touched_guard(self):
        st, (n, errs) = self.go()
        self.assertEqual((n, errs), (1, []))
        self.assertEqual(self.p.lifted, [prot(PARENT)["id"]])
        self.assertEqual(self.p.live, self.before)
        self.assertEqual(
            [r["decision"] for r in self.logged], ["owner_lock_lifted", "owner_lock_restored"]
        )
        self.assertEqual(self.logged[0]["reason"], "guarded_parent")
        self.assertTrue((self.tmp / "lifted.json").exists())

    def test_a_card_that_never_listed_the_parent_lifts_nothing(self):
        st, (n, errs) = self.go(shown=())
        self.assertEqual((n, self.p.lifted), (0, []))

    def test_no_card_data_at_all_lifts_nothing(self):
        st = self.h.before_apply([], None, self.tmp)
        self.assertEqual((st["lifted"], self.p.lifted, self.p.reads), ([], [], 0))
        st = self.h.before_apply([], None, self.tmp, guarded=self.p.guarded_writes(None))
        self.assertEqual(st["lifted"], [])

    def test_a_delete_and_a_write_under_one_guard_lift_it_once(self):
        gid = prot(PARENT)["id"]
        child = f"{PARENT}/child"
        self.p.live[gid]["scope"] = PARENT
        st, (n, errs) = self.go(deletes=[child])
        self.assertEqual(self.p.lifted.count(gid), 1)
        self.assertEqual(n, len(self.p.lifted))
        self.assertEqual(self.p.live, self.before)

    def test_a_restore_failure_is_reported(self):
        def boom(rec, log):
            raise RuntimeError("busy")

        self.p.restore_protection = boom
        st, (n, errs) = self.go()
        self.assertEqual(n, 0)
        self.assertTrue(any("could not restore" in e for e in errs))


S = Path(tempfile.mkdtemp(prefix="owner-roots-guard-test-"))
PROVIDER = S / "provider.py"
PROVIDER.write_text(
    f"""
import sys
sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
from owner_roots_guarded_locks_test import Fake, prot, PARENT, OTHER

FAKE = Fake([prot(PARENT), prot(OTHER)])


class P(type(FAKE)):
    expected_identity = "admin-account"

    def __init__(self):
        self.__dict__.update(FAKE.__dict__)
"""
)
o = None
_saved = {}


def setUpModule():
    global o
    for k in ("OWNER_ROOTS_CACHE", "OWNER_ROOTS_PROVIDER", "OWNER_ROOTS_DECISIONS"):
        _saved[k] = os.environ.get(k)
    os.environ["OWNER_ROOTS_CACHE"] = str(S / "cache")
    os.environ["OWNER_ROOTS_PROVIDER"] = f"{PROVIDER}:P"
    os.environ["OWNER_ROOTS_DECISIONS"] = str(S / "decisions.jsonl")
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


class Wiring(unittest.TestCase):
    def setUp(self):
        o.CACHE.mkdir(parents=True, exist_ok=True)
        o.STATUS.write_text("{}")

    def test_the_default_lock_model_lifts_the_listed_parent_and_nothing_without_the_card(self):
        p = o.provider()
        g = p.guarded_writes(None)
        st = o._before_apply([], None, S / "l1", guarded=g, shown=[PARENT])
        self.assertEqual([x["scope"] for x in st["lifted"]], [PARENT])
        self.assertEqual(o._before_apply([], None, S / "l2", guarded=g, shown=[])["lifted"], [])
        self.assertEqual(o._before_apply([], None, S / "l3")["lifted"], [])

    def test_the_card_carries_the_plain_words_only_while_a_plan_is_pending(self):
        lifts = op.guard_preview(o.provider(), {})
        o._update(
            "ident:dev",
            name="ident",
            tier="dev",
            state="pending",
            plan_sha256="a" * 64,
            lock_lifts=lifts,
        )
        o._update("other:dev", name="other", tier="dev", state="clean", lock_lifts=lifts)
        got = {i["key"]: i["lock_lift_lines"] for i in o.get()["items"]}
        self.assertEqual(got["ident:dev"], op.guard_lines(lifts))
        self.assertEqual(got["other:dev"], [])


if __name__ == "__main__":
    unittest.main()
