"""
live_truth_queue_failure_test.py
Purpose: live_truth.queue_failure against a fake gh. The card names the failing job and step while the PR's newest
         merge queue run failed, says nothing once the newest run passed, and ignores the runs of other PRs.
Run:     python3 live_truth_queue_failure_test.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import live_truth as lt  # noqa: E402

REPO = "example/synthetic"
SINCE = "2026-12-17T23:00:00Z"


def wf_run(rid, pr, sha, created, conclusion, name="Review"):
    return {
        "id": rid,
        "name": name,
        "head_branch": f"gh-readonly-queue/main/pr-{pr}-{sha}",
        "head_sha": sha,
        "created_at": created,
        "conclusion": conclusion,
        "html_url": f"https://example.test/runs/{rid}",
    }


JOBS = {
    11: [
        {"name": "gate", "conclusion": "success", "steps": []},
        {
            "name": "selftest",
            "conclusion": "failure",
            "steps": [
                {"name": "Set up job", "conclusion": "success"},
                {"name": "Run tooling tests", "conclusion": "failure"},
            ],
        },
    ],
    13: [{"name": "lint / typecheck / test / build", "conclusion": "failure", "steps": []}],
}


class FakeApi:
    def __init__(self, runs, jobs=None, fail=False):
        self.runs, self.jobs, self.fail, self.calls = (
            runs,
            jobs if jobs is not None else JOBS,
            fail,
            [],
        )

    def __call__(self, args, timeout=30):
        url = args[1]
        self.calls.append(url)
        if self.fail:
            raise RuntimeError("rate limited")
        if "/jobs" in url:
            return {"jobs": self.jobs.get(int(url.split("/runs/")[1].split("/")[0]), [])}
        return {"workflow_runs": self.runs}


class QueueFailureTest(unittest.TestCase):
    def fetch(self, api, pr=86, since=SINCE):
        orig, lt._gh = lt._gh, api
        try:
            return lt._fetch_queue_failure((REPO, pr, since))
        finally:
            lt._gh = orig

    def test_names_the_job_and_step_that_failed_in_the_newest_queue_run(self):
        runs = [
            wf_run(10, 86, "a" * 40, "2026-12-17T23:33:00Z", "failure"),
            wf_run(11, 86, "b" * 40, "2026-12-18T00:05:00Z", "failure"),
            wf_run(12, 86, "b" * 40, "2026-12-18T00:05:00Z", "success", name="change-gate"),
        ]
        got = self.fetch(FakeApi(runs))
        self.assertEqual(got["checks"], ["Review / selftest (Run tooling tests)"])
        self.assertEqual(got["url"], "https://example.test/runs/11")

    def test_a_job_with_no_failed_step_is_named_without_one(self):
        runs = [wf_run(13, 86, "c" * 40, "2026-12-18T00:10:00Z", "failure", name="CI")]
        self.assertEqual(
            self.fetch(FakeApi(runs))["checks"], ["CI / lint / typecheck / test / build"]
        )

    def test_a_later_passing_queue_run_means_nothing_failed_now(self):
        runs = [
            wf_run(11, 86, "b" * 40, "2026-12-18T00:05:00Z", "failure"),
            wf_run(14, 86, "d" * 40, "2026-12-18T01:37:00Z", "success"),
        ]
        self.assertEqual(self.fetch(FakeApi(runs)), {})

    def test_other_prs_queue_runs_are_ignored(self):
        runs = [wf_run(11, 31, "b" * 40, "2026-12-18T00:05:00Z", "failure")]
        self.assertEqual(self.fetch(FakeApi(runs)), {})

    def test_a_cancelled_queue_run_is_not_named_as_a_failure(self):
        runs = [wf_run(15, 86, "e" * 40, "2026-12-18T00:05:00Z", "cancelled")]
        self.assertEqual(self.fetch(FakeApi(runs)), {})

    def test_a_failed_read_raises_so_the_card_keeps_its_generic_line(self):
        with self.assertRaises(RuntimeError):
            self.fetch(FakeApi([], fail=True))

    def test_the_window_is_bounded_by_time_and_not_by_count(self):
        api = FakeApi([])
        self.fetch(api)
        self.assertIn("created=%3E%3D2026-12-17T23%3A00%3A00Z", api.calls[0])
        self.assertIn("per_page=100", api.calls[0])

    def test_a_failed_read_is_unknown_to_the_card(self):
        orig, lt._gh = lt._gh, FakeApi([], fail=True)
        try:
            lt.invalidate()
            self.assertIsNone(lt.queue_failure(REPO, 86, SINCE))
        finally:
            lt._gh = orig
            lt.invalidate()

    def test_a_queue_on_another_base_branch_is_read_too(self):
        r = wf_run(11, 86, "b" * 40, "2026-12-18T00:05:00Z", "failure")
        r["head_branch"] = "gh-readonly-queue/release/1.x/pr-86-" + "b" * 40
        self.assertTrue(self.fetch(FakeApi([r]))["checks"])


if __name__ == "__main__":
    unittest.main()
