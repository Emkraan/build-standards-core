#!/usr/bin/env python3
"""Fold change fragments into CHANGELOG.md and opscenter/DESIGN.md, and validate them.

Why: a file that many pull requests append to (the change log, the design chapter) must not be a
single hand-edited file. Two pull requests that each add a top entry edit the same lines, so each
merge makes every other open pull request conflict and only one can be ready at a time. The fleet
rule is "Shared append-only files" (the organisation's monorepo standard): every addition is
its own file, and one script builds the combined view on main. This is that script.

A pull request adds, and never edits CHANGELOG.md or numbers a design section:

  changelog.d/YYYY-MM-DD-<slug>.md      the entry for one change. First line: the heading text
                                        ("reviews: a stale plan card"), no parentheses. Then a blank
                                        line and the body (the same bullets an entry always had).
  opscenter/design.d/<slug>.md          a new design section. First line: "### <title>" with no
                                        number. Then the body. The fold gives it the next 12.N.

The version is not chosen by the author. The fold (checks/fold-fragments.py with no argument, run by
.github/workflows/fold.yml on main) gives each changelog fragment the next minor version above every
tag and every heading, oldest date first, writes the entries newest first at the top of CHANGELOG.md,
appends the design sections to the end of chapter 12 and deletes the fragments. The release step
(checks/auto-release.py) then tags every entry that has no tag yet. Two pull requests can therefore be
opened, reviewed and merged in any order and never touch the same line.

Usage:
  fold-fragments.py --check [--root DIR]    validate every fragment (a pull request check); exit 1 on a problem
  fold-fragments.py [--root DIR] [--dry-run] fold the fragments; prints the versions it assigned

The fold reads the release tags from git (git tag --list 'v*'); a tree with no tags folds from the
newest heading alone.
"""

import argparse
import os
import re
import subprocess
import sys

CHANGELOG_DIR = "changelog.d"
DESIGN_DIR = "opscenter/design.d"
CHANGELOG = "CHANGELOG.md"
DESIGN = "opscenter/DESIGN.md"

FRAGMENT_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-([a-z0-9][a-z0-9-]*)\.md$")
DESIGN_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*\.md$")
HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2}) \(v(\d+)\.(\d+)\.(\d+)")
DESIGN_SECTION = re.compile(r"^### 12\.(\d+) ")
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
MARKER = re.compile(r"^(<{7}|={7}|>{7})( |$)")
SKIP_FILES = ("README.md",)
TITLE_MAX = 200


class Problem(Exception):
    pass


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def list_fragments(root, folder, name_re):
    """[(name, path)] of the fragment files in a folder, sorted by name; README.md is documentation."""
    path = os.path.join(root, folder)
    if not os.path.isdir(path):
        return []
    out = []
    for name in sorted(os.listdir(path)):
        if name in SKIP_FILES or name.startswith("."):
            continue
        out.append((name, os.path.join(path, name)))
    return out


def common_body_problems(text):
    bad = []
    for n, line in enumerate(text.splitlines(), 1):
        if MARKER.match(line):
            bad.append(f"line {n} is a merge conflict marker")
        if line.startswith("## "):
            bad.append(f"line {n} starts a level 2 heading; a fragment is one entry")
    return bad


def parse_changelog_fragment(name, text):
    """(date, title, body) of a changelog fragment, or raises Problem with every reason."""
    m = FRAGMENT_NAME.match(name)
    if not m:
        raise Problem(
            f"{name}: the name must be YYYY-MM-DD-<slug>.md (lowercase letters, digits, hyphens)"
        )
    problems = []
    lines = text.split("\n")
    title = lines[0].strip() if lines else ""
    if not title:
        problems.append("the first line must be the heading text")
    if len(title) > TITLE_MAX:
        problems.append(f"the heading text is over {TITLE_MAX} characters")
    if "(" in title or ")" in title:
        problems.append(
            "the heading text holds a parenthesis; the release step cannot read such a heading"
        )
    if title.startswith("#") or re.match(r"^v\d+\.\d+", title):
        problems.append(
            "the first line is the heading text only: no '#', no version (the fold assigns it)"
        )
    body = "\n".join(lines[1:]).strip("\n")
    if not body.strip():
        problems.append("the body is empty: add the bullets after a blank line")
    if len(lines) > 1 and lines[1].strip():
        problems.append("the second line must be blank")
    problems += common_body_problems(text)
    if problems:
        raise Problem(f"{name}: " + "; ".join(problems))
    return m.group(1), title, body


def parse_design_fragment(name, text):
    """(title, body) of a design fragment, or raises Problem."""
    if not DESIGN_NAME.match(name):
        raise Problem(f"{name}: the name must be <slug>.md (lowercase letters, digits, hyphens)")
    problems = []
    lines = text.split("\n")
    first = lines[0].strip() if lines else ""
    m = re.match(r"^### (.+)$", first)
    if not m:
        problems.append("the first line must be '### <title>' with no number")
        title = ""
    else:
        title = m.group(1).strip()
        if re.match(r"^12\.\d+\b", title) or re.match(r"^\d+(\.\d+)*\b", title):
            problems.append("the title carries no number: the fold assigns 12.N")
    body = "\n".join(lines[1:]).strip("\n")
    if not body.strip():
        problems.append("the body is empty")
    problems += common_body_problems(text)
    if problems:
        raise Problem(f"{name}: " + "; ".join(problems))
    return title, body


def load(root):
    """Parse every fragment. Returns (changelog [(date, name, title, body, path)], design
    [(name, title, body, path)], problems)."""
    problems = []
    changelog = []
    for name, path in list_fragments(root, CHANGELOG_DIR, FRAGMENT_NAME):
        text = read_text(path)
        try:
            date, title, body = parse_changelog_fragment(name, text)
        except Problem as e:
            problems.append(str(e))
            continue
        changelog.append((date, name, title, body, path))
    design = []
    for name, path in list_fragments(root, DESIGN_DIR, DESIGN_NAME):
        text = read_text(path)
        try:
            title, body = parse_design_fragment(name, text)
        except Problem as e:
            problems.append(str(e))
            continue
        design.append((name, title, body, path))
    changelog.sort(key=lambda f: (f[0], f[1]))
    design.sort(key=lambda f: f[0])
    return changelog, design, problems


def heading_versions(text):
    return [
        tuple(int(g) for g in m.groups()[1:])
        for line in text.splitlines()
        for m in [HEADING.match(line)]
        if m
    ]


def folded_changelog_keys(text):
    """(date, title) of every entry already in CHANGELOG.md."""
    keys = set()
    for line in text.splitlines():
        m = re.match(r"^## (\d{4}-\d{2}-\d{2}) \(v\d+\.\d+\.\d+, (.*)\)\s*$", line)
        if m:
            keys.add((m.group(1), m.group(2).strip()))
    return keys


def folded_design_titles(text):
    return {
        m.group(1).strip()
        for line in text.splitlines()
        for m in [re.match(r"^### 12\.\d+ (.*)$", line)]
        if m
    }


def next_versions(count, tags, text):
    """The next `count` minor versions above every tag and every heading (oldest first)."""
    seen = set(tags) | set(heading_versions(text))
    base = max(seen) if seen else (0, 0, 0)
    return [(base[0], base[1] + 1 + i, 0) for i in range(count)]


def fold_changelog(text, fragments, versions):
    """CHANGELOG.md text with one entry per fragment, newest (highest version) first, above every
    existing entry. fragments and versions are both oldest first."""
    entries = []
    for (date, _name, title, body, _path), v in zip(fragments, versions):
        entries.append("## {} (v{}.{}.{}, {})\n\n{}\n".format(date, *v, title, body.strip("\n")))
    entries.reverse()
    lines = text.split("\n")
    at = next((i for i, line in enumerate(lines) if line.startswith("## ")), None)
    block = "".join(entries)
    if at is None:
        return text.rstrip("\n") + "\n\n" + block
    head = "\n".join(lines[:at])
    rest = "\n".join(lines[at:])
    return head + "\n" + block + rest


def next_design_number(text):
    nums = [
        int(m.group(1)) for line in text.splitlines() for m in [DESIGN_SECTION.match(line)] if m
    ]
    return (max(nums) if nums else 0) + 1


def fold_design(text, fragments):
    """DESIGN.md text with each fragment appended as the next 12.N section at the end of the file,
    which must be inside chapter 12 (the last level 2 heading starts with '## 12.')."""
    last = None
    for line in text.splitlines():
        if line.startswith("## "):
            last = line
    if last is None or not last.startswith("## 12."):
        raise Problem(
            "DESIGN.md does not end inside chapter 12; the fold cannot place a new section"
        )
    n = next_design_number(text)
    out = text.rstrip("\n") + "\n"
    for _name, title, body, _path in fragments:
        out += "\n### 12.{} {}\n\n{}\n".format(n, title, body.strip("\n"))
        n += 1
    return out


def read_tags(root):
    r = subprocess.run(["git", "tag", "--list", "v*"], capture_output=True, text=True, cwd=root)
    tags = set()
    if r.returncode == 0:
        for name in r.stdout.split():
            m = TAG.match(name)
            if m:
                tags.add(tuple(int(g) for g in m.groups()))
    return tags


def fold(root, tags, dry_run=False):
    """Fold every fragment under root. Returns a list of what it did (lines for the log)."""
    changelog, design, problems = load(root)
    if problems:
        raise Problem("\n".join(problems))
    done = []
    # A stacked pull request can carry its parent's fragment past the parent's fold and put it back on main when it
    # merges. An entry already folded is never written twice: its fragment is dropped and the fold says so.
    stale = []
    have = folded_changelog_keys(read_text(os.path.join(root, CHANGELOG)))
    for f in list(changelog):
        if (f[0], f[2]) in have:
            changelog.remove(f)
            stale.append(f[4])
            done.append(f"skipped {f[0]} {f[2]} (already in {CHANGELOG})")
    have_design = folded_design_titles(read_text(os.path.join(root, DESIGN))) if design else set()
    for f in list(design):
        if f[1] in have_design:
            design.remove(f)
            stale.append(f[3])
            done.append(f"skipped design {f[1]} (already in {DESIGN})")
    if changelog:
        path = os.path.join(root, CHANGELOG)
        text = read_text(path)
        versions = next_versions(len(changelog), tags, text)
        new = fold_changelog(text, changelog, versions)
        for (date, _name, title, _b, _p), v in zip(changelog, versions):
            done.append("v{}.{}.{} {} {}".format(*v, date, title))
        if not dry_run:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
    if design:
        path = os.path.join(root, DESIGN)
        text = read_text(path)
        n = next_design_number(text)
        new = fold_design(text, design)
        for i, (_name, title, _b, _p) in enumerate(design):
            done.append(f"design 12.{n + i} {title}")
        if not dry_run:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
    if not dry_run:
        for f in changelog:
            os.remove(f[4])
        for f in design:
            os.remove(f[3])
        for path in stale:
            os.remove(path)
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    )
    ap.add_argument(
        "--check", action="store_true", help="validate the fragments and change nothing"
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="print what a fold would do and change nothing"
    )
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    if args.check:
        changelog, design, problems = load(root)
        for p in problems:
            print("::error::" + p)
        print(
            f"fold-fragments: {len(changelog)} changelog fragment(s), {len(design)} design fragment(s), {len(problems)} problem(s)"
        )
        return 1 if problems else 0
    try:
        done = fold(root, read_tags(root), dry_run=args.dry_run)
    except Problem as e:
        print(f"fold-fragments: {e}")
        return 1
    if not done:
        print("fold-fragments: no fragments to fold")
    for line in done:
        print("fold-fragments: " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
