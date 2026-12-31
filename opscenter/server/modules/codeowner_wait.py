"""
codeowner_wait.py
Purpose: Name the code owner approval a pull request still waits on. The code host only says "Waiting on code
         owner review from <team>" when an enqueue is refused, and a retry can never clear that, so the
         card has to say which team, for which files. The answer is worked out from CODEOWNERS on the
         base branch (the last matching line wins), the changed files, and who has approved.
         Read only. Any read that fails or any owner that cannot be resolved raises, so the caller
         reports unknown and keeps the plain Retry merge card.
Date:    2026-12-30
"""

from __future__ import annotations

import base64
import re

FILE_PAGES = 30
# The places the code host looks, in its order. The first file found is the one that counts.
LOCATIONS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
_REVIEWS_QUERY = (
    "query($owner:String!,$name:String!,$n:Int!){repository(owner:$owner,name:$name){pullRequest(number:$n)"
    "{state headRefOid baseRefName latestOpinionatedReviews(first:100,writersOnly:true)"
    "{nodes{state author{login}}}}}}"
)


def parse(text):
    """[(pattern, [owner, ...])] in file order. A line with no owner clears ownership, so it is kept."""
    rows = []
    for raw in str(text or "").splitlines():
        parts = raw.split("#", 1)[0].split()
        if parts:
            rows.append((parts[0], parts[1:]))
    return rows


def _regex(pattern):
    body = pattern.strip("/")
    anchored = pattern.startswith("/") or "/" in body
    out, i = "", 0
    while i < len(body):
        if body.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif body.startswith("**", i):
            out, i = out + ".*", i + 2
        elif body[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif body[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(body[i]), i + 1
    if pattern.endswith("/"):
        tail = "/.*"
    elif body.endswith("/*"):
        tail = ""  # docs/* is the files directly in docs, not the ones below it
    else:
        tail = "(?:/.*)?"
    return re.compile(("" if anchored else "(?:.*/)?") + out + tail)


def owners_of(path, rows):
    """Owners of one path. The last matching line wins, it does not add to earlier ones."""
    found = []
    for pattern, owners in rows:
        if _regex(pattern).fullmatch(path):
            found = owners
    return found


def _label(owner):
    name = owner.lstrip("@")
    if "/" not in name:
        return name
    return name.split("/", 1)[1].replace("-", " ").title()


def _is_member(gh, owner, login):
    org, slug = owner.lstrip("@").split("/", 1)
    try:
        got = gh(["api", f"orgs/{org}/teams/{slug}/memberships/{login}"]) or {}
    except RuntimeError as e:
        if "HTTP 404" in str(e):
            return False
        raise
    return got.get("state") == "active"


def _codeowners(gh, repo, ref):
    for path in LOCATIONS:
        try:
            blob = gh(["api", f"repos/{repo}/contents/{path}?ref={ref}"]) or {}
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                continue
            raise
        return base64.b64decode(blob.get("content") or "").decode("utf-8")
    return ""


def read(gh, repo, pr):
    """{head, teams: [{owners, label, files}]} where teams is every owner group with no approval yet.
    gh(args) returns parsed JSON and raises RuntimeError with GitHub's message."""
    org, name = repo.split("/", 1)
    pr = int(pr)
    got = gh(
        [
            "api",
            "graphql",
            "-f",
            f"query={_REVIEWS_QUERY}",
            "-f",
            f"owner={org}",
            "-f",
            f"name={name}",
            "-F",
            f"n={pr}",
        ]
    )
    node = (((got or {}).get("data") or {}).get("repository") or {}).get("pullRequest")
    if not node:
        raise RuntimeError(f"PR #{pr} was not readable")
    if node.get("state") != "OPEN":
        return {"head": node.get("headRefOid"), "teams": []}
    reviews = (node.get("latestOpinionatedReviews") or {}).get("nodes") or []
    approvers = [
        ((r.get("author") or {}).get("login") or "").lower()
        for r in reviews
        if r.get("state") == "APPROVED"
    ]
    approvers = [a for a in approvers if a]

    files = []
    for page in range(1, FILE_PAGES + 1):
        rows = gh(["api", f"repos/{repo}/pulls/{pr}/files?per_page=100&page={page}"]) or []
        files += [r["filename"] for r in rows]
        if len(rows) < 100:
            break
    rules = parse(_codeowners(gh, repo, node.get("baseRefName") or "main"))
    if not files or not rules:
        raise RuntimeError(f"PR #{pr}: no changed files or no CODEOWNERS to read")

    groups = {}
    for path in files:
        owners = tuple(owners_of(path, rules))
        if owners:
            groups.setdefault(owners, []).append(path)
    seen = {}

    def approved(owner):
        if "/" not in owner:
            if not owner.startswith("@"):
                raise RuntimeError(f"cannot match code owner {owner} to a GitHub login")
            return owner[1:].lower() in approvers
        for login in approvers:
            if (owner, login) not in seen:
                seen[(owner, login)] = _is_member(gh, owner, login)
            if seen[(owner, login)]:
                return True
        return False

    teams = [
        {"owners": list(owners), "label": " or ".join(_label(o) for o in owners), "files": paths}
        for owners, paths in groups.items()
        if not any(approved(o) for o in owners)
    ]
    return {"head": node.get("headRefOid"), "teams": teams}
