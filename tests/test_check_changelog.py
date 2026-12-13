import importlib.util
import unittest

from support import ROOT

spec = importlib.util.spec_from_file_location("check_changelog", ROOT / "checks/check-changelog.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

LOCK = ["opscenter/kit/package-lock.json", "opscenter/kit/package.json"]


class DependencyBump(unittest.TestCase):
    def test_a_renovate_manifest_only_change_is_exempt(self):
        self.assertTrue(cc.is_dependency_bump(LOCK, "renovate/python-(non-major)"))

    def test_a_human_branch_is_not_exempt(self):
        self.assertFalse(cc.is_dependency_bump(LOCK, "fix/some-change"))
        self.assertFalse(cc.is_dependency_bump(LOCK, ""))

    def test_a_renovate_branch_touching_other_content_is_not_exempt(self):
        self.assertFalse(cc.is_dependency_bump(LOCK + ["standards/ui.md"], "renovate/x"))

    def test_an_empty_diff_is_not_exempt(self):
        self.assertFalse(cc.is_dependency_bump([], "renovate/x"))


class Fragments(unittest.TestCase):
    def test_a_fragment_counts_and_the_folder_readme_does_not(self):
        self.assertTrue(cc.has_fragment(["standards/ui.md", "changelog.d/2026-12-12-a.md"]))
        self.assertFalse(cc.has_fragment(["standards/ui.md", "changelog.d/README.md"]))
        self.assertFalse(cc.has_fragment(["standards/ui.md"]))

    def test_the_fragment_folder_is_not_shipped_content(self):
        self.assertFalse(cc.is_content("changelog.d/2026-12-12-a.md"))
        self.assertTrue(cc.is_content("opscenter/design.d/a.md"))

    def test_a_pull_request_may_not_edit_what_only_the_fold_writes(self):
        out = cc.fold_only_edits(["CHANGELOG.md", "opscenter/SETTINGS.md", "a.md"], [], "fix/x")
        self.assertEqual(len(out), 2)
        self.assertIn("changelog.d/", out[0])

    def test_a_numbered_design_section_is_refused_and_a_plain_edit_is_not(self):
        added = ["+### 12.118 A new card", "+text"]
        self.assertEqual(len(cc.fold_only_edits(["opscenter/DESIGN.md"], added, "fix/x")), 1)
        self.assertEqual(
            cc.fold_only_edits(
                ["opscenter/DESIGN.md"], ["+a changed sentence", "+### 4.2 x"], "fix/x"
            ),
            [],
        )

    def test_the_fold_branch_is_the_one_writer(self):
        self.assertEqual(
            cc.fold_only_edits(
                ["CHANGELOG.md", "opscenter/SETTINGS.md"], ["+### 12.9 x"], "bot/fold"
            ),
            [],
        )
        self.assertEqual(len(cc.fold_only_edits(["CHANGELOG.md"], [], "bot/fold-2")), 1)


class MergeQueue(unittest.TestCase):
    def test_a_merge_group_run_skips_the_check(self):
        import os
        import subprocess
        import sys

        env = dict(os.environ, GITHUB_EVENT_NAME="merge_group")
        out = subprocess.run(
            [sys.executable, str(ROOT / "checks/check-changelog.py"), "origin/does-not-exist"],
            capture_output=True,
            text=True,
            env=env,
            cwd=ROOT,
        )
        self.assertEqual(out.returncode, 0)
        self.assertIn("skipped in a merge queue run", out.stdout)


if __name__ == "__main__":
    unittest.main()
