#!/usr/bin/env python3
"""Fail a pull request that changes shipped content without a changelog fragment.

The convention (CONTRIBUTING.md) is that every change to a standard ships with a dated
entry. PR 78 broke it while CI stayed green: the rule existed only as prose, so the release
history silently went incomplete. This check draws the line mechanically: any diff touching
shipped content must also add a fragment under changelog.d/ (checks/fold-fragments.py folds it
into CHANGELOG.md on main and assigns the version). CI plumbing (checks/, .github/) and the
fragment folder itself are exempt.

The other half of the rule: a pull request never edits the files only the fold writes, so two
pull requests never touch the same line and open pull requests stay mergeable in any order
(the organisation's rule "Shared append-only files"). It must not edit
CHANGELOG.md, edit the generated opscenter/SETTINGS.md, or add a numbered "### 12.N" section to
opscenter/DESIGN.md (add opscenter/design.d/<slug>.md instead). The fold's own pull request, from
the branch bot/fold, is the one writer and is exempt from both halves.

Usage: python3 checks/check-changelog.py <base-ref>
In CI (CI or GITHUB_ACTIONS set) a base ref that does not resolve, or a diff that cannot be taken,
fails: a check that cannot see the change proves nothing, and a skipped check once passed a pull
request it should have stopped. Dependency bumps are the one other exemption: a pull request from
a `renovate/` branch whose every changed file is a dependency manifest or lockfile changes no
standard, so it needs no entry (2026-11-15: five Renovate pull requests sat red for weeks on this
check). A merge queue run skips it for the same PR-level reason. Run locally, the same case prints "skipped" and passes, so a clone
without the base branch fetched stays usable.
"""

import os
import re
import subprocess
import sys

CONTENT_EXEMPT_DIRS = ("checks/", ".github/", "changelog.d/")
CONTENT_EXEMPT_FILES = ("CHANGELOG.md",)
FOLD_BRANCH = "bot/fold"
FRAGMENT_DIR = "changelog.d/"
# Files only the fold writes: a pull request that edits one makes every other open pull request conflict.
FOLD_ONLY_FILES = ("CHANGELOG.md", "opscenter/SETTINGS.md")
NUMBERED_DESIGN_SECTION = re.compile(r"^\+### 12\.\d+ ")
DEPENDENCY_FILES = (
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "requirements.txt",
    "requirements-dev.txt",
)


def changed_files(base):
    out = subprocess.run(
        ["git", "diff", "--name-only", base + "...HEAD"], capture_output=True, text=True
    )
    if out.returncode != 0:
        return None
    return [line for line in out.stdout.splitlines() if line.strip()]


def has_fragment(files):
    """True when the change adds or changes a fragment (README.md in the folder is documentation)."""
    return any(f.startswith(FRAGMENT_DIR) and not f.endswith("README.md") for f in files)


def fold_only_edits(files, design_added_lines, head_ref):
    """Problems for each file or line only the fold may write; empty on the fold's own branch."""
    if head_ref == FOLD_BRANCH:
        return []
    out = [
        f"{f} is written by the fold, never by a pull request: add a fragment under "
        "changelog.d/ instead (CONTRIBUTING.md)"
        if f == "CHANGELOG.md"
        else f"{f} is generated and written by the fold, never by a pull request (CONTRIBUTING.md)"
        for f in files
        if f in FOLD_ONLY_FILES
    ]
    numbered = [x for x in design_added_lines if NUMBERED_DESIGN_SECTION.match(x)]
    if numbered:
        out.append(
            "opscenter/DESIGN.md gets a numbered section only from the fold: add "
            "opscenter/design.d/<slug>.md starting with '### <title>' and no number "
            f"({len(numbered)} numbered heading line(s) added)"
        )
    return out


def design_added(base):
    """The added lines of opscenter/DESIGN.md against the base (empty when it cannot be read)."""
    out = subprocess.run(
        ["git", "diff", "-U0", base + "...HEAD", "--", "opscenter/DESIGN.md"],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        return []
    return [
        line
        for line in out.stdout.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]


def is_content(path):
    return not (path.startswith(CONTENT_EXEMPT_DIRS) or path in CONTENT_EXEMPT_FILES)


def is_dependency_bump(files, head_ref):
    """True for a Renovate branch that changes only dependency manifests and lockfiles."""
    return (
        head_ref.startswith("renovate/")
        and bool(files)
        and all(os.path.basename(f) in DEPENDENCY_FILES for f in files if is_content(f))
    )


def in_ci():
    return bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))


def unknown(msg):
    if in_ci():
        print(f"check-changelog: {msg}; failing closed in CI (fetch the base with fetch-depth 0)")
        return 1
    print(f"check-changelog: {msg}; skipped (local run)")
    return 0


def main():
    if len(sys.argv) != 2:
        print("usage: check-changelog.py <base-ref>", file=sys.stderr)
        return 2
    base = sys.argv[1]
    if os.environ.get("GITHUB_EVENT_NAME") == "merge_group":
        # The queue's synthetic branch has no PR head ref (so the dependency-bump rule above cannot
        # see a renovate/ branch) and the PR already passed this check as a pull_request run: a
        # queue entry that fails it again only ejects a PR that was ready (2026-11-15: #198 and #162).
        print("check-changelog: skipped in a merge queue run (checked on the pull request)")
        return 0
    verify = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", base], capture_output=True, text=True
    )
    if verify.returncode != 0:
        return unknown(f"base ref {base} unknown")
    files = changed_files(base)
    if files is None:
        return unknown(f"cannot diff against {base}")
    touched = [f for f in files if is_content(f)]
    head_ref = os.environ.get("GITHUB_HEAD_REF", "")
    if is_dependency_bump(files, head_ref):
        print(f"check-changelog: ok (dependency bump, {len(touched)} manifest file(s))")
        return 0
    if head_ref == FOLD_BRANCH:
        print(f"check-changelog: ok (the fold's own pull request, {len(files)} file(s))")
        return 0
    forbidden = fold_only_edits(files, design_added(base), head_ref)
    if forbidden:
        print("check-changelog: this change edits what only the fold writes:")
        for line in forbidden:
            print("  " + line)
        return 1
    if touched and not has_fragment(files):
        print(
            "check-changelog: this change touches shipped content but adds no "
            "changelog.d/ fragment (CONTRIBUTING.md):"
        )
        for f in touched[:20]:
            print("  " + f)
        if len(touched) > 20:
            print(f"  ...and {len(touched) - 20} more")
        print(
            "Add changelog.d/YYYY-MM-DD-<slug>.md: a heading text line, a blank line, then the "
            "bullets. No version: the fold assigns it."
        )
        return 1
    print(f"check-changelog: ok ({len(touched)} content file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
