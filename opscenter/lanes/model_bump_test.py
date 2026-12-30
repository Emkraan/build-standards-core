"""Model bump target settings: the primary and secondary targets come from OPSCENTER_REVIEW_TARGETS."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class ModelBumpTargets(unittest.TestCase):
    def run_status(self, targets, *args):
        with tempfile.TemporaryDirectory() as d:
            tf = Path(d) / "targets.json"
            tf.write_text(json.dumps(targets))
            env = dict(os.environ, OPSCENTER_REVIEW_TARGETS=str(tf), OPSCENTER_ROOT=d, HOME=d)
            env["OPRG_GH_BIN"] = "/usr/bin/false"
            snippet = (  # noqa: UP031
                "import sys, json; sys.argv = ['model_bump.py'] + %r; sys.path.insert(0, %r); "
                "import model_bump as m; print(json.dumps({'repo': m.REPO, 'tag': m.TAG, 'target': m.TARGET}))"
            ) % (list(args), str(HERE))
            p = subprocess.run(
                [sys.executable, "-c", snippet], capture_output=True, text=True, env=env, timeout=60
            )
            self.assertEqual(p.returncode, 0, p.stderr[-1500:])
            return json.loads(p.stdout.strip().splitlines()[-1])

    def test_defaults_name_no_estate(self):
        got = self.run_status({})
        self.assertEqual(got["repo"], "owner/primary-repo")
        self.assertEqual(got["target"], "primary")
        self.assertEqual(got["tag"], "[primary MODEL BUMP]")

    def test_the_targets_file_sets_repo_and_tag(self):
        got = self.run_status(
            {"secondary": {"repo": "acme/other", "tag": "[other MODEL BUMP]"}},
            "tick",
            "--target",
            "secondary",
        )
        self.assertEqual(
            got, {"repo": "acme/other", "tag": "[other MODEL BUMP]", "target": "secondary"}
        )

    def test_an_unknown_target_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, OPSCENTER_ROOT=d, HOME=d)
            p = subprocess.run(
                [sys.executable, str(HERE / "model_bump.py"), "status", "--target", "nope"],
                capture_output=True,
                text=True,
                env=env,
                timeout=60,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("--target must be one of", p.stderr)


class ModelBumpIgnoredChecks(unittest.TestCase):
    """A repository can carry a check that always fails by design (a preview
    deployment the host refuses for a non member author). The lane must ignore
    exactly those and still hold on every real red check."""

    ROLLUP = [
        {"name": "gate", "conclusion": "SUCCESS", "startedAt": "2026-01-01T00:00:00Z"},
        {"name": "ai-review result", "conclusion": "SUCCESS", "startedAt": "2026-01-01T00:00:00Z"},
        {"name": "Preview", "conclusion": "FAILURE", "startedAt": "2026-01-01T00:00:00Z"},
    ]

    def run_snippet(self, code, targets=None, policy=None):
        with tempfile.TemporaryDirectory() as d:
            tf = Path(d) / "targets.json"
            tf.write_text(json.dumps(targets or {}))
            env = dict(os.environ, OPSCENTER_REVIEW_TARGETS=str(tf), OPSCENTER_ROOT=d, HOME=d)
            env["OPRG_GH_BIN"] = "/usr/bin/false"
            env["OPRG_STATE_DIR"] = d
            env["OPRG_CACHE_DIR"] = d
            if policy is not None:
                (Path(d) / "policy.json").write_text(json.dumps(policy))
            snippet = (  # noqa: UP031
                "import sys, json; sys.argv = ['model_bump.py', 'status']; sys.path.insert(0, %r); "
                "import model_bump as m; print(json.dumps(%s))"
            ) % (str(HERE), code)
            p = subprocess.run(
                [sys.executable, "-c", snippet], capture_output=True, text=True, env=env, timeout=60
            )
            self.assertEqual(p.returncode, 0, p.stderr[-1500:])
            return json.loads(p.stdout.strip().splitlines()[-1])

    def test_no_ignore_by_default(self):
        self.assertEqual(self.run_snippet("m.bump_config()['ignore_checks_regex']"), "")

    def test_the_policy_sets_the_ignore_pattern(self):
        got = self.run_snippet(
            "m.bump_config()['ignore_checks_regex']",
            policy={"model_bump": {"ignore_checks_regex": "^Preview"}},
        )
        self.assertEqual(got, "^Preview")

    def test_an_ignored_check_does_not_hold_the_pull_request(self):
        got = self.run_snippet(f"m.checks_state({self.ROLLUP!r}, '^Preview')")
        self.assertEqual(got, [True, [], [], "SUCCESS"])

    def test_without_the_pattern_the_same_head_is_held(self):
        got = self.run_snippet(f"m.checks_state({self.ROLLUP!r}, '')")
        self.assertEqual(got[:2], [False, ["Preview"]])

    def test_a_real_red_check_still_holds(self):
        rollup = self.ROLLUP + [{"name": "unit", "conclusion": "FAILURE", "startedAt": "2026"}]
        got = self.run_snippet(f"m.checks_state({rollup!r}, '^Preview')")
        self.assertEqual(got[:2], [False, ["unit"]])

    def test_a_pending_check_still_waits(self):
        rollup = self.ROLLUP + [{"name": "unit", "status": "IN_PROGRESS"}]
        got = self.run_snippet(f"m.checks_state({rollup!r}, '^Preview')")
        self.assertEqual(got[:3], [False, [], ["unit"]])

    def test_an_unreadable_pattern_ignores_nothing(self):
        got = self.run_snippet(f"m.checks_state({self.ROLLUP!r}, '^Preview[')")
        self.assertEqual(got[:2], [False, ["Preview"]])


if __name__ == "__main__":
    unittest.main()
