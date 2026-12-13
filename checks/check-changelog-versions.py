#!/usr/bin/env python3
"""Fail when CHANGELOG.md version headings and release tags disagree.

Every release is one top CHANGELOG entry (checks/auto-release.py), so the file and the tag list must
map one to one. Two PRs once both took v1.168.0: the second never got a tag, and the change it described
shipped inside a later release under a heading that claimed a number it never had. Rules, for versions
from 1.0.0 (the 0.x headings predate tagging and are left alone):

  1. a version appears in at most one heading;
  2. a heading has a tag, except an unreleased one: a version above every existing tag (the entry a pull
     request adds, which auto-release tags when it lands);
  3. a tag has a heading;
  4. no line is a merge conflict marker (<<<<<<<, =======, >>>>>>>);
  5. every heading is one the release step can read: checks/auto-release.py skips a heading whose
     description holds parentheses, and the entry then never gets a tag (v2.11.1 once merged that way).

A pull request into a branch other than main (GITHUB_BASE_REF) is held only to the tags that branch
can reach, see tag_args.

Usage: python3 checks/check-changelog-versions.py
In CI (CI or GITHUB_ACTIONS set) a clone with no release tags fails: a check that cannot see the tags
proves nothing (fetch with fetch-depth 0). Run locally, that case prints "skipped" and passes.
"""

import os
import re
import subprocess
import sys

DEFAULT_BRANCH = "main"
HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} \(v(\d+)\.(\d+)\.(\d+)")
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def headings(text):
    """Version tuples of the 1.x headings, in file order."""
    out = []
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and int(m.group(1)) >= 1:
            out.append(tuple(int(g) for g in m.groups()))
    return out


# The shape checks/auto-release.py reads. A heading that starts like a release heading but does not
# match is skipped by the release step with no message, so the entry never gets a tag.
RELEASE_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} \(v\d+\.\d+\.\d+(?:, [^)]*)?\)\s*$")


def malformed(text):
    """Problems for each heading the release step cannot read (parentheses inside the description)."""
    return [
        f"line {n} is a release heading the release step cannot read, no parentheses inside the description"
        for n, line in enumerate(text.splitlines(), 1)
        if HEADING.match(line) and not RELEASE_HEADING.match(line)
    ]


MARKER = re.compile(r"^(<{7}|={7}|>{7})( |$)")


def conflict_markers(text):
    """Problems for each merge conflict marker line, with its line number."""
    return [
        f"line {n} is a merge conflict marker"
        for n, line in enumerate(text.splitlines(), 1)
        if MARKER.match(line)
    ]


def problems(versions, tags):
    """versions: heading versions in file order; tags: set of version tuples (1.x only)."""
    out = []
    seen = set()
    for v in versions:
        if v in seen:
            out.append("v{}.{}.{} has more than one heading".format(*v))
        seen.add(v)
    newest = max(tags) if tags else None
    for v in sorted(seen):
        if v not in tags and newest is not None and v <= newest:
            out.append(
                "v{}.{}.{} has a heading but no tag (a number at or below the newest tag is not an unreleased entry)".format(
                    *v
                )
            )
    for t in sorted(tags):
        if t not in seen:
            out.append("v{}.{}.{} is a tag with no heading".format(*t))
    return out


def tag_args(base_ref):
    """The git arguments that list the tags this change can be held to. A pull request into the
    default branch sees every tag, so a number another change took is caught before the merge. A
    pull request into any other branch (a stacked one) can only be held to the tags that branch can
    reach: a tag cut on the default branch after the stack was built is not in its CHANGELOG.md, and
    holding it to that tag fails every stacked pull request on a number it could not have known.
    The number is checked against every tag when the pull request is retargeted to the default
    branch and again in the merge queue, which runs on the default branch."""
    if base_ref and base_ref != DEFAULT_BRANCH:
        return ["git", "tag", "--merged", "HEAD", "--list", "v*"]
    return ["git", "tag", "--list", "v*"]


def read_tags():
    r = subprocess.run(
        tag_args(os.environ.get("GITHUB_BASE_REF", "")), capture_output=True, text=True
    )
    if r.returncode != 0:
        return None
    tags = set()
    for name in r.stdout.split():
        m = TAG.match(name)
        if m and int(m.group(1)) >= 1:
            tags.add(tuple(int(g) for g in m.groups()))
    return tags


def main():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as f:
        text = f.read()
    versions = headings(text)
    markers = conflict_markers(text)
    tags = read_tags()
    in_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
    if not tags:
        msg = "no release tags visible"
        if in_ci:
            print(
                f"check-changelog-versions: {msg}; failing closed in CI (fetch with fetch-depth 0)"
            )
            return 1
        print(f"check-changelog-versions: {msg}; skipped (local run)")
        return 0
    bad = markers + malformed(text) + problems(versions, tags)
    for p in bad:
        print("::error file=CHANGELOG.md::" + p)
    print(
        f"check-changelog-versions: {len(versions)} heading(s), {len(tags)} tag(s), {len(bad)} problem(s)"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
