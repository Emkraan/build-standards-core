core-ci: the title and attribution checks read the live PR text

- Fixed: `core-ci.py pr-title` and `attribution` read the pull request as it is now, the way `pr-issue` already did. They read the event payload, which is frozen when a run starts, so a PR whose title or body was corrected stayed red through every re-run until someone pushed a commit.
- Changed: the `core-pr-title` and `core-attribution` steps of `core-ci.yml` and `core-ci-reusable.yml` pass `GH_TOKEN` (the job token, `pull-requests: read`). Without a token, or when the read fails, the event payload is used as before.
- Consumers that call `core-ci.py` from their own workflow add `GH_TOKEN: ${{ github.token }}` to those two steps.
- Adoption risk: low. The rules themselves are unchanged.
