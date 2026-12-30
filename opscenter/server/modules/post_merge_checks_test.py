"""
post_merge_checks_test.py
Purpose: The post-merge checks. Off: with no provider nothing is imported, no route exists and no file is written. On: the read route is closed
         until the provider authorises it, the rules of add and amend, the verdicts, what counts as needing attention, the one Action Center
         item, and a store that cannot be read (an error, never an empty list, and never written over).
Run:     python3 post_merge_checks_test.py
"""

import contextlib
import datetime as dt
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import registry as reg  # noqa: E402

REPO = "o/r"


class Provider:
    def __init__(self, allow=True):
        self.allow = allow

    def authorize(self, headers, action, key=None):
        return "owner" if self.allow and action == "postmerge.read" else None

    def pr_url(self, repo, pr):
        return f"https://code.example.test/{repo}/{pr}"


class Base(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        for k in [k for k in os.environ if k.startswith("OPSCENTER_")]:
            del os.environ[k]
        os.environ["OPSCENTER_ROOT"] = str(self.d)
        os.environ["OPSCENTER_POST_MERGE_REPO"] = REPO
        self.store = self.d / "state" / "dashboard" / "post-merge-checks.json"
        self.jobs([{"id": "live1", "enabled": True}, {"id": "off1", "enabled": False}])
        import automation_actions
        import post_merge_checks

        self.board = importlib.reload(automation_actions)  # its store path is read at import
        self.m = post_merge_checks

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def jobs(self, jobs):
        f = self.d / "agent" / "cron" / "jobs.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"jobs": jobs}))

    def add(self, pr=1, **kw):
        base = {"title": f"Change {pr}", "check": "Read the first run", "owner": "me"}
        if "due" not in kw and "closer" not in kw:
            base["due"] = "2099-01-01"
        return self.m.add(pr, **{**base, **kw})

    def rows(self, now=None):
        return self.m.view(now)["items"]

    def cards(self):
        return [i for i in self.board.action_items() if "post-merge-" in i["key"]]


class Store(Base):
    def test_add_needs_an_owner_an_ending_and_a_repository(self):
        for bad in ({"owner": " "}, {"due": ""}, {"title": ""}, {"check": ""}, {"url": "ftp://x"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.add(**bad)
        for due in ("2026-2-1", "2026-02-30", "soon"):
            with self.assertRaises(ValueError, msg=due):
                self.add(due=due)
        del os.environ["OPSCENTER_POST_MERGE_REPO"]
        with self.assertRaises(ValueError):
            self.add()
        self.assertFalse(self.store.exists())

    def test_a_closer_must_be_a_known_kind_and_a_job_that_runs(self):
        for bad in ("live1", "timer:x", "cron:", "cron:off1", "cron:ghost"):
            with self.assertRaises(ValueError, msg=bad):
                self.add(closer=bad)
        self.assertEqual(self.add(closer="cron:live1")["closer"], "cron:live1")
        self.assertEqual(self.add(2, closer="workflow:nightly.yml")["due"], "")

    def test_the_url_comes_from_the_provider_unless_given(self):
        self.assertEqual(self.add(provider=Provider())["url"], "https://code.example.test/o/r/1")
        self.assertEqual(
            self.add(url="https://x.test/1", provider=Provider())["url"], "https://x.test/1"
        )
        self.assertEqual(self.add()["url"], "")

    def test_the_same_pull_request_replaces_its_entry_and_another_repository_does_not(self):
        self.add()
        self.add(check="Read the second run")
        self.add(repo="o/other")
        self.assertEqual(
            sorted((r["key"], r["check"]) for r in self.rows()),
            [("o/other#1", "Read the first run"), ("o/r#1", "Read the second run")],
        )

    def test_amend_changes_only_what_is_given_and_only_a_pending_check(self):
        first = self.add()
        out = self.m.amend(1, owner="you")
        self.assertEqual(
            (out["owner"], out["due"], out["added_utc"]), ("you", first["due"], first["added_utc"])
        )
        with self.assertRaises(ValueError):
            self.m.amend(1)
        with self.assertRaises(KeyError):
            self.m.amend(9, owner="you")
        self.m.close(1, "passed")
        with self.assertRaises(ValueError):
            self.m.amend(1, owner="me")

    def test_a_failure_needs_a_note_and_stays_a_pass_leaves_after_a_day(self):
        self.add()
        with self.assertRaises(ValueError):
            self.m.close(1, "failed")
        self.m.close(1, "failed", "the column is missing")
        later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)
        out = self.m.view(later)
        self.assertEqual((out["open"], out["failed"]), (1, 1))
        self.assertIn("the column is missing", out["items"][0]["problem"])
        self.m.close(1, "passed", "fixed")
        self.assertEqual((self.m.view()["open"], len(self.rows())), (0, 1))
        self.assertEqual(self.rows(later), [])


class Attention(Base):
    def test_a_due_date_is_read_in_the_configured_zone(self):
        self.add(due="2026-06-10")
        at = dt.datetime(2026, 6, 11, 2, 0, tzinfo=dt.timezone.utc)
        self.assertTrue(self.rows(at)[0]["stale"])
        os.environ["OPSCENTER_POST_MERGE_TZ"] = "America/Los_Angeles"
        self.assertFalse(self.rows(at)[0]["stale"])
        os.environ["OPSCENTER_POST_MERGE_TZ"] = "Nowhere/Land"
        with self.assertRaises(ValueError):
            self.rows(at)

    def test_a_closer_that_stops_running_is_flagged_and_an_unreadable_job_list_is_not(self):
        self.add(closer="cron:live1")
        self.assertEqual(self.rows()[0]["problem"], "")
        self.jobs([{"id": "live1", "enabled": False}])
        self.assertIn("no longer exists or is disabled", self.rows()[0]["problem"])
        (self.d / "agent" / "cron" / "jobs.json").write_text("{")
        self.assertEqual(self.rows()[0]["problem"], "")

    def test_with_no_due_date_a_check_is_flagged_after_two_days(self):
        self.add(closer="workflow:nightly.yml")
        now = dt.datetime.now(dt.timezone.utc)
        self.assertFalse(self.rows(now + dt.timedelta(hours=47))[0]["stale"])
        self.assertTrue(self.rows(now + dt.timedelta(hours=49))[0]["stale"])


class Sync(Base):
    def test_one_item_for_the_set_a_changed_set_replaces_it_and_a_clean_store_closes_it(self):
        self.assertEqual(self.m.sync()["raised_or_updated"], 0)
        self.assertEqual(self.cards(), [])
        self.add(1, due="2020-01-01")
        self.assertEqual(self.m.sync()["raised_or_updated"], 1)
        self.assertEqual(self.m.sync()["raised_or_updated"], 0)
        one = self.cards()
        self.assertEqual((len(one), one[0]["title"]), (1, "1 post-merge check needs a verdict"))
        self.assertEqual((one[0]["priority"], one[0]["links"]), ("medium", []))
        self.add(2, due="2020-01-01")
        self.m.close(2, "failed", "no rows")
        os.environ["OPSCENTER_POST_MERGE_LINK"] = "https://ops.example.test/reviews"
        self.assertEqual(self.m.sync()["closed"], 1)
        two = self.cards()
        self.assertEqual((len(two), two[0]["priority"]), (1, "high"))
        self.assertNotEqual(one[0]["key"], two[0]["key"])
        self.assertEqual(two[0]["links"][0]["url"], "https://ops.example.test/reviews")
        self.m.close(1, "passed")
        self.m.close(2, "passed")
        self.assertEqual(self.m.sync()["closed"], 1)
        self.assertEqual(self.cards(), [])

    def test_a_dry_run_changes_nothing(self):
        self.add(1, due="2020-01-01")
        self.assertEqual(self.m.sync(dry_run=True)["raised_or_updated"], 1)
        self.assertEqual(self.cards(), [])

    def test_an_unreadable_store_leaves_the_board_alone_and_is_never_written_over(self):
        self.add(1, due="2020-01-01")
        self.m.sync()
        for broken in ("{", "[]", '{"items": {}}'):
            self.store.write_text(broken)
            self.assertIn("skipped", self.m.sync())
            with self.assertRaises(self.m.StoreUnreadable):
                self.add(3)
            self.assertEqual(self.store.read_text(), broken)
        self.assertEqual(len(self.cards()), 1)


class Route(Base):
    def get(self, provider):
        r = reg.Registry()
        self.m.register(r, provider)
        self.assertEqual(r.paths(), [("GET", "/api/post-merge")])
        route, groups = r.match("GET", "/api/post-merge")
        return route.handler(
            reg.Request("GET", "/api/post-merge", body=None, headers={}, groups=groups)
        )

    def test_a_read_writes_no_file(self):
        self.assertEqual(self.get(Provider()), {"items": [], "open": 0, "failed": 0, "error": None})
        self.assertFalse((self.d / "state").exists())

    def test_it_is_closed_until_the_provider_authorises(self):
        for p in (None, Provider(allow=False)):
            with self.assertRaises(PermissionError):
                self.get(p)

    def test_an_unreadable_store_is_an_error_with_no_count(self):
        self.add()
        self.store.write_text("{")
        out = self.get(Provider())
        self.assertIsNone(out["open"])
        self.assertIn("could not be read", out["error"])


class Slot(Base):
    CODE = (
        "import sys; sys.path[:0] = [{0!r}, {1!r}]; import registry, optional; r = registry.Registry(); "
        "print(optional.register(r), r.paths(), 'post_merge_checks' in sys.modules)"
    )

    def run_slot(self, **env):
        code = self.CODE.format(str(HERE), str(HERE.parent))
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, **env},
        )
        return out.stdout.strip()

    def test_off_registers_nothing_imports_nothing_and_writes_nothing(self):
        self.assertEqual(self.run_slot(), "[] [] False")
        self.assertFalse((self.d / "state").exists())

    def test_on_adds_the_one_route(self):
        out = self.run_slot(OPSCENTER_POST_MERGE_PROVIDER=f"{Path(__file__).resolve()}:Provider")
        self.assertEqual(out, "['post_merge'] [('GET', '/api/post-merge')] True")


class Cli(Base):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.m.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_add_list_pass_and_the_refusals(self):
        base = ("add", "--pr", "5", "--title", "T", "--check", "C", "--owner", "me")
        self.assertEqual(self.run_cli(*base)[0], 1)
        self.assertEqual(self.run_cli(*base, "--due", "2099-01-01")[0], 0)
        self.assertEqual(json.loads(self.run_cli("list")[1])["open"], 1)
        code, _, err = self.run_cli("pass", "--pr", "6")
        self.assertEqual((code, "unknown entry" in err), (1, True))
        self.assertEqual(self.run_cli("pass", "--pr", "5", "--note", "seen")[0], 0)
        self.store.write_text("{")
        self.assertEqual(self.run_cli("list")[0], 1)
        self.assertEqual(self.run_cli("sync")[0], 1)


if __name__ == "__main__":
    unittest.main()
