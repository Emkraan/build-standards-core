"""Route and safety tests for the worktree cleanup slot: the registry handlers over real git repos, a fake gh, no network.

Date: 2026-12-11
Run: python3 -m unittest worktree_routes_test
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import registry as reg  # noqa: E402
import worktree_cleanup as wc  # noqa: E402
from worktree_cleanup_test import Base, git  # noqa: E402


class Allow:
    """A provider that names the caller and carries the config. Reads and writes both pass."""

    def __init__(self, cfg):
        self._cfg = cfg
        self.seen = []

    def config(self):
        return self._cfg

    def authorize(self, headers, action, key):
        self.seen.append(action)
        return "tester"


class Deny(Allow):
    def authorize(self, headers, action, key):
        return None


class NoAuth:
    def __init__(self, cfg):
        self._cfg = cfg

    def config(self):
        return self._cfg


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.cfg = {
            "repos": [{"key": "alpha", "path": str(self.repo), "slug": "test/repo"}],
            "backup_dir": str(self.t / "backups"),
            "protected_paths": [str(self.t / "automation")],
            "gh_bin": wc.GH,
        }
        self.prov = Allow(self.cfg)
        env = mock.patch.dict(os.environ, {"OPSCENTER_WORKTREE_CONFIG": ""})
        env.start()
        self.addCleanup(env.stop)

    def call(self, name, body=None, headers=None, provider="default"):
        prov = self.prov if provider == "default" else provider
        r = reg.Registry()
        wc.register(r, prov)
        route = next(x for x in r.routes if x.name == name)
        q = {"repo": [body["repo"]]} if (route.method == "GET" and body) else {}
        return route.handler(
            reg.Request(
                route.method,
                "/x",
                query=q,
                body=None if route.method == "GET" else body,
                headers=headers or {},
            )
        )

    def merged(self, name="m1"):
        p = self.worktree(name, "feat/" + name)
        self.set_prs(self.merged_pr(7, "feat/" + name, git(p, "rev-parse", "HEAD")))
        return p

    def merged_pr(self, number, branch, oid):
        import datetime as dt

        when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)
        return {
            **self.pr(number, "MERGED", branch, oid),
            "mergedAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def test_a_read_names_its_repo_and_every_listed_one(self):
        self.cfg["repos"].append({"key": "beta", "path": str(self.repo), "slug": "test/beta"})
        first = self.call("worktrees.get")
        self.assertEqual((first["repo_key"], first["repos"]), ("alpha", ["alpha", "beta"]))
        self.assertEqual(self.call("worktrees.get", {"repo": "beta"})["repo_key"], "beta")

    def test_the_routes_are_exactly_these_four(self):
        r = reg.Registry()
        wc.register(r, self.prov)
        self.assertEqual(
            {(x.method, x.path) for x in r.routes},
            {
                ("GET", "/api/worktrees"),
                ("POST", "/api/worktrees/scan"),
                ("POST", "/api/worktrees/remove"),
                ("POST", "/api/worktrees/strip"),
            },
        )

    def test_a_write_with_no_authorizer_is_refused_but_a_read_is_not(self):
        p = self.merged()
        st, out = self.call("worktrees.scan", {}, provider=NoAuth(self.cfg))
        self.assertEqual(st, 403)
        st, out = self.call("worktrees.remove", {"paths": [str(p)]}, provider=NoAuth(self.cfg))
        self.assertEqual(st, 403)
        self.assertTrue(p.exists())
        self.assertIn("total", self.call("worktrees.get", provider=NoAuth(self.cfg)))

    def test_a_denying_authorizer_blocks_reads_and_writes(self):
        for name, body in (("worktrees.get", None), ("worktrees.scan", {})):
            st, _ = self.call(name, body, provider=Deny(self.cfg))
            self.assertEqual(st, 403, name)

    def test_a_forwarded_request_may_not_write(self):
        st, out = self.call("worktrees.scan", {}, headers={"X-Forwarded-For": "10.0.0.1"})
        self.assertEqual(st, 403)
        self.assertIn("host itself", out["error"])

    def test_an_unknown_repo_or_a_path_is_a_400(self):
        for bad in ("other", "/tmp/alpha", "../alpha", 7, ["alpha"]):
            st, out = self.call("worktrees.scan", {"repo": bad})
            self.assertEqual(st, 400, bad)
            self.assertIn("unknown repo", out["error"])

    def test_a_remove_defaults_to_a_dry_run_that_changes_nothing_and_gives_an_approval(self):
        p = self.merged()
        out = self.call("worktrees.remove", {"paths": [str(p)]})
        self.assertTrue(out["dry_run"])
        self.assertTrue(p.exists())
        self.assertTrue(out["approval"])
        self.assertEqual(out["confirm_with"], "m1")
        self.assertTrue(out["rows"][0]["removable"])

    def test_a_real_remove_needs_the_typed_names_and_the_approval(self):
        p = self.merged()
        plan = self.call("worktrees.remove", {"paths": [str(p)]})
        base = {"paths": [str(p)], "dry_run": False}
        for body in (
            base,
            {**base, "confirm": "wrong", "approval": plan["approval"]},
            {**base, "confirm": "m1"},
            {**base, "confirm": "m1", "approval": ""},
        ):
            st, out = self.call("worktrees.remove", body)
            self.assertEqual(st, 400, body)
        self.assertTrue(p.exists())

    def test_a_stale_approval_is_a_409_and_nothing_is_removed(self):
        p = self.merged()
        plan = self.call("worktrees.remove", {"paths": [str(p)]})
        (p / "late.txt").write_text("started working\n")  # the row moved to review after the plan
        st, out = self.call(
            "worktrees.remove",
            {"paths": [str(p)], "dry_run": False, "confirm": "m1", "approval": plan["approval"]},
        )
        self.assertEqual(st, 409)
        self.assertTrue(p.exists())

    def test_a_guarded_remove_removes_reads_back_and_writes_one_audit_line(self):
        p = self.merged()
        plan = self.call("worktrees.remove", {"paths": [str(p)]})
        out = self.call(
            "worktrees.remove",
            {"paths": [str(p)], "dry_run": False, "confirm": "m1", "approval": plan["approval"]},
        )
        self.assertTrue(out["results"][0]["ok"], out)
        self.assertFalse(p.exists())
        self.assertNotIn(str(p), git(self.repo, "worktree", "list"))
        lines = [json.loads(x) for x in (self.t / wc.ACTIONS_FILE).read_text().splitlines()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(
            (lines[0]["actor"], lines[0]["outcome"], lines[0]["repo"]),
            ("tester", "removed", "alpha"),
        )

    def test_removed_is_not_claimed_when_the_read_back_still_sees_it(self):
        p = self.merged()
        plan = self.call("worktrees.remove", {"paths": [str(p)]})
        real = wc._git

        def lying(repo, *args, **kw):
            if args[:2] == ("worktree", "remove"):
                return mock.Mock(
                    returncode=0, stderr="", stdout=""
                )  # claims success, removes nothing
            return real(repo, *args, **kw)

        with mock.patch.object(wc, "_git", lying):
            out = self.call(
                "worktrees.remove",
                {
                    "paths": [str(p)],
                    "dry_run": False,
                    "confirm": "m1",
                    "approval": plan["approval"],
                },
            )
        self.assertFalse(out["results"][0]["ok"])
        self.assertIn("not confirmed", out["results"][0]["message"])
        self.assertTrue(p.exists())
        last = json.loads((self.t / wc.ACTIONS_FILE).read_text().splitlines()[-1])
        self.assertEqual(last["outcome"], "not confirmed")

    def test_an_unreadable_process_table_refuses_instead_of_calling_a_worktree_unused(self):
        p = self.merged()
        wc.process_cwds = lambda: []
        st, out = self.call("worktrees.remove", {"paths": [str(p)]})
        self.assertEqual(st, 502)
        self.assertIn("process list", out["error"])
        self.assertTrue(p.exists())

    def test_a_process_in_the_folder_keeps_it(self):
        p = self.merged()
        self.cwds[:] = [str(p)]
        out = self.call("worktrees.remove", {"paths": [str(p)]})
        self.assertFalse(out["rows"][0]["removable"])

    def test_a_protected_branch_is_never_removable(self):
        p = self.worktree("prot", "release")
        self.set_prs(self.merged_pr(8, "release", git(p, "rev-parse", "HEAD")))
        cfg = {**self.cfg, "protected_branches": ["release"]}
        out = self.call("worktrees.remove", {"paths": [str(p)]}, provider=Allow(cfg))
        self.assertFalse(out["rows"][0]["removable"])

    def test_strip_is_a_dry_run_with_an_approval_and_a_real_run_needs_it(self):
        p = self.worktree("s1", "feat/s1")
        (p / "node_modules").mkdir()
        (p / "node_modules" / "x.bin").write_text("x" * 100)
        git(p, "config", "core.excludesFile", "/dev/null")
        (p / ".gitignore").write_text("node_modules\n")
        self.set_prs(self.pr(9, "OPEN", "feat/s1", git(p, "rev-parse", "HEAD")))
        os.utime(p, (1, 1))
        with mock.patch.object(wc, "STRIP_IDLE_H", 0):
            plan = self.call("worktrees.strip", {"paths": [str(p)]})
            self.assertTrue(plan["dry_run"])
            self.assertTrue((p / "node_modules").exists())
            st, _ = self.call("worktrees.strip", {"paths": [str(p)], "dry_run": False})
            self.assertEqual(st, 400)
            st, _ = self.call(
                "worktrees.strip", {"paths": [str(p)], "dry_run": False, "approval": "0" * 16}
            )
            self.assertEqual(st, 409)
            self.assertTrue((p / "node_modules").exists())

    def test_the_slot_registers_only_with_a_config_or_a_provider(self):
        import optional

        saved = {
            k: os.environ.pop(k, None)
            for k in ("OPSCENTER_WORKTREE_CONFIG", "OPSCENTER_WORKTREE_PROVIDER")
        }
        try:
            self.assertNotIn("worktree_cleanup", optional.register(reg.Registry()))
            f = self.t / "wt.json"
            f.write_text(json.dumps(self.cfg))
            with mock.patch.dict(os.environ, {"OPSCENTER_WORKTREE_CONFIG": str(f)}):
                r = reg.Registry()
                self.assertIn("worktree_cleanup", optional.register(r))
                self.assertEqual(
                    len([x for x in r.routes if x.path.startswith("/api/worktrees")]), 4
                )
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
