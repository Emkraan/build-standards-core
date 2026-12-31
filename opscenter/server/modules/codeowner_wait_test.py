"""
codeowner_wait_test.py
Purpose: The card names the code owner approval a PR still needs, from the files, CODEOWNERS and approvals.
         Fakes only, no network.
Run:     python3 codeowner_wait_test.py
Date:    2026-12-30
"""

from __future__ import annotations

import base64
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent, HERE.parents[1] / "lanes"):
    sys.path.insert(0, str(_p))

import codeowner_wait as cw  # noqa: E402
import live_truth  # noqa: E402
import platform_reviews as o  # noqa: E402

HEAD = "a" * 40
OWNERS = """
*                    @org/maintainers
/runbooks/           @org/team-a   # folder line
/runbooks/*/own-*   @org/team-b @org/maintainers
/docs/open/
"""


class Gh:
    def __init__(
        self,
        files,
        approvers=("me",),
        members=(("maintainers", "me"),),
        state="OPEN",
        owners=OWNERS,
    ):
        self.files, self.approvers, self.members = files, approvers, set(members)
        self.state, self.owners, self.team_error = state, owners, "gh: Not Found (HTTP 404)"
        self.at, self.missing = ".github/CODEOWNERS", "gh: Not Found (HTTP 404)"

    def __call__(self, args):
        url = args[1]
        if url == "graphql":
            nodes = [{"state": "APPROVED", "author": {"login": a}} for a in self.approvers]
            nodes.append({"state": "CHANGES_REQUESTED", "author": {"login": "critic"}})
            pr = {"state": self.state, "headRefOid": HEAD, "baseRefName": "main"}
            pr["latestOpinionatedReviews"] = {"nodes": nodes}
            return {"data": {"repository": {"pullRequest": pr}}}
        if "/files?" in url:
            page = int(url.rsplit("=", 1)[1])
            return [{"filename": f} for f in self.files[(page - 1) * 100 : page * 100]]
        if "/contents/" in url:
            if f"/contents/{self.at}?" not in url:
                raise RuntimeError(self.missing)
            return {"content": base64.b64encode(self.owners.encode()).decode()}
        slug, login = url.split("/")[3], url.split("/")[5]
        if (slug, login) in self.members:
            return {"state": "active"}
        raise RuntimeError(self.team_error)


def teams(gh):
    return [(t["label"], t["files"]) for t in cw.read(gh, "org/repo", 7)["teams"]]


class Owners(unittest.TestCase):
    def test_last_match_wins_and_replaces(self):
        rows = cw.parse(OWNERS)
        self.assertEqual(cw.owners_of("runbooks/aa/manifest.json", rows), ["@org/team-a"])
        self.assertEqual(
            cw.owners_of("runbooks/aa/own-x.ps1", rows), ["@org/team-b", "@org/maintainers"]
        )
        self.assertEqual(cw.owners_of("apps/x/deploy.json", rows), ["@org/maintainers"])
        self.assertEqual(
            cw.owners_of("docs/open/a.md", rows), [], "a line with no owner clears ownership"
        )

    def test_patterns(self):
        for pattern, path, hit in (
            ("/docs/*", "docs/a.md", True),
            ("/docs/*", "docs/sub/a.md", False),
            ("docs/", "x/docs/a.md", True),
            ("/docs/", "x/docs/a.md", False),
            ("*.js", "a/b.js", True),
            ("/a/**/z.py", "a/z.py", True),
            ("/a/**/z.py", "a/b/c/z.py", True),
            ("/a.json", "a.json", True),
            ("/a.json", "aXjson", False),
        ):
            self.assertEqual(bool(cw.owners_of(path, [(pattern, ["@x"])])), hit, (pattern, path))


class Read(unittest.TestCase):
    def test_names_the_team_my_approval_does_not_cover(self):
        # one file my approval covers, two files only the other team can approve
        got = teams(
            Gh(["runbooks/aa/README.md", "runbooks/aa/own-x.ps1", "runbooks/aa/manifest.json"])
        )
        self.assertEqual(got, [("Team A", ["runbooks/aa/README.md", "runbooks/aa/manifest.json"])])

    def test_clear_once_that_team_approves(self):
        gh = Gh(
            ["runbooks/aa/README.md"], ("me", "them"), (("maintainers", "me"), ("team-a", "them"))
        )
        self.assertEqual(teams(gh), [])

    def test_no_approval_yet_names_every_owner_group(self):
        got = teams(Gh(["apps/a.js", "runbooks/aa/own-x.ps1"], approvers=()))
        self.assertEqual([g[0] for g in got], ["Maintainers", "Team B or Maintainers"])

    def test_files_past_the_first_page_count(self):
        got = teams(Gh([f"apps/{i}.js" for i in range(100)] + ["runbooks/aa/README.md"]))
        self.assertEqual(got, [("Team A", ["runbooks/aa/README.md"])])

    def test_a_closed_pr_waits_on_nobody(self):
        self.assertEqual(teams(Gh(["runbooks/aa/README.md"], state="MERGED")), [])

    def test_a_failed_team_read_is_unknown_not_missing(self):
        gh = Gh(["runbooks/aa/README.md"])
        gh.team_error = "gh: Server Error (HTTP 502)"
        with self.assertRaises(RuntimeError):
            cw.read(gh, "org/repo", 7)

    def test_an_unreadable_codeowners_is_unknown(self):
        with self.assertRaises(RuntimeError):
            cw.read(Gh(["a"], owners=""), "org/repo", 7)

    def test_codeowners_is_found_where_the_code_host_looks(self):
        gh = Gh(["runbooks/aa/README.md"])
        gh.at = "docs/CODEOWNERS"
        self.assertEqual(teams(gh), [("Team A", ["runbooks/aa/README.md"])])

    def test_a_failed_codeowners_read_is_unknown_not_absent(self):
        gh = Gh(["runbooks/aa/README.md"])
        gh.at, gh.missing = "docs/CODEOWNERS", "gh: Server Error (HTTP 502)"
        with self.assertRaises(RuntimeError):
            cw.read(gh, "org/repo", 7)


class Card(unittest.TestCase):
    ROW = {"pr": 7, "head_sha": HEAD, "merge_error": ["merge not queued: x"]}
    WAIT = {"head": HEAD, "teams": [{"owners": ["@org/team-a"], "label": "Team A", "files": ["a"]}]}

    def wait(self, row, fact):
        with (
            mock.patch.object(live_truth, "code_owner_wait", lambda repo, pr: fact),
            mock.patch.object(o, "_repo", lambda: "org/repo"),
        ):
            return o._code_owner_wait(row)

    def test_a_refused_merge_names_the_team(self):
        self.assertEqual(self.wait(self.ROW, self.WAIT), {"teams": self.WAIT["teams"]})

    def test_the_plain_retry_card_stays_when_nothing_is_missing_or_known(self):
        self.assertIsNone(self.wait(self.ROW, None))
        self.assertIsNone(self.wait(self.ROW, {"head": HEAD, "teams": []}))
        self.assertIsNone(self.wait(self.ROW, dict(self.WAIT, head="b" * 40)))
        self.assertIsNone(self.wait(dict(self.ROW, merge_error=None), self.WAIT))


if __name__ == "__main__":
    unittest.main()
