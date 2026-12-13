"""Tests for checks/fold-fragments.py: fragments in, one assembled change log out."""

import os
import tempfile
import unittest

from support import load

ff = load("fold_fragments", "checks/fold-fragments.py")

LOG = """# Changelog

## 2026-12-11 (v2.5.0, newest)

- Changed: old.
## 2026-12-10 (v2.4.0, older)

- Changed: older.
"""

DESIGN = """## 11. Something

text

## 12. What it runs

### 12.1 First

one

### 12.7 Later

seven
"""


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Parse(unittest.TestCase):
    def test_a_good_fragment_parses(self):
        date, title, body = ff.parse_changelog_fragment(
            "2026-12-12-a-thing.md", "reviews: a stale card\n\n- Changed: x.\n- Added: y.\n"
        )
        self.assertEqual((date, title), ("2026-12-12", "reviews: a stale card"))
        self.assertEqual(body, "- Changed: x.\n- Added: y.")

    def test_each_bad_fragment_is_refused_with_its_reason(self):
        cases = {
            "notes.md": "t\n\n- x\n",
            "2026-12-12-A.md": "t\n\n- x\n",
            "2026-12-12-a.md": "\n\n- x\n",
            "2026-12-12-b.md": "has (parens)\n\n- x\n",
            "2026-12-12-c.md": "v2.9.0, title\n\n- x\n",
            "2026-12-12-d.md": "# title\n\n- x\n",
            "2026-12-12-e.md": "title\n\n",
            "2026-12-12-f.md": "title\n- no blank line\n",
            "2026-12-12-g.md": "title\n\n## 2026-01-01 (v1.0.0)\n- x\n",
            "2026-12-12-h.md": "title\n\n<<<<<<< HEAD\n- x\n",
        }
        for name, text in cases.items():
            with self.subTest(name=name), self.assertRaises(ff.Problem):
                ff.parse_changelog_fragment(name, text)

    def test_a_design_fragment_has_no_number(self):
        self.assertEqual(
            ff.parse_design_fragment("a-card.md", "### A card\n\nbody\n"), ("A card", "body")
        )
        for text in ("### 12.5 A card\n\nbody\n", "A card\n\nbody\n", "### A card\n\n"):
            with self.subTest(text=text), self.assertRaises(ff.Problem):
                ff.parse_design_fragment("a-card.md", text)


class Versions(unittest.TestCase):
    def test_versions_start_above_every_tag_and_heading(self):
        self.assertEqual(ff.next_versions(2, {(2, 9, 0)}, LOG), [(2, 10, 0), (2, 11, 0)])
        self.assertEqual(ff.next_versions(1, set(), LOG), [(2, 6, 0)])
        self.assertEqual(ff.next_versions(1, {(2, 40, 0)}, ""), [(2, 41, 0)])


class Fold(unittest.TestCase):
    def test_entries_go_on_top_newest_first_with_the_format_of_an_entry(self):
        frags = [
            ("2026-12-11", "2026-12-11-a.md", "first", "- Changed: a.", "p1"),
            ("2026-12-12", "2026-12-12-b.md", "second", "- Added: b.", "p2"),
        ]
        out = ff.fold_changelog(LOG, frags, [(2, 6, 0), (2, 7, 0)])
        self.assertEqual(
            out,
            "# Changelog\n\n"
            "## 2026-12-12 (v2.7.0, second)\n\n- Added: b.\n"
            "## 2026-12-11 (v2.6.0, first)\n\n- Changed: a.\n" + LOG.split("# Changelog\n\n", 1)[1],
        )

    def test_the_folded_log_reads_back_as_valid_headings(self):
        frags = [("2026-12-12", "n.md", "second", "- Added: b.", "p")]
        out = ff.fold_changelog(LOG, frags, [(2, 6, 0)])
        self.assertEqual(ff.heading_versions(out), [(2, 6, 0), (2, 5, 0), (2, 4, 0)])

    def test_design_sections_are_numbered_after_the_highest_and_appended(self):
        out = ff.fold_design(
            DESIGN, [("a.md", "A card", "body a", "p"), ("b.md", "B card", "body b", "q")]
        )
        self.assertTrue(out.endswith("### 12.8 A card\n\nbody a\n\n### 12.9 B card\n\nbody b\n"))
        self.assertEqual(out.count("\n### 12."), 4)

    def test_design_outside_chapter_12_is_refused(self):
        with self.assertRaises(ff.Problem):
            ff.fold_design("## 11. A\n\n### 12.1 x\n\nt\n", [("a.md", "T", "b", "p")])

    def test_a_fragment_already_folded_is_dropped_and_never_written_twice(self):
        """A stacked pull request can put its parent's fragment back after the parent's fold."""
        with tempfile.TemporaryDirectory() as root:
            write(root, "CHANGELOG.md", LOG)
            write(root, "opscenter/DESIGN.md", DESIGN)
            write(root, "changelog.d/2026-12-11-newest.md", "newest\n\n- Changed: old.\n")
            write(root, "changelog.d/2026-12-12-fresh.md", "fresh\n\n- Added: f.\n")
            write(root, "opscenter/design.d/first.md", "### First\n\nagain\n")
            done = ff.fold(root, {(2, 5, 0)})
            self.assertEqual(
                done,
                [
                    "skipped 2026-12-11 newest (already in CHANGELOG.md)",
                    "skipped design First (already in opscenter/DESIGN.md)",
                    "v2.6.0 2026-12-12 fresh",
                ],
            )
            log = read(root, "CHANGELOG.md")
            self.assertEqual(log.count("newest)"), 1)
            self.assertIn("(v2.6.0, fresh)", log)
            self.assertEqual(os.listdir(os.path.join(root, "changelog.d")), [])
            self.assertEqual(read(root, "opscenter/DESIGN.md").count("### 12.1 First"), 1)
            self.assertNotIn("again", read(root, "opscenter/DESIGN.md"))

    def test_a_whole_fold_on_disk_deletes_the_fragments_and_is_stable(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "CHANGELOG.md", LOG)
            write(root, "opscenter/DESIGN.md", DESIGN)
            write(root, "changelog.d/README.md", "how to\n")
            write(root, "changelog.d/2026-12-12-b.md", "second\n\n- Added: b.\n")
            write(root, "changelog.d/2026-12-11-a.md", "first\n\n- Changed: a.\n")
            write(root, "opscenter/design.d/card.md", "### A card\n\nbody\n")
            done = ff.fold(root, {(2, 5, 0)})
            self.assertEqual(
                done,
                [
                    "v2.6.0 2026-12-11 first",
                    "v2.7.0 2026-12-12 second",
                    "design 12.8 A card",
                ],
            )
            log = read(root, "CHANGELOG.md")
            self.assertTrue(log.startswith("# Changelog\n\n## 2026-12-12 (v2.7.0, second)"))
            self.assertTrue(read(root, "opscenter/DESIGN.md").endswith("body\n"))
            left = sorted(os.listdir(os.path.join(root, "changelog.d")))
            self.assertEqual(left, ["README.md"])
            self.assertEqual(ff.fold(root, {(2, 5, 0)}), [])

    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "CHANGELOG.md", LOG)
            write(root, "changelog.d/2026-12-12-b.md", "second\n\n- Added: b.\n")
            self.assertEqual(ff.fold(root, set(), dry_run=True), ["v2.6.0 2026-12-12 second"])
            self.assertEqual(read(root, "CHANGELOG.md"), LOG)
            self.assertTrue(os.path.exists(os.path.join(root, "changelog.d/2026-12-12-b.md")))

    def test_a_bad_fragment_stops_the_whole_fold(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "CHANGELOG.md", LOG)
            write(root, "changelog.d/2026-12-12-b.md", "bad (title)\n\n- x\n")
            with self.assertRaises(ff.Problem):
                ff.fold(root, set())
            self.assertEqual(read(root, "CHANGELOG.md"), LOG)

    def test_check_mode_reports_problems_and_passes_when_clean(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "changelog.d/2026-12-12-ok.md", "fine\n\n- x\n")
            self.assertEqual(ff.main(["--check", "--root", root]), 0)
            write(root, "changelog.d/2026-12-12-bad.md", "no body\n")
            self.assertEqual(ff.main(["--check", "--root", root]), 1)


if __name__ == "__main__":
    unittest.main()
