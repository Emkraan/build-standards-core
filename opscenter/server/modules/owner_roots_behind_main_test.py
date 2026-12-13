"""
owner_roots_behind_main_test.py
Purpose: A PR head behind main plans main's own applies as deletes. The owner's own non-draft PR gets main brought in
         first (the provider's update_branch, once per head, never when git cannot say it is behind, never when the head
         moved), a plan that still deletes what main declares is refused with the cure, and with no hook the PR plans as
         before. A fake provider and a fake git only, nothing reaches a remote.
Run:     python3 owner_roots_behind_main_test.py
"""

from __future__ import annotations

import importlib
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

S = tempfile.mkdtemp(prefix="owner-roots-behind-test-")
o = None
_saved = {}
HEAD = "d" * 40
OTHER_HEAD = "e" * 40


def setUpModule():
    global o
    for k in (
        "OWNER_ROOTS_CACHE",
        "OWNER_ROOTS_PROVIDER",
        "OWNER_ROOTS_DECISIONS",
        "OWNER_ROOTS_NO_BRANCH_UPDATE",
    ):
        _saved[k] = os.environ.get(k)
    os.environ["OWNER_ROOTS_CACHE"] = os.path.join(S, "cache")
    os.environ["OWNER_ROOTS_DECISIONS"] = os.path.join(S, "decisions.jsonl")
    os.environ.pop("OWNER_ROOTS_PROVIDER", None)
    os.environ.pop("OWNER_ROOTS_NO_BRANCH_UPDATE", None)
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


class Prov:
    own_author = "me"

    def __init__(self, answer=(True, "")):
        self.answer, self.calls, self.draft = answer, [], False

    def open_prs(self):
        return [
            {
                "number": 7,
                "headRefOid": HEAD,
                "title": "t",
                "url": "u",
                "author": "me",
                "isDraft": self.draft,
            }
        ]

    def pr_files(self, n):
        return ["roots/ident/main.tf"]

    def update_branch(self, pr, head):
        self.calls.append((pr, head))
        return self.answer


class Git:
    """The git commands _bring_main_in and _behind_main use. behind is the merge-base --is-ancestor exit code."""

    def __init__(self):
        self.behind, self.fetched, self.fetch_rc, self.count = 1, HEAD, 0, 3
        self.main_has, self.head_has = True, False

    def run(self, args, cwd=None, timeout=1200, log=None):
        r = lambda rc=0, out="": SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        a = list(args)
        if "fetch" in a:
            return r(self.fetch_rc)
        if "rev-parse" in a and "FETCH_HEAD" in a:
            return r(0, self.fetched + "\n")
        if "--is-ancestor" in a:
            return r(self.behind)
        if "rev-list" in a:
            return r(0, f"{self.count}\n")
        if "grep" in a:
            has = self.main_has if "origin/main" in a else self.head_has
            return r(0 if has else 1)
        return r(0)


class Base(unittest.TestCase):
    def setUp(self):
        o.CACHE.mkdir(parents=True, exist_ok=True)
        o.STATUS.write_text("{}")
        os.environ.pop("OWNER_ROOTS_NO_BRANCH_UPDATE", None)
        self.git, self.prov, self.planned = Git(), Prov(), []
        spec, ts = {"watch": []}, {"root": "roots/ident"}
        for p in (
            mock.patch.object(o, "_run", self.git.run),
            mock.patch.object(o, "provider", lambda: self.prov),
            mock.patch.object(o, "owner_roots", lambda wt=None: [("ident", "dev", spec, ts, {})]),
            mock.patch.object(o, "plan", lambda *a, **k: self.planned.append((a, k))),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.key = o._pr_key("ident", "dev", 7, HEAD)

    def decisions(self):
        path = os.environ["OWNER_ROOTS_DECISIONS"]
        if not os.path.exists(path):
            return []
        with open(path) as fh:
            return [json.loads(x)["decision"] for x in fh.read().splitlines()]


class BringMainIn(Base):
    def test_behind_main_updates_once_pinned_to_the_head_and_skips_the_plan(self):
        o.plan_prereqs()
        self.assertEqual(self.prov.calls, [(7, HEAD)])
        self.assertEqual(self.planned, [])
        self.assertEqual(o._load_status()["items"][self.key]["branch_update_sent"], HEAD)
        self.assertEqual(self.decisions()[-1], "owner_prereq_update_branch")
        # the same head again never sends a second update, and plans as before
        o.plan_prereqs()
        self.assertEqual(len(self.prov.calls), 1)
        self.assertEqual(len(self.planned), 1)

    def test_each_skip_condition_plans_as_before(self):
        cases = {
            "not behind": lambda: setattr(self.git, "behind", 0),
            "cannot tell": lambda: setattr(self.git, "behind", 128),
            "fetched other head": lambda: setattr(self.git, "fetched", OTHER_HEAD),
            "fetch failed": lambda: setattr(self.git, "fetch_rc", 1),
            "provider says skip": lambda: setattr(self.prov, "answer", None),
            "draft": lambda: setattr(self.prov, "draft", True),
            "switched off": lambda: os.environ.__setitem__("OWNER_ROOTS_NO_BRANCH_UPDATE", "1"),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.setUp()
                self.prov.calls.clear()
                change()
                o.plan_prereqs()
                self.assertEqual(len(self.planned), 1)
                if name != "provider says skip":
                    self.assertEqual(self.prov.calls, [])

    def test_failed_update_is_logged_and_the_plan_runs(self):
        self.prov.answer = (False, "conflict")
        o.plan_prereqs()
        self.assertEqual(len(self.planned), 1)
        self.assertEqual(self.decisions()[-1], "owner_prereq_update_branch_failed")

    def test_a_provider_that_raises_never_stops_the_plan(self):
        def boom(pr, head):
            raise RuntimeError("gh down")

        self.prov.update_branch = boom
        o.plan_prereqs()
        self.assertEqual(len(self.planned), 1)

    def test_no_update_hook_plans_as_before(self):
        del Prov.update_branch
        try:
            o.plan_prereqs()
        finally:
            Prov.update_branch = lambda self, pr, head: (
                self.calls.append((pr, head)),
                self.answer,
            )[1]
        self.assertEqual(len(self.planned), 1)

    def test_another_authors_pr_is_never_updated(self):
        self.prov.own_author = "someone"
        o.plan_prereqs()
        self.assertEqual((self.prov.calls, self.planned), ([], []))


RES = [
    {"address": "x_thing.keep", "action": "destroy"},
    {"address": "x_other.mine", "action": "replace"},
]


class BehindMain(Base):
    def test_destroys_main_declares_and_the_head_lacks_are_named(self):
        self.assertEqual(
            o._behind_main(HEAD, "roots/ident", RES),
            {"commits": 3, "addresses": ["x_other.mine", "x_thing.keep"]},
        )

    def test_nothing_to_say_when_not_behind_or_nothing_destroyed_or_git_fails(self):
        self.git.count = 0
        self.assertIsNone(o._behind_main(HEAD, "roots/ident", RES))
        self.git.count = 3
        self.assertIsNone(
            o._behind_main(HEAD, "roots/ident", [{"address": "a.b", "action": "add"}])
        )
        self.git.fetch_rc = 1
        self.assertIsNone(o._behind_main(HEAD, "roots/ident", RES))

    def test_an_object_the_head_still_declares_is_the_prs_own_delete(self):
        self.git.head_has = True
        self.assertEqual(o._behind_main(HEAD, "roots/ident", RES), {"commits": 3, "addresses": []})

    def test_the_refusal_names_the_cure_when_the_deletes_are_main_s_own(self):
        why = o._pr_refusal(
            {
                "counts": {"destroy": 2, "replace": 0},
                "behind_main": {"commits": 3, "addresses": ["x_thing.keep"]},
            }
        )
        self.assertIn("Update the PR branch from main", why)
        self.assertIn("3 commit(s) behind main", why)

    def test_a_delete_that_is_the_prs_own_keeps_the_plain_refusal(self):
        why = o._pr_refusal(
            {"counts": {"destroy": 1}, "behind_main": {"commits": 3, "addresses": []}}
        )
        self.assertIn("A PR prerequisite apply only adds or changes", why)
        self.assertIsNone(o._pr_refusal({"counts": {"add": 2}}))


if __name__ == "__main__":
    unittest.main()
