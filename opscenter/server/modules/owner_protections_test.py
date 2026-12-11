"""
owner_protections_test.py
Purpose: The protection model of the owner apply flow against a fake provider: only a protection that covers a planned
         delete is lifted, a protection of a kind that is never lifted blocks the apply before any lift, the lifted set is
         written to a file before the first lift, every lifted protection is restored with its name, level and notes, a
         restore is retried, a thing that is gone is reported not retried, and a list that differs afterwards is an error.
Run:     python3 owner_protections_test.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import owner_protections as op


class Fake:
    liftable_kinds = ["resource"]
    restore_tries = 3
    restore_wait_s = 0
    settle_tries = 2
    settle_wait_s = 0

    def __init__(self, protections, fail_restore=0, gone=False):
        self.live = {p["id"]: dict(p) for p in protections}
        self.lifted, self.restored = [], []
        self.fail_restore, self.gone = fail_restore, gone

    def protection_group(self, i):
        return i.split("/")[1]

    def list_protections(self, groups, log):
        return [dict(p) for p in self.live.values()]

    def lift_protection(self, rec, log):
        self.lifted.append(rec["id"])
        self.live.pop(rec["id"])

    def restore_protection(self, rec, log):
        if self.gone:
            raise RuntimeError("scope not found")
        if self.fail_restore:
            self.fail_restore -= 1
            raise RuntimeError("busy")
        self.restored.append(rec["id"])
        self.live[rec["id"]] = {
            k: rec[k] for k in ("id", "name", "level", "notes", "scope", "kind")
        }


def prot(i, scope, kind="resource", level="CanNotDelete", notes="keep"):
    return {
        "id": i,
        "name": f"lock-{i}",
        "level": level,
        "notes": notes,
        "scope": scope,
        "kind": kind,
    }


class T(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.d = Path(tempfile.mkdtemp(prefix="owner-prot-test-"))

    def hooks(self, p):
        return op.Hooks(p, self.log.append, sleep=lambda s: None)

    def test_only_covering_protection_is_lifted_and_restored(self):
        p = Fake([prot("a", "/g/x/res1"), prot("b", "/g/x/other")])
        h = self.hooks(p)
        st = h.before_apply(["/g/x/res1/child"], print, self.d)
        self.assertEqual(p.lifted, ["a"])
        self.assertTrue((self.d / "lifted.json").exists())
        restored, errs = h.after_apply(st, print)
        self.assertEqual((restored, errs), (1, []))
        self.assertEqual(p.live["a"]["notes"], "keep")
        self.assertEqual(
            [r["decision"] for r in self.log], ["owner_lock_lifted", "owner_lock_restored"]
        )

    def test_unliftable_kind_blocks_before_any_lift(self):
        p = Fake([prot("a", "/g/x/res1"), prot("b", "/g/x", kind="group")])
        with self.assertRaises(op.ProtectionBlocked) as c:
            self.hooks(p).before_apply(["/g/x/res1"], print, self.d)
        self.assertIn("group", str(c.exception))
        self.assertEqual(p.lifted, [])
        self.assertFalse((self.d / "lifted.json").exists())

    def test_no_deletes_reads_nothing(self):
        p = Fake([prot("a", "/g/x")])
        st = self.hooks(p).before_apply([], print, self.d)
        self.assertEqual(st["lifted"], [])
        self.assertEqual(p.lifted, [])

    def test_restore_is_retried_then_succeeds(self):
        p = Fake([prot("a", "/g/x/r")], fail_restore=2)
        h = self.hooks(p)
        st = h.before_apply(["/g/x/r"], print, self.d)
        self.assertEqual(h.after_apply(st, print), (1, []))

    def test_restore_that_keeps_failing_is_reported(self):
        p = Fake([prot("a", "/g/x/r")], fail_restore=9)
        h = self.hooks(p)
        st = h.before_apply(["/g/x/r"], print, self.d)
        restored, errs = h.after_apply(st, print)
        self.assertEqual(restored, 0)
        self.assertTrue(any("could not restore" in e for e in errs))

    def test_gone_scope_is_reported_without_retry(self):
        p = Fake([prot("a", "/g/x/r")], gone=True)
        h = self.hooks(p)
        st = h.before_apply(["/g/x/r"], print, self.d)
        restored, errs = h.after_apply(st, print)
        self.assertEqual(restored, 0)
        self.assertTrue(any("is gone" in e for e in errs))

    def test_list_that_differs_afterwards_is_an_error(self):
        p = Fake([prot("a", "/g/x/r")])
        h = self.hooks(p)
        st = h.before_apply(["/g/x/r"], print, self.d)
        orig = p.restore_protection
        p.restore_protection = lambda rec, log: (
            (orig(dict(rec, level="ReadOnly"), log) or None)
            or p.live[rec["id"]].update(level="ReadOnly")
        )
        _, errs = h.after_apply(st, print)
        self.assertTrue(any("differs" in e for e in errs))

    def test_partial_lift_state_still_reaches_after(self):
        p = Fake([prot("a", "/g/x/r"), prot("b", "/g/x/r/s")])
        calls = {"n": 0}
        orig = p.lift_protection

        def lift(rec, log):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("lift failed")
            orig(rec, log)

        p.lift_protection = lift
        h = self.hooks(p)
        with self.assertRaises(RuntimeError) as c:
            h.before_apply(["/g/x/r/s"], print, self.d)
        st = c.exception.state
        self.assertEqual(len(st["lifted"]), 2)

    def test_covers_matches_a_parent_never_a_prefix_of_a_name(self):
        self.assertTrue(op.covers("/g/x", "/g/x/y"))
        self.assertFalse(op.covers("/g/x", "/g/xy"))
        self.assertTrue(op.covers("/G/X", "/g/x"))

    def test_a_protection_on_the_deleted_thing_itself_is_lifted(self):
        p = Fake([prot("a", "/g/x/res1")])
        self.hooks(p).before_apply(["/g/x/res1"], print, self.d)
        self.assertEqual(p.lifted, ["a"])

    def test_a_lookalike_name_is_not_a_parent_in_the_plan(self):
        p = Fake([prot("a", "/g/x/res1"), prot("b", "/g/x/res", kind="group")])
        h = self.hooks(p)
        st = h.before_apply(["/g/x/res1"], print, self.d)
        self.assertEqual(p.lifted, ["a"])
        self.assertEqual(h.after_apply(st, print), (1, []))

    def test_a_protection_elsewhere_does_not_block(self):
        p = Fake([prot("a", "/g/x/res1"), prot("b", "/g/other", kind="group")])
        self.hooks(p).before_apply(["/g/x/res1"], print, self.d)
        self.assertEqual(p.lifted, ["a"])

    def test_a_protection_of_a_wider_kind_blocks_before_any_lift(self):
        p = Fake([prot("a", "/g/x/res1"), prot("b", "/g", kind="account")])
        with self.assertRaises(op.ProtectionBlocked) as c:
            self.hooks(p).before_apply(["/g/x/res1"], print, self.d)
        self.assertIn("account", str(c.exception))
        self.assertEqual(p.lifted, [])

    def test_deletes_with_nothing_above_them_lift_nothing(self):
        p = Fake([prot("a", "/g/elsewhere/res9")])
        h = self.hooks(p)
        st = h.before_apply(["/g/x/res1"], print, self.d)
        self.assertEqual((p.lifted, st["lifted"]), ([], []))
        self.assertFalse((self.d / "lifted.json").exists())
        self.assertEqual(h.after_apply(st, print), (0, []))

    def test_only_the_protections_a_delete_needs_are_lifted_and_restored(self):
        p = Fake([prot("a", "/g/x/r1"), prot("b", "/g/x/r2"), prot("c", "/g/x/r3")])
        h = self.hooks(p)
        st = h.before_apply(["/g/x/r1/c", "/g/x/r3"], print, self.d)
        self.assertEqual(sorted(p.lifted), ["a", "c"])
        self.assertEqual(h.after_apply(st, print), (2, []))
        self.assertEqual(sorted(p.restored), ["a", "c"])

    def test_configured(self):
        self.assertFalse(op.configured(None))
        self.assertFalse(op.configured(object()))
        self.assertTrue(op.configured(Fake([])))


if __name__ == "__main__":
    unittest.main()
