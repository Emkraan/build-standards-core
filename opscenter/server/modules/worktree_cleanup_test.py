"""Tests for worktree_cleanup. Real git repos and worktrees in a temp folder, a fake gh, no network.

Date: 2026-12-11
Run: python3 -m unittest worktree_cleanup_test
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import paths as core_paths  # noqa: E402
import worktree_cleanup as wc  # noqa: E402

NO_PR = wc.NO_PR

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}


def git(path, *args):
    r = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
    )
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name).resolve()
        self.repo = t / "main"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "remote", "add", "origin", "https://github.com/test/repo.git")
        (self.repo / "a.txt").write_text("one\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "first")
        # origin/main must exist for the fallback backup range.
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.t = t
        self.prs = t / "prs.json"
        self.prs.write_text("[]")
        gh = t / "gh"
        gh.write_text(f'#!/usr/bin/env bash\ncat "{self.prs}"\n')
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.saved = (
            wc.GH,
            getattr(wc, "REPO", None),
            wc.REPOS,
            getattr(wc, "OUT", None),
            wc.BACKUP_DIR,
            wc.process_cwds,
            wc.PROTECTED,
            core_paths.dashboard_dir,
        )
        wc.GH, wc.REPO = str(gh), self.repo
        wc.REPOS = [{"name": "alpha", "path": self.repo, "slug": "test/repo", "min_prs": 0}]
        wc.PROTECTED = [t / "automation"]
        wc.OUT, wc.BACKUP_DIR = t / "worktree-cleanup.json", t / "backups"
        core_paths.dashboard_dir = lambda: t
        self.cwds: list[str] = ["/"]  # one process elsewhere: an empty table is refused
        wc.process_cwds = lambda: self.cwds

    def tearDown(self):
        (
            wc.GH,
            wc.REPO,
            wc.REPOS,
            wc.OUT,
            wc.BACKUP_DIR,
            wc.process_cwds,
            wc.PROTECTED,
            core_paths.dashboard_dir,
        ) = self.saved
        self.tmp.cleanup()

    def cli(self, *extra):
        cfg = {
            "repos": [
                {
                    "key": r["name"],
                    "path": str(r["path"]),
                    "slug": r["slug"],
                    "min_prs": r["min_prs"],
                }
                for r in wc.REPOS
            ],
            "protected_paths": [str(x) for x in wc.PROTECTED],
            "backup_dir": str(wc.BACKUP_DIR),
            "gh_bin": wc.GH,
        }
        f = self.t / "wt-config.json"
        f.write_text(json.dumps(cfg))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wc.main(["--config", str(f), "scan", *extra])
        return rc, buf.getvalue().strip().splitlines()

    def worktree(self, name, branch):
        path = self.t / name
        git(self.repo, "worktree", "add", "-q", "-b", branch, str(path))
        (path / f"{name}.txt").write_text(name + "\n")
        git(path, "add", f"{name}.txt")
        git(path, "commit", "-q", "-m", name)
        return path

    def set_prs(self, *prs):
        self.prs.write_text(json.dumps(list(prs)))

    def pr(self, number, state, branch, oid):
        return {"number": number, "state": state, "headRefName": branch, "headRefOid": oid}

    def row(self, state, name):
        rows = {r["name"]: r for r in wc.build_state(self.repo)[state]}
        self.assertIn(name, rows, f"{name} is not in {state}")
        return rows[name]


class ClassifyTests(Base):
    def test_clean_merged_matching_tip_is_removable(self):
        p = self.worktree("w1", "feat/one")
        self.set_prs(self.pr(10, "MERGED", "feat/one", git(p, "rev-parse", "HEAD")))
        r = self.row("remove", "w1")
        self.assertIn("PR #10 merged", r["reasons"][0])

    def test_main_checkout_is_never_listed(self):
        state = wc.build_state(self.repo)
        self.assertEqual(state["total"], 0)

    def test_open_pr_is_kept(self):
        p = self.worktree("w2", "feat/two")
        self.set_prs(
            self.pr(11, "MERGED", "feat/two", git(p, "rev-parse", "HEAD")),
            self.pr(12, "OPEN", "feat/two", "x" * 40),
        )
        r = self.row("keep", "w2")
        self.assertIn("PR #12 is open", r["reasons"])

    def test_no_pr_is_kept(self):
        self.worktree("w3", "feat/three")
        self.assertIn("no PR", self.row("keep", "w3")["reasons"][0])

    def test_closed_unmerged_is_kept(self):
        p = self.worktree("w4", "feat/four")
        self.set_prs(self.pr(13, "CLOSED", "feat/four", git(p, "rev-parse", "HEAD")))
        self.assertIn("closed without merging", self.row("keep", "w4")["reasons"][0])

    def test_process_in_it_is_kept_even_from_a_subfolder(self):
        p = self.worktree("w5", "feat/five")
        self.set_prs(self.pr(14, "MERGED", "feat/five", git(p, "rev-parse", "HEAD")))
        self.cwds = [str(p / "sub")]
        self.assertIn("process", self.row("keep", "w5")["reasons"][0])

    def test_merged_but_dirty_needs_review(self):
        p = self.worktree("w6", "feat/six")
        self.set_prs(self.pr(15, "MERGED", "feat/six", git(p, "rev-parse", "HEAD")))
        (p / "wip.txt").write_text("unsaved\n")
        r = self.row("review", "w6")
        self.assertEqual(r["dirty_files"], 1)
        self.assertIn("1 uncommitted file", r["reasons"][0])

    def test_merged_but_extra_commit_needs_review(self):
        p = self.worktree("w7", "feat/seven")
        merged = git(p, "rev-parse", "HEAD")
        (p / "more.txt").write_text("more\n")
        git(p, "add", "more.txt")
        git(p, "commit", "-q", "-m", "after merge")
        self.set_prs(self.pr(16, "MERGED", "feat/seven", merged))
        r = self.row("review", "w7")
        self.assertEqual(r["ahead"], 1)
        self.assertIn("1 commit beyond merged PR #16", r["reasons"][0])

    def test_newest_pr_decides_when_branch_was_reused(self):
        p = self.worktree("w8", "feat/eight")
        head = git(p, "rev-parse", "HEAD")
        self.set_prs(
            self.pr(20, "MERGED", "feat/eight", "o" * 40), self.pr(21, "MERGED", "feat/eight", head)
        )
        self.row("remove", "w8")


class RemoveTests(Base):
    def merged(self, name, branch, number):
        p = self.worktree(name, branch)
        return p, self.pr(number, "MERGED", branch, git(p, "rev-parse", "HEAD"))

    def test_safe_removal_deletes_folder_and_local_branch(self):
        p, pr = self.merged("r1", "feat/r1", 30)
        self.set_prs(pr)
        res = wc.remove([str(p)], repo=self.repo, out=wc.OUT)
        self.assertTrue(res["results"][0]["ok"])
        self.assertFalse(p.exists())
        self.assertNotIn("feat/r1", git(self.repo, "branch", "--list", "feat/r1"))
        self.assertEqual(res["state"]["total"], 0)
        self.assertEqual(json.loads(wc.OUT.read_text())["total"], 0)

    def test_review_row_refused_without_backup(self):
        p, pr = self.merged("r2", "feat/r2", 31)
        self.set_prs(pr)
        (p / "wip.txt").write_text("x\n")
        res = wc.remove([str(p)], backup=False, repo=self.repo, out=wc.OUT)
        self.assertFalse(res["results"][0]["ok"])
        self.assertTrue(p.exists())

    def test_review_row_with_backup_saves_patch_untracked_and_commits(self):
        p, pr = self.merged("r3", "feat/r3", 32)
        (p / "more.txt").write_text("more\n")
        git(p, "add", "more.txt")
        git(p, "commit", "-q", "-m", "after merge")
        (p / "r3.txt").write_text("edited\n")
        (p / "scratch.txt").write_text("untracked\n")
        self.set_prs(pr)
        wc.scan(self.repo, wc.OUT)
        res = wc.remove(
            [str(p)],
            backup=True,
            repo=self.repo,
            out=wc.OUT,
            confirm={str(p): {"dirty_files": 2, "ahead": 1}},
        )
        item = res["results"][0]
        self.assertTrue(item["ok"], item)
        self.assertFalse(p.exists())
        b = Path(item["backup"])
        self.assertIn("edited", (b / "uncommitted.patch").read_text())
        self.assertTrue((b / "untracked.tgz").exists())
        self.assertEqual(len(list((b / "commits").glob("*.patch"))), 1)
        self.assertIn("feat/r3", (b / "MANIFEST.txt").read_text())

    def test_keep_row_and_unknown_path_are_refused(self):
        p = self.worktree("r4", "feat/r4")
        self.set_prs(self.pr(33, "OPEN", "feat/r4", "x" * 40))
        res = wc.remove(
            [str(p), str(self.t / "elsewhere")], backup=True, repo=self.repo, out=wc.OUT
        )
        self.assertEqual([r["ok"] for r in res["results"]], [False, False])
        self.assertTrue(p.exists())

    def test_main_checkout_cannot_be_removed(self):
        res = wc.remove([str(self.repo)], backup=True, repo=self.repo, out=wc.OUT)
        self.assertFalse(res["results"][0]["ok"])
        self.assertTrue(self.repo.exists())

    def test_row_that_turned_dirty_after_the_scan_is_not_removed_without_backup(self):
        p, pr = self.merged("r5", "feat/r5", 34)
        self.set_prs(pr)
        wc.scan(self.repo, wc.OUT)
        (p / "late.txt").write_text("started working again\n")
        res = wc.remove([str(p)], backup=False, repo=self.repo, out=wc.OUT)
        self.assertFalse(res["results"][0]["ok"])
        self.assertTrue(p.exists())

    def test_bad_paths_argument(self):
        for bad in ([], "x", [1]):
            with self.assertRaises(wc.CleanupError):
                wc.remove(bad, repo=self.repo, out=wc.OUT)  # type: ignore[arg-type]


class RepoAllowlistTests(Base):
    def test_only_the_listed_repos_resolve(self):
        wc.REPOS += [
            {"name": "beta", "path": Path("/o"), "slug": "test/beta", "min_prs": 0},
            {"name": "ares", "path": Path("/a"), "slug": "test/ares", "min_prs": 0},
        ]
        self.assertEqual(
            wc.target("alpha", Path("/d")), (self.repo, Path("/d/worktree-cleanup.json"))
        )
        self.assertEqual(
            wc.target("beta", Path("/d")), (Path("/o"), Path("/d/worktree-cleanup-beta.json"))
        )
        self.assertEqual(
            wc.target("ares", Path("/d")), (Path("/a"), Path("/d/worktree-cleanup-ares.json"))
        )

    def test_an_unknown_repo_or_a_path_is_rejected(self):
        for bad in (
            "",
            "Beta",
            "beta ",
            "../beta",
            "/Users/x/repos/beta",
            "~/repos/beta",
            None,
            7,
            ["beta"],
            {},
        ):
            with self.assertRaises(wc.CleanupError, msg=repr(bad)) as cm:
                wc.target(bad)
            self.assertEqual(cm.exception.status, 400)

    def test_a_directory_that_is_not_a_worktree_of_the_repo_is_refused(self):
        other = self.t / "not-a-worktree"
        other.mkdir()
        (other / "keep.txt").write_text("mine\n")
        res = wc.remove(
            [str(other), "relative/path", str(self.t)], backup=True, repo=self.repo, out=wc.OUT
        )
        self.assertEqual([r["ok"] for r in res["results"]], [False, False, False])
        self.assertTrue((other / "keep.txt").exists())


class BetaRepoTests(Base):
    """The second repo has its own checkout, state file and lock, and the same rules."""

    def setUp(self):
        super().setUp()
        self.oly = self.t / "beta"
        self.oly.mkdir()
        git(self.oly, "init", "-q", "-b", "main")
        git(self.oly, "remote", "add", "origin", "https://github.com/test/beta.git")
        (self.oly / "a.txt").write_text("one\n")
        git(self.oly, "add", "a.txt")
        git(self.oly, "commit", "-q", "-m", "first")
        git(self.oly, "update-ref", "refs/remotes/origin/main", "HEAD")
        wc.REPOS.append({"name": "beta", "path": self.oly, "slug": "test/beta", "min_prs": 0})
        self.out = self.t / "worktree-cleanup-beta.json"

    def owt(self, name, branch):
        path = self.t / name
        git(self.oly, "worktree", "add", "-q", "-b", branch, str(path))
        (path / f"{name}.txt").write_text(name + "\n")
        git(path, "add", f"{name}.txt")
        git(path, "commit", "-q", "-m", name)
        return path

    def test_scan_and_removal_use_the_beta_checkout_and_state_file(self):
        p = self.owt("o1", "feat/o1")
        self.set_prs(self.pr(60, "MERGED", "feat/o1", git(p, "rev-parse", "HEAD")))
        repo, out = wc.target("beta", self.t)
        state = wc.scan(repo, out)
        self.assertEqual(state["slug"], "test/beta")
        self.assertEqual([r["name"] for r in state["remove"]], ["o1"])
        self.assertTrue(self.out.exists())
        self.assertFalse(wc.OUT.exists(), "the alpha state file is not touched")
        res = wc.remove([str(p)], repo=repo, out=out)
        self.assertTrue(res["results"][0]["ok"], res)
        self.assertFalse(p.exists())
        self.assertEqual(json.loads(self.out.read_text())["total"], 0)

    def test_a_alpha_path_is_not_removable_through_the_beta_repo(self):
        mine = self.worktree("m1", "feat/m1")
        self.set_prs(self.pr(61, "MERGED", "feat/m1", git(mine, "rev-parse", "HEAD")))
        res = wc.remove([str(mine)], repo=self.oly, out=self.out)
        self.assertFalse(res["results"][0]["ok"])
        self.assertTrue(mine.exists())

    def test_a_scan_of_one_repo_does_not_block_the_other(self):
        held = wc._lock(block=False, repo=self.oly)
        assert held is not None
        try:
            wc.scan(self.repo, wc.OUT)
            with self.assertRaises(wc.CleanupError) as cm:
                wc.scan(self.oly, self.out)
            self.assertEqual(cm.exception.status, 409)
        finally:
            held.close()


class ConfirmedRemovalTests(Base):
    """A row with work in it is removed only on a live re-scan, a backup and a confirmation of its counts."""

    def review(self, name="v1", branch="feat/v1", number=70):
        p = self.worktree(name, branch)
        head = git(p, "rev-parse", "HEAD")
        (p / "more.txt").write_text("more\n")
        git(p, "add", "more.txt")
        git(p, "commit", "-q", "-m", "after merge one")
        (p / "wip.txt").write_text("unsaved\n")
        (p / f"{name}.txt").write_text("edited\n")
        self.set_prs(self.pr(number, "MERGED", branch, head))
        wc.scan(self.repo, wc.OUT)
        return p

    def go(self, p, backup=True, confirm=None):
        return wc.remove([str(p)], backup=backup, repo=self.repo, out=wc.OUT, confirm=confirm)[
            "results"
        ][0]

    def test_the_row_carries_the_file_names_and_commit_subjects(self):
        p = self.review()
        r = self.row("review", "v1")
        self.assertEqual((r["dirty_files"], r["ahead"]), (2, 1))
        self.assertEqual(sorted(r["dirty_names"]), ["?? wip.txt", "M v1.txt"])
        self.assertEqual(len(r["commit_subjects"]), 1)
        self.assertTrue(r["commit_subjects"][0].endswith("after merge one"))
        self.assertTrue(p.exists())

    def test_a_dirty_row_is_refused_without_a_confirmation_and_names_what_is_lost(self):
        p = self.review()
        res = self.go(p)
        self.assertFalse(res["ok"])
        self.assertIn("2 uncommitted files and 1 commit", res["message"])
        self.assertEqual(res["live"]["dirty_files"], 2)
        self.assertTrue((p / "wip.txt").exists())
        self.assertEqual(wc.read_state(wc.OUT)["total"], 1)

    def test_a_confirmation_of_other_counts_is_refused(self):
        p = self.review()
        for bad in (
            {},
            {str(p): {}},
            {str(p): {"dirty_files": 2}},
            {str(p): {"dirty_files": 1, "ahead": 1}},
            {str(p): {"dirty_files": 2, "ahead": 0}},
            {str(p): {"dirty_files": "2", "ahead": "1"}},
            {str(p): {"dirty_files": True, "ahead": True}},
            {str(self.t / "other"): {"dirty_files": 2, "ahead": 1}},
        ):
            self.assertFalse(self.go(p, confirm=bad)["ok"], bad)
        self.assertTrue((p / "wip.txt").exists())

    def test_a_confirmed_row_is_backed_up_then_removed_and_the_state_file_drops_it(self):
        p = self.review()
        tip = git(p, "rev-parse", "HEAD")
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertTrue(res["ok"], res)
        self.assertFalse(p.exists())
        b = Path(res["backup"])
        self.assertIn("edited", (b / "uncommitted.patch").read_text())
        self.assertTrue((b / "untracked.tgz").exists())
        self.assertEqual(len(list((b / "commits").glob("*.patch"))), 1)
        self.assertIn("tip: " + tip, (b / "MANIFEST.txt").read_text())
        st = json.loads(wc.OUT.read_text())
        self.assertEqual((st["total"], st["review"]), (0, []))
        self.assertEqual(st["review_mb"], 0)

    def test_the_backup_keeps_a_binary_change(self):
        p = self.review()
        (p / "v1.txt").write_bytes(b"\x00\x01\xff\x00bin\n")
        wc.scan(self.repo, wc.OUT)
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertTrue(res["ok"], res)
        patch = (Path(res["backup"]) / "uncommitted.patch").read_text()
        self.assertIn("GIT binary patch", patch)

    def test_a_process_in_the_folder_refuses_even_with_a_matching_confirmation(self):
        p = self.review()
        self.cwds = [str(p / "sub")]
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("process is running in it", res["message"])
        self.assertTrue((p / "wip.txt").exists())
        self.assertTrue(git(self.repo, "branch", "--list", "feat/v1"))

    def test_a_process_that_starts_after_the_checks_still_stops_the_forced_removal(self):
        p = self.review()
        calls = {"n": 0}

        def late():
            calls["n"] += 1
            return [str(p)] if calls["n"] > 1 else ["/"]

        wc.process_cwds = (
            late  # the first read shows a process elsewhere, a later one shows it in the folder
        )
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("process is running in it", res["message"])
        self.assertTrue(p.exists())

    def test_a_live_scan_that_disagrees_with_the_state_file_refuses_and_refreshes_the_row(self):
        p = self.review()
        (p / "third.txt").write_text("started working again\n")  # the state file still says 2 files
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("changed since the scan", res["message"])
        self.assertIn("dirty_files", res["message"])
        self.assertEqual(res["live"]["dirty_files"], 3)
        self.assertTrue((p / "third.txt").exists())
        self.assertEqual(wc.read_state(wc.OUT)["review"][0]["dirty_files"], 3)
        # Looking again at the fresh counts is what lets it through.
        again = self.go(p, confirm={str(p): {"dirty_files": 3, "ahead": 1}})
        self.assertTrue(again["ok"], again)

    def test_a_new_commit_after_the_scan_disagrees_too(self):
        p = self.review()
        (p / "late.txt").write_text("x\n")
        git(p, "add", "late.txt")
        git(p, "commit", "-q", "-m", "late")
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("changed since the scan", res["message"])
        self.assertTrue(p.exists())

    def test_a_row_that_became_clean_since_the_scan_is_refused_not_trusted(self):
        p = self.review()
        (p / "wip.txt").unlink()
        git(p, "checkout", "--", "v1.txt")
        self.assertEqual(wc._dirty(str(p)), [])
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("changed since the scan", res["message"])

    def test_a_review_row_missing_from_the_state_file_needs_a_scan_first(self):
        p = self.review()
        wc.OUT.unlink()
        res = self.go(p, confirm={str(p): {"dirty_files": 2, "ahead": 1}})
        self.assertFalse(res["ok"])
        self.assertIn("scan again", res["message"])
        self.assertTrue(p.exists())

    def test_only_one_row_with_work_in_it_goes_per_request(self):
        a, b = self.review("v1", "feat/v1", 70), self.review("v2", "feat/v2", 71)
        wc.scan(self.repo, wc.OUT)
        conf = {str(a): {"dirty_files": 2, "ahead": 1}, str(b): {"dirty_files": 2, "ahead": 1}}
        res = wc.remove([str(a), str(b)], backup=True, repo=self.repo, out=wc.OUT, confirm=conf)[
            "results"
        ]
        self.assertEqual(sorted(r["ok"] for r in res), [False, True])
        self.assertEqual(sum(p.exists() for p in (a, b)), 1)

    def test_a_safe_row_needs_no_confirmation_and_is_never_forced(self):
        p = self.worktree("v9", "feat/v9")
        self.set_prs(self.pr(79, "MERGED", "feat/v9", git(p, "rev-parse", "HEAD")))
        wc.scan(self.repo, wc.OUT)
        (p / "late.txt").write_text(
            "x\n"
        )  # dirty after the scan: a clean-row removal must not force it
        res = self.go(p, backup=False)
        self.assertFalse(res["ok"])
        self.assertTrue((p / "late.txt").exists())


class ScanTests(Base):
    def test_scan_writes_state_and_cron_lists_only_new_removals(self):
        p = self.worktree("s1", "feat/s1")
        self.set_prs(self.pr(40, "MERGED", "feat/s1", git(p, "rev-parse", "HEAD")))
        before = wc.read_state(wc.OUT)
        self.assertIsNone(before["checked_utc"])
        after = wc.scan(self.repo, wc.OUT)
        self.assertEqual(len(wc._cron_lines(before, after)), 1)
        self.assertEqual(wc._cron_lines(after, wc.scan(self.repo, wc.OUT)), [])

    def test_scan_refuses_while_another_run_holds_the_lock(self):
        held = wc._lock(block=False)
        assert held is not None
        try:
            with self.assertRaises(wc.CleanupError) as cm:
                wc.scan(self.repo, wc.OUT)
            self.assertEqual(cm.exception.status, 409)
        finally:
            held.close()

    def test_gh_failure_surfaces_and_writes_nothing(self):
        Path(wc.GH).write_text("#!/usr/bin/env bash\necho nope >&2\nexit 1\n")
        with self.assertRaises(OSError):
            wc.scan(self.repo, wc.OUT)
        self.assertFalse(wc.OUT.exists())


class AutoRemoveTests(Base):
    def merged_pr(self, number, branch, oid, hours_ago):
        when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)
        return {
            **self.pr(number, "MERGED", branch, oid),
            "mergedAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def run_cli(self):
        return self.cli("--auto-remove")

    def test_old_merge_is_removed_and_a_fresh_one_waits(self):
        old = self.worktree("a1", "feat/a1")
        new = self.worktree("a2", "feat/a2")
        self.set_prs(
            self.merged_pr(50, "feat/a1", git(old, "rev-parse", "HEAD"), 3),
            self.merged_pr(51, "feat/a2", git(new, "rev-parse", "HEAD"), 0.2),
        )
        rc, lines = self.run_cli()
        self.assertEqual(rc, 0)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("Auto-removed worktree: a1"), lines)
        self.assertEqual([r["name"] for r in json.loads(wc.OUT.read_text())["remove"]], ["a2"])

    def test_review_and_keep_rows_are_never_auto_removed(self):
        dirty = self.worktree("b1", "feat/b1")
        (dirty / "wip.txt").write_text("unsaved\n")
        openpr = self.worktree("b2", "feat/b2")
        self.set_prs(
            self.merged_pr(52, "feat/b1", git(dirty, "rev-parse", "HEAD"), 48),
            self.pr(53, "OPEN", "feat/b2", "x" * 40),
        )
        rc, lines = self.run_cli()
        self.assertEqual((rc, lines), (0, []))
        self.assertTrue(dirty.exists() and (dirty / "wip.txt").exists())
        self.assertTrue(openpr.exists())

    def test_a_process_in_the_folder_blocks_it(self):
        p = self.worktree("c1", "feat/c1")
        self.set_prs(self.merged_pr(54, "feat/c1", git(p, "rev-parse", "HEAD"), 48))
        self.cwds = [str(p)]
        rc, lines = self.run_cli()
        self.assertEqual((rc, lines), (0, []))
        self.assertTrue(p.exists())

    def test_row_without_a_merge_time_is_left_for_a_click(self):
        p = self.worktree("d1", "feat/d1")
        self.set_prs(self.pr(55, "MERGED", "feat/d1", git(p, "rev-parse", "HEAD")))
        rc, lines = self.run_cli()
        self.assertEqual((rc, lines), (0, []))
        self.assertTrue(p.exists())

    def test_row_that_turned_dirty_between_scan_and_removal_survives(self):
        p = self.worktree("e1", "feat/e1")
        self.set_prs(self.merged_pr(56, "feat/e1", git(p, "rev-parse", "HEAD"), 48))
        state = wc.scan(self.repo, wc.OUT)
        (p / "late.txt").write_text("started again\n")
        done = wc.auto_remove(state, self.repo, wc.OUT)
        self.assertFalse(done[0]["ok"])
        self.assertTrue(p.exists())

    def test_without_the_flag_nothing_is_removed(self):
        p = self.worktree("f1", "feat/f1")
        self.set_prs(self.merged_pr(57, "feat/f1", git(p, "rev-parse", "HEAD"), 48))
        _, lines = self.cli()
        self.assertTrue(p.exists())
        self.assertIn("Removable worktree: f1", "\n".join(lines))


class PrReadTests(Base):
    """A PR read that may be short fails the scan. A merged branch must never look like it has no PR."""

    def test_a_read_that_hits_the_row_limit_fails_closed_and_writes_nothing(self):
        wc.PR_LIMIT = 3
        try:
            self.set_prs(*[self.pr(n, "MERGED", f"b{n}", "o" * 40) for n in range(1, 4)])
            with self.assertRaises(OSError) as cm:
                wc.scan(self.repo, wc.OUT)
            self.assertIn("limit", str(cm.exception))
            self.assertFalse(wc.OUT.exists())
            self.set_prs(*[self.pr(n, "MERGED", f"b{n}", "o" * 40) for n in range(1, 3)])
            self.assertEqual(wc.scan(self.repo, wc.OUT)["total"], 0)
        finally:
            wc.PR_LIMIT = 5000

    def test_a_read_under_the_repo_floor_fails_closed(self):
        wc.REPOS[0]["min_prs"] = 2
        self.set_prs(self.pr(1, "MERGED", "b1", "o" * 40))
        with self.assertRaises(OSError) as cm:
            wc.scan(self.repo, wc.OUT)
        self.assertIn("floor", str(cm.exception))
        self.assertFalse(wc.OUT.exists())

    def test_a_short_read_refuses_a_removal_too(self):
        p = self.worktree("sr1", "feat/sr1")
        self.set_prs(
            self.pr(2, "MERGED", "feat/sr1", git(p, "rev-parse", "HEAD")),
            self.pr(3, "OPEN", "x", "y"),
        )
        wc.scan(self.repo, wc.OUT)
        wc.REPOS[0]["min_prs"] = 5
        with self.assertRaises(OSError):
            wc.remove([str(p)], repo=self.repo, out=wc.OUT)
        self.assertTrue(p.exists())

    def test_an_unreadable_list_fails_closed(self):
        for body in ("not json", '{"a": 1}', '[{"number": 1}]'):
            Path(wc.GH).write_text(f"#!/usr/bin/env bash\necho '{body}'\n")
            with self.assertRaises(OSError, msg=body):
                wc.scan(self.repo, wc.OUT)
        self.assertFalse(wc.OUT.exists())

    def test_the_pr_read_is_for_the_slug_the_origin_remote_names(self):
        git(self.repo, "remote", "set-url", "origin", "https://github.com/someone-else/repo.git")
        with self.assertRaises(OSError) as cm:
            wc.scan(self.repo, wc.OUT)
        self.assertIn("expected test/repo", str(cm.exception))
        self.assertFalse(wc.OUT.exists())


def old_worktree(base, name, branch, days=40):
    """A worktree whose one commit, its files and its HEAD reflog are `days` old."""
    path = base.t / name
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00"
    )
    env = {**os.environ, **GIT_ENV, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when}

    def sh(*a, cwd=path):
        return subprocess.run(
            ["git", "-C", str(cwd), *a], capture_output=True, text=True, env=env, check=True
        )

    sh("worktree", "add", "-q", "-b", branch, str(path), cwd=base.repo)
    (path / f"{name}.txt").write_text(name + "\n")
    sh("add", f"{name}.txt")
    sh("commit", "-q", "-m", name)
    stamp = dt.datetime.now().timestamp() - days * 86400
    for f in list(path.iterdir()):
        if f.name != ".git":
            os.utime(f, (stamp, stamp))
    gd = Path(sh("rev-parse", "--absolute-git-dir").stdout.strip())
    os.utime(gd / "logs" / "HEAD", (stamp, stamp))
    return path


class IdleTests(Base):
    def idle(self, name):
        rows = {r["name"]: r for r in wc.build_state(self.repo)["idle"]}
        self.assertIn(name, rows, f"{name} is not idle")
        return rows[name]

    def kept(self, name):
        rows = {r["name"]: r for r in wc.build_state(self.repo)["keep"]}
        self.assertIn(name, rows, f"{name} is not kept")
        return rows[name]

    def test_a_clean_quiet_no_pr_worktree_is_idle_with_its_age(self):
        old_worktree(self, "i1", "feat/i1")
        r = self.idle("i1")
        self.assertGreater(r["idle_age_days"], 39)
        self.assertIn("no commit or file change for 40 days", r["reasons"][0])
        self.assertEqual((r["dirty_files"], r["repo"]), (0, "alpha"))
        self.assertEqual(wc.build_state(self.repo)["idle_days"], 14)

    def test_a_young_one_is_kept_and_the_threshold_is_a_parameter(self):
        old_worktree(self, "i2", "feat/i2", days=10)
        self.assertIn("no PR", self.kept("i2")["reasons"][0])
        self.assertEqual(wc.build_state(self.repo, idle_days=7)["idle"][0]["name"], "i2")

    def test_a_dirty_worktree_is_kept_and_says_why_it_is_not_idle(self):
        p = old_worktree(self, "i3", "feat/i3")
        (p / "wip.txt").write_text("x\n")
        self.assertIn("1 uncommitted file, so it is not idle", self.kept("i3")["reasons"])

    def test_a_file_changed_recently_keeps_it_active(self):
        p = old_worktree(self, "i4", "feat/i4")
        os.utime(p / "i4.txt", None)  # touched now, content unchanged so git still calls it clean
        self.kept("i4")

    def test_head_moving_recently_keeps_it_active(self):
        p = old_worktree(self, "i5", "feat/i5")
        git(p, "checkout", "-q", "-b", "feat/i5b")
        self.kept("i5")

    def test_a_process_a_lock_and_an_automation_owner_all_keep_it(self):
        a = old_worktree(self, "i6", "feat/i6")
        old_worktree(self, "i7", "feat/i7")
        git(self.repo, "worktree", "lock", str(self.t / "i7"))
        self.cwds = [str(a / "sub")]
        os.makedirs(self.t / "automation", exist_ok=True)
        owned = self.t / "automation" / "wt"
        git(self.repo, "worktree", "add", "-q", "--detach", str(owned))
        for p in owned.iterdir():
            if p.name != ".git":
                os.utime(p, (1, 1))
        r = {
            x["name"]: x
            for x in wc.build_state(
                self.repo, now=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=400)
            )["keep"]
        }
        self.assertIn("process", r["i6"]["reasons"][0])
        self.assertEqual(r["i7"]["reasons"], ["locked", NO_PR])
        self.assertEqual(r["wt"]["reasons"], ["an automation owns this worktree", NO_PR])

    def test_a_pr_or_a_merged_pr_is_never_idle(self):
        a = old_worktree(self, "i8", "feat/i8")
        b = old_worktree(self, "i9", "feat/i9")
        self.set_prs(
            self.pr(90, "OPEN", "feat/i8", "x" * 40),
            self.pr(91, "MERGED", "feat/i9", git(b, "rev-parse", "HEAD")),
        )
        st = wc.build_state(self.repo)
        self.assertEqual(st["idle"], [])
        self.assertEqual([r["name"] for r in st["remove"]], ["i9"])
        self.assertIn("PR #90 is open", self.kept("i8")["reasons"])
        self.assertTrue(a.exists())

    def test_unpushed_commits_are_counted_against_every_remote_branch(self):
        p = old_worktree(self, "i10", "feat/i10")
        self.assertEqual(self.idle("i10")["ahead"], 1)
        git(self.repo, "update-ref", "refs/remotes/origin/feat/i10", git(p, "rev-parse", "HEAD"))
        self.assertEqual(self.idle("i10")["ahead"], 0)

    def test_an_unreadable_unpushed_count_is_never_idle(self):
        old_worktree(self, "i11", "feat/i11")
        saved = wc._unpushed
        wc._unpushed = lambda path: None
        try:
            self.kept("i11")
        finally:
            wc._unpushed = saved

    def test_the_state_file_and_totals_carry_idle_rows_and_the_repo(self):
        old_worktree(self, "i12", "feat/i12")
        st = wc.scan(self.repo, wc.OUT)
        saved = json.loads(wc.OUT.read_text())
        self.assertEqual([r["name"] for r in saved["idle"]], ["i12"])
        self.assertEqual((saved["repo_key"], saved["idle"][0]["repo"]), ("alpha", "alpha"))
        self.assertEqual(saved["idle_mb"], st["idle_mb"])
        self.assertEqual(saved["total_mb"], sum(r["size_mb"] for k in wc.STATES for r in saved[k]))

    def test_an_old_state_file_without_idle_still_reads(self):
        wc.OUT.write_text(
            json.dumps({"checked_utc": "x", "total": 0, "remove": [], "review": [], "keep": []})
        )
        st = wc.read_state(wc.OUT)
        self.assertEqual((st["idle"], st["idle_mb"], st["total_mb"]), ([], 0, 0))


class IdleRemovalTests(Base):
    def go(self, p, backup=True, confirm=None):
        return wc.remove([str(p)], backup=backup, repo=self.repo, out=wc.OUT, confirm=confirm)[
            "results"
        ][0]

    def setUp(self):
        super().setUp()
        self.p = old_worktree(self, "q1", "feat/q1")
        (self.p / "extra.txt").write_text("more\n")
        git(self.p, "add", "extra.txt")
        git(self.p, "commit", "-q", "-m", "second")
        stamp = dt.datetime.now().timestamp() - 40 * 86400
        for f in self.p.iterdir():
            if f.name != ".git":
                os.utime(f, (stamp, stamp))
        os.utime(
            Path(git(self.p, "rev-parse", "--absolute-git-dir")) / "logs" / "HEAD", (stamp, stamp)
        )
        # The second commit is new, so age the scan instead of the commit date.
        self.later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=40)
        wc.scan(self.repo, wc.OUT, idle_days=0.0)

    def test_an_idle_row_is_never_removed_without_a_backup_and_a_confirmation(self):
        self.assertEqual(self.go(self.p, backup=False)["ok"], False)
        res = self.go(self.p, confirm={})
        self.assertIn("2 commits that no remote branch has", res["message"])
        self.assertTrue(self.p.exists())
        for bad in (
            {"dirty_files": 0},
            {"dirty_files": 0, "ahead": 1},
            {"dirty_files": 1, "ahead": 2},
        ):
            self.assertFalse(self.go(self.p, confirm={str(self.p): bad})["ok"], bad)
        self.assertTrue(self.p.exists())

    def test_a_confirmed_idle_row_is_backed_up_then_removed_without_force(self):
        calls = []
        real = wc._git

        def spy(path, *a, **k):
            calls.append(a)
            return real(path, *a, **k)

        wc._git = spy
        try:
            res = self.go(self.p, confirm={str(self.p): {"dirty_files": 0, "ahead": 2}})
        finally:
            wc._git = real
        self.assertTrue(res["ok"], res)
        self.assertFalse(self.p.exists())
        b = Path(res["backup"])
        self.assertEqual(len(list((b / "commits").glob("*.patch"))), 2)
        self.assertIn("state: idle", (b / "MANIFEST.txt").read_text())
        self.assertIn("feat/q1", (b / "MANIFEST.txt").read_text())
        removes = [a for a in calls if a[:2] == ("worktree", "remove")]
        self.assertEqual(len(removes), 1)
        self.assertNotIn("--force", removes[0])
        self.assertEqual(git(self.repo, "branch", "--list", "feat/q1"), "")
        st = json.loads(wc.OUT.read_text())
        self.assertEqual((st["idle"], st["total"]), ([], 0))

    def test_a_remote_branch_is_never_touched(self):
        git(
            self.repo, "update-ref", "refs/remotes/origin/feat/q1", git(self.p, "rev-parse", "HEAD")
        )
        wc.scan(self.repo, wc.OUT, idle_days=0.0)
        res = self.go(self.p, confirm={str(self.p): {"dirty_files": 0, "ahead": 0}})
        self.assertTrue(res["ok"], res)
        self.assertIn(
            "refs/remotes/origin/feat/q1", git(self.repo, "for-each-ref", "--format=%(refname)")
        )

    def test_a_row_that_got_work_after_the_scan_is_refused(self):
        (self.p / "late.txt").write_text("x\n")
        res = self.go(self.p, confirm={str(self.p): {"dirty_files": 0, "ahead": 2}})
        self.assertFalse(res["ok"])
        self.assertTrue(self.p.exists())

    def test_a_process_in_it_refuses_the_removal(self):
        self.cwds = [str(self.p)]
        res = self.go(self.p, confirm={str(self.p): {"dirty_files": 0, "ahead": 2}})
        self.assertFalse(res["ok"])
        self.assertIn("process", res["message"])
        self.assertTrue(self.p.exists())

    def test_the_idle_threshold_of_the_scan_is_the_one_the_recheck_uses(self):
        wc.scan(self.repo, wc.OUT, idle_days=0.0)
        self.assertEqual(wc.read_state(wc.OUT)["idle_days"], 0.0)
        res = self.go(self.p, confirm={str(self.p): {"dirty_files": 0, "ahead": 2}})
        self.assertTrue(res["ok"], res)

    def test_one_forced_or_idle_row_per_request(self):
        q = old_worktree(self, "q2", "feat/q2")
        wc.scan(self.repo, wc.OUT, idle_days=0.0)
        conf = {str(self.p): {"dirty_files": 0, "ahead": 2}, str(q): {"dirty_files": 0, "ahead": 1}}
        res = wc.remove(
            [str(self.p), str(q)], backup=True, repo=self.repo, out=wc.OUT, confirm=conf
        )["results"]
        self.assertEqual(sorted(r["ok"] for r in res), [False, True])

    def test_auto_remove_never_touches_an_idle_row(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.cli("--auto-remove", "--idle-days", "0")[0]
        self.assertEqual((rc, buf.getvalue().strip()), (0, ""))
        self.assertTrue(self.p.exists())


class SizeTests(Base):
    def du_calls(self, fn):
        calls = []
        real = wc._run

        def spy(args, *a, **k):
            if args[0] == "du":
                calls.append(args[-1])
            return real(args, *a, **k)

        wc._run = spy
        try:
            fn()
        finally:
            wc._run = real
        return calls

    def test_size_is_measured_once_and_cached_by_path_tip_and_mtime(self):
        p = self.worktree("z1", "feat/z1")
        (p / "big.bin").write_bytes(b"x" * 3 * 1024 * 1024)
        self.assertEqual(self.du_calls(lambda: wc.scan(self.repo, wc.OUT)), [str(p)])
        self.assertGreaterEqual(wc.read_state(wc.OUT)["keep"][0]["size_mb"], 3)
        self.assertEqual(self.du_calls(lambda: wc.scan(self.repo, wc.OUT)), [])
        git(p, "commit", "-q", "--allow-empty", "-m", "moved")  # a new tip is a new key
        self.assertEqual(self.du_calls(lambda: wc.scan(self.repo, wc.OUT)), [str(p)])

    def test_a_du_timeout_keeps_the_scan_alive_and_marks_the_size_unknown(self):
        self.worktree("z2", "feat/z2")
        real = wc._run

        def slow(args, *a, **k):
            if args[0] == "du":
                raise subprocess.TimeoutExpired(args, 1)
            return real(args, *a, **k)

        wc._run = slow
        try:
            st = wc.scan(self.repo, wc.OUT)
        finally:
            wc._run = real
        self.assertEqual((st["keep"][0]["size_mb"], st["keep"][0]["size_known"]), (0, False))

    def test_the_budget_stops_new_measurements_and_the_next_scan_fills_them_in(self):
        self.worktree("z3", "feat/z3")
        wc.SIZE_BUDGET_S = 0
        try:
            self.assertEqual(self.du_calls(lambda: wc.scan(self.repo, wc.OUT)), [])
        finally:
            wc.SIZE_BUDGET_S = 240
        self.assertEqual(len(self.du_calls(lambda: wc.scan(self.repo, wc.OUT))), 1)


class AutoCapTests(Base):
    def merged_pr(self, number, branch, oid, hours_ago=5):
        when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)
        return {
            **self.pr(number, "MERGED", branch, oid),
            "mergedAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def three(self):
        ps = [self.worktree(f"m{i}", f"feat/m{i}") for i in range(3)]
        self.set_prs(
            *[
                self.merged_pr(100 + i, f"feat/m{i}", git(p, "rev-parse", "HEAD"))
                for i, p in enumerate(ps)
            ]
        )
        return ps

    def test_over_the_cap_removes_nothing_and_prints_the_would_remove_list(self):
        ps = self.three()
        rc, lines = self.cli("--auto-remove", "--max-changes", "2")
        self.assertEqual(rc, 0)
        self.assertTrue(all(p.exists() for p in ps))
        self.assertIn("over the change cap of 2", lines[0])
        self.assertEqual(
            sorted(ln.split(":")[1].split()[0] for ln in lines[1:]), ["m0", "m1", "m2"]
        )
        self.assertTrue(all(ln.startswith("Would remove worktree:") for ln in lines[1:]))

    def test_at_the_cap_all_of_them_go(self):
        ps = self.three()
        rc, lines = self.cli("--auto-remove", "--max-changes", "3")
        self.assertEqual(rc, 0)
        self.assertFalse(any(p.exists() for p in ps))
        self.assertEqual(len(lines), 3)
        self.assertTrue(
            all(ln.startswith("Auto-removed worktree:") and ln.endswith("[alpha]") for ln in lines)
        )

    def test_the_default_cap_is_25(self):
        self.assertEqual(wc.MAX_CHANGES, 25)

    def test_dry_run_prints_what_would_go_and_removes_nothing(self):
        ps = self.three()
        rc, lines = self.cli("--dry-run")
        self.assertEqual(rc, 0)
        self.assertTrue(all(p.exists() for p in ps))
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(ln.startswith("Would auto-remove worktree:") for ln in lines))
        self.assertEqual(len(wc.read_state(wc.OUT)["remove"]), 3)


class AllReposTests(Base):
    def setUp(self):
        super().setUp()
        self.oly = self.t / "beta"
        self.oly.mkdir()
        git(self.oly, "init", "-q", "-b", "main")
        git(self.oly, "remote", "add", "origin", "https://github.com/test/beta.git")
        (self.oly / "a.txt").write_text("one\n")
        git(self.oly, "add", "a.txt")
        git(self.oly, "commit", "-q", "-m", "first")
        git(self.oly, "update-ref", "refs/remotes/origin/main", "HEAD")
        wc.REPOS.append({"name": "beta", "path": self.oly, "slug": "test/beta", "min_prs": 0})
        wc.REPOS.append(
            {"name": "ares", "path": self.t / "not-cloned", "slug": "test/ares", "min_prs": 0}
        )

    def test_all_scans_every_cloned_repo_into_its_own_state_file(self):
        rc, _ = self.cli("--all")
        self.assertEqual(rc, 0)
        self.assertEqual(
            json.loads((self.t / "worktree-cleanup.json").read_text())["repo_key"], "alpha"
        )
        self.assertEqual(
            json.loads((self.t / "worktree-cleanup-beta.json").read_text())["repo_key"], "beta"
        )
        self.assertFalse(
            (self.t / "worktree-cleanup-ares.json").exists(), "a repo that is not cloned is skipped"
        )

    def test_one_repo_failing_does_not_skip_the_other_and_the_exit_code_is_one(self):
        git(self.oly, "remote", "set-url", "origin", "https://github.com/someone-else/beta.git")
        rc, lines = self.cli("--all")
        self.assertEqual(rc, 1)
        self.assertTrue(any("expected test/beta" in ln for ln in lines))
        self.assertTrue((self.t / "worktree-cleanup.json").exists())
        self.assertFalse((self.t / "worktree-cleanup-beta.json").exists())

    def test_repo_key_scans_one_repo_by_name(self):
        rc, _ = self.cli("--repo-key", "beta")
        self.assertEqual(rc, 0)
        self.assertFalse((self.t / "worktree-cleanup.json").exists())
        self.assertTrue((self.t / "worktree-cleanup-beta.json").exists())
        rc, lines = self.cli("--repo-key", "../etc")
        self.assertEqual(rc, 1)
        self.assertIn("unknown repo", lines[0])


class ConfigTests(unittest.TestCase):
    def good(self, **extra):
        return {"repos": [{"key": "alpha", "path": "/tmp/alpha", "slug": "o/alpha"}], **extra}

    def test_a_good_config_loads_with_defaults_and_default_branches_always_protected(self):
        s = wc.load_config(self.good(protected_branches=["release"]))
        self.assertEqual(s["repos"][0]["name"], "alpha")
        self.assertEqual(s["branches"], ("main", "master", "develop", "trunk", "release"))
        self.assertIsNone(s["backup_dir"])
        self.assertEqual(s["max_changes"], 25)

    def test_a_bad_config_is_refused_whole(self):
        bad = [
            None,
            {},
            {"repos": []},
            {"repos": [{"key": "Bad Key", "path": "/x", "slug": "o/n"}]},
            {"repos": [{"key": "a", "path": "relative", "slug": "o/n"}]},
            {"repos": [{"key": "a", "path": "/x", "slug": "nope"}]},
            {
                "repos": [
                    {"key": "a", "path": "/x", "slug": "o/n"},
                    {"key": "a", "path": "/y", "slug": "o/m"},
                ]
            },
            self.good(backup_dir="rel"),
            self.good(max_changes=0),
            self.good(regen_names=["../x"]),
            self.good(regen_names=[".git"]),
            self.good(protected_branches="main"),
        ]
        for raw in bad:
            with self.assertRaises(wc.CleanupError, msg=repr(raw)):
                wc.load_config(raw)

    def test_no_config_means_no_slot(self):
        with mock.patch.dict(os.environ, {"OPSCENTER_WORKTREE_CONFIG": ""}):
            self.assertIsNone(wc.config_for(None))

    def test_the_config_file_is_the_opt_in_and_an_unreadable_one_is_a_500(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wt.json"
            f.write_text(
                json.dumps(
                    {
                        "repos": [{"key": "alpha", "path": d, "slug": "o/alpha"}],
                        "backup_dir": d + "/bk",
                    }
                )
            )
            saved = (wc.REPOS, wc.BACKUP_DIR)
            try:
                with mock.patch.dict(os.environ, {"OPSCENTER_WORKTREE_CONFIG": str(f)}):
                    self.assertEqual(wc.config_for(None)["repos"][0]["name"], "alpha")
                    f.write_text("{not json")
                    with self.assertRaises(wc.CleanupError) as cm:
                        wc.config_for(None)
                    self.assertEqual(cm.exception.status, 500)
            finally:
                wc.REPOS, wc.BACKUP_DIR = saved

    def test_a_provider_may_supply_the_config(self):
        class P:
            def config(self):
                return {"repos": [{"key": "alpha", "path": "/tmp/alpha", "slug": "o/alpha"}]}

        saved = wc.REPOS
        try:
            with mock.patch.dict(os.environ, {"OPSCENTER_WORKTREE_CONFIG": ""}):
                self.assertEqual(wc.config_for(P())["repos"][0]["name"], "alpha")
        finally:
            wc.REPOS = saved

    def test_the_module_names_no_host_account_or_home_path(self):
        src = Path(wc.__file__).read_text()
        for word in (
            "/Users/",
            "/opt/homebrew",
            "p" + "kill",
            "kill" + "all",
            "Maximus",
            "Olympus",
        ):
            self.assertNotIn(word, src)


class StripTests(Base):
    """strip() deletes only git-ignored regenerable folders of quiet worktrees and nothing else."""

    def setUp(self):
        super().setUp()
        # One working directory somewhere else, so an empty process list means "unreadable" as it does for real.
        self.cwds = ["/somewhere/else"]
        info = self.repo / ".git" / "info"
        info.mkdir(exist_ok=True)
        (info / "exclude").write_text("node_modules/\n.terraform/\ndist/\n")

    def quiet(self, name, branch="feat/q", days=3):
        p = old_worktree(self, name, branch, days=days)
        (p / "node_modules" / "pkg").mkdir(parents=True)
        (p / "node_modules" / "pkg" / "i.js").write_text("x" * 2048)
        (p / "infra" / ".terraform" / "providers").mkdir(parents=True)
        (p / "infra" / ".terraform" / "providers" / "p").write_text("y" * 2048)
        return p

    def test_it_deletes_the_ignored_folders_and_keeps_everything_else(self):
        p = self.quiet("s1")
        (p / "notes.txt").write_text("mine\n")  # untracked and not ignored
        rows = wc.strip(self.repo, dry_run=False)
        self.assertEqual([(r["name"], r["ok"]) for r in rows], [("s1", True)])
        self.assertEqual(sorted(rows[0]["dirs"]), ["infra/.terraform", "node_modules"])
        self.assertFalse((p / "node_modules").exists() or (p / "infra" / ".terraform").exists())
        self.assertTrue((p / "notes.txt").exists() and (p / "s1.txt").exists())
        self.assertEqual(git(p, "branch", "--show-current"), "feat/q")
        self.assertEqual(git(p, "status", "--porcelain"), "?? notes.txt")

    def test_a_dry_run_lists_and_measures_and_deletes_nothing(self):
        p = self.quiet("s2")
        rows = wc.strip(self.repo, dry_run=True)
        self.assertEqual((rows[0]["ok"], rows[0]["message"]), (None, "would strip"))
        self.assertTrue((p / "node_modules" / "pkg" / "i.js").exists())

    def test_the_default_is_a_dry_run(self):
        p = self.quiet("s3")
        wc.strip(self.repo)
        self.assertTrue((p / "node_modules").exists())

    def test_a_worktree_touched_within_the_window_is_left_alone(self):
        p = self.quiet("s4", days=0)
        git(p, "checkout", "-q", "-b", "feat/moved")
        self.assertEqual(wc.strip(self.repo, dry_run=False), [])
        self.assertTrue((p / "node_modules").exists())

    def test_a_process_a_lock_and_an_automation_owner_all_skip_it(self):
        a = self.quiet("s5", "feat/a")
        b = self.quiet("s6", "feat/b")
        git(self.repo, "worktree", "lock", str(b))
        self.cwds = ["/somewhere/else", str(a / "infra")]
        os.makedirs(self.t / "automation", exist_ok=True)
        owned = self.t / "automation" / "wt"
        git(self.repo, "worktree", "add", "-q", "--detach", str(owned))
        (owned / "node_modules").mkdir()
        for q in owned.iterdir():
            os.utime(q, (1, 1))
        self.assertEqual(wc.strip(self.repo, dry_run=False), [])
        self.assertTrue(
            (a / "node_modules").exists()
            and (b / "node_modules").exists()
            and (owned / "node_modules").exists()
        )

    def test_a_process_that_appears_before_the_delete_stops_that_worktree(self):
        p = self.quiet("s7")
        calls = []

        def procs():
            calls.append(1)
            return ["/somewhere/else"] if len(calls) == 1 else [str(p)]

        wc.process_cwds = procs
        rows = wc.strip(self.repo, dry_run=False)
        self.assertEqual(
            (rows[0]["ok"], rows[0]["message"]), (False, "kept: a process is running in it")
        )
        self.assertTrue((p / "node_modules").exists())

    def test_an_unreadable_process_list_refuses_the_whole_run(self):
        p = self.quiet("s8")
        self.cwds = []
        with self.assertRaises(OSError):
            wc.strip(self.repo, dry_run=False)
        self.assertTrue((p / "node_modules").exists())

    def test_only_listed_names_go_so_dist_stays(self):
        p = self.quiet("s9")
        (p / "dist").mkdir()
        (p / "dist" / "out.js").write_text("z")
        wc.strip(self.repo, dry_run=False)
        self.assertTrue((p / "dist" / "out.js").exists())

    def test_a_folder_holding_a_tracked_or_unignored_file_is_never_named(self):
        p = self.quiet("s10")
        (p / "vendor" / "node_modules").mkdir(parents=True)
        (p / "vendor" / "node_modules" / "kept.txt").write_text("tracked\n")
        git(p, "add", "-f", "vendor/node_modules/kept.txt")
        git(p, "commit", "-q", "-m", "track it")
        (p / "vendor" / "node_modules" / "new.txt").write_text("untracked\n")
        old = dt.datetime.now().timestamp() - 5 * 86400
        for q in (p / "vendor" / "node_modules").iterdir():
            os.utime(q, (old, old))
        gd = Path(git(p, "rev-parse", "--absolute-git-dir"))
        os.utime(gd / "logs" / "HEAD", (old, old))
        rows = wc.strip(
            self.repo, dry_run=True, now=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=10)
        )
        self.assertNotIn("vendor/node_modules", rows[0]["dirs"])
        wc.strip(
            self.repo, dry_run=False, now=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=10)
        )
        self.assertTrue((p / "vendor" / "node_modules" / "kept.txt").exists())
        self.assertTrue((p / "vendor" / "node_modules" / "new.txt").exists())

    def test_a_symlink_is_not_followed(self):
        p = self.quiet("s11")
        outside = self.t / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("k")
        wc.strip(self.repo, dry_run=False)
        os.symlink(outside, p / "node_modules")
        self.assertEqual(wc.regen_dirs(str(p)), [])
        self.assertTrue((outside / "keep.txt").exists())

    def test_a_nested_node_modules_is_one_entry(self):
        p = self.quiet("s12")
        (p / "node_modules" / "pkg" / "node_modules").mkdir()
        self.assertEqual(sorted(wc.regen_dirs(str(p))), ["infra/.terraform", "node_modules"])

    def test_over_the_cap_strips_none_and_names_them(self):
        ps = [self.quiet(f"c{i}", f"feat/c{i}") for i in range(3)]
        with self.assertRaises(wc.OverCap) as cm:
            wc.strip(self.repo, dry_run=False, max_worktrees=2)
        self.assertEqual(sorted(r["name"] for r in cm.exception.rows), ["c0", "c1", "c2"])
        self.assertTrue(all((p / "node_modules").exists() for p in ps))

    def test_paths_limits_it_and_the_main_checkout_is_never_touched(self):
        a = self.quiet("p1", "feat/p1")
        b = self.quiet("p2", "feat/p2")
        (self.repo / "node_modules").mkdir()
        wc.strip(self.repo, paths=[str(a), str(self.repo)], dry_run=False)
        self.assertFalse((a / "node_modules").exists())
        self.assertTrue((b / "node_modules").exists() and (self.repo / "node_modules").exists())

    def test_bad_paths_argument(self):
        with self.assertRaises(wc.CleanupError):
            wc.strip(self.repo, paths="x")

    def test_the_cli_strips_an_open_pr_worktree_after_the_quiet_window(self):
        p = self.quiet("o1", "feat/o1")
        self.set_prs(self.pr(7, "OPEN", "feat/o1", git(p, "rev-parse", "HEAD")))
        rc, lines = self.cli("--strip", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertTrue(lines[0].startswith("Would strip worktree: o1 (feat/o1, 2 folders,"), lines)
        self.assertTrue((p / "node_modules").exists())
        rc, lines = self.cli("--strip")
        self.assertTrue(
            lines[0].startswith("Stripped worktree: o1") and lines[0].endswith("[alpha]"), lines
        )
        self.assertFalse((p / "node_modules").exists())
        self.assertTrue(p.exists())

    def test_the_cli_removes_a_merged_worktree_and_strips_only_the_rest(self):
        a = self.quiet("m1", "feat/m1")
        b = self.quiet("k1", "feat/k1")
        when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        self.set_prs(
            {**self.pr(8, "MERGED", "feat/m1", git(a, "rev-parse", "HEAD")), "mergedAt": when},
            self.pr(9, "OPEN", "feat/k1", git(b, "rev-parse", "HEAD")),
        )
        rc, lines = self.cli("--auto-remove", "--strip")
        self.assertEqual(rc, 0)
        self.assertTrue(lines[0].startswith("Auto-removed worktree: m1"), lines)
        self.assertTrue(lines[1].startswith("Stripped worktree: k1"), lines)
        self.assertEqual(len(lines), 2)
        self.assertFalse(a.exists())
        self.assertTrue(b.exists() and not (b / "node_modules").exists())

    def test_the_cli_reports_an_over_cap_run_and_strips_none(self):
        ps = [self.quiet(f"v{i}", f"feat/v{i}") for i in range(2)]
        rc, lines = self.cli("--strip", "--strip-max", "1")
        self.assertEqual(rc, 0)
        self.assertIn("over the change cap of 1", lines[0])
        self.assertTrue(all(ln.startswith("Would strip worktree:") for ln in lines[1:]))
        self.assertTrue(all((p / "node_modules").exists() for p in ps))

    def test_the_defaults(self):
        self.assertEqual((wc.STRIP_IDLE_H, wc.STRIP_MAX_WORKTREES), (24.0, 40))
        self.assertNotIn("dist", wc.REGEN_NAMES)


if __name__ == "__main__":
    unittest.main()
