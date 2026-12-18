# Contributing

- Conventional Commits for every commit and PR title (`docs:`, `feat:`, `fix:`, `ci:`, `chore:`).
- No attribution to any tool or assistant in commits, PR text or files.
- Plain ASCII in every file: no em or en dashes, curly quotes, NBSP or arrows. Use `-`, `->`, `'`, `"`.
- The standards here are the source of truth. Never write that an app's code outranks a doc.
- One topic per doc. Link between docs with relative links; `check-links.py` verifies them.
- Agnostic only. `checks/denylist.sha256` (hashed, so it names nothing) and each contributor's
  private denylist hold terms that must never appear. Add a new source's names to your private denylist before contributing from it. No real email
  addresses in files.
- Only noreply author emails land in history (pr-review-and-merge.md 1.18). No account setting is
  required: `merge-pr.py` builds the squash commit with the noreply author and merges it with `--rebase`.
- Merge with `python3 templates/overlay/scripts/merge-pr.py <n>`: it builds the squash commit with the
  noreply author, pushes it to the branch, waits for the checks and merges it with `--rebase`, then reads
  the merge commit back and, on a leak, prints the exact recovery (an owner-approved history rewrite)
  and exits non-zero.
- Commit with a GitHub noreply email (`check-authors.py` fails anything else) and enable the hook:
  `git config core.hooksPath checks/hooks`. The hook refuses a `user.email` that is not a noreply address,
  runs `check-sanitised.py` and `check-consumer-neutral.py` in diff mode (`--staged`: only the lines the
  commit adds), and runs `check-ascii.py` and `check-links.py`. CI runs the first two
  as `--diff <base commit>` over the pull request's added lines, so a commit made with
  `--no-verify` is caught there; a hit already in a historical file (a changelog entry) is not the
  change's to fix. Run with no argument they check the whole tree, which is what the weekly sweep
  (`sweep.yml`) does.
- Run the tests CI runs with `scripts/test-local.sh` (`--python` or `--app` for one half; the app's packages install from
  `package-lock.json` on the first run). The Python modules run in parallel, about two minutes in all. The pre-push hook runs
  `scripts/preflight.sh`: the lint, then `scripts/test-local.sh --pre-push` from its `extra_checks`, which runs each half only when the diff
  against `origin/main` touches it (a diff of only text, change fragments and app files skips the Python suite). The tests ignore
  this machine's global git settings (`tests/support.py` and the script), so a hooks directory or a signing key of yours
  cannot fail them.
- Every change to a standard needs a change fragment, `changelog.d/YYYY-MM-DD-<slug>.md` dated that day
  (format in `changelog.d/README.md`); `check-changelog.py` fails a pull request that touches shipped
  content without one. Never edit `CHANGELOG.md`, `opscenter/SETTINGS.md` or add a numbered `### 12.N`
  section to `opscenter/DESIGN.md`: only the fold writes them, so two pull requests never touch the same
  line and any number can be open and merge in any order (fleet rule "Shared append-only files"). A new
  design section is `opscenter/design.d/<slug>.md` starting `### <title>` with no number. After a merge
  `fold.yml` runs `checks/fold-fragments.py`, which gives each fragment the next version above every tag,
  writes the entries at the top of `CHANGELOG.md`, numbers the design sections, regenerates the settings
  table and opens one bot pull request from `bot/fold`. Issue references in a fragment are bare numbers
  (`#101`), never owner-qualified URLs: consumers mirror the changelog, and a URL carries this repo's owner
  into theirs. Never tag by hand: when the fold pull request merges, `release.yml` creates the annotated tag
  `vX.Y.Z` on the merge commit for every new entry, each with a GitHub Release whose notes are that entry,
  then calls `gallery-release.yml` for each tag (a tag or release made with the workflow token starts no
  other workflow, so the call is explicit) to attach the kit gallery. An existing tag is never moved, and a
  mismatch fails the run.
- Rewrite documents in full. Never leave placeholder prose that stands in for removed content
  (a parenthesised claim that the other sections are unchanged, wrapped in ellipses); that is how
  a fuzzy edit silently clobbers a document. `check-placeholders.py` fails the build on it.
- Shared Hermes skills are named `core-<name>` and live in `hermes/skills/`. Any shareable improvement
  found in a consumer comes back here in the same piece of work (`hermes/README.md` section 4).
- Do not force-push `main`. Changes land by pull request.
- Repository secrets: `MERGE_APP_PRIVATE_KEY` (with the variable `MERGE_APP_ID`) is the private key of the
  GitHub App the merge workflow `automerge.yml` signs in as. `DEPLOY_APP_PRIVATE_KEY` (with the variable
  `DEPLOY_APP_ID`) is the deploy App key that `fold.yml` uses. They are the only secrets the workflows read; the
  built-in `GITHUB_TOKEN` is the rest. `repo_checks.py` (RC010) fails a workflow secret named nowhere in the docs.
- Declare the issue outcome in every pull request body: `Closes #N` when the change finishes the issue,
  `Refs #N` when it only moves it, or `No issue: <reason>` when there is none.
- Authority: the repo owner is the final say on every standard, and every consumer account is that
  same person. Pull requests here come from consumers (the upward path below): the consumer's agent
  branches on this repo and opens the pull request directly, with no issue and no approval step first, and it
  merges once `ci` and `visual` pass; no second reviewer is required. The checks and
  the merge rule below take the place of review. Do not wait for another account to act, and do not
  leave a shareable improvement in a consumer: open a pull request for it.
- Where the pull request comes from: always a branch on this repo, never a fork. Every contributing
  account has write access, so `checks`, `visual` and `automerge` start on their own. An account without
  write access asks the owner for it and does not open a fork pull request: GitHub holds a fork's first
  workflow runs until a maintainer approves them, `merge-pr.py` cannot rewrite a fork's branch, and a fork
  run has no secrets, so its own `automerge` run fails and leaves the pull request `UNSTABLE`. A fork pull
  request that does arrive is read before its runs are approved, and one that changes `.github/workflows/`,
  `checks/` or `templates/overlay/scripts/` needs the owner's say. Access is granted per repository: write
  here is never a reason to widen anything on another repo.
- Review: Eir reviews every pull request from a contributing account and posts the check run `eir-review`
  on the head commit. It is read by a local model only, in chunks of any size, with the pull request text
  treated as data. A change under `.github/workflows/`, `checks/` or `templates/overlay/scripts/`, a
  binary file, or a file list GitHub cannot return in full fails the check with "owner review needed"
  without a model call. Any other failure carries its reasons in the check summary and in one pull
  request comment; pushing a new commit starts a fresh review. An error or an unavailable model leaves
  the check pending, never passed. The owner overrides any failure by approving the pull request on
  GitHub at its current head commit. Pull requests from the owner, Renovate and the Claudius App pass
  through without a model. Eir never pages anyone about a review.
- Never rebase. Work from a branch cut from the current `origin/main`, in your own worktree, and
  bring in what landed since with a merge: `git fetch origin main` then `git merge FETCH_HEAD`, before
  you push and again before you merge, then re-run the checks. Never resolve a conflict by taking your
  whole side of a file, and never overwrite a file from a stale copy; read what landed on `main` since
  you branched and keep it. A change never carries a version: the fold assigns it after the merge, so
  there is nothing to renumber. Never force-push. Squash merge so one change is one commit.
- Category survey: contributions are not only per source. When the Hermes docs, its plugin catalog, a
  consumer's setup or an audit shows a class of tooling or setting that no doc covers, it gets a
  decision here (`hermes/tools.json` and `hermes/configurations.md` for Hermes) even if no source
  wrote it up.
- Adoption rule: a source rule is adopted if it is generic, adapted if it is generic once a business
  name or platform is parameterised, and rejected if it only makes sense inside one business. The
  pull request description states the decision (adopt, adapt or reject) for each rule; provenance is
  kept with the contributing account, never in this repo.

## Reporting from a consumer

A consumer improves the core by opening a pull request on it. Work moves between a build and this repo
through one channel in each direction: down, the nightly's overlay pull request or direct apply; up, a
pull request from a branch on this repository. There is no issue step: the owner no longer approves an
item before the pull request exists, because the pull request, its evidence and its checks are the
proposal. The nightly files nothing upward by itself (its optional `report_repo` sections are off by
default and private, CONSUMING.md section 7). When a consumer's agent finds a shareable improvement, it
branches from the current `origin/main`, makes the change agnostic, and opens the pull request describing it
by role. A pull request the review rejects is closed with the reason; the owner can overrule.

**Opening the pull request.** The shared Hermes skill `core-improvement-pr`
([hermes/skills/core-improvement-pr/SKILL.md](hermes/skills/core-improvement-pr/SKILL.md)) is the
procedure; the one-line command is in [CONSUMING.md](CONSUMING.md) section 7. An agent without Hermes follows
the same file by hand. One improvement per pull request: search the open pull requests first and add
evidence to one that already covers it.

**What the pull request holds.** Its description gives what changes in the core, why (what went wrong or
was slower without it on the consumer), the evidence (commands run, code read, before-and-after ratios),
the change with any machine-only value as a parameter, the adoption risk for other consumers, and which
parts were adopted, adapted or rejected. A claim that could not be checked is written as "not checked"
with the reason; a pull request never estimates.

**Does it belong in the core?** "Contribute back every shareable improvement" and
"machine-specific things stay local" collide the moment a real improvement is half one and
half the other. The test:

> Would this help another consumer's agent that knows nothing about your machine, carrying
> no name, path or value that belongs to your estate? Both yes: propose it. Either no: keep
> it local, and if it is the core's rule that is wrong, open a pull request for the
> difference instead.

Parameterise before proposing. A rule that names your tool, host, tenant or app is local by
default; it becomes core material once the name is a parameter with your case as one value
(the way `CORE_REPO` and `standards-local/parameters.md` turned one machine's setup and one
business's values into generic rules). A value that is only ever yours belongs in
`standards-local/parameters.md` or the machine-local `consumer.json`, never in a shipped
file.

**Sanitising.** This repository is public, so a pull request (branch name, commits, description and comments) carries no repo, app, host, address,
employer, person, account, tenant, plan, path, token or key. Repos and apps are named by role only
(product app, local ops center, multi-module shell, hub, agent home). Measured numbers go in as
ratios, deltas or before-and-after pairs, not absolutes: a count that only your estate has is a
name (the core-status rule counts are the core's own rules and go in as they are). A screenshot is
rarely needed; when one is, it carries layout only, scrubbed with `checks/redact_page.js` and
checked by eye. Check the description file before opening the pull request, from the core clone: `python3
checks/check-sanitised.py --file <draft>`, `python3 checks/check-consumer-neutral.py --file
<draft>`, and confirm it is plain ASCII; post only what passes. The checks see only the file given
to them, so the title and every comment are checked the same way before they are posted. CI also
checks the pull request's added lines.

**When the core took something from your repo.** The provenance stays with your account, and the pull
request description records what was adopted, adapted or rejected. It is not a subscription. The core
does not pull your repo's later changes, and your repo is not exempt from the core. Both directions run
through this repo like any other consumer's: your repo's later changes arrive as one pull request per change with its evidence, from a branch
on this repo; a wrong core copy of a contributed design is fixed through a pull request, not a direct write.
