"""Tests for plans.py. Synthetic files in a scratch folder, Jira refresh stubbed, no real plans."""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

TRACKER = """---
title: Synthetic build
type: tracker
status: active
summary: A synthetic project.
updated: 2026-10-16
tickets: PRJ-101, PRJ-102
next: Do the next thing (me)
---

## Where it stands
Fine.

## Next steps
- [x] First
- [ ] Second
- [ ] Third

## Log
- [x] not a step
"""

SBAR_PLAN = """---
title: Synthetic plan
type: plan
status: proposed
summary: A synthetic SBAR plan.
updated: 2026-10-10
---

## Situation
s
## Background
b
## Assessment
a
## Recommendation
r
"""


class PlansTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "plans"
        self.root.mkdir()
        os.environ["PLANS_DIR"] = str(self.root)
        self.cfg = Path(self.tmp.name) / "plans-config.json"
        self.cfg.write_text(
            json.dumps(
                {
                    "project": "PRJ",
                    "default_repo": "acme/infra",
                    "untracked_repos": ["acme/infra", "acme/app"],
                    "browse_url": "https://tracker.example/browse/",
                }
            )
        )
        os.environ["PLANS_CONFIG"] = str(self.cfg)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import plans

        self.m = importlib.reload(plans)
        self.m._refresh_jira = lambda keys: None
        self._kick = self.m.swr.kick
        self.m.swr.kick = lambda name, fn: None
        self.m._gh = lambda query: (_ for _ in ()).throw(
            AssertionError("real gh must not run in tests")
        )
        self.write("projects/synthetic/tracker.md", TRACKER)
        self.write(
            "projects/synthetic/build-plan.md",
            "---\ntitle: Build plan\ntype: plan\nstatus: approved\n---\nbody\n",
        )
        self.write("projects/synthetic/host-record.md", "# Heading only record\n")
        self.write("library/synthetic-plan.md", SBAR_PLAN)
        self.write(
            "library/old-plan.md",
            "---\ntitle: Old\ntype: plan\nstatus: done\n---\n## Situation\nx\n",
        )
        self.write("library/notes.txt", "not markdown")
        self.write(".format.md", "# hidden spec")

    def tearDown(self):
        self.m.swr.kick = self._kick
        self.tmp.cleanup()
        os.environ.pop("PLANS_DIR", None)
        os.environ.pop("PLANS_CONFIG", None)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_done_with_open_steps_shows_active(self):
        self.write(
            "projects/half/tracker.md",
            "---\ntitle: Half\ntype: tracker\nstatus: done\nupdated: 2026-10-20\n---\n## Next steps\n- [x] a\n- [ ] b\n",
        )
        self.write(
            "projects/whole/tracker.md",
            "---\ntitle: Whole\ntype: tracker\nstatus: done\nupdated: 2026-10-20\n---\n## Next steps\n- [x] a\n",
        )
        st = {p["slug"]: p["status"] for p in self.m.items()["projects"]}
        self.assertEqual(st["half"], "active")
        self.assertEqual(st["whole"], "done")

    def test_untracked_project_takes_its_title_doc(self):
        self.write("projects/named-build/BRIEF.md", "# BRIEF: Rebuild the intake queue\n\nbody\n")
        self.write("projects/bare-heading/BRIEF.md", "# BRIEF\n\nbody\n")
        self.write("projects/notes-only/notes.md", "# Some notes\n")
        self.write("projects/dash-label/BRIEF.md", "# Brief - Move the archive job\n\nbody\n")

        def titles():
            return {p["slug"]: p["title"] for p in self.m.items()["projects"]}

        # Off by default: the folder name, as before.
        self.assertEqual(titles()["named-build"], "Named build")
        self.cfg.write_text(json.dumps({"title_doc": "BRIEF.md"}))
        got = titles()
        self.assertEqual(got["named-build"], "Rebuild the intake queue")
        self.assertEqual(got["bare-heading"], "Bare heading")
        self.assertEqual(got["notes-only"], "Notes only")
        self.assertEqual(got["dash-label"], "Move the archive job")

    def test_index_shapes(self):
        d = self.m.items()
        self.assertEqual([p["slug"] for p in d["projects"]], ["synthetic"])
        pr = d["projects"][0]
        self.assertEqual(pr["title"], "Synthetic build")
        self.assertEqual(pr["tracker"]["progress"], {"done": 1, "total": 3})
        self.assertEqual(pr["tracker"]["tickets"], ["PRJ-101", "PRJ-102"])
        self.assertEqual(pr["tracker"]["next"], "Do the next thing (me)")
        self.assertEqual([x["name"] for x in pr["docs"]], ["build-plan.md", "host-record.md"])
        self.assertEqual(pr["docs"][1]["title"], "Heading only record")
        self.assertFalse(pr["docs"][1]["front_matter"])
        names = [r["name"] for r in d["library"]]
        self.assertEqual(names, ["synthetic-plan.md", "old-plan.md"])
        self.assertTrue(d["library"][0]["sbar"])
        self.assertFalse(d["library"][1]["sbar"])
        self.assertEqual(d["counts"], {"projects": 1, "library": 1, "archived": 0, "stuck": 0})
        ids = [r["id"] for r in d["library"]] + [x["id"] for x in pr["docs"]]
        self.assertNotIn(".format.md", ids)

    def test_read_and_jail(self):
        r = self.m.read("library/synthetic-plan.md")
        self.assertIn("## Situation", r["text"])
        for bad in (
            "../x.md",
            "/etc/passwd",
            "library/../../x.md",
            ".format.md",
            "library/notes.txt",
            "projects",
        ):
            with self.assertRaises(PermissionError, msg=bad):
                self.m.read(bad)
        with self.assertRaises(KeyError):
            self.m.read("library/missing.md")
        with self.assertRaises(PermissionError):
            self.m.read("projects/synthetic")

    def test_archive_restore_file(self):
        v = str((self.root / "library/synthetic-plan.md").stat().st_mtime_ns)
        wi = self.m.archive("library/synthetic-plan.md", v, what_if=True)
        self.assertTrue(wi["what_if"])
        self.assertTrue((self.root / "library/synthetic-plan.md").exists())
        r = self.m.archive("library/synthetic-plan.md", v)
        self.assertEqual(r["to"], "archive/library/synthetic-plan.md")
        self.assertEqual(self.m.items()["counts"]["archived"], 1)
        # Already archived is an idempotent success.
        self.assertTrue(self.m.archive("archive/library/synthetic-plan.md")["already"])
        back = self.m.restore("archive/library/synthetic-plan.md")
        self.assertEqual(back["to"], "library/synthetic-plan.md")
        self.assertTrue((self.root / "library/synthetic-plan.md").exists())

    def test_archive_project_and_conflict(self):
        with self.assertRaises(self.m.Conflict):
            self.m.archive("projects/synthetic", "1")
        v = self.m.items()["projects"][0]["version"]
        r = self.m.archive("projects/synthetic", v)
        self.assertEqual(r["to"], "archive/projects/synthetic")
        d = self.m.items()
        self.assertEqual(d["projects"], [])
        self.assertEqual(d["archived"]["projects"][0]["slug"], "synthetic")
        self.assertTrue((self.root / "projects").is_dir())  # section folder stays
        self.m.restore("archive/projects/synthetic")
        self.assertEqual(self.m.items()["projects"][0]["slug"], "synthetic")
        self.assertFalse((self.root / "archive/projects").exists())

    def test_restore_refuses_overwrite(self):
        self.m.archive("library/old-plan.md")
        self.write("library/old-plan.md", "# new one\n")
        time.sleep(0.01)
        with self.assertRaises(self.m.Conflict):
            self.m.restore("archive/library/old-plan.md")

    # ---- collisions, delete, trash, duplicate flags ----

    def _same_slug_twice(self):
        self.write(
            "archive/projects/synthetic/GOAL.md", "---\ntitle: Old copy\ntype: record\n---\nold\n"
        )

    def test_archive_collision_reports_both_copies(self):
        self._same_slug_twice()
        with self.assertRaises(self.m.Collision) as cm:
            self.m.archive("projects/synthetic")
        d = cm.exception.detail
        self.assertEqual(d["destination"], "archive/projects/synthetic")
        self.assertEqual(d["keep_both_to"], "archive/projects/synthetic-2")
        self.assertEqual(d["existing"]["title"], "Old copy")
        self.assertEqual(d["incoming"]["title"], "Synthetic build")
        self.assertEqual(d["incoming"]["files"], 3)
        # Nothing moved.
        self.assertTrue((self.root / "projects/synthetic/tracker.md").exists())
        self.assertTrue(issubclass(self.m.Collision, self.m.Conflict))

    def test_archive_keep_both_and_replace(self):
        self._same_slug_twice()
        r = self.m.archive("projects/synthetic", on_conflict="keep_both")
        self.assertEqual(r["to"], "archive/projects/synthetic-2")
        self.assertTrue((self.root / "archive/projects/synthetic/GOAL.md").exists())
        self.assertTrue((self.root / "archive/projects/synthetic-2/tracker.md").exists())
        # Replace: the old archived copy goes to the trash, the live one lands in its place.
        self.write("projects/synthetic/tracker.md", TRACKER)
        r2 = self.m.archive("projects/synthetic", on_conflict="replace")
        self.assertEqual(r2["replaces"], "archive/projects/synthetic")
        self.assertTrue(r2["trash"].endswith("__archive__projects__synthetic"))
        self.assertTrue((self.root / ".trash" / r2["trash"] / "GOAL.md").exists())
        self.assertTrue((self.root / "archive/projects/synthetic/tracker.md").exists())
        self.assertFalse((self.root / "archive/projects/synthetic/GOAL.md").exists())

    def test_file_collision_keep_both_suffix(self):
        self.write("archive/library/old-plan.md", "---\ntitle: Older\n---\n")
        with self.assertRaises(self.m.Collision) as cm:
            self.m.archive("library/old-plan.md")
        self.assertEqual(cm.exception.detail["keep_both_to"], "archive/library/old-plan-2.md")
        r = self.m.archive("library/old-plan.md", on_conflict="keep_both")
        self.assertEqual(r["to"], "archive/library/old-plan-2.md")

    def test_what_if_collision_choice_changes_nothing(self):
        self._same_slug_twice()
        r = self.m.archive("projects/synthetic", what_if=True, on_conflict="replace")
        self.assertTrue(r["what_if"])
        self.assertEqual(r["replaces"], "archive/projects/synthetic")
        self.assertFalse((self.root / ".trash").exists())
        with self.assertRaises(PermissionError):
            self.m.archive("projects/synthetic", on_conflict="overwrite")

    def test_delete_project_goes_to_trash_and_undeletes(self):
        v = self.m.items()["projects"][0]["version"]
        with self.assertRaises(self.m.Conflict):
            self.m.delete("projects/synthetic", "1")
        wi = self.m.delete("projects/synthetic", v, what_if=True)
        self.assertTrue(wi["what_if"])
        self.assertTrue((self.root / "projects/synthetic").exists())
        r = self.m.delete("projects/synthetic", v)
        self.assertTrue(r["deleted"])
        self.assertFalse((self.root / "projects/synthetic").exists())
        d = self.m.items()
        self.assertEqual(d["projects"], [])
        self.assertEqual(d["counts"]["archived"], 0)
        self.assertEqual(d["trash"][0]["path"], "projects/synthetic")
        self.assertEqual(d["trash"][0]["kind"], "project")
        self.assertEqual(d["trash"][0]["days_left"], 30)
        self.assertIn('"action": "delete"', (self.root / ".actions.jsonl").read_text())
        back = self.m.undelete(r["trash"])
        self.assertEqual(back["to"], "projects/synthetic")
        self.assertEqual(self.m.items()["projects"][0]["slug"], "synthetic")
        self.assertEqual(self.m.items()["trash"], [])

    def test_delete_archived_file_and_guards(self):
        self.m.archive("library/old-plan.md")
        r = self.m.delete("archive/library/old-plan.md")
        self.assertTrue(r["deleted"])
        self.assertFalse((self.root / "archive/library/old-plan.md").exists())
        with self.assertRaises(PermissionError):
            self.m.delete("projects/synthetic/tracker.md")
        with self.assertRaises(PermissionError):
            self.m.delete("../outside")
        with self.assertRaises(PermissionError):
            self.m.delete(".trash/anything")
        with self.assertRaises(KeyError):
            self.m.delete("library/nope.md")
        with self.assertRaises(PermissionError):
            self.m.undelete("../x")
        with self.assertRaises(KeyError):
            self.m.undelete("20260101T000000Z__library__nope.md")

    def test_undelete_into_a_taken_name_collides(self):
        r = self.m.delete("library/old-plan.md")
        self.write("library/old-plan.md", "---\ntitle: Newer\n---\n")
        with self.assertRaises(self.m.Collision) as cm:
            self.m.undelete(r["trash"])
        self.assertEqual(cm.exception.detail["keep_both_to"], "library/old-plan-2.md")
        back = self.m.undelete(r["trash"], on_conflict="keep_both")
        self.assertEqual(back["to"], "library/old-plan-2.md")

    def test_trash_purges_after_retention(self):
        r = self.m.delete("library/old-plan.md")
        entry = self.root / ".trash" / r["trash"]
        old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=31)
        renamed = entry.with_name(old.strftime(self.m.STAMP_FMT) + "__library__old-plan.md")
        entry.rename(renamed)
        self.assertEqual(self.m.trash_list()[0]["days_left"], 0)
        self.assertEqual(self.m.purge_trash(), [renamed.name])
        self.assertFalse(renamed.exists())
        self.assertIn('"action": "purge"', (self.root / ".actions.jsonl").read_text())

    def test_same_slug_twin_and_similar_flags(self):
        self._same_slug_twice()
        d = self.m.items()
        live = d["projects"][0]
        self.assertEqual(live["twin"]["where"], "archive")
        self.assertEqual(live["twin"]["id"], "archive/projects/synthetic")
        self.assertEqual(d["archived"]["projects"][0]["twin"]["where"], "live")
        self.assertEqual(live["similar"], [])
        # Same title under another slug, and the same ticket set under another slug.
        self.write("projects/synthetic-copy/tracker.md", TRACKER)
        self.write(
            "projects/other-title/tracker.md",
            TRACKER.replace("title: Synthetic build", "title: Other thing"),
        )
        by = {p["slug"]: p for p in self.m.items()["projects"]}
        self.assertEqual(
            {x["slug"] for x in by["synthetic"]["similar"]}, {"synthetic-copy", "other-title"}
        )
        self.assertEqual(
            {x["reason"] for x in by["synthetic"]["similar"]}, {"same title", "same tickets"}
        )
        self.assertEqual(by["synthetic-copy"]["twin"], None)

    def test_library_twin_flag(self):
        self.write("archive/library/synthetic-plan.md", SBAR_PLAN)
        d = self.m.items()
        self.assertEqual(d["library"][0]["twin"]["where"], "archive")

    def test_the_index_hides_the_trash_and_the_actions_log(self):
        self.m.delete("library/old-plan.md")
        d = self.m.items()
        ids = [r["id"] for r in d["library"]] + [r["id"] for r in d["archived"]["library"]]
        self.assertFalse([i for i in ids if i.startswith(".trash") or "actions" in i])
        self.assertEqual(d["trash_days"], 30)

    def test_a_trashed_name_cannot_be_walked_out_of(self):
        for bad in ("../x", "a/b", ".hidden", "a\\b", 7):
            with self.assertRaises(PermissionError):
                self.m.undelete(bad)

    def test_a_failed_log_write_never_blocks_the_move(self):
        (self.root / ".actions.jsonl").mkdir()  # a directory, so every append fails
        with contextlib.redirect_stderr(io.StringIO()) as err:
            r = self.m.archive("library/old-plan.md")
        self.assertIn("could not write", err.getvalue())
        self.assertTrue(r["moved"])

    # ---- freshness: synthetic gh and ticket data only ----

    def _cut(self):
        # The fixture tracker says updated 2026-10-16 and is written now, so its cutoff is that day's end.
        return self.m._written_cutoff("2026-10-16", time.time())

    def _fake_gh(self, nodes_by_key, recent=None):
        def fake(query):
            out = {}
            for i, part in enumerate(query.split("search(")[1:]):
                key = next((k for k in nodes_by_key if k in part.split("{")[0]), None)
                out[f"s{i}"] = {"nodes": nodes_by_key.get(key, [])}
            if "repository(" in query:
                out["r0"] = {"pullRequests": {"nodes": recent or []}}
            return out

        return fake

    def test_behind_when_pr_merged_after_tracker_day(self):
        node = {
            "number": 9,
            "title": "PRJ-101: synthetic change",
            "state": "MERGED",
            "url": "https://github.com/x/y/pull/9",
            "createdAt": "2026-10-16T13:00:00Z",
            "mergedAt": "2026-10-18T15:00:00Z",
            "repository": {"name": "prod"},
        }
        self.m._gh = self._fake_gh({"PRJ-101": [node]})
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        f = self.m.items()["projects"][0]["freshness"]
        self.assertTrue(f["behind"])
        self.assertEqual(f["state"], "ok")
        self.assertEqual(f["events"][0]["kind"], "merged")
        self.assertEqual(f["events"][0]["ref"], "PR prod #9")

    def test_same_day_and_wrong_key_are_not_behind(self):
        same_day = {
            "number": 10,
            "title": "PRJ-101: landed the same day",
            "createdAt": "2026-10-16T13:00:00Z",
            "mergedAt": "2026-10-16T18:00:00Z",
        }
        # The search matched loosely, but the title names another ticket (PRJ-199).
        other = {
            "number": 11,
            "title": "PRJ-199 other",
            "createdAt": "2026-10-19T13:00:00Z",
            "mergedAt": None,
        }
        self.m._gh = self._fake_gh({"PRJ-101": [same_day, other]})
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        f = self.m.items()["projects"][0]["freshness"]
        self.assertFalse(f["behind"])
        self.assertEqual(f["state"], "ok")

    def test_same_day_work_after_the_tracker_was_written_is_behind(self):
        # tracker written 16:30 local, PR merged 17:07 local the same day.
        later = {
            "number": 404,
            "title": "fix(app): later the same day",
            "headRefName": "PRJ-101-app-later",
            "createdAt": "2026-10-16T20:50:00Z",
            "mergedAt": "2026-10-16T21:07:00Z",
            "repository": {"name": "prod"},
        }
        earlier = dict(
            later,
            number=403,
            headRefName="PRJ-101-before",
            mergedAt="2026-10-16T20:00:00Z",
            createdAt="2026-10-16T19:00:00Z",
        )
        within_grace = dict(
            later,
            number=405,
            headRefName="PRJ-101-grace",
            mergedAt="2026-10-16T20:35:00Z",
            createdAt="2026-10-16T20:00:00Z",
        )
        self.m._gh = self._fake_gh({}, recent=[later, earlier, within_grace])
        spec = [("synthetic", "2026-10-16T20:30:00Z", ("PRJ-101",), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        ev = self.m._fresh["results"]["synthetic"]
        self.assertEqual([e["ref"] for e in ev], ["PR prod #404"])

    def test_cutoff_is_mtime_capped_at_the_claimed_day(self):
        import datetime as dt

        noon = dt.datetime(2026, 10, 16, 12, 0).astimezone().timestamp()
        self.assertEqual(
            self.m._written_cutoff("2026-10-16", noon),
            dt.datetime.fromtimestamp(noon, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        later = dt.datetime(2026, 10, 19, 9, 0).astimezone().timestamp()
        end = dt.datetime(2026, 10, 16, 23, 59, 59).astimezone().astimezone(dt.timezone.utc)
        self.assertEqual(
            self.m._written_cutoff("2026-10-16", later), end.strftime("%Y-%m-%dT%H:%M:%SZ")
        )

    def test_ticket_status_change_counts(self):
        self.m._gh = self._fake_gh({})
        with self.m._jira_lock:
            self.m._jira["refs"] = {
                "PRJ-102": {
                    "state": "Done",
                    "done": True,
                    "status_changed": "2026-10-17T10:00:00.000-0400",
                }
            }
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        f = self.m.items()["projects"][0]["freshness"]
        self.assertTrue(f["behind"])
        self.assertEqual(f["events"][0]["ref"], "PRJ-102")
        self.assertIn("Done", f["events"][0]["title"])

    # core-rule: scripting-python.1.9
    def test_failed_read_is_error_never_fresh(self):
        def boom(query):
            raise RuntimeError("gh rc=1 synthetic outage")

        self.m._gh = boom
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        f = self.m.items()["projects"][0]["freshness"]
        self.assertEqual(f["state"], "error")
        self.assertFalse(f["behind"])
        self.assertTrue(f["errors"])

    def test_editing_the_tracker_date_clears_until_rechecked(self):
        node = {
            "number": 9,
            "title": "PRJ-101: x",
            "createdAt": "2026-10-16T13:00:00Z",
            "mergedAt": "2026-10-18T15:00:00Z",
        }
        self.m._gh = self._fake_gh({"PRJ-101": [node]})
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        self.write(
            "projects/synthetic/tracker.md",
            TRACKER.replace("updated: 2026-10-16", "updated: 2026-10-19"),
        )
        f = self.m.items()["projects"][0]["freshness"]
        self.assertEqual(f["state"], "loading")
        self.assertFalse(f["behind"])

    def test_branch_name_counts_when_title_has_no_key(self):
        branch_only = {
            "number": 401,
            "title": "fix(app): no ticket key in this title",
            "headRefName": "PRJ-101-app-validate-strictmode",
            "createdAt": "2026-10-17T13:00:00Z",
            "mergedAt": "2026-10-19T17:00:00Z",
            "repository": {"name": "prod"},
        }
        # PRJ-1019-... must not count for PRJ-101, and a key mid-branch must not count either.
        decoys = [
            dict(branch_only, number=402, headRefName="PRJ-1019-other"),
            dict(branch_only, number=403, headRefName="fix-PRJ-101-later"),
        ]
        self.m._gh = self._fake_gh({}, recent=[branch_only, *decoys])
        spec = [("synthetic", self._cut(), ("PRJ-101",), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        ev = self.m._fresh["results"]["synthetic"]
        self.assertEqual([e["ref"] for e in ev], ["PR prod #401"])
        self.assertEqual(ev[0]["kind"], "merged")

    def test_pr_found_by_title_and_branch_is_listed_once(self):
        node = {
            "number": 9,
            "title": "PRJ-101: both",
            "headRefName": "PRJ-101-both",
            "createdAt": "2026-10-17T13:00:00Z",
            "mergedAt": None,
            "repository": {"name": "prod"},
        }
        self.m._gh = self._fake_gh({"PRJ-101": [node]}, recent=[node])
        spec = [("synthetic", self._cut(), ("PRJ-101",), ("acme/infra",))]
        self.m._refresh_fresh(spec, tuple(spec))
        ev = self.m._fresh["results"]["synthetic"]
        self.assertEqual([(e["ref"], e["kind"]) for e in ev], [("PR prod #9", "opened")])

    def test_local_day_parses_both_stamp_shapes(self):
        self.assertEqual(len(self.m._local_day("2026-10-18T15:00:00Z")), 10)
        self.assertEqual(len(self.m._local_day("2026-10-17T10:00:00.000-0400")), 10)
        self.assertEqual(self.m._local_day("garbage"), "")
        self.assertEqual(self.m._local_day(""), "")

    def _pr(self, num, branch, title, days_ago=1):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days_ago * 86400))
        return {
            "number": num,
            "title": title,
            "headRefName": branch,
            "state": "MERGED",
            "url": f"https://github.com/x/y/pull/{num}",
            "createdAt": stamp,
            "mergedAt": stamp,
            "repository": {"name": "prod"},
        }

    def test_untracked_key_with_three_recent_prs_is_listed(self):
        # PRJ-103 has 3 recent PRs and no tracker, PRJ-101 is named by the tracker,
        # PRJ-104 has only 2, PRJ-105 is old. Only PRJ-103 lists, once per PR.
        nodes = [
            self._pr(1, "PRJ-103-a", "feat: one"),
            self._pr(2, "PRJ-103-b", "PRJ-103: two"),
            self._pr(3, "main-fix", "PRJ-103 three"),
            self._pr(4, "PRJ-101-x", "x"),
            self._pr(5, "PRJ-101-y", "y"),
            self._pr(6, "PRJ-101-z", "z"),
            self._pr(7, "PRJ-104-a", "a"),
            self._pr(8, "PRJ-104-b", "b"),
            self._pr(9, "PRJ-105-a", "a", days_ago=20),
            self._pr(10, "PRJ-105-b", "b", days_ago=20),
            self._pr(11, "PRJ-105-c", "c", days_ago=20),
        ]
        self.m._gh = lambda q: {
            "r0": {"pullRequests": {"nodes": nodes}},
            "r1": {"pullRequests": {"nodes": []}},
        }
        self.m._refresh_untracked()
        u = self.m.items()["untracked"]
        self.assertEqual(u["state"], "ok")
        self.assertEqual([r["key"] for r in u["rows"]], ["PRJ-103"])
        self.assertEqual(len(u["rows"][0]["prs"]), 3)

    def test_create_tracker_then_key_stops_listing(self):
        nodes = [self._pr(n, f"PRJ-103-{n}", "t") for n in (1, 2, 3)]
        self.m._gh = lambda q: {
            "r0": {"pullRequests": {"nodes": nodes}},
            "r1": {"pullRequests": {"nodes": []}},
        }
        self.m._refresh_untracked()
        dry = self.m.create_tracker("PRJ-103", "new-build", "New build", what_if=True)
        self.assertFalse((self.root / "projects/new-build").exists())
        self.assertIn("tickets: PRJ-103", dry["text"])
        res = self.m.create_tracker("PRJ-103", "new-build", "New build")
        self.assertTrue(res["created"])
        self.assertEqual(self.m.items()["untracked"]["rows"], [])
        with self.assertRaises(self.m.Conflict):
            self.m.create_tracker("PRJ-103", "new-build", "Again")
        with self.assertRaises(ValueError):
            self.m.create_tracker("PRJ-103", "../escape", "x")

    def test_closed_ticket_with_only_merged_prs_is_not_listed(self):
        nodes = [self._pr(n, f"PRJ-103-{n}", "t") for n in (1, 2, 3)]
        self.m._gh = lambda q: {
            "r0": {"pullRequests": {"nodes": nodes}},
            "r1": {"pullRequests": {"nodes": []}},
        }
        self.m._refresh_untracked()
        self.m._jira.update(refs={"PRJ-103": {"state": "Closed", "done": True}})
        self.assertEqual(self.m.items()["untracked"]["rows"], [])
        nodes[0]["state"] = "OPEN"
        self.m._refresh_untracked()
        self.assertEqual([r["key"] for r in self.m.items()["untracked"]["rows"]], ["PRJ-103"])

    def test_dismissed_key_stops_listing(self):
        nodes = [self._pr(n, f"PRJ-103-{n}", "t") for n in (1, 2, 3)]
        self.m._gh = lambda q: {
            "r0": {"pullRequests": {"nodes": nodes}},
            "r1": {"pullRequests": {"nodes": []}},
        }
        self.m._refresh_untracked()
        self.assertEqual(len(self.m.items()["untracked"]["rows"]), 1)
        self.m.dismiss_untracked("PRJ-103")
        self.assertEqual(self.m.items()["untracked"]["rows"], [])

    def test_nothing_configured_is_the_null_default(self):
        os.environ["PLANS_CONFIG"] = str(Path(self.tmp.name) / "absent.json")
        os.environ["OPSCENTER_TRACKER_PARAMS"] = str(Path(self.tmp.name) / "absent-params.json")
        try:
            self.assertEqual(
                (self.m._browse(), self.m._default_repo(), self.m._untracked_repos()), ("", "", ())
            )
            self.assertEqual(self.m._tickets("ABC-12 and xy-5 and QRS-777"), ["ABC-12", "QRS-777"])
            self.assertEqual(self.m.items()["projects"][0]["tracker"]["repos"], [])
            self.m._refresh_untracked()
        finally:
            os.environ.pop("OPSCENTER_TRACKER_PARAMS", None)

    def test_a_configured_project_limits_the_keys_and_a_bad_key_is_refused(self):
        self.assertEqual(self.m._tickets("PRJ-12 and ABC-34"), ["PRJ-12"])
        with self.assertRaises(ValueError):
            self.m.create_tracker("ABC-34", "x", "x")
        with self.assertRaises(ValueError):
            self.m.dismiss_untracked("nonsense")

    def test_a_link_file_is_a_library_entry_with_a_link_and_a_bad_one_is_left_out(self):
        lib = self.root / "library"
        lib.mkdir(exist_ok=True)
        (lib / "board-paper.link.json").write_text(
            json.dumps(
                {
                    "title": "Board paper",
                    "url": "https://docs.example.test/d/1",
                    "status": "Current",
                    "owner": "Sam",
                    "updated": "2026-11-01",
                }
            )
        )
        (lib / "no-title.link.json").write_text(
            json.dumps({"url": "https://docs.example.test/d/2"})
        )
        (lib / "bad-url.link.json").write_text(
            json.dumps({"title": "Bad", "url": "javascript:alert(1)"})
        )
        (lib / "broken.link.json").write_text("{nope")
        d = self.m.items()
        row = next(r for r in d["library"] if r["name"] == "board-paper.link.json")
        self.assertEqual(
            (row["title"], row["link"], row["status"], row["owner"], row["updated"]),
            ("Board paper", "https://docs.example.test/d/1", "current", "Sam", "2026-11-01"),
        )
        names = {r["name"] for r in d["library"]}
        self.assertTrue(
            names.isdisjoint({"no-title.link.json", "bad-url.link.json", "broken.link.json"})
        )

    def test_a_link_file_may_name_a_local_document_inside_the_document_roots(self):
        docs_root = self.root.parent / "docroot"
        docs_root.mkdir(exist_ok=True)
        (docs_root / "sbar.pdf").write_bytes(b"%PDF x")
        outside = self.root.parent / "elsewhere.pdf"
        outside.write_bytes(b"%PDF y")
        lib = self.root / "library"
        lib.mkdir(exist_ok=True)
        for name, body in (
            ("local.link.json", {"title": "Local", "path": "sbar.pdf"}),
            ("abs.link.json", {"title": "Absolute", "path": str(docs_root / "sbar.pdf")}),
            ("out.link.json", {"title": "Out", "path": str(outside)}),
            ("up.link.json", {"title": "Up", "path": "../elsewhere.pdf"}),
            ("gone.link.json", {"title": "Gone", "path": "none.pdf"}),
        ):
            (lib / name).write_text(json.dumps(body))
        os.environ["OPSCENTER_DOCUMENT_ROOTS"] = str(docs_root)
        try:
            names = {r["name"]: r for r in self.m.items()["library"]}
        finally:
            os.environ.pop("OPSCENTER_DOCUMENT_ROOTS", None)
        want = "/api/documents/file?root=0&path=sbar.pdf"
        self.assertEqual(names["local.link.json"]["link"], want)
        self.assertEqual(names["abs.link.json"]["link"], want)
        for left_out in ("out.link.json", "up.link.json", "gone.link.json"):
            self.assertNotIn(left_out, names)

    def test_a_path_link_is_left_out_when_no_document_root_is_set(self):
        lib = self.root / "library"
        lib.mkdir(exist_ok=True)
        (lib / "nodocs.link.json").write_text(json.dumps({"title": "T", "path": "sbar.pdf"}))
        os.environ.pop("OPSCENTER_DOCUMENT_ROOTS", None)
        self.assertNotIn("nodocs.link.json", {r["name"] for r in self.m.items()["library"]})

    def test_a_link_file_inside_a_project_is_not_listed(self):
        proj = self.root / "projects" / "alpha"
        proj.mkdir(parents=True, exist_ok=True)
        (proj / "x.link.json").write_text(
            json.dumps({"title": "X", "url": "https://docs.example.test/x"})
        )
        self.assertTrue(all(r["name"] != "x.link.json" for r in self.m.items()["library"]))

    # ---- review flags, wrap up, the reconcile state ----

    def _closed(self):
        with self.m._jira_lock:
            self.m._jira["refs"] = {
                "PRJ-101": {"state": "Closed", "done": True},
                "PRJ-102": {"state": "Closed", "done": True},
            }

    def _handed(self, count):
        self.gate = Path(self.tmp.name) / "gate.json"
        self.gate.write_text(
            json.dumps({"handed": {"synthetic": {"fp": "x", "at": 1.0, "count": count}}})
        )
        os.environ["PLANS_GATE_STATE"] = str(self.gate)
        self.addCleanup(os.environ.pop, "PLANS_GATE_STATE", None)

    def _written_ago(self, days):
        t = time.time() - days * 86400
        os.utime(self.root / "projects" / "synthetic" / "tracker.md", (t, t))

    def _review(self):
        return self.m.items()["projects"][0]["review"]

    def test_all_tickets_closed_on_an_active_tracker_is_flagged(self):
        self._closed()
        r = self._review()
        self.assertTrue(r["closed_out"])
        self.assertEqual(r["open_steps"], 2)

    def test_one_open_ticket_is_not_closed_out(self):
        with self.m._jira_lock:
            self.m._jira["refs"] = {
                "PRJ-101": {"state": "Closed", "done": True},
                "PRJ-102": {"state": "In Progress", "done": False},
            }
        self.assertFalse(self._review()["closed_out"])

    def test_tracker_not_written_for_a_week_is_quiet_and_a_fresh_one_is_not(self):
        self.assertEqual(self._review()["quiet_days"], 0)
        self._written_ago(9)
        self.assertEqual(self._review()["quiet_days"], 9)

    def test_with_no_reconcile_state_nothing_is_stuck_or_waiting(self):
        os.environ.pop("PLANS_GATE_STATE", None)
        self._closed()
        self._written_ago(30)
        r = self._review()
        self.assertIsNone(r["stuck"])
        self.assertIsNone(r["waiting"])
        self.assertEqual(self.m.stuck_slugs(), [])

    def test_a_missing_or_unreadable_state_file_is_the_null_state(self):
        os.environ["PLANS_GATE_STATE"] = str(Path(self.tmp.name) / "absent.json")
        self.addCleanup(os.environ.pop, "PLANS_GATE_STATE", None)
        self._closed()
        self.assertEqual(self.m._gate_handoffs(), {})
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text('{"handed": {"synthetic": "oops", "other": {"count": 2}}}')
        os.environ["PLANS_GATE_STATE"] = str(bad)
        self.assertEqual(self.m._gate_handoffs(), {"other": 2})
        self.assertIsNone(self._review()["stuck"])

    def test_flagged_and_handed_over_twice_and_stale_is_stuck(self):
        self._closed()
        self._handed(2)
        self._written_ago(3)
        r = self._review()
        self.assertEqual(r["stuck"]["handoffs"], 2)
        self.assertIn("Every ticket is Closed and 2 steps still open", r["stuck"]["reasons"][0])
        self.assertIsNone(r["waiting"])
        self.assertEqual(self.m.stuck_slugs(), ["synthetic"])

    def test_given_up_but_written_recently_is_waiting_not_stuck(self):
        self._closed()
        self._handed(2)
        self._written_ago(0)
        r = self._review()
        self.assertIsNone(r["stuck"])
        self.assertEqual(r["waiting"]["handoffs"], 2)
        self.assertEqual(r["waiting"]["open_steps"], 2)
        self.assertEqual(self.m.stuck_slugs(), [])

    def test_waiting_turns_stuck_once_the_tracker_is_two_days_old(self):
        self._closed()
        self._handed(2)
        self._written_ago(1)
        self.assertIsNone(self._review()["stuck"])
        self._written_ago(2.1)
        r = self._review()
        self.assertEqual(r["stuck"]["handoffs"], 2)
        self.assertIsNone(r["waiting"])

    def test_behind_makes_a_recent_tracker_stuck(self):
        self._closed()
        self._handed(2)
        self._written_ago(0)
        self.m._gh = self._fake_gh({})
        spec = [("synthetic", self._cut(), ("PRJ-101", "PRJ-102"), ("acme/infra",))]
        with self.m._jira_lock:
            self.m._jira["refs"]["PRJ-102"]["status_changed"] = "2099-01-01T10:00:00.000-0400"
        self.m._refresh_fresh(spec, tuple(spec))
        r = self._review()
        self.assertIsNotNone(r["stuck"])
        self.assertIsNone(r["waiting"])

    def test_handed_over_once_is_neither_stuck_nor_waiting(self):
        self._closed()
        self._handed(1)
        r = self._review()
        self.assertIsNone(r["stuck"])
        self.assertIsNone(r["waiting"])
        self.assertEqual(self.m.stuck_slugs(), [])

    def test_a_placeholder_tracker_counts_as_stale(self):
        self.write(
            "projects/synthetic/tracker.md",
            TRACKER.replace(
                "A synthetic project.", "Created from untracked work on PRJ-101. Reconcile."
            ),
        )
        self._handed(2)
        r = self._review()
        self.assertIn("Still a placeholder", r["stuck"]["reasons"])

    def test_follow_up_item_is_built_from_the_tracker_and_names_the_flags(self):
        self._closed()
        self._handed(2)
        self._written_ago(3)
        item = self.m.follow_up_item("synthetic")
        self.assertEqual(item["refs"], ["plan-synthetic"])
        self.assertEqual(item["title"], "Follow up: Synthetic build")
        for want in (
            "Tracker file:",
            "PRJ-101 (Closed)",
            "Stuck: handed over 2 times",
            "Open steps (2):",
            "Never archive or delete it",
        ):
            self.assertIn(want, item["summary"])

    def test_follow_up_item_for_an_unknown_slug_is_a_key_error(self):
        with self.assertRaises(KeyError):
            self.m.follow_up_item("nope")

    def test_follow_up_item_for_a_project_with_no_tracker_asks_for_the_first_one(self):
        self.write(
            "projects/bare/notes.md",
            "---\ntitle: Bare\ntype: record\nstatus: current\nupdated: 2026-10-20\n---\nbody\n",
        )
        item = self.m.follow_up_item("bare")
        self.assertIn("no tracker file yet", item["summary"])

    def test_only_docs_and_close_steps_left_is_wrap_up(self):
        self.write(
            "projects/wrap/tracker.md",
            "---\ntitle: Wrap\ntype: tracker\nstatus: active\nupdated: 2026-10-20\n---\n## Next steps\n"
            "- [x] merge\n- [ ] Update the runbook pages\n- [ ] Close PRJ-6257\n",
        )
        by = {p["slug"]: p for p in self.m.items()["projects"]}
        self.assertTrue(by["wrap"]["review"]["wrap_up"])
        self.assertEqual(len(by["wrap"]["tracker"]["wrap_steps"]), 2)

    def test_one_real_build_step_keeps_it_out_of_wrap_up(self):
        self.write(
            "projects/mixed/tracker.md",
            "---\ntitle: Mixed\ntype: tracker\nstatus: active\nupdated: 2026-10-20\n---\n## Next steps\n"
            "- [ ] Fix the failing assignment\n- [ ] Update the docs\n",
        )
        by = {p["slug"]: p for p in self.m.items()["projects"]}
        self.assertFalse(by["mixed"]["review"]["wrap_up"])
        self.assertEqual(by["mixed"]["tracker"]["wrap_steps"], [])

    def test_a_close_step_for_another_project_key_is_not_a_wrap_step(self):
        self.write(
            "projects/other/tracker.md",
            "---\ntitle: Other\ntype: tracker\nstatus: active\nupdated: 2026-10-20\n---\n## Next steps\n"
            "- [ ] Close ZZZ-12\n",
        )
        by = {p["slug"]: p for p in self.m.items()["projects"]}
        self.assertFalse(by["other"]["review"]["wrap_up"])

    def test_a_done_or_archived_tracker_has_no_review(self):
        self.write(
            "projects/whole/tracker.md",
            "---\ntitle: Whole\ntype: tracker\nstatus: done\nupdated: 2026-10-20\n---\n## Next steps\n- [x] a\n",
        )
        by = {p["slug"]: p for p in self.m.items()["projects"]}
        self.assertNotIn("review", by["whole"])


class PlansStateDir(unittest.TestCase):
    """With only the state directory set (issue 326 item 11), the plans folder is <state>/plans, not ~/.opscenter/state/plans."""

    def test_plans_follow_the_state_directory_and_plans_dir_still_wins(self):
        import subprocess
        import tempfile

        here = str(Path(__file__).resolve().parent)
        code = f"import sys; sys.path.insert(0, {here!r}); import plans; print(plans.PLANS)"
        with tempfile.TemporaryDirectory() as d:
            env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("PLANS_DIR", "OPSCENTER_ROOT", "OPSCENTER_STATE_DIR")
            }
            out = subprocess.run(
                [sys.executable, "-c", code],
                env={**env, "OPSCENTER_STATE_DIR": d},
                capture_output=True,
                text=True,
            )
            self.assertEqual(out.stdout.strip(), str(Path(d) / "plans"), out.stderr)
            out = subprocess.run(
                [sys.executable, "-c", code],
                env={**env, "OPSCENTER_STATE_DIR": d, "PLANS_DIR": d + "/other"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(out.stdout.strip(), d + "/other", out.stderr)


class PlansStuck(unittest.TestCase):
    def test_only_an_open_plan_untouched_past_the_limit_is_stuck(self):
        import importlib

        import plans

        importlib.reload(plans)
        day = 86400
        now = 1_800_000_000.0
        ns = lambda age_days: str(int((now - age_days * day) * 1e9))  # noqa: E731
        projects = [
            {"status": "active", "version": ns(30)},
            {"status": "active", "version": ns(2)},
            {"status": "done", "version": ns(90)},
        ]
        library = [
            {"status": "in-progress", "version": ns(20)},
            {"status": "parked", "version": ns(200)},
            {"status": "proposed", "version": ns(200)},
        ]
        n = plans._mark_stuck(projects, library, now=now)
        self.assertEqual([p["stuck"] for p in projects], [True, False, False])
        self.assertEqual([r["stuck"] for r in library], [True, False, False])
        self.assertEqual(n, 2)

    def test_the_limit_is_a_parameter_with_a_default_of_two_weeks(self):
        import plans

        os.environ.pop("OPSCENTER_PLAN_STUCK_DAYS", None)
        self.assertEqual(plans.stuck_days(), 14)
        os.environ["OPSCENTER_PLAN_STUCK_DAYS"] = "3"
        self.assertEqual(plans.stuck_days(), 3)
        os.environ["OPSCENTER_PLAN_STUCK_DAYS"] = "x"
        self.assertEqual(plans.stuck_days(), 14)
        os.environ.pop("OPSCENTER_PLAN_STUCK_DAYS", None)


if __name__ == "__main__":
    unittest.main()
