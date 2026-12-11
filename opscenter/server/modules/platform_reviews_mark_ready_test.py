"""
platform_reviews_mark_ready_test.py
Purpose: The owner's Mark ready for review click on a parked draft (platform_reviews.mark_ready), the draft hold that
         offers it, the 120 second hide after a landed click, the files cache and the live badge on a shipped row. Fakes
         only: a fake gh that records every call, a scratch decisions log. No network and no live state. The null state
         (nothing configured) is a 501 before anything is read.
Run:     python3 platform_reviews_mark_ready_test.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="oprev-markready-"))
for _d in ("", "../../lanes", "../../engine"):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), _d))

import platform_reviews as o  # noqa: E402
import platform_reviews_testenv as te  # noqa: E402

_ENV = {
    "OPRG_CACHE_DIR": str(TMP / "cache"),
    "OPRG_STATE_DIR": str(TMP / "state"),
    "TFGATE_STATE_DIR": str(TMP / "tfstate"),
    "TFGATE_CACHE_DIR": str(TMP / "tfcache"),
    "REVIEW_ACTED_STORE": str(TMP / "review-acted.json"),
}
HEAD = "a" * 40
PR = 12
SPEC = {
    "core": {
        "name": "core",
        "apply": True,
        "watch": [],
        "tiers": {"prod": {"root": "infra/core/prod"}},
    }
}


def setUpModule():
    te.apply(_ENV, TMP)


def tearDownModule():
    te.restore()


class Fake:
    def __init__(self, draft=True, user="owner1", state="open", head=HEAD, stays_draft=False):
        self.calls = []
        self.draft, self.user, self.state, self.head, self.stays_draft = (
            draft,
            user,
            state,
            head,
            stays_draft,
        )

    def __call__(self, args, timeout=60, raw=False):
        self.calls.append(list(args))
        if args[:2] == ["api", f"repos/acme/infra/pulls/{PR}"]:
            return {
                "state": self.state,
                "merged": False,
                "draft": self.draft,
                "title": "t",
                "user": {"login": self.user},
                "head": {"sha": self.head},
            }
        if args[:2] == ["pr", "ready"]:
            self.draft = self.stays_draft
            return ""
        if args[:2] == ["pr", "view"]:
            return {"files": [{"path": "infra/core/prod/main.tf"}]}
        raise AssertionError(args)

    def writes(self):
        return [c for c in self.calls if c[:2] == ["pr", "ready"]]


class Base(unittest.TestCase):
    def setUp(self):
        (TMP / "state").mkdir(exist_ok=True)
        (TMP / "cache").mkdir(exist_ok=True)
        (TMP / "state" / "decisions.jsonl").unlink(missing_ok=True)
        o._MARKED_READY.clear()
        o._FILES_CACHE.clear()
        self.fake = Fake()
        for p in (
            mock.patch.object(o, "_gh", self.fake),
            mock.patch.object(o, "_platform_roots", lambda: SPEC),
            mock.patch.object(o, "_drop_my_cache", lambda: None),
        ):
            p.start()
            self.addCleanup(p.stop)

    def click(self, **kw):
        return o.mark_ready(dict({"pr": PR, "head_sha": HEAD}, **kw))

    def logged(self):
        f = TMP / "state" / "decisions.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


class Click(Base):
    def test_marks_ready_reads_back_and_logs_once_with_what_it_said(self):
        r = self.click()
        self.assertIn("marked #12 ready", r["done"][0])
        self.assertEqual(len(self.fake.writes()), 1)
        rec = self.logged()
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec[0]["decision"], "marked_ready")
        self.assertIn("core", rec[0]["said"])
        self.assertIn("does not merge anything", rec[0]["said"])

    def test_a_second_click_on_the_same_head_writes_nothing_more(self):
        self.click()
        r = self.click()
        self.assertTrue(r["already"])
        self.assertEqual(len(self.fake.writes()), 1)
        self.assertEqual(len(self.logged()), 1)

    def test_dry_run_says_what_it_would_do_and_writes_nothing(self):
        r = self.click(dry_run=True)
        self.assertTrue(r["dry_run"])
        self.assertIn("core", r["says"])
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.logged(), [])

    def test_a_moved_head_a_stranger_a_closed_and_a_ready_pr_are_refused(self):
        for fake, code in (
            (Fake(head="b" * 40), 409),
            (Fake(user="someone"), 403),
            (Fake(state="closed"), 409),
            (Fake(draft=False), 409),
        ):
            with mock.patch.object(o, "_gh", fake), self.assertRaises(o.ReviewError) as cm:
                self.click()
            self.assertEqual(cm.exception.code, code)
            self.assertEqual(fake.writes(), [])

    def test_a_draft_that_still_reads_as_a_draft_fails_closed_and_logs_nothing(self):
        fake = Fake(stays_draft=True)
        with mock.patch.object(o, "_gh", fake), self.assertRaises(o.ReviewError) as cm:
            self.click()
        self.assertEqual(cm.exception.code, 502)
        self.assertEqual(self.logged(), [])

    def test_bad_input_is_a_400(self):
        for payload in ({"pr": "x", "head_sha": HEAD}, {"pr": PR, "head_sha": "abc"}):
            with self.assertRaises(o.ReviewError) as cm:
                o.mark_ready(payload)
            self.assertEqual(cm.exception.code, 400)


class Hold(Base):
    def item(self, **kw):
        return dict({"pr": PR, "head_sha": HEAD, "draft": True, "auto_merge": None}, **kw)

    def test_a_parked_draft_offers_the_click_with_its_words(self):
        am = {"status": "held", "reason": "draft: no gate block"}
        h = o._hold_base(self.item(auto_merge=am))
        self.assertTrue(h["can_mark_ready"])
        self.assertIn("core", h["ready_says"])

    def test_a_draft_the_lane_has_not_read_offers_nothing(self):
        self.assertNotIn("can_mark_ready", o._hold_base(self.item()))

    def test_a_ready_pr_whose_lane_note_still_says_draft_reads_as_marked_ready(self):
        am = {"status": "held", "reason": "draft: waiting"}
        h = o._hold_base(self.item(draft=False, auto_merge=am))
        self.assertTrue(h["marked_ready"])
        self.assertNotIn("can_mark_ready", h)

    def test_a_live_fix_session_takes_the_button_away(self):
        am = {
            "status": "held",
            "reason": "draft: gate",
            "gate": {
                "at": "2026-12-11T10:00:00",
                "results": [{"label": "x", "ok": False, "detail": "d"}],
            },
        }
        h = o._hold(
            self.item(
                auto_merge=am, autofix={"session": "s1", "text": "Working", "state": "running"}
            )
        )
        self.assertNotIn("can_mark_ready", h)


class Cache(Base):
    def test_files_are_read_once_per_head_and_a_failure_is_retried_after_a_minute(self):
        o._pr_files(PR, HEAD)
        o._pr_files(PR, HEAD)
        self.assertEqual(len([c for c in self.fake.calls if c[:2] == ["pr", "view"]]), 1)
        o._FILES_CACHE[(PR, "c" * 40)] = (None, time.time() - 61)
        self.assertEqual(o._pr_files(PR, "c" * 40), ["infra/core/prod/main.tf"])

    def test_a_landed_click_hides_the_draft_for_a_while(self):
        o._MARKED_READY[(PR, HEAD)] = time.time()
        self.assertTrue(o._recently_marked_ready(PR, HEAD))
        o._MARKED_READY[(PR, HEAD)] = time.time() - o.MARKED_READY_TTL_S - 1
        self.assertFalse(o._recently_marked_ready(PR, HEAD))


class Badge(unittest.TestCase):
    def test_a_known_state_is_trimmed_and_anything_else_is_none(self):
        b = o._live_badge(
            {"state": "live", "apps": list("abcdefghij"), "detail": "x" * 500, "checked_at": "t"}
        )
        self.assertEqual(len(b["apps"]), 8)
        self.assertEqual(len(b["detail"]), 300)
        self.assertIsNone(o._live_badge({"state": "other"}))
        self.assertIsNone(o._live_badge(None))


class NullState(unittest.TestCase):
    def test_nothing_configured_is_a_501_before_anything_is_read(self):
        te.restore()
        te.apply(_ENV, TMP, config={})
        try:
            fake = Fake()
            with mock.patch.object(o, "_gh", fake), self.assertRaises(Exception) as cm:
                o.mark_ready({"pr": PR, "head_sha": HEAD})
            self.assertEqual(getattr(cm.exception, "status", None), 501)
            self.assertEqual(fake.calls, [])
        finally:
            te.restore()
            te.apply(_ENV, TMP)


if __name__ == "__main__":
    unittest.main()
