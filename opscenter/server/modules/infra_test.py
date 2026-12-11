"""
infra_test.py
Purpose: The Infrastructure page against a fake code host script and a provider file: the null default answers the empty
         shapes, the code host view lists PRs with a check summary and workflows red on main, the runner fleet and the live
         jobs read the configured repo, a provider fills spend, cron, the VM and the log, and a bad provider is refused.
Run:     python3 infra_test.py
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="infra-test-"))
CALLS = TMP / "calls.log"
GH = TMP / "gh"
GH.write_text(
    "#!/usr/bin/env python3\nimport json, sys\n"
    f"open({str(CALLS)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
    "a = sys.argv[1:]\n"
    "if a[:2] == ['pr', 'list']:\n"
    "    print(json.dumps([{'number': 3, 'title': 't', 'author': {'login': 'x'}, 'isDraft': False, 'reviewDecision': '',\n"
    "        'statusCheckRollup': [{'name': 'ci', 'conclusion': 'FAILURE', 'status': 'COMPLETED', 'workflowName': 'w'},\n"
    "                              {'name': 'lint', 'conclusion': 'SUCCESS', 'status': 'COMPLETED', 'workflowName': 'w'}],\n"
    "        'updatedAt': '2026-10-01T00:00:00Z', 'url': 'u', 'headRefName': 'b', 'mergeStateStatus': 'CLEAN'}]))\n"
    "elif a[:2] == ['run', 'list']:\n"
    "    print(json.dumps([{'databaseId': 9, 'workflowName': 'build', 'displayTitle': 'x', 'status': 'completed',\n"
    "        'conclusion': 'failure', 'event': 'push', 'headBranch': 'main', 'createdAt': '2026-10-01T00:00:00Z',\n"
    "        'updatedAt': '2026-10-01T00:00:00Z', 'url': 'u'}]))\n"
    "elif a[0] == 'api' and a[1].endswith('/actions/runners'):\n"
    "    print(json.dumps({'runners': [{'name': 'r1', 'status': 'online', 'busy': False, 'labels': [{'name': 'self-hosted'}]}]}))\n"
    "elif a[0] == 'api' and '/actions/runs?status=' in a[1]:\n"
    "    print(json.dumps({'workflow_runs': [{'id': 5, 'display_title': 'run', 'name': 'w', 'head_branch': 'b',\n"
    "        'created_at': 'c', 'html_url': 'u'}]}))\n"
    "elif a[0] == 'api' and a[1].endswith('/jobs?per_page=50'):\n"
    "    print(json.dumps({'jobs': [{'id': 1, 'name': 'j', 'status': 'in_progress', 'steps': [{'number': 1, 'name': 's'}]}]}))\n"
    "elif a[0] == 'api' and '/actions/runs?per_page=8' in a[1]:\n"
    "    print(json.dumps({'workflow_runs': [{'id': 5, 'status': 'in_progress', 'name': 'w', 'updated_at': 'u1'}]}))\n"
    "else:\n    print('{}')\n"
)
GH.chmod(0o755)
PROV = TMP / "provider.py"
PROV.write_text(
    "class P:\n"
    "    def spend(self):\n        return {'generated_utc': 'now', 'months': [], 'jobs': [{'id': 'a'}]}\n"
    "    def cron(self):\n        return {'generated_utc': 'now', 'scheduler_heartbeat_age_s': 900,\n"
    "                'jobs': [{'name': 'nightly', 'health': 'failing'}, {'name': 'ok', 'health': 'ok'}]}\n"
    "    def vm(self):\n        return {'name': 'vm1', 'status': 'Running'}\n"
    "    def job_log(self, runner, lines):\n        return ['\\x1b[32mstep ok\\x1b[0m', 'next']\n"
    "    def health(self):\n        return [('OK', 'fine'), ('WARN', 'backup is old')]\n"
    "    def fallback_active(self):\n        return True\n"
)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import infra  # noqa: E402
import swr  # noqa: E402

_old_gh = infra.GH


def setUpModule():
    infra.GH = str(GH)


def tearDownModule():
    infra.GH = _old_gh
    for k in ("INFRA_REPOS", "INFRA_RUNNER_REPO", "OPSCENTER_INFRA_PROVIDER", "INFRA_BILLING_USER"):
        os.environ.pop(k, None)


class Infra(unittest.TestCase):
    def setUp(self):
        swr._mem.clear()
        infra._done_jobs.clear()
        infra._live_jobs_seen.clear()
        for k in ("INFRA_REPOS", "INFRA_RUNNER_REPO", "OPSCENTER_INFRA_PROVIDER"):
            os.environ.pop(k, None)
        CALLS.write_text("")

    def test_the_null_default_answers_the_empty_shapes(self):
        self.assertEqual(infra.github()["repos"], [])
        r = infra.runners()
        self.assertEqual((r["repo"], r["vm"], r["runners"], r["links"]), ("", None, [], {}))
        self.assertEqual(infra.live_jobs()["runs"], [])
        self.assertEqual(infra.cron()["jobs"], [])
        self.assertEqual((infra.spend()["jobs"], infra.spend()["totals"]["d7"]), ([], 0))
        self.assertEqual(
            infra.badge_problems(),
            {
                "count": 0,
                "items": [],
                "areas": {"jobs": [], "spend": [], "ci": []},
                "looks": {"ci": []},
            },
        )
        with self.assertRaises(infra.NotConfigured) as e:
            infra.job_log("runner-1")
        self.assertEqual(e.exception.status, 501)
        self.assertEqual(CALLS.read_text(), "")

    def test_the_code_host_view_summarises_checks_and_finds_red_on_main(self):
        os.environ["INFRA_REPOS"] = "acme/app,acme/infra"
        g = infra.github()
        self.assertEqual(g["repos"], ["acme/app", "acme/infra"])
        pr = g["prs"][0]
        self.assertEqual(
            (pr["checks"]["pass"], pr["checks"]["fail"], pr["checks"]["failing"]), (1, 1, ["ci"])
        )
        self.assertEqual({x["workflow"] for x in g["red_on_main"]}, {"build"})

    def test_the_runner_fleet_and_live_jobs_read_the_configured_repo(self):
        os.environ["INFRA_RUNNER_REPO"] = "acme/infra"
        r = infra.runners()
        self.assertEqual([x["name"] for x in r["runners"]], ["r1"])
        self.assertEqual((len(r["queued"]), len(r["running"])), (1, 1))
        self.assertIn("actions", r["links"])
        live = infra.live_jobs()
        self.assertTrue(live["active"])
        self.assertEqual(live["runs"][0]["jobs"][0]["steps"][0]["name"], "s")

    def test_a_provider_fills_spend_cron_vm_log_and_the_badge(self):
        os.environ["OPSCENTER_INFRA_PROVIDER"] = f"{PROV}:P"
        self.assertEqual(infra.spend()["jobs"], [{"id": "a"}])
        self.assertEqual(len(infra.cron()["jobs"]), 2)
        os.environ["INFRA_RUNNER_REPO"] = "acme/infra"
        self.assertEqual(infra.runners()["vm"]["name"], "vm1")
        log = infra.job_log("runner-1", 5)
        self.assertEqual(log["lines"], ["step ok", "next"])
        items = infra.badge_problems()["items"]
        self.assertIn("nightly: failing", items)
        self.assertIn("nightly: failing", infra.badge_problems()["areas"]["jobs"])
        self.assertIn("Model fallback active", infra.badge_problems()["areas"]["spend"])
        self.assertIn("backup is old", infra.badge_problems()["areas"]["ci"])
        self.assertIn("Model fallback active", items)
        self.assertIn("backup is old", items)
        self.assertTrue(any(i.startswith("Scheduler heartbeat 15 min") for i in items))

    def test_workflows_red_on_main_and_offline_runners_are_worth_a_look_from_the_cache_only(self):
        swr._mem["infra:runners"] = {
            "val": {"runners": [{"name": "r1", "status": "offline"}]},
            "at": time.time(),
            "has": True,
        }
        swr._mem["infra:github"] = {
            "val": {"red_on_main": [{"repo": "acme/app", "workflow": "build"}]},
            "at": time.time(),
            "has": True,
        }
        looks = infra.badge_problems()["looks"]["ci"]
        self.assertEqual(looks, ["Runners offline: r1", "acme/app: build is red on main"])
        self.assertEqual(infra.badge_problems()["count"], 0)
        self.assertEqual(CALLS.read_text(), "")

    def test_a_bad_runner_name_and_a_bad_provider_are_refused(self):
        os.environ["OPSCENTER_INFRA_PROVIDER"] = f"{PROV}:P"
        with self.assertRaises(ValueError):
            infra.job_log("../etc")
        os.environ["OPSCENTER_INFRA_PROVIDER"] = str(TMP / "missing.py") + ":P"
        with self.assertRaises(infra.ProviderRefused) as e:
            infra.provider()
        self.assertEqual(e.exception.status, 403)
        os.environ["OPSCENTER_INFRA_PROVIDER"] = "no-colon"
        with self.assertRaises(infra.ProviderRefused):
            infra.provider()


class RunnerTones(unittest.TestCase):
    NOW = infra.dt.datetime(2026, 12, 11, 12, 0, tzinfo=infra.dt.timezone.utc)

    def setUp(self):
        swr._mem.clear()
        for k in (
            "INFRA_REPOS",
            "INFRA_RUNNER_REPO",
            "OPSCENTER_INFRA_PROVIDER",
            "INFRA_QUEUE_WARN_ABOVE",
            "INFRA_BACKUP_WARN_AFTER_H",
        ):
            os.environ.pop(k, None)

    def tearDown(self):
        for k in ("INFRA_QUEUE_WARN_ABOVE", "INFRA_BACKUP_WARN_AFTER_H"):
            os.environ.pop(k, None)

    def backup(self, hours_ago, status="ok"):
        t = self.NOW - infra.dt.timedelta(hours=hours_ago)
        return {"status": status, "latest": {"id": "s1", "time": t.strftime("%Y-%m-%dT%H:%M:%SZ")}}

    def test_the_null_state_has_no_tone_to_show(self):
        self.assertEqual(infra.runners()["tones"], {"queue": None, "backup": None})
        self.assertEqual(infra.runner_tones({}, self.NOW), {"queue": None, "backup": None})

    def test_a_runner_repo_without_a_backup_gets_a_queue_tone_and_no_backup_tone(self):
        os.environ["INFRA_RUNNER_REPO"] = "acme/infra"
        self.assertEqual(infra.runners()["tones"], {"queue": "success", "backup": None})

    def test_the_backup_tone_follows_status_and_age(self):
        def tone(b):
            return infra.runner_tones({"repo": "r", "backup": b}, self.NOW)["backup"]

        self.assertEqual(tone(self.backup(2)), "success")
        self.assertEqual(tone(self.backup(31)), "warning")
        self.assertEqual(tone(self.backup(2, status="failed")), "danger")
        self.assertEqual(
            tone({"status": "ok", "latest": {"id": "s", "time": "not a time"}}), "warning"
        )
        self.assertEqual(tone({"status": "ok"}), "success")
        self.assertIsNone(tone(None))
        self.assertIsNone(tone({}))

    def test_a_naive_time_counts_as_utc(self):
        b = {"status": "ok", "latest": {"id": "s", "time": "2026-12-09T12:00:00"}}
        self.assertEqual(
            infra.runner_tones({"repo": "r", "backup": b}, self.NOW)["backup"], "warning"
        )

    def test_the_queue_tone_turns_above_the_limit(self):
        def tone(n):
            return infra.runner_tones({"repo": "r", "queued": [{}] * n}, self.NOW)["queue"]

        self.assertEqual((tone(0), tone(3), tone(4)), ("success", "success", "warning"))

    def test_the_limits_are_settings_and_a_bad_value_keeps_the_default(self):
        os.environ["INFRA_QUEUE_WARN_ABOVE"] = "0.5"
        os.environ["INFRA_BACKUP_WARN_AFTER_H"] = "1"
        t = infra.runner_tones({"repo": "r", "queued": [{}], "backup": self.backup(2)}, self.NOW)
        self.assertEqual(t, {"queue": "warning", "backup": "warning"})
        for bad in ("abc", "0", "-5", "nan"):
            os.environ["INFRA_QUEUE_WARN_ABOVE"] = bad
            os.environ["INFRA_BACKUP_WARN_AFTER_H"] = bad
            t = infra.runner_tones(
                {"repo": "r", "queued": [{}] * 3, "backup": self.backup(29)}, self.NOW
            )
            self.assertEqual(t, {"queue": "success", "backup": "success"}, bad)

    def test_the_payload_carries_the_tones_when_a_provider_has_a_backup(self):
        prov = TMP / "tones_provider.py"
        prov.write_text(
            "class P:\n    def backup(self):\n        return {'status': 'failed', 'message': 'x'}\n"
        )
        os.environ["OPSCENTER_INFRA_PROVIDER"] = f"{prov}:P"
        os.environ["INFRA_RUNNER_REPO"] = "acme/infra"
        self.assertEqual(infra.runners()["tones"], {"queue": "success", "backup": "danger"})


if __name__ == "__main__":
    unittest.main()
