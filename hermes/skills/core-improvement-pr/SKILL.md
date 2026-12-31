---
name: core-improvement-pr
description: "Use when work on a consumer finds an improvement that belongs in the core: checks it passes the scope test, makes the change by role with no names on a branch of the core repository, runs the sanitising checks, and opens one pull request. No issue first, never a fork."
---

# Core improvement pull request

This is the upward path from a consumer to the core. The nightly files nothing by itself; when an
agent finds a shareable improvement, it opens one sanitised pull request on the core repository from
a branch on that repository. There is no issue to file and no approval to wait for: the pull request
is the proposal, and `ci`, `visual` and the review take the place of an approval step
(`CONTRIBUTING.md`, "Reporting from a consumer"). This skill is the procedure.

## Hard rules

- **A branch on the core, never a fork.** Every contributing account has write access. Push the branch
  to `origin` of your own worktree of the core. If `gh` says the push is denied, stop and ask the owner
  for write access; do not fall back to a fork, whose CI waits for a maintainer and which is not
  part of the flow.
- **No issue for an improvement.** Do not open an issue to propose a change.
- **The core is public.** The branch name, commits, pull request title and body, and every comment
  carry no repo, app, host, address, employer, person, account, tenant, plan, path, token or key.
  Describe each thing by its role (product app, local ops center, multi-module shell, hub, agent
  home). Numbers go in as ratios, deltas or before-and-after pairs.
- **Plain ASCII.** No em or en dashes, curly quotes, NBSP or arrows.
- **Never invent data.** Every claim comes from a command you ran or code you read. What you could
  not check is written as `not checked: <reason>`.
- **One improvement per pull request.** Search first and add your evidence to an open pull request
  that already covers it instead of opening a second one.
- **Sensitive paths are the owner's.** A change under `.github/workflows/`, `checks/` or
  `templates/overlay/scripts/` is opened as usual but is merged only by the owner.

## 1. Does it belong in the core?

Apply the test in `CONTRIBUTING.md` ("Does it belong in the core?"): it would help another
consumer's agent that knows nothing about this machine, and it carries no name, path or value of
this estate. Either answer no: keep it local and stop. Also confirm the code lives in the core before planning a core PR: search the core clone for the module or symbol (`git grep`). The Hermes agent runtime (session store, gateway, cron scheduler) is an upstream project checked out under the Hermes home, not the core, so a defect there is logged through the backlog front door, not opened here. And re-measure the cost on the live machine after any local fix: when the problem has dropped to noise (a profiler share well under one percent), withdraw the improvement and say so instead of building it. A rule that names a tool, host, tenant or
app becomes core material only once that name is a parameter with this case as one value.

## 2. Prepare

1. Core clone: the one the nightly pulls (the `core` key in
   `~/.config/build-standards-core/consumer.json`, else `~/GitHub/build-standards-core`). Never edit
   it; make your own worktree from it on a new branch cut from the current `origin/main`:
   `git fetch origin main && git worktree add <path> origin/main -b <role-words-branch>`.
   The core repository is the `core_repo` key in the same file, or `$CORE_REPO`; call it `$CORE`.
   Enable the hook there: `git config core.hooksPath checks/hooks`, and commit with a GitHub noreply email.
2. Scratch directory outside every repo, for example `mktemp -d` under the user's cache. The pull
   request description (`pr.md`) goes there.
3. Look for an open pull request:
   `gh pr list -R "$CORE" --state open --search "<two or three role words>" --json number,title,url -L 20`.
   When one covers the improvement, add your evidence as a comment on it (checked the same way as the
   description, step 5) and stop.

## 3. Make the change

Porting a feature built on a consumer: the core usually carries its own, structurally different copy of the same module (config-driven, other helpers, other formatting), so run `git apply --check` on the consumer diff in the core worktree first. When it fails, port by hand piece by piece (backend, routes, tests, page, styles, docs) against the core's own tests and linters, and keep the consumer wording out (names, tickets, tenant). One sub-session per port keeps the consumer PR moving meanwhile.

Decide the tier of every piece before writing it, because the core serves consumers that lack the source consumer's systems and roles: (1) core, always on, needs no outside system. (2) A parameter, a value in the consumer's params file (repo list, ticket key pattern, protected branches, category lists). (3) An optional module or slot, code for an integration the core does not know (work tracker, code host, freeze source, change approvals, runtime or cron host, phone, docs home), behind a core interface with a null adapter. Read the core design doc's slot section and its optional-module registrar first and reuse them, never invent a second switch. A consumer opts in by a setting or a provider path (`path/to/file.py:Class`), and an off piece registers no route, adds no page and creates no file. Split a consumer-specific feature: the generic engine goes to the core behind the slot or parameter, the consumer adapter stays in the consumer repo. Prove both states in tests (piece off: route absent and page hidden, piece on: a fixture adapter). An outward act always goes through the core writer with a dry run and a read back, and a slot never writes state files itself.

Follow `CONTRIBUTING.md` for the change itself: agnostic (a value that is only ever this machine's
becomes a parameter with a documented default), one change fragment `changelog.d/YYYY-MM-DD-<slug>.md` in the same
pull request (never edit `CHANGELOG.md`, the fold writes it after the merge), Conventional Commits. Merge `origin/main` in before you push, never rebase.

## 4. Describe it

Write `pr.md` with these parts, in order:

1. **What.** One paragraph: the improvement, in the core's terms (which doc, rule, script, skill or
   part it changes).
2. **Why.** What went wrong or was slower without it, as seen on the consumer, described by role.
3. **Evidence.** Commands run and their result, code read (by role and relative path inside the core
   or a generic file name), before-and-after ratios.
4. **Adoption risk.** What another consumer would notice when it takes the change: none, low
   (visual only), medium (behaviour changes, no data loss) or high (a feature stops working).
5. **Adopted, adapted, rejected.** When the change comes from a source repo, which parts were adopted,
   adapted or rejected, by role and never by name.
6. **Issue outcome.** Exactly one of `Closes #N`, `Refs #N` with a `Remaining:` line, or
   `No issue: <reason>`. An improvement with no existing issue uses `No issue:`.

The title is a Conventional Commit line, a short plain sentence of what changes, by role.

## 5. Check, then open

1. From your worktree of the core:
   - `python3 checks/check-sanitised.py --file <scratch>/pr.md`
   - `python3 checks/check-consumer-neutral.py --file <scratch>/pr.md`
   - plain ASCII: `python3 -c "import sys; d=open(sys.argv[1],'rb').read(); sys.exit(any(b>127 for b in d))" <scratch>/pr.md`
   - the pre-merge set in `CONSUMING.md` section 13.

   Fix every hit and run all again. Do not open the pull request until all pass. Check the title the
   same way (write it to a file first). Every comment you post later is checked the same way.
2. Push the branch to `origin` and open it: `gh pr create -R "$CORE" --title "<title>" --body-file <scratch>/pr.md`.
3. Verify: `gh pr view <n> -R "$CORE" --json title,body,headRepositoryOwner` matches the checked file and
   the head repository is the core itself, not a fork.
4. Answer with the pull request URL. Drive it until it merges: fix a red check, merge `origin/main` when
   behind, and answer review comments.

## 6. Driving several open pull requests

- **Run `check-changelog` after committing.** It reads committed changes only, so a run before the commit reports `0 content file(s)` and passes while CI fails. Docs-only changes under the plans or design folders still need an entry.
- **One fragment per pull request, never `CHANGELOG.md`.** Each pull request adds only its own file under `changelog.d/`, so open pull requests never conflict on the change log and the fold gives each entry its version after the merge. Validate the folder with `python3 checks/fold-fragments.py --check`.
- **Merge with a plain message.** `git merge --no-commit --no-ff origin/main`, resolve, then `git commit -m "Merge main into <branch>"`. The default message carries a `# Conflicts:` block with tabs that the AI review quotes back as non-ASCII. Amending a merge commit on your own unmerged branch and `--force-with-lease` is fine.
- **`ci` fails with `<version> is a tag with no heading`:** the core released after the branch was cut, so the branch lacks that changelog heading. It is not a code failure and a rerun cannot fix it. Merge `origin/main` in, run `python3 checks/check-changelog-versions.py`, then push. Editing the pull request body also re-runs `ci`, so a green head can turn red this way with no new commit.
- **Re-read the description after adding fixes to an open pull request.** A "Not changed" line that a later commit made false misleads the approver.
- **A generated table must be regenerated after every merge of main** (its test says so). Check the generator after each merge, since another pull request may add a setting.
- **The AI review check is noisy.** It reviews the diff in chunks and has claimed en dashes in ASCII-clean files, a missing `Remaining:` line that was present, and routes that were already on main. Verify each claim against the diff (`git diff origin/main`, a non-ASCII byte count, the body file) and fix only what is real. It re-runs only on a new commit (a check-run `rerequest` call is accepted but starts nothing), and only an owner approval on the exact head commit overrides it, so stop pushing once the diff is verified clean and report the head commit to approve. Read its reasons on every run, since a later run can raise a fair point the first one did not. Product names as default values are such a point: use a neutral default in new code, and when the names are already the core's shipped defaults, give the owner both choices (override, or neutral defaults that rename pages for consumers who set nothing).
- **The lanes suite needs a background run.** `/usr/bin/python3 -m unittest tests.test_opscenter_lanes` takes about 250 seconds on a quiet Mac and over 500 under load, so a foreground call with a 280 second limit times out (exit 124). Start it as a background process with notify. Compare timings only back to back at a similar load average, never across sessions.
- **Prove a failure path by injecting inside the function the script exits through.** A line appended after `sys.exit(main())` never runs, so the run reports OK and proves nothing. Edit `main()` to print the FAIL line and return 1, run the entry point, then restore the file.
- **Suspect shared state when a test passes alone and fails in CI.** The suite runs test modules together in one process, so a module that assigns to a shared object (for example `time.sleep = lambda s: None`) changes it for every other test, and a polling loop then ends at once. Grep the test tree for such assignments and replace them with `mock.patch.object` plus `addCleanup`. In your own tests, wait on a real signal (a queue or event with a timeout) instead of sleep polling, and capture logs per server object instead of through stderr or a module global. Prove it by running the test class in several threads at once and again with `time.sleep` stubbed out.
- **Save the AI review's failure text the moment it fails.** An owner approval rewrites the check summary to "owner approved", so the original reasons can no longer be read from the API. Read it with `gh api repos/<core>/commits/<head>/check-runs` before the approval and keep it in the scratch directory if the failure may become evidence on an issue.
- **Date the evidence against the reviewer deploy.** Only a review that started after the deploy note counts as proof of the updated reviewer. Its guard covers characters, backticked routes or files, and the issue outcome line. A claim that a term is organisation specific, that a changelog entry is missing from one chunk, or what the title and description contain is not covered yet.
- **Do not stack unverified claims in the description.** Name what was checked and what was not, and keep the `Remaining:` line.
- **Answer a fair review concern in the description, not by guessing at the bot.** When the AI review objects to behaviour the body never explains (date or time logic, a generated name, why a destructive option is safe), add a short "Notes for review" section that states the rule and the test that pins it. Editing the body does not re-run the check, so say in the report that it still shows the old verdict until a new commit or an owner approval on the head.
- **Rerun a hung or failed run only after the cancel has landed.** `gh run cancel` is asynchronous: a `gh run rerun` issued seconds later gets cancelled with it and the run ends `cancelled`. Poll `gh run view <id> --json status` until `completed`, then rerun, then confirm the new attempt is `in_progress`.

## 7. Making a consumer repo complete for the core's owner

When the person who ports a consumer into the core must be able to build from the consumer repo alone, three things have to be true, and each ships as its own small PR:

1. **Mirror drift is zero.** Diff every live folder an export job copies against its repo mirror (`diff -rq <live> <repo path>`, ignoring caches and backups). Mirror what is missing, never what no longer exists, and list stale references to deleted files instead of editing them in the same PR. Run the repo lint on the mirrored copy only, since an auto-fixing linter rewrites live files in place. Read the diff afterwards.
2. **Everything deliberately kept out of the repo has a synthetic sample.** Write samples by hand from the schema, never copy live state and then scrub it. Cover state trees, config and env examples (variable names only), job lists and generated data bundles (run the real generator on the samples). Add a guard test that fails when a sample resembles real data, a boot test that starts the app from the samples alone, and a docs page that says what is not sampled and why (credentials, per-machine pairing material, caches, private per-person content). Re-scan the samples yourself for real names, tenant ids, GUIDs and tokens, because a worker's own scan reports only what its patterns knew.
3. **A drift audit against the core exists in the repo** (pages, server modules, gates, tests, routes, with counts, what must stay consumer-only, and a port order), so the owner starts from a ranked list. Foundation layers that make many pages differ (a shared chrome or design layer) go first.

4. **A written handoff and a lockstep rule exist.** Put the handoff in the consumer repo docs (end state, the optional-or-slot rule with a table of consumer-only pieces and their neutral core carrier, the port method, the core PR rules, what the porter cannot reach and so must mark `not checked: needs the consumer system`, what is not yet audited, definition of done, decisions already taken), open a work-list issue assigned to the porter with the audit port order as a checklist (one core PR per box, URL commented under the box), and add a PR-body declaration gate so every later consumer change states `ported`, `owed` (merge opens an issue for the porter) or `not applicable - <reason>`. Record the owner's decisions in both the doc and the issue the same turn. A copy of the handoff on a shared drop folder is for the owner only, the repo copy is what the porter reads.

   When the porter is an agent session that must run unattended, also write a session start bootstrap (a second doc beside the handoff, same two copies). It carries: the instruction to run end to end without waiting on the owner and to keep moving after a PR opens (stack on unmerged branches, one in-place "Awaiting approval" comment on the work-list issue for anything only the owner can clear), a phase 0 (permanent clones, worktrees only, its own goal file in its own repo, boot the source from the samples, inventory the porter's own consumer systems in its own repo and never in a core PR), a phase 1 port order, a phase 2 that makes the porter's own consumer consume the core (register as a consumer, run the core app beside the old one on a read-only snapshot, diff, cut over with a written rollback, own adapters only for systems it has), the slot map table (core carrier, what the source consumer keeps, what the porter decides), boundaries, a measurable definition of done (parity screenshots, both drift audits re-run, gate left on), and a required final report. State what you do not know about the porter's consumer and make the bootstrap discover it. When the drop folder is a network share, confirm it is mounted before writing and never touch files there that another job owns.

   Run the consumer repo's own pull request preflight with the real number once the pull request exists. A preflight that guesses the next number from the open list reports a false failure for a changelog entry written with the real number.

Check the collaborator list with `gh api repos/<repo>/collaborators --jq '.[]|[.login,.permissions.push]'` before claiming a repo was shared. Report plainly that nothing was changed when access already existed.
