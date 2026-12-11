"""
repo_reviews_approve_test.py
Purpose: Tests for the owner approval of the owner's own lane repo PRs (repo_reviews.approve, the approval offer in
         _repo, peek) in both states: nothing configured (no offer, a 501 refusal, no gh call) and the approver
         configured. A fake gh answers every call from a world file and logs each call with the gh config dir it
         ran under, so nothing touches the code host and no approval is ever posted for real.
Run:     python3 repo_reviews_approve_test.py
"""

import importlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="repo-reviews-approve-"))
WORLD = TMP / "world.json"
CALLS = TMP / "calls.jsonl"
APPROVER_DIR = TMP / "gh-approver"
GH = TMP / "gh"
CFG = TMP / "reviews-config.json"
LOG = TMP / "approvals.log"
GH.write_text(
    """#!/usr/bin/env python3
import json, os, sys
W = json.load(open("@WORLD@"))
a = sys.argv[1:]
open("@CALLS@", "a").write(json.dumps({"args": a, "cfg": os.environ.get("GH_CONFIG_DIR", "")}) + "\\n")
def out(o):
    print(json.dumps(o))
    sys.exit(0)
if a[:2] == ["pr", "list"]:
    out(W["prs"])
if a[:2] == ["workflow", "run"]:
    print("ok")
    sys.exit(0)
if a[:1] == ["api"]:
    path = [x for x in a[1:] if x.startswith("repos/") or x == "user"][0]
    if path == "user":
        print(W["login"])
        sys.exit(0)
    if "-X" in a and path.endswith("/reviews"):
        if W.get("post_fail"):
            sys.stderr.write("HTTP 422")
            sys.exit(1)
        W["posted"] = {x.split("=", 1)[0]: x.split("=", 1)[1] for x in a if "=" in x and not x.startswith("repos/")}
        json.dump(W, open("@WORLD@", "w"))
        out({"id": 77})
    if "/reviews/77" in path:
        out(W["readback"])
    if "/reviews?" in path:
        out(W["reviews"])
    if "/check-runs" in path:
        out({"check_runs": W["check_runs"]})
    if "/pulls/" in path:
        out(W["live"])
    if "/issues" in path or "/pulls?" in path:
        out([])
out({})
""".replace("@WORLD@", str(WORLD)).replace("@CALLS@", str(CALLS))
)
GH.chmod(0o755)
ENV = {
    "OPSCENTER_REVIEWS_CONFIG": str(CFG),
    "REPO_REVIEWS_GH_BIN": str(GH),
    "REVIEW_ACTED_STORE": str(TMP / "acted.json"),
    "CORE_LANE_STATE": str(TMP / "lane-state.json"),
}
sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = "acme/core"
OTHER = "acme/other"
HEAD = "b" * 40
rr = None
review_acted = None
_saved = {}


def config(approver=True, **kw):
    d = {
        "owner": "owner1",
        "repo_reviews": [REPO, OTHER],
        "core_lane_repo": REPO,
    }
    if approver:
        d["approver"] = {
            "login": "approver1",
            "check": "review-bot",
            "gh_config": str(APPROVER_DIR),
            "log": str(LOG),
            "kick_workflow": "automerge.yml",
            "kick_wait_s": 0,
            "kick_step_s": 0,
        }
    d.update(kw)
    CFG.write_text(json.dumps(d))


def setUpModule():
    global rr, review_acted
    for k, v in ENV.items():
        _saved[k] = os.environ.get(k)
        os.environ[k] = v
    import repo_reviews
    import review_acted as ra

    rr = importlib.reload(repo_reviews)
    review_acted = ra
    # review_acted may already be imported by another test in the same process, so point it at the temp store directly
    _saved["STORE"] = ra.STORE
    ra.STORE = TMP / "acted.json"


def tearDownModule():
    if "STORE" in _saved:
        review_acted.STORE = _saved.pop("STORE")
    for k, v in _saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def rollup(**names):
    return [
        {"name": n, "conclusion": c, "completedAt": "2026-11-18T10:00:00Z"}
        for n, c in names.items()
    ]


def pr_row(
    rolls=None, author="owner1", draft=False, mergeable="MERGEABLE", state="BLOCKED", head=HEAD
):
    return {
        "number": 307,
        "title": "feat: a change",
        "url": "https://example.invalid/x/y/pull/307",
        "author": {"login": author},
        "headRefOid": head,
        "isDraft": draft,
        "mergeable": mergeable,
        "mergeStateStatus": state,
        "reviewRequests": [],
        "statusCheckRollup": rolls
        or rollup(ci="SUCCESS", app="SUCCESS", **{"review-bot": "FAILURE"}),
        "createdAt": "2026-11-18T09:00:00Z",
        "updatedAt": "2026-11-18T09:00:00Z",
        "autoMergeRequest": None,
    }


def live(**kw):
    d = {
        "state": "open",
        "merged": False,
        "title": "feat: a change",
        "head": {"sha": HEAD},
        "user": {"login": "owner1"},
        "draft": False,
        "mergeable_state": "blocked",
    }
    d.update(kw)
    return d


def world(**kw):
    w = {
        "prs": [pr_row()],
        "login": "approver1",
        "live": live(),
        "reviews": [],
        "readback": {"state": "APPROVED", "commit_id": HEAD, "user": {"login": "approver1"}},
        "check_runs": [
            {
                "name": "review-bot",
                "conclusion": "failure",
                "output": {"title": "needs owner", "summary": "No owner approval on this head."},
            }
        ],
    }
    w.update(kw)
    WORLD.write_text(json.dumps(w))


def signed_in(yes=True):
    APPROVER_DIR.mkdir(exist_ok=True)
    hosts = APPROVER_DIR / "hosts.yml"
    if yes:
        hosts.write_text("github.com:\n    user: approver1\n")
    elif hosts.exists():
        hosts.unlink()


def calls():
    if not CALLS.exists():
        return []
    return [json.loads(x) for x in CALLS.read_text().splitlines() if x.strip()]


def posts():
    return [c for c in calls() if "-X" in c["args"]]


class Base(unittest.TestCase):
    def setUp(self):
        CALLS.unlink(missing_ok=True)
        Path(TMP / "acted.json").unlink(missing_ok=True)
        LOG.unlink(missing_ok=True)
        config()
        rr._flagged.clear()
        rr._cache.update(at=0.0, data=None)
        signed_in(True)
        world()
        self.kicks = []
        self.real_kick = rr._kick_automerge
        rr._kick_automerge = lambda *a: self.kicks.append(a)

    def tearDown(self):
        rr._kick_automerge = self.real_kick

    def row(self):
        needs = rr._repo(REPO)["needs_me"]
        if not needs:
            self.fail("the PR is not on Needs me")
        return needs[0]


class Offer(Base):
    def test_offered_when_only_the_review_check_is_red(self):
        r = self.row()
        a = r["approval"]
        self.assertEqual(a["head"], HEAD)
        self.assertTrue(a["ready"])
        self.assertEqual(a["approver"], "approver1")
        self.assertIn("needs owner", a["flagged"])
        self.assertIn("No owner approval", a["flagged"])

    def test_not_ready_says_how_to_sign_in(self):
        signed_in(False)
        a = self.row()["approval"]
        self.assertFalse(a["ready"])
        self.assertIn("gh auth login --web", a["signin"])
        self.assertIn(str(APPROVER_DIR), a["signin"])

    def test_not_offered_when_another_check_is_red(self):
        world(prs=[pr_row(rollup(ci="FAILURE", **{"review-bot": "FAILURE"}))])
        self.assertIsNone(self.row()["approval"])

    def test_not_offered_while_a_check_runs(self):
        world(
            prs=[
                pr_row(
                    rollup(ci="SUCCESS", **{"review-bot": "FAILURE"})
                    + [{"name": "app", "status": "IN_PROGRESS"}]
                )
            ]
        )
        self.assertIsNone(self.row()["approval"])

    def test_not_offered_for_a_conflict(self):
        world(prs=[pr_row(mergeable="CONFLICTING", state="DIRTY")])
        self.assertIsNone(self.row()["approval"])

    def test_not_offered_for_someone_elses_pr(self):
        world(prs=[pr_row(author="someone")])
        self.assertIsNone(self.row()["approval"])

    def test_not_offered_for_another_repo(self):
        world(prs=[pr_row()])
        needs = rr._repo(OTHER)["needs_me"]
        self.assertTrue(needs)
        self.assertNotIn("approval", needs[0])


class Approve(Base):
    def payload(self, **kw):
        d = {"repo": "core", "pr": 307, "head_sha": HEAD}
        d.update(kw)
        return d

    def test_approves_the_exact_head_as_the_second_account(self):
        r = rr.approve(self.payload())
        self.assertFalse(r["already"])
        self.assertIn("bbbbbbbb", r["done"][0])
        p = posts()
        self.assertEqual(len(p), 1)
        self.assertEqual(p[0]["cfg"], str(APPROVER_DIR))
        w = json.loads(WORLD.read_text())
        self.assertEqual(w["posted"]["commit_id"], HEAD)
        self.assertEqual(w["posted"]["event"], "APPROVE")
        # the default account never posted anything
        self.assertTrue(all(c["cfg"] == str(APPROVER_DIR) for c in p))

    def test_reads_the_review_back_by_id(self):
        rr.approve(self.payload())
        self.assertTrue(any("/reviews/77" in " ".join(c["args"]) for c in calls()))

    def test_hides_the_pr_with_a_note_and_logs_one_line(self):
        rr.approve(self.payload())
        tomb = review_acted.active(REPO)
        self.assertEqual(tomb[307]["outcome"], "approved")
        self.assertIn("the merge lane takes it next", tomb[307]["note"])
        self.assertIn("approved on bbbbbbbb", tomb[307]["note"])
        lines = (TMP / "approvals.log").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertRegex(
            lines[0],
            r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [A-Z]{2,5} \| approver1 \| .*#307 \| bbbbbbbb \| approved$",
        )

    def test_starts_the_merge_sweep_nudge_for_this_head(self):
        rr.approve(self.payload())
        for _ in range(50):
            if self.kicks:
                break
            time.sleep(0.02)
        self.assertEqual(self.kicks, [(REPO, 307, HEAD)])

    def test_the_nudge_asks_the_sweep_once_the_check_passes(self):
        world(check_runs=[{"name": "review-bot", "conclusion": "success", "output": {}}])
        self.assertTrue(self.real_kick(REPO, 307, HEAD))
        run = [c for c in calls() if c["args"][:2] == ["workflow", "run"]]
        self.assertEqual(len(run), 1)
        self.assertIn("automerge.yml", run[0]["args"])
        self.assertEqual(run[0]["cfg"], "")  # runs as the default account, not the approver
        self.assertEqual(run[0]["args"][-2:], ["--ref", "main"])

    def test_the_nudge_gives_up_and_never_dispatches_while_the_check_is_red(self):
        self.assertFalse(self.real_kick(REPO, 307, HEAD))
        self.assertEqual([c for c in calls() if c["args"][:2] == ["workflow", "run"]], [])

    def test_refuses_when_the_head_moved(self):
        world(live=live(head={"sha": "c" * 40}))
        with self.assertRaisesRegex(rr.ApprovalRefused, "moved on"):
            rr.approve(self.payload())
        self.assertEqual(posts(), [])

    def test_refuses_without_the_seen_head(self):
        with self.assertRaisesRegex(rr.ApprovalRefused, "moved on"):
            rr.approve(self.payload(head_sha=""))
        self.assertEqual(posts(), [])

    def test_refuses_when_the_approver_is_not_signed_in(self):
        signed_in(False)
        with self.assertRaisesRegex(rr.ApprovalRefused, "gh auth login --web"):
            rr.approve(self.payload())
        self.assertEqual(posts(), [])

    def test_refuses_when_the_signed_in_account_is_not_the_owner(self):
        world(login="someone")
        with self.assertRaisesRegex(rr.ApprovalRefused, "not approver1"):
            rr.approve(self.payload())
        self.assertEqual(posts(), [])

    def test_refuses_someone_elses_pr_a_draft_and_a_conflict(self):
        world(live=live(user={"login": "someone"}))
        with self.assertRaisesRegex(rr.ApprovalRefused, "not the owner"):
            rr.approve(self.payload())
        world(live=live(draft=True))
        with self.assertRaisesRegex(rr.ApprovalRefused, "draft"):
            rr.approve(self.payload())
        world(live=live(mergeable_state="dirty"))
        with self.assertRaisesRegex(rr.ApprovalRefused, "conflict"):
            rr.approve(self.payload())
        self.assertEqual(posts(), [])

    def test_refuses_another_repo(self):
        with self.assertRaisesRegex(rr.ApprovalRefused, "only for the lane repo"):
            rr.approve(self.payload(repo="other"))
        with self.assertRaisesRegex(rr.ApprovalRefused, "only for the lane repo"):
            rr.approve(self.payload(repo="nope"))
        self.assertEqual(calls(), [])

    def test_a_second_click_on_the_same_head_posts_nothing(self):
        world(reviews=[{"user": {"login": "approver1"}, "state": "APPROVED", "commit_id": HEAD}])
        r = rr.approve(self.payload())
        self.assertTrue(r["already"])
        self.assertEqual(posts(), [])
        self.assertIn("already approved", r["done"][0])

    def test_an_approval_on_an_older_head_does_not_count(self):
        world(
            reviews=[{"user": {"login": "approver1"}, "state": "APPROVED", "commit_id": "c" * 40}]
        )
        r = rr.approve(self.payload())
        self.assertFalse(r["already"])
        self.assertEqual(len(posts()), 1)

    def test_a_readback_that_is_not_approved_on_the_head_fails_and_hides_nothing(self):
        world(readback={"state": "COMMENTED", "commit_id": HEAD, "user": {"login": "approver1"}})
        with self.assertRaisesRegex(rr.ApprovalFailed, "did not read back"):
            rr.approve(self.payload())
        self.assertEqual(review_acted.active(REPO), {})
        self.assertFalse((TMP / "approvals.log").exists())

    def test_a_github_error_on_the_post_fails_closed(self):
        world(post_fail=True)
        with self.assertRaises(rr.ApprovalFailed):
            rr.approve(self.payload())
        self.assertEqual(review_acted.active(REPO), {})

    def test_a_pr_that_already_merged_is_recorded_not_approved(self):
        world(live=live(state="closed", merged=True))
        r = rr.approve(self.payload())
        self.assertTrue(r["already"])
        self.assertEqual(posts(), [])
        self.assertEqual(review_acted.active(REPO)[307]["outcome"], "merged")


class NoKickWorkflow(Base):
    def test_no_workflow_named_means_no_nudge_and_no_gh_call(self):
        config(approver=True)
        d = json.loads(CFG.read_text())
        del d["approver"]["kick_workflow"]
        CFG.write_text(json.dumps(d))
        self.assertFalse(self.real_kick(REPO, 307, HEAD))
        self.assertEqual(calls(), [])


class Statuses(Base):
    def test_a_refusal_maps_to_409_and_a_github_failure_to_502(self):
        self.assertEqual(rr.ApprovalRefused.status, 409)
        self.assertEqual(rr.ApprovalFailed.status, 502)
        world(post_fail=True)
        with self.assertRaises(rr.ApprovalFailed) as cm:
            rr.approve({"repo": "core", "pr": 307, "head_sha": HEAD})
        self.assertTrue(str(cm.exception))


class Peek(Base):
    def test_peek_never_calls_the_code_host(self):
        rr._cache.update(at=0.0, data=None)
        self.assertIsNone(rr.peek())
        self.assertEqual(calls(), [])
        rr._cache.update(at=1.0, data={"repos": []})
        self.assertEqual(rr.peek(), {"repos": []})
        self.assertEqual(calls(), [])


class NullState(unittest.TestCase):
    """No approver configured: no offer, no key on any row, a 501 refusal, nothing run, nothing written."""

    def setUp(self):
        CALLS.unlink(missing_ok=True)
        LOG.unlink(missing_ok=True)
        config(approver=False)
        rr._flagged.clear()
        rr._cache.update(at=0.0, data=None)
        signed_in(True)
        world()

    def test_no_offer_and_no_approval_key(self):
        needs = rr._repo(REPO)["needs_me"]
        self.assertTrue(needs)
        self.assertNotIn("approval", needs[0])
        self.assertEqual([c for c in calls() if "check-runs" in " ".join(c["args"])], [])

    def test_approve_answers_501_and_calls_nothing(self):
        with self.assertRaises(rr.cfg.NotConfigured) as cm:
            rr.approve({"repo": "core", "pr": 307, "head_sha": HEAD})
        self.assertEqual(cm.exception.status, 501)
        self.assertEqual(calls(), [])
        self.assertFalse(LOG.exists())

    def test_no_config_file_at_all_is_the_same(self):
        CFG.unlink()
        with self.assertRaises(rr.cfg.NotConfigured):
            rr.approve({"repo": "core", "pr": 307, "head_sha": HEAD})
        self.assertIsNone(rr.peek())


if __name__ == "__main__":
    unittest.main()
