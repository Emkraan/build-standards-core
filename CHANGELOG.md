# Changelog

## 2026-12-31 (v2.230.0, sessions: archive again, and check our calls into the agent after an update)

- Fixed: finished auto-fix sessions are archived again, and the session-children plugin hides and
  archives again. An agent update had removed the methods both called, and the failure was swallowed.
- Changed: the merge lane reports a failing archive once per distinct error.
- Added: `hermes/after-update/hermes_api_check.py`, which finds calls into the agent that no longer exist,
  and the opt in `api_check` setting that runs it after each agent update.
- Adoption risk: low. The check is off until the after-update settings file asks for it.
## 2026-12-31 (v2.229.0, hermes: the after-update step restarts a named service that predates its files, never a busy one)

- Added: `hermes/after-update/hermes_after_update.py` restarts the launchd services the operator names (`HERMES_AFTER_UPDATE_SERVICES` or `services` in `<agent home>/scripts/after-update.json`) once the step is in place, when a service started before the newest of the files the operator names (`HERMES_AFTER_UPDATE_PATCHED_FILES` or `patched_files`) and serves no open connection. A busy service, an unreadable process list, connection listing or start time, a failed restart, a service that does not return with a new process id and a setting that cannot be used are `attention` with the reason, looked at again on the next run, and `ok` once the service is idle.
- Added: `hermes_after_update.py services [--since EPOCH]` runs only that part (exit 0 nothing to do or restarted, 3 left alone because busy, 1 not judged or not restarted, 2 bad argument).
- Added: 24 tests in `tests/test_after_update.py` against stand-ins for the platform tools, each guard checked by removing it. Docs in `hermes/after-update/README.md`, `hermes/configurations.md` section 22 and `hermes/README.md`.
- Adoption risk: none for a consumer that names no service. The step reads one optional settings file and does nothing else.
## 2026-12-31 (v2.228.0, ops center: the agent update card drops a check made before the last update)

- Fixed: after an update the card went on showing the check made before it, up to 6 hours, so it still offered the release that had just been installed. The button accepted it and the watch kept its item open. `modules/agent_update.py` now records the installed version and the checkout commit each check was made against, drops the verdict when either changed or when it is older than the last update, and starts a new check.
- Added: `check_discarded` on `GET /api/agent-update`, the reason a verdict was dropped, and tests for the card, the button and the watch.
- Adoption risk: low. It reads `HERMES_UPDATE_CHECKOUT`, the setting `hermes/after-update` already uses. With the card off nothing changes.
## 2026-12-31 (v2.227.0, ops center: a record of every chat approval answered from the Action Center)

- Added: with chat approvals on, each answer sent from the Action Center adds one line to a private history in the plugin folder (mode 0600, newest 500 kept): when, what was asked, what was chosen, which chat, how it ended and where it came from (this computer or another device). The panel shows the last 24 hours in a collapsed "Answered here" row, and `GET /api/chat-approvals` carries them as `recent` and `record_problem`.
- Added: the route request carries the peer address, so a write route can say where a call came from. The origin is read from the connection, never from a header.
- A password, secret or code prompt, a request that is no longer waiting and a request that changed after it was shown are stored with no text. A line that cannot be written never undoes the answer, and a record that cannot be read is a problem on the page, never an empty history.
- It is a history only, not evidence: an answer given in a chat is not in it. The work feed does not read it, and with chat approvals off nothing is created.
- Adoption risk: low. A consumer that does not turn chat approvals on sees no change. One that does sees one new row and one new file.
## 2026-12-31 (v2.226.0, hermes: the after-update record clears once the step is in place)

- Fixed: `hermes/after-update/hermes_after_update.py` left its record at `attention` after the step had been put right by hand, because a run that found everything in place wrote nothing. That run now turns the record `ok` once and is quiet again after that.
- Added: a test in `tests/test_after_update.py` for a failed step that is later found in place.
- Adoption risk: none. A consumer with no record at `attention` sees no change.
## 2026-12-31 (v2.225.0, ops center: an optional card that shows and runs the agent runtime update)

- Added: an Agent update item on the Host and access page. It shows the installed version, whether an update is available (cached, refreshed by a detached job, and a failed check shows as failed, never as up to date), whether the local customisation is in place (only when `OPSCENTER_AGENT_UPDATE_PATCH_CHECK` is set) and the last after-update record.
- Added: an Update button that asks a confirm, is refused while another update, a restart or a compaction runs, and is refused while anything is running unless a second confirm sends `anyway`. The update runs detached and the card shows its log and exit result.
- Added: `agent_update_watch.py sync` raises Action Center items for an available update and for a missing customisation on 2 refreshes in a row. They close themselves and nothing starts an update.
- Added: `OPSCENTER_AGENT_UPDATE` (off by default) and the settings listed in `modules/agent_update.py`, with tests in `agent_update_test.py`, `agent_update_watch_test.py`, `optional_test.py` and `tests/agentUpdateSlot.test.mjs`.
- Adoption risk: low. With the flag off there is no route, no page and no file, so a consumer sees no change.
## 2026-12-31 (v2.224.0, hermes: an opt-in step that runs the operator's own customisation right after an agent update)

- Added: `hermes/after-update/hermes_after_update.py`. It waits while the update marker in the agent home is held by a live process (the desktop app's update button and a terminal `hermes update --keep-stash` hold the same marker), then runs a check and apply command pair or a hook script the operator supplies, before the app relaunches. It writes a small status record and prints nothing unless it acted. With nothing supplied it does nothing.
- Added: a launchd agent template that runs it every 60 seconds, so one run can hold across a whole update, and `apply_setup.py --after-update`, `setup.py --after-update` and `apply.after_update` (off by default) to install and keep it current. The nightly never installs it unless the key is on.
- Added: `tests/test_after_update.py`, `hermes/after-update/README.md`, a section 22 in `hermes/configurations.md`, and the new step in `CONSUMING.md` and `hermes/README.md`.
- Failure behaviour: a check that cannot tell, an apply that fails or a command that hangs is recorded as attention once per install commit, never silently passed. A marker left by a dead process is ignored.
- Adoption risk: none until a consumer turns `apply.after_update` on and supplies a step. The scheduler is a per-user launchd agent, so nothing runs while the machine is asleep or logged out.
## 2026-12-31 (v2.223.0, ops center: an optional card that reboots the host)

- Added: a second card on the runtime page reboots the whole host. It shows only when the restart script exposes `reboot(note, who)` and `reboot_info()`. The confirm lists what stops and needs typed text, which the server checks again.
- A reason in `blocked` hides the button and refuses the request with a 409.
- Adoption risk: low. A host whose script does not offer it sees no change.
## 2026-12-31 (v2.222.0, ops center: the restart card says when restart is not set up)

- Fixed: with no restart script configured, the Hermes engine card read "running" and offered restart buttons that could only answer 501. It now reads "restart not set up", says where the setup is described and shows no buttons. A script that cannot be read shows its error the same way.
- Adoption risk: low. A host with a working restart script sees no change.
## 2026-12-31 (v2.221.0, opscenter: an optional panel answers what a chat waits on from the Action Center)

- Added: the optional `chat-approvals` agent plugin (`hermes/plugins/chat-approvals`). Each agent process that enables it writes what it waits on, a command approval, a question, or a password, secret or code prompt (listed by kind only), and applies one answer to its own request. A command can only be approved once or denied. Passwords, secrets and codes are linked and never read or answered. Command and question text is redacted, or withheld when the redactor is missing.
- Added: a pre-tool guard in the plugin that refuses an agent tool call touching the answers folder or the answer route, so a chat does not answer its own approval. It is a guard against a mistake or an instruction, not a security boundary, and the doc states what a process of the same user can still do.
- Added: `server/modules/chat_approvals.py` and its slot `server/slots/chat_approvals.py`. A consumer that sets `OPSCENTER_CHAT_APPROVALS` gets `GET /api/chat-approvals`, `POST /api/chat-approvals/answer`, an `approvals` lane in the work feed, and a Waiting on me in chats panel on the Action Center. The list is never cached, an answer names one request and the digest of what was shown, expires, is applied once, and a request that is gone is reported gone.
- Added: an optional provider, `OPSCENTER_APPROVALS_PROVIDER`, for chat titles and for app cards (review, choice, checklist, form) with a way to send the answer into their chat. With no provider the list holds command approvals and questions only, the card module is never imported and nothing errors.
- Added: tests in `server/modules/chat_approvals_test.py`, `server/optional_test.py`, `tests/test_chat_approvals_plugin.py` and `app/tests/chatApprovals.test.mjs`, a doc `hermes/chat-approvals.md`, and a section 21 in `hermes/configurations.md`. The settings table is regenerated by the fold.
- Failure behaviour: a source that cannot be read, a stale or unknown file and a provider that raises are reported, and "nothing is waiting" is said only when a process is reporting and every source was read.
- Adoption risk: none until a consumer copies and enables the plugin and sets the flag. The plugin is not listed in `hermes/tools.json`, so `apply_setup.py` does not install it, and the work feed has exactly the lanes it had.
## 2026-12-31 (v2.220.0, ops center: a repo picker on the Worktrees page, and local time on extension pages)

- Fixed: the Worktrees page showed only the first configured repo. `GET /api/worktrees` now also returns `repos` and `repo_key`, and with two or more repos the page has a Repository picker.
- Fixed: a row time on an extension page that is a full ISO stamp shows in local time. Any other text shows as it came.
- Adoption risk: low. With one repo the page does not change. Rebuild the app to get both fixes.
## 2026-12-31 (v2.219.0, core-ci: the commit rule lets the revert commits of git through)

- Fixed: `core-ci.py commitlint` refused the subject `Revert "..."` that git and the Revert button write,
  so a rollback opened with one click failed its checks. A commit with that subject and the line
  `This reverts commit <sha>` passes now, as it does with commitlint itself. Pull request titles still
  need the Conventional Commit form, for example `revert(scope): take back the change`.
- Adoption risk: low. Nothing that passed before fails now.
## 2026-12-31 (v2.218.0, skills: lessons from opening core pull requests)

- Changed: `core-improvement-pr` says how to clear a `ci` failure caused by a release cut after the branch, to re-read the description after later fixes, what a review re-run needs, and how to find shared state that breaks a test only in CI.
- Adoption risk: low. Guidance only.
## 2026-12-30 (v2.217.0, core ci: the attribution check runs on the documented Python floor again)

- Fixed: `cmd_attribution` in the overlay's `core-ci.py` called `zip(..., strict=True)`, which needs Python 3.10. The floor for every shipped script and for core CI is 3.9, where that call raises `TypeError: zip() takes no keyword arguments`, so the attribution check failed on every pull request of a consumer whose runner carries 3.9, and the consumer's own test of its preflight failed with it. The same length check is now written on the floor.
- Added: a test that every shipped Python file parses on the floor, and that none calls a keyword the floor lacks. Syntax newer than the floor fails to parse, but a newer runtime API parses everywhere and raises only when the line runs, which is how this one reached consumers.
- Adoption risk: none. The check behaves as before on a newer interpreter and now also on the floor.
## 2026-12-30 (v2.216.0, docs: the documentation audit reads the changelog page the registry names)

- Fixed: `opscenter/engine/doc_audit.py` holds a release to the page in the registry field `changelog_page` when that page sits under the home. Before, it read the first page with changelog in its title. A home that also holds the changelogs of other things could then report a listed release as missing, or hide a release that was missing.
- Added: a test with two changelog pages under one home, in both directions.
- Adoption risk: low. A thing with no `changelog_page` is read as before. A thing that names one can gain or lose a gap on the next run, because the right page is now read.
## 2026-12-30 (v2.215.0, opscenter: the runtime restart card can restart without waiting, and says when a compaction runs)

- Added: action `force` on `POST /api/hermes-restart`, for a restart script that exposes `force(note, who)`. The card then shows Restart now, without waiting. It needs `confirm: true`, lists what it cuts off, and is refused while a restart or a compaction runs or when the status cannot be read.
- Changed: a status with `running.kind` set to `compaction` reads as down for maintenance on the card and the banner, with no restart steps.
- Adoption risk: none for a script without `force`. A script that adds it must start the restart in a process of its own and return.
## 2026-12-30 (v2.214.0, opscenter: an optional page shows the agent runtime's session database and compacts it)

- Added: `server/modules/session_store.py` and its slot `server/slots/session_store.py`. A consumer that sets `OPSCENTER_SESSION_STORE_PROVIDER` gets `GET /api/session-store`, `POST /api/session-store/compact` and a Session database item under Host and access with the size, the trend, the free disk, what is using the file and a Compact now button.
- Added: tests for both states, in `server/modules/session_store_test.py`, `server/optional_test.py` and `app/tests/sessionStoreSlot.test.mjs`. With no provider no route is registered, nothing is imported and the page is hidden.
- Added: a design section on the session database.
- Adoption risk: none until a consumer sets the provider. A compaction stops the agent runtime until it ends, so the provider must start the runtime again in every case.
## 2026-12-30 (v2.213.0, ops center: pages name the tools the consumer has and offer only what works)

- Added: the build time variables `VITE_TRACKER_NAME`, `VITE_CHANGES_NAME` and `VITE_DOCS_NAME` (defaults Tracker, Change desk and Docs) name the tracker, the change desk and the documentation home in every visible text. A guard test fails on a new hardcoded name.
- Changed: the hint for a lapsed tracker token shows only when `VITE_TRACKER_CONNECTOR` names the connector to test.
- Changed: the data file form of the tracker answers `read_only: true`. Sprint, Needs me and Backlog then say the list is read only and draw no control that cannot work, and a change whose key the decision route refuses has no Approve or Decline.
- Fixed: the board link shows only when the sprint carries a real `board_url`, which the reference tracker now builds from `browse_url`. The Sprint scope reads Team, and the secrets card hides when no secrets check is configured.
- Fixed: ticket and documentation page links went to a placeholder host. They now come from the build time variables `VITE_TRACKER_URL` and `VITE_DOCS_URL`, and show as plain text without them.
- Fixed: seven pages wrote clock times in UTC with a trailing Z. They now use the shared formatter, and a guard test fails on a new one. The Reviews banner no longer ends in empty brackets.
- Added: `VITE_APP_VERSION` sets the version in the rail badge and build card, which otherwise shows the app package version.
- Adoption risk: medium. A consumer that sets no variable sees the neutral names. To keep its own names, links and token hint, it sets the name, address and connector variables before it builds. A sprint source that sends only `board_id` no longer shows the placeholder board link.
## 2026-12-30 (v2.212.0, opscenter: replies in one mail thread are one Action Center card)

- Changed: several mails with files from one report on one subject make one card, keyed by the newest message. The card links the earlier messages, and the oldest open one sets the priority.
- Changed: resolving that card covers the earlier messages. Only a later message brings the thread back. Pruning a handled card removes its earlier messages too.
- Adoption risk: low. A thread with several open cards folds into its newest one on the next build. Chat files are unchanged.
## 2026-12-30 (v2.211.0, opscenter: a refused merge names the code owner team it waits on)

- Added: `server/modules/codeowner_wait.py` works out which code owner approval a pull request still needs, and for which files, from CODEOWNERS on the base branch, the changed files and who approved. `live_truth.code_owner_wait` caches it.
- Changed: a platform review card whose merge did not queue names that team and its files. "Retry merge" moves under "More actions" for as long as the approval is missing.
- Changed: the merge queue error no longer prints the merge method in brackets.
- Adoption risk: low. The new read happens only for a card whose merge was refused. It needs a token that can read team membership. Without that the card stays as it was.
## 2026-12-30 (v2.210.0, opscenter: small text reads on its own tint and every control has a name)

- Changed: priority chips and link tile initials mix their hue toward the text colour, so they keep a 4.5 to 1 contrast on their own tint in both themes.
- Changed: small accent text uses the accent text step, not the fill step. Finished sprint cards fade less.
- Changed: a link inside a sentence is underlined, so it is told apart by more than its colour.
- Changed: action columns carry a hidden header name and no longer offer a sort.
- Changed: on a person card the name is the button. The whole card still opens on click, and nested controls are no longer inside another button.
- Added: `tests/readableText.test.mjs` pins these rules, because the browser accessibility run only sees pages without rows.
- Adoption risk: low. Colours shift slightly. A consumer that styles `.pp-person-name` as a span should check its own rule.
## 2026-12-30 (v2.209.0, opscenter: review cards say what each button does)

- Added: `components/CardActions.tsx` and `lib/buttonGuide.ts`. Every review card that needs a decision carries a folded guide with one row per button it shows: what the click does and when to click it.
- Changed: the discussion button and the emergency merge sit under a "More actions" toggle on the platform, team and repository review cards. The main decision stays visible.
- Changed: a pull request brief shows the guide in place of its prose note about the buttons.
- Adoption risk: low. No route, setting or stored data changes. A consumer that tests for the discussion button on the card must open "More actions" first.
## 2026-12-30 (v2.208.0, opscenter: who is out reads addresses from the directory pull)

- Fixed: `people/team_away.py` read the address of each report from the parameters list. An entry that holds a name only, which the 1:1 board supports, made every read fail. It now uses the same roster the board uses, with the address from the directory pull.
- Changed: a person with no address is shown with that error and no longer stops the read for the rest. A team with no address at all is an error, never a team that is all in.
- Adoption risk: none. A consumer that lists addresses in its parameters sees no change.
## 2026-12-30 (v2.207.0, opscenter: a merged pull request keeps its pending check on the reviews page)

- Added: `server/modules/post_merge_checks.py` and its slot `server/slots/post_merge.py`. A consumer that sets `OPSCENTER_POST_MERGE_PROVIDER` gets `GET /api/post-merge` and a card on the In progress tab with every check that can only run after a merge. A check needs an owner and a due date or a closer, a failed one stays until it is dealt with, and `sync` keeps one Action Center item for the checks that need a verdict.
- Added: tests for both states, in `server/modules/post_merge_checks_test.py` and `app/tests/postMerge.test.mjs`. With no provider no route is registered, nothing is imported, no file is created and the card is hidden.
- Added: the settings `OPSCENTER_POST_MERGE_PROVIDER`, `OPSCENTER_POST_MERGE_FILE`, `OPSCENTER_POST_MERGE_REPO`, `OPSCENTER_POST_MERGE_TZ` and `OPSCENTER_POST_MERGE_LINK`, and a design section on checks that run after the merge.
- Adoption risk: low. Off by default. A consumer opts in with a provider that supplies `authorize`, and runs `sync` on its own schedule.
## 2026-12-30 (v2.206.0, lanes: a draft pull request is refused before the merge queue is touched)

- Fixed: an approval on a draft cancelled its auto merge request, resolved the owner's threads and then failed with the code host's wording. The enqueue now reads the draft state first, writes nothing and says the author has to mark it ready.
- Adoption risk: none. A draft could never enter the queue.
## 2026-12-30 (v2.205.0, gates: the sprint close-out does not forget a hold)

- Added: a ticket held on an open blocker with no Needs me ask wakes the close-out once per set of blockers and statuses, when the scanner's rows carry `open_blockers` (a list of `key`, `status`, `summary`).
- Added: a Needs me ask with no answer wakes it again every 3 days (`SPRINT_CLOSE_STALE_ASK_DAYS`), and an ask whose ticket left the scan is listed once.
- Adoption risk: low. A host with old unanswered asks gets one wake for them on the first pass. A scanner that sends no `open_blockers` changes nothing.
## 2026-12-30 (v2.204.0, kit: section actions wrap on a phone)

- Fixed: a `Section` with several action buttons pushed the page sideways on a narrow screen. Under 640 px the actions now wrap under the title.
- Adoption risk: none. Wider screens are unchanged.
## 2026-12-30 (v2.203.0, reviews: a card that left the merge queue names the check that failed)

- Changed: a pull request thrown out of the merge queue said only to approve it again. The card now names the failed jobs and steps of its newest queue run, and says that approving again only helps when the failure was a one-off.
- Added: `live_truth.queue_failure`, cached like the other live facts. An unreadable run keeps the old wording.
- Adoption risk: low. A few more reads of the code host per card in that state.
## 2026-12-30 (v2.202.0, lanes: a cancelled duplicate check no longer holds a pull request out of the merge queue)

- Fixed: when two runs of one check start together and the first is cancelled, the code host can refuse the enqueue although the later run passed. The enqueue now re-runs a cancelled run that a later success of the same check replaced, waits for it and tries once more.
- Changed: each run is re-run at most once per head, recorded in `queue-heal.json`. A cancelled check with no later success, an unreadable check list or an unreadable record re-runs nothing.
- Adoption risk: low. It acts only on a refusal that names a cancelled check, and an approval can take up to 90 seconds longer in that case.
## 2026-12-30 (v2.201.0, engine: a handled item returns when its conversation moves on)

- Fixed: an item the owner resolved stayed hidden when a new message arrived and the analysis kept the same key. It now returns under a recurrence id, a Resolve on it sticks, and the next message brings it back again.
- Fixed: any message in a 1:1 chat brought back every handled item of that chat. Only a message that names the item's ticket or shares its topic does now, and a later decision on the same topic keeps it hidden.
- Changed: the routing report keeps the last 30 messages of a 1:1 chat (300 characters each) as `msgs`.
- Adoption risk: low. No setting changes. A message with no readable text still shows the item.
## 2026-12-30 (v2.200.0, app: a missed collector and a stale analysis show on every page)

- Fixed: the board already computed `lapsed` per signal source and `synth_stale` for the analysis, and no page read either. Both now show as a warning in the notice tray of every page, with a link to the scheduled jobs.
- Added: `app/src/components/CollectorNotice.tsx`, `app/src/lib/collectorNotices.ts` and tests.
- Adoption risk: none without a collector schedule, where the server writes no verdict and nothing shows. With it set, a source that is late now raises a notice.
## 2026-12-30 (v2.199.0, backlog: Dismiss on a backlog hint reaches the server)

- Fixed: the Dismiss button on an engineering backlog hint called `POST /api/eng-backlog/dismiss`, which had no route, so every press failed. The route now calls the existing `eng_curate.dismiss`.
- Changed: a dismiss with a blank or unknown entry, or a blank hint, answers 404 and writes nothing.
- Adoption risk: none. No setting changes.
## 2026-12-30 (v2.198.0, reviews: every configured repo has its own tab)

- Fixed: the Pull requests tabs come from the server's `repo_reviews` list and labels. They were two fixed names, so a consumer's own repo address fell back to the platform tab. The search palette lists the same repos.
- Fixed: a server with no review configuration says that no review queue is configured, not that the queue was never updated.
- Added: with the people slot in its data file form the server answers `GET /api/action-center/replied` from `people/replied.json` (empty when the file is missing). The reopen write stays absent.
- Adoption risk: low. The two old tabs show only when their repos are in `repo_reviews`.
## 2026-12-30 (v2.197.0, phone access: the edge certificate is one a phone accepts, and one client cannot hold the listener)

- Fixed: `tls` signs with SHA-256. Some openssl builds sign a request with SHA-1 by default, and a phone refuses that certificate even with the authority trusted. A SHA-1 certificate, or one with no authority key identifier, is replaced on the next `tls` run and the authority is kept, so nothing is reinstalled on the phone.
- Fixed: each TLS handshake runs in its connection's own thread with a 10 second limit. A client that connected and said nothing blocked every other client.
- Added: a failed handshake is one log line with the client address and the reason, and https sent to the trust port is one line instead of a traceback.
- Changed: the iPhone steps on the trust page name each tap: download, install the profile, turn on full trust.
- Adoption risk: low. Run `tls` again with the same names, then restart the edge.
## 2026-12-30 (v2.196.0, phone access: the Device access steps match a host with no LAN login and the app's own menus)

- Changed: with no LAN login the first card is titled Trust the certificate and holds only the certificate steps. It no longer says to sign in as the LAN user, to tick Trust this device, or offers Open https address, and the empty Trusted devices card is hidden. A host with a LAN login, or where the login is unknown, is unchanged.
- Changed: the scan steps name the app's real menus, for the connection code and for the alerts code, and the alerts step uses the provider's `name`.
- Changed: the connection line no longer claims which sessions the app lists, and the connection test says it ran from this Mac.
- Changed: with no LAN login the cards are numbered Step 1 to 3 in the order to do them, the alerts card sits above Status, and the certificate steps name every tap on an iPhone, including installing the profile.
- Fixed: a device whose pairing time is only a day shows the day, not hours counted from midnight.
- Added: unit tests for the card with no LAN login.
- Adoption risk: low. Text and visibility only. A provider that sets `name` should give the app's own name, since it now completes the alerts setting's title.
## 2026-12-30 (v2.195.0, model bump lane: a check that always fails by design no longer holds a bump)

- Fixed: the model bump lane reads `ignore_checks_regex` (target default, or the policy file it already loads) and drops matching check names before it decides, the same way the own pull request lane already does. A repository that carries a check which always fails by design, such as a preview deployment the host refuses for a non member author, kept a bump pull request with every real check green held for ever, and the lane reports a held head only once, so it also went quiet about it.
- Added: tests for the ignored check, a real red check still holding, a pending check still waiting, and an unreadable pattern ignoring nothing (fail closed).
- Adoption risk: none by default. No pattern is set unless a consumer sets one, and then only the names it matches stop counting.
## 2026-12-27 (v2.194.0, opscenter: the app and the kit install a patched es-toolkit)

- Changed: `opscenter/app` and `opscenter/kit` override `es-toolkit` to 1.53.1, the first release with the fix for
  GHSA-mc5p-3gj7-h877. It comes in only through `recharts`, whose newest release still accepts older versions, so
  updating `recharts` does not move it. The lock files held 1.53.0 and 1.52.0.
- Adoption risk: low. No source change; the version stays inside the range `recharts` asks for.
## 2026-12-25 (v2.193.0, core-ci: a dropped connection no longer fails the core fetch)

- Fixed: the `core-fetch` step of `core-ci-reusable.yml` tries the fetch of the core three times, with 5 and 15 seconds in between. One dropped connection to GitHub turned every later step red, although nothing was wrong with the pull request.
- Added: a test that runs the step against a git whose first fetches fail.
- Adoption risk: low. A fetch that works the first time runs as before.
## 2026-12-23 (v2.192.0, freeze: one stamp reader for the board and the merge side)

- Fixed: a freeze window stamp with a UTC offset crashed the board and two lanes, and read as no freeze in the
  bypass lane. It is now converted to the file's zone (#465).
- Changed: a window whose stamps cannot be read holds merges, has no bypass and is named on the board header
  (`unreadable` in freeze.json). A freeze file that exists but cannot be parsed holds the own pull request lane.
- Changed: an open ended window is on in every reader, and a go-live never holds a merge (12.98).
- Added: `opscenter/engine/freeze_stamp.py`.
- Adoption risk: low. A file with well formed naive stamps reads as before.
## 2026-12-23 (v2.191.0, core-ci: the title and attribution checks read the live PR text)

- Fixed: `core-ci.py pr-title` and `attribution` read the pull request as it is now, the way `pr-issue` already did. They read the event payload, which is frozen when a run starts, so a PR whose title or body was corrected stayed red through every re-run until someone pushed a commit.
- Changed: the `core-pr-title` and `core-attribution` steps of `core-ci.yml` and `core-ci-reusable.yml` pass `GH_TOKEN` (the job token, `pull-requests: read`). Without a token, or when the read fails, the event payload is used as before.
- Consumers that call `core-ci.py` from their own workflow add `GH_TOKEN: ${{ github.token }}` to those two steps.
- Adoption risk: low. The rules themselves are unchanged.
## 2026-12-21 (v2.190.0, overlay: the app token action is v3.5.0)

- Changed: `core-update.yml` pins `actions/create-github-app-token` v3.5.0 (was v3.4.0).
- Adoption risk: low. The inputs and outputs the workflow uses are unchanged.
## 2026-12-21 (v2.189.0, opscenter: a plan with no tracker can take its title from a named document)

- Added: `title_doc` in `PLANS_CONFIG`. A project folder with no tracker yet takes the title of that document (for example `BRIEF.md`), less a leading `BRIEF:` label, instead of a humanized folder name. Two untracked projects no longer look alike, and a folder slug such as `ops-sweep-2026-12` no longer shows as "Ops sweep 2026 12".
- Unchanged by default: with no `title_doc`, or when that document has no title of its own, the folder name is used as before.
- Adoption risk: none until a consumer sets the key.
## 2026-12-21 (v2.188.0, opscenter: a long-TTL cached view keeps its stale-while-revalidate window)

- Changed: `opscenter/server/modules/swr.py` `cached_at` widens the stale window to at least two TTLs. A view whose TTL reached `MAX_STALE_S` (30 minutes) expired straight into an inline compute, so a page waited on the upstream every time the TTL ran out instead of getting the last value at once and a background refresh. A slow upstream behind such a view made the page wait its full cold time once per TTL.
- Added: `swr_test.py` proves a TTL past `max_stale` still serves the old value at once while one refresh runs.
- Adoption risk: low. Only views with a TTL above half of `max_stale` change, and they now serve a value up to two TTLs old while the refresh runs, the same rule every shorter view already had.
## 2026-12-21 (v2.187.0, hermes: the contribution skill covers porting a consumer feature and handing a consumer repo to the porter)

- Changed: `hermes/skills/core-improvement-pr/SKILL.md` section 1 asks to confirm with `git grep` that the code lives in the core before planning a core pull request, routes agent runtime defects to the backlog instead, and withdraws an improvement whose measured cost dropped to noise after a local fix.
- Changed: section 3 covers porting a feature built on a consumer (`git apply --check` first, then by hand piece by piece) and the three tiers every piece is sorted into (core, parameter, optional module or slot with a null adapter, where off means no route, no page and no file).
- Changed: section 3 and section 6 describe the change fragment in `changelog.d/` instead of a `CHANGELOG.md` entry, and section 6 adds two bullets, answer a fair review concern in the description, and rerun a hung or failed run only after its cancel has landed.
- Added: section 7, making a consumer repo complete for the core owner (zero mirror drift, synthetic samples with guard and boot tests, a drift audit, a written handoff with a lockstep rule and an unattended session bootstrap).
- Adoption risk: none. Skill text only, no code or setting changes.
## 2026-12-18 (v2.186.0, opscenter: the curation tool gets a close command and the board gets a dated deadline reminder)

- Added: `eng_curate.py close ID --evidence "..." [--status closed|fixed|shipped|accepted] [--dry-run]` records a finished debt or improvement entry the same way every time. The Status line of that one entry becomes `<word> <date> <evidence> Earlier: <old status>`, so Undo on the page still restores it, and nothing else in the file changes. It refuses evidence with a semicolon, an em or en dash, other non-ASCII or the text `Earlier:` (exit 2, the message names the character), an unknown or ambiguous id, and `accepted` on an improvement. A repeat with the same word and date prints `already recorded` and writes nothing. A workstream member prints a reminder naming the workstream. A page decision recorded for the entry is cleared.
- Added: `server/modules/deadline_reminder.py`, a library over `automation_actions` for work with a date after which something breaks. One board item that appears `lead_days` before the deadline (default 21), turns high `urgent_days` before it (default 7), turns critical the day after, and closes itself when the consumer's `check` callable returns `done`. The day is counted in a configured zone. An unreadable check (an exception, a wrong shape, `unread`) never closes the item, the check is called at most once every 30 minutes (10 after an unread), and a dry run writes nothing. No button, no outward call of its own and no environment setting.
- Added: 13 close command tests in `eng_curate_test.py` and 31 tests in `deadline_reminder_test.py`.
- Docs: the design section "A dated reminder that closes itself, and the curation close command" and a row in `server/modules/README.md`.
- Adoption risk: none. `close` is a new subcommand, no existing command changes. The reminder is a library nothing imports until a consumer builds a `Reminder`.
## 2026-12-17 (v2.185.0, automerge: use the merge App credentials)

- Changed: automerge.yml passes MERGE_APP_ID and MERGE_APP_PRIVATE_KEY instead of the deploy App credentials.
- Adoption risk: low. Only this repository merge identity changes.
## 2026-12-16 (v2.184.0, live: the Live tab gets a work feed with lane providers)

- Added: `GET /api/now` and `server/modules/now_feed.py`, one list of every moving piece in one item shape (`id`, `lane`, `state`, `title`, `what`, `next`, `since`, `links`, `app`) with five states (needs me, running, waiting, stuck, just finished), a ten second cache through `swr`, per state and per lane counts and a badge count (needs me plus stuck). It is a lane provider slot: a consumer names its lanes (`lanes()`) and returns the items of each (`lane_items(key, now)`), and `authorize(headers, "now.read")` opens the route, closed by default. Opt in with `OPSCENTER_NOW_PROVIDER`. With none there is no route, nothing is imported and no file is created.
- Added: two core lanes for data the core already reads, `alerts` (a failing job is stuck, an unacknowledged failure needs me) and `platform` (each problem that needs me is stuck, from the list the rail badge reads). `OPSCENTER_NOW_LANES` keeps a subset, `none` keeps neither.
- Safety: read only, each lane read under an 8 second limit. A lane that fails or is slow is named in `errors` and gives no rows, it is never drawn as quiet. An item with an unknown state, no id or no title is dropped and counted, a link is kept only for http or https and an app path only when it starts with one slash.
- Added: the work feed on the Live tab of the Action Center (`components/LiveNow.tsx`, `lib/nowFeed.ts`). A state Segmented, a Lane filter (shown for two lanes or more) kept in the address, rows grouped by lane. The tab count adds needs me and stuck. The existing sessions and builds list stays below it while something is acting.
- Added: 20 server tests (`now_feed_test.py`), 4 route tests in `optional_test.py` plus the off state assertions, and 8 app tests (`tests/nowFeed.test.mjs`).
- Docs: the design section "The Live work feed and its lane providers".
- Adoption risk: low. Nothing changes without the provider setting. The Live tab draws the feed only when `GET /api/now` answers.
## 2026-12-16 (v2.183.0, plans: the Follow up button can send the brief into an open chat)

- Changed: when the runtime declares the optional `sessions` verb the Follow up button on a project opens a picker (New session or Existing session with a title search). Without the verb the button starts a session at once, as before.
- Added: `components/PlanFollowUp.tsx`, `lib/runtimeCaps.ts` and `tests/planFollowUpPicker.test.mjs` (null state and on state).
- Adoption risk: low. The picker needs the stacked runtime sessions verb change and a runtime that declares it. A consumer that does not sees no change.
## 2026-12-17 (v2.182.0, opscenter: the first load bundle budget moves from 160 to 175 KB gzip)

- Changed: `tools/check-bundle-size.mjs` fails the build above 175 KB gzip of first load (was 160). Main measures 166.2 KB after the December feature work; the entry chunk budget stays at 70 KB.
- Adoption risk: none. A consumer that sets `BUNDLE_BUDGET_FIRST_LOAD_KB` keeps its own value.
## 2026-12-16 (v2.181.0, runtime: the command can list open chats and a Follow up can go into one)

- Changed: `POST /api/plans/follow-up` accepts `session_id` and sends the brief into a chat the runtime lists. A chat it does not list answers 400.
- Added: the optional `sessions` verb of the runtime command, declared in `OPSCENTER_RUNTIME_VERBS`, and `GET /api/runtime/sessions` (registered only when declared). Tests cover the null state and the on state.
- Adoption risk: low. Without the setting nothing registers and nothing is sent, so a consumer sees no change.
## 2026-12-16 (v2.180.0, opscenter: an optional change gate switch and waiver module)

- Added: `server/modules/change_gate.py` and its slot `server/slots/change_gate.py`. A consumer that sets `OPSCENTER_CHANGE_GATE_PROVIDER` gets `GET /api/change-gate`, `GET /api/change-gate/waivers`, `POST /api/change-gate/bypass` and `POST /api/change-gate/waiver`: a switch for the gate's exemption of the owner's own pull requests, and a per head waiver that says one pull request needs no change. The code host is the provider, so the core names no host, repository or variable.
- Added: the writer rules on both writes: `confirm: true`, `dry_run` runs every guard and writes nothing, the result is read back (a change that did not take is a 502), a failed read before a write refuses it, and every change is logged to `change-gate-log.jsonl`.
- Added: tests for both states in `server/modules/change_gate_test.py`. With no provider no route is registered and no file is created. With a fixture host the tests cover the switch, the case oddity, a failed read, the waiver guards, the 140 character cut, revoke, who counts as active, a host that does not echo the status, a missing provider method and a failed log write.
- Added: the setting `OPSCENTER_CHANGE_GATE_PROVIDER` and a design section.
- Adoption risk: low. Off by default and nothing else changes. A consumer opts in with a provider that supplies the code host methods.
## 2026-12-16 (v2.179.0, opscenter: the freeze bypass has an optional route layer)

- Added: `server/modules/freeze_bypass_routes.py` and its slot `server/slots/freeze_bypass.py`. A consumer that sets `OPSCENTER_FREEZE_BYPASS_PROVIDER` gets `GET /api/freeze-bypass`, `POST /api/freeze-bypass/pr` and `POST /api/freeze-bypass/all` over the existing human freeze bypass engine. Every write needs `confirm: true`, `dry_run: true` writes nothing, the change is read back from the store and a switch that did not take answers 502.
- Added: tests for both states, in `server/modules/freeze_bypass_routes_test.py`. With no provider no route is registered, nothing is imported and no file is created. With a fixture provider the routes cover one pull request, the all switch, qualification, a failing code host read, no freeze window and a refused authorizer.
- Added: the setting `OPSCENTER_FREEZE_BYPASS_PROVIDER` (the fold regenerates the settings table), and a paragraph in `opscenter/DESIGN.md` 12.53.
- Adoption risk: low. Off by default and the engine is unchanged. A consumer opts in with a provider that supplies `authorize`, `read_pr`, `self_login` and optionally `freeze_file`.
## 2026-12-13 (v2.178.0, tests: the preflight names the CI test step that stays in CI)

- Changed: the preflight names the browser test step that runs only in CI, and its test step label names the app test run it already makes.
- Adoption risk: low. Comment and label text only.
## 2026-12-13 (v2.177.0, tests: the pre-push tests run from preflight.sh, the one entry point)

- Changed: `scripts/preflight.sh` now runs `scripts/test-local.sh --pre-push` from its `extra_checks` after the lint, and `checks/hooks/pre-push` only calls the preflight. A person running `scripts/preflight.sh` and the hook get the same gate.
- Adoption risk: low. The hook runs the same lint and the same tests as before, in the same order.
## 2026-12-13 (v2.176.0, tests: the pre-push hook runs the tests CI runs)

- Changed: the pre-push hook now runs `scripts/test-local.sh --pre-push` after the lint. It runs the Python suite as one job per test module, several at a time (about two minutes for all 203 modules, against nine minutes in one process), and the app typecheck and unit tests, each only when the diff against `origin/main` touches it. A diff of only text, change fragments and app files skips the Python suite; one with no app, kit or token change skips the app.
- Fixed: the seven test files that strip `GIT_*` variables from the environment now keep `GIT_CONFIG_*`, so the isolation from a developer's global git settings holds in them too.
- Adoption risk: low. CI already runs the same tests; the hook only moves the failure from the pull request to the push.
## 2026-12-13 (v2.175.0, tests: the suite passes on a developer machine, not only in CI)

- Fixed: the Python tests build throwaway git repositories, and a developer machine's global git settings (a hooks directory, a signing key) made `git commit` in them fail, so 79 tests failed locally and passed in CI. `tests/support.py` now ignores the global and system git config before any test starts git.
- Fixed: the edge certificate that `phone_access.py tls` writes had no authority key identifier, which a strict TLS client (Python's default since 3.13) rejects, and which OpenSSL 4 no longer adds on its own. The leaf now carries `subjectKeyIdentifier` and `authorityKeyIdentifier`.
- Added: `scripts/test-local.sh` runs the same Python suite, app typecheck and app unit tests as CI (installing the app packages from the lockfile on first run), and CONTRIBUTING.md says the pre-push hook runs the lint only.
- Adoption risk: low. The certificate change only adds two standard extensions.
## 2026-12-13 (v2.174.0, opscenter: optional slots are one file each, no shared list)

- Changed: the server's optional modules are one small file each in `opscenter/server/slots/` and `optional.py` finds them, and the optional Operations pages (Worktrees, Disk) are one file each in `opscenter/app/src/pages/operations/slots/` and `Operations.tsx` finds them. Adding a slot now adds a file and edits no shared list, so two slot pull requests no longer conflict in `optional.py`, `Operations.tsx` or `sections.ts` (the fleet rule "Shared append-only files").
- Changed: the settings table reads a slot's settings from its descriptor file, so no setting drops out of `SETTINGS.md`.
- Added: tests for the descriptor discovery on both sides and for the settings inventory reading a descriptor.
- Adoption risk: low. The same settings turn on the same modules, and the registered names are the same (now returned in name order).
## 2026-12-11 (v2.173.0, opscenter: tests for the protection model and the apply around it)

- Added: 6 cases in `owner_protections_test.py` (a protection on the deleted thing itself, a lookalike name that is not a parent, a protection elsewhere that does not block, a wider kind that blocks before any lift, deletes with nothing above them, and only the needed protections lifted and restored).
- Added: 7 cases in `owner_roots_guard_test.py` (a failed apply still restores and raises the apply error, a restore failure wins and is logged, a restore failure after a failed apply reports both, an unreadable list fails closed without applying, a blocking protection stops the apply before any lift, and only a delete or a replace counts as a delete).
- Changed: tests only. No code, route or setting changes.
- Adoption risk: none. Stacks on the owner roots stack, merge its parts first.
## 2026-12-11 (v2.172.0, owner apply: bring main into a PR branch that is behind it)

- Added: behind main handling in `server/modules/owner_roots.py`. A PR head behind origin/main used to plan main's own applies as deletes and the apply refused them with no cure. A provider with `update_branch(pr, head)` returning `(sent, detail)` or None lets the owner's own non-draft PR get main brought in before its first plan, once per head and only when git says the head is behind. A head that moved, a failed fetch, a head that cannot be compared or a provider answer of None plans as before, and a failure is logged and never stops the plan. `OWNER_ROOTS_NO_BRANCH_UPDATE=1` turns it off.
- Changed: a plan from a PR head records `behind_main` (`commits` and the `addresses` main declares and the head lacks). When the destroys are those objects the refusal says so and names the cure, update the branch and plan again. A destroy that is the PR's own keeps the plain refusal.
- Added: 11 tests in `server/modules/owner_roots_behind_main_test.py`.
- Docs: DESIGN 12.34 gains the behind main paragraph. New setting `OWNER_ROOTS_NO_BRANCH_UPDATE` in `SETTINGS.md`.
- Found on a real consumer: a prerequisite PR that was a few commits behind main showed main's own applies as deletes, and the owner had to update the branch by hand before the card could be applied.
- Adoption risk: low. Opt-in by the provider's `update_branch` hook, and a provider without it behaves exactly as before. Stacked on the guarded parent locks change.
## 2026-12-11 (v2.171.0, app: the Worktrees page for the cleanup slot)

- Added: the Worktrees item in Platform, Host and access (`/platform/host/worktrees`). It lists the last scan as the server sorted it (merged and safe, has work, idle), with Scan now and a Remove button per row, and Remove N merged for the safe rows.
- Safety: Remove sends the dry run first, shows what would be lost, asks for the folder names typed back and repeats the server's approval and counts. A refusal keeps the dialog open with the server's words. The page says Removed only after every row of the answer says ok. One row with work in it per request.
- Changed: with the slot off (a 404 from `GET /api/worktrees`) the item and the route are absent, and nothing else changes.
- Added: `tests/worktreesSlot.test.mjs` (7 tests), part of `npm test`.
- Docs: DESIGN 12.117.
- Adoption risk: low. App only, no route, no setting. Stacks on the worktree engine PR and the ds layer PR.
## 2026-12-13 (v2.170.0, changelog: the fold never writes an entry twice)

- Fixed: a stacked pull request carries its parent's change fragment, and when it merges after the parent's fold it puts that fragment back on main, so the next fold would publish the parent's entry a second time. The fold now skips a changelog fragment whose date and title are already a `CHANGELOG.md` heading, and a design fragment whose title is already a numbered 12.N section, deletes it and says so in the fold log.
- Added: one test that folds a log holding both an already folded fragment and a new one.
- Adoption risk: low. Only a fragment that duplicates an existing entry changes behaviour.
## 2026-12-11 (v2.169.0, owner apply: lift the guard of a parent the plan writes under)

- Added: guarded parent locks in `server/modules/owner_protections.py` and `owner_roots.py`. A provider with `guarded_writes(show)` and `guard_parent(rec)` lets a plan that adds or changes something under a guarded parent (a credential on a locked identity) have that one guard lifted for the apply and put back after, which a delete-only lift could not do. The plan card lists each lift before the click (`lock_lifts` and `lock_lift_lines`, shown on the owner card), and Apply lifts only a guard of a parent the card listed. A guard the plan manages itself is left to the plan, a guard above or beside the parent is never touched, and a delete and a write under one guard lift it once.
- Changed: a failed lock read while planning fails the plan, so a card never hides a lift. The lock list is read again after the restore, as before.
- Added: 17 tests in `server/modules/owner_roots_guarded_locks_test.py`.
- Docs: DESIGN 12.34 gains the guarded parent locks paragraph.
- Found on a real consumer: an identity credential could not be added because a read-only lock sat on the identity, and the apply failed with a scope locked error until the lock was lifted by hand.
- Adoption risk: low. Opt-in by the two provider hooks, and a provider without them behaves exactly as before. Stacked on the auth heal change.
## 2026-12-11 (v2.168.0, owner apply: protections model and pull request prerequisites)

- Added: `server/modules/owner_protections.py`, the protection model of the owner apply flow without any cloud in it. A provider that has `list_protections`, `lift_protection`, `restore_protection` (and optionally `protection_group`, `liftable_kinds`, `separator`, `restore_tries`, `settle_tries`, `gone_pattern`) now gets the whole lift and restore routine from `owner_roots.py` instead of writing `before_apply` and `after_apply` itself. Only a protection whose scope is a planned delete or a parent of one is lifted. A protection of a kind that is never lifted and covers a delete blocks the apply before any lift. What is about to be lifted is written to a file before the first lift. After the apply, whatever happened, each one is restored with its name, level and notes (retried, and a scope that is gone is reported not retried) and the list is read again to prove nothing differs. A provider with its own `before_apply` and `after_apply` is used as before.
- Added: pull request prerequisites in `owner_roots.py`. With the provider hooks `open_prs()`, `pr_files(number)` and the attribute `own_author`, `plan-all` also plans, from the PR head in its own worktree and under its own plan file, each open PR that changes an owner root. The card is keyed by root, PR number and head, so a new head is a new card. Another author's PR gets a card that says so and is never planned. Apply (`apply-pr`, or `POST /api/owner-roots/apply` with `pr` and `head`) adds or changes only, and refuses a plan that destroys or replaces, so a PR can never delete from its branch. It records the hold on main's plan of the root, re-plans main so the card shows ahead of main, asks the provider's `ci_rerun(pr, head)` to re-run the PR's failed check, and verifies with a fresh plan of the same head. The head fetched must equal the head planned. A PR that merged, closed or moved on leaves its card gone and its plan file deleted. Without `open_prs` nothing here runs.
- Changed: `plan`, `apply` and `owner_roots()` take an optional PR and worktree. The main path, its card keys and its decision log records are unchanged. PR records use `owner_apply_pr_started`, `_done`, `_failed`, `_planned`, `_verified`.
- Added: 10 tests in `server/modules/owner_protections_test.py` and 7 in `owner_roots_test.py` (PR plan from its head, another author's PR, a destroy refused, an add-only apply leaves the hold and re-runs the check, a closed PR leaves its card gone, a moved head refused, no hook no prerequisite).
- Docs: DESIGN 12.34 and the ahead-of-main paragraph name the hooks, the routes and the refusal.
- Found on a real consumer: a PR's resources applied by hand made main's plan want to delete them, and the lock handling lived in each consumer's provider. Both are now the module's job and the consumer keeps only the cloud calls.
- Adoption risk: low. Both are opt-in by provider hooks, and a provider that has neither set of hooks behaves exactly as before. A consumer that keeps its own `before_apply` and `after_apply` is unaffected.
## 2026-12-11 (v2.167.0, owner apply: a card that failed on a sign-in re-plans by itself)

- Added: auth heal in `server/modules/owner_roots.py`. A provider with `session(fresh)` returning `{state, user, error}` (open, closed, other, none or unknown) lets a card in state auth re-plan by itself once the session is open. The answer is cached while open and for four times as long otherwise, and a check that raises is unknown. The server tick starts the new `heal` worker only when a card waits on a sign-in, which plans main's cards first and then the owner's own non-draft pull requests, each at most once per `OWNER_ROOTS_AUTH_RETRY_GAP_S` (600) so a failure that is not the sign-in cannot loop. Another author's PR and a draft never heal.
- Changed: a Sign in click while the session is open opens no prompt and starts the heal, unless every waiting card was already retried. A landed sign-in clears the retry marks, runs `plan-all` and then heals the PR cards that `plan-all` does not cover. The payload carries `session` (the cached answer, never a provider call from a GET) and each card carries `healing` and `working_text`, so the card shows Working instead of a sign-in button.
- Changed: `pr_prereqs()` also reads `isDraft` from the provider's `open_prs()`.
- Added: 18 tests in `server/modules/owner_roots_auth_heal_test.py` and 1 in `owner_roots_signin_test.py`. New settings `OWNER_ROOTS_SESSION_TTL_S` and `OWNER_ROOTS_AUTH_RETRY_GAP_S` in `SETTINGS.md`.
- Docs: DESIGN 12.34 gains the auth heal paragraph.
- Found on a real consumer: a sign-in window closed overnight, the owner signed in, and the cards waited for a second click or the next two hour refresh, and a PR card was never re-planned at all.
- Adoption risk: low. Everything is opt-in by the provider's `session` hook, and a provider without it behaves exactly as before. Stacked on the protections and prerequisites change, which adds the PR cards that heal.
## 2026-12-11 (v2.166.0, opscenter: an optional worktree cleanup slot with a dry run, typed confirm and a read back)

- Added: `server/modules/worktree_cleanup.py`, the engine that finds the git worktrees that piled up under a repo and removes the ones whose work has landed. The engine is the core's, what to look at is data: every repo (key, path, slug), protected folder, protected branch, backup folder and limit sits in a JSON config (`OPSCENTER_WORKTREE_CONFIG`) or a provider's `config()` (`OPSCENTER_WORKTREE_PROVIDER`). With neither set there is no route, no state file and nothing imported.
- Added: each worktree is sorted as remove (clean, no process in it, its newest PR merged and the local tip equal to the merged head), review (merged but with uncommitted files or commits past the merged head, saved to a patch bundle first), idle (no PR, clean, quiet for `idle_days`, same backup) or keep (open PR, closed unmerged, a process in it, locked, a protected branch or path). A PR list that hit `pr_limit` or came back under the repo's `min_prs` floor fails the scan, so a short read is never read as "no PR".
- Added: `GET /api/worktrees`, `POST /api/worktrees/scan`, `/remove` and `/strip`, and a command line (`worktree_cleanup.py --config FILE scan [--auto-remove] [--strip]`) for a cron. A removal is a dry run unless `dry_run` is false. The dry run gives an `approval` hash of the live rows. The real request must repeat it, type the folder names sorted and joined with commas, and for a row with work in it name the counts that would be lost and ask for the backup, one such row per request. A row that moved since the plan is a 409 and nothing is touched.
- Safety: every write is loopback only (a forwarding header is 403), asks the provider's `authorize` for `worktrees.clean` and is closed when no authorizer exists, an unreadable or empty process table refuses instead of showing every worktree idle, removal is read back (git must no longer list the path and the folder must be gone, otherwise the answer is "not confirmed"), the audit goes to `worktree-actions.jsonl` with the actor, and a protected branch is never deleted or removed.
- Added: 117 tests: `worktree_cleanup_test.py` (102: classification, the PR read guard, backup, caps, strip, idle, CLI, config refusals) and `worktree_routes_test.py` (15: the routes, authorizer, loopback, dry run, approval, stale approval, read back, process table, protected branch, strip approval, both states of the slot).
- Docs: DESIGN 12.116 and `SETTINGS.md` name the two settings.
- Not here: the Worktrees page. It is a separate change that stacks on the Action Center work.
- Adoption risk: low. Nothing changes without a setting, and a removal never touches a remote branch.
## 2026-12-11 (v2.165.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.164.0, app: the Disk page for the cleanup slot)

- Added: the Disk item in Platform, Host and access (`/platform/host/disk`). It shows the volume (used, pressure against the limits the server sent, eligible total, last clean) and one row per category with its policy, what is eligible and a Clean button.
- Safety: Clean sends the dry run first, shows what would go, asks for the category id typed back and shows the server's read back as the result. A refusal keeps the dialog open with the server's words. A category the config does not approve for cleaning, one whose scan failed and one with nothing eligible have no button and say why. The page says Cleaned only after every row of the answer says ok and warns when the read back scan still lists eligible items.
- Changed: with the slot off (a 404 from `GET /api/disk`) the item and the route are absent, and nothing else changes.
- Added: `tests/diskSlot.test.mjs` (9 tests) and a both states case in `tests/operations.test.mjs`, part of `npm test`.
- Docs: DESIGN 12.134.
- Adoption risk: low. App only, no route, no setting. Stacks on the disk cleanup slot PR and the ds layer PR.
## 2026-12-11 (v2.163.0, owner apply: protections model and pull request prerequisites)

- Added: `server/modules/owner_protections.py`, the protection model of the owner apply flow without any cloud in it. A provider that has `list_protections`, `lift_protection`, `restore_protection` (and optionally `protection_group`, `liftable_kinds`, `separator`, `restore_tries`, `settle_tries`, `gone_pattern`) now gets the whole lift and restore routine from `owner_roots.py` instead of writing `before_apply` and `after_apply` itself. Only a protection whose scope is a planned delete or a parent of one is lifted. A protection of a kind that is never lifted and covers a delete blocks the apply before any lift. What is about to be lifted is written to a file before the first lift. After the apply, whatever happened, each one is restored with its name, level and notes (retried, and a scope that is gone is reported not retried) and the list is read again to prove nothing differs. A provider with its own `before_apply` and `after_apply` is used as before.
- Added: pull request prerequisites in `owner_roots.py`. With the provider hooks `open_prs()`, `pr_files(number)` and the attribute `own_author`, `plan-all` also plans, from the PR head in its own worktree and under its own plan file, each open PR that changes an owner root. The card is keyed by root, PR number and head, so a new head is a new card. Another author's PR gets a card that says so and is never planned. Apply (`apply-pr`, or `POST /api/owner-roots/apply` with `pr` and `head`) adds or changes only, and refuses a plan that destroys or replaces, so a PR can never delete from its branch. It records the hold on main's plan of the root, re-plans main so the card shows ahead of main, asks the provider's `ci_rerun(pr, head)` to re-run the PR's failed check, and verifies with a fresh plan of the same head. The head fetched must equal the head planned. A PR that merged, closed or moved on leaves its card gone and its plan file deleted. Without `open_prs` nothing here runs.
- Changed: `plan`, `apply` and `owner_roots()` take an optional PR and worktree. The main path, its card keys and its decision log records are unchanged. PR records use `owner_apply_pr_started`, `_done`, `_failed`, `_planned`, `_verified`.
- Added: 10 tests in `server/modules/owner_protections_test.py` and 7 in `owner_roots_test.py` (PR plan from its head, another author's PR, a destroy refused, an add-only apply leaves the hold and re-runs the check, a closed PR leaves its card gone, a moved head refused, no hook no prerequisite).
- Docs: DESIGN 12.34 and the ahead-of-main paragraph name the hooks, the routes and the refusal.
- Found on a real consumer: a PR's resources applied by hand made main's plan want to delete them, and the lock handling lived in each consumer's provider. Both are now the module's job and the consumer keeps only the cloud calls.
- Adoption risk: low. Both are opt-in by provider hooks, and a provider that has neither set of hooks behaves exactly as before. A consumer that keeps its own `before_apply` and `after_apply` is unaffected.
## 2026-12-11 (v2.162.0, opscenter: an optional disk cleanup slot with a dry run and a typed confirm)

- Added: `server/modules/disk_cleanup.py`, the cleanup that `hermes/disk-watch` has no part in. The watch only alerts on low free space and never deletes. This module measures regenerable waste and removes it, and what counts as waste is data: every root, name pattern, age, protected name, busy process, cache entry and threshold sits in a JSON config (`OPSCENTER_DISK_CONFIG`) or a provider's `config()` (`OPSCENTER_DISK_PROVIDER`). With neither set there is no route, no state file and nothing imported.
- Added: `GET /api/disk`, `POST /api/disk/scan` and `POST /api/disk/clean`, plus a command line (`disk_cleanup.py --config FILE scan` or `clean --auto`) for a cron. A clean is a dry run unless `dry_run` is false and `confirm` is the sorted category ids joined with commas. A category the config does not mark `clean: true` is refused with 403. Each item is checked again against live state right before its delete, a path outside its category root is refused, symlinks are never followed, an unreadable process list refuses the run, a category over its `max_items` removes none and answers 409 with the rows, one run at a time holds a lock, and a real clean is read back (each removed path must be gone and the categories are scanned again). Clean answers only a request with no forwarding header. A provider that has `authorize` decides `disk.read` and `disk.clean`.
- Added: 32 tests in `server/modules/disk_cleanup_test.py` covering the config refusals, age and busy rules, the emergency line, the dry run, the read back, the cap, the lock, symlinks, both states of the slot and the routes. `optional_test.py` proves the slot is absent by default and present when a config is set.
- Docs: DESIGN 12.115 and `SETTINGS.md` name the two settings.
- Not here: the Disk page is a separate change that stacks on the Action Center work. Host specific categories belong in the consumer's config.
- Adoption risk: low. Nothing changes without a setting, and a config that names the filesystem root, the home folder or a parent of it is refused at load.
## 2026-12-11 (v2.161.0, debt page: suggestions, folded entries and the auto-curated list)

- Added: the Debt and improvements page shows what the curation pass suggests for each entry (fold into another, looks finished, mentions a retired system, stale, status word not understood, duplicate id), each one click or dismissed for good. A row shows "N folded in", "in IMP-N" and a suggestion pill, and the entry card lists its folded entries and links to its parent.
- Added: the card actions Mark shipped, Withdraw, Fold into... (asks for the entry) and Undo last change, and an "Auto-curated this week" list with Undo on each entry the pass closed or folded on its own. The server already had these acts and the dismiss route, only the page lacked them.
- Changed: `GET /api/eng-backlog` is served by `eng_curate.items_with_hints`, the same rows plus each entry's `hints` and a `curation` block (`auto_week`, `generated_utc`). Existing fields are untouched.
- Added: 1 test in `server/modules/eng_curate_test.py` (hints on every row, the week log, counts unchanged), 19 pass. Type check and the 229 app tests pass. Not checked: the page in a browser.
- Adoption risk: low. With no hints and no folded entries the page looks as before apart from the new buttons.
## 2026-12-11 (v2.160.0, builds: a guarded Stop for active builds, by process id only)

- Added: `POST /api/active-builds/stop`, present only when the builds provider has `stop_build(id)`. It authorises `active-builds.stop` (read never grants it), re-reads the source live and fails closed on an unreadable one, answers a dry run by default, needs the typed build title and an approval bound to the row as read now, reads the result back before saying `stopped`, and writes one audit line per attempt.
- Added: `server/modules/procstop.py`, the helper a provider uses to stop by recorded process id: it re-reads the process table, checks the command line with the provider's own test, signals the id and its direct children, and refuses on an empty table or a reused id. No name pattern kill.
- Added: a row carries `stoppable`, true only when the provider says so.
- Tests: 9 in `server/optional_test.py` (dry run, authorisation, typed title and approval, a restarted build, read back, a failed provider, unmarked and ended builds, an unreadable source, no route without the method) and 5 in `server/modules/procstop_test.py`.
- Docs: DESIGN 12.94 describes the route in place of the held back note.
- Adoption risk: none without `stop_build`. A consumer opts in by adding the method and marking rows `stoppable`.
## 2026-12-11 (v2.159.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.158.0, app: Stop on active builds and the run label on the Builds tab)

- Added: a Stop button on an Active builds row, drawn only when the row is `stoppable` and running or stuck, so a consumer with no builds provider or no `stop_build` sees nothing new. It asks the server for a dry run, shows a confirm dialog that wants the build title typed, sends the approval from that plan, and reports the read back (stopped, not confirmed, or could not read the source) instead of trusting the signal.
- Added: the Builds tab shows a run's `label` as a pill when it differs from the pipeline name, and nothing when it is absent or the same.
- Added: `lib/runLabel.ts`, and `canStop`, `stopRequest` and `stopResultText` in `lib/activeBuilds.ts`.
- Tests: 4 new in `tests/activeBuilds.test.mjs` (Stop drawn only for a stoppable running or stuck row, dry run then typed confirm body, read back wording, run label rule), and the old no-write-path guard now holds the panel to exactly one write function behind `canStop`. 21 pass.
- Docs: DESIGN 12.94 describes the button and the label.
- Stacked: on the guarded Stop route branch and on the ds layer branch. The run label needs the builds label change to show anything, and without it the Builds tab looks as before.
- Adoption risk: none without `stop_build`.
## 2026-12-11 (v2.157.0, opscenter: Plans review pills, a wrap up strip, a document cap and a clamped summary)

- Added: the Plans page shows a `Stuck`, `Waiting`, `All tickets closed` or `Quiet N days` pill from the `review` flags of the engine change, so an active tracker the Behind check cannot catch is visible.
- Added: a project whose only open steps are documentation or a ticket close moves out of the active grid into a `Built, waiting on docs and ticket close` strip that lists those steps.
- Added: a project card lists three documents and opens the rest from `N more`. A tracker summary over 420 characters clamps to five lines with `Show more`.
- Added: one browser test in `tests/plansDelete.test.mjs` for the pills, the strip, the cap and the summary.
- Adoption risk: low. A server without the review flags shows none of the new pills and keeps every project in the grid. Needs the engine change (#469) for the flags.
## 2026-12-11 (v2.156.0, opscenter: Plans Follow up through the runtime slot)

- Added: `POST /api/plans/follow-up` `{slug, context?}` starts one runtime session for a live project tracker with fp `plan-<slug>`, through the runtime slot of `server/runtime_slot.py`. The prompt is built on the server from the index (tracker path, ticket status, review flags, events that landed after the last write and the open Next steps) and states one neutral set of rules: verify against live, ask at a decision, never archive or delete, send nothing. A second press returns the live session. With no runtime command the route answers 501 `no runtime configured` and nothing starts.
- Added: a `Follow up` button on each active project card, which becomes `Open session` while the session is live, and a toast with the reason when the runtime is not configured.
- Not ported: the existing session picker. It reads a consumer's own session database, which the runtime slot contract has no verb for. A consumer that wants it can add a `sessions` verb to its runtime command and a later change can list from it.
- Added: tests for the prompt (flags, no tracker, unknown slug), the route against a fake runtime (start, second press, unknown slug, 501 by default) and one browser test for the button.
- Adoption risk: low. One new POST route, no new setting. A consumer with no runtime command sees the button answer 501 with the reason.
## 2026-12-11 (v2.155.0, opscenter: plan review flags, wrap up steps and the stuck plans badge)

- Added: each live active tracker in `GET /api/plans` carries `review` (`closed_out`, `open_steps`, `quiet_days`, `wrap_up`, `stuck`, `waiting`) and a tracker with only documentation and ticket close steps left carries `wrap_steps`. The ticket close pattern follows the configured project keys.
- Added: `PLANS_GATE_STATE`, an optional state file where a consumer's reconcile job records how many times it handed a tracker to an agent. A tracker handed over twice and still flagged is Stuck when also stale (behind, a placeholder, or not written for 2 days) and Waiting when written recently, because its open steps wait on an outside event. With no file, or a missing or unreadable one, both are null.
- Added: `plans.stuck_slugs()` and `plans_stuck` on `GET /api/badges`. With no state file it answers an empty list without reading the plans folder, so the badge call costs nothing for a consumer with no reconcile job.
- Added: 15 tests in `server/modules/plans_test.py` (the flags, the null state, a missing and an unreadable file, Stuck, Waiting and the turn between them, Behind, a placeholder, wrap up with and without a real step, another project key) and 2 assertions in `server/modules/badges_test.py`.
- Docs: DESIGN 12 plans paragraph, `plans/plan-page.md` and `SETTINGS.md`.
- Adoption risk: low. Two new keys on an existing payload and one optional setting. A consumer that reads neither sees no change.
## 2026-12-11 (v2.154.0, app: Search and the Jira backlog move onto the ds layer)

- Changed: Search takes the ds `PageHeader` (the title and chip come from the rail) and draws one `Section` over a `Panel` per source, with the count in the head. A search that has not started and a search with no match are the illustrated ds `EmptyState`.
- Changed: the Backlog tab draws its summary as `StatRow` with `StatTile` children (the high priority count takes the danger tone while nonzero), its list as one `Section` over a `Panel`, and an empty backlog as the illustrated ds empty state. The backlog table falls to cards on a phone and its actions start at the left edge and wrap inside the card, where the move button used to spill out of it.
- Fixed: a long file path in a Search hit wraps (`overflow-wrap: anywhere`) and no longer widens the page past a 390 px phone.
- Added: two tests in `tests/dsPages.test.mjs`, and Search and Backlog join its migrated list.
- Docs: DESIGN 12.133 records the batch.
- Stacked on the Team pages change (v2.107.0). Adoption risk: low, no server, route or setting change and every label and route is the same. Verified: tsc, app tests 241 of 241, axe over Search (empty and with results) and Backlog in both themes with no critical or serious finding, 390 px screenshots of the three views in both themes with no horizontal overflow and no console errors. Bundle: entry chunk 65.3 KB gzip (budget 70), first load 154.6 KB (budget 160). Backlog was checked against a fixture tracker slot, a live tracker is `not checked: needs a tracker system`.
## 2026-12-11 (v2.153.0, app: the Team pages move onto the ds layer)

- Changed: This cycle, Member reviews, Yearly review and Trends draw with the ds parts. A card with a head becomes a `Section` over a `Panel`, the stat rows become `StatRow` with `StatTile` children, a list that was tinted by a hue name (strengths, watch, blocked, needs from me) takes the state tone instead, and an empty page is the illustrated ds `EmptyState` while an empty block is the compact one.
- Changed: the sprint table, the open item list and the run ledger fall to cards on a phone (`mobile="cards"`). A year on Member reviews is an interactive `Panel` that opens the yearly review, so the whole tile is the control.
- Changed: the section labels that sat above a block (Engineers, Action items, Run ledger, Yearly reviews) are the `Section` heading, with the count and the filter box in its head.
- Added: three tests in `tests/dsPages.test.mjs` (stat tiles and section parts, state tones in place of hue names, the year tile), and the four Team pages join its migrated list.
- Docs: DESIGN 12.132 records the batch.
- Stacked on the first page batch (v2.101.0). Adoption risk: low, no server, route or setting change and every label and route is the same. Verified: tsc, app tests, axe over the four Team routes in both themes with no critical or serious finding, 390 px screenshots of the four routes in both themes with no horizontal overflow and no console errors. Bundle: entry chunk 65.3 KB gzip (budget 70), first load 154.7 KB (budget 160), unchanged. Yearly review with a saved review on file is `not checked: needs a yearly review record`, its empty state was captured.
## 2026-12-11 (v2.152.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.151.0, app: Alerts, Tickets that need my call, Links and Team move onto the ds layer)

- Changed: the Links page (and its Link health block) and the Team hub header draw with the ds parts. Links is a `Section` over a `Panel` per block, with the ds empty state. Team takes the ds `PageHeader`: the hub title and chip come from the rail, the four tabs are keyed items and the yearly review count is a tab count. The scope and nav tests accept a ds header.
- Changed: the Alerts and Tickets that need my call (`NeedsMe`) tabs draw with the ds parts. A card with a head becomes a `Section` over a `Panel`, the stat row is `StatRow` with `StatTile` children (a nonzero count takes its state tone, a zero stays muted), an alert kind is a `StatusPill` word (`failing`, `needs me`, `active`) so its colour comes from the one table, and a view switch count is a `Badge` instead of text in the label.
- Changed: the open ticket list shows its table as cards on a phone (`mobile="cards"`).
- Changed: a disabled action says why (`disabledReason`) instead of going grey. The ticket tab no longer repeats the header purpose line above its stat row.
- Added: `tests/dsPages.test.mjs` (7 tests: a migrated page imports from the ds layer and uses no kit card, every table of a migrated page falls to cards, the alert kinds are status words, the tiles are children of one `StatRow`). `tests/pageChrome.test.mjs` accepts a tile label as a prop. Later batches add their pages to the list in `dsPages.test.mjs`.
- Docs: DESIGN 12.131 records the batch, what the core kept and what it took.
- The Routing tab is not in this batch, its paging and wrapped reason are in another open change and it moves after that merges. Stacked on the ds layer change (v2.100.0). Adoption risk: low, no server, route or setting change and every label and route is the same. Verified: tsc, app tests 236 of 236, axe over the shell and over the migrated pages in both themes with no critical or serious finding (the Links hue tiles read 3.76 against 4.5 in the light theme, as before this change, they are decorative and hidden from the reader), 390 px screenshots of every migrated page in both themes with no horizontal overflow. Bundle: entry chunk 62.8 to 65.3 KB gzip, first load 153.7 to 154.7 KB (budgets 70 and 160). The ticket tab on state is `not checked: needs the tracker slot on`, its off state was captured.
## 2026-12-11 (v2.150.0, opscenter: the runners payload carries server decided queue and backup tones)

- Added: `infra.runner_tones(fleet, now)` and a `tones` object on `GET /api/infra/runners` with `queue` and `backup`. The queue tone is `warning` above `INFRA_QUEUE_WARN_ABOVE` waiting runs (default 3). The backup tone is `danger` when the provider's backup status is not `ok`, `warning` when the latest snapshot is older than `INFRA_BACKUP_WARN_AFTER_H` hours (default 30) or its time cannot be read, `success` otherwise. A tone is `null` with nothing to judge (no runner repo, no provider `backup()`), so a client hides it. A bad limit keeps the default.
- Added: 7 tests in `server/modules/infra_test.py` for the null state, the provider state, both limits, a naive time and a bad setting. `tones` is an optional field of `RunnerFleet` in `app/src/pages/infra/types.ts`.
- Docs: DESIGN 12.33 and `SETTINGS.md` (two new settings).
- Not here: the CI tab keeps its current tiles. Reading `tones` there is a follow up that stacks on the app layer work.
- Adoption risk: low. The field is new and a client that ignores it behaves as before.
## 2026-12-11 (v2.149.0, opscenter: Plans review pills, a wrap up strip, a document cap and a clamped summary)

- Added: the Plans page shows a `Stuck`, `Waiting`, `All tickets closed` or `Quiet N days` pill from the `review` flags of the engine change, so an active tracker the Behind check cannot catch is visible.
- Added: a project whose only open steps are documentation or a ticket close moves out of the active grid into a `Built, waiting on docs and ticket close` strip that lists those steps.
- Added: a project card lists three documents and opens the rest from `N more`. A tracker summary over 420 characters clamps to five lines with `Show more`.
- Added: one browser test in `tests/plansDelete.test.mjs` for the pills, the strip, the cap and the summary.
- Adoption risk: low. A server without the review flags shows none of the new pills and keeps every project in the grid. Needs the engine change (#469) for the flags.
## 2026-12-11 (v2.148.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.147.0, app: the CI tab reads the server decided runner tones)

- Added: `app/src/lib/runnerTones.ts` (`toneOf`, `toneHint`, `backupPill`). The `jobs queued` and `last state backup` tiles on the CI tab take their tone from `tones` of `GET /api/infra/runners`, with a word beside the number (`backing up`, `older than expected`, `reported a problem`) so a tone is never colour alone. The backup status pill follows `tones.backup`.
- Added: `tests/runnerTones.test.mjs` (4 tests: null state, on state, the pill fallback and the page source). It is part of `npm test`.
- Changed: with no `tones`, a null tone or an unknown word the tiles keep the neutral hue and the pill keeps its old rule, so an older server shows what it showed before.
- Docs: DESIGN 12.33.
- Adoption risk: low. App only, no route, no setting. Stacks on the runner tones PR and the ds layer PR.
## 2026-12-11 (v2.146.0, opscenter: plan review flags, wrap up steps and the stuck plans badge)

- Added: each live active tracker in `GET /api/plans` carries `review` (`closed_out`, `open_steps`, `quiet_days`, `wrap_up`, `stuck`, `waiting`) and a tracker with only documentation and ticket close steps left carries `wrap_steps`. The ticket close pattern follows the configured project keys.
- Added: `PLANS_GATE_STATE`, an optional state file where a consumer's reconcile job records how many times it handed a tracker to an agent. A tracker handed over twice and still flagged is Stuck when also stale (behind, a placeholder, or not written for 2 days) and Waiting when written recently, because its open steps wait on an outside event. With no file, or a missing or unreadable one, both are null.
- Added: `plans.stuck_slugs()` and `plans_stuck` on `GET /api/badges`. With no state file it answers an empty list without reading the plans folder, so the badge call costs nothing for a consumer with no reconcile job.
- Added: 15 tests in `server/modules/plans_test.py` (the flags, the null state, a missing and an unreadable file, Stuck, Waiting and the turn between them, Behind, a placeholder, wrap up with and without a real step, another project key) and 2 assertions in `server/modules/badges_test.py`.
- Docs: DESIGN 12 plans paragraph, `plans/plan-page.md` and `SETTINGS.md`.
- Adoption risk: low. Two new keys on an existing payload and one optional setting. A consumer that reads neither sees no change.
## 2026-12-11 (v2.145.0, opscenter: the runners payload carries server decided queue and backup tones)

- Added: `infra.runner_tones(fleet, now)` and a `tones` object on `GET /api/infra/runners` with `queue` and `backup`. The queue tone is `warning` above `INFRA_QUEUE_WARN_ABOVE` waiting runs (default 3). The backup tone is `danger` when the provider's backup status is not `ok`, `warning` when the latest snapshot is older than `INFRA_BACKUP_WARN_AFTER_H` hours (default 30) or its time cannot be read, `success` otherwise. A tone is `null` with nothing to judge (no runner repo, no provider `backup()`), so a client hides it. A bad limit keeps the default.
- Added: 7 tests in `server/modules/infra_test.py` for the null state, the provider state, both limits, a naive time and a bad setting. `tones` is an optional field of `RunnerFleet` in `app/src/pages/infra/types.ts`.
- Docs: DESIGN 12.33 and `SETTINGS.md` (two new settings).
- Not here: the CI tab keeps its current tiles. Reading `tones` there is a follow up that stacks on the app layer work.
- Adoption risk: low. The field is new and a client that ignores it behaves as before.
## 2026-12-11 (v2.144.0, repo reviews: owner approval of the owner's own PR, and a no refresh peek)

- Added: `POST /api/repo-reviews/approve` (also in `server/routes.py`). On the lane repo, an open non draft PR of the owner whose only red check is the configured review check gets an `approval` offer on its Needs me row, and the new `Approve this head` button submits the owner approval as a second account, pinned to the head the owner saw. The account lives in its own gh config dir, so the owner's own sign in is never used or changed. The route refuses a moved head, a draft, a conflict, a PR that is not the owner's, another repo, a missing or wrong sign in. It reads the review back by id, hides the PR as acted on, writes one local time line to an approvals log, and treats a second click on the same head as done.
- Added: `approver` in `review_config.py` (`login`, `check`, `gh_config`, `log`, `kick_workflow`, `kick_ref`, `kick_wait_s`, `kick_step_s`). No `login` is the null default: no offer, no `approval` key on any row, and the route answers 501 without running anything. `kick_workflow` is optional and only asks a merge sweep to look again once the review check passes on that head.
- Added: `repo_reviews.peek()`, the cached view with no refresh and no host call, for a caller that must never trigger a read.
- Added: `repo_reviews_approve_test.py` (30 tests, the configured state and the null state, all on a fake `gh` that logs the config dir of each call).
- Adoption risk: low. Nothing changes until `approver.login` is set, and the new route is a POST behind the same origin and loopback guard as `rerun`.
## 2026-12-11 (v2.143.0, pr landing: plan-only cards and the reach of marking a draft ready)

- Added: `pr_landing.plan_only`, for an engineer PR held only by the plan gate. The card asks for Let the plan run, says it is not a PR approval and that nothing merges, names the one risk (the plan job runs from the PR's own branch), and carries `plan_only: true`. A PR the review lane escalated is unchanged.
- Added: `pr_landing.ready_reach` and `ready_says`, the plain words a Mark ready for review confirm shows: which roots a merge would apply once a parked draft is ready, from the PR file list and the roots file alone. An unreadable file list is said plainly, never treated as nothing to warn about, and the text never says the click merges anything.
- Added: `identity_appliers`, `identity_prefix` and `app_infra_pattern` in the landing config. None set is the null default: no root is read from an app folder and no change is called an identity change. `shared_modules` and `apply_tier` apply as before.
- Added: 7 tests in `pr_landing_test.py`.
- Adoption risk: none. Nothing calls the new functions until a platform review page uses them.
## 2026-12-11 (v2.142.0, platform reviews page: Mark ready for review button and the Live column on Recently shipped)

- Added: on My PRs, a parked draft whose hold carries `can_mark_ready` shows `Mark ready for review`. The confirm shows what the server said a merge would apply (`ready_says`) and, for a draft whose gate is not met, that the click skips the wait. The card flips to the marked ready state at once and the server keeps it there until the code host agrees.
- Added: a Live column on Recently shipped (live, not yet live, could not check), with the apps and the lane's detail in the tooltip. Empty when the lane has no verdict.
- Adoption risk: none on its own. The button only appears when the server sends `can_mark_ready`, which needs the mark-ready change (`POST /api/platform-reviews/mark-ready`) to be merged first.
## 2026-12-11 (v2.141.0, platform reviews: Mark ready for review on a parked draft, the live badge on shipped rows)

- Added: `POST /api/platform-reviews/mark-ready`. It runs `gh pr ready` for one of the owner's own parked drafts and nothing else (no merge, no label, no check bypass). It re-reads the PR live and refuses a moved head (409), a closed or ready PR (409), a PR that is not the owner's (403) and bad input (400). `dry_run` answers what it would do and writes nothing, the write is read back and a draft that still reads as a draft is a 502, one `marked_ready` decision is logged with the words the confirm showed, and a second click on the same head is done with no second write.
- Added: a parked draft's hold carries `can_mark_ready` and `ready_says` (what merging would apply, from the changed files cached per head and the roots file. An unreadable list is said plainly). A live fix session takes the button away. A landed click hides the draft for 120 seconds so a stale list never flips the card back, and a lane note that still says draft reads as marked ready.
- Added: a shipped row carries the lane's `live` badge (`live`, `not_yet`, `unchecked`), trimmed. None when the lane has no verdict.
- Null default: with no `plan_repo` or `owner` the route is a 501 before anything is read.
- Added: `platform_reviews_mark_ready_test.py` (14 tests) and the new route in the 501 test of `server_test.py`.
- Adoption risk: low. Stacked on the plan-only and ready-reach change (pr_landing). The UI button comes in a separate change on the design layer branch.
## 2026-12-11 (v2.140.0, builds: a run label, a release landed check and a conditional run list read)

- Added: `main_labels` in the builds config names a run on main of a pipeline, and every run in the feed carries `label`, so a workflow that is a production apply on main and a trial on a branch no longer reads as one thing.
- Added: `release_landed` in the builds config, a built in landed reader for a product shipped as a tagged release: the newest release against the version file on main, with a `pending` line when main is ahead and the read errors named in the block.
- Changed: the run list of each workflow is read with `If-None-Match` and a 304 replays the cached list, under one lock because the feed reads from four threads. A non 200 answer never replaces the cached list.
- Added: 3 tests in `server/modules/builds_test.py` (the label on main and on a branch, the 304 replay and the error that keeps the cached list, the release check with a failed read), and the fake host in that file now answers a conditional run list read.
- Docs: DESIGN 12.20a.
- Adoption risk: low. With none of the new keys set the feed is unchanged apart from the extra `label` field and fewer billable reads.
## 2026-12-11 (v2.139.0, builds: a guarded Stop for active builds, by process id only)

- Added: `POST /api/active-builds/stop`, present only when the builds provider has `stop_build(id)`. It authorises `active-builds.stop` (read never grants it), re-reads the source live and fails closed on an unreadable one, answers a dry run by default, needs the typed build title and an approval bound to the row as read now, reads the result back before saying `stopped`, and writes one audit line per attempt.
- Added: `server/modules/procstop.py`, the helper a provider uses to stop by recorded process id: it re-reads the process table, checks the command line with the provider's own test, signals the id and its direct children, and refuses on an empty table or a reused id. No name pattern kill.
- Added: a row carries `stoppable`, true only when the provider says so.
- Tests: 9 in `server/optional_test.py` (dry run, authorisation, typed title and approval, a restarted build, read back, a failed provider, unmarked and ended builds, an unreadable source, no route without the method) and 5 in `server/modules/procstop_test.py`.
- Docs: DESIGN 12.94 describes the route in place of the held back note.
- Adoption risk: none without `stop_build`. A consumer opts in by adding the method and marking rows `stoppable`.
## 2026-12-11 (v2.138.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.137.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-11 (v2.136.0, app: Alerts, Tickets that need my call, Links and Team move onto the ds layer)

- Changed: the Links page (and its Link health block) and the Team hub header draw with the ds parts. Links is a `Section` over a `Panel` per block, with the ds empty state. Team takes the ds `PageHeader`: the hub title and chip come from the rail, the four tabs are keyed items and the yearly review count is a tab count. The scope and nav tests accept a ds header.
- Changed: the Alerts and Tickets that need my call (`NeedsMe`) tabs draw with the ds parts. A card with a head becomes a `Section` over a `Panel`, the stat row is `StatRow` with `StatTile` children (a nonzero count takes its state tone, a zero stays muted), an alert kind is a `StatusPill` word (`failing`, `needs me`, `active`) so its colour comes from the one table, and a view switch count is a `Badge` instead of text in the label.
- Changed: the open ticket list shows its table as cards on a phone (`mobile="cards"`).
- Changed: a disabled action says why (`disabledReason`) instead of going grey. The ticket tab no longer repeats the header purpose line above its stat row.
- Added: `tests/dsPages.test.mjs` (7 tests: a migrated page imports from the ds layer and uses no kit card, every table of a migrated page falls to cards, the alert kinds are status words, the tiles are children of one `StatRow`). `tests/pageChrome.test.mjs` accepts a tile label as a prop. Later batches add their pages to the list in `dsPages.test.mjs`.
- Docs: DESIGN 12.131 records the batch, what the core kept and what it took.
- The Routing tab is not in this batch, its paging and wrapped reason are in another open change and it moves after that merges. Stacked on the ds layer change (v2.100.0). Adoption risk: low, no server, route or setting change and every label and route is the same. Verified: tsc, app tests 236 of 236, axe over the shell and over the migrated pages in both themes with no critical or serious finding (the Links hue tiles read 3.76 against 4.5 in the light theme, as before this change, they are decorative and hidden from the reader), 390 px screenshots of every migrated page in both themes with no horizontal overflow. Bundle: entry chunk 62.8 to 65.3 KB gzip, first load 153.7 to 154.7 KB (budgets 70 and 160). The ticket tab on state is `not checked: needs the tracker slot on`, its off state was captured.
## 2026-12-11 (v2.135.0, reviews: a quiet line for an empty Needs me list)

- Added: `QuietLine` in `pages/reviews/parts.tsx` and its `.rh-quiet` style, one line with a still success dot that replaces the large empty state where the page has other sections that carry content.
- Changed: an empty Needs me list on a repo page and on the team page uses it. The text is unchanged.
- Not changed: the platform Needs me empty state keeps its explanation of what lands there, and the vendor secrets list keeps the plain empty state, because it also shows when the source could not be read and must not read as all clear.
- Added: 3 tests in `app/tests/quietLine.test.mjs`, wired into `npm test`.
- Adoption risk: low. A consumer page that imports `parts` gains an export, nothing is removed.
## 2026-12-11 (v2.134.0, infrastructure: Run now from the scheduled job dialog)

- Added: the dialog of a scheduled job on Infrastructure has a Run now button. It posts to the existing `POST /api/cron-pulse/<id>/run` through the same helper as the watcher chips on Pull requests, and a toast says started, already running or queued, or why it could not start. A paused job shows the button disabled with the reason.
- Added: `lib/jobRun.ts`, the pure rule for the button, and 4 tests in `app/tests/jobRun.test.mjs` (wired into `npm test`).
- Changed: the button is hidden while the cron pulse is not available, so a consumer with no scheduler sees no button that would fail. The server route already accepted any job id, so there is no server change.
- Adoption risk: low. The dialog gains one button and one shared poll that the Scheduled jobs tab did not have before, the same 20 second poll the Reviews page already runs.
## 2026-12-11 (v2.133.0, gates: the plans reconcile and sprint close gates cover more stale shapes)

- Added: `plans_reconcile_gate.py` also wakes for a tracker whose tickets are all Closed while it is active, one not written for `PLANS_QUIET_DAYS` (default 7), and one with an open doc step after a doc was published (read from `approve-applied.jsonl`, `GATE_APPLIED` to move it). They come from the tracker fields the Plans API already sends, and a server `review` block wins when one is sent. The wake text lists every reason. A tracker that is only a skeleton or Behind keeps the fingerprint it had.
- Added: `sprint_close_gate.py` also wakes for a backlog ticket (in no sprint) or a ticket stranded in a future or closed sprint that picked up work, and for a parked ticket whose proof time passed, from `backlog_changed`, `rollover_changed` and `verify_due_new` of the scanner payload. A failing backlog, rollover or verify due pass alerts after two in a row.
- Changed: a failed scan is retried once after `SPRINT_CLOSE_RETRY_S` seconds (default 20) before it counts, and the alert keeps the tail of stderr.
- Added: 7 tests in `plans_reconcile_gate_test.py` and 5 in `sprint_close_gate_test.py`. The gates README names the new rules.
- Not ported here: the change request scan and the proof run start of the sprint gate, which depend on consumer scripts.
- Adoption risk: low. A scanner that does not send the new payload fields, and a Plans API without ticket status or mtime, behave as before.
## 2026-12-11 (v2.132.0, team: the run ledger gets the shared filter bar and a row cap)

- Added: `components/FilterBar.tsx` and `lib/tableFilters.ts`, a list filter bar with search (F), facet dropdowns with live counts, Show only chips, removable pills, Clear all and an N of M line. OR inside a facet, AND across facets, the state in the URL.
- Changed: the Team run ledger replaces its single text box with the bar (engineer and sprint facets, low completion and high carryover chips) and shows the newest 20 rows. Show all lifts the cap and so does any active filter, so a match on an older run is never hidden. The ledger rows are now sorted newest first before the cap is applied.
- Added: 7 node tests in `app/tests/tableFilters.test.mjs` (6 on the filter logic, 1 on the ledger wiring), wired into `npm test`. DESIGN 12.49 describes the bar.
- Adoption risk: low. A ledger of 20 rows or fewer looks as before apart from the bar. The `tp-filter` style stays for the performance page.
## 2026-12-11 (v2.131.0, spend: Team seats are numbered and an estimate is told apart from the billed spend)

- Changed: the Spend page numbers the Team seats (Team 1, Team 2) in pool order when there is more than one account of that kind, follows the seat in use for the session and weekly tiles, and says the next account serves when a weekly cap is reached. A single seat reads as before. A card shows the account email when the provider sends one, and a standby or last resort badge instead of fallback.
- Added: `server/modules/model_accounts.py` passes the optional `email`, `auth` (a short lowercase word) and `token_expires_utc` of a reading, and a `spend` flagged `estimate` with `estimate_note` and `estimate_since_utc`. An estimate is not recorded as a billed spend snapshot.
- Changed: a spend flagged as an estimate is labelled Hermes estimate on the tile, the card and the daily chart note, and it is never used as the billed base of the month projection or of the outside Hermes figure.
- Added: 2 tests in `server/modules/model_accounts_test.py` and 4 in `app/tests/spendSeats.test.mjs` (wired into `npm test`). DESIGN 12 model accounts paragraph names the optional fields.
- Adoption risk: low. A provider that sends none of the new fields gets the page as before. The seat number needs a second Team account to show.
## 2026-12-11 (v2.130.0, opscenter: a shared read through cache for code host reads)

- Added: `server/modules/gh_cache.py`, one place a module reads code host REST data through so every cron, gate and the server on a host stay under one hourly budget. `conditional_get` and `paginated_get` send `If-None-Match` and replay the kept body on a 304, which is not charged. `immutable_get` keeps data that cannot change (the jobs of a completed run). A rate limit starts a hold that no gh process breaks and that a restart honours. Errors fail closed and never read as an empty list, and `fresh=True` skips the validator for the read that proves a write. Reads of one path from several threads share one gh call.
- Added: `server/modules/gh_cache_testkit.py`, a fake `gh api -i` for tests of this module and of any module that reads through it, and 79 tests in `server/modules/gh_cache_test.py`. 5 of them are new for the core and cover the defaults: no binary path baked in, the folder under the ops center root, nothing written while no folder is configured, the folder variable and `off`.
- Added: settings `GH_CACHE_DIR`, `GH_CACHE_GH_BIN` (SETTINGS.md regenerated). DESIGN 12.116 and the modules README describe the module.
- Found on a real consumer: one server refresh re-read the same pull request comments, files and commits every time and spent the hourly budget. With the cache, an unchanged refresh costs no charged call.
- Adoption risk: low. Nothing in the core calls the module yet and it writes nothing until a folder is configured. A consumer opts in per module.
## 2026-12-11 (v2.129.0, gates: a wake gate for the backlog grouping session)

- Added: `opscenter/gates/backlog_group_gate.py` runs `eng_curate.py pending` and wakes a model only when its `wake` verdict is true (3 new open single entries, or 1 once the last pass is 48 hours old, or an oversized workstream that grew). Quiet ticks cost no model run. The candidate list goes to `<GATE_STATE_DIR>/backlog-group-pending.json` and the wake text names the new ids.
- Added: a failing tool or output without a `wake` field stays silent for three runs and then wakes once a day with the error, the same back-off as the other gates. `BACKLOG_GROUP_TOOL` overrides the script path.
- Added: 5 tests in `gates/backlog_group_gate_test.py` (quiet, wake with the file, the third failure, no verdict, streak reset) and a row in `gates/README.md`.
- Remaining: the `pending` command itself is in the curation pull request, so this gate wakes only once that is merged.
- Adoption risk: low. Nothing runs until a consumer creates the scheduled job behind it.
## 2026-12-11 (v2.128.0, backlog curation: workstream matching, group and workstream commands, pending and duplicate candidates)

- Added: `server/modules/eng_curate.py` scores a new finding against each open workstream as a whole (its text plus its members' titles and body starts, floor 0.19, lead 1.25, shared references capped at 0.05) when no single entry matches. `add` appends to a clear winner of the same kind and bucket and the scheduled `run` folds into it, both undoable as before.
- Added: the commands `workstream` (write a workstream that lists and folds at least two members), `group` (fold into an existing one), `pending` (open single entries with workstream and sibling hints, a shortlist of up to 25 duplicate pairs, workstreams over 15 members and a wake verdict, writes nothing) and `mark` (record what the session has seen). `similar` also names a matching workstream. A bad member answers a JSON error and exit 2.
- Added: `run` stores the open count per bucket and `summary` returns it as `counts`.
- Added: 27 tests in `server/modules/eng_curate_test.py` (workstream document, routing, no routing on shared references alone, never across buckets, group and workstream refusals, the wake rules, hints, duplicate pairs, oversized workstreams), 47 pass with `eng_backlog_test.py`. Not checked: the page, a live backlog.
- Adoption risk: low. A consumer with no workstream entry sees no change, and nothing new is applied without a command except the fold of a clear workstream match, which the scheduled pass already did for single entries. The page hints and the wake gate are separate pull requests.
## 2026-12-11 (v2.127.0, app: the ds layer binds the kit hub page parts to the app)

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
## 2026-12-13 (v2.126.0, changelog: every change is a fragment and a fold writes the combined files)

- Changed: a change no longer edits `CHANGELOG.md`. It adds `changelog.d/YYYY-MM-DD-<slug>.md` (a heading text line, a blank line, the bullets) and carries no version. After a merge, `.github/workflows/fold.yml` runs `checks/fold-fragments.py`, which gives each fragment the next minor version above every tag and every heading, writes the entries newest first at the top of `CHANGELOG.md` and deletes the fragments, then opens one bot pull request from `bot/fold` that merges on green. The release step tags every new entry.
- Changed: a new design section is `opscenter/design.d/<slug>.md` starting `### <title>` with no number; the fold numbers it 12.N and appends it to chapter 12. The generated `opscenter/SETTINGS.md` is rewritten by the fold and only the fold's pull request is held to `--check`.
- Changed: `opscenter/app` runs every unit test it finds in `tests/` (`tools/run-unit-tests.mjs`) instead of a list in `package.json`; a test that imports the shared browser or the browser gate stays in `npm run test:browser`.
- Changed: `checks/check-changelog.py` asks for a fragment instead of a `CHANGELOG.md` edit, and fails a pull request that edits `CHANGELOG.md` or `opscenter/SETTINGS.md` or adds a numbered `### 12.N` heading to `opscenter/DESIGN.md`. `checks/auto-release.py` releases every untagged entry above the newest tag in one commit, oldest first, each with its own notes and gallery.
- Why: every pull request added a top entry, a settings row and a design section to the same files, so each merge made every other open pull request conflict and only one could be ready at a time. This is the organisation's rule "Shared append-only files": a file many pull requests append to is one file per addition plus an assembler.
- Added: `checks/fold-fragments.py` with `--check` and 12 tests, 6 tests for the multi-entry release decision, 5 for the new changelog rules and 5 node tests for the test discovery.
- Adoption risk: medium. A consumer that mirrors `CHANGELOG.md` sees the same entries, one fold later than the merge. A consumer that copies `checks/check-changelog.py` or the release workflow must take the new pair together with `changelog.d/`.
## 2026-12-11 (v2.125.0, backlog: a tackle session gets the scope rule for its kind)

- Changed: the tackle item for a Debt and improvements entry now carries a scope rule before the entry body. An improvement is built exactly as written and asks before the scope grows. A debt entry fixes the root cause where safe and needs an explicit yes before anything destructive, any risk acceptance or any change to another team's component.
- Changed: the item also tells the session to update the entry's Status line in the source file when the work is done.
- Added: 1 test in `server/modules/eng_backlog_test.py` for each kind, an unknown kind, and the rule coming before the entry body that is cut at 6000 characters.
- Adoption risk: low. Only the text a session starts with grows. The slot, the routes and the item keys are unchanged.
## 2026-12-11 (v2.124.0, action center: the Routing tab pages its long lists)

- Changed: the Routing tab shows 25 rows of the considered and routed away lists, and a "Show n more (m left)" button adds 25 per click. The first page returns when the view changes.
- Changed: the "what happened" cell shows a short outcome pill and the reason as wrapping text, so a long reason no longer squeezes the Input column.
- Added: `lib/routingPage.ts` with `capRows`, `moreLabel` and `splitFate`, and 4 node tests in `tests/routingPage.test.mjs`. `tsc` passes.
- Adoption risk: low. A list of 25 rows or fewer looks the same as before.
## 2026-12-11 (v2.123.0, action center: the Completed log shows a week of days at a time)

- Changed: the Completed tab shows the newest 7 day groups, and a "Show older days, n more" button adds 7 more per click. Months of history no longer render at once.
- Changed: switching between Completed and Dismissed resets the cap, and a filter shows every match so a hit on an older day is never hidden.
- Added: `lib/dayCap.ts` with `visibleDays` and `olderDays`, and 4 node tests in `tests/dayCap.test.mjs` (the first week, adding weeks, the filter state, a short log and a bad cap). `tsc` passes.
- Adoption risk: low. A log of 7 days or fewer looks the same as before.
## 2026-12-11 (v2.122.0, opscenter: board build hardening)

- Added: `OPSCENTER_SCHEDULE` (the zone, weekdays, hours, slot and grace of the collectors, and how old the analysis may be). With it set, each monitor row carries `lapsed` and the board carries `synth_stale`, both decided on the server so a page only shows a verdict, and a quiet weekend or night is never a lapse. A missing or unreadable stamp fails closed. Unset, neither key is written.
- Added: `freeze.json` carries `sync` (`ok`, `last_ok`, `error`, `stale`) when a freeze sync status file exists, so a stopped job or a lapsed sign-in shows instead of a quiet old calendar. Settings `OPSCENTER_FREEZE_SYNC_STATUS` and `OPSCENTER_FREEZE_SYNC_STALE_H` (default 36).
- Added: one bundler at a time. A second run exits and writes nothing, or waits with `--wait`. Settings `OPSCENTER_BUNDLE_LOCK` and `OPSCENTER_BUNDLE_WAIT_S`.
- Changed: the bundle writes each file atomically and not at all when the content is unchanged, so a reader never sees half a file and a watcher sees no change for an unchanged dataset. `board_build.main` takes `argv`.
- Added: 18 tests in `engine/board_build_test.py` (null state, bad schedule, the weekday rules, a schedule that is not New York, the freeze sync cases, the lock and the quiet write). The 9 existing tests pass unchanged.
- Found on a real consumer: a collector that stopped overnight read as a failure every morning, and a stopped freeze sync left a stale calendar on the header with no sign.
- Adoption risk: low. With none of the new settings the bundle writes the same data as before, apart from the atomic write.
## 2026-12-11 (v2.121.0, reviews: a privileged card says its plan is stale when main moved past it)

- Added: `superseded(s)` in `server/modules/card_brief.py`. For a privileged run on main it lists the commits main took after the run's commit that change a file declaring a resource the plan touches. It is empty for any other card, when main has not moved, and when git cannot answer.
- Changed: a stale card carries `superseded` and a warning that says to reject it, because approving applies the older code and undoes that change. It skips the open PR check, and the auto-approve rule never clears it.
- Changed: the privileged review card shows a `superseded by <sha>` tag, hides Approve and offers Reject, and the brief header reads "Superseded, reject this run".
- Added: 1 test in `server/modules/card_brief_test.py` covering the stale state, the auto rule, a run off main, another lane, an empty sha, main not moved and git failing.
- Depends on the terraform card facts change (`main_changes_since`, `files_defining` at a ref).
- Adoption risk: low. With no later commit on the touched files, nothing changes.

## 2026-12-11 (v2.120.0, opscenter: the automation approve route)

- Added: `POST /api/automation/approve`. The app already posted the buttons and the Approve step of an automation card to it (`apiAutomationApprove`), and the core had no route behind it, so every click answered 404. `server/modules/automation_approve.py` reads the stored card, so the client only names it: a closed card or a button the card does not carry answers 409 with no write, and run ids come from the stored button. The two image build buttons run through `image_watch.act`, which re-reads the live run first. Any other kind goes to the optional provider `OPSCENTER_AUTOMATION_PROVIDER` (`handle(kind, card, button, payload)`). With no provider a kind nobody handles answers 400 and never a 5xx. A 200 with `resolve` marks the board item handled.
- Added: 10 tests in `server/modules/automation_approve_test.py` (null state, bad body, closed card, a button the card lacks, provider on, provider failure, provider declines, bad provider file, built-in rerun with fake binaries) and 1 in `server/server_test.py` (the route is registered and answers over HTTP with no provider).
- Docs: DESIGN 12.115, the two notes in 12.67 that kept the route out, `modules/README.md`, `SETTINGS.md`.
- Adoption risk: low. The route is new and a consumer that serves its own handler for this path keeps it. No page route changed, so `routes.lock.json` is untouched.

## 2026-12-11 (v2.119.0, lan login: the lockout counts strikes inside a window and its numbers are parameters)

- Changed: `server/modules/lan_login.py` kept one counter per address that only a good sign in cleared, so four slips spread over a week left the address one slip from a five minute lock. It now keeps the time of each wrong password and counts only those inside the window. A lock ends when the oldest strike of the last five is five minutes old. A locked address is still refused without checking the password and its refusals add no strike.
- Added: `LanLogin(lock_after=5, lock_seconds=300)` and the settings `OPSCENTER_LAN_LOCK_AFTER` and `OPSCENTER_LAN_LOCK_SECONDS`. Unset, zero, negative or not a number keeps the default, so the gate never opens on a typo. `Retry-After` follows the setting.
- Changed: the table of tracked addresses is capped at 1024 entries, expired ones go first and then the least recent, so a scan from many addresses cannot grow it without end.
- Added: 6 tests, 4 in `server/modules/lan_login_test.py` (slips far apart, the lock end, the parameters, the cap) and 2 in `server/lan_access_test.py` (defaults on bad values, the environment). 43 pass in the two files.
- Adoption risk: low. Defaults are the old numbers. Only the slow slip case changes, in the safer direction for the person at the keyboard and with no change for a burst of five.
## 2026-12-11 (v2.105.0, reviews: terraform card facts for a stale plan and a role shown by id)

- Added: `main_changes_since(sha, files)` in `server/modules/tf_context.py`, the commits main took after a run's commit that change given files, newest first. It returns an empty list for a short or missing sha or no files and raises `CtxError` when git cannot answer.
- Changed: `files_defining(resources, ref)` reads the declaring files at a given commit, default still main, and the memo key carries the ref.
- Added: `role_label(at)`. A role assignment whose plan name is "known after apply" now shows the role by its id, resolved through the optional `TF_CONTEXT_ROLE_NAMES` file (a JSON object of role id to name), else a short id, instead of showing the placeholder as a role. Null default: no file, a short id.
- Changed: access rows carry `role_raw` beside `role`. The move check and the sign-in grant rules in `card_brief.py` read `role_raw`, so naming a role from its id never widens what an auto-approve rule accepts. Added the Key Vault Reader meaning.
- Added: 2 tests in `server/modules/tf_context_test.py` (later main commits and ref reads against a scratch origin, role naming with no file, a file, a bad file and the raw name kept). The card brief suite still passes (67 tests).
- Docs: DESIGN 12 tf_context paragraph and `SETTINGS.md` name the new setting.
- Adoption risk: low. With no role file the only visible change is a short id where the card used to show a placeholder.
## 2026-12-12 (v2.104.0, changelog versions: a stacked pull request is held only to the tags its branch can reach)

- Changed: `checks/check-changelog-versions.py` listed every release tag for every pull request. A pull request into a branch other than `main` (a stacked one) was then failed with "is a tag with no heading" for each tag cut on `main` after the stack was built, and with "has a heading but no tag" for its own number once `main` moved past it, although its `CHANGELOG.md` could not hold those tags. A pull request into a branch other than `main` is now held only to the tags that branch can reach (`git tag --merged HEAD`). A pull request into `main` and the merge queue see every tag, as before, so a number another change took is still caught before the merge, and a stacked pull request is checked against every tag when it is retargeted to `main`.
- Added: 2 tests in `tests/test_changelog_versions.py` for the tag scope.
- Adoption risk: low. Nothing changes for a pull request into `main`; the check is only more permissive for a stacked pull request, and the merge queue still enforces the numbers.
## 2026-12-11 (v2.103.0, lan login: a trusted device is written back at most hourly)

- Changed: `LanLogin._valid` rewrote the whole state file on every request from a trusted device, to slide its 180 days. It now writes only when the last recorded use is an hour old or more, so a page of requests is not a page of file writes. The device still slides and the signed in answer is the same.
- Added: 1 test in `server/modules/lan_login_test.py` (twenty requests in a minute change no byte of the state file, one after an hour does).
- Adoption risk: low. The recorded last use and expiry can lag by up to an hour, which no screen needs more exactly than that.
## 2026-12-11 (v2.91.0, workflow-lint: a global npm tool at an exact version is allowed)

- Changed: `core-ci.py workflow-lint` flagged every `npm install`, including `npm install -g <tool>@<exact version>`, which installs a pinned command line tool and not a project's dependencies, so there is no lockfile for `npm ci` to use. A global install at an exact `X.Y.Z` version now passes; a global install without one, a range, or a local `npm install` still fails.
- Added: one test in `tests/test_core_ci.py` for the allowed and the refused forms.
- Found on a real consumer: a stacks repository installs `windmill-cli@1.795.0` and corepack in its sync workflows, which kept it from passing the lint while every other rule was met.
- Adoption risk: low. The rule only gets narrower in what it refuses; no consumer that passed before fails now.

## 2026-12-10 (v2.90.0, plans: delete to a 30 day trash, Replace or Keep both on a taken name, duplicate flags)

- Changed: archiving or restoring a plan whose name was already taken at the destination failed with "Rename one of them first", and the page gave no way to act on it. `server/modules/plans.py` now raises a `Collision` (a `Conflict`, still 409) whose body carries both copies and a free `keep_both_to` name, and `POST /api/plans/archive` and `/restore` accept `on_conflict` of `replace` or `keep_both`. Replace moves the copy it replaces to the trash first, so nothing is lost. Any other value is 403. The Plans page shows the two copies side by side and offers Keep both or Replace.
- Added: `POST /api/plans/delete` and `/undelete`. Delete moves a plan file or a whole project, live or archived, to `.trash/` in the plans folder (never a tracker alone) and the page asks for the name typed first. The trash is hidden from the index and from every path the API accepts, an entry is named by its UTC stamp and original path, entries older than 30 days are purged the next time something is deleted, and Undo on the Archive tab puts one back by the same collision rule. The index carries `trash` and `trash_days`.
- Added: `twin` (the same name live and archived) and `similar` (a live item with the same title or ticket set under another name) on each plan, shown as the Also archived, Also live and Possible duplicate pills.
- Added: `.actions.jsonl` in the plans folder, one line per move, delete, undelete and purge. A failed write goes to stderr and never blocks the move.
- Added: 13 tests in `server/modules/plans_test.py`, 1 in `server/server_test.py` (the 409 body, `on_conflict`, delete and undelete over HTTP), 1 in `gates/plans_reconcile_gate_test.py` (an automatic archive that hits a collision stays a plain failure and sends no `on_conflict`) and 3 in `app/tests/plansDelete.test.mjs` (collision dialog, restore with Replace, typed delete then Undo), wired into `npm run test:browser`.
- Docs: DESIGN 12 plans paragraph and `plans/plan-page.md` name the new routes, the collision body and the trash.
- Found on a real consumer: a project name sat live and archived at once, which made every Archive of it fail with advice the page could not act on. The twin flag makes that visible before the click.
- Adoption risk: low. Delete is new and asks for the typed name, an archive onto a free name behaves as before, and a client that never sends `on_conflict` still gets a 409 on a taken name, now with a body it can ignore. A consumer with its own Plans page keeps working and gains the routes when it reads `collision` and `trash`.

## 2026-12-10 (v2.89.0, license: Apache-2.0 with a NOTICE)

- Changed: `LICENSE` is now the unmodified Apache License 2.0 (was MIT) and a root `NOTICE` credits the original creator, as the Apache-2.0 section 4(d) requires of anyone who redistributes the code or a derivative. README license line updated.
- Changed: `checks/check-sanitised.py` treats `NOTICE` like `LICENSE` as an identity file, since it names the original creator by necessity.
- Adoption risk: low. No behaviour changes; a consumer that copies this repo keeps the NOTICE.

## 2026-12-02 (v2.88.0, hermes: a disk-free watch for the agent host)

- Added: `hermes/disk-watch/hermes_disk_watch.py`, a read only script for a no-agent scheduled job that fails when free space on the volume of the agent home is under a limit (10 GiB, `HERMES_DISK_LOW_GIB`) or cannot be read, and prints nothing while healthy. A full disk made the agent fail every write and a phone app lose its connection on a consumer host, with no signal until someone read a log. A path that does not exist yet is measured on its nearest parent. It never deletes anything.
- Added: `hermes/disk-watch/README.md` with the install command, the parameters and the advice to clear on a higher line than the raise line when a consumer keeps its own action list, and 7 tests in `tests/test_disk_watch.py` (healthy, low with the sizes named, exactly at the limit, unreadable volume, limit parameter and bad values, nearest parent, exit codes).
- Found on a real host: free space read 6.6 GiB at one refresh and 25 GiB at a later check in the same session with no clean-up by hand, so the limit is a guess from a single reading and the watch makes it a parameter.
- Remaining: wiring it into the nightly apply step the way the update watch is, so a consumer does not create the job by hand.
- Adoption risk: low. Nothing runs until a consumer copies the script and creates the job.

## 2026-12-02 (v2.87.0, hermes: the edge log carries the status of each answer)

- Changed: the reference edge in `hermes/phone_access.py` logged `edge: METHOD path` for each request, so a phone problem could show that a request arrived but not what it got. It now logs `edge: METHOD path -> status` once per answer, including an error answer the edge sends itself (a 502 when the API server is unreachable). The path is still cut at the query, which can carry a credential, and headers and bodies are still never logged.
- Added: a test in `tests/test_phone_access.py` for a 200, a 404 and a 502 through the edge, and that a key in the query never reaches the log.
- Found on a real host: telling a phone app's refusal (409 on its run request) from a network failure (no line at all) took a dig through the agent's own access log, since the edge showed paths only.
- Adoption risk: low. Only the text of the edge log lines changes. A consumer that parses them for the path alone keeps working, the status is appended after the path.

## 2026-12-02 (v2.85.0, hermes: the edge forks a chat the phone cannot continue)

- Added: fork on send in the reference edge of `hermes/phone_access.py`. The agent refuses a phone turn on a chat that the desktop app or the command line started, so a phone app showed a permission error on every chat begun at the desk while push alerts kept arriving. The refusal comes in three shapes: a 409 `permission_denied` on the run request (the route a phone app really uses, chat id in its body), the same 409 on the session chat route, and a 200 whose stream carries an `error` event naming it after the opening events. On any of them the edge calls the API server's fork route with the phone's own credentials, sends the turn again to the copy and answers under the original id. A chat the phone owns, any other 409 and a refused fork pass through as they came.
- Added: the phone sees one chat. Later requests for the original id go to the copy (a delete of the bare chat still names the real one), the copy's id is turned back into the original in the session id header and in JSON and event-stream answers across chunk boundaries without delaying a stream, and the copy is hidden from the plain session list with its activity shown on the original.
- Added: `ForkStore`, a pairing file written atomically with mode 0600 that holds chat ids only (`--forks-file`, default under the agent home), and `--no-fork-on-send` to turn the behaviour off. Standard `hermes-api-access.md` section 12 and rules `hermes-api-access.12.1` to `12.3`, setup guide section 4 updated.
- Added: 11 tests in `tests/test_phone_access.py` against a fake API server (refusal in each of the three shapes, second send without a second fork, pass-through of a phone-owned chat and of another 409, id swap across 7 byte chunks, list hiding, a pairing reused by a new edge, a failed fork, the off switch).
- Found while proving it on a real host: probing with a synthetic chat that was not refused gave a false pass twice, so the proof checks the source of each chat first. A consumer's own edge that forwards run requests needs the same handling, since the stream route alone is not what a phone app calls.
- Adoption risk: low. The edge adds one write on the API server, the fork, and only after a refusal. Restart the edge once after upgrading. Before this change a refused turn answered the refusal, which `--no-fork-on-send` keeps.

No issue: improvement found on a consumer host.

## 2026-12-02 (v2.84.1, workflows: update actions/setup-node to v7.2.0)

- Changed: the pinned `actions/setup-node` in the repository workflows and in the `lint-sweep.yml` overlay template moves to v7.2.0 (Renovate). The template is shipped content, so consumers pick the new pin up on their next overlay sync.
- Adoption risk: low. A patch-level action bump with no input changes.

No issue: Renovate update (build-standards-core#410).

## 2026-12-02 (v2.84.0, ops-center: the LAN login gate, issue 404 item 2g)

- Added: `opscenter/server/lan_access.py`, the rest of the LAN login of `standards/local-ops-app.md` section 22 by operator decision (this reverses the earlier design note that the core holds no login): the bind decision (`127.0.0.1` unless a valid login file exists, `OPSCENTER_HOST` wins), the gate by the socket's peer address, the sign in form, the HttpOnly SameSite=Strict session cookie (12 hours, or 180 days for a trusted device over https), `POST /logout`, 429 with `Retry-After` on a lockout, and `LanProvider` (`lan`, `trusted`, `signout`, `signout_all`) for the Device access page. `python3 lan_access.py set-password` sets the login from a hidden prompt.
- Changed: `gate.py` takes a `lan` flag. With it on, a Host may also be the host's `.local` name or an IPv4 literal on the server port. Off, nothing changes. `app.make_server` and `make_handler` take an optional `lan` gate, and `main` builds it only when it binds off the loopback.
- Added: `LanLogin.sign_out_token`, and 24 tests in `lan_access_test.py` (bind with no, damaged and valid file, forged headers and Host, redirect and 401, only health open, lockout at the sixth attempt, cookie flags, trust only over https, hash only in the state file, logout, new password signs out, provider).
- Docs: section 22 of the local ops app standard (where it lives), DESIGN 12.114, and 12.110 and 12.113 corrected.
- Remaining on issue 404: the reference images and structure files per route, and the real connection link format, both the owner's.
- Adoption risk: low. Nothing changes until a valid login file exists. A consumer that wrote its own gate can switch to this one or keep binding loopback.

## 2026-12-02 (v2.83.1, automerge: wake on the opscenter-app workflow)

- Fixed: the automerge `workflow_run.workflows` list now includes `opscenter-app`, so a pull request that only changes ops center files is merged when that workflow finishes instead of waiting for a manual dispatch or the schedule.
- Added: `tests/test_automerge_wakeups.py` fails when that list differs from the set of workflows that trigger on `pull_request`.
- Adoption risk: low. No consumer-facing change.

## 2026-12-02 (v2.83.0, ops-center: Device access parity items, the LAN login store and the visual parity gate)

- Added: the visual parity gate (issue 404, item 1). `opscenter/app/parity/` holds the golden set folder (empty until the owner supplies the reference images), `routes.json`, the fixture provider `fixtures/api.json` and the README with the file naming. `tools/parity.mjs` has `list`, `run` and `capture`. `run` renders every route in both themes at a wide and a narrow viewport with a frozen clock and compares pixels (0.5 percent tolerance) and structure (card titles, columns, buttons, badge, text, QR count). The `opscenter-app` workflow runs the coverage list into the job summary, a repeatability self test and the compare. The release workflow appends the routes with and without a golden image to the notes. A route with no golden image is not declared at parity.
- Added: on Device access, one button per address plus the host's `.local` name when it resolves (`local_name`), the plugin `version` in the status line, and `connect_blocker` that disables the code buttons with what to set. Added `phone_pairing.link_blocker()` and `build_link()` with the documented template (`OPSCENTER_CONNECTION_LINK_TEMPLATE`, `OPSCENTER_CONNECTION_KEY_FILE`, `OPSCENTER_CONNECTION_PORT`).
- Added: `icon` on an extension manifest page, one of 13 names, drawn in the rail.
- Added: `server/modules/lan_login.py`, the login file, lockout, gate decision, trusted device records and sign outs of section 22 (rules 1, 2 and 5), with 13 tests. It binds nothing and serves no form.
- Added: `phone_access.py start`, `stop`, `restart` and `health`, with 5 tests, and api-access-setup.md section 4c.
- Fixed: the numbered steps now sit beside the pairing buttons, and the buttons wrap so `Test connection` does not overlap the one above it.
- Fixed: a provider that raises while making a code or running the test now shows its own reason with 502, not `read failed`, and an error under the card names the failed action.
- Docs: DESIGN 12.113, hermes-api-access.md section 5.
- Remaining on issue 404: the reference images and structure files (the owner's), the LAN login's bind, sign in form, cookie and Host list in `app.py` and the provider class that wires the store, and the reference app's exact connection link format (a consumer sets the template).
- Adoption risk: low. Every addition is optional. A provider that sets nothing new sees the same page, except that the steps move beside the buttons.

## 2026-12-01 (v2.82.0, hermes: an update watch that fails when the agent stops updating)

- Added: `hermes/update-watch/hermes_update_watch.py`, a read-only script with no model and no network call. It reads the Desktop update hand-off log and fails when the newest hand-off ended with a non-zero exit code (naming the code, the streak, the last good time and the refusal text the updater printed), when a hand-off opened and never reported an exit code for 60 minutes, or when the install's current commit is older than 14 days. A healthy install prints nothing, a missing log is healthy, an unreadable log or checkout fails closed. Paths and the day limit are parameters.
- Added: `Setup.ensure_update_watch` in `hermes/apply_setup.py`: installs the script into the agent home and creates one hourly no-agent job, `hermes-update-watch`. A job that already runs the script is never touched. On by default, off with `--no-update-watch` or `apply.update_watch`. `--check` reports and changes nothing.
- Added: `--update-watch` and `--no-update-watch` in `hermes/setup.py`, and `apply.update_watch` (default on) in the nightly config.
- Added: `hermes/update-watch/README.md`, `hermes/configurations.md` section 20 (Update health), `hermes/README.md` section 8, and the CONSUMING step and key rows.
- Added: 25 unit tests in `tests/test_update_watch.py`: the hand-off check (good, empty, streak, last good, cause scoping, mid-run tail, open and stuck runs, ASCII output), the age check, the entry point through a subprocess against scratch repositories (healthy, missing log, failed run, old checkout, both, unreadable log), and the installer against a fake CLI.
- Changed: `tests/test_nightly_config.py` expects the new default key.
- Why: on one consumer, every Desktop update hand-off over several weeks ended with exit code 2 (the updater refusing its own hand-off) and nothing read the log, so the install fell far behind with no signal.
- Adoption risk: low. One extra hourly job per consumer that is silent while healthy. A consumer that does not want it sets `apply.update_watch` to false.

## 2026-11-30 (v2.81.0, ops-center: Device access is tested against the capture of issue 395 and a LAN client sees one note)

- Added: `tests/fixtures/deviceAccessCapture.json`, the capture of the reference Device access view as data (documentation addresses only), and a browser test that renders the page against it. It checks the four cards in order, their titles, the table columns, the buttons, the badge, one QR per address and every line of step text, so drift fails in the core CI. A second test checks the fixture is ASCII with no organisation data. I made the test fail by renaming a button before keeping it.
- Fixed: a LAN client saw the Status card, the paired devices and a note per card. It now sees only `LAN access unavailable. Device management only works from the Mac that runs the Ops Center. Open it there.` (section 22 of the ops center standard (rule 6)), and `GET /api/phone-access` answers a forwarded request with `host_only`, empty status and no devices without reading the provider.
- Changed: the https line reads `Server certificate valid until <date>` and the fingerprint step names it as the SHA-256 of the certificate, as in the capture. The per card host only notes are gone.
- Added: 1 unit test for the page route, in `phone_pairing_test.py`.
- Docs: DESIGN 12.112.
- Closes: issue 395 with the standards (v2.75.0), the host only fix (v2.75.1), the LAN sign in card, the trusted devices card, the core-run edge and this test.

## 2026-11-30 (v2.80.0, ops-center: the trusted devices card of Device access)


- Added: the second card of Device access, `Trusted devices` (issue 395, card 2). A table of Device, Last used and Trusted until with a `Sign out` per row and `Sign out all` top right, each confirmed, the footnote about the 180 day slide and a new password, and an empty state. The core never sees a token. It draws the rows the provider returns.
- Added: `trusted()`, `signout(id)` and `signout_all()` on the phone provider, the actions `lan.read` and `lan.signout`, and the routes `GET /api/phone-access/trusted`, `POST /api/phone-access/trusted/signout` and `/trusted/signout-all`. The two sign outs answer 403 to a forwarded request before the provider is asked or called, and need `confirm: true`. A provider with no `trusted` method has no card.
- Added: 6 unit tests (reducer and caps, failing source, host only list, host only sign outs that never reach the provider, confirm and action, missing methods), 3 node tests for the words and dates, and a browser test that signs one device and then all out through the confirmations.
- Docs: DESIGN 12.111.
- Remaining: the render tests against the capture of issue 395. The core-run https edge landed in v2.78.0.

## 2026-11-30 (v2.79.0, ops-center: the LAN sign in card of Device access)


- Added: the first card of Device access, `LAN sign-in and https` (issue 395, card 1). It shows whether a LAN login exists and whether https is on with the certificate expiry, an `Open https address` link, one trust QR per address, the five trust steps and the limits that section 22 of the ops center standard requires. It draws only what the provider says. The core holds no password, cookie or key and makes no gate decision.
- Added: a `lan` group on the phone provider (`lan()` and the action `lan.read`) and `GET /api/phone-access/lan`, which answers a proxied request with the host only note and nothing else. Every value is reduced to a boolean, a plain address or a plain http or https link first. A provider with no `lan` method has no card, so a consumer that does not offer LAN access sees no change.
- Added: 4 unit tests for the reducer, the missing method, the action and the proxied request, 5 unit tests for the words, and a browser test that checks the card, the QR count, the off state, the host only note and a provider without the group.
- Docs: DESIGN 12.110.
- Remaining: Trusted devices with Sign out and Sign out all, and the render tests against the capture of issue 395. The core-run https edge landed in v2.78.0.

## 2026-11-30 (v2.78.0, hermes: the core runs the phone edge and serves the trust page)

- Added: `phone_access.py install`, which writes the edge's service definition (starts at login and after a reboot, restarts when it dies), stages the key only when missing, removes older services, waits for an unloading agent, loads the new one and exits 1 when it is not loaded. Run again it leaves an unchanged, running service alone. The service name, the older names and an override file of KEY=value lines are parameters, so the core names no consumer. Rules hermes-api-access.9 and 11.1.
- Added: `phone_access.py status`, which prints the service state from the platform's service manager and the listeners (null when it cannot be read) and the certificate as it is on disk now: expiry, the names and addresses it covers, the authority SHA-256 fingerprint and any address it does not cover. An unreadable file, an expired certificate or an uncovered address reads as not ok. Rule hermes-api-access.11.2.
- Added: the public trust page and the authority certificate, on a plain http `--trust-port` (default 9124) and on the https port without a key. The page has the fingerprint, the iPhone steps (install the profile, then switch trust on) and the Android steps, and one link per address with the default route first. Only the public certificate is ever read, by a fixed name. Plain http redirects every other path to https on the host the client typed and refuses a name the certificate lacks. Every other path on the https port forwards as before. Rule hermes-api-access.11.3.
- Added: 15 tests: facts match an independent fingerprint, an uncovered address, a damaged or missing file and an expired certificate read as not ok, the trust page needs no key while another path still does, no key is ever served, the redirect and the refusal, the installer run twice leaves one definition and bounces nothing, a changed port waits for the unload, a failed load exits 1, an older definition is removed, the override merges, the key is staged once and never printed, and the service state reads unknown when the manager cannot be read.
- Docs: `hermes/api-access-setup.md` sections 4a and 4b.
- Remaining: the render tests against the capture of issue 395.


## 2026-11-30 (v2.75.1, ops-center: Test, Remove and Send a test alert are host only)

- Fixed: `POST /api/phone-access/test`, `/remove` and `/test-alert` answered a request that came through a forwarding proxy, which is what a LAN client looks like. They now answer 403 before the provider is asked for an actor and before it is called, the same as the codes, Cancel and the connection test (`local-ops-app.22.6`). The 2.73.0 entry listed the test alert as host only and the code did not do it.
- Changed: the 403 reads that device management works on the host itself only, because it now covers more than the pairing link.
- Added: one unit test that sends each of the three routes every forwarding header and checks the provider was neither asked nor called. It fails with the guard removed.
- Docs: DESIGN 12.109 names the rule, and the module header lists the three routes as loopback only.
- Remaining: the LAN sign in and trust card, trusted devices, the core-run edge and the render tests of issue 395 are separate changes.


## 2026-11-30 (v2.75.0, standards: optional LAN access for an ops center and the core-run edge)

- Added: `local-ops-app.md` section 22 and rules 22.1 to 22.7 for optional LAN access: loopback unless a valid login file exists, a gate decided by peer address, a private authority with a trust page, revocable trusted devices, device management on the host only, and a page that states the limits. Rules 2 to 7 apply only to an ops center that offers it.
- Added: `hermes-api-access.md` section 11 and rules 11.1 to 11.3: the core owns the edge lifecycle, the page shows the certificate as it is on disk, and the edge serves a public trust page and nothing else of its own.
- Changed: the loopback rule (`local-ops-app.6`) and the edge rule (`hermes-api-access.1`) name these exceptions. Nothing else in either rule moves. `local-ops-app.md` is 1.6 and `hermes-api-access.md` is 1.2.
- Adoption risk: none for an ops center that keeps LAN access off. An ops center that already offers LAN access is measured against rules 22.1 to 22.7 when its next report runs.

Refs #395. Remaining: the provider contract and trust page, trusted devices and sign out, the core-run edge, and the render tests against the capture.

## 2026-11-30 (v2.74.1, ops-center: the shared test browser quits gracefully)

- Fixed: on macOS Chrome copies its whole app bundle into a code_sign_clone folder at every launch and removes it only on a normal exit. `tests/sharedBrowser.mjs` ended the shared browser with a SIGKILL of its process group, so every browser test run left one full copy of the app behind, and the folders pile up in the per-user temp area until something removes them. It now calls `stopChrome` from `tests/browserGate.mjs`: Browser.close over DevTools, a wait of up to 20 seconds, then SIGTERM, then SIGKILL only as the last resort. The synchronous exit hook stays as the crash path and runs only when the graceful stop never did.
- Added: `stopChrome` in `tests/browserGate.mjs`. It signals only the pid or process group the test spawned and returns how far it had to go (`exited`, `closed`, `sigterm` or `sigkill`).
- Tests: 5 unit tests on stand-in processes (the DevTools close first, the SIGTERM fallback, the SIGKILL last resort, a detached group, an already exited process), listed in `npm test`. In a local check the axe browser test left 0 new clones with the change and 1 new clone without it.
- Remaining: clones that older builds already left are not removed by this change. A consumer sweeps its own.

## 2026-11-30 (v2.74.0, hermes: the core-improvement-pr skill covers driving several open pull requests)

- Added: section 6 of the `core-improvement-pr` skill, for a contributor that has several pull requests open on the core at once. It names the traps seen in practice: `check-changelog` reads committed changes only, changelog entries conflict one landing at a time, the default merge message carries a non-ASCII conflicts block, a generated table needs regenerating after each merge of main, the AI review check is noisy and must be verified against the diff, the lanes suite needs a background run, a failure path is proved by injecting inside the function the script exits through, the review's failure text is saved before an owner approval rewrites it, evidence is dated against the reviewer deploy, and a description does not stack unverified claims.
- Why: a consumer that edits an installed core skill by hand fails its nightly sync on every run after the edit, so lessons learned while driving core pull requests need a home in the core itself.
- Tests: `check-hermes-skills.py` passes, and the sanitising and neutral checks pass on the diff.

## 2026-11-30 (v2.73.0, ops-center: the alert pairing card of Device access)

- Added: one alert card headed Alerts while the app is closed with the paired count (or the error in brackets), a row per device with its kind, Pair a device for alerts (New pairing code while waiting), Cancel pairing, and Send a test alert with a delivery result that names each device that failed. The QR label names the scanner in the app. A message under the buttons gives the pairing state: waiting, paired, expired, failed or cancelled, and while waiting the card asks the provider every 3 seconds.
- Added: `pair_status` and `pair_cancel` on the phone provider, a `kind` on a device row, and the routes `GET /api/phone-access/pair/status`, `POST /api/phone-access/pair/cancel` (loopback only, 403 to a forwarding header) and `POST /api/phone-access/test-alert` (confirm required). All optional, so a provider without them keeps working.
- Changed: pairing is off until the plugin is ready (the connection section says so, or neither plugin check is false). The separate Pair a device and Paired devices cards are merged into the one card. The per device Test notification and Remove are unchanged.
- Fixed: the shared QR hook returns a stable `clear`, so a poll that depends on it is not restarted by every second of the countdown.
- Tests: 9 server tests, 5 unit tests of the copy and the rules, and 3 browser tests (QR, wait, cancel and Remove, then paired, failed and expired, then the test alert, the off state, no devices and the error heading). Two mutations (the loopback guard on cancel, and the stable clear) each failed their own test.
- Docs: DESIGN 12.109, with 12.77 and 12.108 updated. This completes issue 376.

## 2026-11-30 (v2.72.0, ops-center: the app connection section of Device access)

- Added: an app connection card on Device access, above the alert cards. It shows the chat connection and the alert plugin state, a pairing code per address the phone can reach (a QR for 60 seconds, never as text), Hide code now, and a connection test with its result. It follows the reference card's layout, labels, states and empty states.
- Added: the host connection group of the phone provider (`connection`, `connect`, `connect_test`, and the actions `host.read`, `host.connect`, `host.test`). Every method is optional, so a provider without them keeps today's page. The code and test routes are loopback only and answer 403 to a forwarding header before the provider is asked. The read answers a host only note to a proxied request.
- Changed: the QR timer is one shared hook for both pairing cards.
- Tests: 9 server tests (cleaning, host only, 403 on every forwarding header, a listed address and a running connection, the action names, 501, the notifications group unchanged), 3 unit tests of the copy, and 2 browser tests (a code per address and a result, then down, not set up, host only and no connection group). Two mutations (the loopback guard removed, the disabled rule removed) each failed their own test.
- Docs: DESIGN 12.108, with 12.77 and the provider list updated.
- Remaining: the notifications part of issue 376 (pairing states, cancel, and the test alert result).

## 2026-11-30 (v2.71.0, ops-center: Device access moves to the devices slug)

- Changed: the Device access item of Host and access is now `/platform/host/devices`, the slug the reference ops center uses, so links and bookmarks match. The old `/platform/host/device-access` redirects to it and keeps its query string and hash (`renamedItem` in `routes.ts`, layout rule 9).
- Added: a unit test for the redirect and for the hub listing the new key only, and a browser test that follows the old link and checks the new address and the query string. Both fail with the rename map emptied.
- Docs: DESIGN 12.77 names the new slug and the redirect.
- Remaining: the app connection section (a second QR, its own provider action group) and the notifications section parity of issue 376 are separate changes.

## 2026-11-25 (v2.70.0, ops-center: the lanes suite starts its slow check scripts together)

- Changed: `opscenter/lanes/checkrun.py` registers the check scripts that the review lane, core merge lane, sync lane, destroy follow-up and auto-fix wrapper tests launch, and `tests/test_opscenter_lanes.py` starts them all once every module is loaded. They run slowest first, beside the in-process tests, and each wrapper reads the finished result of its own command. The full run went from 342.6 to 252.7 seconds on one machine at a similar load. Running one module or one test still runs its script inline.
- Added: `checkrun_test.py` (11 tests): inline and started give the same answer, a job runs once, jobs overlap, the environment is read at start, longest first, and a timeout reaches the wrapper.
- Added: DESIGN 12.107 and a `checkrun.py` row in the lanes README.
- Remaining: the in-process tests still run one after another, and the per-class check in 12.71 runs its classes in sequence.

## 2026-11-25 (v2.69.0, ops-center: the spec tables are rendered and the drawer is seen)

- Added: `renderedTables.test.mjs` renders the built app against a fake API and checks the heading cells and the drawn width of the 11 spec tables on 7 pages (issue 376 item 10). The spec moved to `tableSpec.mjs`, shared with the source test.
- Added: a browser test for the extension row drawer: earlier version links in order, the script address refused, the dropped count, the Details button on a links only row, the missing document label, and an axe scan in both themes.
- Fixed: `server_test.Routes` no longer reads the real home. It sets `CORE_CONSUMPTION_FILE`, so a machine that has a consumption feed no longer fails `test_badges_answer_the_zero_shape_with_nothing_configured`.
- Changed: DESIGN 12.104 heading says what the section does (one table of every setting) and its count matches the table (343). 12.105 describes both tests.

## 2026-11-25 (v2.68.0, ops-center: links on an extension row)

- Added: a row on a data-only or provider extension page may carry `links`, up to 20 `{label, url or doc}` entries checked by the same rules as the row link. The detail drawer lists them and says how many were dropped (`links_missing`). A briefing archive is now a data-only page with one row per document and the earlier versions as links, with no core screen. `opscenter/DESIGN.md` 12.106, `opscenter/plans/plan-page.md`.
- Changed: 12.101 now names the CI runner capacity view (Platform, Infrastructure, CI and backup), which was already in the core. The briefing archive design is marked built.
- Adoption risk: low. A row without `links` keeps the shape it has, and an older client ignores the new keys.

Refs #376. Remaining: none from that issue. The core owner may still choose option B (a core tool that builds the manifest from a folder) when a second consumer asks.

## 2026-11-25 (v2.67.0, ops-center: a fuller upgrade smoke check)

- Added: `upgrade.py --base-url` runs the full smoke check (health, the route count against `--min-routes`, the page render and its assets) and rolls back on any failure with the failed check named. `GET /api/routes` returns the registered route count. `upgrade.py` refuses a `--target` inside a macOS protected folder (Documents, Desktop, Downloads), which a launch agent cannot read, unless `--allow-protected` is given. `opscenter/DESIGN.md` 12.93, `opscenter/tools/README.md`.
- Adoption risk: low. `--smoke-url` and every existing flag behave as before. A consumer whose service location is inside Documents, Desktop or Downloads on macOS now gets exit 2 and must move it or pass `--allow-protected`.

Refs #376. Remaining: items 2, 3 and 9 of that issue.
## 2026-11-25 (v2.66.0, ops-center: one table of every setting)

- Added: `opscenter/SETTINGS.md`, generated by `opscenter/tools/settings_inventory.py`, lists every environment variable the ops center reads with its default and whether that default sits under the state dir. A unit test fails the build when the table is stale. `opscenter/DESIGN.md` 12.104.
- Adoption risk: none. Documentation, a generator and its test only. No path or behaviour changes.

Refs #376. Remaining: items 2, 3, 4, 9 and 10 of that issue.
## 2026-11-25 (v2.65.0, ops-center: column parity test)

- Added: `opscenter/app/tests/tableColumns.test.mjs` checks the headings, their order and the declared widths of eleven spec tables against the page source, and lists three tables that are known to differ from the spec (Scheduled jobs, Changes and the workflow runs table), failing when one of them starts to match. `opscenter/DESIGN.md` 12.105.
- Adoption risk: none. A test only, no page changes. A consumer that changes one of those tables on purpose edits the list in the same change.

Refs #376. Remaining: items 2, 3, 4 and 9 of that issue.
## 2026-11-25 (v2.63.0, ops-center: a design for the briefing archive)

- Added: a design section in `opscenter/plans/plan-page.md` for a briefing archive on a data-only page. It proposes one additive key, `links` on a row, leaves the manifest writer to the consumer, and asks the core owner three questions. Nothing is built and no behaviour changes.
- Adoption risk: none. Documentation only.

Refs #376. Remaining: the build of that item, after the core owner answers.
## 2026-11-25 (v2.59.0, ops-center: local document links and decisions on a data-only page)

- Added: `OPSCENTER_DOCUMENT_ROOTS` and `GET /api/documents/file` serve a local document read only from the named folders after a path check on every request (inside the root with links followed, no hidden parts, an allowed type, at most 50 MB). A page row can carry `doc` and a plan library entry can carry `path` instead of `url`, and both link to the document. A data-only page can declare row actions, which record a decision in a file beside the manifest. `opscenter/DESIGN.md` 12.106.
- Changed: the sentence in 12.91 that said a data-only page cannot have actions now points at 12.106. The client draws a link only for a web address or the exact document address the server makes.
- Adoption risk: low. With `OPSCENTER_DOCUMENT_ROOTS` unset nothing is served and rows are unchanged. A row only gains a `doc` key when it names a document.

Refs #376. Remaining: item 3 of that issue (the briefing archive, design first).

## 2026-11-24 (v2.58.0, pr-issue reads the live PR body)

- Fixed: the `pr-issue` check read the pull request body from the workflow event payload, which is frozen when a run starts, so editing the body and re-running the failed job still failed and sessions pushed empty commits to get a fresh payload. With a token (`GH_TOKEN`, `pull-requests: read`) the check now reads the live title and body from the API and falls back to the payload when it cannot. The template `core-ci.yml` and `core-ci-reusable.yml` pass the token and grant `pull-requests: read`.
- Adoption risk: low. A consumer that does not pass the token keeps the old behaviour.

No issue: operator-requested fix for a recurring CI red.

## 2026-11-22 (v2.57.0, pr preflight script)

- Added: `scripts/preflight.sh` runs the CI ruff lint at the CI-pinned version and the PR-body declaration check before a push, and `checks/hooks/pre-push` runs it. `scripts/preflight.sh`
- Adoption risk: none, repo tooling only; consumers are unaffected.

No issue: operator-requested guard against ruff-format and PR-body CI reds.

## 2026-11-22 (v2.56.0, ops-center: ignore a whole thread)

- Added: a routing rule may match `thread` (a mail conversation id, `chat:<id>` or `channel:<id>`), and mail and chat candidates carry it, so one rule drops every message of a thread, now and later. `opscenter/DESIGN.md` 12.103 also records where ideas decisions and Awareness already live.
- Adoption risk: none, no thread rule means no change.

Refs #327.

## 2026-11-22 (v2.55.0, ops-center: meetings in the collector and priority sender rules)

- Added: `from_meetings` turns a meetings feed (summary and action items the consumer's collector extracted, no model, no transcript text) into candidates; routing may carry `priority_floor` rules by role or sender, candidates carry the floor into the bundle, and the contract refuses an item below it when the wake gate saved the floors. `opscenter/DESIGN.md` 12.102.
- Adoption risk: none, no meetings feed and no `priority_floor` block means no change; register `meetings.transcript` in the routing file to route it.

Refs #327.

## 2026-11-22 (v2.54.0, ops-center: a status files and freshness view)

- Added: Platform, Host and access, Status files: every state file the pages read with its size and age and a server decided fresh or stale (`OPSCENTER_STATUS_FRESH_MIN`), names and times only. `opscenter/DESIGN.md` 12.101 also lists where search, plan limits, runner pool health and the core consumption view already live.
- Adoption risk: none.

Refs #327.

## 2026-11-21 (v2.53.0, ops-center: drafts you can archive, and reply drafts that are never sent)

- Added: a Drafts tab in the Action Center and a provider slot (`OPSCENTER_DRAFTS_PROVIDER`): list, archive, restore and a threaded reply draft. There is no send route and no delete route; `opscenter/DESIGN.md` 12.100.
- Changed: `/action/drafts` shows the Drafts tab when a provider is set and still leaves for the home tab when none is.
- Adoption risk: none, no provider means no route and no tab.

Refs #327.

## 2026-11-21 (v2.52.0, ops-center: add and update backlog items)

- Added: `POST /api/jira/issue` creates a backlog item (planned, BAU or unplanned, the class setting the label) and `POST /api/jira/issue/update` changes the summary, priority or description of the owner's own item, both with `what_if` and a read back; the Backlog tab has an Add an item form. New tracker parameters `issue_type`, `bau_label`, `unplanned_label`. Completing an item stays on the closure process (`opscenter/DESIGN.md` 12.99).
- Adoption risk: none, a tracker slot that is off or in data file form has no write route.

Refs #327.

## 2026-11-21 (v2.51.0, ops-center: go-live notices beside the freeze strip)

- Added: a change window of kind `go-live` is listed apart from freezes (`go_live` in `freeze.json`) and shown in the header as an awareness notice that says it is not a freeze; it never moves `in_freeze`, `current` or `next`. `opscenter/DESIGN.md` 12.98.
- Adoption risk: none, a window with no kind is a freeze as before.

Refs #327.

## 2026-11-21 (v2.50.0, ops-center: the document pipeline)

- Added: a Documents tab in Knowledge and a provider slot (`OPSCENTER_DOCS_PIPELINE_PROVIDER`): a queue of what needs writing, draft, a Word-style preview, suggested changes in place, approve or reject, restore, and a guarded publish that refuses a draft that changed after its approval. `opscenter/DESIGN.md` 12.97.
- Adoption risk: none, no provider means no route and no tab.

Refs #327.

## 2026-11-21 (v2.49.0, ops-center: approve or decline a change, with a live write switch)

- Added: Approve and Decline on the Changes tab, behind a confirmation. A decision is a logged dry run until the owner turns on the live switch (off by default, and it cannot go live without `OPSCENTER_APPROVALS_CMD`); live, it re-checks that the change still waits on the owner and runs the command. `opscenter/DESIGN.md` 12.96.
- Adoption risk: none, a server with no approvals command logs only.

Refs #327.

## 2026-11-21 (v2.48.0, ops-center: the item bound build loop)

- Added: a claim token binds a session's resolve and progress reports to the item it was started for; `POST /api/tackle/report`, `/api/tackle/bind` and `/api/tackle/prompt`; the last five reports show as a note on the Live row; launches go one at a time with a hold timeout (`OPSCENTER_LAUNCH_HOLD_S`, 429 when busy). `opscenter/DESIGN.md` 12.95.
- Changed: resolving a started session needs its claim token or `owner: true` (the app sends it).
- Adoption risk: a runtime whose sessions resolve by `fp` alone must send the `claim` its prompt now carries.

Refs #327.

## 2026-11-21 (v2.47.0, ops-center: a rail count badge for consumer pages)

- Added: an extension page may carry `count` (0 to 999) and the rail shows it as the badge beside the page. `opscenter/DESIGN.md` 12.94 also records how the held back Stop action will be built.
- Adoption risk: none, a page with no count draws none.

Refs #326.

## 2026-11-21 (v2.46.0, ops-center: the consumer upgrade step)

A consumer's service often cannot read the folder a clone lives in, so the nightly sync copied the built app and server into a runtime directory by hand.

- Added: `opscenter/tools/upgrade.py` copies the built app and the server into a service location, keeps the replaced copy as `opscenter.prev`, restarts the service and runs a smoke check, and puts the old copy back when either fails (`opscenter/DESIGN.md` 12.93).
- Adoption risk: none, nothing runs it until a consumer calls it.

Refs #327.

## 2026-11-21 (v2.45.0, ops-center: document backed entries in the plan library)

- Added: `library/<name>.link.json` lists a document that lives elsewhere (title, url, status, summary, owner, updated) in the plan library; the row opens the document in a new tab and has no preview or Archive (`opscenter/DESIGN.md` 12.92).
- Adoption risk: none, no link file means no change.

Refs #327.

## 2026-11-21 (v2.44.0, ops-center: extension rows with actions, state tabs and a detail drawer)

- Added: extension rows may declare `actions` and `fields`; rows with two or more states get a State control; a Details drawer shows the fields and the row's actions. An action runs after a confirmation through `POST /api/extensions/<id>/action`, gated by `extensions.act` and the provider's `extension_action`, and only if the row declares it.
- Changed: the test that kept extension pages read-only now allows exactly that one confirmed post.
- Adoption risk: none, a row without actions behaves as before.

Refs #326.

## 2026-11-21 (v2.43.0, ops-center: the browser tests share one headless browser and skip locally)

Each of about 50 browser tests launched its own Chrome, which on a desktop opened and closed windows all day and took the keyboard focus.

- Changed: `npm run test:browser` runs one process with one shared headless browser (a tab per test), and one `after()` hook kills it and deletes its profile. The browser runs with `--no-first-run --no-default-browser-check --disable-extensions`.
- Changed: off CI the browser tests skip unless `OPSCENTER_BROWSER_TESTS=1` is set; CI always runs them and never skips.
- Adoption risk: none for CI; a consumer that ran them locally sets the flag.

Refs #327.

## 2026-11-21 (v2.42.0, ops-center: the Stuck plans tile)

- Added: the Plans feed counts open plans untouched past `OPSCENTER_PLAN_STUCK_DAYS` (default 14) and marks each; the Action Center row shows a Stuck plans tile that links to Plans.
- Adoption risk: none, an older server sends no count and the tile is not drawn.

Refs #327.

## 2026-11-21 (v2.41.0, ops-center: a lane on active builds and the Live tab Lane select)

- Added: an active builds row may carry `lane`; the Live tab gets a Lane select and titled sections (Engineer PRs, Scheduled jobs, Sessions).
- Adoption risk: none, a source that sends no lane draws no select.

Refs #327.

## 2026-11-21 (v2.40.0, ops-center: a status filter on My PRs)

- Added: My PRs opens with a Status control (All, Needs you, In progress, Waiting, Stuck, Ready) with a count each. Stuck is the lane's own state, not a client threshold.
- Adoption risk: none.

Refs #326.

## 2026-11-21 (v2.39.0, ops-center: the Auto-curated line on Debt, and no eyebrows)

- Added: Debt and improvements shows how many entries the curate job changed on its own in the last 7 days, from the job's own log (`GET /api/eng-backlog/curation`).
- Changed: no hub page draws an eyebrow line above its title; the Debt subtitle is the reference sentence.
- Adoption risk: none, a server without the route draws no line.

Refs #326.

## 2026-11-21 (v2.38.0, ops-center: reference column widths on the jobs, ledger and routing tables)

- Changed: the Scheduled jobs, Team run ledger, sprint throughput and Routing Considered tables take the reference column widths.
- Adoption risk: none.

Refs #327.

## 2026-11-21 (v2.37.0, ops-center: the Enterprise chip in the header)

- Added: a header chip while an Enterprise billing incident is open, with the time left until the watch closes it ("Enterprise on, 0 h 41 min left"), opening LLM spend. The fallback feed's open incident carries `closes_utc` for it.
- Adoption risk: none, no incident draws no chip.

Refs #327.

## 2026-11-21 (v2.36.0, ops-center: the Live tab Work by state control and the why table widths)

- Added: the Live tab of the Action Center opens with the Work by state control (Needs me, Running, Waiting, Stuck, Just finished) with a count each, from the two feeds it already read.
- Changed: the why table of an approval brief takes the reference column widths and upper case headers.
- Adoption risk: none, the Live tab badge still counts only what is acting.

Refs #327.

## 2026-11-21 (v2.35.0, ops-center: Team stat rows)

- Changed: the Team This cycle, Member reviews and Yearly review tabs open with the shared stat row; the High/Highest tile reads High and highest.
- Adoption risk: none.

Refs #327.

## 2026-11-21 (v2.34.0, ops-center: Alerts and Completed stat rows)

- Changed: the Alerts and Completed tabs open with the shared stat row and the reference labels, replacing the hero KPI strip. The shell measurements of the parity spec were checked and already match.
- Adoption risk: none.

Refs #327.

## 2026-11-21 (v2.33.0, ops-center: Debt lists draw 100 rows at a time)

- Changed: every Debt and improvements tab draws 100 rows and loads the next 100 on request; the long Done list no longer draws every row at once. A search still shows every match.
- Adoption risk: none.

Refs #327.

## 2026-11-21 (v2.32.0, ops-center: extension pages from a data file, and windows past 200 rows)

- Added: `OPSCENTER_EXTENSIONS_FILE` declares extension pages and their rows in one JSON file with no provider code (`opscenter/DESIGN.md` 12.80).
- Added: a list page loads in windows of 200 rows up to 5000 (`offset`, `limit`, `total`) with a Show more button, instead of cutting at 200.
- Changed: the test that kept extension pages read-only now allows exactly that one paging control.
- Adoption risk: none, an older server answers without `total` and the page keeps its old behaviour.

Refs #326.

## 2026-11-21 (v2.31.0, ops-center: Work tracking stat rows)

- Changed: the Sprint, Needs me and Backlog tabs of Work tracking open with the shared stat row and the reference labels, replacing the hero KPI strip.
- Adoption risk: none for data; a consumer test that read the old strip labels reads the new ones.

Refs #327.

## 2026-11-21 (v2.30.0, ops-center: Action Center Needs me and the reference stat row)

- Changed: the first Action Center tab is Needs me, with the reference subtitle and no eyebrow. The counters row has the reference tiles and order (Action items, Pull requests, Work, Platform, Improvements, 1:1 topics) in the 81px tile look. The Alerts, Knowledge to decide and Builds waiting tiles are gone from the row; each has its own tab, rail badge or Platform page.
- Added: a 1:1 topics tile while the people slot is on.
- Adoption risk: a consumer test that read the old tile labels reads the new ones.

Refs #327.

## 2026-11-21 (v2.29.2, ops-center: a Kind filter on Debt and improvements)

The reference Debt page narrows by Kind, Severity, Goal and Effort. The core had no Kind filter.

- Added: a Kind filter (technical debt or improvement) in the Narrow entries row of Debt and improvements, counted like the other filters and included in the Clear count.
- Adoption risk: none.

Refs #326.
## 2026-11-21 (v2.29.1, ops-center: plans follow the state directory)

A consumer that set only `OPSCENTER_STATE_DIR` got an empty Plans page, because the plans module read `PLANS_DIR` or `~/.opscenter/state/plans` and ignored the state directory the rest of the state follows.

- Fixed: the plans folder is `<state>/plans` when `PLANS_DIR` is not set. `PLANS_DIR` still wins.
- Adoption risk: none for a consumer that set `PLANS_DIR` or kept the default state directory.

Refs #326.
## 2026-11-21 (v2.29.0, ops-center: pair and manage phone alerts from Platform, Host and access)

The ops center had no screen for pairing a phone or managing alerts, so the console command was the only path.

- Added: Device access under Platform, Host and access: five status checks, a pairing QR shown for 60 seconds on the host only (never as text, logged or cached; a proxied request gets 403), the paired devices with a confirmed Test notification and Remove, and an empty state with the setup steps when no plugin is connected. `OPSCENTER_PHONE_PROVIDER` is the provider slot (`opscenter/DESIGN.md` 12.77).
- Added: `qrcode-generator`, loaded in its own chunk when the QR is requested.
- Adoption risk: none, the slot is off by default and the page shows the setup steps.

Refs #327.

## 2026-11-21 (v2.28.0, ops-center: Platform has five tabs)

Platform now has the tabs of the reference: Overview, Releases, Automation, Host and access, Cost and standards.

- Changed: the Builds and releases section is labelled Releases, a Host and access section holds the Hermes engine card (moved from the Overview), and the Overview opens with a stat row (Needs me, Worth a look, Healthy). Routes and section keys are unchanged, so old links and counts keep working.
- Changed: the Knowledge tab is labelled Doc drift, and the restart banner links to Host and access.
- Adoption risk: a consumer test that looked for the engine card on the Platform overview looks at `/platform/host/hermes`.

Refs #327.

## 2026-11-21 (v2.27.0, ops-center: page chip, header trail, notice tray, mobile tab bar and the stat row)

The page chrome of the reference ops center: every hub page opens with the accent chip, the header says where I am as a trail, system notices are one tray, a phone gets a bottom tab bar, and the stat row is a shared piece.

- Added: `PageHeader` and `HubHeader` take an `icon`, drawn as the 40px accent chip (`ds-head`); hub pages pass their rail icon. Pages no longer pass an eyebrow.
- Changed: the header title is the trail "<Group> / <Page> / <Tab>"; system notices are the kit `Notice` row in a `notice-tray`; below 901px a bottom tab bar (Action Center, Pull requests, Work tracking, Platform, Menu) appears and the search trigger goes compact.
- Added: `StatRow` for the stat tiles of each page tab.
- Changed: the first load budget is 160 KB gzip (was 150), for the chrome that loads on every route.
- Adoption risk: a consumer that styled `.oc-alert` or passed an eyebrow sees the kit notice row and no eyebrow.

Refs #327.
## 2026-11-21 (v2.26.0, ops-center: Work tracking, 1:1s and Team from plain data files)

A consumer with no Jira and no people provider could not turn the Work tracking, 1:1s and Team pages on without writing a driver or a provider.

- Added: `OPSCENTER_TRACKER_FILES=1` serves the Sprint, Backlog, Changes and Needs me reads from `<state>/slots/tracker/*.json`, and `OPSCENTER_PEOPLE_FILES=1` serves the 1:1 board from `<state>/slots/people/board.json` and turns the people gate on for Team. Read only. A missing file is the empty page and a malformed file is a visible error. `opscenter/DESIGN.md` 12.74 has the file contract.
- Adoption risk: none, both switches are off by default and the provider and driver forms are unchanged.

Refs #326.

## 2026-11-21 (v2.25.2, ops-center: Work tracking is /work and Platform is /platform)

The rail and page titles took the reference names in v2.25.0 but the addresses were still /jira and /operations, and /platform redirected into one review lane.

- Changed: Work tracking lives at `/work` and Platform at `/platform`; every link inside the app, the palette, the counters row and the header chips use them. The `VITE_NAV` keys are these paths.
- Changed: `/jira*` and `/operations*` redirect to the new addresses with tab, query and hash kept, as do `/builds`, `/core`, `/infra` and `/backlog`. `/platform/progress`, `/platform/mine` and `/platform/shipped` still reach the platform review lane.
- Adoption risk: a consumer that set `VITE_NAV` with `/jira` or `/operations` keys renames them to `/work` and `/platform`. Bookmarks and relay links keep working.

Refs #327.

## 2026-11-21 (v2.25.1, ops-center: a test fails when a design token or an accent drifts)

The ops center must carry the reference design tokens and the full accent ladder, and nothing checked either. A new test reads the dark root block of `opscenter/tokens/tokens.css` and fails on any difference in the surfaces, borders, text, status colours, hue channels, radii, type scale, layout, motion and font stack. It also checks that every one of the 13 named accents defines the six per-theme variables in both the light and the dark theme and that light and dark differ.

- Added: `tests/test_ops_token_parity.py`, run with the rest of the unit tests in `checks.yml`.
- Adoption risk: none, a test only.

Refs #327.
## 2026-11-21 (v2.25.0, ops-center: a flat rail you can configure, disabled pages that say so, and an empty state that no longer blanks the app)

The rail was a fixed set of four groups, a disabled slot sent the page to the Action Center with no message, and a server with no review configuration blanked the whole app.

- Changed: the default rail is one flat list with no group headings: Action Center, Work tracking, Pull requests, Platform, Debt and improvements, 1:1s, Team, Knowledge, Plans, Links, each with its own need-me badge. Route paths are unchanged. Each hub page titles itself with its rail label (rule 22), so Reviews is Pull requests, Jira is Work tracking, Operations is Platform, 1:1 Board is 1:1s and Team Performance is Team.
- Added: the rail is a consumer parameter. `VITE_NAV` (a JSON object, `app/src/lib/navLayout.ts`) sets labels per route, the order, and `flat` or `grouped` with the groups. A bad value falls back to the default for that key. The palette entries and the header follow the labels.
- Changed: with the tracker or people slot off, `/jira`, `/people`, `/team` and its tabs show "needs the <slot> slot" naming the switch, instead of redirecting to the Action Center. `peopleRoute` and `trackerRoute` answer `off` where they answered `leave`. `opscenter/DESIGN.md` 12.72 replaces the redirect rule of 12.14 and 12.67 and records what a consumer supplies to turn each page on.
- Fixed: a server with no review configuration answers the platform reviews without a `gate` or `policy` object and the page threw while rendering, which blanked every page. Both are optional now and the footer drops the policy line.
- Added: the routed page sits in the kit page error boundary keyed by the route, so a page that throws shows a crash panel while the rail and header stay usable.
- Changed: the three banners above the page load after first paint, which keeps the first load within its budget.
- Adoption risk: a consumer that relied on the old labels or on the redirect for a disabled slot sets `VITE_NAV` labels, or reads the new state. The Work tracking data-file contract for a tracker with no driver is not built and stays open on 327.

Refs #326.

## 2026-11-21 (v2.24.2, ops-center: the graph moves to @xyflow/react 13)

The ops-center graph kit takes the @xyflow/react 13 major. The graph renders a few pixels differently under the new release.

- Changed: `@xyflow/react` is 13 in `opscenter/kit`; the theme prop already follows the installed major (v2.24.1).
- Changed: the specimen-graph linux baselines (light and dark) are regenerated by `visual.yml` with `update-baselines` for the new renderer.
- Adoption risk: none for the public API of the kit.

Refs #322.

## 2026-11-21 (v2.24.1, ops-center: the graph builds under @xyflow/react 12 and 13)

The graph kit named the theme prop for one major of @xyflow/react, so Renovate's 13 bump failed the type check. The prop is now chosen per installed major.

- Changed: `opscenter/kit/src/graph/Graph.tsx` passes the theme as `colorMode` under 12 and `forceColorMode` under 13 (13 renamed it and dropped the old name from its types). The kit type-checks under both. The `colorMode` prop of the Graph component keeps its name and meaning.
- Adoption risk: none for the public API of the kit.

Refs #322.

## 2026-11-20 (v2.24.0, standards: the operator's standing sign-off on their own work)

An operator who builds a change and then clicks to approve it adds nothing, and an adopting repo that ran a standing rule for exactly that had no place in the standards for it. Rule 10 allowed one standing exception and rule 16 said a destroy or replace always needs a fresh click. This adds a second, operator-recorded exception for the operator's own pull requests, off by default, with the stops that stay and the stops the operator may waive written down.

- Added: `standards/automation-safety.md` section 9, the operator's standing sign-off on their own work. It covers only pull requests the operator authored and the runs that come from them. The switch has three parts: on (exactly true, missing is off), dry run (the default when missing, logs what it would do and holds) and floor (on unless the operator sets an explicit false). With the floor on it never covers a data-bearing delete, a high-risk or unnamed permission grant, a guard file or a classifier at its highest. With the floor waived it covers them and writes each waived stop into the log line. Facts always stop it: a plan with errors or unreadable, a failed guard, a red check, an automated review block, a freeze, the head and plan pins and the guard on objects other open pull requests own. Where the operator's click starts a deploy or a delete, it presses the app's own operator action. Any error leaves the item held.
- Changed: `automation-safety` 1.10 now names two standing exceptions, the bounded own-PR lane and this one, each logged.
- Changed: `automation-safety` 1.16 says a destroy or replace needs a fresh click unless this standing sign-off is on and the pull request is the operator's own. With it off, which is the default, nothing changes.
- Changed: `standards/rules.json` carries the new text for both rules and `hermes/skills/core-practices/SKILL.md` is regenerated from it.
- Adoption risk: none for an adopting repo that does not turn it on. An adopting repo that does must keep the stops that are facts.
- Not changed: the own-PR merge lane's code and its tests. They keep asserting that a destroy or a replace is never covered while the standing sign-off is off.

## 2026-11-20 (v2.23.1, ops-center: theme scans wait for transitions and server test classes run alone)

Two defects in the core's own tests, found while building v2.23.0 (issue 308). No product code changes.

- Fixed: an accessibility scan taken just after a theme flip could read a colour halfway between the two themes. The helper flipped the theme and slept a guessed 400 ms, so on a slow runner axe measured the header chip at 1.4 to 3.7 against a 4.5 limit when it measures 5.67 (light) and 6.79 (dark) once settled. Both browser scanners now call `SETTLED_JS`, which resolves true when no CSS transition is running and false after about 5 seconds, and the caller fails on false. Looping animations are ignored because they never end. This removes a fixed 400 ms sleep from every `ocTabs` page visit, and the browser suite (38 tests with the one added here) passes on three consecutive runs without it.
- Added: a browser test that slows the chip's transition to 1.5 s, flips the theme, and asserts the wait lasts as long as the transition and ends on the settled colour with no finding. Two mutants are caught, a wait that returns at once and a wait that counts every animation.
- Fixed: `Builds` and `Extensions` in `opscenter/server/optional_test.py` imported `optional_provider` before `routes`, and `routes` is what puts `server/modules` on the path. They passed only when an earlier class had already imported `routes`, and errored with `No module named 'optional_provider'` when run alone. The import order is fixed in both base classes.
- Added: `EachClassRunsAlone` in `tests/test_opscenter_lanes.py`, which runs each of the 10 test classes in `optional_test.py` in its own process and fails by class name. It reads the class list from the source and fails on fewer than six, so it cannot pass by finding nothing. With the old import order restored in one base class it fails and names `Builds` and `BuildsSourceDown`.
- Changed: `opscenter/DESIGN.md` 12.71 records both rules with the contrast numbers.
- Known: the rule covers `optional_test` only. `server_test.py` and the module tests are not yet checked class by class, and `MODULES` in the new test is the place to add them.

## 2026-11-20 (v2.23.0, ops-center: pull request and plain sentence on Active builds rows, the panel on Operations)

The follow-up items on the consumer parity issue (issue 308, items 25 to 28). The issue body lists items 1 to 24 and a follow-up comment adds 25 to 28, which the earlier releases of this series did not account for. Each was checked against the code. Items 25 and 27 were already in core, item 28 was in core but guarded only on four pages, and item 26 had two real gaps that this release closes. The panel stays read only.

- Added: an optional `pr` block on an Active builds row, item 26. `{number, url?, state?, red?}` from the provider, validated in `server/modules/active_builds.py`. The number must be a positive whole number or the block is dropped. A state other than open, merged or closed is left unset and never read as open. The failing check count is a whole number from zero to 999, and a source that sends none leaves it unset, so a row never says "none red" for a count nobody sent. The link follows the http or https rule of the row link. A row with no block carries `pr: null`, and an older source keeps working unchanged.
- Added: the row reads "Pull request open, 1 red" with the number as a link. A merged or closed request reports no check count. The decisions are in `prLine` in `lib/activeBuilds.ts` so a test loads them without a browser.
- Added: one plain sentence under a row from `rowNote`, built only from times the source sent. A stuck row says "No output for 25 minutes, check the log before waiting longer", measured from the last output (from the start when it never produced any), with no fixed threshold in the client because the server already decided the row is stuck. A finished row says "Took about 59 minutes, finished 2 min ago" and a failed one "Ran about 9 minutes, failed 1 min ago". A missing start drops the duration, a missing end drops the "ago", and a span that runs backwards is no span.
- Added: the Active builds panel on the Operations overview, below the engine card and above the areas table, lazy loaded. With no provider there is no panel there either, and a failing source is drawn as an error and never as a calm board.
- Added: `tests/scopeLines.test.mjs`, item 28. It reads every page file that draws a `HubHeader` and fails by name when one has no subtitle, or when a literal line is too short or holds a semicolon or an em dash. Until now only four pages were read by a browser test, so a page that lost its scope line went unnoticed.
- Changed: the panel's rules moved from `pages/Action.css` to `components/ActiveBuilds.css`, imported by the component. The Action Center stylesheet loaded only with that page, so the panel would have drawn unstyled on Operations. A browser test asserts the row is a flex box on that page.
- Changed: `opscenter/DESIGN.md` 12.68 describes the `pr` block and the row sentence, the parity table row for item 7 names item 26 and v2.23.0, and the new 12.70 records items 25 to 28 with where each lives.
- Added: 9 server tests for the `pr` block in `active_builds_test.py` and 1 in `optional_test.py` that reads it through the real HTTP route, 6 unit tests for the sentence and the pull request line, 3 for the scope lines, and 2 browser tests with an accessibility scan in both themes. A mutation check on each guard (a boolean as a number, a zero number, an unknown state read as open, a missing count read as zero, an uncapped count, an unfiltered link, a fixed stuck threshold, a missing subtitle) is caught by a test.
- Fixed: the browser test found two real accessibility defects in the first draft of the pull request link, a contrast failure in the dark theme and a link that was told apart from the text around it only by colour. The link is now its own element beside its words.
- Not built here: a Stop action on a running build, which stays held under `standards/automation-safety.md`, and `POST /api/automation/approve`, which is a consumer contract about what approving a row means.
- Known: first load is 148.9 of 150 KB, the same as main, because the panel and its stylesheet are in the lazy chunk. 1.1 KB is still left, so the next additions must stay lazy.

## 2026-11-20 (v2.22.1, overlay: create-github-app-token pinned to v3.4.0)

Renovate's update of the GitHub App token action in the consumer overlay template.

- Changed: `actions/create-github-app-token` v3.4.0 in `templates/overlay/.github/workflows/core-update.yml`, so a consumer gets the same pin on its next sync.

## 2026-11-19 (v2.22.0, ops-center: pages a consumer adds as data and the Platform areas rollup)

The last two items of the consumer parity issue (issue 308, items 22 and 24). A consumer can now add a page and a rail item without a core change, and the Operations overview rolls the problem list up by area with an owner. Both are read only and both are lazy chunks, so the first load stays inside its budget.

- Added: extension pages, item 22. A consumer describes pages as data through `OPSCENTER_EXTENSIONS_PROVIDER` (`path/to/file.py:ClassName`, methods `extensions` and `extension_rows`, both optional). `server/modules/extensions.py` serves `GET /api/extensions` (the manifest, at most 12 pages) and `GET /api/extensions/<id>` (one page, at most 200 rows). With no provider there are no routes and the rail shows nothing extra.
- Added: a page is a `list` (rows drawn as text) or a `link` (one link to a tool the consumer runs). An id cannot be a path the core serves, and a test reads the app route table to keep that list from drifting. A group the core does not have is forced to Platform. A link must be http or https. Text carries no markup and is drawn as text, so a title with markup runs nothing.
- Added: the rail lists a consumer page after the core items of its group and the command palette finds it. A page the manifest does not name goes to the home page. A failing source adds no page and an open page says the source could not be read, which is not the same as nothing to show.
- Added: the Platform areas rollup, item 24. The problem list carries `areas`, one row per section with a status (the worst tone in it), the counts by tone, the problem lines and an owner and label from an optional `areas` block of the problem map. The core never invents an owner and says "No owner named" when none is set. The rows add up to the list's own line count, so they cannot disagree with the rail badge.
- Added: the rollup table on the Operations overview, above the area cards and on the overview only. A server that sends no `areas` shows no rollup, and a problem list that cannot be built still carries an empty `areas` so the two are told apart.
- Added: 36 server tests for the extension module, 7 in `optional_test.py` for the opt in, the read only routes and a failing source, 10 for the areas rows and 1 for the guarded fallback, 11 and 7 unit tests for the client decisions, and 8 browser tests with an accessibility scan in both themes. Each guard was proven by a mutant that its test catches.
- Not built here: a control on an extension page or on the rollup. Both read and show only, and a test fails if a button or a request that changes anything is added.
- Known: first load is 148.9 of 150 KB, up 1.7 KB from 147.2 on main. Only 1.1 KB is left, so the next additions must stay lazy.

## 2026-11-19 (v2.21.0, ops-center: Live tab, scope lines, restart options link, parity audit)

This is the second to last change for issue 308, which lists 24 items. I read each remaining item against the code before building anything, and most of what I had carried as open already existed, so this release adds only what was missing and records where each item lives. Two items are still open and are named at the end.

- Added: a Live tab on the Action Center, between Now and Alerts, listing what is acting right now. It merges the live tackle sessions with the consumer's active builds feed into one list, stuck first and then the freshest sign of life, with a count on the tab. `app/src/lib/liveWork.ts` makes the decisions so a test can load them without the browser. The tab is read only, and a test fails if the component or its logic ever imports a post function, sends a request or draws a button.
- Added: a source that cannot be read is an error on the Live tab and never a calm board. A failed builds source, or a sessions source that errors even while its last good copy is still held, says it could not read the source. "Nothing is acting right now" appears only when both sources answered and nothing is acting. A builds provider that is not configured is simply not a source.
- Added: a one line scope statement under the title on the four pages that had none: Action Center, Debt and improvements, Knowledge and Team Performance. A browser test reads each header and fails if one is missing or carries a semicolon or an em dash.
- Added: a "More restart options" link on the Hermes restart banner, next to "Restart when idle" and "After 5 quiet minutes", pointing at the Hermes engine card on the Operations overview. That card already shows the queued, waiting for idle and per phase progress, so no second page was built. A test checks the link target and that exactly one engine card is on the overview, and fails if the card is removed.
- Added: 12 unit tests for the Live logic and 6 browser tests with an accessibility scan in both themes.
- Documented: where each of the issue's 24 items lives in core. Per area platform health is the Operations overview over the problem list. The live data line, synced chip, improvements banner and the Enterprise fallback warning (shown when it is billing, so quiet while it is off) are the header feed in `shell/HeaderBits.tsx`, and the restart banner is its own component. The per repo tabs with a working state, the Needs me, In progress, My PRs and Recently shipped sections, the Stuck state and the blocking, high, medium and low rollup are on the Reviews page. The initials avatar and the coverage meter are the shared person card. The flat rail and the `/work` page are layout choices: core groups the same items under Operate, People, Knowledge and Platform, and `/jira` holds the same sprint, backlog and changes content.
- Not built, on purpose: a Stop action, which needs its own design under `standards/automation-safety.md`, and `POST /api/automation/approve`, which is a consumer contract about what approving an automation table row means.
- Known: first load is 147.1 of 150 KB, so any further additions to the Now tab must stay lazy.
- Still open: item 22, the extension point that lets a consumer add a page and a rail item without a core change (DESIGN 12.67 states this gap), and item 24, a Platform page that groups the problem list by area with an owner. Both are the next change.

## 2026-11-19 (v2.20.0, ops-center: counters row, waiting on me panel, active builds provider slot)

A consumer porting to the core found the Action Center without the at a glance parts the running ops center has (issue 308, items 6, 7, 8 and 26). Three additions to the Now tab, all read only, all loaded after first paint so the landing page keeps its first load budget.

- Added: a counters row at the top of the Now tab, one link per source that can wait on me: actions open, reviews waiting, alerts, platform problems, debt entries, builds waiting and, only while the tracker slot answers, work waiting. `app/src/lib/counterRow.ts` decides which tiles show, so a test can load it without the browser. A tile whose source is off is left out and is never shown as a zero. Every tile points at a route the app really serves, and a test reads the route table to keep it that way.
- Added: a waiting on me panel under the counters, every pull request that needs a decision from me grouped by repo (platform, team, then each other repo), each row saying what the click is and linking to its card on the Reviews page. It lists and links only. The one guarded Approve and merge flow, with its typed confirmation and maintenance window check, stays on the Reviews card, so there is no second and faster path around it. A test fails if the component or its logic ever imports a post function or sends a request.
- Added: an active builds panel for agent work that is running, stuck, failed or finished, fed by `GET /api/active-builds`. The feed is a provider slot like docs drift. The consumer supplies where sessions come from and how it knows one is alive, and the core owns the row shape, the four states, the limits and the route (`server/modules/active_builds.py`, opt in with `OPSCENTER_BUILDS_PROVIDER`). With no provider there is no route and no panel. The route is read only and closed until the provider authorises `active-builds.read`.
- Added: a source that fails, is slow (cut off at 8 s) or returns something that is not a list is reported as an error and shown as "I could not read the build source", never as an empty board, because nothing running and unable to tell are different answers. Every request asks the provider again and nothing is cached, so a build that died is not shown as running. An unknown state is kept and drawn as the provider sent it, never called running. Only http and https addresses become links.
- Added: stuck rows list first, then failed, running and finished, and a running or stuck row is aged by its last output.
- Added: 14 unit tests for the counters and the waiting panel, 11 for the builds logic, 21 server tests for the module and 6 more in `optional_test.py` for the opt in, the read only route and a failing source, and 7 browser tests with an accessibility scan in both themes.
- Not built here: a Stop action on a running build. It is a side effect with no existing route, so it needs its own design under `standards/automation-safety.md` (live re-verification and a typed confirmation). The panel has no button and a test keeps it that way until that design exists.
- Known: first load is 147.4 of 150 KB, so the next additions to the Now tab must stay lazy.

## 2026-11-19 (v2.19.0, ops-center: Knowledge page endpoints served, Debt page filters)

A consumer porting to the core found the Knowledge page empty and the Debt page without the filters the running ops center has (issue 308, items 14 and 17). Checked against v2.18.0 by comparing every path the app calls with the routes the server registers.

- Added: `server/modules/knowledge.py` serves the five paths the Knowledge page called with nothing behind them: `GET /api/curation` (staged proposals, minus any the applier already recorded for the same content, each with its pending send back note), `GET /api/applied` (every recorded outcome), `GET /api/curation/preview/<fp>` (the staged body as a page for a new tab), `GET /api/knowledge/publish-modes` and `POST /api/knowledge/publish-mode` (the per class mode, written through `engine/publish_mode.py` under its own lock). Approve, reject and send back were already served by `POST /api/approve`.
- Added: the preview page is model written HTML opened on the app's own origin, so it is sent with a policy that runs no script, loads nothing and cannot be framed, plus `nosniff` and `no-store`. A name with a path separator or a leading dot is a 404 that does not echo the name.
- Added: every read answers an empty board when a file is missing or unreadable, so a consumer that has not run the knowledge job yet sees an empty Proposals tab and not an error.
- Added: severity, goal, effort and status filters and two fold toggles (has folded entries, folded into another) on the Debt page, with `app/src/lib/debtFilters.ts` holding the decisions so a test can load them. Each filter offers only values present in the current tab, with counts. Effort is free text in the entries, so it is banded by its leading size word or a stated duration, and anything else reads as unsized.
- Added: 11 server tests for the module and 5 unit tests for the filters, and an end to end check through the real route registry that the five routes answer, the preview carries its policy, a traversal name does not read outside the proposals folder, and a bad mode or class is a 400 or 404.
- Known and not fixed here: the Approve and kind buttons on automation cards post to `api/automation/approve`, which no server module serves. What approving a table row means is the consumer's own decision logic, so this needs a stated contract before it is built. The rest of issue 308 (the active builds panel with a Stop action, the counters row, the per repo waiting panel, the Platform health page, the flat rail and the header strip) follows in later pull requests.

## 2026-11-19 (v2.18.1, ops-center: the accessibility browser test no longer fails on its own cleanup)

The `app` check went red on a dependency update (#304) while every axe assertion passed: the test's cleanup deleted the browser profile while a Chrome helper process was still writing it, and `rmdir` failed with `ENOTEMPTY`.

- Fixed: `opscenter/app/tests/axe.test.mjs` stops the browser the way `liveActions.test.mjs` and `ocTabs.test.mjs` already do. Chrome starts in its own process group, the whole group is killed, the test waits up to 5 seconds for the exit, and a profile folder that still cannot be removed is a warning, not a failure.
- Consumers: nothing to change. Only the core's own test suite changes.

## 2026-11-18 (v2.18.0, ops-center: tracker slot off by default, two dead Jira tabs fixed, DESIGN says what ships)

A consumer porting to the core read the running ops center against the design and found that the server and structure promises did not match the tree (issue 308, items 20 to 24). Checked against v2.17.0, four of the five were real. This entry closes them and records the larger gaps the same issue found, which are the next changes in the program.

- Changed: the work tracker routes (`/api/jira/*` and `/api/sprint-move`) are registered only when `OPSCENTER_TRACKER` is on, the same null slot the people pages use. Off, each answers 404 and the app hides the Jira rail item, its shortcut, its palette entry and its pages, and an old link leaves for the home route. Before, a consumer without the reference tracker got a 502 from a driver that was not there on four of the seven reads, which the tracker parameters file promised could never happen. Breaking for a consumer on the reference tracker: set `OPSCENTER_TRACKER=1` or the Jira pages disappear.
- Fixed: the Backlog and Changes tabs called `api/backlog` and `api/change-approvals`, which no server route serves, so both answered 404 even with a working tracker. They now call `api/jira/backlog` and `api/jira/approvals`, which the server registers. `tests/trackerSlot.test.mjs` pins both paths.
- Added: `app/src/lib/trackerSlot.ts` (the slot decision, free of React, mirroring `peopleSlot.ts`), `TrackerGate` on the three Jira routes, an item level `slot` flag on the rail and `groupsFor(people, tracker)`.
- Added: server tests that every tracker route is a 404 with the slot off and registered with it on, and a browser test that with the slot off the rail has no Jira item and `/jira` lands on the home route. The browser fixtures serve needs me and approvals like a configured tracker does.
- Changed: `opscenter/DESIGN.md` header no longer says no code exists, and a new section 12.67 states which files of the 1.1 layout exist, which were built under another name (`stores.py`, `optional.py`, `runtime_slot.py`, `tracker/params.py`) and which are not built (`state.py`, `migrate.py`, `deploy.py`, `adopt.py`, the params schema, the slot loader and `local/modules.json`), where a consumer's own server routes plug in, what the scheduled jobs card includes and why it can show none (`CRONPULSE_REPOS` defaults to placeholder names), and the Platform areas data contract that `problems.py` already implements.
- Known and not fixed here: the Knowledge page calls `api/curation`, `api/applied`, `api/automation/approve` and `api/knowledge/publish-modes`, and no server module registers them, so Proposals, the applied log and the publish mode switch cannot load. The engine behind them (`engine/publish_mode.py`, `engine/applied_log.py`) is in the tree. A consumer cannot add a rail item or a page without a core change. The flat rail, the work tracking page, the Platform health page and the header strip of issue 308 are a design decision, not a defect, and follow as their own pull requests.
- Consumers: on the reference tracker, set `OPSCENTER_TRACKER=1` on the server. On another tracker, change nothing and the Jira pages stay hidden.

## 2026-11-18 (v2.17.0, ops-center: neutral lane names, people pages off by default, phone access installer, plan page and adoption path)

A consumer reviewed the shipped ops center against the design rule that the core names no tool, app, host or person. Five gaps came out: the phone push plugin had no pin the nightly could read and no runnable setup, the app still carried one consumer's lane names, the people pages were shipped on and not behind an empty slot, the plan page had no documented contract, and nothing described how an existing ops center moves onto the core app. This release closes them. Ideas intake and team awareness stay out of the core by decision.

- Added: `hermes/phone_access.py` with the commands `plugin` (install from the pin, `--check` exits 1 on drift), `key`, `tls`, `edge`, `pair` and `gateway-check`, and `hermes/api-access-setup.md`, the runnable procedure for the API key, the private authority and edge certificate, the TLS edge on the API port, pairing and the check that the retired chat bot is gone (rules `hermes-api-access.6` and `hermes-api-access.8`). It prints no key and no pairing link.
- Added: a `pin` object (repository, path, full commit, version) on the `phone-push` entry of `hermes/tools.json`. It is data a consumer overrides with `--pin-file` or `--repository`, `--path`, `--commit` and `--version`. A consumer whose plugin source is private supplies its own source that way and the core never names it.
- Changed: `standards/hermes-api-access.md` (version 1.1) names the installer and the check in sections 6 and 8, and section 10 states a design assumption in place of a note on what was not checked: the phone is always on a network that can reach the host. `standards/rules.json` acceptance lines for `hermes-api-access.6` and `hermes-api-access.8` name the commands, and `hermes/skills/core-practices/SKILL.md` is regenerated.
- Changed: the ops center app, server, lanes, engine and tests use the neutral lane names `platform` and `team` (`TeamReviews`, `useTeamReviews`, `fetchTeamReviews`, `postTeamReview`, `postTeamDecideFix`, `/api/team-reviews`) in place of a consumer's own lane names, and the secondary repo tests say `secondary`.
- Changed: the earlier review API paths stay served as aliases of the same handlers so an older app build keeps working, and `routes.lock.json` keeps every route (`ops-center-layout.1.9`).
- Changed: the people pages (1:1 board, yearly reviews, member reviews, team performance and history) are behind a null slot. With `OPSCENTER_PEOPLE` unset the server adds no people route, the app reads the 404 as off, hides the People group from the rail, shortcuts and palette, and sends an old people link to the home route. Tests: `server/server_test.py` (slot off and on) and `app/tests/peopleSlot.test.mjs`.
- Added: `opscenter/plans/plan-page.md`, documentation only: the plan and briefing archive page is a downstream page with a neutral contract, one named writer, a schema, a fixture and a test. The core builds no screen for it.
- Added: CONSUMING.md section 3, "Moving an existing ops center onto the core app": run the new server beside the old one on another port with the state read-only, diff the two, cut over. The conformance checker in `opscenter/DESIGN.md` section 3.3 is not built, so the section documents the closest existing checks and says what they do not cover.
- Migration: none required. A consumer that ran its own people pages sets `OPSCENTER_PEOPLE` to keep them. A consumer that pins the phone plugin elsewhere runs `python3 hermes/phone_access.py plugin --check --pin-file <file>` and the registry pin never applies to it. Adoption risk is low.
- Tests: `tests/test_phone_access.py` (15 cases, covering the pin precedence, drift, a rejected branch or short commit, the key mode and the TLS edge including a refused client and an upgrade tunnel), the app suite (56 tests and 12 browser tests), the ops center server, engine, lanes, gates, people and tracker suites, and the section 13 checks.

## 2026-11-18 (v2.16.0, hermes: the Spawned sessions pane shows all background agent work, and which kind to use)

A consumer kept wondering whether background work was still running, because the pane only knew sessions started by `hermes chat` from a session terminal. Workstreams, delegated subagents and background terminal processes left no row anywhere a person looks. Each of them does leave a readable trace in the agent's own records, so the plugin now reads all four and shows them in one pane.

- Added: `hermes/plugins/session-children/collect.py`, one read-only collector per kind (workstreams, headless runners, subagents, background processes) that returns items with one shape: title, state (running, finished, failed, stuck), start, last activity and outcome. A failed source is reported as unavailable and never hides the others.
- Added: the `subagent_start` and `subagent_stop` hooks in the plugin and a `subagents` journal table in its link file, for subagents the agent does not record as background delegations. Only a one line goal of at most 120 characters is kept, and rows older than 7 days are dropped.
- Changed: the `/summary` route returns `all`, `sections`, `running` and `attention` next to the existing `by_parent` and `by_child`, so an older desktop half keeps working. `hermes/desktop-plugins/session-children/plugin.js` shows four sections with Eastern times, a coloured edge on a failed or stuck row, running work in the accent colour only, a fade for finished rows after 10 minutes, and a status bar chip for running and needs-a-look counts.
- Changed: a running item with no activity for 20 minutes is stuck (set `SESSION_CHILDREN_STUCK_SECONDS` to change it). A finished row leaves after 30 minutes, a failed or stuck row after 6 hours.
- Added: `hermes/configurations.md` section 19 (version 1.8), the recommended standard for background work: workstreams for long agent work the owner would wonder about, subagents only for quick internal look-ups, background terminal only for plain scripts, headless runners for supervised multi-hour builds. `hermes/README.md` version 1.5.
- Limits, stated plainly: a background process records no output time so it is never shown as stuck, a synchronous subagent is seen only through the hooks while its owner process lives, and a workstream registry the plugin does not recognise shows as unavailable.
- Migration: the nightly job copies both halves into the agent home and prints `RESTART`. Restart the desktop app once so the route and the two new hooks load. The link file gains a table on first use and needs no manual step. Adoption risk is low: the route is read-only against the agent's records, and the plugin still writes only its own file and the existing hidden and archived flags of its own runners.
- Tests: `tests/test_session_children.py` (41 cases, synthetic sessions and a scratch agent home only, including the real session store schema, the agent's own hook names and the pane helpers run under node), plus `check-ascii.py`, `check-links.py`, `check-placeholders.py`, `check-hermes-tools.py`, `check-changelog.py`, `check-changelog-versions.py`, `check-sanitised.py` and `check-consumer-neutral.py`.

## 2026-11-17 (v2.15.0, hermes: session-status and session-children ship as core plugins)

A consumer ran two desktop plugins that made its agent sessions legible: a badge on every sidebar row, and a link from each session spawned out of another session's terminal to its launcher. Both pass the scope test, so the core now ships them as source and the nightly job installs them, instead of each consumer rebuilding them. Until now the core only recorded a decision per plugin and could install a plugin that something else provided.

- Added: `hermes/plugins/session-children/` (the agent half: hooks, link store, read-only backend route) and `hermes/desktop-plugins/session-children/` and `hermes/desktop-plugins/session-status/` (the desktop halves).
- Added: `"source": "core"` for a plugin entry in `hermes/tools.json`, the entries `session-status` and `session-children`, and `ensure_core_plugin` in `hermes/apply_setup.py`: each shipped half is compared by content hash, replaced by writing a new directory beside it and renaming it into place, the agent half is enabled, and the report says `RESTART`. `--check` reports a copy that differs and changes nothing.
- Changed: `session-children` loads the agent's own modules (its session store and web framework) through one helper in `children_store.py` instead of a top level import, because they come with the agent and are not dependencies the plugin installs or can pin, so `repo_checks.py` RC012 (`scripting-python.1.2`) does not apply to them. No check was changed or skipped.
- Added: the per-consumer opt-out. `<agent home>/core-opt-out.json` holds `{"plugins": {"<id>": "<reason>"}}`. An opted-out plugin is not installed, updated or enabled, and the run prints `SKIPPED` with the reason without failing. An entry with no reason, an id the core does not ship, or an unreadable file prints `MISSING` and installs no core plugin on that run. An installed copy is never removed.
- Changed: `checks/check-hermes-tools.py` accepts `"source": "core"` in place of an install command and fails when the shipped source is missing.
- Changed: `hermes/configurations.md` section 18 (version 1.6) and `hermes/README.md` section 7 (version 1.3) describe both plugins, what they write and their limits.
- Migration: both entries are required, so the next nightly run copies them into the agent home and prints `RESTART`. Restart the desktop app once so the backend route mounts. Adoption risk is medium for `session-children` (a child session started from a session terminal is hidden while it runs and archived when it finishes cleanly, a failed one stays visible) and low for `session-status` (a badge and desktop notifications). The nightly replaces an installed copy that differs, so a consumer that edits one loses the edit and changes it by pull request here. A consumer that does not want a plugin lists it in `core-opt-out.json` in the agent home with a reason, and the job leaves it alone.
- Tests: `tests/test_core_plugins.py` (16 cases, on 3.9 and the newest interpreter), a scratch-home run of `apply_setup.py` with the real `hermes plugins enable`, and `check-ascii.py`, `check-links.py`, `check-placeholders.py`, `check-rules.py`, `check-hermes-skills.py`, `check-hermes-tools.py`, `check-changelog.py`, `check-changelog-versions.py`, `check-authors.py`, `check-sanitised.py` and `check-consumer-neutral.py` pass.

## 2026-11-17 (v2.14.0, ops-center-layout and local-ops-app: uniformity probe, computed build version, paid fallback switch)

The local ops center finished its second sweep on the hub page parts of v2.13.0 and found three practices worth a rule: a sweep is proven by one probe module over every route, not by page-by-page review, the build card version is computed at build time instead of a manifest number nobody bumps, and a paid fallback model account is used only while an owner switch allows it.

- Added: `standards/ops-center-layout.md` rules 23 and 24 (version 1.6) and `ops-center-layout.1.23`, `ops-center-layout.1.24` in `standards/rules.json`.
- Added: `standards/local-ops-app.md` section 21, Paid fallback model account (version 1.5), and `local-ops-app.21.1` to `local-ops-app.21.4` in `standards/rules.json`.
- Changed: `hermes/skills/core-practices/SKILL.md` regenerated from the registry.
- Migration: a local ops center adds a probe module and its CI test (rule 23), computes its build card version at build time (rule 24), and, when it holds a paid fallback model account, gates it in the credential pool behind a switch that starts off (section 21).
- Tests: `check-ascii.py`, `check-links.py`, `check-placeholders.py`, `check-rules.py`, `check-hermes-skills.py`, `check-changelog.py`, `check-changelog-versions.py`, `check-sanitised.py` and `check-consumer-neutral.py` pass.

## 2026-11-17 (v2.13.2, contributing: the eir-review check also reports on merge queue commits)

The required check `eir-review` first stalled the merge queue, because the queue tests a temporary merge commit and the review only reported on pull request heads. The review now also reports on a queue commit whose pull request already passed it on its current head commit, so the queue merges as before.

- Changed: nothing in the shipped standards; behaviour of the review service only. A pull request that has not passed `eir-review` still never gets a pass on its queue commit.
- Migration: none.
- Tests: `check-ascii.py`, `check-changelog.py` and `check-changelog-versions.py` pass.

## 2026-11-17 (v2.13.1, contributing: eir-review is now a required check on the core)

The check run `eir-review` from the Eir review of contributor pull requests is now required on the core's default branch, pinned to the review App so a workflow cannot forge it. A repository-admin bypass for pull requests only is the owner's break glass if the review is down.

- Changed: nothing in the shipped standards; `CONTRIBUTING.md` and `CONSUMING.md` already describe the review. A contributor pull request now waits for `eir-review` as well as `ci` and `visual`.
- Migration: none.
- Tests: `check-ascii.py`, `check-changelog.py` and `check-changelog-versions.py` pass.

## 2026-11-16 (v2.13.0, kit and ops-center-layout: the hub page parts and rule 22)

The ops center rebuilt its pages on one design system: one hub header, two tab levels, one section, panel, row, stat tile, status pill and compact empty note, under an identity accent that is never a state. They are generic, so they ship in the kit and the layout standard gains the rule that holds them.

- Added: `HubPageHeader`, `HubTabIntro`, `HubTabs`, `HubSegmented`, `Section`, `Panel`, `Row`, `HubStatTile`, `HubStatRow`, `EmptyNote`, `StatusPill` (with `statusTone` and `STATUS_WORDS`), `FilterMenu`, `HubAccentStyle` and `hubAccentRules` in `opscenter/kit/src/hubpage/`, exported from the kit index, with their `hp-` styles in `kit.css`. `hubPageViolations` is the conformance function an app's own test calls.
- Added: `standards/ops-center-layout.md` rule 22 (version 1.5) and `ops-center-layout.1.22` in `standards/rules.json`.
- Added: a "Hub page parts" gallery specimen, `opscenter/kit/tests/hubpage.test.tsx` (19 cases) and the new specimen baselines.
- Changed: nothing existing. Every export is new and opt-in, no current component, class or token changes.
- Migration: none. A consumer that wants the parts maps its hub keys to hue tokens with `hubAccentRules` and sets `data-hub` on the page root.
- Tests: the kit unit tests, `tsc` for the kit, the gallery and the tests, and the `check-*` scripts pass.

## 2026-11-16 (v2.12.3, contributing: how the Eir review of a contributor pull request works)

Contributor pull requests now get the check run `eir-review`; this documents what it does and how a contributor or the owner reads and overrides it.

- Changed: `CONTRIBUTING.md` (new "Review" rule) and `CONSUMING.md` section 7 ("Review and merge") describe the local-model review, the owner-only paths, the passthrough for the owner, Renovate and Claudius, and the owner's approval override.
- Migration: none until `eir-review` is made a required check; a consumer's agent should read a failed review in the check summary and comment, fix it and push.
- Tests: `check-ascii.py`, `check-links.py`, `check-placeholders.py`, `check-changelog.py` and `check-changelog-versions.py` pass.

## 2026-11-16 (v2.12.2, kit: the gallery axe check runs on @axe-core/playwright 4.14)

The Label in Name pass (v2.11.1) made the kit pass the `label-content-name-mismatch` rule that 4.14 turns on, and the Renovate hold was lifted. This moves the pinned dev dependency.

- Changed: `opscenter/kit/package.json` and its lockfile pin `@axe-core/playwright` 4.14.0 (was 4.13.0).
- Migration: none. A dev dependency of the kit gallery check; consumers see no change.
- Tests: the gallery axe check passes with 4.14.0 in both themes, and the kit unit tests pass.

## 2026-11-16 (v2.12.1, release: a heading the release step cannot read fails the pull request check, and a missed version can be backfilled)

The v2.11.1 heading held parentheses in its description, so `checks/auto-release.py` skipped it without a message and the entry never got a tag. v2.12.0 was tagged above it, and auto-release refuses a version at or below the newest tag, so v2.11.1 could never be released and `check-changelog-versions` failed on `main`.

- Fixed: `checks/check-changelog-versions.py` fails a pull request whose release heading the release step cannot read (parentheses inside the description), with the line number. Every other heading in the file already reads fine.
- Added: `checks/auto-release.py --backfill vX.Y.Z` and a `backfill` input on the release workflow tag a version the release step missed. It needs a readable entry, no existing tag and a commit that is part of the branch, and an existing tag is still never moved.
- Fixed: the v2.11.1 heading now reads without parentheses, so it can be released.
- Migration: none. A consumer that syncs the release check sees no change unless its own heading has parentheses.
- Tests: `tests/test_auto_release.py` (backfill decisions) and `tests/test_changelog_versions.py` (the check matches what the release step reads), `ruff` and the `check-*` scripts pass.

## 2026-11-16 (v2.12.0, safe-restart: a gateway-only restart that waits for the gateway and any desktop backend)

A consumer that moved to the API server alone (`hermes-api-access`) lost the dashboard's per-turn idle proof, so the safe restart had only the session store lease to go on and restarted through a hard launchd kickstart. This adds the missing half.

- Added: gateway-only mode in `hermes/safe-restart/`, chosen when no backend label is configured. The idle check also reads the gateway health (busy flag, drainable flag, agent runs, API runs, process completions, delegations, any unreadable read is busy), and any backend the desktop app spawned (found through its spawn ledger, matched on process start time, loopback and not isolated) must prove itself idle. The helper never restarts or kills such a backend.
- Added: the restart reads the gateway and backends a second time right before it acts, refuses and blocks the card when either is busy, and restarts through the gateway's draining command instead of a kickstart. With the fence on, the same second read follows the freeze.
- Added: the `force` trigger token, the one opt-in path that skips the drain and kickstarts, and records on the card what the gateway was holding.
- Changed: `hermes/safe-restart/README.md` documents the mode and states the smaller guarantee (no session ids, no admission fence).
- Migration: none. A consumer with a backend label set keeps the single kickstart and the fenced mode as before. One without a label gets the new checks and the draining restart on its next sync.
- Tests: `tests/test_safe_restart_gateway_only.py` (health reasons, mode detection, ledger matching, backend proof, refusal, drain, force, fenced second read, no process signalled), the changed flag-off test in `tests/test_safe_restart_fence.py`, `ruff`, and the `check-*` scripts pass.

## 2026-11-16 (v2.11.1, kit: Label in Name, WCAG 2.5.3, so the accessible name starts with the visible text)

@axe-core/playwright 4.14 turns on the `label-content-name-mismatch` rule, and the gallery axe check found controls whose `aria-label` did not contain the text drawn on them (issue #273).

- Changed: the tool switch button (`rail` and `prominent`), the compact `SearchTrigger`, the `AccountMenu` trigger, the `BuildCard` button, the `ListControls` direction button and every `MonthGrid` day cell now start their accessible name with the visible text, then keep the spoken context after it. Whitespace text nodes separate the drawn pieces (tile, name, hint, keys, day number, event labels, "+N more") so the visible text reads as words; none of them paints anything.
- Changed: the names are now `<tile> <name>, <label>` (tool switch, for example `R Reports, Switch tool`), `<initials> <name> <role or email>, <label>` (account trigger), `v<version> [New] Live|Offline [<subtitle>]. Show what's new` (build card), `<label> Ctrl+K` (compact search), `Asc, switch to descending` (direction) and `<day> <event labels drawn in the cell> [+N more], <full date>, ...` (day cell).
- Migration: a consumer test that finds one of these controls by its exact old name must match the start or the end of the name instead (`/Switch tool$/`, `/^AL Ada Lovelace/`, `/^v2\.1\.0/`, `Find Ctrl+K`). Text a `MonthGrid` `renderDay` draws is not part of the name the kit builds, so a consumer that draws text there must keep it out of the visible run or the rule flags the cell.
- Changed: `renovate.json` no longer holds `@axe-core/playwright` below 4.14.0.
- Tests: the kit unit tests (1269) pass, the gallery axe check passes with `@axe-core/playwright` 4.14.0 in both themes, and the specimen baselines are unchanged.

## 2026-11-16 (v2.11.0, upward path: consumers open pull requests on a branch, not issues, never a fork)

The upward path was an issue the owner approved before the owning account opened the pull request. It is now the pull request itself, from a branch on the core, opened by the consumer.

- Changed: `CONSUMING.md` section 7 and section 11, `CONTRIBUTING.md` (authority, where the pull request comes from, "Reporting from a consumer"), the README (upward path, "Contributing back") and `hermes/README.md` state that a consumer's agent branches on the core and opens the pull request directly: no issue first, no approval step, never a fork. Every contributing account has write access; one without it asks the owner and does not fall back to a fork. A change under `.github/workflows/`, `checks/` or `templates/overlay/scripts/` is merged only by the owner.
- Changed: the shared skill `core-improvement-issue` is now `core-improvement-pr` (`hermes/skills/core-improvement-pr/SKILL.md`): branch from `origin/main` in a worktree, make the change, describe it by role, run the sanitising checks on the description, open the pull request with `gh pr create`, verify the head repository is the core, then drive it to merge. `core-practices` is regenerated to point at it.
- Changed: the optional private `report_repo` sections of the nightly are unchanged; they are a machine-made scan, not the upward channel.
- Migration: a consumer that synced the old skill name picks up `core-improvement-pr` on its next `hermes/sync_skills.py` run; the old name stops being installed. A consumer that still files improvement issues should open pull requests instead; open issues stay valid for a defect in the core.
- Tests: `check-ascii.py`, `check-links.py`, `check-placeholders.py`, `check-rules.py`, `check-hermes-skills.py`, `build_skills.py --check` and the diff-mode sanitising and neutrality checks pass.

## 2026-11-16 (v2.10.1, contributing: where a pull request comes from, branch or fork)

A fork pull request sat BLOCKED because GitHub held its first workflow runs for approval, with nothing in the docs saying so.

- Changed: `CONTRIBUTING.md` states that a contributor with write access pushes a branch and one without opens a fork pull request, what the maintainer checks before approving a fork's first runs, and that a fork's own `automerge` run fails by design while the `workflow_run` pass still enqueues it.
- Migration: none. Contributing accounts were given write access on this repo only, so their pull requests start CI without approval.
- Tests: `check-ascii.py`, `check-links.py`, `check-placeholders.py` and `check-changelog.py` pass.

## 2026-11-16 (v2.10.0, hermes-api-access: the agent reached from a phone over the API server only)

A consumer ran the dashboard service for its phone app, then a second isolated copy with its own sign-in, plus a chat-platform bot for alerts. Three surfaces held the same session store and each needed its own credential. It moved to the gateway API server alone, and the owner approved the design in issue #284.

- Added: `standards/hermes-api-access.md` with nine registered rules (`hermes-api-access.1` to `.9`): one loopback API behind a TLS edge on a private authority, the key kept only in the agent env file, the edge narrowing the plain session list and ignoring client exclusions, a pairing code served to loopback only and shown as a QR for 60 seconds, a push plugin pinned to a reviewed commit with a drift check, the order for retiring a dashboard service, retiring a chat bot, and an idempotent edge installer. Section 10 states what was not checked (alert delivery to a phone on a different network from the host).
- Added: `hermes/configurations.md` section 17 and the `phone-push` decision in `hermes/tools.json` (adapt, not required).
- Changed: the README standards table lists the new doc, and `core-practices` is regenerated with the new rules.
- Migration: none. A consumer that still runs the dashboard keeps working until it chooses to retire it. One that adopts the standard loses the dashboard's per-turn idle proof for restarts, which the gateway-only safe restart issue (#276) covers.
- Tests: `check-rules.py` (255 rules, 0 problems), `check-hermes-tools.py`, `check-hermes-skills.py`, `check-ascii.py`, `check-links.py`, `check-placeholders.py` and the diff-mode sanitising and neutrality checks all pass.

## 2026-11-16 (v2.9.1, ci-cd-release: runner pool wording and label drift)

- Changed: `ci-cd-release.md` describes the self-hosted runners as an ephemeral x64 pool on a dedicated Linux container (no container runtime VM, no Rosetta note), and adds a runner label drift rule: a `runs-on` list or `CORE_CI_RUNNER` value naming a label the pool does not offer leaves runs queued while slots idle, so each repo guards it and the watchdog reports a label mismatch.
- Changed: the PowerShell runner note, `local-ops-app.md` section 10, `CONSUMING.md` and the `core-ci.yml` template comment say x64 instead of arm64.

## 2026-11-16 (v2.9.0, ops center app: the push channel client and one time module)

The app part of Local Ops App section 20 and Ops Center Layout rule 21 (issue 279). It needs the server part (the push channel pull request) to be live, and without it the stores keep their own timers.

- Added: `src/lib/live.ts`, the client of the push channel. One EventSource, a hello catch-up, a backoff of 1, 2, 5, 10 and 30 seconds, tab presence sent debounced with visibility and the endpoints the tab shows, and `setAliases` for the short topic names.
- Added: `src/lib/time.ts`, the one time formatter (clock time with the zone abbreviation, day, stamp, full time, day key, spelled-out relative times, span words). `setTimeZone` picks the zone.
- Changed: `createLiveStore` takes `{ topics, path }`. A store with topics reloads once (coalesced 250 ms, only while the tab is visible, one queued read when a topic moves during a read) and stretches its timer while the channel is live. `useData` listens on `data:<file>`. A store without options behaves as before.
- Tests: `tests/live.test.mjs` (8) and `tests/time.test.mjs` (7), both in `npm test`. The header chip and the notice tray wiring are not part of this change.

## 2026-11-16 (v2.8.0, ops center server: the push channel)

The server part of Local Ops App section 20 (issue 279). One event stream tells every open tab which topic moved, and the tab reads the endpoint it already knows.

- Added: `opscenter/server/live_bus.py` (topic versions hashed without stamp keys, the quiet first sight, the hello catch-up, a cap on open streams, tab presence, a flap guard), `live_watch.py` (data scan, source watch that runs a configured bundler once the files settle, a warm loop that reads declared endpoints only while a tab is visible) and `live_routes.py` (`GET /api/live`, `POST /api/live/presence`, the loop wiring). Stdlib only. The consumer fills `live_bus.ALIASES` for short topic names and sets `OPSCENTER_LIVE_SOURCES` and `OPSCENTER_LIVE_BUNDLE` for the source watch.
- Changed: the registry has a `stream` route kind (a GET whose handler returns an object with `serve` and `close`), `app.py` serves it with no Content-Length and runs the loop as a background job, and a registry `on_response` hook sees every 200 GET answer.
- Migration: none for a consumer that does nothing. The stream and the loop are idle until a tab connects.
- Tests: 37 new in `live_bus_test.py`, `live_watch_test.py` and `live_routes_test.py`.

## 2026-11-16 (v2.7.0, ops center kit: notice tray and spelled-out time)

Kit parts for Ops Center Layout rules 18 and 21 (issue 279).

- Added: `NoticeTray`, `Notice` and `sortNotices` (`src/chrome/NoticeTray.tsx`). One 44 px row per system notice with a tone icon, a one-line title, at most one action and a chevron that opens the detail. Most severe first, no dismiss control, no element while the list is empty. Styles are in `kit.css`, a gallery specimen sits in the Chrome section.
- Added: `wording` on `When` and a second argument on `formatWhen`. `'long'` writes "3 days ago" and "in 5 minutes" with the same thresholds. The default `'short'` is unchanged.
- Tests: `tests/notice-tray.test.tsx` (order, empty, toggle, one action, no dismiss, roles, axe) and the long wording cases.

## 2026-11-16 (v2.6.0, ops center standard: one title and trail, one notice tray, attention row, Live view, time rule, push channel)

A consumer report (issue 279) described how one ops center was reorganised and measured. This entry carries its rules as standard text. The kit parts and the server module follow as separate pull requests.

- Added: Ops Center Layout rules 17 to 21. The header names the open page as one title and one trail, system notices share one tray, the landing page opens on an attention row that reads the badge counts, everything moving now has one Live view, and every time is in the operator's zone from one module. Ops Center Layout is version 1.4.
- Added: Local Ops App section 20, the push channel. A server-sent-events stream carries topic versions and never payloads, a version is a hash of the content without its stamps, presence gates every upstream read, a source change is bundled when it happens, and the client falls back to polling by itself. Local Ops App is version 1.4. Section 15 stays the polling budget the channel falls back to.
- Added: 10 rules in `standards/rules.json` (`ops-center-layout.1.17` to `1.21`, `local-ops-app.20.1` to `20.5`), all level must and check kind test. They are not added to `opscenter/applicability.json`, which lists only rules the owner has decided apply.
- Migration: none. A consumer's next core status run reports the new rules as unverified until it carries the tests the acceptance text names.

## 2026-11-15 (v2.5.1, the changelog check skips merge queue runs)

Clean Renovate dependency pull requests were ejected from the merge queue because `check-changelog.py` ran again on the queue's synthetic branch and failed there.

- Fixed: `check-changelog.py` returns success with a note when it runs for a `merge_group` event. The queue's branch has no pull request head ref, so the dependency-bump rule from v2.4.1 could not recognise a Renovate branch, and the pull request had already passed the check as a `pull_request` run. A pull request is checked exactly as before.
- Migration: none.
- Tests: 1 new in `tests/test_check_changelog.py` (a merge group run skips the check).

## 2026-11-15 (v2.5.0, tool launcher carousel gets depth, float and sheen, and image marks keep their shape)

The tool launcher carousel read flat, and a finished-art mark was cropped to a circle inside a tinted disc.

- Changed: side tiles tilt in depth (a coverflow `rotateY` driven by `--tl-off`, with `perspective` on the track) so the ring reads as a ring. The centred tile floats, pops once as it arrives and carries a slow sheen sweep. All timing uses the `--dur-*` and `--ease-*` tokens and the sheen colour is a `color-mix` of `--text-primary`.
- Changed: a tile face or rail switch tile whose mark is an image is a squircle with no tinted disc, so supplied art keeps its own plate. Initials and SVG icon marks keep the circle. The tile mark is 6rem and the face 5.25rem.
- Reduced motion: the float, pop and sheen join the existing no-animation list; the static tilt stays so the layout is identical.
- Migration: none. A mark that relied on the circular crop must carry its own shape.

## 2026-11-15 (v2.4.4, hold @axe-core/playwright below 4.14 until the kit has a label-in-name pass)

Renovate's `@axe-core/playwright` 4.14 bump (#162) stayed red because 4.14 turns on the `label-content-name-mismatch` rule in the gallery axe check.

- Changed: `renovate.json` holds `@axe-core/playwright` below 4.14.0. The rule flags the rail, prominent and compact buttons, the account trigger, the gallery build card, the list-controls direction button and every month grid day cell, so the kit needs one deliberate Label in Name (WCAG 2.5.3) pass before the bump can merge. Lift the hold in the change that does it.
- Migration: none.

## 2026-11-15 (v2.4.3, the account trigger and month cell names include their visible text)

Fix for the WCAG 2.5.3 Label in Name finding that the newer axe-core (4.14) raises in the gallery visual check (`label-content-name-mismatch`).

- Fixed: the `AccountMenu` trigger's `aria-label` now ends with the visible sub line (role or email) after the display name, and each `MonthGrid` day cell's `aria-label` now lists the event names shown in the cell after the date and event count. The visible text is part of the accessible name, so speech-control users can say what they see.
- Changed: the `AccountMenu` trigger name is `Account: <name>, <role or email>` instead of `Account: <name>`. A consumer test that finds the button by its exact old name must match the start of the name instead (`/^Account: <name>/`).
- Migration: none beyond the test note above.
- Tests: `tests/shell-switcher.test.tsx` finds the trigger by the start of its name; the kit's month grid, account and shell tests pass.

## 2026-11-15 (v2.4.2, GitHub Actions pins refreshed in workflows and overlay templates)

Renovate's grouped update of the GitHub Actions the core and its consumer templates use.

- Changed: `actions/create-github-app-token` v3.3.0, `actions/setup-node` v7.1.0, `actions/setup-python` v7.1.0 and `actions/upload-artifact` v7.0.2 in this repository's workflows and in `templates/overlay/.github/workflows/` (`core-ci.yml`, `core-update.yml`, `lint-sweep.yml`), so a consumer gets the same pins on its next sync.
- Migration: none by hand. Run `scripts/sync-core.py` to take the refreshed overlay workflows.

## 2026-11-15 (v2.4.1, dependency bumps need no changelog entry)

`check-changelog.py` failed every Renovate pull request that touched a dependency manifest, so five dependency updates sat red and never merged.

- Fixed: a pull request from a `renovate/` branch whose every changed file is a dependency manifest or lockfile (`package.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `requirements.txt`, `requirements-dev.txt`) no longer needs a changelog entry. Any other file in the diff, or any other branch, keeps the rule.
- Migration: none.
- Tests: 4 new in `tests/test_check_changelog.py`.

## 2026-11-11 (v2.4.0, the upward path is a plain issue on the core)

The private repository that received consumer reports is retired, so nothing could be filed there. The upward path is now a plain issue on this repository, and the nightly files nothing upward by itself.

- Changed: `CONTRIBUTING.md` ("Reporting from a consumer" and the Authority bullet), `CONSUMING.md`, `README.md` and `hermes/README.md` describe the new path: a consumer's agent opens one plain, sanitised issue on the core, described by role with no names, hosts, addresses, tokens or paths; the owner approves the item; the account that owns it opens the pull request, declares the outcome with `Refs #N` or `Closes #N`, and merges it once `ci` and `visual` pass.
- Added: the shared Hermes skill `core-improvement-issue`, the procedure for that issue (scope test, draft by role, the three sanitising checks, `gh issue create` on the core). `core-practices` points at it.
- Removed: the `core-consumer-report` skill (the full report into a single per-account issue in the retired repository). The skill sync removes it from each consumer on the next nightly.
- Removed: `checks/check-closing-refs.py` and its `checks.yml` step. It guarded issues labelled `consumer-report`, which never exist on this repository; pull requests now declare `Closes #N` freely.
- Kept, inert by default: `hermes/report.py` (the `nightly:candidates` and `nightly:changes` sections) and the account and peers lists in `hermes/consumption.py`. With no `report_repo` in `consumer.json` (the default, and the documented path) the report step logs "no report_repo configured; nothing filed" and makes no call, and the feed lists the account and peers as not collected. An owner may still set `report_repo` to a private repository; the scan helpers stay because the consumption feed uses them for adoption suggestions.
- Migration: none required. A machine that has `report_repo` set to the retired repository gets a "cannot confirm ... is private" line each night until the key is removed from `consumer.json`.
- Tests: 1 new in `tests/test_nightly_config.py` (the nightly report step with no `report_repo` logs the line, files nothing and calls no `gh`); updated in `tests/test_nightly_report.py` and `tests/test_consumption.py` for the new messages; the closing-reference tests are removed with the check.

## 2026-11-10 (v2.3.1, the overlay lock hash covers only the copies the sync writes)

Fix for #264. In the overlay's `scripts/corehash.py`, `COPIES` listed `standards-core`, `tokens-core`, `lint-core` and `kit-core`, but the sync writes only `standards-core` and `lint-core` (`SYNC_MAP`). Since v2.0.0 the consumer owns `kit-core` and `tokens-core`, yet an edit to either made `check-core-sync.py` report drift.

- Fixed: `COPIES` is now derived from `SYNC_MAP`, so `content_sha256` in `standards.lock` covers `standards-core` and `lint-core` only. Editing `kit-core` or `tokens-core` no longer changes the hash. The hand refresh with `corehash.write_lock` in those pull requests is no longer needed.
- Migration: none by hand. An existing lock holds the old four folder hash, so the gate reports drift on the old scripts only until the next `scripts/sync-core.py`. That sync refreshes the overlay scripts, rewrites `standards.lock` with the new hash and prints a note when a consumer has `kit-core` or `tokens-core`. Pull v2.3.1 and run the sync, then commit `standards.lock` with the refreshed scripts.
- Not changed: the folder lists in `check-exceptions.py` and `core-ci.py` are path exclusions, not hashing, and still name all four.
- Tests: 1 in `tests/test_checks.py` (own code folders leave the hash unchanged, each synced folder still changes it).

## 2026-11-10 (v2.3.0, safe Hermes restart: freeze new work, backend before gateway, behind a flag)

Hermes safe restart gains a fenced mode (#254). It is off by default, so restart behaviour does not change until the owner approves a live run and the default is turned on in a later change.

- Added: a freeze window in `hermes/safe-restart/safe_hermes_restart_exec.py`. The helper writes a freeze marker (30 seconds by default, a parameter), re-runs the whole idle proof inside the window and restarts nothing if work started. The freeze is released on every exit path, including a failed step and an exception, and the marker expires on its own.
- Added: a stated and enforced order, backend first then gateway, each verified (a new process that stays up 30 seconds). A backend that does not come back stops the run before the gateway is touched.
- Added: the flag, off by default: `~/.hermes/state/safe-restart.fence`, `SAFE_RESTART_FENCE=1` or a `fence` token in the trigger file. With it off the helper does the original single gateway kickstart.
- Changed: the helper no longer runs `main()` on import (it runs under `__main__`), so it can be tested.
- Documented: `hermes/safe-restart/README.md` (fenced mode) and `hermes/configurations.md` section 14. No rule is added, so `standards/rules.json` is untouched.
- Tests: 7 in `tests/test_safe_restart_fence.py`: freeze release on failure and on a raise, freeze held during the re-check, the order, the flag and its window parameter, and flag off equals the old behaviour.

Refs #254, which stays open until the live run is approved.

## 2026-11-10 (v2.2.1, run the ops center app browser tests in CI)

CI only (#260). `.github/workflows/opscenter-app.yml` now runs `npm run test:browser` (axe, live actions and the three tabs) after the build,
on the same runner as the rest of the job (`vars.CORE_RUNNER`), with no fallback to a hosted runner, so a consumer that keeps its runners
local gets the same gate. The runner needs no Chrome of its own: the Chromium named by the pinned `playwright-core` is downloaded once per
version into a cached directory and passed as `CHROME_BIN`, with `CHROME_NO_SANDBOX=1`. The gate still fails, never skips, when the browser is missing.

## 2026-11-10 (v2.2.0, ops center app tabs for docs drift, sprint trend and live automation)

The ops center app gets the three tabs that were left unbuilt when their server pieces were lifted (#255). Each tab is hidden
when its provider is not configured, is built on the ops center's own kit and tokens, and has a page-level accessibility test
in the light and the dark theme (`opscenter/app/tests/ocTabs.test.mjs`, run by `npm run test:browser`).

- Added: the Docs drift tab in Knowledge (`/knowledge/drift`, OC-10). It reads `GET /api/docs-drift` and shows the newest drift run,
  the pages behind the code (most commits first), the pages with no verdict, and each app's README and changelog facts, with
  Check again and Run now. A 404 (no `OPSCENTER_DOCS_DRIFT_PROVIDER`) hides the tab and sends its route to Proposals.
- Added: the sprint trend card under the Jira Sprint tab and the Closed sprints tab (`/jira/closed`, `/jira/closed/<sprint id>`, OC-18).
  The card reads `GET /api/jira/sprint-trend` (the last closed sprints and the active one: items in sprint, done today, points
  done, carried on) and labels the figures as the tracker gives them, with no start of sprint snapshot. The tab lists the closed
  sprints and opens one read only through `GET /api/jira/sprint?id=`, which the server serves only for an id in the closed list; an
  id outside it shows a refusal and no tickets. A 404 or 501 from the sprint endpoints hides the card and the tab, and `/jira/closed`
  then lands on the Sprint tab. `routes.lock.json` gains `/jira/:tab/:sprintId`.
- Added: the Live automation item in Operations, Automation (`/operations/automation/live-automation`, OC-20). An enabled dark launch
  (its live switch reads on, or unreadable with the registry recording it as enabled) leaves the Action Center and is listed
  here with a Disable switch that asks first and sets the launch back to dark, where it returns to the Action Center. The Overview
  gets one card for it. The item is hidden when no dark launch is registered and its route then lands on the Overview.
- Decided: `standards/ops-center-layout.md` 1.3 section 6 records where live automation sits (an item in the existing Automation
  section, not a new section) and gains a change log table. No rule is added or changed, so `standards/rules.json` is untouched.
- Fixed: `opscenter/app/vite.config.ts` now dedupes `react` and `react-dom`, so a build in a checkout that also has the kit's own
  dependencies installed no longer bundles two copies of react (the page rendered blank and every browser test failed).

## 2026-11-10 (v2.1.0, register rules for the CMTrace logging standard)

Registry and documentation. `standards/cmtrace-logging.md` had no entries in `standards/rules.json`, so the status tool and the core-practices skill could not see it (#252).

- Added: section 13 "Registered rules" in `standards/cmtrace-logging.md` (version 1.2), 25 numbered rules that restate the enforceable statements of sections 1 to 9 without changing any of them.
- Added: 25 rules `cmtrace-logging.13.1` to `cmtrace-logging.13.25` in `standards/rules.json` (236 rules), scoped to `powershell`: 12 proved by a Pester test in the consumer (`test`), 13 checked in review (`review`, attested: static lint cannot prove format, path or content rules). `script_lint` PS001 and PS003 still cover the ASCII and empty-catch parts of rules 13.5 and 13.15 without owning them.
- Regenerated: `hermes/skills/core-practices/SKILL.md` from the registry.

## 2026-11-10 (v2.0.1, retire the hub log intake and reports plans)

Documentation only. The hub no longer consumes the core, so the owner retired the hub log intake and hub reports plans on 2026-11-10.

- Removed: `opscenter/plans/hub-log-intake-plan.md` and `opscenter/plans/hub-reports-plan.md`. Plan items that were not built are dropped.
- Kept: the built optional modules `server/modules/log_intake/` and `server/modules/reports/` with their tests, unchanged in behaviour.
- Reworded: `opscenter/DESIGN.md` (sections 12.57, 12.60, 12.61, 12.62), the two module docstrings and `opscenter/plans/README.md` no longer point at the plans.

## 2026-11-10 (v2.0.0, breaking: the core narrows to Hermes and the ops center)

Breaking. The core now holds only the Hermes tooling, the ops center and the standards those two rely on.
The shared web, shell and WPF standards are the owner's standards repo's (`web-ui-standard`, `web-ui-components-standard`,
`web-build-standard`, `web-api-runtime-standard`, `web-client-runtime-standard`, `web-shell-standard`,
`web-shell-modules-standard`, `wpf-design-system-standard`, `wpf-powershell-gui-standard`). Two former consumers stop consuming the core and one keeps its own overlay copy. Pinned older tags are unchanged
and keep working, including `templates/overlay/scripts/core-ci.py` at an old sha.

- Moved: `kit/` to `opscenter/kit/` and `tokens/` to `opscenter/tokens/`, as the ops center's own UI code
  (not a shared standard and not an overlay for other apps). The `@kit` alias in `opscenter/app`
  (`vite.config.ts`, `tsconfig.app.json`), the token imports, `operations.test.mjs`, the token build and
  its generated headers, the workflows (`kit.yml`, `opscenter-app.yml`, `visual.yml`,
  `gallery-release.yml`, `checks.yml`) and the docs follow. Behaviour is unchanged: the app builds, tests
  and bundles as before and the token build still certifies 359 of 359 contrast checks.
- Removed: `shell-packages/`, `lint/ui_lint.py` and its fixtures and tests, the web, shell and WPF standards
  (`web-ui`, `web-build`, `web-api-runtime`, `web-client-runtime`, `web-process-health`, `web-shell` and
  its `-auth`, `-deploy`, `-gateway`, `-manifest`, `-packages` and `-server` parts, `wpf-design-system`,
  `wpf-powershell-gui`), `standards/schemas/console.module.schema.json`, their 135 entries in
  `standards/rules.json` (211 rules remain), the kit tests and fixtures that tested `shell-packages/`,
  `kit/consumer/` and `kit/MIGRATION.md` (consumer adoption material), `checks/check-kit-comments.py`,
  the `kit-peers` check and its `core-kit-peers` step, the UI adoption verdict and
  `--require-ui-adopted` in `core-status.py`, the repo checks RC005, RC009, RC014, RC015, RC016, RC018,
  RC019, RC020 and RC021 (their rules went with the standards), and the express hold in `renovate.json`.
- `lint/script_lint.py` keeps the exception and counting helpers it used to import from `ui_lint.py`.
  The overlay sync no longer copies `tokens/`, `kit/src` or the kit scripts; it copies `standards/` and
  `lint/`. `hermes/skills/core-practices/SKILL.md` is regenerated from the smaller registry.
- Docs: `README.md`, `CONSUMING.md`, `CONTRIBUTING.md`, `lint/README.md`, `templates/overlay/README.md`,
  `opscenter/DESIGN.md`, `opscenter/kit/README.md`, `opscenter/tokens/README.md` and the retained
  standards describe the narrowed scope and point at the doc names in the owner's standards repo, never a core path.
  `checks/check-links.py` skips `CHANGELOG.md`, whose older entries link docs that moved.

No issue: narrowing the core to Hermes and ops center per owner decision.

## 2026-11-10 (v1.200.0, tokens: the build fails a status ink pair that deuteranopia pulls under 5)

Token build change, no consumer effect: the shipped colours do not change.

- `tokens/build.py` simulates deuteranopia (Machado 2009, severity 1) on the five status inks (success, warning, urgent, danger, info) in both modes and fails the build, `--check` included, when any pair is under 5 CIEDE2000 apart. Today's closest pairs are warning to urgent (6.9 dark, 5.2 light) and urgent to danger (10.1 dark, 5.7 light).
- The two descriptions of the urgent ink in `tokens/tokens.json` now state the measured dark numbers (6.9 and 10.1, they said 7.5 and 9) and the new floor; `tokens/tokens.css` regenerates with them.
- Tests: `tests/test_token_status_separation.py` (the published CIEDE2000 reference pair, all 20 pairs pass, the documented light distances, a pair under the floor is reported).

No issue: approved intake item cmarko89/build-standards-core-intake#56 item 7, decided by the owner on 2026-11-10.

## 2026-11-10 (v1.199.0, fix: a merge-pending test stops failing when the shipped window passes its fixed date)

Test fix, no consumer effect.

- `platform_reviews_merge_pending_test.py` built its fixture with fixed 2026-10-27 stamps while the reviews lane only lists a merged item for `shipped_days` (14), so from 2026-11-10 10:00Z two of its tests failed and `ci` went red on every pull request. The fixture now stamps relative to the current time (`_ago`), so it stays inside the window on any date.

No issue: ci red on every pull request since the 14 day shipped window passed the test's fixed dates.

## 2026-11-09 (v1.198.0, report wording: which pull-request rule applies before approval and which after)

Wording only. The nightly rewrites the candidates note in an open report issue on its next run.

- `hermes/skills/core-consumer-report/SKILL.md`: "never open a pull request on the core" now says it is the rule before approval, and that after the owner approves an item the account that owns it opens the core pull request and links the issue.
- `hermes/report.py`: the `nightly:candidates` note says the owning account opens the core pull request only after the owner approves the item, and never before. The module docstring says the same.
- Test: `tests/test_nightly_report.py` pins the new sentence in the rendered note.

## 2026-11-09 (v1.197.0, ci-cd-release: standby-slot deploy, polling post-swap smoke, slot reaper)

Opt in for a consumer that deploys to a platform with deployment slots; takes effect by moving its pinned core release.

- `standards/ci-cd-release.md` section 6 gains three rules after 6.1: 6.2, a deploy goes through a standby slot, is health-gated there and swaps, the previous release staying in the standby slot and the slot never opening the database before the swap; 6.3, the post-swap smoke polls and retries a 500 (and any other non-answer) with no list of retryable statuses, only the end of the window failing the run (it extends 6.1, which already requires the bounded window); 6.4, a scheduled reaper outside the deploy workflow reclaims old slots from the platform's own list and timestamps, never from a record the deploy wrote.
- Evidence: a one-shot smoke check marked healthy deploys as failed while the platform answered 500 during a restart, and polling removed the false failures; slots that were never reclaimed stayed running until the reaper was added.
- `standards/rules.json` registers `ci-cd-release.6.2` (review), `6.3` and `6.4` (test); the generated `core-practices` skill is rebuilt.
- Tests: `tests/test_rules_deploy_slots.py` (4) pins the registered rules, the retained 6.1, the no-list wording of 6.3 and the reaper's independence.

## 2026-11-09 (v1.196.0, data-safety-sqlite: WAL on local disk with continuous replication, conditional)

Opt in for a web consumer. The new allowance is settling: it is conditional on a passing restore test, which the app it came from has built but not yet run.

- `standards/data-safety-sqlite.md` rule 2.4 is reworded. It said WAL is never allowed on cloud hosts. It now says WAL is never allowed on a network file share, and is allowed on a cloud host only on the host's local disk with continuous replication and a passing restore test of the replica. Until those hold, the cloud default stays `journal_mode=DELETE` with `synchronous=FULL`. The "what not to do" list is updated to match.
- New section 8, "Local-disk WAL with continuous replication (conditional)": the live file, `-wal` and `-shm` on local disk; a snapshot chain plus shipped WAL frames replicated to blob storage without touching the live file; sealed blobs to fence out an old writer; a restore test that passes before the switch and reruns on a schedule. Evidence: a network file share was about 57 times slower than local disk for small synced writes (200 writes of 4 KB: 4.54 s against 0.08 s).
- `standards/rules.json`: `data-safety-sqlite.2.4` reworded, `data-safety-sqlite.8.1` to `8.4` added (the last is a review rule); the generated `core-practices` skill is rebuilt.
- Tests: `tests/test_rules_sqlite_wal.py` (4) pins the reworded rule, the retained share ban, the new rules, the settling status and the updated list.

## 2026-11-09 (v1.195.0, slow upstream queries: cache, single flight, admission limits; tests independent of the time of day)

Opt in for a web consumer; takes effect by moving its pinned core release and registering the rules.

- `standards/web-api-runtime.md` section 10, "Slow upstream queries", five rules: cache a query result and serve it stale while it refreshes, single flight per query, bounded running and waiting counts with 429 beyond them, back off when the upstream throttles, and a one-shot worker per query that exits when answered. It cross-references `createSwrReader` (`standards/web-shell-packages.md` section 5.11), the same stale-while-refresh pattern for a status reading, and `standards/web-process-health.md` for the worker. A checklist line is added to section 8.
- `standards/web-build.md` section 9.1: tests do not depend on the time of day; day buckets in a test are anchored to the UTC day of an injected instant. Evidence: a test anchored to the current time failed every evening until it was anchored to the UTC day.
- `standards/rules.json` registers `web-api-runtime.10.1` to `10.5` and `web-build.9.1` (check kind `test`, scope `web`); the generated `core-practices` skill is rebuilt.
- Tests: `tests/test_rules_slow_upstream.py` (5) pins the registered rules, the absence of unregistered ones, the prevents and acceptance lines, the cross-references and the evidence.

## 2026-11-09 (v1.194.0, renovate: the Playwright image and @playwright/test move together)

Repository change, no consumer effect.

- `renovate.json` groups `@playwright/test` (`kit/package.json`) and the `mcr.microsoft.com/playwright` container image (`.github/workflows/visual.yml`) under one `playwright` update, so one pull request moves both and the visual gate never runs a library that differs from its browser image (Playwright refuses to start on a mismatch).

## 2026-11-09 (v1.193.0, web-process-health: a new standard for a responsive web process)

Opt in for a web consumer; takes effect by moving its pinned core release and registering the four rules.

- New `standards/web-process-health.md` with four rules: a long read runs in a one-shot worker, an event-loop watchdog ends a frozen process after about 90 s, every background timer is created through one job registry (a CI check rejects any other), and startup is staggered with a lock takeover that never waits on a full check. Each rule names what it prevents, its evidence and its acceptance line.
- Evidence from the app the rules came from: takeover after a restart waited 729,682 ms on a full check before the check moved off the main thread and was deferred, then 633 ms; a frozen process stayed up for 10 minutes until the watchdog was added.
- The jobs-in-one-process rule stays in `standards/web-shell-server.md` section 5 and the `jobs` package in `standards/web-shell-packages.md` section 5.4; the new doc cross-references them and does not repeat them.
- `standards/rules.json` registers `web-process-health.1.1` to `1.4` (check kind `test`, scope `web`); the README standards table has one new row; the generated `core-practices` skill is rebuilt.
- Tests: `tests/test_rules_web_process_health.py` (5) pins the four registered rules, the absence of an unregistered fifth, the prevents, evidence and acceptance lines of each rule, the measured evidence and cross-references, and the README row.

## 2026-11-09 (v1.192.0, kit: Segmented glides its selected pill)

Kit change, a consumer takes it by moving its pinned release.

- `Segmented` draws its selected pill as one marker (`.seg-glider`, decorative) that slides to the pressed option, as `standards/web-ui.md` section 7 requires, instead of filling each option. The marker is placed without a transition the first time, so it never glides in from the corner, and reduced motion turns the slide off. Radio-group semantics, arrow keys and `aria-pressed` are unchanged.
- Test: `kit/tests/segmented-glide.test.tsx`.

## 2026-11-09 (v1.191.0, kit: 24 px feed strip pager dots, global selection and scrollbar base styles)

Kit change, a consumer takes it by moving its pinned release. Visual baselines are refreshed by CI.

- The feed strip pager dots (`.presenter-dot`) are 24 by 24 CSS pixel targets (WCAG 2.2 2.5.8) that still draw the 6 px dot, 16 px wide when active. The gallery axe run no longer turns `target-size` off.
- `kit.css` ships the global base styles `standards/web-ui.md` asks for: `::selection` takes the accent wash with `--text-primary`, and scrollbars are thin with a `--border-default` thumb on a transparent track (`scrollbar-width`, `scrollbar-color` and the WebKit pseudo elements). An app's unlayered rule still wins.
- Intake item 3 (the `.is-selected[class]` accent shadow) needs no change: `tokens/hub-layer.css` already uses the neutral recipe (`--surface-3`, `inset 0 0 0 1px var(--border-strong)`, sheen, `--shadow-xs`).

## 2026-11-09 (v1.190.0, architecture-article: a system change merges with its article updated)

Opt in, extends the v1.189.0 subcommand; a consumer takes it by moving its pinned core release.

- `core-ci.py architecture-article` accepts `--base SHA --head SHA`. For each system the range touches, it fetches the manifests of that system folder at both commits and calls the documentation repository's own `coupling_findings` (fetched with the shape script): the article's technology table against the manifests at HEAD, and, when the system's structure changed, its `stack_verified` against the range's first commit. Without a range the gate checks existence and shape only, as before.
- A shape script without `coupling_findings` is a setup error, so a gate that cannot see the coupling rules never passes silently. The coupling rules stay with the documentation repository, never here.
- Tests: 5 added in `tests/test_architecture_article.py` over real git history in a scratch repository (both sides and the first commit date reach the rules, only the touched system is checked, a finding fails the gate, a change outside every system checks none, no range checks shape only, a missing coupling function is a setup error).

## 2026-11-09 (v1.189.0, architecture-article: every system in the checkout merges with its article)

Opt in, a pull-request gate for monorepos: a new `core-ci.py` subcommand.

- `core-ci.py architecture-article --kind apps|stacks --repo OWNER/DOCS_REPO [--ref main] [--root DIR]` derives the system folders present in the checkout (the app folders under `apps/`, or the top-level stack folders that are not support code), fetches each system's architecture article from the documentation repository through its GitHub contents API (`GH_TOKEN` or `GITHUB_TOKEN`; a short-lived app token scoped to read-only contents of that one repository is enough), and fails the pull request on a missing article or one failing the shape check.
- The article rules stay with the documentation repository, never here: the shape script the standard ships is fetched at run time and applied to each fetched article, and the support-folder set is read from the same module, so an article definition keeps exactly one implementation.
- Tests: 10 in `tests/test_architecture_article.py` (derivation for both kinds, a checkout with no app folder, support and dot folders skipped, missing and malformed articles, the setup error when the shape script is absent, usage and token errors, two full command passes), the docs repository an injected fetch over a fixture shape module, no network.

## 2026-11-08 (v1.188.0, the nightly moves a core clone left on a clean, pushed branch back to main)

Template change, takes effect in a consumer on its next nightly pull.

- `hermes/nightly.py`: the pull step is a fast-forward of main, so a core clone left on a feature branch (as `feat/kit-context-panel` was on 2026-10-28) failed every night with "Not possible to fast-forward". When the clone is on a branch other than main, the tree is clean (untracked files aside) and the branch has nothing its upstream lacks, the nightly now checks out main with one log line and pulls. With local edits, an unpushed commit, no upstream or a detached HEAD it changes nothing and fails with the recovery command `git -C <clone> checkout main`. `--check` reports what it would do and changes nothing.
- `tests/test_nightly_branch.py` covers the move, untracked files, a dirty tree, an unpushed commit, no upstream, a detached HEAD, check mode and a clone already on main. `CONSUMING.md` section 6 describes it.

Refs #118

## 2026-11-08 (v1.187.0, lint-sweep label renamed to source:lint-sweep)

Consumer effect: `lint-sweep.yml` is a core-managed template, so a consumer picks the change up on its next core sync (no manual step).

- `templates/overlay/.github/workflows/lint-sweep.yml` creates the label `source:lint-sweep` (the `family:value` convention), applies it to the sweep issue it opens, and adds it to an existing sweep issue it updates.
- The lookup for the open sweep issue accepts either `source:lint-sweep` or the former `lint-sweep`, so an issue opened before the rename is still found, updated and closed on the first green sweep. A central rename of existing labels runs separately.
- `standards/ci-cd-release.md` (2.1), `standards/rules.json`, the overlay README and the `core-practices` skill name the new label. A test pins the template.

Refs #119

## 2026-11-08 (v1.186.0, kit a11y tests split so no single test nears the timeout)

Repository change, no consumer effect.

- The kit axe suite was one 60 second test per theme running eight axe passes in sequence. Each pass walks the whole gallery document (about 4800 nodes) and takes 2 to 5 seconds, so a single test ran 36 to 60 seconds and CI load pushed it past its limit (60.6s against 60s on the v1.182.0 run). It is now one test per overlay in `kit/tests/a11y-scenarios.tsx`, with the light and dark themes in `a11y.light.test.tsx` and `a11y.dark.test.tsx` so vitest runs them in parallel workers. `standards/rules.json` (web-ui.24) and `standards/web-ui.md` name the two files.
- Measured locally: before, 53s to 108s for the file with a single test of 36s or more per theme; after, 40s to 43s for both files with the slowest single test at about 6s against the 20s default timeout. Same 16 axe passes, same rules, no timeout raised.

Refs #232

## 2026-11-08 (v1.185.0, renovate holds the express major bump)

Repository change, no consumer effect.

- `renovate.json` disables major `express` updates. Express 5 has no `layer.regexp`, so the route naming in `shell-packages/app-server/index.js` (it rebuilds mount templates from Express 4 layer regexps) names every mount "-" and six `routes.test.js` cases fail (Renovate PR #231, closed).
- Remove the rule once route naming supports the Express 5 router.

Refs #231

## 2026-11-08 (v1.184.0, core commitlint holds the consumer commitlint rules, changelog conflict markers removed)

Template change, takes effect in a consumer on its next sync.

- `core-ci.py commitlint` now enforces what a consumer's `commitlint.config.mjs` (config-conventional with subject case and body line length off) enforces: a header of at most 100 characters, no full stop at the end of the subject, a lower case type and scope, a blank line between header and body, besides the Conventional Commit shape it already checked. A consumer can drop its separate commitlint step.
- `tests/test_core_ci.py` covers the long header, the full stop and the upper case scope.
- `CHANGELOG.md`: stray merge conflict marker lines from an earlier bad merge are removed (the text between them was all kept). `checks/check-changelog-versions.py` now fails on a conflict marker line, with tests (the conflict marker half of #232).

Closes #229

## 2026-11-08 (v1.183.0, core-ci no longer runs on a push to the default branch)

Template change, takes effect in a consumer on its next sync. Standard text amended to match.

- `templates/overlay/.github/workflows/core-ci.yml` drops its `push: branches: [main]` trigger. That run only did the secret scan, on a tree the pull request run had already scanned (a change reaches the default branch only through a pull request, and the merge gate requires an up to date head), and it cost one runner job per merge to main.
- `ci-cd-release.md` (why one job), `secrets-and-credentials.md` section 6 and the acceptance text of the secret-scan rule in `rules.json` no longer name a push to the default branch.

No issue: a consumer's runner-queue reduction follow-up.

## 2026-11-08 (v1.182.0, the app client moves to MSAL Browser v5)

Dependency major, `@azure/msal-browser` 3 to 5, with the code changes it needs. Renovate branch renovate/major-azure-ad-microsoft-authentication-library-for-js-monorepo (#163).

- `shell-packages/app-client/src/auth.ts`: `navigateToLoginRequestUrl` and `storeAuthStateInCookie` are removed from the MSAL configuration (v5 no longer has either; v5 never navigates back to the login request URL, which is what `false` meant here, and cookie auth state is gone). The account-change callback listens for `LOGOUT_SUCCESS`, `LOGIN_SUCCESS` and `ACTIVE_ACCOUNT_CHANGED`, since v5 removed `ACCOUNT_ADDED` and `ACCOUNT_REMOVED`; the storage and focus listeners still re-check the account as the cross-tab fallback.
- `shell-packages/app-client/src/oidc.ts`: the OIDC adapter emits `LOGOUT_SUCCESS` where it emitted `ACCOUNT_REMOVED`.
- The id-token expiry safeguards are unchanged: `acquireTokenSilent` does not check id-token expiry, so the explicit expiry check stays.
- Tests: `tests/app-client/auth.test.ts` passes the now-required correlation id to `InteractionRequiredAuthError`, `BrowserAuthError` and `ServerError`.

No issue: Renovate major update, supersedes the failing automatic bump in #163.

## 2026-11-08 (v1.181.0, the repository's Renovate config turns the Dependency Dashboard off)

Record fix. `renovate.json` sets `dependencyDashboard: false`; no shipped standard changes.

- The Dependency Dashboard issue is disabled fleet-wide by operator decision 2026-11-08 (zero open issues); Renovate behavior is otherwise unchanged.

No issue: operator order 2026-11-08.

## 2026-11-07 (v1.180.0, the changelog and the tags agree, and a check holds them to it)

Record fixes, one new check and one recorded decision. No tag is edited.

- Three entries were headed with a number that another entry already held, so auto-release tagged the first and never tagged the second; the second entry's change shipped inside a later release. Each is folded into the release it shipped in, under that release's heading, with its body kept: "the manifest client folder may be spa" (headed v1.134.0, ships in v1.138.0), "script rule U6: the cause is Windows PowerShell 5.1" (headed v1.162.0, ships in v1.166.0) and "shell gaps from the console redesign against Olympus" (headed v1.168.0, ships in v1.169.0). The v1.117.0 heading was an exact repeat of itself and is now one entry.
- New `checks/check-changelog-versions.py`, run by `checks`: from v1.0.0 a version has at most one heading, a heading has a tag unless it is above every existing tag (the unreleased entry a pull request adds), and a tag has a heading. The 0.x headings predate tagging and are left alone. On main as it was it reports exactly the four defects above and none after this change; it fails closed in CI when no tags are visible.
- Decision recorded in `web-shell-packages.md` section 7: the core ships no module frame and no location store. A consumer builds its own frame on `kit-core` and keeps its own location store; the host code in the Olympus shell is wired to its five tool packages and was not lifted.
- Tests: 8 in `tests/test_changelog_versions.py`, including the v1.168.0 case.

No issue: requested by the core consolidation session (build-standards-core-intake#117).

## 2026-11-07 (v1.179.0, health reads: the stale-while-revalidate reader and the liveness route)

Opt in, SH-11 from the Olympus shell source (K-source-refresh), the generic part. New package `shell-packages/health`. Documented in `web-shell-packages.md` section 5.11.

- `createSwrReader` (answer from the last reading, one refresh at a time, keep the last good reading through a failed refresh, report its age) and `healthRoute` (public per-subsystem liveness, 503 only when a critical one is down, no raw error text in production). The source's estate page reads Azure Resource Graph and probes the owner's own apps (a subscription id and product names in its code), its tools directory reads that estate, and its health route is bound to its own database and secret box; those are the owner's product code and are not lifted. The read pattern all three share is.
- Tests: 9 (the source's estate and tools tests exercise the owner's own probes, so these were written for the two primitives).

## 2026-11-07 (v1.178.0, Postgres with a directory token, the user directory and the user binding)

Opt in, `app-server`, from the Olympus shell source (the code the owner's main gained after the earlier snapshot, K-source-refresh). Documented in `web-shell-packages.md` section 5.10.

- `pgPoolConfig`, `pgEntraPassword`, `usesPgEntraAuth`, `pgUserForToken`, `entraPgClient`, `PG_ENTRA_SCOPE`; `createUserDirectory`; `createUserBinding`. The comments that named the source's own standard are reworded; no behaviour changed.
- The internal `appServiceToken` gains an optional `timeoutMs` argument (default 5000, the old value), which `pgEntraPassword` needs; existing callers are unchanged.
- Tests: the source's 31 (13 pool and token, 4 directory, 14 binding), with synthetic names. Two of the source's binding tests scan the consumer's own route files for the 503 and 409 call-site pattern; they stay with the consumer, since they read a tree the core does not have.

## 2026-11-07 (v1.177.0, route conformance: the proof for every route gated or stated)

Test time only, SH-12 from the Olympus shell source (K-source-refresh). New package `shell-packages/route-conformance`, the engine of the test `web-shell-server.md` section 1 rule 3 asks for. Documented in `web-shell-packages.md` section 5.9.

- `routeTable`, `checkRoutes`, `checkGates`, `checkAuthOrder`, `checkNoLiteralKeys`, `checkNoErrorDetail`, `DEFAULT_GATE`. The source was one test file hard coded to its own routes and files; here each check is a function over a folder or a source string and answers a list of problems, so a consumer writes its own allowlist and pinned files and calls them.
- Beyond the source: a reason that is empty fails, `minRoutes` catches a moved routes folder, the router name and the gate pattern are options, and a public path list replaces the fixed one. The source's classification of its own routes stays in its test.
- Tests: 12, each check driven on fixture sources written to a temp folder so every failure branch runs (the source's test ran only against its own tree, where nothing was failing).

## 2026-11-07 (v1.176.0, home pins: the server routes and the client stores)

Opt in, SH-13 from the Olympus shell source (K-source-refresh). Documented in `web-shell-packages.md` section 5.8 and the client table in section 4.

- `shell-packages/home-pins`: `homePinRoutes`, `validatePin`, `declaredRoutes`, `MAX_PINS`. The source route was bound to the shell's pool, permission module and manifest registry; here the database, the gate, the caller and the manifests are options.
- `app-client`: `createServerPinsStore` (the shape of the kit's `PinsStore`, over the pins routes) and `createRecents` (per account, in this browser). The source stores were module singletons bound to the shell's API client and account module; here each is a factory over a request function, a key prefix and an account reader, and `createServerPinsStore` gains `reset` and drops the answer of a read started before it.
- The header button and the Home block stay the kit's (`PinButton`, `HomeBlocks`); the source's own copies are the consumer's to retire.
- Tests: 8 for the routes (the source's, adapted, plus the limit option and a missing email) and 11 for the client stores. `test:server` runs `tests/*/*.test.js`.

## 2026-11-07 (v1.175.0, the external tools store and routes)

Opt in, new package `shell-packages/external-tools` from the Olympus shell source (SH-10, K-source-refresh). Documented in `web-shell-packages.md` section 5.7.

- `validateTool`, `toTool`, `publicTool`, `auditShape`, `visibleTools`, `externalToolRoutes`, `Invalid`, `HUES`, `MAX_TOOLS`, `ID_RE`. The source was CommonJS bound to the shell's pool, audit, RBAC registry and group resolver; here the registry (`permissions`), the gate (`manage`), the group lookup (`callerGroups`) and the permission read (`callerHasPermission`) are options. `HUES` is a local copy of the `console-modules` list (a test holds them equal) so the package copies on its own.
- The launcher client, the Console admin page and the permission id stay in the consumer.
- Tests: 60 (the source's 16 route tests and its 41 field cases, adapted, plus 4 for the pure parts and the hue list); the source's registry, seed and migration tests stay with the consumer. `test:server` now runs `tests/*/*.test.js`, so a new test folder needs no `package.json` edit.

## 2026-11-07 (v1.174.0, the announcements store and routes)

Opt in, new package `shell-packages/announcements` from the Olympus shell source (SH-9, K-source-refresh). Documented in `web-shell-packages.md` section 5.6.

- `validate`, `cleanText`, `cleanHref`, `toApi`, `stateOf`, `STATE_SQL`; `createAnnouncements({ db })` with the cached `listActive` and `invalidate`; `announcementRoutes(router, { db, audit, store, manage, caller })` for the audited admin routes. The source was CommonJS bound to the shell's pool, audit and permission modules; here each is an option, and `manage` is the consumer's gate (the source's permission id stays the consumer's). The audit option takes the `transaction` of `shell-packages/audit` or any object with the same shape.
- The feed route that reads the announcements and the client panel stay in the consumer (the feed also folds in the consumer's own health items).
- Tests: 14, adapted from the source's announcement tests (its feed tests stay with the consumer): validation, the states, every route gated, audited writes, the 503 rollback on every write, the retried create and the 409, check violations, the cache.
- New package only, nothing existing changes. Typings added.

No issue: requested by the core consolidation session (build-standards-core-intake#117).

## 2026-11-07 (v1.173.0, rbac names the removal ceiling)

Opt in, `rbac`. New exports `removalBeyond` and `removalCeilingMessage` (SH-3, K-source-refresh): deleting a role, an assignment or an override takes away the permissions it confers, so the caller must hold every one of them, and only a genuine wildcard holder removes the wildcard. It answers what `permissionsBeyond` answers (stale ids and unreadable text fail closed) with a message that says removal. Documented in `web-shell-packages.md` section 3; the rule itself is `rbac.md` section 3.

- The source applies the ceiling in its admin routes and resolves a sign-in claim role to the system role row (its F4); both are the consumer's route code and stay there. Only the pure rule is lifted.
- Tests: 4 in `kit/tests/shell-rbac.test.ts` (inside and above the caller's access, the wildcard, stale ids and unreadable text, parity with the grant ceiling).

## 2026-11-07 (v1.172.0, the jobs package and the job leader)

Opt in, two new pieces from the Olympus shell source: `shell-packages/jobs` (`createScheduler`, `jobRoutes`, the cron and Automation Account schedule helpers) and `createJobLeader` plus `jobLockKey` in `app-server`. Documented in `web-shell-packages.md` section 5.4.

- `createScheduler`: daily jobs in Eastern time with a live on/off switch in the tool's own `scheduled_jobs` table, a run claimed with one `UPDATE` so instances never double run, a three hour catch-up window, `GET /jobs` and an audited `PUT /jobs/:id`. The environment variable that stops a runner is the `offEnv` option (default `JOBS`; the source hard coded its own name).
- `createJobLeader`: one process runs the background jobs at a time through a Postgres session advisory lock. The key prefix is the `lockPrefix` option (default `jobs`; the source hard coded its own prefix, so a consumer that already runs a leader passes that prefix to keep its lock key).
- Both are new exports with no effect on an existing consumer. Typings added.
- Tests: 17 for the jobs package (the source's 16, plus the `offEnv` one) and 10 for the leader (the source's 9, plus the prefix one), added to `test:server`.

No issue: requested by the core consolidation session (build-standards-core-intake#117, SH-15).

## 2026-11-07 (v1.171.0, the documentation drift feed, a provider slot)

Opt in: `OPSCENTER_DOCS_DRIFT_PROVIDER` (`path/to/file.py:ClassName`). Without it there is no route and nothing is imported (a null slot hides the tab).

- `server/modules/docs_drift.py`: the core owns the summary shape (counts by status and basis, the 40 pages most behind, the pages with no verdict, per app README and changelog facts, the write preview filtered and trimmed), the status vocabulary (closed sets, an unknown value is kept), the cache (900 s), the one background refresh a GET starts (a GET never waits on the source) and the three routes.
- The consumer owns where the report comes from: `docs_drift_source(now)`, optional `docs_drift_latest_run()` (the same run id means no second fetch) and `docs_drift_dispatch()` (absent: Run now answers 501; a refusal answers 409 with its reason). A failed fetch keeps the last good data and names the error.
- `authorize(headers, action, key)` gates all three routes (`docs-drift.read`, `docs-drift.run`) and refuses everything until a provider supplies it.

## 2026-11-07 (v1.170.0, the sprint trend and the closed sprint view)

- `tracker/sprint_trend.py` (new, pure): the trend rows (the last six closed sprints oldest first, then the active one: items, done today, points, points done, carried into a later sprint), the recent closed sprint list (one per id, newest first, at most 12) and the id allow list for the per sprint view (400 for a non number, 404 for an id that is not a recent closed sprint). A sprint the source cannot read fails the trend instead of reading as empty.
- `tracker/work.py`: `closed_sprints`, `sprint_trend` and `sprint(sprint_id)` read the Sprint field through the driver as the sprint view already does. The optional source `OPSCENTER_TRACKER_SPRINT_PROVIDER` (`tracker_closed_sprints(limit)`, `tracker_sprint_items(sprint_id)`) replaces that read for a tracker without such a field.
- Routes: `GET /api/jira/sprints`, `GET /api/jira/sprint-trend`, `GET /api/jira/sprint?id=`. The first two are new; the third answers the active sprint exactly as before when `id` is absent.
- "Done" is what the tracker shows today: there is no committed at start snapshot (a source can give one as `committed`).

## 2026-11-07 (v1.169.0, the audit chain and the sealed settings, with tests)

Opt in, two new packages from the Olympus shell source (SH-4 and SH-5, K-source-refresh). Documented in `web-shell-packages.md` section 5.5.

- `shell-packages/audit`: `createAudit` (write, transaction, list, listAll, count, stats, `verify`) over a Postgres `audit_log` with the HMAC hash chain, plus `stableStringify`, `canonicalizeEntry`, `csvCell` and `clientPublicIp`. The source was a CommonJS module bound to the shell's pool; here the database, the environment, the HMAC variable name (`hmacEnv`) and the address reader are options, and the chain queue is per `createAudit`. The audit log schema is in the file header.
- `shell-packages/settings`: `createSecretbox` (AES-256-GCM, HKDF) and `createAppSettings`. `info`, which the source fixed to its own label, is now a required option: a consumer that already stores sealed values passes its old label to keep reading them.
- One behaviour change from the source, in `open`: a sealed value with more than four segments now opens to `null` (the source ignored the extra segments). `seal` only ever writes four.
- The source had no test for the secret box or the settings and only a smoke test for `verify`. Written here: 18 for the audit chain (intact, edited, removed, reordered, deleted head, key mode, wrong key, concurrent writes, non-fatal write, both transaction outcomes, the address reader, `csvCell`) and 8 for the settings, all in `test:server`, on in-memory fakes of the tables, not a real Postgres.
- New exports only, nothing existing changes. Typings added.

No issue: requested by the core consolidation session (build-standards-core-intake#117).

Also in this release: shell gaps from the console redesign against Olympus. This entry was first headed v1.168.0 by mistake (v1.168.0 is the dark launches release, tagged earlier); the change ships in v1.169.0.

Three default compatible kit changes from the redesign's measurements (the screenshots and `measurements.json` in the private handoff repo). Nothing changes for a consumer that does not use them, except the floors, which only act where the control was too small.

- Card surface: `.card` reads `--card-bg` (default `--surface-1`, so unchanged). `data-card-surface="raised"` on any ancestor, or `--card-bg: var(--surface-2)`, puts cards one step up in the light theme (the soft blue-white `#f3f6fb` instead of white). In the dark theme the Olympus card already equals `--surface-1`.
- The sidebar pin control is a target of at least 24px whatever its icon size (`.rail-pin` floor in `kit.css`, so it holds without the hub layer's padding).
- The header search trigger keeps its own width: `.search-btn` does not shrink and `.header-center` will not go below its content, so a long title ellipsizes first.
- Checked and not changed: the tool launcher already respects `prefers-reduced-motion` (nothing moves on its own), pauses on hover, focus and interaction, has a stop button, and `autoAdvanceMs: 0` turns it off. Olympus's copy of the launcher is byte identical to core's, so there is no difference to match.

## 2026-11-07 (v1.168.0, dark launches: a launch can name its own job)

- Registry key `job` (optional) on a dark launch. When several launches share one workflow, the dry run passes on that launch's job only, so an unrelated failing job in the same workflow no longer blocks Enable, and a skipped or missing job is never a pass. A malformed job name fails the whole registry closed (503), like any other bad entry. A launch without `job` behaves exactly as before and reads no job data.
- The dry run in the card names the job it judged on. The live automation tab itself (an enabled launch leaves the Action Center and lives on its own tab, acting first) needs no new data: the cards already carry it.

## 2026-11-07 (v1.167.0, the documentation audit gains rules R13, R15 and R16)

Opt in, each off until configured: with none of them set the audit writes the same store as before (no extra internal thing appears).

- R13 (retired but still marked Live): a page whose banner, status row or title says retired while a status badge or Status line still says Live, plus the home of every registry thing with `status: retired`. Runs when `dup_roots` is set or the registry has a retired thing. A truncated or malformed search fails closed.
- R15 (retired or merged page outside the Archive): runs only when the registry sets `archive_page`; walks the real parent chain (the search lags a move), skips children that move with their parent.
- R16 (backup mirror behind live code): config `mirror` (`repo`, `repo_slug`, `map` of `{repo_prefix, live_dir}`, `grace_hours` 30, `sync_pr_hours` 24). A file is drift only once unchanged for the grace window and its git blob sha differs from the mirror's main; a sync pull request open too long is named; an unreadable mirror is one line, never a pass.
- The three surface on the Knowledge page only (low severity, pseudo things `_retired_live`, `_archive`, `_backup`), never on the Action Center. The consumer-only moved-page rule (R14) stays out.

## 2026-11-07 (v1.166.0, the owner apply guard fails closed and covers open PRs)

`opscenter/server/modules/owner_roots.py`.

- Behaviour change: `owner_roots.py guard <name> <tier>` fails closed. A corrupt or unreadable status file refuses (exit 3, the cause printed), and so does a missing one unless `--allow-missing-status` is given. An install that runs the guard but never recorded a hold, and so has no status file, must add that flag or plan once first.
- `guard ... --allow-pr N` (repeatable) skips a PR meant to lose its objects. Bad guard arguments exit 2.
- An address matches with or without an index suffix on either side: a hold of `x.a` covers a delete of `x.a["k"]` and a hold of `x.a["k"]` covers a delete of `x.a`. Two different instances never match. This applies to the ahead of main mark and the guard.
- Opt in provider hooks, null by default: `open_pr_addresses(root)` (the guard and the Apply refusal also refuse a delete of an address an open PR declares, and refuse when that read fails), `detect_ahead(root)` (a root with no hold record whose main plan destroys what an open PR holds gets a detected hold), `is_protection(id)` (a lock the plan itself deletes is left out of the deletes handed to the lift), `retry_kinds()` (the apply is retried after a lift when the failure is one of the provider's own error kinds, not only when the output says retry), and a third `before_apply` parameter, a private directory to record the lift in before the first lift. An exception from `before_apply` that carries a `state` attribute reaches `after_apply`, so a partial lift is restored.
- Behaviour change: the lift lag retry needs a non empty state from `before_apply` (it used to be any state that is not None), so nothing lifted means no retry.
- Terminal apply logging: `owner_roots.py --log-start --root <name>:<tier> --sha <sha> [--by <account>]` and `--log-done ... [--result <text>]` append `owner_apply_started` and `owner_apply_done` in the module's own record shape. `--by` defaults to the provider's expected identity.

Also in this release: script rule U6: the cause is Windows PowerShell 5.1. This entry was first headed v1.162.0 by mistake (v1.162.0 is the processing indicator release, tagged earlier); the change ships in v1.166.0.

`scripting-powershell.md`: the `ConvertFrom-Json` array rule now names the right cause, from the hub consumer's check against its scripts repo. Windows PowerShell 5.1 returns a JSON array from `ConvertFrom-Json` as a single object, so a pipeline wrapped in `@(...)` yields an array inside an array; assign the result, then enumerate `@($rows)`. It no longer reads as a variant of the PowerShell 7 `Invoke-RestMethod` note, which is a separate problem. The acceptance fixture (empty array, one object, several, counts 0, 1 and N) now runs on Windows PowerShell 5.1 specifically (`tests/fixtures/powershell-51/ConvertFromJsonShape.ps1`) and says so and skips on any other host, never passing in silence. Core CI has no 5.1 host, so it checks the fixture's shape and the skip; the 5.1 run is the consumer's.

## 2026-11-07 (v1.165.0, the run watches read a failed run once and pick the real error line)

`lanes/run_watches.py` (OC-8 drift watch, OC-9 main watch). Two changes to what runs today:
- Error lines: the first `Error:` line of the failed job's log is preferred (colour codes, timestamps and a box drawing prefix dropped), else the first `##[error]` annotation; the runner's `Process completed with exit code N.` line is never returned (a log with only that line gives no error line), and the word failed in ordinary output, `FATAL` and `Traceback` no longer match. The drift item now shows every error line of each failing job (up to 3), the main item the first.
- API budget: a failed run's jobs and logs are read once and cached by repo, run id and attempt (newest 20 kept), so a run that stays red costs one runs list per collect instead of a jobs and log read each time. A log that could not be read is not cached and is read again. The cache lives in the process by default; the optional `cache_file` config key keeps it between runs of the `items` CLI. Job logs are read with `--allow-escape-sequences` (a gh without that flag is asked again without it).
- `collect`, `main_item` and `drift_item` take an optional `cache`; the runs list asks for `attempt`. Tests port the scenarios of the reference main and drift watch tests onto `collect()`.

## 2026-11-07 (v1.164.0, the CI-only freeze exemption holds more, and the draft gate checks an apply)

Ops center lanes. `lanes/freeze_ci_only.py` (opt in, policy `freeze_ci_only`) now holds four kinds of pull request it used to exempt from a change freeze: a workflow on `pull_request_target` (it runs with the base branch's permissions and secrets), a reusable workflow whose file name starts with `_`, a workflow that names a deployment environment outside an allowlist (policy `own_pr_merge.freeze_ci_environments`, null: only `terraform-plan`; an environment block or an unreadable expression is held), and a workflow whose `on:` block is malformed (the reader has no YAML library, so it is now strict and fails closed). Changed behaviour: a consumer that relied on any of these being exempt sees them held during a freeze; set `freeze_ci_environments` to admit its own CI environments. Decisions cached under the old rules are made again. `lanes/pr_gate.py` gains a built-in `applied: <number>` kind: met only when that pull request is merged and a run of the apply workflow on the apply branch that started at or after the merge succeeded; a failed run after the merge is named. The workflow and branch come from policy `own_pr_merge.gate_apply_workflow` and `gate_apply_branch` (passed by the own-PR lane to a gate plug-in whose `evaluate` takes `config`) or from `OPSCENTER_GATE_APPLY_WORKFLOW` and `OPSCENTER_GATE_APPLY_BRANCH`; null by default, and the kind is then never met and says so.

## 2026-11-07 (v1.163.0, rbac matches a stored user row by directory object id)

Opt in, `rbac`. New exports `cleanOid`, `userRowMatches` and `pickUserRow` from the Olympus shell source (SH-3 family, K-source-refresh): a grant to a person binds to their directory object id, the email stays a label and is the match only for rows with no object id. A caller whose token has no object id matches only rows that have none (fail closed); `pickUserRow` prefers the row bound to the id whatever the row order. Documented in `web-shell-packages.md` section 3.

- New exports only, nothing existing changes; typings added.
- Tests: the source's 5 (`kit/tests/rbac/oid-binding.test.js`, example addresses in place of the source's), run in `test:server`.

## 2026-11-07 (v1.162.0, the processing indicator can stop reads)

Closes the gap against the hub's handoff tag (the busy bar spec): the indicator's Cancel request, the stop on leaving the page and the server run stop. A second opt in on top of `installBusyTracking`; with `cancel` off nothing changes.

- `installBusyTracking({ cancel: true, keepAcrossRoutes, runs })`: a counted read carries a signal of its own joined with the caller's. `cancelBusyReads()` stops every stoppable read with `Request cancelled`; `abortStaleReads(route)` stops reads that outlived their route after 1.5 s of grace (`The page was left before the request finished`); a hidden page stops them all. Writes are never stopped. `runs` tags the server's stoppable runs with an id header and tells the server on every stop (a beacon, then a keepalive POST).
- `BusyIndicator`: a chip with the elapsed seconds after 5 s and, while a stoppable read is in flight, a Cancel request button; the bar itself still takes no input. `route`, `cancelAfterMs`, `cancelLabel` and `onCancel` are props.
- `BusyState` gains `cancellable`; `CANCELLED_MESSAGE`, `LEFT_PAGE_MESSAGE` and `NAV_GRACE_MS` are exported.

## 2026-11-07 (v1.161.0, a consumer can validate the manifest keys it adds)

Opt in, `console-modules`. `validateManifest` and `validateRegistry` take a second argument: `keys` maps a key to a validator `(value, manifest)` that returns a problem string, a list, or nothing, and runs only when the manifest carries the key; `strictKeys: true` rejects a top-level key that is neither a core key nor registered. Closes the gap where a malformed consumer key (a jobs path) passed core validation because unknown keys are carried untouched.

- Default is unchanged: with no options both functions behave as before. Typings and `web-shell-manifest.md` section 2.1 updated.
- Tests: 3 in `kit/tests/console-modules/layout.test.js` (registered validator, strict keys, registry passes the options).

No issue: requested by the core consolidation session (build-standards-core-intake#117).

## 2026-11-07 (v1.160.0, the reports client reads the server's export and import answers)

Opt in, `kit-core/reports`. The client reads an export as a list of definitions or as `{ dashboards }`, and an import answer whose `errors` are `{ index, key, message }` objects (each definition is stored or refused on its own) as well as plain strings; `importProblemText` turns one into a line.

## 2026-11-07 (v1.159.0, the dashboard routes match the kit client)

- `POST /api/dashboards` and `POST /api/dashboards/<key>` take the definition as the body (the `{def}` wrapper still works). Export is a list. Import answers `{created, updated, errors: [{index, key, message}]}`: each definition is stored whole or refused with its reason, and one bad definition no longer stops the others.
- A panel `type`, when present, is validated on the server (stat, line, area, bar, hbar, donut, table).

## 2026-11-07 (v1.158.0, the reports client follows the server routes)

Aligns the `kit-core/reports` client with the routes the core server registers (the registry has only GET and POST). Opt in, same entry.

- `createDashboardsClient`: a save is `POST <base>/<key>` with `{ def }`, a create `POST <base>` with `{ def }`, a delete `POST <base>/<key>/delete`, a reset `POST <base>/<key>/reset`; `exportAll` unwraps `{ dashboards }`. No PUT and no DELETE.
- A panel names a `measure` (a number tile) or a `spec` (the report query for a chart or table); one is required, `validateDefinition` says so in the server's words. Panels also carry `timeField` and any other stat option the server passes through.
- "View rows" shows only for a panel whose result carries a `rowsSpec`, and `onRows` and `onFutureRows` hand the app that spec; a drill link can carry a `spec` instead of a `measure`.

## 2026-11-07 (v1.157.0, the optional modules at the server: routes, providers and the off state)

Opt in: `OPSCENTER_LOG_INTAKE` and `OPSCENTER_REPORTS`. With neither set nothing is imported, no route or background task is added and no file is created (a test runs a fresh interpreter and checks the module list).

- `server/optional.py` registers only the modules that are on; `routes.build()` calls it last.
- Log intake routes: the device post `POST /api/log-streams/<key>/ingest` (key through the provider's `verify_key`, null refuses every key; `Retry-After` kept), stream list, read, create, update, schema (dry run and confirm), delete, the sink checks and the marked test row. Two background tasks: the forwarder flush (only with a sink) and retention.
- Reports routes: dashboards list, save, delete, reset, export, import (a bad definition refuses the whole batch) and run, plus an ad hoc report query. Shipped dashboards seed by version from the provider; an edited copy is never overwritten.
- Providers (`OPSCENTER_LOG_INTAKE_PROVIDER`, `OPSCENTER_REPORTS_PROVIDER`, `path/to/file.py:ClassName`, every method optional). `authorize(headers, action, key)` gates every admin and dashboard route and has a null default that refuses everything, so a route is closed until a consumer says who may use it.
- Writes are POST (the registry has no PUT or DELETE). A panel may carry a `spec` instead of a `measure` (definitions validation).
- To confirm with the reference owner: a new stream keeps its sink data for 180 days by default (the reference code and its test say 180); its inventory text said 90. The report time zone defaults to UTC (`OPSCENTER_REPORTS_TZ`).

## 2026-11-07 (v1.156.0, dashboards: the editor, definitions import and export, the client)

The R2 half of the `kit-core/reports` entry. Opt in, same entry as the dashboards.

- `DashboardEditor`: a name, a description, the definition as JSON with its problems named before a save, add panel, a live preview, save, reset to the shipped copy and delete after a confirm.
- `validateDefinition`, `parseDefinitions`, `exportDefinitions`, `newPanel`, `blankDefinition`, `slugFor`: definitions are validated in the browser as the server does (a file with any problem is refused whole) and exported as one JSON file.
- `createDashboardsClient`: a small typed client for the module's routes.

## 2026-11-07 (v1.155.0, the optional reports module: the report engine, the source slot and dashboard runs)

Opt in: `server/modules/reports/{query,sources,dashboards}.py`, imported only when a consumer uses them or sets `OPSCENTER_REPORTS`; no import side effect, no file or database touched until a function that needs it runs.

- `query.py`: a report is a spec, never SQL. Fields are checked against the stream, values are bound parameters, and the SQL is assembled from fixed fragments, so a spec cannot reach another stream or run anything. Filters (17 operators), grouping, 8 metrics, time buckets (local day, Monday week, month), looked-up fields joined from the lookups cache, sort, limit and a truncation flag. The time zone is `OPSCENTER_REPORTS_TZ` (default UTC).
- `sources.py`: the source slot. A panel names a stream and a measure; a source (`get_stream`, `run`, optional `options`) turns that into columns and rows. `LocalSource` reads the log intake tables.
- `dashboards.py`: `check_dashboard` and `run_dashboard` with the range, dropdowns that narrow only panels whose stream has the field, stat panels with a comparison against the period before or a share, future-dated events kept off time panels and reported with the rows behind them, and one broken panel never taking the page down.

## 2026-11-07 (v1.154.0, the reports entry: dashboards with click to cross-filter and deep links)

A new optional entry, `kit-core/reports`, the client side of the reports module (R1, R4, and the dashboard half of R5). It reads the kit charts (recharts, an optional peer), so an app that shows no dashboard never loads it. Lifted from the hub tool features and made generic: a panel names a stream and a measure, never a store.

- `Dashboard`, `DashboardFilterBar`, `PanelView`: a dashboard that opens populated with one slim filter bar (dashboard, range, one choice per filter, removable chips) and no Run button; panels on a twelve column grid drawn with the kit charts and tiles; a failed panel says so in its own card; a click on a panel sets its filter, a second click clears it, and each chart offers the same choice to the keyboard.
- Deep links: `?d=<key>&range=<preset>&f.<filter>=<value>` read and written without losing other parameters, and a `drill` link that carries the rows behind a panel.
- `dashboardSheets`: a Summary tab and a tab per panel for `kit-core/export`.
- `BarChart` and `DonutChart` take `onSelect` (click a bar or slice); nothing changes without it.

## 2026-11-07 (v1.153.0, the optional reports module: directory and catalog lookups)

Opt in: `server/modules/reports/{directory,catalog,lookup_db}.py`, imported only when a consumer uses them or sets `OPSCENTER_REPORTS`; no import side effect (the database `OPSCENTER_REPORTS_DB` is created on first use).

- `directory.py`: account names to directory people at ingest, behind a `lookup(kind, value)` slot. One lookup per name, cached 30 days found, 1 day miss, 1 hour error; computer and service accounts and the posting device are "not a person"; two matches are not found, never guessed; an outage pauses lookups for 10 minutes and never fails the caller; at most 200 per run.
- `catalog.py`: ids (for example extensions) resolved once behind a `fetch(id)` slot, cached 30 days found and 7 days miss; an outage caches nothing and pauses for an hour; a publisher a person typed is never overwritten and never expires; at most 100 per run; the id pattern is configuration.

## 2026-11-07 (v1.152.0, the optional log intake module: receiver, streams, snapshots, buffer, sink checks)

Opt in: `server/modules/log_intake/`, imported only when a consumer sets `OPSCENTER_LOG_INTAKE`; no import side effect, no database until first use, no route or task registered by this change.

- Streams as data (E1 to E3): the pure rules (namespace for sink tables, field validation, a schema plan that never reuses a column, record cleaning with a capped Extra), the stream store (audited, destructive edits confirmed, a synced table never deleted, the table name typed to delete), and the receiver (`ingest.handle`: 404, 401, 413, 400, 503, 429, 202; the key check is a slot with a null default that refuses every key).
- The latest snapshot per device or every post for an events stream (E5), the local buffer and the forwarder to a sink slot (E2, E6), and the sink access test with a marked test row (E6): a missing right is reported with the role and scope that would grant it.
- Ported from the reference implementation; the table prefix and suffix, the sink and its reserved names, and the key check are configuration or slots. The reference's workspace retention default is 180 days in its code (its inventory said 90); the code value is used.
- Not in this change: the routes that register the module, the sink providers, the settings page (the kit's), directory and publisher lookups (R6).

## 2026-11-07 (v1.151.0, the export entry: formula safe CSV and a spreadsheet workbook)

A new optional entry, `kit-core/export`, with no dependency; an app that exports nothing never loads it. Lifted from the hub tool features (R5 and R9), made generic.

- `csvCell`, `toCsv`, `downloadCsv`: every cell quoted, a text cell starting with = + - @ tab or CR gets a leading apostrophe, real numbers stay numeric, UTF-8 byte order mark on download.
- `buildXlsx`, `downloadXlsx`: a workbook with a tab per table, bold frozen header, sized columns, numbers that stay numbers, text as inline strings (never formulas) and an optional Excel table. Written by a store-only zip (no compression library); pass `zip` to compress.
- Not lifted: pivot tables. A hand-written pivot part passes the Open XML check yet crashes the spreadsheet app on open, so none ships until a generated file has been opened in the app on Mac and Windows.

## 2026-11-07 (v1.150.0, one processing indicator, action buttons by purpose, chart theme test)

Lifts from the consumer inventory. All opt in: `installBusyTracking` is never called for you, and `data-act` only affects a button that carries it.

- `BusyIndicator`, `trackBusy`, `quietly`, `useBusy` and `installBusyTracking`: one slim bar that appears after 350 ms, says Loading or Saving, never blocks input, and holds 450 ms. `installBusyTracking()` is explicit and reversible. Cancelling a request stays with the app.
- `data-act` on a `Button` (create, link, transfer) colours page actions by purpose, with `scripts/check-action-buttons.mjs` to fail an untagged action button.
- `useChartTheme` already existed; it now has a test that the colours follow the tokens and the theme attribute.

## 2026-11-07 (v1.149.0, the optional reports module: the workbook export)

Opt in: `server/modules/reports/export_xlsx.py`, imported only when a consumer uses it or sets `OPSCENTER_REPORTS`; standard library only, no import side effect.

- One workbook: a Summary tab and one tab per panel, each a real table (a header, a matching ref, unique column names). Text is always an inline string and never a formula. Sheet and table names are made valid and unique. Deterministic output.
- Pre-built pivot tables stay off (`PREBUILT_PIVOTS = False`, with a test): hand-written pivot parts crash the spreadsheet application for Mac on open, so nothing beyond these parts ships until a generated file was opened on Mac and Windows without a repair prompt or a crash.
- Not verified here: the workbook was read back with a standard zip and XML reader, not opened in the desktop spreadsheet application. Open one generated file on Mac and Windows before relying on it (this is the hub's own rule for any new workbook part).

## 2026-11-07 (v1.148.0, the optional reports module: dates, definitions, grants, preview)

Opt in: all of it sits under `server/modules/reports/`, is imported only when a consumer sets `OPSCENTER_REPORTS`, and has no import side effect.

- `dateranges.py` (R4, R7): whole-day filters in a named zone with the end day counted in full across a clock change; rows dated more than a day ahead are separated from time panels and counted, never dropped.
- `definitions.py` (R2): definitions as data; shipped defaults seeded by version, an edited copy never overwritten, reset, export and import by key, bad definitions refused whole.
- `grants.py` (P1, P4): effective rights are the union of roles and user grants; separate global rights for reports and dashboards plus per-object rights; a grant is removed when its object is deleted and swept when it outlived it.
- `view_as.py` (P3): a read-only role preview with a pinned allowlist of read-only query POSTs.
- Built from the hub's text and tests; the API shapes are mine (the hub source is not in the core), flagged.

## 2026-11-07 (v1.147.0, the CSV formula guard, the first part of the optional reports module)

Opt in: the helper is used by a consumer's own export; the reports module itself stays off and unloaded until `OPSCENTER_REPORTS` is set.

- `opscenter/server/modules/reports/export_csv.py`: `guard`, `cell` and `to_csv`. A text value starting with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading apostrophe; numbers, booleans and None are written as they are; commas, quotes and line breaks are quoted; CRLF line ends. No import side effect.
- New rule web-api-runtime 9.2: every CSV or spreadsheet export goes through one formula guard.
- The reports folder joins the unit test discovery.

## 2026-11-07 (v1.146.0, KeepRedirect and the flat hub index tab)

Opt in: a consumer that does not import them sees nothing.

- `KeepRedirect` and `redirectTarget`: a redirect for a moved route that keeps the query string and hash (layout standard rule 9). Router free (`onRedirect`), same-site paths only, so a redirect built from data cannot leave the site.
- `HubHeader` with `tabs` takes `indexKey`: the index tab's route is `<base>` itself (not `<base>/<key>`) and it is the tab selected when the route has no item.

## 2026-11-06 (v1.145.0, build plan for the optional hub modules and the items not lifted)

Documentation only: `opscenter/plans/` holds the build plan for two optional core modules the owner decided to build (a log intake module and a reports module, never mandatory, absent when off) with the opt-in contract, a module layout, and per entry whether the hub's text and tests specify it or the source is still needed; and a note of the ops center and shell items the core did not lift, with what each needs. Nothing is built by this change.

## 2026-11-06 (v1.144.0, rules from the consumers' inventories: freeze lane, sign-offs, review threads, evidence, ticket comments, ahead of main, status files, watches)

Rule text for what the ops center lifts, so the standard states what the code does. Opt in: reported by core-status; each is a `test` rule a consumer proves with its own tests, and the ops center layout rules apply to an ops center app only.

- automation-safety 1.13 to 1.19: a change freeze holds what can deploy (a CI-only PR is not held); who applied a label is read from the newest timeline events; a green PR the lane never merged is re-run once, then reported once; a sign-off covers every rule hit, is bound to the head and never covers a destroy or a replace; a reply or resolve from a card fails closed and never tags an automated reviewer; approval evidence comes from system data, never a model; an automatic ticket comment runs only when its inputs changed.
- iac-governance 1.12: an owner apply never undoes what an open pull request applied from its branch.
- ops-center-layout 1.13 to 1.16: a status card shows unknown when its source is missing, stale or unreadable; a lapsed sign-in is never silent; a job that stays red is raised on the board; a change that takes minutes to reach its destination shows its in-flight rollout. Rule 1.5 now also says a running build is never red and a cancelled or superseded run never counts.
- Already in core and now stated: the sign-off fingerprint and the destroy and replace exclusion (`signoff_store`, `own_pr_merge`), the fail-closed review conversations (`review_threads`).

## 2026-11-06 (v1.143.0, sessions and cards: session on it, curation, inbound files, CI test runner, page renderer)

Sessions and cards from rpmm23's inventory (OC-11, OC-12, OC-13, OC-14, OC-15, OC-21, OC-23). Opt in: every module is called by a consumer or configured by environment; `eng_backlog.py` gains behaviour for every consumer of the debt page (below).

- OC-11 `server/modules/pr_sessions.py`: find a live session working a pull request (a running delegated task, a session dedicated by title, a session working the branch worktree); reading a PR is never working it. Title patterns, state database and repo clones are configuration.
- OC-12 `server/modules/tackle_session.py`: bind a launch from a card to the session whose first user message is its staged prompt, not the session a desktop plugin reports.
- OC-13 `server/modules/eng_curate.py`: the curation front door (`add`, `similar`) and the scheduled pass (`run`): auto-close, fold into the clear best match, hints, all logged and undoable. `eng_backlog.py` now reads the common status words ("DONE 10/24", "Superseded by TD-075", "In review"), links folded rows to their parent, and has the fold, ship, withdraw and undo acts; a status the old reader dropped into "Needs decision" may now land in a different bucket.
- OC-14 `people/inbound_files.py`: files a report sends (chat attachment, mail attachment, document share) become Action Center items. Written for the core's roster and feeds from the reference, with a test suite (the reference had none).
- OC-15 `tools/ci_tests.py`: one process per test file, a live-state skip list printed every run, listed proofs that must exist.
- OC-21 `engine/doc_render.py`: repo markdown to docs home HTML with ASCII and prose rules, a verified-against footer and a configurable internal-terms check. Written with tests (the reference had none).
- OC-23: compared, already in `engine/handled.py` (identical module and tests apart from wording); nothing lifted.

## 2026-11-06 (v1.142.0, hub tab working marker and inline pending note colour)

Two look details from the ops center adoption, both inside the hub pieces; the plain `Spinner` and every other badge are unchanged.

- The hub tab working marker is 9px with a 1.6px arc turning on 900ms (was 8px, 1.5px, 800ms). It is scoped to `.hub-head .tab-badge`, so no other spinner changes. The existing 5px gap between the marker and the count stays on its right.
- `PendingReason inline` follows the text colour of the line it sits in (it is a next step, not a warning); the block form keeps the warning colour.

## 2026-11-06 (v1.141.0, a public module needs no rbac)

Opt in. A manifest that declares `"public": true` may omit `rbac`, and its pages may list an empty `requires`.

- `validateManifest`, the JSON schema, the typings and `web-shell-manifest.md` 2.3: with `public: true` no `rbac` is needed and a page's `requires` may be empty (open to every caller); a declared `rbac` and any non-empty `requires` are still validated. `public` must be a boolean. Without `public: true` nothing changes: `rbac` and a non-empty `requires` stay required, with the same messages.
- `effectiveLayout` gives a public module `public: true` and `rbac: null` (typed non-null so a consumer with no public module compiles unchanged); a module that is not public gets no `public` key and its `rbac` object as before. `validateRegistry` refuses a `permissionSource` or a peer id that names a public module, since it has no permission read. Tests: 8 across the module, validator and schema suites; five fail on the old code. Not run: a shell rendering a public module.

## 2026-11-07 (v1.140.0, a test race fix)

Test only: `pool_view_test` no longer races the background refresh threads of the previous test, which wrote a stale answer into the cache after it was cleared and failed `test_a_failed_read_is_unknown_never_a_pass` now and then in CI.

## 2026-11-06 (v1.139.0, the Kong gateway option and the minimal console module)

Text only, `standards/web-shell-gateway.md`, from a consumer's shell move.

- New 4.1 documents a gateway that mints no token (Kong): routing by path prefix, who may reach an API, the bearer token validated by the API itself, what `scopeEnv` and the scope value are, and exactly what `gatewayGuard` does and does not enforce (it checks the gateway token only; under Kong mount it with `enforce: false` or leave it out).
- Section 1 records the shell-owned console module (launcher, Home and one `/me` aggregation answering `rbac.me`) as an allowed pattern for a consumer with no console API. It needs no code in the packages. A module with no `rbac` at all is not covered: the manifest still requires it.

## 2026-11-06 (v1.138.0, a consumer can refresh its own visual baselines)

`kit/scripts/visual-update.mjs` takes a project root. Default behaviour for the core kit is unchanged.

- New options: `--root` (the consumer's Playwright project), `--baselines`, `--build`, `--workflow` and `--artifact`, so a consumer refreshes its own baselines against the kit it syncs with the same pinned image, the same full-set replacement and the same CI-first rule. A typo or a missing value now stops with a usage error before any CI run or container starts. The Docker run for another root mounts the repository, works inside the root and keeps `node_modules` in a volume of its own. Documented in the README beside the kit's gate.
- `parseArgs` and `dockerArgs` are exported with typings; the Docker command for the kit itself is asserted identical to the old one. Tests: 9. Not run: a real CI or Docker baseline refresh on a consumer.

Also in this release: the manifest client folder may be spa. This entry was first headed v1.134.0 by mistake (v1.134.0 is the hub routing release, tagged earlier); the change ships in v1.138.0.

## 2026-11-06 (v1.137.0, the manifest client folder may be spa)

Additive. `console.module.json` `client` accepts `apps/<dir>/spa` as well as `apps/<dir>/client`.

- `validateManifest`, the JSON schema and `web-shell-manifest.md` take either folder name, for an app that already names its client folder `spa`. Nothing that validated before stops validating. The generator reads the field as plain data and needed no change. Tests: accepted for both names, rejected for another folder name and for a trailing path, in the TypeScript and the Python schema suites.

## 2026-11-06 (v1.136.0, an OIDC sign-in beside MSAL in the client package)

`shell-packages/app-client`: `createOidcAuth(manager, options)` and `createOidcClient(manager)`. Opt in; `createAuth` and the MSAL path are unchanged.

- The same `createAuth` (boot, return target in state, loop guard, config-error and silent-only answers, shell and module modes, bounce, bypass) over an OIDC manager the app builds (oidc-client-ts or anything with its few methods), for a fleet that signs in through an identity broker. No OIDC dependency in the package; refresh-token renewal only, never a hidden frame; the provider callback parameters are stripped after boot; an end-session fallback for a provider without one; other-tab sign-out and user changes are seen.
- `web-shell-auth.md` 2.1 documents it as the second sign-in shape and keeps the rule that no app in a brokered fleet wires straight to the upstream directory. Tests: 17 over a fake manager. Not run: a live provider and browser sign-in.

## 2026-11-06 (v1.135.0, owner roots ahead of main, the owner apply guard, the draft gate grammar)

Gating and owner roots from rpmm23's inventory (OC-4, OC-5, OC-6, OC-19). Opt in: the hold needs the consumer's PR apply flow to record it and provider hooks to read a PR; with none, nothing changes.

- OC-6, `owner_roots.py`: `set_pr_hold` records a root a PR applied from its branch; main's plan that would destroy it is marked "ahead of main, waiting on #N" and Apply is refused by the server and the worker; the hold clears when main contains the merge commit or the PR closes; an unreadable PR keeps it. Hooks `pr_state`, `contains`, `pr_url`, `owner_name`.
- OC-5, the owner apply guard: `guard_refusal` and `owner_roots.py guard <name> <tier>` (exit 3) refuse a saved plan that deletes an address an open PR applied, whether or not the card was marked.
- OC-19, `ahead_items`: an Action Center item for a PR left ahead of main for more than two days (`OWNER_ROOTS_AHEAD_CARD_S`).
- OC-8 and OC-9, `lanes/run_watches.py`: a main watch (the newest completed run of a deploy or apply workflow on main raises one item with the failed job, its first error line and the run link; a later success closes it; cancelled and skipped runs count neither way) and a drift watch (the newest N scheduled runs all failed: one item naming each failing job; manual and branch runs never count). A watch that cannot be read is an item, never clear.
- RL-1 and RL-2, `server/modules/status_source.py`: a missing, stale, unreadable or malformed status file reads as unknown, never in sync; a collector that loses its sign-in keeps its last reading marked stale and exits non-zero after the lapse limit (240 minutes).
- OC-4, `lanes/pr_gate.py`: the draft gate block grammar the own-PR lane's gate plug-in loads, with two built-in kinds and a consumer kinds file. Written from the inventory text and test names, not from reference code; the branch-apply flow and the detection of an unrecorded branch apply are not lifted.

## 2026-11-06 (v1.134.0, hub routing, run dialog and override defects)

Fixes from the consumer review of v1.125.0. Opt in pieces only; a look that worked before is unchanged.

- Hub routing: a section with no items no longer loops (it resolves to the Overview and gets no tab); `hubSectionProblems` reports a section or item key used twice and the first one wins; route segments are decoded when read and encoded when written; an item the section does not have selects the first tab.
- `RunDialog`: `RunInput.publishesWhen` and `RunSpec.publishes` decide what publishes ahead of the `dry_run` and `mode` name rule; inputs that arrive after the form opened take their defaults and keep what was typed; submit honours the same guards as the button; a refusal from the last attempt no longer locks Run (only the `refusal` prop does) and clears when an input changes; a branch name is checked for plausible characters; `onClose` is not called when the app closed the dialog first.
- `AreaCard` sends its link through the guarded link, so an unsafe `to` never reaches the app's link component; duplicate detail lines, section keys and item keys no longer collide as React keys. `OverrideBar` and `OverrideButton` send one write at a time from the click on.

## 2026-11-06 (v1.133.0, roles and gate rules from the hub review)

Text only, from the hub consumer's inventory. Standards: `rbac.md`, `ci-cd-release.md`, `scripting-powershell.md`.

- `rbac.md`: grants follow their report or dashboard (removed on delete, swept after seeding); the View-As preview allows a pinned list of read-only query POSTs only; the Roles page gives a tool with its own area its own heading and lists every tool.
- `ci-cd-release.md` 2.2: the local gate merges `origin/main` and runs every CI check, including the CI-only scripts, from one command.
- `scripting-powershell.md`: do not wrap `ConvertFrom-Json` output in `@(...)` in the same expression. Already in core and recorded as such: the additive union of grants, route contracts, changelog lines from PR bodies, and the kit action-button styling.

## 2026-11-06 (v1.132.0, the freeze lane: human bypass, CI-only exemption, GraphQL labeler, stale green)

Four own-PR lane additions from rpmm23's inventory (OC-1, OC-2, OC-3, OC-16). Opt in: the bypass needs a store and a PR read (null default, the freeze holds), the CI-only exemption is off by default (`freeze_ci_only`); the labeler and stale-green changes take effect for every lane.

- `lanes/freeze_bypass.py` (OC-1): one PR for this window only, or all own PRs until the next midnight in the owner's zone, on the override store: window-scoped, expiry read on every read, fail closed, own open PRs only, every change logged, a bypass logged once per head by the lane.
- `lanes/freeze_ci_only.py` (OC-2): a PR that only changes how CI checks pull requests is not held by a freeze; both sides of each changed workflow, every workflow that names a changed script (also through another script), anything unreadable held. Written from the inventory description, not from reference code.
- `override_by_me` (OC-3) reads the newest labeler from the GraphQL timeline; the REST events list truncates at about 300 entries. A read error is not an override.
- `unstick` (OC-16): a ready PR the lane never merged gets its CI run re-run once per head after `stale_ready_min` minutes, then one alert.

## 2026-11-06 (v1.131.0, delivery: cancelled runs, pre-push, pr-watch, release notes, shrink-only lists)

Delivery steps from the hub's gaps D2, D3, U4, U5 and the route exemption list. Opt in: new `core-ci.py` subcommands and a parameters row; the merge gate template is copied once, so only a repo that copies it again changes.

- Cancelled runs (D2): `core-ci.py ready SHA` reads the newest run of each check and treats a cancelled one as wait, not failure; `--rerun-cancelled` re-runs a head whose runs were cancelled, at most 3 attempts per workflow run. `wait-checks` and the progress counts agree. The `automerge.yml` template uses it, so a cancelled run no longer stalls a PR until someone re-runs it (rule pr-review-and-merge 1.22).
- `core-ci.py pre-push` (U4): fails unless the branch contains the latest default branch, then runs commitlint, attribution with the private term guard, identity, ascii, changelog, changelog-entries and repo-checks locally (rule 1.21).
- `core-ci.py pr-watch PR` (D3): watches a PR to a stop point (merged, checks failed, closed, conflict, timeout), prints a line at every change and ends with a report (rule 1.23).
- `core-ci.py changelog-lines` (U5): release notes from `Changelog:` lines in PR bodies; docs, test, ci, chore, style and build commits ignored; one generic line when there is none (docs-and-changelog 1.10).
- `core-ci.py list-shrinks BASE HEAD` and the parameters row `Shrink-only lists` (U3): an exemption list may lose entries and never gain one.

## 2026-11-06 (v1.130.0, shell server rules)

New `standards/web-shell-server.md`: the server rules a multi-module shell meets beyond the shared runtime, from the consumer inventory. Text only; each rule carries the proof a shell owns, and no rule is registered for enforcement yet.

- Rights: the removal ceiling, a module opening on its own permission, every route gated or explained, group ids from role assignments only. Relays: a closed target list, forward the caller's token and status unchanged under an allowlist. Stores: sealed console secrets, a keyed audit chain, plain-text announcements, validated display-only external tools, per-user state keyed by lowercased identity. Health and boot: health never invented, paint from the persisted identity. Data and config: additive idempotent migrations, an unset environment is production, settings and vault references, per-item bulk results, one-process background jobs.
- `rbac.md` section 6 and `web-api-runtime.md` section 7 gain a pointer line each. Code for the stores, the job leader and the scheduler follows in separate releases. Not run: the consumer's platform tree has no axe or live-action browser tests.

## 2026-11-06 (v1.129.0, the layout merge carries unknown manifest keys)

`shell-packages/console-modules`: `effectiveLayout` no longer drops a manifest key the contract does not name.

- A consumer's own field (a `jobs` list) on a module, group, page, link or tile comes through as a deep copy on the matching output entry. Before, it vanished with no error and no test failing. `validateManifest` still ignores unknown keys.
- A carried key never shadows a computed field (`enabled`, `account`, `basePath`); a module with no extra keys gets an identical result. `EffectiveModule` gains an index signature. Tests: 3, two of which fail on the old code. Not run: the consumer's platform tree has no axe or live-action browser tests.

## 2026-11-06 (v1.128.0, rules: smoke retries, route contracts, installs, codemods)

Four rules from the consumers' inventories, with two repo checks. Opt in: the rules are reported by core-status; RC026 and RC027 run on the local-ops stack only and fail a PR only where a consumer sets the `Repo checks gate` row.

- ci-cd-release 6.1: the post-deploy smoke retries for a bounded window (default 5 minutes), then fails; a deploy that stays red raises one alert.
- web-api-runtime 9.1: every route has a contract, the reference is generated and checked, and the exemption list only shrinks (`core-ci.py list-shrinks`).
- automation-safety 1.11 and RC026: an installer replaces a script by renaming a new file into place, never overwrites one that may be running.
- automation-safety 1.12 and RC027: an unattended lint fix comes from an AST codemod or a vetted rule list; a codemod that rewrites by regular expression, or an autofix script that edits files in place with sed, is flagged.

## 2026-11-06 (v1.126.0, override store window and extra, problems provider healthy items)

Two consumer-requested extensions. Opt in: both are optional arguments and methods; nothing that runs changes.

- `override_store.py`: `set(..., window=, extra=)` stores the window id the entry was made in (its scope when none is given) and a JSON map; `entry(key, scope)` reads a live entry back, failing closed like `allowed`; `expires_at_local_midnight(tz)` gives the end of the owner's day in an IANA zone. One file, still copyable verbatim.
- Problems provider: `headlines()` values may be a map `{headline, details, label, url}`, a new `healthy()` method adds items that are fine but carry live facts, and a source may carry `count`. This is what moving a consumer's browser-clock and accounts-feed headlines onto the server needs.

## 2026-11-02 (v1.125.0, hub and override polish from the ops center adoption)

Opt in: hub and override pieces, and one new spinner form; nothing changes unless a consumer uses them.

- `.hub-overview` is a grid with `gap: var(--space-4)`, so the 12px summary margin no longer collapses into the first section (the extra gap between sections is taken out of their top margin, so section spacing is unchanged).
- `Spinner` takes `arc`: an open arc with no track ring. The hub tab working marker uses it.
- `OverrideBar` and `OverrideButton`: the confirm closes first, then the write runs; a failed write shows the returned message on the bar (beside the button for the button) and never leaves a dialog open. `OverrideButton` reads "Working..." while the write runs (`busyLabel`).
- `PendingReason` takes `inline` and renders a span.
- `HubHeader` takes `headerOnly`: the page header with no tabs and no Overview; `base` and `onNavigate` become optional.

## 2026-11-02 (v1.124.0, the core sync pull request declares no issue and runs a consumer changelog hook)

The core sync pull request passes rule 1.20 and a consumer can meet its own changelog rule. Opt in for the hook: nothing changes until `changelog_cmd` or `CORE_UPDATE_CHANGELOG_CMD` is set; the body change applies to every sync.

- The sync pull request body (`hermes/ops_center.py`, both pull request paths, and `core-update.yml`) carries `No issue: core release sync to vX`, so `core-pr-issue` (pr-review-and-merge.md 1.20) passes with no exempt-author row. Before, a sync PR had no declaration and the sync rolled back.
- New consumer setting `ui_consumers[].changelog_cmd` (ops-center, `apply_via` pr) and repository variable `CORE_UPDATE_CHANGELOG_CMD` (the workflow): a command run after the pull request opened, with `{pr}` and `{version}` filled in; what it changes is committed as one new commit on the sync branch before the checks are awaited, so a repo that wants a changelog entry per PR number can meet it. A failing command closes the pull request like any failed step.
- The contract (the body declares `No issue: <reason>`; a changelog step runs once the number is known) is in CONSUMING.md for any other tool that opens a sync pull request.

## 2026-11-02 (v1.123.0, RC023 and RC025 false hits)

Two false hits of the ops center repo checks reported by a consumer are fixed. Opt in: only a repo with an ops center app.

- RC023 scopes to tones that report a problem: the badge and severity paths and a quoted bad, warn, alert, danger, needs-me, amber or red value. A display-only label (a meeting chip `next` or `later`) no longer matches, and a one-line comment `display-only: <why>` marks a threshold that only styles such a label. `ageHours > 30 ? 'warn'` and the count cases still fail. Rule 1.4 says so.
- RC025 reads code only: help text in string literals and JSX text ("Turns itself off at midnight") never matches; a cron entry, a timer or a scheduled call that clears an override still does.

## 2026-11-01 (v1.122.0, every PR declares what it does to issues)

New rule pr-review-and-merge 1.20 and the `core-pr-issue` step of `core-ci.yml` (template and reusable workflow). Opt in by sync: a consumer gets the step on its next core sync, and a PR body without a declaration then fails `core-checks`.

- The body holds exactly one of `Closes #N` (or `Fixes`, `Resolves`), `Refs #N` plus a `Remaining: <what is left>` line, or `No issue: <reason>`. Zero forms, two forms, `Refs` without `Remaining` and a lone `Remaining` fail. Comments and fenced blocks are ignored.
- Passes without a declaration: a revert (title or body), Renovate and dependabot. The consumer names the rest in parameters rows (or `PR_ISSUE_*` env vars): `PR issue exempt authors`, `PR issue app authors` (exempt only on `chore/`, `pin/`, `standards-sync/`, `fold/` branches, prefixes in `PR issue bot branches`) and `PR issue exempt repos` (repo name prefixes).
- `python3 scripts/core-ci.py pr-issue` reads `PR_TITLE`, `PR_BODY`, `PR_AUTHOR`, `PR_BRANCH` and `GITHUB_REPOSITORY`.

## 2026-11-01 (v1.121.0, gate override kit pieces)

The kit pieces for rules 10 and 11 of the ops center layout standard. Opt in: a consumer that does not import them sees nothing.

- `OverrideBar` (gate line, all-items switch, confirm before turning on), `OverrideButton` (per item: turn on with confirm, undo, hidden when the all-items override covers the item), `OverrideTag` and `PendingReason` (after an action the card shows the server's pending line, never the reason the action removed). Each renders nothing, or the plain reason, when the app gives it no data; the gate, expiry and wording stay with the app and the core override store.

## 2026-11-01 (v1.120.0, hub Overview and header polish)

Opt in: only the hub pieces change; a consumer that does not use `HubHeader` or `HubOverview` sees nothing.

- `AreaCard` status renders as a pill (`.badge.pill`, `--radius-pill`), not a squared badge. Detail lines keep full text colour; the secondary colour is for the summary and status lines only. `.hub-overview-summary` has a 12px block margin, label size and the secondary colour, and is a block, so a consumer can pass a node without a wrapper.
- `HubHeader` takes a flat tab list (`tabs`, route `<base>/<item>`) for hubs with a single tab row: no sections, no second row.
- `AreaCard` renders a provider `headline` (live facts) ahead of the server `status` text, and reads a per-item `running` boolean as the live state (info tone, never red). Both fields are optional, so absence is tolerated.

## 2026-11-01 (v1.119.0, ops center rules 10 to 12: overrides, pending next step, self-healing)

Three rules join the ops center layout standard (1.10 to 1.12), with a core helper and a check. Opt in: the helper and the check are used by a consumer's own gate; the stale plan re-plan changes the core owner apply for everyone.

- Rule 10, a gate override is scoped, time-boxed and fails closed: `opscenter/server/modules/override_store.py` (stored expiry compared on every read, scope per entry, a missing, unreadable, foreign-scope or expired store means no override, one writer under a lock with a log, a `qualify` slot for ownership). New repo check RC025 fails an override reader that answers yes from an error handler and a scheduled job that clears an override.
- Rule 11, a card never shows a stale reason after an action: `pending_line` is the server wording; the kit override bar, override button and pending-next-step card state are not in this release and go to the kit.
- Rule 12, known transient failures heal themselves: the owner apply re-plans at once on a stale saved plan (clean clears the card and the alert, changes ask for one review, never counts toward the repeat alert; real failures keep the normal path).
- Where the standard text was ambiguous, the reading is in the pull request.

## 2026-11-01 (v1.118.0, core-ci runs the repo checks)

`core-ci.yml` and `core-ci-reusable.yml` gain a `core-repo-checks` step, so a consumer no longer wires the repo checks into its CI by hand. Opt in: nothing changes until the overlay sets the new parameters row.

- New row `Repo checks gate` in `standards-local/parameters.md`: rule ids, doc names (for example `ops-center-layout`) or `all`. `python3 scripts/core-ci.py repo-checks` runs `core-status.py --json` and fails the run when a named repo-check rule fails, prints the file and line of every finding, treats an active exception as excepted and a rule the overlay cannot run as a failure. The row empty (the default) is a clean skip.
- `core-repo-checks` is one more named step of `core-checks`; it adds no job, so no merge gate changes. A sync refreshes the workflow.

## 2026-11-01 (v1.117.0, RC023 flags ages and durations)

Rule 1.4 of the ops center layout standard covers every threshold that decides a tone, not only counts. Opt in: only a repo with an ops center app (RC023 runs there only).

- RC023 also fails a client source that decides a tone, badge or severity from an age or a duration compared with a number: a name that says time (`ageHours`, `minutesSince`, `elapsed`, `stale_days`, `...Ms`) compared with a number, a clock difference (`Date.now() - t`) compared with a number, or anything compared with a product of time units (`30 * 3600 * 1000`). Comparison with zero is not a threshold; the exception marker works as before. Tone words now include amber, red, yellow and orange.
- The core app's meeting schedule state is renamed from `tone` to `phase` (it is a schedule label, not a severity); no behaviour changes.

## 2026-11-01 (v1.115.0, ops center problem list: headlines, provider slots, count unit)

The server problem list carries what a consumer's own list needs. Opt in: a provider slot, null by default; the count unit changes for everyone.

- `OPSCENTER_PROBLEMS_PROVIDER` (`path/to/file.py:ClassName`, optional methods) fills the live headline of any item (`headlines()`), marks any item running (`running()`, a spinner, never red) and adds a consumer's own sources: `needs_me()` for what waits on the owner (a refused deploy waiting on a click, a run waiting on an approval) and `worth_a_look()` for amber lines (spend headroom, an account read error). A source on an existing item adds its lines and only raises its tone. A provider that cannot be read is one needs_me item.
- Count unit: an item's `count` is its number of problem lines (two failing jobs and a stale heartbeat read 3), and `counts.lines` is the total for the rail badge. Section and item counts are sums of lines, so the tabs add up to the badge. The app needs no change.
- Standard `ops-center-layout.md` 1.1 rules 3 and 4 and section 4 state both; DESIGN 12.50 documents the slot.

## 2026-10-30 (v1.114.0, ops center layout adoption)

The core ops center app adopts the approved layout. Opt in: the app only; consumers sync it with the kit.

- One Operations hub at `/operations/<section>/<item>` replaces the Builds, Infrastructure and Core pages, with the kit's sectioned header, Overview cards and run dialog. Counts come from the server problem list only (the four recorded client thresholds are removed), builds show current state apart from history, every runnable thing has a Run button with safe defaults, and the old routes redirect with their query string (DESIGN.md 12.51).

## 2026-10-30 (v1.113.0, run with safe defaults dialog)

New opt in kit piece for the ops center layout: `RunDialog`, `RunFields`, `useRunForm` and helpers.

- `RunDialog`: opens with the dry-run defaults of a server spec, says plainly when a run will publish,
  and the primary button becomes "Run for real". Refusals (paused, running) show with their reason,
  before the click (`refusal`) or after it (`RunRefusedError`, `runErrorFrom`). A second click while a
  run is being queued does nothing. The form resets to the safe defaults each time it opens.
- `RunFields` and `useRunForm` are the body and the state, for a sheet or a page. `runDefaults` and
  `runPublishes` are the pure rules.
- The server contract (fixed per-run input spec, unknown inputs refused, same origin or loopback writes,
  repeated requests folded to `already`, 409 refusals with a reason) is documented in the web UI
  standard. The kit does no fetching.
- Standards: "Run with safe defaults" in the web UI standard. Specimen `run-dialog` with baselines in
  both themes. Tests: 19.

## 2026-10-30 (v1.112.0, hub Overview area cards)

New opt in kit piece for the ops center layout: `HubOverview` and `AreaCard`.

- `AreaCard`: a tone pill (healthy, worth a look, needs me), a one line headline, at most four detail
  lines ("and N more" after that) and a link to the item. A running item wears the info tone with a
  spinner, never red. The link uses the shell's link component.
- `HubOverview`: one card per item grouped under the section titles in tab order, with an optional
  summary line. The tone comes from the app's server list; the card applies no threshold.
- Standards: "Hub Overview" in the web UI standard. Specimen `hub-overview` with baselines in both
  themes. Tests: 10.

## 2026-10-30 (v1.111.0, sectioned hub header)

New opt in kit piece for the ops center layout: `HubHeader`, `hubPath` and `resolveHubRoute`. A hub
that keeps using `Tabs` is unchanged.

- `HubHeader`: the page header plus two tab rows, Overview and titled sections on top, one tab per item
  below once a section is open. Route shape `<base>/<section>/<item>`. Router free (`onNavigate`).
  Item counts and `live` come from the app; a section tab sums its items; work in progress is a
  spinner, never red.
- `hubPath` builds a route from an item or section key. `resolveHubRoute` gives `overview`, `item` or
  `redirect`, so an old flat link and a bare section never break.
- Standards: "Sectioned hubs" in the web UI standard. Specimen `hub-header` with baselines in both
  themes. Tests: 11.

## 2026-10-29 (v1.110.0, ops center problem list)

The single server-side problem list. Opt in: new `server/modules/problems.py`; `GET /api/badges` gains `problems`.

- The rail badge, the tab counts and the Overview cards all read one list of items with a tone, at most four detail lines and a place; builds report current state vs history (failed only while the newest finished run on main failed; running is never red) and are ordered newest first (DESIGN.md 12.50). Tests: 18.

## 2026-10-30 (v1.109.0, ops center layout standard)

A new standard, `standards/ops-center-layout.md`, and its two repo checks, from the layout the owner approved on 2026-10-30. Opt in: nine rules for `local-ops`, listed as applicable to an ops center.

- Group by what is run, sections above about five items with `/<hub>/<section>/<item>` routes, one Overview card per item, one server problem list as the only source of counts, current state apart from history, newest first, run buttons with safe defaults and a fixed server contract, hubs named for the work and old links that never break. Rules 4 and 9 have repo checks in the same release: RC023 fails a client source that decides a tone, badge or severity from a count compared with a number, RC024 fails an ops center app whose routes and `routes.lock.json` disagree (a removed route must stay as a redirect). The core ops center app carries its lock file and records four old client thresholds as exceptions until its layout adoption.

## 2026-10-29 (v1.108.0, ops center run contract)

The server side of the run-with-safe-defaults contract. Opt in: `builds.dispatch`, `infra.task_run` and a wider `cron_pulse.run`.

- A pipeline entry declares the workflow's fixed inputs; a start refuses unknown pipelines, inputs, values and refs, defaults to the safe values, dedupes a double click, refuses a paused or already running pipeline with a reason and says whether the run publishes. Maintenance tasks (a backup, a restore drill) are a consumer-configured command with the same contract; any scheduled job can Run now (DESIGN.md 12.49). Tests: 17.

## 2026-10-29 (v1.107.0, kit review fixes for MatrixGrid, MonthGrid and ContextPanel)

Fixes from the console migration review of the v1.56 to v1.58 kit pieces. Defaults and the opt-in
props are unchanged.

- MatrixGrid: a group that returns after another group keeps its own heading and a unique key (it
  gave duplicate React keys); no rows or no columns shows `empty` instead of a grid with no cell to
  focus; Space on a read only cell no longer scrolls the page.
- MonthGrid: an event whose `date` is not a real ISO day is left out and a bad `endDate` makes a one
  day event, so nothing throws or misplaces a bar (new `isIsoDay`); events are indexed by the shown
  weeks only, at most 42 steps per event instead of one per covered day; a cell renders an event list
  only when it has events (a hidden spacer holds the lanes otherwise); the bar width reads
  `--month-grid-cell-pad` and `--month-grid-cell-line`, the same variables as the cell box.
- ContextPanel: the glider is placed again when the folded list opens (`useNavGlider` takes an
  optional `remeasureKey`); `.shell-split > .shell-main` states `min-width: 0` itself.
- Tests: 14 new, covering returning groups, empty columns, Space, bad dates, the day index, empty
  lists, the bar variables, the glider on open and the page column. Standards text updated.

## 2026-10-29 (v1.106.0, the gateway guard fails closed, consumer shape documented)

`shell-packages/app-server` and the consumer guide, from the round 3 review.

- `gatewayGuard` throws at startup when no consumer preset was applied and no `enforce` option was given, so a forgotten preset is an error, not a guard that admits everything. An empty `setConsumerPreset()` or an explicit `enforce` (false on purpose) starts it. New `isConsumerPresetApplied`.
- The guard always strips the core's own `x-gateway-token` as well as the preset's header (`takeGatewayHeader` too); only the preset's header is read as the token.
- `GATEWAY_HEADER` and `GATEWAY_ROLE` are live bindings that follow the preset.
- The app-server tests read every name from the preset in force; `TEST_CONSUMER_PRESET` (JSON file or inline JSON) runs them under a consumer preset, `npm run test:server:consumer` does it with a synthetic example, and `npm run check` (CI) runs both. Tests: 4 new, 139 under the example preset.
- web-shell-packages: the kit peer alias (section 4) and the supported consumer shape, apply, assert at load and re-export (new 5.3).

## 2026-10-29 (v1.105.0, ops center final lift status)

DESIGN.md and one docstring only.

- The 12.7 table is one table again and says every page half is lifted (the platform reviews row, the privileged lane, the queued approvals applier); the 12.21 not-lifted note is replaced.

## 2026-10-29 (v1.104.0, ops center platform reviews)

The platform reviews page server half and the sign-off contract it needs. Opt in: new `server/modules/platform_reviews.py`; `lanes/signoff_store.py` gains `plan_facts` fields, `confirm_needed`, a `plan` argument to `record` and a `carried` flag in `review`.

- Escalations, held plan runs, privileged deployments, owner applies and the owner's own PRs on one page, with approve, request changes, sign off, accept the risk, release deletes, thread waits and destroy dispatch. Every estate value (repo, owner, tiers, workflows, labels, markers, the review script) is the `platform` object of the review config with a null default (DESIGN.md 12.47). Tests: 7 files.

## 2026-10-29 (v1.103.0, ops center badges)

The combined sidebar badges payload. Opt in: new `server/modules/badges.py`.

- GET /api/badges collects the board, debt, knowledge, links, infrastructure, builds, core and alerts counts from the lifted modules with the same filters as each page; every section is guarded, so a missing module or unreadable source is that section's zero value (DESIGN.md 12.46). Tests: 5.

## 2026-10-29 (v1.102.0, ops center host pool view)

The optional host pool evidence for a pool roll's Destroy approval card. Opt in: new `server/modules/pool_view.py`; `card_brief` looks the module up by this name.

- Off by default. The read is the consumer's command, so core touches no cloud session; with it configured the card shows whether every retiring host is drained and idle and a new host is serving (DESIGN.md 12.46). Tests: 10.

## 2026-10-29 (v1.101.0, client feed imports the kit by a peer name)

`shell-packages/app-client/src/feed.tsx` imports the kit as `@shell/kit` instead of `@build-standards/kit`.

- A consumer maps `@shell/kit` to its own kit in `tsconfig` `paths` and the bundler alias, so a kit with another package name needs no core source edit. The core's `kit/` tsconfig and vitest alias map it to `./src/index.ts`. Client tests unchanged (165 pass).

## 2026-10-29 (v1.100.0, one consumer preset for the server package)

`shell-packages/app-server`: a shell names itself once. Opt in, defaults unchanged.

- New `setConsumerPreset`, `getConsumerPreset`, `resetConsumerPreset` and `CONSUMER_PRESET_DEFAULTS`: gateway header, role, request property and refusal message, the four setting names, the default telemetry `service.name` and tracer scope, and the timing key base symbol. `gatewayGuard`, `verifyGatewayToken` and `takeGatewayHeader` read it, so a consumer's own tests that call them with defaults pass unchanged; per-call options still override.
- The `misconfigured` startup line prints the setting names in force instead of the core's.
- `requestTelemetry` takes `tracerScope`; its `service.name` fallback and the scope default come from the preset. `serverTiming` and `recordTiming` use the preset timing key, read per request. Tests: 9.

## 2026-10-29 (v1.99.0, ops center design status)

DESIGN.md only: the lift status after the server halves.

- 12.7 and 12.21 say what is lifted and that the platform reviews page server half is not; the label hold and approval brief sections are renumbered 12.44 and 12.45 (12.40 and 12.41 were each claimed twice).

## 2026-10-29 (v1.98.0, ops center owner-applied roots)

The owner-applied Terraform roots server half. Opt in: new `server/modules/owner_roots.py`.

- Plans each owner root from origin/main in a private worktree, keeps the saved plan with its digest, and applies exactly that plan on the owner's typed confirm, then verifies with a fresh plan. Everything cloud specific (who must be signed in, the sign-in prompt, backend arguments, protections lifted around an apply) is a provider slot with a null default (DESIGN.md 12.34). Tests: 24.

## 2026-10-29 (v1.97.0, ops center infrastructure page)

The Infrastructure page server half. Opt in: new `server/modules/infra.py`.

- The code host view, the CI runner fleet and the live job and step progress are generic; spend, scheduled jobs, the runner VM, a running step's log, backup status and health checks come from an optional provider with a null default (DESIGN.md 12.33). Tests: 5.

## 2026-10-29 (v1.96.0, ops center plans)

The Plans page server half. Opt in: new `server/modules/plans.py`; the registry maps a `PermissionError` to 403.

- Trackers, standalone plans and the archive from markdown front matter, one file's text for the reader, archive and restore on the owner's click, freshness against the PRs and ticket changes on each tracker, and the untracked-work strip; the ticket prefix, browse URL and repos are data (DESIGN.md 12.32). Tests: 22.

## 2026-10-29 (v1.95.0, ops center other repo reviews)

The second repo's review page server half. Opt in: new `server/modules/other_reviews.py`; the privileged deployment decisions move to the path the app calls (`/api/platform-reviews/deployment/{approve,reject,retry}`).

- Escalated engineer PRs, the owner's own PRs by what the own-PR lane is doing, merge and approve pinned to the head seen, and the lane's decision cards; the escalation source, lane command and policy file are consumer slots with null defaults (DESIGN.md 12.31). Tests: 10.

## 2026-10-29 (v1.94.0, ops center plan reviews)

The plan review queue server half. Opt in: new `server/modules/tf_reviews.py`.

- Held plan PRs and gate decisions; approve and reject re-verify the runs at the current head, retry a code host 5xx, keep the card pending while any run still waits, and record or revoke the owner's one sign-off through the sign-off store (DESIGN.md 12.30). Tests: 8.

## 2026-10-29 (v1.93.0, ops center card brief)

The approval brief for cards that are not pull requests. Opt in: new `server/modules/card_brief.py`, read by the approval brief.

- Owner applies, privileged deployments and runbook delete releases get the same three paragraphs, a deterministic warning when an open PR changes the same root, and an access table; what is the consumer's (admin account, why a root is owner-applied, why an environment needs the owner, tier names, release and image gate environments, pool host sign-in grants) is one data file (DESIGN.md 12.43). Tests: 67.

## 2026-10-29 (v1.92.0, ops center repo reviews)

The other repos page server half. Opt in: new `server/modules/repo_reviews.py`; `review_config` gains `repo_labels`, `autofix_lanes` and `autofix_after`.

- Open PRs that need the owner (failing checks with the files the log names, stale green, review requested), issues by who moves next, shipped PRs, and the core merge lane and own-PR auto-fix lane rows; re-run failed jobs pinned to the head seen (DESIGN.md 12.29). Tests: 13.

## 2026-10-29 (v1.91.0, ops center approval brief)

The approval brief on Reviews cards. Opt in: new `server/modules/approval_brief.py` and `POST /api/reviews/brief`.

- Three plain paragraphs on every card that asks the owner to decide, written in the background by the consumer's model command and always backed by a deterministic draft; no model configured means the draft only (DESIGN.md 12.41). Tests: 28.

## 2026-10-29 (v1.90.0, ops center maintenance window hold)

The review pages' side of the maintenance window hold. Opt in: new `lanes/maintenance_hold.py`.

- The Needs me preview of what an approval would do now, the held cards, approve without enqueue with one window comment per head, and the emergency override on a held card pinned to the held head with a recorded reason (DESIGN.md 12.41). Tests: 9.

## 2026-10-29 (v1.89.0, ops center label hold explainer)

Why a PR sits on a hold label. Opt in: new `lanes/label_hold.py`.

- Who placed the hold label and when, the newest decisions-log note that names the PR, and the owner's triage markers for the head, so the card says what clearing the hold would do; the labels and the display zone are configuration (DESIGN.md 12.40). Tests: 14.

## 2026-10-29 (v1.88.0, ops center plan context)

Plain-language facts for Terraform apply cards. Opt in: new `server/modules/tf_context.py`, used by the approval brief.

- Open PRs that change the same root, the plan text parsed into resources with one sentence each, and principal names through an optional provider (null default: none); the repo is `plan_repo` in review_config and the roots spec path is configurable (DESIGN.md 12.40). Tests: 5.

## 2026-10-29 (v1.87.0, ops center runtime restart card)

The agent runtime restart card server half. Opt in: new `server/modules/runtime_restart.py`.

- GET shows whether the runtime needs a restart and what is running; POST queues a restart (now or when idle) or cancels it. The restart is a script the consumer supplies; with none the card is empty and a write is 501 (DESIGN.md 12.35). Tests: 4.

## 2026-10-29 (v1.86.0, ops center PR landing facts)

The structured ask for PR cards. Opt in: new `lanes/pr_landing.py`.

- What the owner is asked to approve, who asked, what lands at the merge per Terraform root, why it needs the owner, the risks and what the buttons do, all from facts; the apply tier, shared module paths and the gates per applier are data (DESIGN.md 12.42). Tests: 16.
## 2026-10-29 (v1.83.0, ops center privileged reviews and review config)

The privileged deployments lane server half and the shared review config. Opt in: new `server/modules/privileged_reviews.py` and `review_config.py`.

- Approve, reject and retry re-verify the run at the queued commit before deciding as the owner; the repo, owner login and environment names are data in one JSON file, and with none configured the page is empty and a decision is 501 (DESIGN.md 12.28). Tests: 13.

## 2026-10-29 (v1.82.0, shell client package: older names and keys)

The shell client package accepts the names Olympus already runs with. Opt in: the defaults are unchanged.

- `AuthMode` accepts `hub` and `tool` next to `shell` and `module` (same behaviour, `isShellMode` exported); `createAuth` takes `returnToKey` and `acceptReturnToKeys`, so a saved return target survives a rename (`standards/web-shell-packages.md` section 4). Tests: 3.

## 2026-10-29 (v1.81.0, shell module contract: layout merge and Olympus wording)

The shell module contract package gains the layout merge Olympus runs, with its typed contracts. Opt in: new exports; the validator's problem strings and `autoDescription` now carry the Olympus wording.

- `effectiveLayout`, `visibleNav`, `landingRoute`, `visibleTiles`, `homeContributions` and `moduleForPath`, with `ModuleManifest`, `Overrides`, `EffectiveModule` and the other types in `index.d.ts` (`standards/web-shell-packages.md` section 2.1). Tests: 22, run by `npm run test:server`.
- The validator and registry messages and `autoDescription` ("Pages: A, B and C.") take the Olympus wording; the 33 kit checks still pass (one expectation updated).

## 2026-10-29 (v1.80.0, shell server package: request telemetry and gateway names)

The shell server package gains what Olympus runs and the core was missing. Opt in: new exports only, the defaults are unchanged.

- Request telemetry: `requestTelemetry`, `createExportRetry`, `isTransientExportFailure`, `parseSettingString` and `closeTelemetryOnShutdown`, with the transient-only export retry and the shutdown flush (`standards/web-shell-packages.md` section 5.1). Tests: 34.
- Gateway names: `gatewayGuard` takes `header`, `role`, `requestProperty` and `refusalMessage`, and `takeGatewayHeader(req, header)` is exported, so a shell keeps its own header, role and request property (section 5.2). `serverTiming` takes `timingKey` to store the record under a key of the shell's own. Tests: 8.

## 2026-10-29 (v1.79.0, ops center review helpers)

Two helpers the review pages share. New `server/modules/live_truth.py` and `lanes/review_threads.py`.

- `live_truth` serves cached live code host facts (open PR heads, a run, one PR's queue state) refreshed in the background, unknown is None; `review_threads` reads open review conversations, tags each author once and resolves one on request (DESIGN.md 12.27). Tests: 12.

## 2026-10-28 (v1.78.0, ops center debt and improvements)

The Debt and improvements page server half. Opt in: new `server/modules/eng_backlog.py` and routes.

- The markdown files stay the source of truth; decisions rewrite one Status line under a lock (DESIGN.md 12.25). Tackle goes through the runtime slot. Tests: 10.

## 2026-10-28 (v1.77.0, ops center documentation audit)

The documentation audit and the Knowledge page's coverage server half. Opt in: new `engine/doc_audit.py` and `server/modules/doc_coverage.py`.

- Rules R1 to R12 over a registry, driven by `DOC_AUDIT_CONFIG`; the docs home is read through the consumer's driver (`DOCS_HOME_CMD`) and the audit fails closed without one (DESIGN.md 12.26). Tests: 17 (a real git origin and a fake driver) and 9.

## 2026-10-28 (v1.75.0, ops center core consumption panel)

The core consumption panel server half. Opt in: new `server/modules/core_consumption.py` and routes.

- Reads the consumption feed only; approvals are single gh calls gated on live checks (DESIGN.md 12.24). Tests: 28.

## 2026-10-28 (v1.74.0, ops center runtime slot)

The runtime slot behind Tackle now, Discuss and the session list. Opt in: new `server/runtime_slot.py` and routes.

- One consumer command (`OPSCENTER_RUNTIME_CMD`: `start` and `status`) starts and follows sessions; with none configured every route says "no runtime configured" (DESIGN.md 12.23).
  Tests: 10 against a fake command, plus 1 route test.

## 2026-10-28 (v1.73.0, python-docx in core CI)

CI installs the pinned `python-docx` so the yearly review export test runs instead of skipping; in CI a missing package fails the test.

## 2026-10-28 (v1.72.0, ops center model accounts)

The Spend page server half (item 17), as a provider slot. Opt in: new `server/modules/model_accounts.py` and `model_fallback.py`, routes in `server/routes.py`.

- Core ships the shaping, routing and cooldown, caching, last good copy, spend history, ledger reader and fallback watch; a `ModelAccountsProvider` (null by default)
  supplies the accounts. No network call and no credential store read in core; a provider declaring a pool read is refused at load unless the consumer enables it (DESIGN.md 12.22).
  Tests: 28 plus 2 route tests, run in CI.

## 2026-10-28 (v1.71.0, ops center server)

The ops center server, written for the core. Opt in: new `opscenter/server/` (`gate.py`, `registry.py`, `app.py`, `stores.py`, `routes.py`).

- Host and Origin guard with no wildcard CORS, body cap, jailed static serving with fallback, ETag and gzip, error mapping that never leaks detail
  (DESIGN.md 12.21). Routes for the action handled and approvals stores and for every lifted module. Tests: 19, run in CI.
- Not lifted: the agent session routes (need a runtime slot) and the server halves of the pages listed in 12.21.

## 2026-10-28 (v1.70.0, ops center builds module)

The Builds page server module (item 13), lifted with its tests. Opt in: new `server/modules/builds.py` and `ghview.py`.

- Pipelines, owner, branch pattern and the per product landed commands are `BUILDS_CONFIG` (DESIGN.md 12.20); the guarded Update from main keeps its
  live re-reads. Tests: 9 against a fake gh.

## 2026-10-28 (v1.69.0, ops center inbound monitor gates)

The inbound monitor gates and their noise filter, lifted with their tests. Opt in: three new files under `opscenter/gates`.

- `inbound_score.py` (rules are a JSON file, almost nothing is dropped without one), `inbound_mail_gate.py` and `inbound_chat_gate.py` (one gate for any number of chat
  sources). Pullers are command lists the consumer supplies (DESIGN.md 12.19). Tests: 17.

## 2026-10-28 (v1.68.0, ops center tools)

The two small tools of the ops center handoff, lifted with their tests. Opt in: new `opscenter/tools`; the test loader gains the `tools` area.

- `livepath.py` (repo path to live path, the map is a JSON file) and `changelog.py` (per pull request changelog entries: check, new, areas; area rules and overlay
  sync paths are a JSON file). Tests: 2 and 8 (scratch git repositories).

## 2026-10-28 (v1.67.0, ops center live ref check)

The live ref check plug-in (item 24 remainder), lifted with its tests. Opt in: new `engine/ref_status.py`.

- State of the pull requests and tracker tickets a text names, the finished ones, the approve the apply check and the automation card close rule.
  Repositories, key pattern and the tracker driver are parameters (DESIGN.md 12.18). Tests: 20.

## 2026-10-28 (v1.66.0, ops center queued approvals applier)

Item 7 of the ops center standard, lifted with its tests. Opt in: new files under `opscenter/lanes`.

- `queued_approvals.py`: drains the approval inbox through the docs write guard, verifies by read back, never creates a title twice, supports
  the changelog append auto mode. The docs home adapter is `DOCS_HOME_CMD` and defaults to nothing (DESIGN.md 12.17).
- Tests: the duplicate protection checks, the concurrency tests (3) and the null adapter tests (2).

## 2026-10-28 (v1.65.0, ops center core and sync pull request lanes)

Items 4 and 5 of the ops center standard, lifted with their tests. Opt in: two new lanes under `opscenter/lanes`; `autofix.problem_of`
gains an optional `target` argument.

- `core_pr_lane.py` (merge lane for the owner's green core pull requests, owner mode, release and tag check) and `own_sync_lane.py`
  (auto-fix lane for nightly sync pull requests). Repository, login, policy and the after merge sync command are parameters.
- `autofix.py`: a target's `extra_fixable` needles are honoured (they were documented, not read).
- Tests: 107 and 49 checks, run by `review_lanes_test.py`.

## 2026-10-28 (v1.64.0, ops center lift status)

Documentation only. DESIGN.md 12.7 had two rows each for items 18 and 19 after the last three merges: the stale ones are gone, the
rows for items 4, 5, 7 and 17 say exactly what each waits on, and the closing paragraph no longer says the server halves of the
people, tracker and review lane modules are missing (they are lifted; the server routes that call them follow the envelope and
registry).

## 2026-10-28 (v1.63.0, ops center work tracker)

Item 18 remainder of the ops center standard: the work tracker adapter and the three jobs on it, lifted with their tests. Opt in: new
files under `opscenter/tracker` and `opscenter/gates`; the test loader gains the `tracker` area.

- `work.py` (the adapter, guarded writes, changes pending approval), `needs_me.py`, `ticket_progress.py`, `retro_row.py`, the reference
  `driver.py` and `retro_row_gate.py`. Site, field ids, project, team clause, owner, intake epic and the retro settings are parameters
  (`OPSCENTER_TRACKER_PARAMS`, DESIGN.md 12.15); the model draft and the close-out trigger are optional commands.
- The posted progress comment keeps the owner's first person voice. The retro row now has a test (the snapshot had none).
- Tests: work 8, needs me 8, ticket progress 45, retro row 9, retro gate 2.

## 2026-10-28 (v1.62.0, ops center people slot)

Item 19 of the ops center standard: the 1:1 board, the team away strip and the yearly review store, lifted with their tests as the
optional people module (off by default). Opt in: new files under `opscenter/people`; the test loader gains the `people` area.

- `one_on_ones.py`, `team_away.py`, `yearly_reviews.py`. The owner, the roster, the zone, the subject format and the ticket and noise
  patterns are parameters (`OPSCENTER_PEOPLE_PARAMS`). The four adapters (roster, calendar, meetings, message feeds) are commands and
  files with a null default; the contracts are DESIGN.md 12.14. The yearly drafter is the consumer's command.
- The yearly `.docx` export imports python-docx lazily (the declared exception); its test is skipped when the package is missing.
- Tests: board 11, slots 9, identity 11, team away 4, yearly 9.

## 2026-10-28 (v1.61.0, ops center analyzer inputs)

Item (2.6) of the ops center standard: the routing, the collector, the bundle builder, the board composer and the wake gate, lifted
with their tests. Opt in: new files under `opscenter/engine`, `gates` and `server/modules`; `engine/contract.py` only renames its
caller in the docstring.

- `routing.py` (rules as data, first match wins, a person who addressed the owner is considered by default), `collect.py`,
  `analysis_bundle.py`, `board_build.py`, `action_center_gate.py`, `routing_api.py`. Every path and name is a parameter
  (`OPSCENTER_COLLECT_CONFIG`) and the roster, extra board items, ref check and team away strip are optional plug-ins (DESIGN.md 12.13).
- Source ids are generic (`chat.*`, `tracker.assigned`); the seed routing file is an example.
- Tests: routing (22), collect (12), board_build (8), the gate (8), routing_api (5).

## 2026-10-28 (v1.60.0, ops center sitrep)

Item 24 remainder: the daily sitrep, lifted with its tests. Opt in: two new files under `opscenter/gates`, nothing existing changes.

- `sitrep.py`: the one daily owner message, built from the badge endpoints with no model call. Review sources are a parameter
  (`SITREP_REVIEWS`); exit 1 when the ops center cannot be read.
- `sitrep_prerun.py`: the pre-run block for an agent written brief. The health command, the state files and the live ref check
  are optional parameters or a plug-in (`ref_status` stays out). Tests: `sitrep_test.py` (9, against an in-process server).

## 2026-10-28 (v1.59.0, ops center review lane engine)

Item 1 and the lane half of item 3 of the ops center standard, lifted with their tests. Opt in: new files under `opscenter/lanes`,
nothing existing changes except the reference sign-off store, which gained four functions.

- `pr_review.py`, `own_pr_merge.py`, `destroy_followup.py` and `model_bump.py`. The policy is data with a documented schema
  (`lanes/REVIEW_POLICY.md`, DESIGN.md 12.12) and two example policies under `lanes/fixtures`. Repository, owner login, tier
  names, branch prefix, lane label and forbidden words are policy keys or `OPSCENTER_*` variables, not code. The draft gate is a plug-in.
- `signoff_store.py` gains `review`, `plan_facts`, `path_of` and `latest_epoch` for the own lane's carry rule.
- Tests: 7 review check files (132 tests), the own lane (171 checks), the destroy follow-up (37), the bump targets (3), run by
  `review_lanes_test.py` and `model_bump_test.py` in core CI. The checks build a scratch state tree from the fixtures
  (`testing/policy_env.py`) and never read a real one.
- `preflight_test.py`: a key vault test URL no longer names a vault host, so the verification patterns return zero hits.

## 2026-10-28 (v1.58.0, month grid lane-packed bars)

Third of the generic kit pieces the hub needs (intake issue 115). Opt in: an event without `endDate`, and a grid without `laneBars`,
render exactly as before.

- `MonthGridEvent` gains `endDate` (inclusive). Without `laneBars` the event shows as a chip on each day it covers.
- `MonthGrid laneBars`: multi-day events draw as one bar per week, packed into lanes so they never overlap, cut at week edges with
  a flat end and continued on the next week. `maxEvents` is the lane count and bars without a lane are counted in "+N more" on each
  day they cover. New pure `planWeek(events, week, maxLanes)` and the types `MonthGridBar` and `MonthGridWeekPlan`.
- The README limit "multi-day events are not supported" is replaced by the above. Dragging and resizing stay the app's.
- Standard: `standards/web-ui.md` gains Month calendar. Tests: `kit/tests/month-grid-bars.test.tsx` (11). Specimen `month-grid-bars`.

## 2026-10-28 (v1.57.0, kit matrix grid)

Second of the generic kit pieces the hub needs (intake issue 115). Opt in: a new part, nothing existing changes.

- New `MatrixGrid`: a dense rows by columns grid for matrices. ARIA grid pattern with one roving tab stop (arrows, Home, End, Ctrl with
  Home or End, Enter and Space), a sticky head row and sticky first column, three densities (`comfortable`, `compact`, `dense`),
  group headings, `renderCell`, `cellTone`, `cellLabel` and `onCellActivate` slots, `maxHeight` for a scroll area. It does not sort,
  and it does not build the matrix itself: a responsibility matrix stays the app's, drawn through the slots.
- `Table density="compact"` (D-007) already covers a long sorted list and is unchanged.
- Standard: `standards/web-ui.md` gains Matrices. Tests: `kit/tests/matrix-grid.test.tsx` (7). Specimen `matrix-grid`.

## 2026-10-28 (v1.56.0, kit context panel)

First of the generic kit pieces the hub needs for its tools to become shell modules (intake issue 115). Opt in: `AppShell` renders
exactly as before unless `contextPanel` is passed.

- New `ContextPanel` and `AppShell contextPanel`: a second level of navigation, a per-tool panel the shell lays out beside the header
  and the page, next to the one-level `Rail`. A fixed `--sidebar-w` column with a title, an optional subtitle and footer, and
  `NavGroup` and `NavItem` children with the rail's gliding highlight. It reflows the page (no overlay), has no hover bloom and no pin.
  Below 900px it stacks above the page and its list folds behind a button.
- Standard: `standards/web-ui.md` section 19 gains the second level rules and their acceptance check.
- Already in the kit, nothing added: the preview-as banner (`ImpersonationBanner`), the shortcut layer with two-key chords
  (`ShortcutLayer`, `useShortcut`, `g h` style), `data-tip` tooltips (`TooltipLayer`, `useTip`), `Table density="compact"`, the
  month grid (`MonthGrid`, one day per event), the typeahead with the listbox roles (`Combobox`) and its person row (`PersonOption`),
  and the command palette (`CommandPalette`).
- Tests: `kit/tests/context-panel.test.tsx` (6), a gallery specimen `context-panel` with baselines in both themes.

## 2026-10-28 (v1.55.0, merge retry tests no longer patch the global sleep)

- Tests only. The two merge retry tests replaced `time.sleep` for the whole interpreter, so a sleep from any other
  thread landed in their call list and failed them in the merge queue. They now replace only the `time` name inside
  `merge-pr.py`. No change to the script.

## 2026-10-28 (v1.54.0, shell client package as code)

Third lift of the shell shared packages ([standards/web-shell-packages.md](standards/web-shell-packages.md) section 4).

- `shell-packages/app-client/`: the shared browser client as TypeScript source: `createAuth` (one sign-in boot for the shell and every
  module, silent renewal, loop guard, same-origin return target), `createApi` with its cache and single flight, the resource store,
  `useResource` and the `ConsoleFeed` strip. `mode` is `shell` or `module`, the return key is `shell.returnTo`, and no tenant, client
  or product value is baked in. Peer dependencies: React, `@azure/msal-browser` and the kit.
- Tests: `kit/tests/app-client/` (162 checks with a fake MSAL client) run in the kit workflow. The kit gains `@azure/msal-browser` as a dev
  dependency, a `paths` entry and a vitest alias so the package, which sits outside the kit folder, resolves the kit's own copies.
## 2026-10-28 (v1.53.0, ops center pre-push gate)

Seventeenth piece of the ops center lift (opscenter/DESIGN.md section 12.11). Opt in: no rule is added and nothing a consumer runs
today changes.

- Code: `opscenter/lanes/preflight.py`, the reference pre-push gate of the build procedure: repo gates, hygiene, version bump, branch
  rule, conflict, commit attribution, the lane dry run as expected sign-offs, overlap with other open pull requests, the finding
  catalog's scriptable rules, the self-review gate, the local independent review and the design check for acting automation. Exit 0
  pass, 1 failures, 2 environment problem (fail closed). Repositories, identity, branch rule, version file, catalog, the lane engine
  and the plan matcher come from the targets file of the auto-fix starter; the OpenAI reviewer's key comes from a command, so no
  1Password reference, keychain service or token is in the code.
- Tests: 57 unit tests on scratch git repos with a fake code host CLI and fake reviewers, run in CI (about four minutes).

## 2026-10-28 (v1.52.0, shell server package as code)

Second lift of the shell shared packages ([standards/web-shell-packages.md](standards/web-shell-packages.md) section 4).

- `shell-packages/app-server/`: the shared server plumbing as plain ESM with no runtime dependency and a hand-written `.d.ts`: the
  directory group cache and `checkMemberGroups`, the managed identity token cache, `corsOptions` and `originGuard`, `serverTiming`
  with route names taken from the route definitions, the release notes handler and the gateway token guard. Environment names
  are neutral (`GATEWAY_ENFORCE`, `GATEWAY_PRINCIPAL_ID`, `GATEWAY_AUDIENCE`, `TENANT_ID`) and the gateway header is `X-Gateway-Token`.
- Not lifted: the request telemetry sink and its export retry (they need a vendor exporter; a shell wires its own through the
  `sink` option of `serverTiming`).
- Tests: `kit/tests/app-server/` (86 checks on `node:test`, real Express apps and a local signing key), run by
  `npm run test:server` and by the kit workflow. `express` is a kit dev dependency for them.

## 2026-10-28 (v1.51.0, pull request build procedure and finding catalog)

Sixteenth piece of the ops center lift (opscenter/DESIGN.md section 12.11). Docs only: no rule is added and no code changes.

- `opscenter/pr-build/PROCEDURE.md`: the generic build procedure behind the own pull request lane and the auto-fix starter (build
  order, the pre-push gate and its exit codes, the self review gate, the local independent review in at most three rounds, the
  design check for acting automation, one push per review round, stacking, dark launches, the triage marker rule, recurring
  pitfalls, the learning loop).
- `opscenter/pr-build/finding-catalog.md`: the finding catalog rewritten without any repository, ticket or person names: 99
  rules in seven sections (infrastructure state, identity and access, runtime and scripts, CI and workflows, documentation claims,
  review state trackers, clients and caches).
- Section 12.11 records the gate contract (verbs, exit codes, files, checks, per repository profile); the reference implementation
  lifts later as its own piece.

## 2026-10-28 (v1.50.0, ops center reviews visibility check)

Fifteenth piece of the ops center lift (opscenter/DESIGN.md sections 12.3 and 12.10, item 24). Opt in: no rule is added and
nothing a consumer runs today changes.

- Design: section 12.10 proposes the lane parameters (`lanes` with a repo and the own pull request lane's state file for the
  primary and secondary lane, the owner login, the live check command, the refresh command and the base URL).
- Code: `opscenter/lanes/reviews_visibility.py` with `reviews-visibility.sh`: proves every open item behind the Reviews pages sits
  in a tab with an action and that the card agrees with its lane, and raises one board item per `contradiction`, `invisible` or
  `stuck` finding, closing it when the condition clears. The lane names are `primary` and `secondary`, and the base URL, lanes, live
  check and refresh are parameters instead of paths and ports.
- Tests: 48 synthetic checks run under unittest in CI (`reviews_visibility_test.py`).

## 2026-10-28 (v1.49.0, ops center docs write guard)

Fourteenth piece of the ops center lift (opscenter/DESIGN.md sections 5.2 and 12.3, item 7). Opt in: no rule is added and
nothing a consumer runs today changes.

- Code: `opscenter/lanes/docs_write_guard.py`, the scope proof of the `docs_home` slot's `api` variant. A write is allowed only
  when the target page's ancestor chain reaches an allowed root and never passes through an excluded root (a folder is proven
  downward, a move needs both ends), only create and update are allowed, a body or title that matches a forbidden pattern is
  refused, every decision is logged, and anything it cannot prove is refused. Allowed and excluded roots, tenant, endpoint and
  patterns are parameters (`DOCS_GUARD_CONFIG`); the bearer token comes from the sign-in slot (`set_token_provider`), so no token
  file path and no borrowed credential is read, and with none plugged in every write is refused.
- Tests: 16 unit tests with a fake connector (new, the source had none), run in CI.

## 2026-10-28 (v1.48.0, ops center auto-fix starter)

Thirteenth piece of the ops center lift (opscenter/DESIGN.md sections 12.3 and 12.9). Opt in: no rule is added and nothing a
consumer runs today changes.

- Code: `opscenter/lanes/autofix.py`, the auto-fix session starter for the owner's own pull requests: the fixable problem
  table, one session per (pull request, head, problem), a daily cap, give-up and one report, waits-on re-arm, FIX DECISION
  cards for `decision_cards.py`, directed fixes, one push per round, and the finding catalog. Repositories, people, skills and
  tools are parameters or plug-ins: a targets file, the pre-push gate as a command with exit 0 pass, 1 findings, 2
  environment problem (a failure), the agent runtime as a plug-in (`NullRuntime`, `HermesRuntime`), and the held-files gate.
- Tests: 115 synthetic checks run under unittest in CI (`autofix_test.py`).
- Left out: `livepath.py` and `changelog.py` (they mirror one backup repository's layout).

## 2026-10-28 (v1.47.0, ops center lift status after the app)

Design text only: no rule is added and no code changes. `opscenter/DESIGN.md` section 12.7 now records every module of 12.3
as lifted (with its path) or waiting (with what it waits on), including two decisions: the model accounts module is not
lifted because it borrows another tool's OAuth tokens and calls an undocumented endpoint with a borrowed client user
agent (the `spend` and `plan_limits` slots stay), and the 1:1 board waits on the people slot interface. A full scan of
`opscenter/` against the placeholder verification patterns found no hit.

## 2026-10-28 (v1.46.0, ops center app)

Twelfth piece of the ops center lift (opscenter/DESIGN.md section 4). Opt in: no rule is added and nothing a consumer
runs today changes.

- Code: `opscenter/app`, the whole app of the running ops center (114 source files: the shell and rail, every page and
  component, the data reader and its types) on the shared kit through the `@kit` alias to `kit/src` and the core tokens.
  It lifts as one unit because the pages import one another and the data reader; a partial lift would not build.
  Repository names and the sidebar subtitle are build parameters (`VITE_PRIMARY_REPO`, `VITE_APP_SUBTITLE`), the links
  catalog is an example, and estate names are gone (the two review lanes are `platform` and `team`).
- CI: `.github/workflows/opscenter-app.yml` installs the kit and the app, runs the node unit tests and builds (with the bundle size budget check). The browser accessibility and live action tests
  are `npm run test:browser`, for a consumer's own CI.
- Left to the consumer: wiring the build variables, and pointing the data reader's endpoints at the core server modules
  as each lands (the envelope and the registry, R1 and R2).

## 2026-10-28 (v1.45.1, stat tile help icon corner)

- Kit: on a stat tile or `Stat` that is itself a button, the help icon sits at `var(--space-2)` from the top and right of
  the corner again, and the label keeps `padding-right: var(--space-6)` so a long label never runs under the icon.
  Restores the look of v1.27.5 for consumers that use the tip layer. No other change.

## 2026-10-28 (v1.45.0, ops center search and pull request dependencies)

Eleventh piece of the ops center lift (opscenter/DESIGN.md section 12.3, item 23). Opt in: no rule is added and nothing a
consumer runs today changes.

- Code in `opscenter/server/modules`: `ops_search.py` (one query across board items, 1:1 topics, text files in configured
  folders and the agent runtime's sessions, read only; `SEARCH_DIRS` and `SEARCH_RUNTIME_DB` are parameters) and
  `pr_deps.py` (one dependency model for open pull requests: a "Waits on #N" line, a stacked branch, or a destroy
  attributed to a parent; a parent that cannot be read counts as met and the view says so; the repo is `PRDEPS_REPO`).
- Fix: the alerts time label used a mangled hour format code.
- Tests: 35 unit tests (new for search), run in CI. The four `pr_deps` tests that needed the review page engine are not lifted.

## 2026-10-28 (v1.44.0, ops center modules with estate facts as parameters)

Tenth piece of the ops center lift (opscenter/DESIGN.md section 12.8). Opt in: no rule is added and nothing a consumer
runs today changes.

- Design: section 12.8 lists the parameters, defaults and meaning for the five modules that named estate repositories
  or files: `cron_pulse`, `link_health`, `runbook_releases`, `desktop_pool` and `publish_mode`. No default names an
  estate.
- Code: `server/modules/cron_pulse.py` (repos and the branch key are parameters), `link_health.py` (the catalog is the
  consumer's file; the edit pull request has no `--no-verify` and an optional changelog tool), `runbook_releases.py`,
  `desktop_pool.py` and `engine/publish_mode.py`, each with its tests (new for `desktop_pool`) and a fixture links
  catalog. Stdlib only, Python 3.9.
- Tests: 79 unit tests, run in CI.

## 2026-10-28 (v1.43.0, ops center lift status)

Design text only: no rule is added and no code changes. `opscenter/DESIGN.md` section 12.7 records, for each module of
12.3, whether it is lifted into the core (and where) or what it is waiting on. A full scan of `opscenter/` against the
placeholder verification patterns found no hit.

## 2026-10-28 (v1.42.0, ops center engine: board contract, handled match, first seen)

Ninth piece of the ops center lift (opscenter/DESIGN.md section 2.6 and 12.4). Opt in: no rule is added and nothing a
consumer runs today changes.

- Code in `opscenter/engine`: `contract.py` with `board.schema.json` (the item contract for the analysis job's one output
  file and the engine step that enforces it: a bad file is rejected, the last good file is restored, the streak feeds the
  wake gate's backoff), `handled.py` (a dismissed item stays dismissed until new source evidence; ignored forever never
  returns), `first_seen.py`, `applied_log.py` and `state_extract.py`. Stdlib only, Python 3.9.
- Tests: 37 unit tests (the contract tests are new; the handled and first seen tests are lifted with their fixtures
  rewritten to synthetic names), run in CI.
- Not lifted yet: routing, the bundle builder, `ref_status` and `publish_mode`, which are tied to named repositories and
  one docs home layout and need a parameter design first.

## 2026-10-28 (v1.41.0, ops center server modules: cache, alerts, tombstones, image watch, browser status)

Eighth piece of the ops center lift (opscenter/DESIGN.md section 12.3, items 12, 14, 16 and the shared helpers). Opt in:
no rule is added and nothing a consumer runs today changes.

- Code in `opscenter/server/modules`: `paths.py` (state, runtime and repo folders from environment variables, never a
  home path), `swr.py` (the stale while revalidate cache of section 2.4), `automation_actions.py` and `alerts.py` (one
  board item per failing scheduled job, closed by the next success), `review_acted.py` (tombstones for review actions),
  and the optional `image_watch.py` and `browser_status.py`. Estate names are environment variables with neutral
  defaults (`IMAGE_WATCH_REPO`, `BROWSER_LAUNCHER` and others, listed in the module headers).
- Tests: 67 unit tests (new for `swr`, `paths`, `browser_status` and `review_acted`; the rest lifted), run in CI.
- Left out for now: `cron_pulse`, `link_health`, `runbook_releases` and `desktop_pool`. Each is tied to two named
  repositories or an estate file (the links catalog, a privileged lane) and needs a parameter design first.

## 2026-10-28 (v1.40.0, ops center plan gate)

Seventh piece of the ops center lift (opscenter/DESIGN.md section 12.3, items 9 and 10). Opt in: no rule is added and
nothing a consumer runs today changes.

- Code: `opscenter/lanes/tfplan_gate.py` with `tfplan-gate.sh` and `tfplan-fastpass.sh`, the infrastructure plan gate
  of the gated deploys lane. Ordinary pull request plans waiting on the plan environment are approved; pull requests
  that change how the pipeline works are held in a queue for the owner (workflow code, the owners file, the exclusions
  list, plan-time code or network constructs, provider and backend changes, with narrow rules that release a hold only
  when the change is provably inert); superseded runs are cancelled; an approval carries to a later head whose held
  content is identical; any code host error fails closed with a health counter and backoff. The repo, environment name,
  owner login and paths are `TFGATE_*` environment variables. `signoff_store.py` is the reference sign-off store, and
  `set_signoff_store` and `set_privileged_gate` are the plug-in seams for the review engine's own store and the
  privileged lane.
- Tests: 298 synthetic checks run under unittest in CI (`tfplan_gate_test.py`) and 9 for the store.
- Not lifted: the privileged plan lane (governance, identity and destroy plans) and the plan card's decide and
  Approve and merge helper, which are not in the handoff snapshot; the gate runs with the lane off until one is plugged in.

## 2026-10-28 (v1.39.0, ops center wake gates)

Sixth piece of the ops center lift (opscenter/DESIGN.md section 12.3, items 21, 22 and 24). Opt in: no rule is added
and nothing a consumer runs today changes.

- Code: `opscenter/gates/gatelib.py` (the wake gate contract in one place: silent or wake, exit 0 always, failure
  backoff through a health file, the accumulate and drain model for inbound monitors, an inbound files store hook)
  and four gates built on it: `cron_catalog_gate.py`, `proposal_rewrite_gate.py`, `sprint_close_gate.py` and
  `plans_reconcile_gate.py`. Every path, tool, port and issue type is an environment variable (listed in
  `opscenter/gates/README.md`); the proposals file is `docs-proposals.json`. Stdlib only, Python 3.9.
- Tests: 51 unit tests with fake scanners and trackers, run in CI by `tests/test_opscenter_lanes.py`.
- Not lifted: the scanners and catalog tool the gates call (slot code), and the two inbound monitor gates that
  depend on a mail and chat scorer tuned to one estate's vendors; the accumulate and drain model they use is in
  `gatelib.py`.

## 2026-10-28 (v1.38.0, ops center own pull request lane read model and decision cards)

Fifth piece of the ops center lift (opscenter/DESIGN.md section 12.3, item 3). Opt in: no rule is added and nothing
a consumer runs today changes.

- Code: `opscenter/server/modules/own_lane.py` reads each review lane's own pull request state (fresh or stale,
  the lane's record for a head, the held rules and which a sign-off covers, what auto-fix is doing: running, deferred,
  waiting on other pull requests, gave up with a decision, re-armed) and never writes. Lane state files live under
  `OPSCENTER_LANE_STATE_DIR/<lane>/own-pr-merge.json`, one lane can be pointed elsewhere with `register`, and the
  runtime slot's session reader is an argument. `decision_cards.py` is the one writer of the lane's direction and
  sign-off files: a click on an option is a sign-off for that head only (fix records a direction, hold adds the
  `do-not-merge` label, override applies the override label, posts the prepared triage reply with the marker naming
  every high and blocking id, and records the sign-off for exactly the rules the card names; a delete rule is never
  signed off by a click, and a reply that names tooling, is not ASCII or has a semicolon is never posted).
- Tests: 32 unit tests (the source had none), run in CI by `tests/test_opscenter_lanes.py`.

## 2026-10-28 (v1.37.0, ops center dark launches)

Fourth piece of the ops center lift (opscenter/DESIGN.md section 12.3, item 11). Opt in: no rule is added and
nothing a consumer runs today changes.

- Code: `opscenter/server/modules/dark_launches.py`, the backend of the dark launch card. Acting automation ships with
  its switch (a code host variable) off and runs in report mode; Run dry run dispatches the workflow with its dry run
  input, Enable needs the typed variable name and a green dry run read live, Disable is always allowed, a failed read
  is `unknown` and never `off`, and every change is read back. Registry and append only log under the state dir.
- Tests: 27 unit tests with a stateful fake code host CLI, run in CI by `tests/test_opscenter_lanes.py`, which now
  also covers `opscenter/server/modules` and `opscenter/gates`.

## 2026-10-28 (v1.36.0, ops center change freeze gate)

Third piece of the ops center lift (opscenter/DESIGN.md section 12.3, item 8). Opt in: no rule is added and nothing
a consumer runs today changes.

- Code: `opscenter/lanes/freeze_gate.py` decides whether a pull request may merge now given the freeze windows the
  `freeze_source` slot writes. In a freeze, a pull request that changes a path that deploys on push to main is held;
  a quiet path merges. It fails closed: a missing or unreadable freeze file, an open ended window, a code host error
  and an empty path list are all HOLD. The deploy impact classification (deploy paths, client globs, quiet prefixes,
  suffixes and top folders) is data in the freeze file, the repo and file location are arguments, and the zone
  defaults to UTC.
- Tests: 18 unit tests and a fixture freeze file, run in CI with the other lane tests.

## 2026-10-28 (v1.35.0, ops center lane modules: maintenance windows, merge queue, run jobs)

Second piece of the ops center lift (opscenter/DESIGN.md section 12.3, items 1, 2, 6 and 24). Opt in: no rule is
added and nothing a consumer runs today changes.

- Code: `opscenter/lanes/maintenance_window.py` (downtime classifier, change class, DST safe window math,
  hold comment), `merge_queue.py` (enqueue and prove it entered the queue), `gh_run_jobs.py` (run jobs in pages
  of 50 with one retry) and `opscenter/testing/hermetic_home.py` (a throwaway HOME for tests). Stdlib only,
  Python 3.9. Change classes are `standard` and `restricted`; windows, zone and restricted systems are policy data.
- Tests: 70 unit tests beside the modules, run in CI by `tests/test_opscenter_lanes.py`, and a fixture policy.
- Not lifted yet, listed in `opscenter/lanes/README.md`: the review lane engine, own pull request lane and plan
  gate, which call these modules.

## 2026-10-28 (v1.34.0, ops center design: what the shell consumer runs today)

First piece of the ops center lift. Design text only: no rule is added and no code changes.

- `opscenter/DESIGN.md` section 12 records what the shell consumer's running ops center does, row by row
  against R1 to R9 and every design section (runs as designed, runs differently, not built), without
  weakening any existing section. It lists the 24 modules that run today and are not designed
  (review lane with downtime classification, maintenance windows, own pull request lane, own sync
  auto fix, core pull request lane, merge queue, queued docs approvals, change freeze, plan gate with a held
  queue, privileged apply review, dark launches, cron card map, builds, image watch and pool, runbook
  releases, browser status, model accounts and spend, sprint close and retro, 1:1 and yearly export, links
  check, knowledge proposals, plans reconcile, pull request dependencies and search, cron catalog and
  sitrep and hermetic test home), each with its state files, the slot or parameter it maps to and what
  turns it off. The differences the standard keeps are stated (no wildcard CORS, the envelope, the
  single writer, stdlib only, state outside the repo).
- Owner decision 7 (section 11): every module the shell consumer runs goes into the standard as it
  runs; a consumer leaves out only what it does not use. Section 9.2 points at section 12.

## 2026-10-28 (v1.33.0, shell API and gateway, sign-in and rights, build and deploy)

Third piece of the multi-module shell lift. Standards text only: no rule is added and no code changes.

- Standards: `web-shell-gateway.md` (the shell API's middleware order and route areas, the sign-in-only floor, the
  gateway token, the layout per tier and the call path), `web-shell-auth.md` (sign-in and rights are separate, PKCE,
  tokens go only to their own base URL, one scope per API and how a module gets its token, delegated-token and
  audience checks, the enforcement layers, the permission grammar, the wildcard and break-glass, how a caller's
  permissions are computed, registering a permission) and `web-shell-deploy.md` (one bundle and separate API
  pipelines, which change redeploys what, gates including the stale registry check, vendoring shared packages, the
  dev tier behind-main guard, fix-forward recovery). Each links the existing section where the core already
  states a rule (client runtime, API runtime, ci-cd-release, rbac) instead of repeating it.
- Documented exceptions: `web-shell.md` section 11 lists where a shell may differ (its own generator, global keyframe
  names, the console as the hub, per-module marks and the hand-held lists for adding a module), and
  `web-shell-deploy.md` records a forward-only shell as an exception to the rollback workflow.
- `web-shell.md` and the README link the three documents.

## 2026-10-28 (v1.32.0, shell shared packages: module contract validator and RBAC core)

Second piece of the multi-module shell lift. Opt in: no rule is added, nothing a consumer runs today changes.

- Code: `shell-packages/console-modules/` (`validateManifest`, `validateRegistry`, peer and permission-source
  helpers, `canOpen`, `autoDescription`) and `shell-packages/rbac/` (accessible tabs, the grant ceiling,
  assignable roles, view-as, client access helpers, retired-id stripping). Plain ESM with `.d.ts` files, no
  runtime dependency, no build step.
- Standards: `standards/web-shell-packages.md` says what each shell package owns, how a shell takes the code, and
  where the core already states the client and server package rules. The `tab:` and `action:` grammar is recorded
  as a documented exception next to the `tools.` and `hub.` grammar in `rbac.md`, never a failure. `web-shell.md`
  links it.
- Not lifted yet, listed in the document: the client and server packages as code (the rules are in
  `web-client-runtime.md` and `web-api-runtime.md`) and the admin layout merge, which waits on the ops center.
- Tests: `kit/tests/shell-console-modules.test.ts` and `kit/tests/shell-rbac.test.ts`. The kit workflow now also
  runs on changes under `shell-packages/` and the manifest fixtures.

## 2026-10-28 (v1.31.0, shell module manifest schema)

First piece of the multi-module shell lift. Nothing here is mandatory: no rule is added, and a consumer that
uses none of it is unchanged.

- Standards: `standards/web-shell-manifest.md` documents the per-module `console.module.json` a multi-module shell
  reads: every key with its rule, the defaults the shell applies at read time, the checks a schema cannot make
  (declared groups, unique routes, `permissionSource` and peer permission ids) and a full example. Unknown keys are
  allowed at every level.
- Schema: `standards/schemas/console.module.schema.json` (JSON Schema draft 2020-12) for that file.
- Documented exception: a host that declares its tools in a static typed array in code instead of one JSON file per
  module keeps its shape. The document maps the fields of such a manifest onto the JSON shape and names what has no
  equivalent (a scoped visibility function, a per-tool status, a per-link preview flag); that is recorded as an
  exception, never a failure.
- `web-shell.md` section 3 links the document. The generator needs no change: the shell keys pass as `--allow-keys`
  host extensions and `brand` as `--extra-accents`.
- Tests: `tests/test_console_module_schema.py` (fixtures valid, unknown keys pass, 24 rejected mutations, run with a
  stdlib validator because CI has no `jsonschema`) and `kit/tests/console-manifest.test.ts` (the fixtures through the
  real generator with those flags, and the staleness check). `check-token-names.py` lists `--allow-keys` and
  `--validate-with` as command-line flags.

## 2026-10-28 (v1.30.12, search focus glow exactly as before)

- Kit: the search field focus is `0 0 0 3px var(--accent-glow)` again, as it was before v1.30.0. The always-on `--focus-ring`
  is gone from it, so a pointer focus looks as it did. The ring shows only when the focus is a keyboard focus
  (`:focus-visible`). Changes every filter field that uses `SearchField`.

## 2026-10-28 (v1.30.11, stray file removed)

- Removed `CHANGELOG.md-e`, a backup file a BSD `sed -i` left at the repo root in v1.29.0. Nothing read it.

## 2026-10-27 (v1.30.10, page help, Stepper and Timeline)

Every part here is off by default or inert until an app uses it, so a consumer that uses none of them renders exactly
as before.

- Kit, page help: `usePageHelp({ title, summary, steps, terms, links })`, `HelpProvider`, `useHelp`, `HelpButton`
  (the `Header` shows it while a page has help and the shell mounts the drawer, `help={false}` hides it) and
  `HelpDrawer`. `AppShell` mounts the state and the drawer when given `helpDrawer` (default false, so without it
  `usePageHelp` registers nothing and no Help button shows). `useHelpPaletteItems()` returns the page and its
  words as `CommandPalette` items. A palette mounted outside the shell needs `GlossaryProvider` and
  `HelpProvider pathname` above both.
- Kit, process and history: `Stepper` (steps in the state `done`, `current`, `upcoming`, `failed` or `waiting`,
  each with `detail`, `meta`, an `actions` slot and a `waitingOn` line, the state said by the marker shape and a
  screen reader word) and `Timeline` (time, actor with `actorTip`, one sentence, a source chip and a link). Both
  connector lines are marked `edge-ok`: they are data (an order), not an accent. Neither has a transition or an
  animation, so nothing in them ignores `prefers-reduced-motion`.
- Standards: `web-ui.md` section 27 grows to eight rules, with `web-ui.27.4` to `web-ui.27.7` new: the first use of a domain
  term is a `Term`, a timestamp is relative with the absolute time in the tip, a person is shown by name, and a tip
  never holds the only copy of something needed to act. The tip length rule moves from `27.4` to `web-ui.27.8` and
  says a tip is never over 200 characters. The Header section points at the section. The section and rule numbers are
  provisional. The shared core-practices skill is regenerated.
- UI lint: UI013 now cites rule 27.8 and flags a literal `data-tip`, `tip` or `disabledReason` over 200 characters
  or in three or more sentences.
- Tests and gallery: kit tests `help-drawer` and `help-process` (with a check that the Stepper and Timeline styles hold no
  transition or animation), the page help case in the axe composite, and gallery specimens `page-help`, `stepper`
  and `timeline` with visual baselines.

## 2026-10-27 (v1.30.9, the tip layer: tips that show, disabled reasons, glossary terms, InfoTip and When)

Every part below is off by default or inert until an app uses it, so a consumer that uses none of them
renders exactly as before.

- Kit, the tip layer: `AppShell` takes `tooltipLayer` (default false). When set it mounts `TooltipLayer`, so
  `data-tip` on a kit `Button`, the feed strip or the launcher shows with no wiring and a native `title` gets the kit
  tip. The layer is a singleton: a second mount (an app that still mounts its own) draws nothing, so a tip never shows
  twice. New `useTip(text, side)` returns the `data-tip` props plus a hidden description wired with
  `aria-describedby`, because the layer's tip is hidden from assistive technology. New `devWarn` in `lib/env`
  (development only, once per key).
- Kit, reasons and marks: `Button` and `IconButton` take `disabledReason`: `aria-disabled` instead of `disabled`, so
  the button stays focusable, a click and a form submit do nothing, and the reason is its tip and description
  (`loading` wins). `Modal` `primaryAction.disabledReason` does the same. `Badge` and `StatusDot` take `tip` and
  `tipSide` (a marked badge or dot is focusable, and a bare dot takes its tip as its name). The hover, active and
  disabled selectors for a button treat `aria-disabled` like `:disabled` through a zero-specificity guard, so no
  existing selector changes its result.
- Kit, words and times: `GlossaryProvider` and `Term` (`{ id: { term, short, long?, href? } }`, a dotted underline,
  keyboard focusable, the short text as the tip, an unknown id renders plain text and warns in development only),
  `AppShell glossary` (default none), `InfoTip` (an info button with an accessible name whose click opens a popover
  with the long text and a link, on `HelpLink`), `When` (relative text with the absolute date, time and zone as the
  tip, a `timeZone` prop, one shared interval on `CLOCK_TICK` through `lib/clock`) with `formatWhen` and
  `formatWhenAbsolute`. `RelativeTime` stays.
- Kit, existing parts: the kit's own icon-only buttons (announcement close, build card, toast close, search clear,
  header menu) carry `data-tip` as well as `aria-label`. The tip shows only where a tip layer is mounted, so nothing
  changes for an app without one.
- Kit, visible cues: `StatTile` and `Stat` show an info icon beside the label when `tip` is given (`Stat` also takes an
  `info` node, which wins), and `CardHead` takes `info` (a string or a node) and shows the same icon beside the
  title. The icon is an `InfoTip`: the tip on hover or focus, the same text in a popover on click. With no `tip` or
  `info` the markup is the same as before. A `StatTile` or `Stat` that has `onClick` keeps the icon in its corner,
  outside the button, so a button never holds a button. The glossary underline at rest is 2px dotted in
  `--text-secondary`, and goes to `--text-primary` on hover and focus. `StatTile` already took `tip`, so it shows the icon
  only where a tip layer is mounted (new `useTipLayerMounted`). Without one a `StatTile` that passes `tip` keeps its
  `data-tip` and shows no icon, as before.
- Standards: new `web-ui.md` section 27, "The help layer", with four rules registered as `web-ui.27.1` to
  `web-ui.27.4` (an icon-only control has a name and a tip, a disabled control says why, a status says what it
  means, a tip is one or two short sentences). The Tooltips, Buttons, Badges and Shell sections point at it. The
  section and rule numbers are provisional. The shared core-practices skill is regenerated.
- UI lint: three new rules. UI011 flags a kit `Button` or `IconButton` with `disabled` and no `disabledReason`
  (27.2), UI012 flags a `button`, an `a` or a kit `Button` that holds only an icon and lacks `aria-label` or a tip
  (27.1), UI013 flags a literal `data-tip`, `tip` or `disabledReason` over 200 characters or in three or more
  sentences (27.4).
- Tests and gallery: kit tests `tooltip-shell`, `help-tips`, `help-time` and `help-cues`, the python lint tests in
  `tests/test_ui_lint_help_layer.py`, the lint fixtures, and gallery specimens `tips` (with the cues) and `when` with visual
  baselines.

## 2026-10-27 (v1.30.8, retrying merge)

- Section 7.2 of `opscenter/DESIGN.md` carries a retrying merge (parameters `automerge.merge_attempts` 3 and `automerge.merge_pause_s` 10, listed in section 6). `templates/overlay/scripts/merge-pr.py` implements it for the final merge call and takes the two values as `--attempts` and `--pause`. A transient failure (dropped connection, timeout, 5xx) is retried in this order: sleep, read the pull request state and head, merge. Every retry passes `--match-head-commit` with the head just read, even when the caller passed none. An already merged pull request is a success, a closed one or one whose head moved stops the retry, and a refusal that is not transient is never retried. The retry claims only an open state and an unchanged head and does not read the required runs again, because the code host refuses a merge while a required check is not green. Tests in `tests/test_core_ci.py`.

## 2026-10-27 (v1.30.7, adopt with a linked path)

- Design only. `opscenter/DESIGN.md` section 8.1 step 2: `--ops-center PATH` accepts the repo root, the app folder or a symbolic link to either. `adopt` resolves the link to the git top level, refuses a path outside any git repo or without an ops center app (the message names the resolved path), records the resolved top level as the consumer entry's `path`, prints both paths in the dry run, never changes the link, and takes a live deployed checkout without switching its branch or editing its working tree (the sync lands in a separate worktree by pull request). The R9 acceptance row in section 9.2 gains the linked path cases.

## 2026-10-27 (v1.30.6, deploy health probe and companions)

- Design only. `opscenter/DESIGN.md` section 7.1: the deploy contract defines a health probe (`deploy.health_path`, default `/api/health`, must report the target commit within `deploy.health_timeout_s` and pass the conformance check) and a list of companion paths (`deploy.companions`) installed into the agent home only after the probe passes. Both apply to the `copy` strategy as well as `checkout`, and the `checkout` rollback now states that a failure of the build, the restart or the probe each triggers it. A companion whose destination differs from both the previous and the target commit's file is local drift, is left in place and raises one board item. Both parameters are listed in section 6, and the R8 acceptance in section 9.2 covers the probe path, the companion rules and both strategies.

## 2026-10-27 (v1.30.5, own PR lane)

- Design only. `opscenter/DESIGN.md` section 5.3: the `review_lanes` manifest gains the optional `own_pr_lane` field beside `engine_check`, with the policy reference, what the core shows on the lane page (policy as read, open own pull requests with the policy's decision, last decisions), and the rule that the read never writes and the merge is a writer operation pinned to the head seen.

## 2026-10-27 (v1.30.4, gated deploy verbs)

- Design only. `opscenter/DESIGN.md` section 5.3: the `gated_deploys` slot lists the verbs it needs beyond approve, reject and retry (`override_window`, `delete_release`, `accept_risk`, `decide_fix`) in a table with direction and the extra rule for each. Every verb in the table is a writer operation and a declared capability, a delete is default deny with its own rule, and accepting a risk is an owner decision only. Triage is a state-only change with no outward effect, so it is not a verb of the slot and not a writer operation.

## 2026-10-27 (v1.30.3, model call clarification)

- Design only. `opscenter/DESIGN.md` section 2.6 (untrusted input) now states the owner's decision on the analyzer model call. The rule is a no-tools subprocess through `model.cmd`. A consumer whose analyzer is an agent job declares the exception with `model.mode = agent_job` plus a `reason`, under four conditions: a post-validation step (a board refresh) may run at the end of the job only through the engine's validation entry point, a rebuild fallback inside the job is allowed only when it calls the same builder the gate uses, the engine validates the item file against the item contract before the routing filter runs, and the `reason` states that the tool policy is the prompt and not a technical limit. The job reads the bundle the gate wrote and writes the item file, and nothing it runs afterwards reaches the board except through the engine's validation. Section 6 lists `model.mode` as decided, and section 11 records the decision as item 6.

## 2026-10-27 (v1.30.2, ops center design, heartbeats from the runtime job list)

- `opscenter/DESIGN.md` sections 2.7, 5.3, 6 and the R5 row: job liveness can be read from the
  runtime slot's own record of each run through a read only `jobs.last_runs()` method (last start,
  last end, exit status, bounded output tail), as well as from a heartbeat line the job writes.
  Parameter `heartbeats.sources` picks the sources and defaults to the lines only. The newer entry
  wins when both are on. The section gives the acceptance test.

## 2026-10-27 (v1.30.1, ops center design, analyzer ambient age and hash exclusion)

- `opscenter/DESIGN.md` sections 2.6, 6 and the R5 row: two optional cuts on the analyzer's change
  test. `analyzer.ambient_max_age_s` holds a wake caused only by ambient candidates (addressed
  `none`) until the last run is that old. `analyzer.hash_exclude` leaves listed fields and
  senders (including the owner's own messages) out of the bundle hash. Both are off by default, so
  the gate is unchanged until a consumer sets them. The section gives the acceptance test.

## 2026-10-27 (v1.30.0, glow restored for three named uses)

- Kit: the search field focus ring glow and the progress bar fill glow are back, as they shipped before v1.28.2.
  The search field keeps the visible `--focus-ring` alongside the glow, so keyboard focus stays clear in both
  themes. The meter fill and flow graph node glows stay removed, and the status dot ring stays removed.
- Rule `web-ui.0.3` now lists its allowed uses by name and stays closed to any other glow: hero stat tiles, the
  active nav marker, selected cards, chart bars, the search field focus ring glow, the progress bar fill glow and
  the brand mark glow. The brand mark glow is the art mark glow layer (`.art-mark .am-glow`); the plain
  `.sidebar-brand-mark` tile has no glow and none was added.
- `tests/test_kit_glow.py` allows the two restored selectors and checks the meter fill stays flat.

## 2026-10-27 (v1.29.3, a rule carries a test and a review together)

- `standards-local/proofs.json`: a rule's value may be a list of records, so a test (or ci) proof and a
  dated `review` record sit on the same rule and the rule stays `proved` instead of dropping to
  `attested`. The single-object form is unchanged. A review beside a test is a companion and is not held
  to the "weaker than the rule's check" limit; an expired or broken review is a problem line and the test
  still counts; a malformed list entry is a problem line naming its place (`rule[1]`); an empty list is a
  problem. The reserved keys are untouched.
- New optional registry field `requires_review: true`: such a rule with a test alone reads `unverified`
  with a note until a current review is also recorded. No rule carries it yet, so nothing changes for a
  consumer that changes nothing.
- CONSUMING.md documents the list form with a neutral example and the reporting table.

## 2026-10-27 (v1.29.2, ops center design, api backed docs home)

- `opscenter/DESIGN.md` sections 5.2, 5.3, 6 and the R6 row: the `docs_home` reference adapter gains
  an `api` variant for a docs home that is not a git repo. Every write passes a scope proof against
  the allowed roots (`docs.allowed_roots`), deletes are refused, the body hash is checked and the
  page is read back. Parameter `docs.adapter` picks the variant (`git` stays the default). The
  section gives the acceptance test.

## 2026-10-27 (v1.29.1, ops center design, writer rule live switch)

- `opscenter/DESIGN.md` sections 2.5, 4.2, 6 and the R4 row: a "Writer rules" card on the Core page
  lists every writer rule and offers dry run, enable and disable. Enable needs a dry run finished
  after the rule last changed that replayed at least one operation with no refused step (an empty
  dry run never qualifies), plus a typed confirm. Section 4.4 lists the typed confirm format
  `<scope>.<action> live`. Disable is always one
  click. The flag lives in a `kv` state file and overrides the parameter at runtime. The section
  gives the acceptance test.

## 2026-10-27 (v1.29.0, six consumer gaps: latest by semver, gate ordering, workflow collisions, UI stage, scanner allowlist, ASCII ignore)

- `sync-core.py latest` and `update-core.py` resolve the highest strict `vX.Y.Z` tag by semantic version,
  read with plain git (gh's tag listing only as the fallback). The tag gh flags as the latest release is no
  longer used, because it follows creation order and an old release could win. A named `CORE_CHECKOUT`
  lists its own tags. An explicit tag needs only `CORE_REPO`; `CORE_CHECKOUT` is optional and, when set alone,
  the core's name is read from that clone's `origin`.
- The `REQUIRED_CHECKS` rewrite runs only when the default branch already defines `core-checks`, or has no
  gate workflow yet. Otherwise the sync prints the exact replacement line and the ordering rule and leaves
  the file unchanged (`core-ci.py required-checks --fix --no-write`).
- A workflow with a template's name that is not core-managed (no `# core-managed` marker, not an older synced
  copy) is never overwritten: the template is written as `<name>.core-new` with a diff command, and
  `sync-core.py --strict` (or `CORE_SYNC_STRICT=1`) exits 1. The templates carry the marker.
- New parameter `UI adoption stage` (`none`, `partial`, `adopted`): with `none` or `partial` the drift
  workflow's `core-status.py --require-ui-adopted` step reports N/A instead of failing. Empty keeps the
  current behavior.
- New `## ascii_ignore` table in `standards-local/parameters.md` (Path, Reason): listed paths are skipped by
  the ASCII check and printed every run; a row without a reason fails; script and XAML files cannot be listed.
  Nothing declared, nothing changes.
- CONSUMING.md and the overlay README document the new-repo traps, the ASCII order (escapes, a time-boxed
  exception, `ascii_ignore`) and a ready-to-paste gitleaks allowlist for token files, with notes for other
  scanners. The core's own secret scan is unchanged.

## 2026-10-27 (v1.28.2, the kit drops the glow outside the four allowed uses)

- Kit fix (web-ui.0.3, one glow recipe): consumers see the progress bar, the meter fill and the search field focus
  ring lose the glow. The search field focus now uses the standard `--focus-ring`, and the progress and meter
  fills are flat with the same hue and size. Flow graph nodes and node icons with a hue lose their idle glow
  (the selected node keeps its ring). The stat tile, selected cards, the active nav marker and chart bars are
  unchanged. The sidebar brand mark in the kit stylesheet never carried a glow.
- New `tests/test_kit_glow.py` fails if a glow token, text-shadow or coloured blurred shadow appears in the kit
  stylesheets outside the allowed selectors.
- `standards/web-build.md` notes that two test files that each start a dev server need separate dependency caches
  with the dependency scan disabled.

## 2026-10-27 (v1.28.1, ops center design, state writer command line)

- `opscenter/DESIGN.md` sections 1.1, 2.1, 3.2 and the R3 row: `state.py` is callable outside the
  server. It gains a command line entry (`append`, `replace`, `update`, `read`) that takes the same
  lock, validates against the file's schema and stamps the same header. A write names its writer
  and is refused when the name is not the file's declared writer (for a ledger, the declared
  writer is its producer or its drainer). The R3 row is repaired as a single line. The section
  gives the exit statuses and the acceptance test.

## 2026-10-27 (v1.28.0, a consumer declares which rules do not apply, and opscenter/applicability.json)

- `standards-local/proofs.json` takes a reserved `$not_applicable` list: `{rule, reason, date, reviewed_by,
  until?}`, where `rule` is a rule id or a group prefix (whole dotted segments, so `rbac` covers `rbac.*`). A
  covered rule that would read `unverified` reads `not_applicable` with the reason, apart from `waived` and
  `excepted`; a rule with a result or a proof keeps its status. The report lists every entry (`N/A` lines,
  `not_applicable_declared` in `--json`). `core-status.py --ci` exits 1 for an entry with no reason,
  `reviewed_by` or date, one that has expired, one matching no rule, or one covering a protected rule. A
  consumer that declares nothing sees no change.
- Guard: no entry may cover `secrets-and-credentials` or `automation-safety` rules unless the registry marks
  the rule `applicable_optional: true`. CONSUMING.md section 8 has the format and how it differs from a
  waiver and an exception.
- `opscenter/applicability.json` is the published list of `standards/rules.json` rule ids that apply to an ops
  center, so both consumers' ops center reports compute against the same applicable set. It ships empty: a rule
  is added when the owner decides it applies, and none has been decided yet.
- `check-rules.py` reads it and fails when the file is missing or malformed, or lists an id that is not in
  `rules.json` (or lists one twice). Ops center prerequisite P3.

## 2026-10-27 (v1.27.9, four narrow rule amendments)

- `web-ui.20`: announcements are required only for an app with more than one audience; a single-audience
  app does not owe them (rule text, acceptance and section 20).
- `identity-and-people-data.1.2`: the team table is keyed by any stable key the directory supplies; a rename
  or reorganisation never orphaning history stays the acceptance.
- `identity-and-people-data.1.1`: a fallback copy of the last directory pull is allowed when read only on a
  failed pull and marked stale on screen; the directory pull wins on success and no copy is hand-edited.
- `web-client-runtime.3.3`: a page poll interval meets the rule when every cached read is refreshed at least
  that often; no cached value lives forever.
- `CONSUMING.md`: a rule whose proof only checks that a risk owner and decision record are named also needs
  a dated `review` record from the accountable owner.

## 2026-10-27 (v1.27.8, ops center design, ledger producer and drainer)

- `opscenter/DESIGN.md` sections 3.1, 3.2 and the R3 row: the `ledger` kind may declare one
  producer and one drainer instead of a single writer. The producer appends and never changes a
  record. The drainer changes only the marker fields a record declares and never appends or
  removes. The producer is the only role that prunes, by a retention pass that expires a drained
  record older than `analyzer.spool_days` and never one still `new`. The R3 row is repaired as a
  single line. Every other kind keeps exactly one writer. The section gives the acceptance test and
  the conformance rule.

## 2026-10-27 (v1.27.7, checker precision: secret names in argv, merge prose)

- `scripting-python.1.3` (RC017): a secret NAME is not the secret. An argument after `-n`, `--name`,
  `--secret-name` or `--secret_name`, or one ending `.name`, `_name` or `_id`, no longer fails. An f-string is
  tested per interpolated expression, so `f"origin/main:{SECRETS_PATH}"` passes while `str(api_token)` and
  `f"{api_token}"` still fail.
- `pr-review-and-merge.1.6` (RC002): prose is not a merge command. Python docstrings and standalone string
  statements are skipped (read with `ast`), and adjacent string literals count as one string. A real
  `["gh", "pr", "merge", ...]` argv or `gh pr merge` line without a head pin still fails.

## 2026-10-27 (v1.27.6, consumer report fixes: gate rename, sweep lockfile, merge sha, report issue)

- Gate rename deadlock: `core-ci.py required-checks --fix` now rewrites a `REQUIRED_CHECKS` list in a gate
  workflow (one-line and block forms; quoting, separator and own checks kept) and, when it cannot edit the
  value safely, prints the exact replacement line with its file and line number. `--lists-only` checks only
  a workflow list, needs no remote read and skips a ruleset-gated repo. `sync-core.py` applies the rewrite in
  the sync pull request and prints the ordering rule (a newly required job must exist on the default branch
  before the gate lists it). `core-ci.yml` (template and reusable) gains the step `core-required-checks`,
  which exits non-zero on a mismatch so a sync pull request fails before merge.
- New `core-ci.py required-names` and the template `templates/overlay/.github/workflows/automerge.yml`: the
  gate reads the required core job names from the synced `core-ci.yml`, so a rename reaches it in the same
  sync. A workflow that calls `required-names` counts as requiring every core-ci job. The template is
  copied once, not synced. CONSUMING.md section 13 documents the bootstrap (merge the fix pull request once
  by hand, squash, pinned to the reviewed head sha) and the ordering rule.
- `ci-cd-release.2.1` weekly lint sweep: the install step looks for a lockfile in the app directory: the new
  parameters row "App directory", else the root, else the first folder one level down that tracks one. The
  install and the sweep command run there (`app_dir` and `sweep_web` params). `lint-sweep.yml` stays
  core-managed, so a consumer needs no local edit.
- `pr-review-and-merge.1.6` (RC002): the checker reads the whole merge call statement (continuation lines
  and the neighbouring body construction), so a head sha passed through a jq-built body on another line is
  accepted. The rule text now says the sha must be in the merge call statement.
- Docs: `hermes/sync_skills.py` steps now show the required `--dest` argument.
- Hermes nightly report: the report issue is found by the configured number (`report_issue` in
  `consumer.json` or `CORE_REPORT_ISSUE`), then the search, then the REST issues listing (no search index)
  filtered to this account, so a search lag or a missed filter no longer opens a second "Consumer report:
  candidates for the core" issue next to the existing one.

## 2026-10-27 (v1.27.5, repo-check false positives and kit capped table)

- `repo_checks.py` RC012: the import-name to distribution map gains `docx` (`python-docx`), `pptx`, `fitz`,
  `zmq`, `nacl`, `dns`, `grpc`, `slugify`, `websocket`, `socketio`, `engineio`, `bson`, `mysqldb`,
  `faiss`, `gi`, `cairo`, `bluetooth`, `jenkins`, `ruamel`, `snappy`, `wx`, `xlib` and `pythonjsonlogger`.
- RC017 (`scripting-python.1.3`): simple wrapper calls (`str()`, `Path()`, `os.fspath()`, `os.path.join()`) are
  unwrapped before the safe-suffix test, so `str(SECRETS_SRC)` passes; `src` is a safe suffix. A wrapped bare
  secret name still fails.
- RC002 (`pr-review-and-merge.1.6`) and every check that skips tests: the test-path classifier now treats
  `test_*.py`, `*_test.py` and `conftest.py` as tests (it already covered `test/` and `tests/` folders).
- Kit: `.table-wrap[data-capped]` no longer sets `min-height: 16rem`, so a short capped table has no blank
  space under it; the cap stays through `max-height`. Docs and the gallery note follow. Comments no longer name
  the UI standard by rule number.

## 2026-10-26 (v1.27.4, four doc contradictions fixed)

- Docs only. `CONTRIBUTING.md`: the rebase instruction is replaced by the core's rule (never rebase; merge
  `FETCH_HEAD` after `git fetch origin main`, and renumber the changelog top entry above the latest tag when
  another change took the number); the references to a provenance directory that does not exist are removed
  (provenance stays with the contributing account and the pull request description states adopt, adapt or
  reject); the pre-commit hook description now lists everything the hook runs; `--force-with-lease` advice
  removed. `hermes/README.md` follows ("merge rule").
- `templates/overlay/README.md` and `standards/ci-cd-release.md`: a pull request title or body edit runs every
  check (it is a pull request event), not two. `templates/overlay/README.md`: `core-ci.yml` and
  `lint-sweep.yml` are refreshed by every sync, which keeps the `OVERLAY` value, the overlay path prefix,
  lines marked `core-sync: keep` and a `schedule:` block; the runner is set with the `CORE_CI_RUNNER`
  repository variable; the "copy it again" notes for older workflow changes now say a sync refreshes the file.

## 2026-10-26 (v1.27.3, README and CONSUMING brought current)

- Docs only. `README.md` stays the overview and `CONSUMING.md` is the how-to for every channel; nothing is
  duplicated between them.
- `CONSUMING.md`: a channels table (overlay sync with `core-update.yml` and `standards.lock`, the opt-in
  reusable workflow `core-ci-reusable.yml` and its check `core-checks / core-checks`, agent skills through the
  nightly); the `--ui OWNER/REPO[=MODE:PATH]` syntax fixed (it was written with colons); the `pin-file` way and
  the `report_repo` key added; the `CORE_REPO` repository variable named; the reusable workflow's trigger
  behaviour corrected (an edit runs every check); the hand-made tag step removed.
- New sections 8 to 13: the eight statuses (pass, proved, attested, waived, not_applicable, excepted,
  unverified, fail) and exactly how `standards-local/proofs.json` records each, the `core-rule: <id>` tag and
  `PROOF_TAG_ENFORCED`, the nine kit-test rules that read `not_applicable` without UI adoption, RC001 to
  RC022 with how to run `repo_checks.py`, the UI lint config (`data_palettes`, neutral hairlines), the
  scrolling rule and its kit classes (`page-scroll`, `Table` `capped`, `LaneBoard` `fit`), automatic releases
  and how the version is assigned at merge, reporting and contributing, the update flow for an account with
  only the public docs, and what READY means with troubleshooting (a cancelled check, Python 3.9).
- `README.md`: five ways (`pin-file` added) and the three channels; layout and standards tables brought in
  line with the tree (`ingest/` removed, `opscenter/`, `claude/`, `skills/`, `tests/` and the workflows added;
  `web-shell.md` and `hermes.md` listed); the status and proof text now points at CONSUMING; the day-one
  steps name `CORE_REPO` and no longer require `gh` or an invitation; the version example reads from the
  latest release; versioning describes automatic releases; the checks list matches `checks.yml`; the kit
  gallery is no longer described as private.

## 2026-10-26 (v1.27.2, RC012 lock files and import aliases)

- `repo_checks.py` RC012 accepts a pip-tools hashed file (`pip-compile --generate-hashes` output named
  `requirements*.txt`, `constraints*.txt` or `*.lock.txt`) as a lock file for the project it sits beside, or in its
  `requirements/` or `locks/` subdirectory. Every requirement line in the file must carry a `--hash=sha256:`, so a
  plain or partly hashed file is still not a lock. A generated hashed requirements file no longer needs reason
  comments.
- The import-to-distribution table gains `googleapiclient`, `google_auth_oauthlib`, `google_auth_httplib2`,
  `oauth2client`, `httplib2`, `google.protobuf` (to `protobuf`), `markdown`, `magic`, `Crypto`, `ldap`,
  `pkg_resources`, `mpl_toolkits` and `skimage`; the `google-*` family still covers `google.auth`,
  `google.oauth2` and `google.cloud.*`. A truly undeclared import still fails.
- Tests cover each case.

## 2026-10-26 (v1.27.1, RC012 false positives)

- `repo_checks.py` RC012 (every import outside the standard library is pinned) no longer reports a declared
  dependency as missing in three cases. A requirements line is skipped only when it is a real URL, `git+`, `-e`,
  `-r` or option line, so a package whose name starts with those letters (`httpx`) counts as declared. The
  `pyproject.toml` dependency arrays are parsed properly (`tomllib` on Python 3.11+, a Python 3.9 compatible
  fallback that handles extras brackets, quotes, comments and multiline arrays), so an entry such as
  `uvicorn[standard]>=0.30` no longer hides every dependency after it; `project.optional-dependencies` and
  `dependency-groups` are read too. The import-to-distribution alias table gains the `pywin32` modules, `usb`
  to `pyusb` and the `google-*` family, matched case-insensitively with `-`, `_` and `.` normalised. An import
  whose distribution is not declared still fails.
- Tests cover each case and a genuinely undeclared import.

## 2026-10-26 (v1.27.0, proof batch 7: attested reviews and waivers)

- `core-status.py` reports two new statuses, counted apart in the summary and the human line: `attested` (a review
  rule with a valid dated `review` proof: a person looked, the record expires after `$max_review_age_days`) and
  `waived` (a valid `waiver` proof: `ref` to a record file, `date`, `reason` and `reviewed_by`; it sets a rule aside
  for that repo and expires like a review). `proved` now means a `ci` or `test` proof only. A waiver is never
  counted as proof and a broken, stale or reason-less one proves nothing. A review proof without `reviewed_by`
  adds a warning.
- Tests cover attested, waived and each way a waiver is rejected. `standards-local/proofs.json` and CONSUMING.md
  describe the four kinds.

## 2026-10-26 (v1.26.0, proof batch 6: a test proof must name its rule)

- `core-status.py` now checks that the test file a `standards-local/proofs.json` test proof points at carries the
  rule id (a comment such as `core-rule: web-ui.0.8`). Without it the proof still counts and the report gains a
  `warnings` entry (printed as WARNING); from the next release `PROOF_TAG_ENFORCED` turns the warning into a
  problem and the proof stops counting. A tag that is removed, or a test file that is replaced, now makes a proof
  fail instead of passing on file existence alone.
- Tests cover the warning, the tagged case and the enforced mode.

## 2026-10-26 (v1.25.0, proof batch 5: four more rules proved by kit tests)

- Four rules whose behaviour the kit already tests move to `core-ci` with that test as the command, each with
  `requires: ui-adoption` (pass for an app that adopts the kit whole, `not_applicable` otherwise): `web-ui.19`
  (rail state and pin persistence, `tests/shell.test.tsx`), `web-ui.24` (axe on the composite shell and each overlay
  in both themes, `tests/a11y.test.tsx`), `web-ui.26.1` (per-app dismissal keys, `tests/review-fixes.test.tsx`) and
  `web-shell.5` (module CSS scope, `tests/scope-css.test.ts`).
- Acceptance lines narrowed to what the kit test proves (statements unchanged): `web-ui.19` drops the browser
  check, `web-ui.24` covers the kit's composite and overlays rather than an app's routes, `web-ui.26.1` covers the
  storage key rather than the theme sharing, `web-shell.5` covers the selector scope.

## 2026-10-26 (v1.24.0, proof batch 4: web runtime and access rules)

- Four more `repo-check` rules: `web-client-runtime.4.1` (RC019, a bundled app has a bundle size budget check),
  `web-client-runtime.4.3` (RC020, a vite config sets `assetsInlineLimit`), `web-client-runtime.5.1` (RC021, an
  app's client code builds the bearer header in one file) and `rbac.3` (RC022, an app compares permissions by hand
  in one module only). RC021 and RC022 group files per app (`apps/<name>`, `packages/<name>`, `services/<name>`).
  Each has a failing and a passing fixture.
- Acceptance lines narrowed to what each check proves (statements unchanged): the entry chunk size itself
  (`4.1`) and the inline asset size in the built chunk (`4.3`) need a build and stay with the consumer's own
  build step; the checks prove the budget and the limit are configured.

## 2026-10-26 (v1.23.0, proof batch 3: web UI and build rules)

- Five more `repo-check` rules: `web-ui.9` (RC014, test suites run axe and cover both themes), `web-ui.25`
  (RC015, an app that mounts the app shell renders the build card), `web-build.8.1` (RC016, a verify script runs
  every check:* script and each typecheck, lint, build and test script the package defines), `scripting-python.1.3`
  (RC017, no secret-named value or flag in a subprocess argument list) and `web-client-runtime.4.2` (RC018, a vite
  config names its vendor chunks). Each has a failing and a passing fixture; the core passes them.
- Acceptance lines narrowed to what each check proves (statements unchanged): the log-redaction half of
  `scripting-python.1.3`, the route coverage of `web-ui.9` and the hash survival of `web-client-runtime.4.2` stay
  with review.

## 2026-10-26 (v1.22.0, proof batch 2: security, secrets and release rules)

- Three more `repo-check` rules: `secrets-and-credentials.1.4` (RC011, a checkout of another repository carries an
  ssh-key), `scripting-python.1.2` (RC012, every import outside the standard library is in a pinned requirements
  file with a reason comment, or in a declared dependency list with a lock file) and `ci-cd-release.6` (RC013, a
  stateful deploy workflow re-runs CI or waits on a CI job, and checks health afterwards; a static-site or Vercel-only
  deploy is carved out). Each has a failing and a passing fixture; the shipped overlay and the core pass them.
- Two rules bind to a job of the template workflow the repo already runs: `pr-review-and-merge.1.3` to
  `core-changelog` and `secrets-and-credentials.1.6` to `core-secret-scan`, both in `core-ci.yml`. Their acceptance
  lines now say what that job proves.
- Acceptance lines narrowed to what the check proves: the five rules above. Statements are unchanged.

## 2026-10-26 (v1.21.0, proof batch 1: ten rules get a static check, five a core test)

- New rule check kind `repo-check` and `scripts/repo_checks.py` (synced to every overlay). A repo check reads the
  repo's tracked files and returns findings; `core-status.py` runs the check of every `repo-check` rule and reports
  pass (no finding), fail (a finding) or excepted (an active exception names the rule), and `unverified` only when
  the check cannot run. A check passes when the repo holds nothing the rule governs and fails only on a violation
  (or, where the rule demands a thing, on its absence). A line with `core-exception: EXC-NNN` is skipped. Each
  check has a failing and a passing fixture in `tests/test_repo_checks.py`. `check-rules.py` binds every check to
  exactly one rule with the same ref and requires the rule's acceptance line to name it.
- Ten rules move from review or test to `repo-check`, and their acceptance line now says what the check proves:
  `automation-safety.1.9` (RC001, no kill by name or pattern), `pr-review-and-merge.1.6` (RC002, merge calls pass
  the head sha), `ci-cd-release.4` (RC003, no major auto-merge in a renovate config), `ci-cd-release.5` (RC004, a
  trusted-trigger workflow never checks out or runs pull request code), `web-api-runtime.3.3` (RC005, no platform
  CORS list in hosting or infrastructure config), `data-safety-sqlite.2.10` (RC006, a SQLite repo's deploy
  workflows queue and wait for a health endpoint that names the sha; a workflow that only publishes a static site or a Vercel app is carved out), `data-safety-sqlite.2.12` (RC007, no
  destructive migration and no NOT NULL column without a default), `identity-and-people-data.1.7` (RC008, fixture
  emails only on reserved test domains), `web-client-runtime.1.2` (RC009, the auth redirect handled in at most one
  non-test file), `ci-cd-release.9` (RC010, every secret a workflow reads is named in a documentation page).
- Five rules whose acceptance is a test the kit already ships move to `core-ci`, proved in the core before release
  by that test, and count as pass only for an app whose UI adoption is adopted (`check.requires` is `ui-adoption`);
  any other app reports `not_applicable`, a new status counted apart in the summary: `web-ui.0.8` (toast Undo), `web-ui.12` (theme init), `web-ui.18` (count-up), `web-ui.22`
  (changelog parser) and `web-shell.3` (generated registry). `check-rules.py` fails a `core-ci` command that
  names a kit test file that does not exist.
- The ops-center sync lane now merges its sync pull request with `--match-head-commit` on the commit it pushed.
  CONTRIBUTING documents the one repository secret the workflows read.

## 2026-10-26 (v1.20.0, boards and wide tables keep their own scrollbars)

- New UI rule 0.12 (`web-ui.md`, registered as `web-ui.0.12`, a review rule): the page body is one vertical
  scroll container, a board is sized to the window with a floor, a wide table has a capped scroll area with a
  floor, a page header is never capped with a viewport fraction, and `overflow: hidden` is never put on a flex
  parent to fit a board. The proof is loading every route with a board or wide table at a window about 700px
  tall. A row in the gates table records it as a hand-reviewed gate.
- Kit: `page-scroll` class (full height, vertical scroll), `Table` `capped` prop (at most the window height less
  15rem, never under 16rem, a named focusable region so the keyboard can scroll it) and `LaneBoard` `fit` prop
  (the window height less 6rem, never under 360px, sideways scroll on the board edge, each lane scrolls on its
  own). Both props default to off, so existing uses are unchanged. Gallery specimen and tests added.

## 2026-10-26 (v1.18.0, fix: UI lint exempts data palettes and no longer flags neutral hairline dividers)

- Fix, replacing the advisory notes of the previous release: the notes only labelled findings and left them
  failing. `ui_lint.py` now exempts files matched by the optional `data_palettes` globs in `ui-lint.json` from
  the colour-literal rule (UI003), since a chart theme or category colour table holds data colours. Every other
  rule still applies to those files, and a colour literal in any other file still fails.
- The edge-bar rule (UI001) no longer flags a one-sided border under 2px in a neutral grey (a hairline
  divider). A coloured hairline, a 2px or thicker one-sided border and every accent edge bar still fail, and
  the exit code for real violations is unchanged.
- The `::notice` lines, the `N advisory` summary count and the `advisories` key of `--json` are removed.
  `tests/test_ui_lint_advisory.py` is replaced by `tests/test_ui_lint_data_palettes.py`; fixtures and
  `lint/README.md` follow.

## 2026-10-26 (v1.16.0, UI lint advisory notes for data palettes and neutral dividers)

- `ui_lint.py` adds advisory notes. A finding that probably is data rather than theme keeps its finding, its
  `::error` annotation and the exit code exactly as before, and gains a `::notice` line, an `N advisory` count
  in the summary and, with `--json`, an `advisories` list. Two notes: `data-palette` (a UI003 colour literal in a
  file matched by the new optional `data_palettes` globs in `ui-lint.json`) and `neutral-divider` (a UI001
  one-sided border under 2px in a neutral grey). A note never hides or adds a finding and never fails a build.
- Self-test fixtures and `tests/test_ui_lint_advisory.py` cover both notes, the coloured and thick cases that
  carry none, and an unchanged exit code. `lint/README.md` documents the config key and the notes.

## 2026-10-26 (v1.14.1, lint-sweep sets up Node for web repos)

- `lint-sweep.yml` ran the repo's "Lint sweep command" on whatever the runner carried, so on a self-hosted
  runner without Node a web repo's sweep failed with `pnpm: command not found` and was filed as a lint issue.
  When `core-ci.py params` reports `web=true` and a sweep command is set, the job now sets up Node
  (`actions/setup-node`, SHA-pinned) at the repo's Node major, runs `corepack enable` so `package.json`
  "packageManager" picks the package manager, and installs from the lockfile (pnpm, yarn, bun or npm; no
  lockfile is a `toolchain missing` error). A Python-only repo runs no extra step.
- A sweep command that exits 127 now fails the run with `::error::toolchain missing` instead of opening or
  updating the `lint-sweep` issue.
- `core-ci.py params` gains a `node` output: the parameters row "Node major version", else `.nvmrc`,
  `.node-version` or `package.json` engines.node; empty means `lts/*`. Tests cover the output and the template.

## 2026-10-26 (v1.14.0, sanitised and consumer-neutral checks gain a diff mode)

- `check-sanitised.py` and `check-consumer-neutral.py` take `--diff BASE` (the lines `git diff BASE...HEAD`
  adds) and `--staged` (the lines staged for commit). Only added lines are checked, so a hit that already sits
  in a historical file such as this changelog no longer fails a change, and a new hit on an added line does.
  With no argument both still check the whole tree exactly as before.
- The pre-commit hook uses `--staged` and now also runs the consumer-neutral check. The pull request CI job
  runs both checks as `--diff` against the base commit, so a commit made with `--no-verify` is caught there.
  A new `sweep.yml` runs the two full-tree checks weekly.
- Tests cover a pre-existing hit passing in diff mode, a new hit failing, and a `--no-verify` commit caught by
  the CI invocation. Ops center prerequisite P1.

## 2026-10-26 (v1.13.4, release.yml runs on ubuntu-24.04)

- `release.yml` set up Python 3.9 on `ubuntu-latest`, which is Ubuntu 26.04 and has no Python 3.9, so the
  first automatic release (v1.13.3) failed at `setup-python`. It now defaults to `ubuntu-24.04` like the other
  workflows that need the Python floor.
- `core-ci.py workflow-lint` flags `ubuntu-latest` in any workflow that sets up Python, so the combination cannot
  come back. A test covers it.

## 2026-10-26 (v1.13.3, release.yml was invalid YAML; the lint now catches it)

- `release.yml` (v1.13.2) was never valid: an unquoted `description:` value contained `default: ...`, which YAML
  reads as a nested mapping. GitHub rejected the file and reported a failed run on every push (including the
  merge queue's), so the first automatic release did not run and v1.13.2 was tagged by hand. The value is quoted.
- `core-ci.py workflow-lint` (and so the template CI) now flags any `key: value` line whose unquoted value contains
  `: `; block scalars (`run: |`), quoted values, flow collections and comments are skipped. It reports the line
  that broke `release.yml` and nothing in the other workflows. Tests cover the finding, the skips and every core
  workflow file.

## 2026-10-26 (v1.13.2, automatic releases)

- New `.github/workflows/release.yml` and `checks/auto-release.py`: a push to main whose top CHANGELOG entry
  is a version with no tag now gets an annotated `vX.Y.Z` tag on that commit and a GitHub Release whose notes
  are exactly that entry body. Same commit already tagged is a no-op; a tag on another commit, or a top
  version not greater than the latest tag, fails the run and no tag is ever moved. A push with no new entry
  does nothing. `workflow_dispatch` takes an optional commit. Permissions are `contents: write` on a hosted
  runner (`CORE_RUNNER` honoured).
- `gallery-release.yml` gains a `workflow_call` trigger with a `tag` input; `release.yml` calls it after the
  release exists, because a tag or release made with the workflow token starts no other workflow. Pushing a
  tag by hand still triggers it as before.
- CONTRIBUTING.md no longer asks for a hand-made tag. `python3 checks/auto-release.py --dry-run` prints the
  decision for any commit (`--sha`, repeatable `--ignore-tag`) without changing anything.

## 2026-10-26 (v1.13.1, private-list terms removed)

- A consumer account's private list flagged 16 terms on 176 lines of the public tree (hashes only were
  reported). Twelve of the hashes were removed from the current tree by hash: organisation, product and
  vendor names in examples became neutral placeholders, and a sample person name in the kit gallery and
  combobox test changed (the `marks` gallery visual baselines were regenerated). Those twelve hashes are now
  in `checks/denylist.sha256`, so any reintroduction fails the sanitiser. A new test pins them.
- Four hashes were left in place and are NOT in the shared list, because renaming them would break code or
  consumers: two are the core's own feature name (a consumption mode value and a design directory), one is a
  vendor domain used in XAML namespaces and a container registry image, and one is a deploy action name.
  No terms are listed here.
- Earlier commits of the public history still contain the old text; this release changes the current tree
  only.

## 2026-10-26 (v1.13.0, core-update for private repos: App token, dispatch trigger)

- `core-update.yml` (template): when the repository variable `CORE_APP_ID` is set, the job mints a short-lived
  GitHub App installation token with `actions/create-github-app-token` (SHA pinned), scoped to contents,
  pull-requests and workflows write on the repo, and uses it to check out, push and open the pull request,
  so a private repo needs no personal access token. The App's private key is the secret `CORE_APP_PRIVATE_KEY`,
  or any existing secret named by the variable `CORE_APP_KEY_SECRET`. `CORE_TOKEN` stays supported and is used
  only while `CORE_APP_ID` is unset. A missing token now fails the job with one clear message.
- `workflow_dispatch` is now the only default trigger. The template no longer ships a `schedule:` cron:
  GitHub drops scheduled runs of private repositories, so a consumer dispatches the workflow from its own
  scheduler (or adds a cron itself). A sync keeps a `schedule:` block the repo added (`corehash.merge_workflow`).
- The job is serialised with a `core-update` concurrency group so two dispatches never race on one branch.
- CONSUMING.md, README.md, the overlay README and `standards/ci-cd-release.md` describe both token lanes and
  the dispatch trigger. New tests in `tests/test_core_update_app_token.py`.

## 2026-10-26 (v1.12.2, core CI runs on ubuntu-24.04)

- GitHub moved `ubuntu-latest` to Ubuntu 26.04, which has no prebuilt Python 3.9, so every job that sets up the
  Python floor (3.9, the oldest interpreter the core supports for consumers) failed with "version 3.9 was not
  found for Ubuntu 26.04". That broke the core's own `ci` check on every pull request and would break a consumer
  on the default runner.
- The core's `checks.yml`, the `core-ci.yml` template and the reusable `core-ci-reusable.yml` now default to
  `ubuntu-24.04` (still supported by GitHub for years). `CORE_RUNNER` and `CORE_CI_RUNNER` still override it.
  A consumer that sets neither variable gets the fix from `sync-core.py` (template path) or by moving the pin
  (reusable path); one that sets a runner variable was never affected.
- Raising the Python floor is the other fix and is a separate decision (3.9 reached end of life in October 2025).

## 2026-10-25 (v1.12.1, an edit runs every check)

- `core-ci.yml` (template) and `core-ci-reusable.yml`: a pull request `edited` run (title or body) now runs
  every check, like `synchronize`. It used to run only the title and attribution checks. The merge gate reads
  the newest result for the check name `core-checks`, and an edit made right after a push cancels that push's
  run through the concurrency group, so the lighter edit run reported a green `core-checks` for a commit whose
  full checks were cancelled or had failed. Observed on a consumer: a push followed by a body edit seconds
  later left only the light run, and a merged pull request carried no full run.
- Cost: one more single-job run per title or body edit; the one-job budget per run is unchanged.
- Consumers pick it up with `sync-core.py` (template path) or by moving the pin (reusable path). A new test
  asserts no gate excludes `edited` and that the template still triggers on it.

## 2026-10-25 (v1.12.0, reusable core-ci workflow)

- New opt-in distribution path: `.github/workflows/core-ci-reusable.yml`, a `workflow_call` workflow that runs
  the same ONE job `core-checks` with the same named steps, `FULL` and `COMMITS` gating and job budget as the
  template `core-ci.yml` (a test keeps the steps and gating byte for byte equal). A repo, internal or on another
  account, hosted or self-hosted, calls it from a tiny caller pinned to a release sha. It checks out the
  caller's repo at the pull request head and the core at the commit the workflow was called at
  (`job.workflow_sha`), so the pinned scripts always match the workflow. Inputs: `runs-on` (falls back to the
  `CORE_CI_RUNNER` variable, then `ubuntu-latest`), `overlay`, `core-ref`, `core-repository`.
- The check a caller reports is `<caller job> / core-checks`, so `core-checks / core-checks` for a caller job
  named `core-checks`; GitHub offers no way to keep the bare name. CONSUMING.md has the migration recipe, which
  changes the required check in the same sitting as the caller.
- `core-ci.py` and `check-exceptions.py` read the overlay folder named by `CORE_CI_OVERLAY` when it is set (the
  folder above the script otherwise, as before). `core-ci.py required-checks` and `wait-checks` understand a
  caller (`core-checks / core-checks`), `core-status.py` reads the core steps of a caller and the qualified job
  name, and `sync-core.py` leaves a `core-ci.yml` that calls the reusable workflow alone.
- The synced-copy path is unchanged for every current consumer. Docs: CONSUMING.md, `standards/ci-cd-release.md`
  section 2, `templates/overlay/README.md`. Tests in `tests/test_reusable_ci.py`.

## 2026-10-24 (v1.11.1, undici security fix)

- `undici` (dev only, through jsdom) raised from 8.11.2 to 8.12.3, and an `overrides` entry lifts the copy
  pinned by `@scalar/json-magic` from 7.29.1 to 7.30.1. Both close the content-encoding denial of service
  advisory. No kit API or behaviour change.

## 2026-10-24 (v1.11.0, lane board)

Carried over from the previous core repository, where it was opened 2026-10-23 as item D-004 of a
consumer report.

- `LaneBoard`: lanes as columns with cards, a drop indicator, an empty-lane state and an `onMove({ cardId, from, to, index })`
  callback. Cards drag with the pointer, or by keyboard: Space or Enter picks up, left and right choose the lane, up and
  down the position, Space or Enter drops, Escape cancels; every step is announced in a polite live region. The board holds
  no data rules and never reorders itself.
- Tests in `kit/tests/lane-board.test.tsx`, gallery specimen `lane-board`, docs in `kit/README.md`.
## 2026-10-24 (v1.10.0, ops center design)

Carried over from the previous core repository (opened 2026-10-23), where the owner made the decisions
it records on two consumer reports: Table B rows B-01 to B-31 and the 20 assessment decisions, all as
recommended.

- New `opscenter/DESIGN.md`: the layout and the synced copy, slots versus parameters, the loopback
  server with one Host and Origin guard and the `{success, data|error}` envelope, live reads, the single
  default-deny writer and the `/api/approvals` inbox, the cost-gated analyzer and heartbeats, per-file
  schemas on six envelope kinds with the conformance checker and the migration contract, the app on the
  kit shell, the slot interfaces with reference adapters for the code host, work tracker and docs home,
  every parameter including the declared exceptions, the deploy contract, automerge, `adopt`, the build
  plan (P1 to P3, then R1 to R9) and each consumer's migration path.
## 2026-10-24 (v1.9.0, confirm runs its action, D-005)

Approved consumer item D-005 (consumer report on the intake).

- `useConfirm` options take `action`: it runs inside the dialog. While it runs the confirm button shows
  busy and Cancel and Escape are held, so the dialog cannot close half done; a rejection shows its
  message inline (or `errorText`, default "That did not work. Try again.") and keeps the dialog open for
  a retry; `confirm()` resolves true only after the action succeeds.
- `validate` returns an error string to keep the dialog open with the message inline, or null to go on;
  it runs before `action`.
- Without `action` or `validate` the dialog behaves as before. Tests for the busy run, the failed run and
  retry, validation, and the unchanged default; gallery specimen `confirm-action`; docs in
  `kit/README.md`.
## 2026-10-24 (v1.8.0, AccountMenu actions, D-004)

Approved consumer item D-004 (consumer report on the intake).

- `AccountMenu` takes `actions`, buttons shown above Sign out (`{ key, label, onSelect, busy?, tone?,
  icon? }`; `tone: 'danger'` uses the subtle danger button, `busy` shows it working and blocks a
  second click). An action runs without closing the panel.
- `status`, a polite live line for the actions' result (for example "Permissions refreshed"); pass it
  whenever the panel has actions so the live region exists before its text changes.
- New type `AccountAction`. Defaults unchanged. Tests for the unchanged default, an action with its
  status in an open panel, and a busy action; gallery specimen `account-actions`; docs in
  `kit/README.md`.
## 2026-10-24 (v1.7.0, search routing, D-003)

Approved consumer item D-003 (consumer report on the intake).

- `PALETTE_OPEN_EVENT` (the document event that opens the palette) is exported, with
  `onPaletteOpen(listener)`, which hears every open request (a trigger, the feed strip,
  `openCommandPalette`, `openScopedPalette`) with its scope and returns the unsubscribe.
- `SearchTrigger` and `FeedStrip` take `onSearch`: called instead of opening the kit palette, for an
  app that still mounts its own during a migration. Unset, both behave as before.
- Tests for the event export and listener, the unchanged default and the routed trigger through the
  feed strip; gallery specimen `search-routing`; docs in `kit/README.md`.
## 2026-10-24 (v1.6.0, Table phone cards and sticky-head opt-out, D-002)

Approved consumer item D-002 (consumer report on the intake).

- `Table` takes `mobile: 'scroll' | 'cards'` (default `scroll`): with `cards`, at 640px and below each row
  becomes a card of label and value pairs, the label being the column header (`data-label`; a
  `hideHeader` column gets none). The head stays in the accessibility tree, visually hidden.
- `stickyHead={false}` keeps the head in place for a short table inside a card (default true).
- `wrapClassName` adds a class on the scroll wrapper, next to `className`.
- Defaults unchanged. Tests for the defaults, the labels and the wrapper attributes; a real-browser
  check in `kit/visual/interactions.visual.ts` that the rows become labelled cards at 390px and a table
  again at 1280px; gallery specimen `phone-cards`; docs in `kit/README.md`.
## 2026-10-24 (v1.5.0, ThemeToggle system option, D-001)

Approved consumer item D-001 (consumer report on the intake).

- `ThemeToggle` takes `withSystem`: a compact three-way Light, System, Dark control (icon segments
  built on `Segmented`, the labels as accessible names) instead of the flip button, so a user can go
  back to following the OS after picking a theme. `system` is stored as its own value and follows
  `prefers-color-scheme` while it is set; the reveal grows from the pressed segment. New props
  `groupLabel`, `lightLabel`, `systemLabel`, `darkLabel`. Without `withSystem` the toggle is unchanged.
- New icon `IconMonitor`.
- Tests: the default button unchanged, the three-way choice and its storage, custom labels. Gallery
  specimen `theme-system`, docs in `kit/README.md` and `standards/web-ui.md` section 6.

## 2026-10-24 (v1.4.0, month calendar grid)

Carried over from the previous core repository (item D-011 of a consumer report, approved).

- New `MonthGrid` primitive: weeks of day cells, weekday headers, event chips with a "+N more"
  line, a today marker (`aria-current="date"`, a filled number) and roving keyboard navigation (arrows,
  Home, End, PageUp, PageDown, Enter and Space to pick a day). Dates are ISO day strings, so no time zone
  moves a cell. Events arrive as a list; `renderEvent`, `renderDay` and `dayHint` are the slots, and what an
  event means (coverage, shifts, leave) stays in the app. `onMonthChange` fires when keys leave the month.
  Exports `monthWeeks`, `isoDay` and `addDays`.
- Tests in `kit/tests/month-grid.test.tsx`, a gallery specimen `month-grid` and a README line.
- Known limit, noted in `kit/README.md`: an event covers one day; multi-day spans are not supported.

## 2026-10-24 (v1.1.1, public repository automerge)

- `.github/workflows/automerge.yml`: the repository is public, so it merges through the owning org's
  reusable automerge workflow (pinned to a commit) on hosted runners, with a twice daily safety-net sweep.
- `checks/check-sanitised.py`: `.github/workflows/automerge.yml` joins `LICENSE` and `renovate.json` as
  the only identity files exempt from the term lists (it names the org whose workflow it calls). Test
  extended.

## 2026-10-24 (v1.1.0, the public core needs no account to read)

- `templates/overlay/scripts/corehash.py`: `clone()` and `latest_tag()` try `gh` first, then plain `git`
  over anonymous HTTPS (`git_url()`, overridable with `CORE_GIT_BASE`). A machine or CI job without
  `gh`, an account or a token can sync, check the pin and find the newest release.
- Docs: README "Day one" (no invitation or sign-in), "CI that builds the app" (a plain checkout, no deploy
  key), the FAQ and the troubleshooting table; hermes/README.md managed hosts (read over HTTPS, no host
  key); CONSUMING.md and the `core-update.yml` comment (`CORE_TOKEN` only opens the PR on the
  consumer's own repo).
- Tests: the git fallback (highest semver tag, clone at a ref, one plain message for a missing ref).
## 2026-10-24 (v1.0.0, core-ci is one job)

BREAKING for every consumer's merge gate. The workflow file changed: copy `core-ci.yml` again, then in
the merge gate require `core-checks` and remove the old per-check names in the same change
(`python3 scripts/core-ci.py required-checks --fix` prints both).

- `templates/overlay/.github/workflows/core-ci.yml`: one job, `core-checks`, with every check as a named
  step (`core-secret-scan`, `core-ascii`, `core-python` and the rest). A failed step does not stop the
  others. A pull request runs every step; a title or body edit runs only `core-pr-title` and
  `core-attribution`; a merge queue entry (new `merge_group` trigger) runs every step that does not
  read the pull request; a push to the default branch runs only `core-secret-scan`. A busy consumer
  ran 12 jobs per pull request run and 7 per push; it now runs 1.
- `core-status.py`: a rule's `check.jobs` may name a job or a `core-` step; `--ci` reads step results,
  and fills the steps a push run skipped from the run on the head of the last merged pull request
  with the same tree.
- `core-ci.py required-checks`: the gate needs `core-checks`; old per-check names a gate still requires
  are reported as obsolete, and `--fix` prints the commands that remove them.
- `checks/check-rules.py`: overlay-ci bindings are checked against the template's jobs and steps.
- Docs: `standards/ci-cd-release.md` section 2 (required checks and the migration), the overlay README
  "CI workflow", CONSUMING.md.
- Tests: the one-job template contract (one core job, unique core- steps, every check step runs after
  a failure, push runs only the secret scan), obsolete gate names, step results and the push-run fill.

## 2026-10-24 (v0.102.0, consumer reports go to a private intake only)

The core is moving to a public repository, so a consumer report (one account's design inventory and
evidence) must never be filed on it.

- `hermes/report.py`: new `report_target()`. The nightly files the upward report only in `report_repo`
  (machine config, or `CORE_REPORT_REPO`), and only when that repository is not the core and reads as
  `PRIVATE`. Unset, equal to the core, not private or unreadable: nothing is filed and the run says why.
- `hermes/consumption.py`: report issues (peers and the account's own) are read from `report_repo`;
  core pull requests are still read from the core. Approvals are matched against the intake owner, a
  user, so they keep working when the core belongs to an organisation.
- `hermes/setup.py --report-repo OWNER/REPO` records the intake. The `core-consumer-report` skill files to
  the intake and stops when it is unset, the core, or not private.
- Docs: CONSUMING.md, hermes/README.md and README.md say where reports go.
- Tests: the target guard (no intake, the core, public or internal, unreadable visibility) and the feed
  reading reports from the intake only.

## 2026-10-23 (v0.101.0, palette grouping, ranking and shortcuts)

- `CommandPalette`: `PaletteItem` takes `group` (rows gather under a header, groups in the order they first
  appear in the ranked results) and `shortcut` (keys in the shortcut grammar, shown on the row in place of
  the kind). Inside a `ShortcutLayer` each item shortcut is registered in the shared registry, so the help
  sheet lists it and the keys run `onSelect`. New `filters` and `allLabel` props add tabs under the input,
  cycled with Tab and Shift+Tab, and the footer hint names the key. #115 D-008
- Ranking: `filterPaletteItems` now scores matches (exact label, label prefix, word start, label substring,
  then exact, prefix and substring keyword, then kind) and keeps ties in the given order. New exports
  `scorePaletteItem`, `groupPaletteItems` and the type `PaletteFilter`. Items without the new fields behave
  as before apart from the finer ranking.
- With v0.98.0: a custom `rank` and `limit` apply inside the active filter tab, and a row with both a
  `badge` and a `shortcut` shows the keys next to the badge. When a `toolbar` is present Tab keeps its
  native move into the toolbar and the filter tabs join the tab order instead of cycling on Tab.
- Tests in `kit/tests/palette-groups.test.tsx`, a browser check of the filter tabs in
  `kit/visual/interactions.visual.ts`, grouped and filtered gallery palette, README and
  `standards/web-ui.md` text. The gallery sections list gains the `freshness` specimen.

## 2026-10-23 (v0.100.0, freshness grid)

- New `FreshnessGrid` (with `formatAge`, `liveFreshness`): one tile per upstream source over a
  `{ id, label, state, ageSeconds, thresholdSeconds, reason }` shape, with a state badge, an age that
  ticks every 15 s between polls and a fresh source that turns stale at its threshold without a refetch.
  A failing source shows the last failure reason, others the stale threshold. #115 D-003
- Tests in `kit/tests/freshness-grid.test.tsx`, a `freshness` gallery specimen and a README line.

## 2026-10-23 (v0.99.0, tile reorder end zone and edge side, #117 K-11)

One owner-approved item from the consumer report #117.

- `useTileReorder` (#117 K-11): returns `endZoneProps` for the empty space after the last tile, so a drop
  there moves the dragged tile last (hidden tiles keep their place, and an already last tile says so). A new
  option `edge` (`true` or `'x'`, or `'y'`) reads the cursor against the tile midpoint, places the drop before
  or after that tile and sets `data-drop-edge` on the tile under the cursor for the indicator (an outline with the target half tinted). The horizontal
  sides flip in a right to left list. Without `edge` a drop behaves as before, and `data-drop-target` still
  carries the highlight.
- Tests in `kit/tests/tile-reorder-edge.test.tsx` (end zone drop, already last, hidden tile, highlight reset,
  both axes, right to left, keyboard unchanged, axe). Gallery specimen `tile-edge`. Docs in `kit/README.md`
  and `standards/web-ui.md`.
## 2026-10-23 (v0.98.0, palette ranking, toolbar and richer rows, #117 K-10)

One owner-approved item from the consumer report #117.

- `CommandPalette` (#117 K-10): an optional `rank(query, items)` replaces the substring filter (the default
  stays the substring filter), a `limit` prop caps the rows (default 50, `Infinity` allowed, applied to a
  custom `rank` too) and a `toolbar` slot under the search row holds filter chips, in a group named by
  `toolbarLabel`. Keys pressed inside the toolbar keep their own meaning, so Enter on a chip never opens a
  result. `PaletteItem` gains an optional `description` (second line) and `badge` (status mark). Recent first
  order and the scope rule need no change: the host controls `items` order for an empty query and can drive
  `open` itself.
- Defaults leave every current palette unchanged. Tests in `kit/tests/palette-rank-toolbar.test.tsx` (default
  filter, rank order and empty query, limit forms, row markup, toolbar keys, axe). Gallery specimen
  `palette-rank`. Docs in `kit/README.md` and `standards/web-ui.md` section 13.

## 2026-10-23 (v0.97.0, meter info tone)

- `Gauge` and `RingProgress` (and `MeterTone`) gain an `info` tone, drawn with `--info`, so a ring or
  gauge whose colour is not a status (a share, a category) is expressible. It is fixed only: thresholds
  never produce it and its value text carries no state word. Existing meters are unchanged (#117 K-9).
- The docs and the prop comments now state that `thresholds` are in the units of `value` and `max`
  (not a 0 to 1 share) and that higher is worse unless `higherIsBetter` is set, so a caller moving from
  fraction pairs can convert (#117 K-9).
- Tests cover the tone style, the value text and thresholds in value units. A gallery specimen shows
  the info ring.

## 2026-10-23 (v0.96.0, multi choice lookup in the filter panel)

- `FilterPanel`: a `lookup` field takes `multiple: true`. The cell keeps several chosen options as
  removable chips (a list named "Selected <label>", a "Remove <option>" button each) above the same
  combobox and emits one `in` clause of the chosen values. Chosen options drop out of the suggestions,
  Backspace on an empty input removes the last chip, and the loader, abort signal, status line and
  keyboard behaviour are unchanged. `draftFromFilters` seeds the chips from an `in` clause, and
  `FilterDraft` also holds a list of options. Without `multiple` the lookup is unchanged. #117 K-8
- Tests in `kit/tests/filter-bulk.test.tsx`, a Reviewers specimen in the filter panel gallery, and the
  matching text in `standards/web-ui.md` and `kit/README.md`.

## 2026-10-23 (v0.95.0, record preview seed)

- `RecordTypeDef` takes an optional `seed(ref, context?)` and `merge(seed, live)` (#117 K-7). The dialog paints
  the seed at once instead of the skeleton, marks the body `aria-busy` and `data-pending` while the live `load`
  runs and merges the live result over the seed. The loading, error and Retry handling stays on `load`, so a
  host no longer moves the fetch into the body to get a fast first paint. A seed that returns nothing or throws
  keeps the skeleton and a `merge` that throws shows the error state.
- `RecordBodyContext` gains `reload()` (a quiet refresh after an edit in the body, the body stays on screen) and
  `context`. `open(ref, context?)` and `RecordChip` (`context` prop) take an optional bag that reaches the seed
  and the body. New exported type `RecordOpenContext`.
- Defaults are unchanged: a type with no seed behaves exactly as before.
- New `kit/tests/record-preview-seed.test.tsx` and a gallery specimen `record-preview-seed`. Docs in
  `standards/web-ui.md` and `kit/README.md`.
## 2026-10-23 (v0.94.0, facts: lazy disclosure, status tones, layout hook)

- `Disclosure` gets opt in `lazy` (#117 K-6): the children mount when the panel opens and unmount on close.
  The panel element stays, hidden and empty, so `aria-controls` always resolves. Default off, so the
  panel keeps its children while closed as before.
- `FactTone` widens with `success`, `warning`, `urgent`, `danger` and `info`, the same tokens the stat
  value uses (#117 K-6). The value text must still say the state, ink is never the only signal.
- `FactRow`, `FactList` and `Disclosure` take a `style` passthrough merged over their own custom
  properties, and `--disclosure-gap` joins `--fact-gap` and `--fact-label-width` as the documented
  spacing route (#117 K-6). Defaults emit no style attribute, so existing consumers are unchanged.
- Tests in `kit/tests/markdown-facts.test.tsx`, a gallery specimen in Facts, docs in `standards/web-ui.md`
  and the kit README.
## 2026-10-23 (v0.93.0, pagination for an unknown total)

- `Pagination` `total` is optional (or null) for a server paged list that cannot say how many rows exist.
  It then reads "Page N, N on this page" from the new `itemCount` and does not invent a last page.
  New `hasMore` decides Next when given (with or without a total), otherwise a full page (`itemCount`
  equal to `pageSize`) keeps Next on and a short one turns it off. New `onPage(page)` gets the target
  page for Previous and Next when `onPrev` or `onNext` is not given. A known total, and every current
  consumer, renders and behaves as before. #117 K-5
- `usePagination(null)` supports an unknown total: no last page to clamp to, and `props.total` is left
  out so it spreads straight onto `Pagination`.
- New `kit/tests/pagination-unknown-total.test.tsx`, a gallery specimen and docs in `kit/README.md` and
  `standards/web-ui.md`.

## 2026-10-23 (v0.92.0, free text fallback for Combobox, #117 K-4)

One owner-approved design item from the consumer report #117.

- Free text fallback for `Combobox` (#117 K-4): a lookup that cannot work at all no longer leaves the
  user with "no match" and no way to add anything. `search` rejecting with the new `UnavailableError`
  (or any error with `unavailable: true`, see `isUnavailableError`), or `onSearchError` returning
  `'unavailable'`, switches the part to an `unavailable` state. The input becomes a validated free
  entry field (no combobox role, no list, no further lookups), a one line hint shows the message
  (`messages.unavailable`, or the `validate` message while the text is invalid), and Enter adds
  `{ free: text }` (`ComboboxFreeEntry`) through `onSelect` once `validate(text)` accepts it.
  `validate` returns null, undefined or true for fine, a message string or false for invalid
  (`messages.invalid`). `defaultUnavailable` starts in the state. An invalid text is `aria-invalid`
  and described by the hint, a polite live region announces the hint.
- Opt in, nothing changes for a current consumer: the second type argument defaults to `never`, an
  unmarked failure still shows the error state with retry, and no specimen changes except the new
  card.
- The input is 44px tall on a coarse pointer, the same touch height as the rows under it (before, only
  rows and the retry button were). Documented that ArrowUp and ArrowDown wrap.
- Tests in `kit/tests/combobox.test.tsx` (marker helpers, entering the state from both triggers, the
  retry state kept for an unmarked error, Enter and validate in both outcomes, no `validate`, empty
  text, `clearOnSelect`, messages, Field description and axe in both text states, arrows wrap).
  Gallery: a card with the state at rest and a live one. Visual baselines are generated in CI.
## 2026-10-23 (v0.91.0, root rules option in the scope plugin, #117 K-3)

- `scopeModuleCss` takes `root: 'wrapper' | 'document'` (default `wrapper`, today's behaviour). In `document`
  mode, for a host that sets `data-module` on the document element and styles it from module sheets,
  `:root` and `html` stay on the document element and are scoped to it (`:where(html[data-module="<id>"])`),
  and `body` and `#root` stay descendants of it (`:where([data-module="<id>"]) body`). The selector
  helper `scopeSelector` takes the same option, and scoping twice still gives the same selector.
- New `keyframes: 'warn' | 'strict' | 'rename'` option (default `warn`, `strictKeyframes: true` still means
  `strict`). `rename` prefixes an unprefixed keyframes name with `<id>-` and rewrites the `animation` and
  `animation-name` references in the same sheet (vendor prefixes and nested at-rules included, quoted text
  and function arguments untouched). A rename that would collide with an existing name is an error, and a
  name that is not a plain identifier stays a warning.
- Tests in `kit/tests/scope-css.test.ts` (both root modes through PostCSS and applied in jsdom with the
  attribute on the document element, the default unchanged, rename cases, option validation). Documented
  in `standards/web-shell.md` section 5 and `kit/README.md`.
## 2026-10-23 (v0.90.0, manifest extensions in the registry generator, #117 K-2)

- `kit/scripts/build-registry.mjs` takes host manifest keys, opt in. `--allow-keys a,b,x-*` (repeatable,
  a trailing `*` is a prefix) lets a manifest carry its own keys. They are carried into the generated entry
  after the seven kit fields, sorted, and typed: the file exports `ModuleExtras` inferred from the values
  and types `MODULES` as `RegistryEntry<ModuleExtras>`. A changed host value fails `--check`.
- `--extra-accents brand` adds host accent names to the kit list. The generated file exports `ModuleAccent`
  (`AppAccent` or the host names). The host owns the CSS for the extra accent.
- `--validate-with check.mjs` loads a host hook (default or `validate` export) called with
  `(manifest, { label, dir, root })` for every manifest, for checks such as a client path or a folder that
  must equal the id. `run()` takes it as `{ validate }` in a third argument, `runCli()` is the loading entry.
- `ModuleManifest`, `RegistryEntry`, `GeneratedRegistry` and `ModuleDescriptor` take optional type
  arguments for the host's own members and accents (`ModuleDescriptor<TRoutes, TExtra, TAccent>`).
  The defaults keep every current use unchanged. With no new option the generator output is byte for byte
  as before, and an unknown key or accent is still an error.
- Tests in `kit/tests/build-registry.test.ts` (parsing, key matching, type inference, hook, typecheck of a
  committed generated fixture in `kit/tests/fixtures/registry-host`). Docs in `standards/web-shell.md`
  section 3 and `kit/README.md`.
## 2026-10-23 (v0.89.0, switch control in the collapsed rail, #117 K-1)

One owner-approved kit item from the shell verification report. Both options are opt in, so every current
consumer renders exactly as before.

- `Rail` (#117 K-1): new `keepBrandSlotCollapsed` (default false). The collapsed rail still hides the
  `brandSlot` unless it is set, then the slot stays, centred on its own line under the brand mark
  (`data-keep` on the slot). A host with its own control no longer needs a sheet override of the kit rule.
- `ToolSwitchButton` (#117 K-1): new `collapsible` (rail form only). In a collapsed rail at desktop width
  the control becomes its mark with a small corner glyph chip, and the name, description, tooltip, `T`
  shortcut hint and popup state stay as in the full form. New `variant="mark"` is that collapsed form on its
  own. Both are CSS only, so there is no state to keep in sync. A hover or pin that opens the rail shows the
  full form again.
- Enter on the current tool stays a no op in the launcher, now covered by a test that opens it from the
  collapsed control.
- Docs in `standards/web-shell.md` section 10 (the collapsed rail paragraph) and `kit/README.md`. Gallery:
  the collapsed form shows in the tool switcher specimen.
- Tests in `kit/tests/shell-switcher.test.tsx` (defaults unchanged, attributes, same name and description in
  every form, opens from the kept control, sheet rules, axe).

## 2026-10-23 (v0.88.0, pin-file consumer mode)

- New consumer mode `pin-file` (`hermes/pin_file.py`, `hermes/setup.py --ui OWNER/REPO=pin-file:PATH`): for
  a repo that records the core as one `KEY=<tag>` line, for example a deploy repo whose host syncs the
  pinned release at deploy time. The nightly reads the pin from the default branch and, when it is behind,
  rewrites the line in a throwaway worktree, runs the entry's `after` commands (a checksum regeneration,
  say), commits as the clone's noreply identity, pushes `chore/core-pin-<release>` with retry and opens the
  pull request with `--body-file`. The class is approval-gated: the repo's own merge path takes it. An open
  pull request is reported (red CI as a problem), `--check` writes nothing, and the worktree is always
  removed.
- Optional `metrics` in the entry push two gauges to a Pushgateway after every check,
  `<prefix>core_pin_behind` and `<prefix>core_pin_last_check_timestamp_seconds`, so a stuck bump turns
  into an alert. A failed push is an info line only.
- The consumption feed reads a pin-file consumer's release from its pin line; the upward report skips it
  (a pin line has no kit to scan).
- New `tests/test_v088.py` runs it against a fixture remote.

## 2026-10-23 (v0.87.0, pushes retry a dropped connection)

- `merge-pr.py` and `hermes/ops_center.py` push with a large HTTP buffer and retry a transient network
  failure (a dropped connection, a 5xx, a timeout) up to three times, 10 seconds apart. A rejection (a
  hook, a failed lease, a protected branch) is never retried. Pushing a pull request with many screenshot
  baselines dropped the connection twice before.
- New `tests/test_v087.py`.

## 2026-10-23 (v0.86.0, an ops center sync commits the targets.map copies)

Found on the first pull request apply of a repo whose overlay is a subfolder with a `targets.map`.

- `hermes/ops_center.py` commits every destination in the overlay's `targets.map` with the sync (new
  `target_paths`), next to the overlay folder and the template workflows. Before, the sync wrote the copy
  (for example a UI package's token stylesheet) but left it out of the commit, so the repo's drift check
  failed on the pull request and the apply rolled back. A destination outside the repo is skipped.
- A failure of a kind already reported is no longer silent: the nightly prints it as an info line marked
  "still failing, reported before", so a run started by hand never shows an empty result after a failure.
- New `tests/test_v086.py`.

## 2026-10-23 (v0.85.0, tooltip layer adopts native title, #115 D-016)

One owner-approved design item from the consumer report #115.

- Tooltip layer (#115 D-016): `TooltipLayer` now serves an element with a native `title` too. On first
  hover or keyboard focus the text moves to `data-tip`, so the browser's own slow, unstyled tooltip never
  shows and the page has one tooltip. A control with no other accessible name (an icon-only button) keeps
  the text as its `aria-label`, so removing `title` does not remove its name. An element that already has
  `data-tip` is left alone, and an empty `title` is dropped.
- Tests in `kit/tests/tooltip-title.test.tsx` (hover, keyboard focus, icon-only name with axe, existing
  label kept, existing `data-tip` kept).
## 2026-10-23 (v0.84.0, table density, #115 D-007)

One owner-approved design item from the consumer report #115.

- Table density (#115 D-007): `Table` takes `density` (`comfortable`, the default, or `compact`). Compact
  tightens the cell and header padding for long, scan-heavy lists. It applies only to a fine pointer: a
  touch screen keeps the comfortable rows, so a row stays easy to hit. `ListTable` rows keep their own
  spacing and are not changed.
- Gallery shows a compact table under the default one. Visual baselines are generated in CI. Tests in
  `kit/tests/table.test.tsx` (the attribute, the default, and rows and roles unchanged).
## 2026-10-23 (v0.83.0, noreply merges with no account setting)

A consumer could not turn on the GitHub email privacy settings v0.82.0 required: its account also pushes
to repositories that expect another address, and "Block command line pushes that expose my email" would
have rejected every one of those pushes. The core now keeps every address out of history on its own side,
so no contributor changes any account setting (owner decision, #117).

- `merge-pr.py` builds the squash commit itself where the repo allows rebase merging: one commit on the
  base branch tip holding the pull request's merged tree (`git merge-tree --write-tree` when the base moved
  on), titled `<title> (#<n>)` with the pull request body, authored and committed by the signed-in
  account's noreply address. It pushes it to the pull request branch with `--force-with-lease` on the head
  it read, waits for the checks with `core-ci.py wait-checks` (`--timeout`, default 60 minutes) and merges
  it with `--rebase`, which keeps the author. A branch already in that shape is merged without a new push.
  A fork branch, a moved head, a conflict or failed checks refuse (exit 2) and merge nothing. It works with
  plumbing only, so the work tree is never touched (git 2.38 or later).
- Where the repo does not allow rebase merging, `merge-pr.py` keeps the squash merge with the noreply
  author hint and the refusal of non-noreply commits; the fix it names is "Allow rebase merging", never an
  account setting. The leak recovery names the same.
- `pr-review-and-merge.md 1.18` (`must`) is rewritten: only noreply author emails land in history, with no
  account setting required. `rules.json`, the generated `core-practices` skill, `CONTRIBUTING.md` and
  `CONSUMING.md` follow.
- `hermes/email_privacy.py` is removed, and `hermes/setup.py` and the nightly no longer read
  `gh api user/emails` (the nightly's step 6 is gone; the consumption feed is step 6 again).
- New `tests/test_v083.py` runs the git side for real against a fixture remote.

## 2026-10-23 (v0.82.0, mandatory email privacy, workflow sync)

Email privacy becomes a mandatory rule with enforcement, and a sync now refreshes the overlay's template
workflows in the consumer repo (a gap a consumer found).

- Email privacy (owner decision, `pr-review-and-merge.md 1.18`, `must`): every account that commits to or
  opens pull requests on a consumer repo or the core turns on "Keep my email addresses private" and "Block
  command line pushes that expose my email". A GitHub squash merge takes the pull request author's primary
  email unless that setting is on, and the merge API's author hint is ignored. The rule text, `rules.json`,
  `CONTRIBUTING.md` and `CONSUMING.md` say so.
- `merge-pr.py` reads every commit of the pull request first and refuses (exit 2) when one carries an author
  or committer email that is not a noreply address, naming the commit, the account and the domain only.
  After the merge it re-checks the merge commit as before and, on a leak, prints the exact recovery (an
  owner-approved rewrite: the account settings, the amend and `--force-with-lease` push while the commit is
  the tip, `git filter-repo --mailmap` otherwise, moving tags) and exits 1.
- New `hermes/email_privacy.py`: `hermes/setup.py` and the nightly (new step 6) read `gh api user/emails`;
  a primary address whose visibility is not `private` is a problem line, and a token without the scope gets
  the `gh auth refresh -h github.com -s user` command. The nightly reports each kind once until a clean run.
- Workflow sync: `scripts/sync-core.py` refreshes the template workflows the repo already has
  (`.github/workflows/core-ci.yml`, `core-drift.yml`, `core-update.yml`, `lint-sweep.yml`, at the root of the
  git work tree) and keeps the repo's settings: the `OVERLAY` env value, the overlay path prefix in front of
  `core-drift.yml`'s relative paths, and every template line marked `# core-sync: keep` (the cron lines of
  `core-drift.yml`, `core-update.yml` and `lint-sweep.yml` are marked). Other workflows are never touched and
  a missing template workflow is never added. When `core-ci.yml`'s job names change, the sync prints the
  old -> new required-check names (and appends them to the file `CORE_SYNC_NOTES` names).
- `hermes/ops_center.py` commits the refreshed workflows with the sync and puts the refreshed list and the
  required-check changes in the sync pull request body and the nightly line; `core-update.yml` writes its
  pull request body with `--body-file` and includes the same lines. A `CORE_TOKEN` needs workflows write to
  push the refreshed files.
- Tests in `tests/test_v082.py`: merge refusal, the recovery text, the email check and its once-per-kind
  state, the workflow merge rules, the renamed check names, and `sync-core.py` against a fixture core and a
  fixture consumer repo whose overlay is a subfolder.

## 2026-10-22 (v0.81.0, stat tile delta and selection, modal meta slot and action icon, directory names, #115 D-013 D-014 D-015)

Three owner-approved design items from the consumer report #115, shipped as small additions to existing
kit parts. The parts that were already in the kit are named in each entry.

- Stat tile (#115 D-013): `StatTile` takes `delta` (`{ text, direction }` with `up`, `down` or `flat`),
  `selected` and `tip`. The delta is an arrow plus text with a hidden direction word, so the colour never
  carries the meaning. `selected` marks the active filter (a ring on the tile, and `aria-pressed` when the
  tile is interactive). `tip` is served by the shared tooltip layer. New type `StatDelta`.
- Modal meta slot and action icon (#115 D-015): `Modal` takes `meta`, rendered beside the title and outside the
  accessible name (the dialog is named by the title alone). `ModalAction` takes `icon`, shown in the primary button. The rest of the
  hub's modal action object was already in the kit: `danger`, `loading`, `disabled`, `cancelLabel: null` to
  hide Cancel, and `footerStart` for a left side note.
- Directory names (#115 D-014): `initialsOf` reads "Last, First" as "First Last" and ignores a trailing note
  in parentheses. The stable hue from the name has been in `Avatar` since v0.12.0.
- The visual test that screenshots every specimen gets the extended time budget (`test.slow()`), as the axe test
  already has, because it timed out on a busy runner.
- Gallery stat specimen shows a delta tile, a selected tile and a tip in both themes. Visual baselines are
  generated in CI. `kit/README.md` notes the directory name rule. Tests in
  `kit/tests/stat-modal-avatar.test.tsx` (delta words and arrow, no delta, `aria-pressed` rules, tip, click and
  keys, the modal icon, the name rules, axe).

## 2026-10-22 (v0.80.0, polling hook and stacked progress bar, #115 D-001 D-002)

Two owner-approved design items from the consumer report #115.

- `usePolling` (#115 D-001): loads at once and refreshes on an interval. It follows
  `web-client-runtime.md` 3.8: no poll fires while the document is hidden, and one immediate refresh runs
  when it is visible again. A poll never overlaps itself, an older reply never replaces a newer one, a failed
  poll keeps the last good data and sets `error`, and `reload()` loads now. `enabled` pauses it and
  `whileHidden` opts out of the pause. The rule in 3.8 now points at the hook.
- Stacked progress bar (#115 D-002): `ProgressBar` takes `segments` (`value`, `tone`, `label` each) drawn left
  to right of `max`, scaled down if they exceed it. The spoken value lists each part, so no part is told by
  colour alone. A bar with no `segments` is unchanged.
- Gallery shows a stacked bar. Visual baselines are generated in CI. Tests in
  `kit/tests/polling-segments.test.tsx` (interval, hidden pause and resume, hidden at mount, no overlap,
  last good data, disable and unmount, segment widths, scaling, axe).

## 2026-10-22 (v0.78.0, generic icons, #115 D-005)

One owner-approved design item from the consumer report #115, shipped as a kit part.

- Nine generic icons (#115 D-005): `IconCalendar`, `IconClock`, `IconEdit`, `IconEye`, `IconEyeOff`,
  `IconFolder`, `IconList`, `IconMail` and `IconTrash`, drawn like the existing chrome icons (24 unit
  box, 2 unit stroke, `currentColor`, decorative by default, `size` prop). The tenth icon the report
  named, an external link, already exists as `IconExternal`.
- Gallery specimen `icons` ("Generic icons") shows all nine in both themes. Visual baselines are
  generated in CI.
- `kit/README.md` lists the icons. Tests in `kit/tests/icons-generic.test.tsx` (each icon's name,
  hidden from assistive technology, `currentColor`, size and attribute pass-through, axe).

## 2026-10-22 (v0.77.0, consumer findings: core- job names, gate trigger, parameters rows, wait progress, core.bare)

Five findings from the consumer report #115, fixed together.

- **core-ci job names (migration).** Every job of the template `core-ci.yml` now has an id and a
  check name that start with `core-` (`core-python`, `core-identity`, `core-ascii`; the helper is
  `core-setup`). The template's `python` job and a repo's own `python` job used to share a check
  name, so a merge gate keyed on check names read the two as one. `rules.json` `check.jobs` and the
  acceptance lines, the standards docs, `core-ci.py required-checks` and `wait-checks` (which read the
  names, `name:` when set), `core-status.py` and `checks/check-rules.py` (which now fails a template
  job without the prefix or whose `name:` differs from its id) use the new names. **Consumers: copy
  `core-ci.yml` from the template again, then run `python3 scripts/core-ci.py required-checks --fix`**:
  it prints the new names the gate does not require and, under "Replace each", every old core-ci
  name the gate still lists (`python -> core-python`). Until the workflow is copied again,
  `required-checks` notes that the copy predates the new names and `core-status.py` reports the
  overlay-ci rules as failing. templates/overlay/README.md "Job names (v0.77.0)" has the steps.
- **Merge-gate trigger.** `standards/ci-cd-release.md` section 5 and the overlay README say a merge
  gate triggered by `workflow_run` lists `core-ci` (and `lint-sweep` when it requires that check) next
  to the repo's own workflows, with an example; a gate that lists only its own workflows never runs
  when a core-ci job finishes last. `core-ci.py workflow-lint` warns (it does not fail) on a
  `workflow_run` trigger that lists workflows but not `core-ci`.
- **Template parameters rows.** `sync-core.py` appends every row of the template parameters sheet
  that the overlay's `standards-local/parameters.md` lacks to its table, with the template's value
  cell and a marker comment (`<!-- sync-core: row added from the template vX.Y.Z; set a value -->`),
  never changes an existing row (a label matches by its prefix, as scripts read it) and prints one
  line naming the rows. A missing `Commit emails` row had failed a sync's identity check. The
  ops-center apply commits the sheet with the sync.
- **Progress while waiting for checks.** `core-ci.py wait-checks` prints a progress line at most every
  5 minutes (`--progress MIN`): minutes waited and checks done, pending and failed. The nightly streams
  that line from an ops center's sync pull request to its own output as it comes (`hermes/nightly.py`
  `sh(..., echo=...)`, `hermes/ops_center.py` `progress_printer`), so a 30 minute wait is visible.
- **core.bare flipping to true (cause found).** The ops-center apply pushed from its gate worktree.
  Git hands a hook `GIT_DIR`, from a worktree `<clone>/.git/worktrees/<name>`; a pre-push hook, or the
  tests it runs, that calls `git init` with it set reinitialises the clone and, since that path does
  not end in `/.git`, writes `core.bare = true` into the clone's shared config, after which `git pull`
  fails. Pushes (and the branch delete on rollback) now run from the clone, so the hook runs as it does
  for a push by hand there. The nightly also drops `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and the
  other variables that point git at one repository from every command it runs. A guard checks the core
  clone and every consumer clone before and after the run (and around each ops-center apply), sets
  `core.bare = true` on a clone with a work tree back to false, and reports it once per clone.
  CONSUMING.md section 3 says why a repo's fixture tests should drop those variables too.
- Tests: `tests/test_consumer_findings.py` (template names and the check-rules guard, stale names and
  the re-copy note, core-status by the new names, the trigger warning in both list forms, the rows
  added by a real `sync-core.py` run and by the helper, progress with a fake clock, streaming and the
  dropped variables, the reproduced flip from a worktree push, core.bare false after an ops-center
  apply whose pre-push hook runs `git init`, and the guard).
- **Visual baselines.** README.md "Visual gate": after an update-baselines run, copy the full linux
  baseline set from the artifact, never a single specimen (copying one left unrelated specimens one
  pixel off in a consumer). The overlay README names the `core-ascii` job in its ASCII section.

## 2026-10-22 (v0.76.0, core-ci retries the analyzer download and falls back to the CDN)

A downloaded tool in `core-ci.py` no longer fails a pull request on one bad answer from the host.

- Retry and fallback (fix): `fetch` retries a transient failure (HTTP 404, 408, 429, 500, 502, 503 or 504,
  a network error or a timeout) three attempts in all, waiting 5 and then 15 seconds, and says
  `attempt n of 3 failed: reason` for each. The PowerShell gallery API answers 404 once in a while for
  a package that exists, so `install-psscriptanalyzer` then falls back to
  `https://cdn.powershellgallery.com/packages/psscriptanalyzer.<version>.nupkg` (same three attempts)
  before it fails. `install-gitleaks` is the only other download in the script and gets the same retry
  with no fallback. Any other HTTP answer is final for that URL.
- The checksum check is unchanged and still runs on the bytes received. A mismatch (`ChecksumError`)
  fails at once, with no retry and no fallback.
- Tests in `tests/test_core_ci.py` (class `Fetch`, network faked): first try, 404 then success, API
  fails then the CDN succeeds, checksum mismatch on either URL fails at once, everything fails gives
  one clear error, a final HTTP error is not retried, and the install passes the CDN URL.

## 2026-10-22 (v0.75.0, list table and split layout, #117 D-017 and D-018)

Two owner-approved design items from the consumer report #117, shipped as kit parts. A page with a
list beside a detail pane can now build it from the kit.

- List table (#117 D-017): `ListTable` is a separate part from `Table`, chosen after reading it. `Table` is a
  column grid with sort, a sticky head and column cells, and its semantics are table semantics, so
  list rows (primary, secondary, leading and trailing slots), group header rows and an open row do
  not fit it without breaking what makes it a table. `ListTable` reuses its selection contract
  (`useRowSelection`) and its rule for controls inside a row. Rows are list items, groups are nested
  lists named by their header, the open row carries `aria-current`, a row checkbox selects without
  opening, and the header checkbox turns indeterminate over the rows on screen and skips rows that
  cannot be selected. Arrow keys, Home and End move between rows with one tab stop, Enter and Space
  open a row. `groupRows` is exported.
- Paging (#117 D-017): `Pagination` already takes `pageSizeOptions` and `onPageSizeChange` (v0.70.0).
  New `usePagination(total, size)` holds page and size, slices the rows,
  keeps the first row on screen when the size changes and pulls the page back when a filter shrinks
  the total.
- Split layout (#117 D-018): `SplitLayout` with a list pane and a detail pane. The list width is no
  longer fixed: a resize handle (a focusable separator with a value) moves with the arrow keys, 16
  pixels, Shift 64, Home, End, Enter to reset, or by dragging, reverses in a right to left layout and
  keeps the detail pane at 320 pixels or more. Under 720 pixels of layout width (measured on the
  layout, so a narrow column stacks too) the panes stack, list above detail, the handle goes away
  and the list is capped in height. `width` and `onWidthChange` make the width controlled.
  Exported `clampSplitWidth` and the `SPLIT_*` constants.
- New `.list-table`, `.list-row`, `.split` rules in `kit.css`, tokens only, light and dark through the
  tokens, with no motion to hold still under reduced motion.
- Gallery specimen `list-split` ("List table, paging and split layout") shows grouped rows, an open
  row beside checked rows, the pager with sizes and the split in both themes. Visual baselines for it
  are generated in CI.
- `standards/web-ui.md` section 7 has a "List and detail" entry that says why the list part is separate. `kit/README.md` lists
  the parts.
- Tests in `kit/tests/list-split.test.tsx` (slots, groups, open and checked rows, keyboard, the checkbox
  and button never opening a row, indeterminate header, page sizes, `usePagination`, the handle by
  keyboard and pointer, clamping, controlled width, right to left, stacking and unstacking, the
  stacked stylesheet rule, axe in both layouts).

## 2026-10-22 (v0.74.0, template palette preview and reorderable tiles, #117 D-024 and D-025)

Two owner-approved design items from the consumer report #117, shipped as kit parts.

- Palette preview and scoped shortcut (#117 D-024): `CommandPalette` takes a `preview(item)` slot that
  renders a read-only pane beside the list for the active row (`previewLabel` names the region, the
  pane is hidden at 640px and below, `undefined` is passed when nothing matches). A new `scope` prop
  makes a palette answer Cmd or Ctrl and K only while focus is inside a region marked with
  `paletteScope(name)`. The global palette stays shut inside a region a mounted palette owns, and
  closing still works from anywhere. The bare `/` key (v0.68.0) follows the same rule. New
  `openScopedPalette(name)` and `paletteOwnsKey` (the rule).
  `openCommandPalette()` is unchanged. A scoped palette lists its own entry in the shortcut help.
- Reorderable tiles (#117 D-025): `useTileReorder` reconciles a saved order with the tile catalog
  (removed ids dropped, new ids appended, duplicates collapsed), returns the draggable props for
  each tile, moves with Alt and an arrow key (Home and End go to the ends) and announces each move in
  a live region (`TileReorderStatus`). Hidden tiles keep their place and are skipped. The storage is a
  contract the host implements (`TileOrderStore`, one store per person), a late read never overwrites
  a move, and a failed read or write keeps the page working and says so. `createMemoryTileOrderStore`
  is the reference store. The pure helpers `reconcileOrder`, `moveInOrder` and `placeInOrder` are
  exported. The settling reasons are closed: tests and keyboard reorder.
- Gallery specimen `palette-tiles` ("Palette preview and reorderable tiles") shows a composer with a
  scoped template search and a grid of tiles in both themes. Visual baselines are generated in CI.
- `standards/web-ui.md` section 13 describes the preview pane and the scoped shortcut rule, and the
  home section describes reorderable tiles and their acceptance test. `kit/README.md` lists the parts.
- Tests in `kit/tests/palette-preview-tiles.test.tsx` (preview follows the arrows and the no match
  case, scope rule in both directions, by name and after unmount, reconcile, moves, hidden tiles,
  drag and drop, failed read and write, late read, reset, catalog growth, axe).

## 2026-10-22 (v0.73.0, record preview and an error boundary that resets, #117 D-022 and D-023)

Two owner-approved design items from the consumer report #117, shipped as kit parts. A module no
longer needs its own record preview or its own page crash panel.

- Record preview (#117 D-022): `RecordPreviewProvider`, `RecordChip`, `useRecordPreview` and
  `createRecordRegistry` in `overlays/RecordPreview.tsx`. The host registers a loader and a body per
  record type (with an optional title, full page link and icon) and the kit owns the rest: a labelled
  `Modal`, a skeleton while loading, an `ErrorState` with Retry when the loader rejects, a stale
  load never overwrites a newer one (the previous load is aborted), and every open loads again. A
  chip for an unregistered type, or outside a provider, is plain text. A body that throws is caught
  inside the dialog. "Open full page" goes through `navigate` when the host gives one, and the
  href passes `safeHref`. New `.record-chip`, `.record-preview-body` rules, tokens only, static under
  reduced motion.
- Error boundary that resets (#117 D-023): `ErrorBoundary` takes `resetKey` (Object.is, arrays
  element by element) and `variant` (`app` is the existing full screen crash, `page` is an inline
  panel with Try again and the stack in a closed disclosure). The crash clears in the same render the
  key changes in, a crash caused by the new key stays and reports once. `PageErrorBoundary` is the
  page variant with `resetKey` required, for hosts to key by the route. New `.page-crash` rules.
- Gallery specimens `record-preview` ("Record preview") and `page-crash` ("Page error boundary").
  Visual baselines for them are generated in CI.
- `standards/web-ui.md` section 7 gains "Record preview" and "Error boundary" (registry, mounting,
  keying by route). `kit/README.md` lists the parts.
- Tests in `kit/tests/record-preview.test.tsx` (registry, loading, error and Retry, Escape and focus
  restore, keyboard open, unregistered and provider-less chips, hook outside a provider, aborted and
  stale loads, full page link, unsafe href, throwing body, axe, reset key compare, reset on key
  change, no reset without a change, new key crash, host navigation, Try again, closed stack
  disclosure, array keys, app variant, axe).

## 2026-10-22 (v0.72.0, filter panel and bounded bulk runs, #117 D-019 and D-020)

Two owner-approved design items from the consumer report #117, shipped as kit parts. A page with
several filterable columns and an action over many selected rows can now build both from the kit.

- Filter panel (#117 D-019): `FilterPanel` is a form with one typed cell per column (text, number
  and date from and to, select, multiselect, boolean and a lookup with an async loader) and Apply
  and Clear. It emits a neutral list of `{ key, op, value }` clauses (`FilterClause`) and nothing
  shaped like a host's data. `buildFilters` and `draftFromFilters` are the pure halves, and `value`
  seeds the cells from the applied list. Every cell has a visible label, ranges and multiselects
  are labelled fieldsets, and the lookup is a small local combobox (role combobox, listbox,
  arrow keys, Enter, Escape, a polite status line, an abort signal, stale answers dropped) that
  moves onto the shared kit combobox when it lands. The cells wrap to one column on a narrow screen.
- Bulk run (#117 D-020): `useBulkRun(task, { concurrency, itemKey })` runs one task per item with a
  hard cap on tasks in flight (default 4), progress counts, a per-item error list and cancel (an
  `AbortSignal` for every task, no new task after it, aborted on unmount). A failed item never
  stops the others and a second run is refused while one is active. `SelectionBar` gets `run`,
  `onCancel`, `itemNoun` and `name` (the landmark name, so several bars can share a page): a named progress bar, Cancel while running, the errors afterwards and
  a locked Clear during the run. Without `run` the bar is unchanged.
- Settling reasons closed: tests (`kit/tests/filter-bulk.test.tsx`, 30 cases including a check that
  the cap is never exceeded at caps 1, 2, 3, 4, 5 and 50, and a mutation of the cap fails them), full aria
  labelling with an axe check on the panel, the open lookup and the bar in each state, and the
  neutral clause shape.
- Gallery specimen `filter-bulk` ("Filter panel and bulk run") shows the panel with its emitted list
  and the bar idle, running and finished with errors. Visual baselines for it are generated in CI.
- `standards/web-ui.md` section 7 gains "Filter panel and bulk runs". `kit/README.md` lists the parts.

## 2026-10-22 (v0.70.0, one async Combobox with a person row, and ListControls, #117 D-012 and D-013, #115 D-009)

Three owner-approved design items from consumer reports, shipped as two kit parts. The five typeahead
variants across the shell and three tool modules are replaced by one part, and the three ported
copies of the list controls by another.

- Typeahead chooser (`#117 D-012` and `#115 D-009`): new `Combobox` in `primitives/Combobox.tsx`, one
  part over an async `search(query, signal)` that the app owns, so no directory or data shape is in
  the kit. It takes the best of each variant: the debounce and minimum length, the stale reply guard
  (now also an abort signal), the loading, empty and retryable error states, outside press to close,
  the Escape that closes the list and never the dialog around it (a non-modal layer on the kit stack),
  the exclude list, the clear after a pick, and 44px rows on touch. Keyboard follows the ARIA
  combobox pattern (`aria-activedescendant`, arrows wrap, Enter picks, Tab leaves) and a polite live
  region announces searching, the count, none and failure. `renderOption` is the row slot.
- Person picker (`#115 D-009`): a usage of `Combobox`, not a second part. `PersonOption` is the row
  (an `Avatar`, name, detail line and muted meta) over the neutral shape `{ name, detail, meta, src }`
  that an app maps its directory entry to. The directory stays in the app.
- List controls (`#117 D-013`): new `ListControls` in `primitives/ListControls.tsx` (filters, sort
  with a direction button, group by, `rightSlot`), `GroupHeader`, and the helpers `applySort`,
  `applyGrouping`, `paginate` and `usePagedState`. Neutral data shape: options are `{ id, label }`
  and filters take `{ value, label }` options, sorting and grouping read values through a getters map.
  One look from the kit tokens replaces the three copies' different looks, native selects named by a
  visible label, a direction button named for its state, and a stacked layout below 640px.
  `Pagination` gains `pageSizeOptions`, `onPageSizeChange` (a "Rows per page" select) and `loading`,
  all optional, so existing callers render as before.
- Gallery specimen `lookup-and-lists` ("Combobox and list controls") shows the person picker with
  Avatar rows, a plain-row chooser, a failing lookup with its retry, the row slot at rest, and the
  list controls with grouping and paging, in both themes. Visual baselines for it are generated in CI.
- `standards/web-ui.md` section 7 documents the typeahead chooser and the list controls, and
  `kit/README.md` lists the parts.
- Tests in `kit/tests/combobox.test.tsx` (roles, debounce and minimum, stale abort and late reply,
  loading, empty, error and retry, `onSearchError`, keyboard, pointer, `clearOnSelect`, `excludeKeys`,
  the person row, outside press, the Escape test inside a Modal, axe) and
  `kit/tests/list-controls.test.tsx` (sort, grouping, paging, the state hook, the bar, group header,
  the page size select, axe).

## 2026-10-22 (v0.69.0, module CSS scope plugin and registry generator, #117 D-006 and D-007)

Two owner-approved items from the consumer report #117, shipped as build tooling for a multi-module
shell. A shell can now scope each module's stylesheet and generate its module list from manifests
with parts from the core instead of local copies.

- Per-module CSS scope (#117 D-006): `kit/scripts/scope-css.mjs` exports `scopeModuleCss`, a PostCSS
  plugin (a plain object, no new import for the app) that builds the listed module sheets inside
  `:where([data-module="<id>"])`. `:root`, `html`, `body` and `#root` map onto the module element,
  keyframes and font faces stay global, rules inside media, supports and layer at-rules are scoped,
  and a keyframes name without the `<id>-` prefix is a warning (an error with `strictKeyframes`).
  Scoping is idempotent and a bad id fails when the plugin is created. `scopeSelector` and
  `scopeOf` are exported for tooling. `standards/web-shell.md` section 5 gains the usage and an
  acceptance test.
- Registry generator (#117 D-007): `kit/scripts/build-registry.mjs` reads the module manifests
  (`--manifests` glob, ASCII JSON) and writes one deterministic TypeScript registry (`MODULES`,
  the `ICONS` map and `FALLBACK_ICON`). It validates ids, routes, accents and unknown keys, reports
  every problem at once, and `--check` fails when the committed file is stale. A module with no icon
  gets the fallback. `standards/web-shell.md` section 3 documents it with the acceptance test.
- Module descriptor type (#117 D-007): `kit/src/shell/module.d.ts`, exported from the kit root as
  types only: `ModuleManifest`, `RegistryEntry`, `GeneratedRegistry`, `ModuleDescriptor<TRoutes>`,
  `ModuleRailEntry`, `ModuleFeedSource` and `ConfigureHost`. A module that drifts from the contract
  fails the typecheck. Section 4 of the standard describes it.
- Both scripts sync into the app's `scripts/` folder with `gen-changelog.mjs` (`SYNC_FILES` in
  `corehash.py`) and `check-consumer-neutral.py` scans them as shipped content. `kit/README.md`
  lists the three parts. `postcss` is now a declared kit dev dependency for the scope tests.
- Tests in `kit/tests/scope-css.test.ts` (selector mapping, comma lists, at-rules, keyframes, font
  faces, strict mode, listed and unlisted sheets, and the output applied in a document to prove one
  module never matches another) and `kit/tests/build-registry.test.ts` (arguments, glob, every
  manifest rule, duplicates, deterministic output, fallback icon, the staleness check for an added,
  edited and removed manifest and a hand edit, exit codes, the command line and the descriptor
  type).

## 2026-10-22 (v0.68.0, tool switcher, account menu and the search key, #117 D-005, D-008 and D-009)

Three owner-approved shell chrome items from the consumer report #117, shipped as kit parts. A
multi-module shell can now build its tool switcher, its account menu and its search key from the
kit instead of local copies.

- Tool switcher carousel (#117 D-005): `ToolSwitchButton` (a compact `rail` form for the Rail
  `brandSlot` and a `prominent` form for a screen with no rail) opens `ToolLauncher`, a full window
  `Modal` carousel of plain `LauncherTool` data (id, name, tagline, description, hue, mark,
  `external`). The focused tool sits large in the centre, the others smaller and dimmed (a ring for
  three or more, side by side for two), with its details and an Open button below. Left, Right, Home,
  End, Enter, the arrow buttons, the dots, a swipe and a tile click drive it, `useToolLauncher`
  holds the open state, returns focus to the opening control and registers the `t` shortcut in the
  help dialog. It advances on its own (`autoAdvanceMs`, `idleMs`) and holds on hover, keyboard
  focus and interaction, with a Stop button. Every duration and curve is a motion token. Under
  reduced motion nothing moves on its own, there is no Stop button and no animation. Below 640px the
  far tiles drop out and the step shrinks. Pending reads show a quiet loading line, no tools shows an
  empty state, the current tool is marked and never opens itself, an external tool is badged. New
  `.tl-*` rules in `kit.css`, tokens only. New icons `IconGrid`, `IconExternal`, `IconArrowLeft`.
- Account menu (#117 D-008): `AccountMenu` for the Rail footer, with an `AccountIdentity`, extra
  `AccountFact` rows, `AccountLink` rows (new tab, `noopener`, `safeHref`), the Light, Dark and
  System `Segmented` choice and Sign out. A rejected `onSignOut` keeps the panel open with an inline
  alert. It renders nothing without a name or an email and takes no data from anywhere. New
  `.account-*` rules in `kit.css`, new icon `IconLogOut`.
- `/` opens search (#117 D-009): `CommandPalette` binds a bare `/` and lists it in the shortcut help.
  It does not fire inside an input, textarea, select or editable region, with Ctrl, Meta, Alt or
  Shift held, on a repeat, during composition, when another handler took the key, or over another
  dialog. `slashOpens={false}` turns it off and `isSlashOpen` is the pure rule. `isTypingTarget`
  now reads the `contenteditable` attribute as well as the computed value, so an editable region is
  found where the computed value is missing.
- Gallery specimen `shell-switcher` ("Tool switcher, account menu and search key") shows both
  switch buttons and the account menu. Visual baselines for it are generated in CI.
- `standards/web-shell.md` section 10 describes the switcher, the account menu and the search key
  with their acceptance tests, `standards/web-ui.md` section 13 states when `/` fires, and
  `kit/README.md` lists the parts.
- Tests in `kit/tests/shell-switcher.test.tsx` (the pure helpers, opening and focus return, the
  shortcut in and out of fields, keyboard and pointer movement, wrap around, details, opening by
  button, Enter and tile click, external and current tools, auto-advance with hold on hover, focus
  and interaction, Stop, reduced motion, swipe, empty and pending states, account identity, facts,
  theme change, links, sign out and its failure, Escape and outside press, the `/` rules for
  inputs, textareas, selects, editable regions, modifiers, repeats, composition, handled keys and
  open dialogs, and axe on every part).

## 2026-10-22 (v0.67.0, markdown reader and fact rows, #117 D-004 and D-014)

Two owner-approved design items from the consumer report #117, shipped as kit parts. A console can
now show a document and a detail panel from the kit instead of local copies.

- Markdown reader (#117 D-004): `Markdown` renders headings, paragraphs, bold, italic, code, fenced
  code, quotes, rules, nested bullet and numbered lists with task checkboxes (named Done or Open)
  and tables, with no dependency. It is safe by default: it builds React elements only, so raw
  HTML in the source shows as plain text and no image is rendered. A link is an anchor only for
  http, https, mailto and tel (new tab, `noopener noreferrer`). A relative document link calls
  `onLink` with the target (fragment removed) so the host opens it in place, and shows as plain
  text when the host gave no handler. Every other scheme (javascript, data, vbscript, file),
  control characters inside a scheme and protocol-relative URLs render as the label with no href.
  `classifyLink` is the exported pure rule. `headingOffset` (default 1) keeps the page heading the
  only h1. A code block and a table that scroll are keyboard reachable.
- Fact rows (#117 D-014): `FactRow` (label, value or children, `mono`, `tone`, `hint`,
  `labelWidth`) and `FactList` (`label`, `gap`) are a description list, so a screen reader hears
  each label with its value. An empty value shows a dash announced as None, zero is a real value.
  Below 480px the value wraps under its label and a long value wraps instead of being cut off.
- Disclosure (#117 D-014): a button with `aria-expanded` and `aria-controls` that opens a panel,
  uncontrolled with `defaultOpen` or controlled with `open` and `onOpenChange`, an optional
  `count` and a `dense` size. The panel stays in the document while closed, hidden. The chevron
  turn is static under reduced motion.
- New `.md-*`, `.fact-*` and `.disclosure-*` rules in `kit.css`, tokens only, light and dark.
- Gallery specimens `facts` and `markdown`. Visual baselines for them are generated in CI.
- `standards/web-ui.md` describes the three parts and the markdown safety rule. `kit/README.md`
  lists them.
- Tests in `kit/tests/markdown-facts.test.tsx` (raw HTML as text, seven unsafe link targets, external
  link attributes, relative links with and without a handler, `classifyLink`, literal code, every
  block, heading offset, description list pairing, empty versus zero, standalone row, keyboard
  toggle, controlled and default open, axe on each part).

## 2026-10-22 (v0.66.0, toggle chip group and standalone chart legend, #117 D-002 and D-003)

Two owner-approved design items from the consumer report #117, shipped as kit parts.

- Multi-select toggle chip group (#117 D-002): new `ChipGroup` primitive for filters where any number
  of options can be on (`Segmented` stays one of many). `value` is the list that is on and `onChange`
  receives the new list in the order of `options`. Each chip is a button with `aria-pressed` inside one
  named group, Tab reaches every enabled chip, Space and Enter toggle it, the arrow keys, Home and End
  move focus only and skip disabled chips. An option takes a status `tone` (a dot, and a tinted fill
  and border while pressed, from the status tokens, so a consumer's per-severity inks need no local
  CSS), a `badge` and `disabled`. Chips wrap on a narrow screen and a long label truncates. New `.chip-*`
  rules in `kit.css`, tokens only, with the hover transition static under reduced motion.
- Standalone chart legend (#117 D-003): `ChartLegend` is exported from the charts entry. Items are
  `{ label, color?, line? }` and a missing colour takes the next categorical hue in order, so two
  consumers' copies collapse into one part. It is a named list a screen reader reads (the legend inside
  the kit charts stays hidden because each chart has its own data table), with a decorative swatch,
  a line swatch for threshold series and wrapping on a narrow screen. `ChartLegendItem` and
  `ChartLegendProps` are exported as types.
- Tests: `kit/tests/chip-group-legend.test.tsx` covers the group name, pressed state, any number on,
  option order of the result, Space and Enter, Tab order, arrow and Home and End focus moves, disabled
  chips, tone and badge, unknown values, the legend list, default and given colours, empty items and
  axe for both parts. The gallery shows both (a Severity filter in the tabs specimen and a Legend card in
  the data charts specimen) and so is covered by the existing axe and visual gates in both themes.
  Documented in `standards/web-ui.md` and `kit/README.md`.

## 2026-10-22 (v0.65.0, font weight tokens and line numbers in the text diff, #117 D-010 D-011)

Two approved items on #117, built as one pull request.

- Font weight tokens (#117 D-010): `tokens/tokens.json` gains `--fw-medium` 500, `--fw-semibold` 600,
  `--fw-bold` 700 and `--fw-extrabold` 800, theme independent, regenerated into `tokens.css`,
  `tokens.ts`, `tailwind.preset.cjs` (`fontWeight`: `medium`, `semibold`, `bold`, `extrabold`) and
  both WPF dictionaries (`Weight.FwMedium` and the rest, as `FontWeight`). `tokens/build.py` emits
  the new `fontWeight` type. The kit stylesheets now set those four weights from the tokens. The
  values equal the numbers they replace, so nothing renders differently. The 650 step on titles and
  stat values stays literal. Docs: `standards/web-ui.md` section 4. Gallery: font weights in the
  Type roles specimen. Tests: `kit/tests/type-roles.test.ts`.
- Line numbers in `TextDiff` (#117 D-011): new `lineNumbers` option adds an old and a new line
  number gutter. The gutter is sized to the widest number so columns never shift, uses tabular
  figures, is hidden from assistive technology and is not selected on copy, so the `+` and `-`
  markers stay the accessible signal. Off by default. `diffLines` now returns `oldNumber` and
  `newNumber` on every line (null on the side a line is absent from). Docs: `kit/README.md`.
  Gallery: Text diff with line numbers. Tests: `kit/tests/promoted-parts.test.tsx`.

## 2026-10-22 (v0.64.0, gated ops center by pull request and an honest feed, #117 G-033 to G-037)

Owner decision on #117: an ops center whose source is a repo with its own CI gate stays in the
apply-at-once class, and each release lands as a pull request that merges as soon as that CI passes.
The five gaps from the account's step reports are fixed (renumbered G-033 to G-037 in the order
posted).

- Gated ops center (#117 decision): `hermes/ops_center.py` has a pull request path, selected by
  `"apply_via": "pr"` in the entry or detected (a remote whose default branch requires status checks,
  or the repo's own pre-push guard). It syncs in an isolated worktree of the remote's default branch,
  runs the local gate before and after, pushes `chore/core-<release>`, opens the pull request, waits
  for the repo's own checks on that head with `scripts/core-ci.py wait-checks` (bounded by
  `pr_timeout_min`, default 60) and merges at once with `scripts/merge-pr.py --match-head-commit`.
  It never waits for the owner and never writes the deploy checkout. A failure or timeout closes the
  pull request, deletes the branch and leaves the pin unchanged, reported once per kind. Documented
  in `CONSUMING.md` (`ops-center`, the keys table and the class table), `ci-cd-release.md` section
  11 (new item 3, rule `ci-cd-release.11` wording) and `local-ops-app.md` section 19.
- One report issue per run (#117 G-033): `hermes/report.py` creates the consumer-report issue at most
  once per nightly. The section that creates it records its number in a run dict the nightly passes
  to both sections, and the other reads that number directly instead of the lagging issue list.
- Overlay node_modules (#117 G-034): the ops-center gate also links `<clone>/<overlay>/node_modules`
  into the worktree when the overlay is a subfolder that has one.
- `core-status.py --ci` fallback (#117 G-035): with no run of a workflow on the default branch (a
  merge gate that merges with the workflow token never starts a push run), the run on the head of the
  most recently merged pull request whose tree equals the default branch's tree stands in.
- Feed CI results (#117 G-036): `hermes/consumption.py` runs `core-status.py --json --ci`, so the
  feed no longer shows CI rules failing while CI is green. A CI rule whose result is unread counts as
  `unverified`, never `fail`, with the reason in `not_collected`.
- Approved items on closed reports (#117 G-037): `account.approved_unopened` reads every
  consumer-report issue of the account, open or closed, most recent first, so an item approved on a
  closed issue still appears.
- Closing keywords: new `checks/check-closing-refs.py` (a `checks.yml` step) fails a pull request
  whose title, body or commit message puts a closing keyword in front of a reference to a
  `consumer-report` issue, so a core merge can no longer close an account's report.
  `CONTRIBUTING.md` says to write `Refs #N` instead.
- Tests: the pull request path (merge, failed checks, refused merge, detection), the overlay
  node_modules link, exactly one issue created in a run with no open issue, the `--ci` fallback on
  fixtures, the feed's `--ci` run and unverified counts, approvals on a closed issue, and the closing
  keyword check.

## 2026-10-21 (v0.63.0, hub home blocks and pin the current page, D-015 and D-026)

Two owner-approved design items from the consumer report #117, shipped as kit parts. A multi-module
shell can now build its hub from the kit instead of a local copy.

- Hub home blocks (#117 D-015): `HubHome` lays keyed blocks out in three zones (strip, main pair,
  side) with container queries and no gap for a hidden or empty block. `FeedBlock` (skeleton while
  loading, one quiet line per unreadable source, empty state), `ActionsBlock`, `PinnedBlock` (pins
  with unpin, then recents, a recent that is pinned is not repeated), `ToolChip`, `HomeItemRow` and
  `HubLink` (a real anchor that opens through the shell on a plain click, href through `safeHref`).
  Blocks take plain data through props and never markup. `addRecent` and `sanitizeRecents` are the
  pure helpers for the host's recents list. New `.home-*` rules in `kit.css`, tokens only, with the
  hover transition static under reduced motion.
- Pin the current page (#117 D-026): `PinButton` for every module header, the `PinsStore` contract a
  host implements (snapshot, subscribe, pin, unpin, denied state, optional load), `pageAt` (the
  longest declared route, so a detail route never pins), `usePins` and `createMemoryPinsStore` (the
  reference store). The control is absent until the store has answered and when the read is denied,
  disabled with a reason at the maximum, and reports success or failure in a toast. The pinned block
  reads the same store, so the two always agree. New `IconPinOff`.
- Gallery specimen `hub-home` ("Hub home and pinned pages") shows the header control, a denied
  control and the three-zone hub in both themes. Visual baselines for it are generated in CI.
- `standards/web-shell.md` section 9 describes the hub parts, the store contract and the acceptance
  tests. `kit/README.md` lists the parts.
- Tests in `kit/tests/hub-home.test.tsx` (pin and unpin, absent when denied, full store, failed
  write, store and block in step, blocks in every state, zones and tiles, recents, `pageAt`, axe).

## 2026-10-21 (v0.62.0, type-role tokens, #117 D-016)

Approved item D-016 on #117, live report #134: the type steps a console sets by role, which the
kit lacked.

- New type tokens in `tokens/tokens.json` (theme independent, regenerated into `tokens.css`,
  `tokens.ts`, `tailwind.preset.cjs` and the WPF dictionaries): `--fs-title` 24px, `--fs-stat` 18px,
  `--fs-subtitle` 15px, `--fs-caption` 11px, `--fs-mono` 12px, `--fs-mono-caption` 11px,
  `--lh-display` 1.04, `--lh-title` 1.15, `--lh-stat` 1.1, `--lh-subtitle` 1.3, `--lh-label` 1.35,
  `--lh-caption` 1.4, `--track-stat` -0.018em, `--track-subtitle` -0.010em, `--track-label`
  0.004em, `--track-caption` 0.008em and `--track-eyebrow` 0.10em.
- Kit: the monospace captions (`.release-group-meta`, the text diff legend and body, the key cap,
  the flow node meta) now use `--fs-mono-caption`, and the two monospace body rules use `--fs-mono`.
  The values equal the sizes they replace, so nothing renders differently.
- Docs: `standards/web-ui.md` section 4 lists the type roles. Gallery: new Type roles specimen.
  Tests: `kit/tests/type-roles.test.ts`.

## 2026-10-21 (v0.61.0, page redaction script for screenshots)

- Page redaction script (#117 P-007): new `checks/redact_page.js`, one self-contained expression
  evaluated in the page right before a screenshot. It swaps the body for a static clone so a live
  re-render cannot paint real text back, replaces letters with `x` and digits with `0` in text, input
  values, placeholders and `title`, `aria-label` and `alt`, blurs images, canvases, iframes, large
  icons and every text-bearing element, and returns `count` (text nodes still holding a real letter
  or digit, must be 0), `leftover` and `cssGenerated` (rules drawing text with `attr()` or
  `counter()`, checked by eye). The `core-consumer-report` skill's screenshot step now loads it and
  refuses a capture while `count` is above 0. Covered by `kit/tests/redact-page.test.ts` and a page
  fixture, including a timer that re-renders text after the redaction.

## 2026-10-21 (v0.60.0, gauge and ring charts)

Approved consumer report item, as two generic kit chart parts.

- Gauge and RingProgress (#117 D-021, live report #134): `kit-core/charts` gets `Gauge` (a half ring)
  and `RingProgress` (a full ring with a label and sub label). Both are hand-drawn SVG with no chart
  library, the wrapper is `role="meter"` named by `label` with `aria-valuenow`, `aria-valuemin`,
  `aria-valuemax` and an `aria-valuetext` that adds the state word, and the drawing is hidden from
  assistive technology. `value` is clamped to 0 through `max` (a non-finite value or a `max` of 0 or
  less draws an empty chart). The tone comes from `thresholds` (`warning` and `danger` values, a
  higher value is worse unless `higherIsBetter`) or a fixed `tone`, and maps to the `--success`,
  `--warning` and `--danger` tokens, else `--accent`. The arc travels on `--dur-travel` and does not
  animate under reduced motion. The pure helpers `clampValue`, `fraction`, `thresholdTone` and
  `meterText` are exported too. Gallery specimens in Data charts, tests in
  `kit/tests/meter-charts.test.tsx`, and a short rule in the UI standard section 8.

## 2026-10-21 (v0.59.0, consumption classes, the ops center as approval desk, the shared consumption feed, G-031 and G-032)

The owner's principle for how a core release reaches an app, stated as a rule, with the data an ops
center needs to act as the owner's approval desk. Plus the two core fixes approved on #117.

- Two consumption classes (README "Direction", CONSUMING.md section 3, `ci-cd-release.md` section 11,
  rule `ci-cd-release.11`). Apply-at-once: an ops center (and the agent home) takes every release at
  once, nightly, behind its own gate, with rollback, as before. Approval-gated: every other app
  (product repos, hubs, multi-module shells, vendored copies) never changes without the owner's
  approval; each release arrives as a pull request and kit adoption happens through planned pull
  requests the owner approves. Nothing is applied to such an app directly. CONSUMING.md has the
  table of who does what per class.
- `core-update.yml`: new default `CORE_UPDATE_MERGE=approve`. The sync pull request opens as a draft,
  so no merge gate that merges green pull requests picks it up, and waits for the owner (approval:
  mark it ready). `wait` and `gate` stay, as the owner's standing approval for one repo. Copy the
  workflow file again.
- `hermes/nightly.py`: an open sync pull request is reported as awaiting owner approval with its CI
  state; only failing checks on it are a problem (it was a problem after a day).
- Core consumption panel (`standards/local-ops-app.md` section 19, rule `local-ops-app.19`): what an
  ops center shows per registered consumer and for the account, the approvals (one action each,
  only through the pull request or issue-comment path), the never-apply rule for approval-gated
  apps, and the acceptance tests.
- Shared feed: new `hermes/consumption.py`, run by the nightly as step 6 (`apply.consumption`, on by
  default), writes `~/.config/build-standards-core/consumption.json` atomically, format
  `build-standards-consumption/1` (schema in section 19.2): per consumer class, pin, latest, behind,
  sync pull request and CI, core-status counts, UI verdict, adoption suggestions with risk; this
  account's items awaiting a decision and approved items with no core pull request; and a `peers`
  block from every open `consumer-report` issue, with other accounts' shipped D items as
  suggestions, the new ones marked. Read-only on every remote. New entry key `sync_head` names a
  vendoring tool's pull request branch prefix. Tests in `tests/test_consumption.py`, fixtures only.
- `hermes/setup.py` prints each registered repo's class: an `ops-center` repo applies at once, any
  other mode is approval-gated.
- #117 G-031: a `vendored` repo registered report only now gets its machine record each night (the
  record only reads the clones and writes on this machine), and the report sections scan its clone
  at the root against the core clone's kit, so it appears in `nightly:candidates` and
  `nightly:changes`; the changes section lists a change of the release its copy carries.
- #117 G-032: `check-sanitised.py` and `check-consumer-neutral.py` in file mode now accept the
  account login in a raw gist link to a moved `.md` table
  (`gist.githubusercontent.com/<login>/<id>/raw/<file>.md`), the same allowance as screenshots; the
  report skill and CONTRIBUTING.md name that link form. Any other file type in that URL still fails.

## 2026-10-21 (v0.58.0, approved consumer report items: rewrite recovery, vendored release, push guards, changelog and lint sweep, report skill)

Owner-approved items from the consumer reports #115 and #117 that live in the core's own docs,
scripts and skills. Design items and the page redaction script are built by the accounts that hold
their source, not here.

- History rewritten (#115 G-001): `hermes/nightly.py` detects a core clone with no merge base with
  `origin/main`. A clean clone is reset (`fetch --tags --force`, `reset --hard origin/main`, the old
  tip kept as branch `core-before-rewrite-<sha>`) with one log line; a clone with local edits is left
  alone and the run fails with the one-line recovery command. The normal pull now fetches tags with
  `--force`. `check-core-sync.py --remote` checks out the pinned commit when it exists and the tag
  otherwise (new `corehash.checkout_pinned`), so the lock is compared by tag and content hash.
  CONSUMING.md section 6 has a "History rewritten" entry.
- Report skill (#115 G-002, G-003, G-004; #117 G-026 to G-030): the core clone is the `core` key of
  `consumer.json`; a count the pinned `core-status.py` lacks comes from the core clone's copy run
  against the overlay, or reads `not collected: key added after the pin`; ways are written by neutral
  label (workflow, apply-at-once, vendored, agent-home); the screenshot scrub freezes the page as a
  static clone, replaces letters and digits, removes CSS-generated text (`attr()`, `counter()`) and
  counts what is left; a v1 report's `D<n>` gaps carry over as `G-nnn`; the body stays under 65,536
  characters, with whole tables moved to a gist file. The issue template and CONTRIBUTING.md say the
  same, and that the checks see only the file passed to them, so a comment is checked the same way.
- Screenshot hosting (#117 G-027, decided): `check-sanitised.py --file` and
  `check-consumer-neutral.py --file` accept the account login inside a raw gist image URL
  (`gist.githubusercontent.com/<login>/<id>/raw/<file>.png`), the posting account's own public
  login, and still check everything else. Shipped files never get the allowance.
- Push guards (#115 G-005): `hermes/setup.py --ui OWNER/REPO=ops-center:PATH` looks for a pre-push
  hook, branch protection or an active ruleset on the default branch and prints which mode fits; the
  nightly's failure line names a refusing pre-push hook and the two fixes. CONSUMING.md section 3.
- Vendored release (#117 G-025): the vendored record holds the release the copy carries, from the
  vendoring tool's pin file (`pin` on the entry) or the recorded source hash matched against each
  release in the core clone (new `nightly.source_hash_at`), never the newest release; it records
  `latest` and `behind`. `core-status.py --vendored` prints `behind` and exits 3; `--latest` reads
  the newest release through gh. A record with neither source is reported, not guessed.
- Report-only registration (#117 G-024): CONSUMING.md section 5 explains how a machine whose repos
  take the core through its own local job joins the report; `setup.py --report-only` writes
  `"apply": false` on the entry and the nightly skips its apply.
- Per-PR changelog (#115 P-001): new `core-ci.py changelog-entries` (a second step of the
  `changelog` job in `core-ci.yml`; copy the workflow again), on with the parameters row
  `Changelog entries` = `per-pr`: exactly one new entry per pull request in the fixed heading,
  newest first, every older entry byte for byte; a pull request that touches only the sync's overlay
  paths is exempt; an unknown base fails in CI. New should rule docs-and-changelog.md 1.9. The
  core's own `checks/check-changelog.py` now fails closed in CI on an unknown base or diff and
  still skips with a line on a local run.
- Lint sweep (#115 P-002): new template `lint-sweep.yml`, weekly and on demand, runs the overlay
  lints and the repo's `Lint sweep command` over the whole tree and keeps one `lint-sweep` issue:
  opened once, then updated, never a second, closed on green. SHA-pinned, `CORE_CI_RUNNER` as in the
  other templates. New should rule ci-cd-release.md 2.1; `core-status.py --ci` reads its run when
  it is installed.
- Required checks by repo shape (#117 e.2 #3): ci-cd-release.md section 2 opens with a table for a
  single hub app, a monorepo with IaC, a docs-only repo and a local ops center, built on the
  `core-ci.yml` job names; the hub's full list follows it.
- Bounded own-PR merge lane (#117 e.2 #5, owner decision 2026-10-21): automation-safety.md section
  8 and rule 1.10, and pr-review-and-merge.md section 5: a standing lane may bypass the approval
  count on the owner's own pull requests only, never a red check, a freeze, a hold label or an
  escalation, only while its switch is on, and it logs each bypass. New rule automation-safety.8.
- Trust holds (#117 P-001): pr-review-and-merge.md section 4 adds three hold kinds (first PR of a new
  app, an author's first N merged PRs, device-shipped paths) and "a failed lookup holds". New rule
  pr-review-and-merge.4 and two parameters rows.
- Handled decisions (#117 P-002): automation-safety.md rule 1.6 adds that a handled item aliases a
  regenerated one unless there is new source evidence dated after the decision, that model prose is
  never evidence, and the acceptance test.

## 2026-10-20 (v0.57.0, sync merges after CI, required checks, kit peers, ASCII in every file)

- `core-update.yml` never uses `gh pr merge --auto` again: on a repo with no required status checks
  GitHub merged the sync pull request at once, before CI (consumer report, #115). The job now waits
  for every check on the pull request's head commit (`core-ci.py wait-checks`: every core-ci job
  present, all complete and green on two reads in a row, `CORE_UPDATE_WAIT_MINUTES`, default 60) and
  squash merges that commit with `merge-pr.py --match-head-commit`; a failure or the timeout leaves
  the pull request open. `CORE_UPDATE_MERGE=gate` leaves the merge to the repo's own merge gate.
  The workflow file changed: copy it again.
- `hermes/setup.py --ui OWNER/REPO` refuses a `workflow` repo whose default branch requires no
  status checks (branch protection, an active ruleset, or a `REQUIRED_CHECKS` list in a workflow, read
  through gh). `--allow-no-required-checks` registers it anyway with a warning.
- New `core-ci.py required-checks`: which core-ci jobs the merge gate does not require; `--fix`
  prints, never runs, the command that adds them. `core-status.py --ci` (or `--required-json FILE`)
  lists missing jobs as a problem when `core-ci.yml` is installed.
- New `core-ci.py kit-peers` and the `kit-peers` job in `core-ci.yml` (copy the workflow again): no
  file the kit root reaches imports an optional peer, every tsconfig that includes the whole kit copy
  excludes each optional entry whose peer the app does not declare, and with `tsc` installed the copy
  typechecks with those peers blocked (#115). The core's `kit.yml` runs `npm run typecheck:nopeers`
  and `checks.yml` runs `kit-peers` over `kit/src`.
- ASCII in every file: new rule pr-review-and-merge.md 1.19. The `ascii` job reads every tracked text
  file by default (binaries, lockfiles, synced copies and `targets.map` destinations skipped); the
  ASCII patterns parameter still narrows it and says so. Existing non-ASCII files take a time-boxed
  exception per path, never a script or XAML file. `checks/check-ascii.py` uses the same selection.

## 2026-10-20 (v0.56.0, consumer report v2: data-driven report, report skill, nightly changes section)

- The `consumer-report` issue template and the CONTRIBUTING.md outline are rewritten as a
  data-driven report: a. machine and ways in (role-labelled `consumer.json`, nightly jobs, way,
  pin, `core-status --json` counts and UI verdict per repo), b. design inventory per app (tokens,
  shell, every part with its source, interaction, typography and density, light and dark,
  layout-only screenshots in both themes), c. a part-by-part design diff against the kit at the
  pinned release, d. functionality inventory and an adoption risk table, e. practice and CI,
  f. gaps in the core's instructions, g. changes since the last report. Proposal items carry stable
  account-scoped ids (`D-nnn`, `P-nnn`, `G-nnn`) so the owner approves or rejects each one; each
  item states ready or settling, evidence, and what changes in the core. Data that could not be
  collected is written as "not collected" with the reason.
- New shared Hermes skill `core-consumer-report`: the step-by-step procedure to collect that data
  from real state, sanitise it, run `check-sanitised.py --file` and `check-consumer-neutral.py
  --file`, and update the account's single report issue in place, keeping the nightly marker
  sections. Registered in `hermes/README.md` section 2; the nightly's skill sync installs it.
- CONSUMING.md section 7 and the template give the one-line command:
  `hermes chat -Q -s core-consumer-report -q "Produce and file this account's consumer report now, following the core-consumer-report skill."`,
  and the fallback for an agent without Hermes.
- `hermes/report.py` keeps a second marked section `nightly:changes` current: per registered UI
  repo (hashed label), local parts added, removed or with a changed signature, lint counts for
  local tokens, accents and kit-class restyles, core-status count deltas and new local parts that
  match a kit role. State lives in `~/.config/build-standards-core/`; the issue is edited only when
  the section changes, and the sanitiser holds it on a hit. Tests: `tests/test_nightly_changes.py`.
- CONTRIBUTING.md "Sanitising evidence" uses the checks' `--file` mode on the draft.
- Fix: the nightly candidates section was recomputed per repo, so with several UI repos only the
  last repo's candidates survived. `report.update` now takes every registered UI repo, computes
  candidates in one pass, groups them per repo under the same hashed label as the changes section,
  and edits the issue at most once per nightly. Test with two repos in `tests/test_nightly_report.py`.
- The skill's screenshot upload is the tested path: a secret gist made from a text file, PNGs pushed
  into it with git, each raw URL checked.

## 2026-10-20 (v0.55.2, overlay CI fits a private monorepo)

- `core-ci.py python-config` ignores ruff configs inside the synced copies (the core's own lint
  fixtures in `lint-core/` are not the consumer's config).
- The content hash skips tool caches (`.ruff_cache`, `__pycache__`, `.pytest_cache`, `.mypy_cache`), so
  running ruff or Python over a synced copy no longer reads as drift.
- `core-drift.yml` and `core-update.yml` take the same `CORE_CI_RUNNER` variable as `core-ci.yml`,
  so a repo with no hosted minutes runs them on its own runner.
- The core's `visual.yml` pins its test image by digest, and CI lints every core workflow.

## 2026-10-20 (v0.55.1, python-config reads every ruff config in a monorepo)

- `core-ci.py python-config` checks every tracked ruff config at any depth (`ruff.toml`, `.ruff.toml`,
  or a `pyproject.toml` with `[tool.ruff]`), each against the Python floor. It read the repo root
  only, so a monorepo with one config per app always failed. Test added.

## 2026-10-20 (v0.55.0, template CI workflow, proof records, merge-pr from any worktree)

- New template workflow `templates/overlay/.github/workflows/core-ci.yml`, copied with the overlay
  like `core-drift.yml`, and its checks in `templates/overlay/scripts/core-ci.py` (standard library,
  refreshed by every sync): `secret-scan` (gitleaks 8.30.1 pinned by sha256, the base commit's
  config, ignore files and allow comments off), `workflow-lint`, `ascii`, `pr-title`, `commitlint`,
  `attribution` (with an optional hashed private term guard), `identity`, `changelog`, `python`
  (floor interpreter, committed ruff config, hash-pinned ruff 0.16.10, the test command),
  `powershell` (parser and `PSUseCompatibleSyntax` with PSScriptAnalyzer 1.25.0 pinned by sha256)
  and `node-pin`. Every action is pinned by full commit sha with a version comment; the existing
  template workflows and core `checks.yml` are pinned the same way. New parameters rows for the
  values the jobs read.
- `rules.json`: 11 rules retagged from `review` back to `overlay-ci`, each naming the workflow and
  its jobs (`check.workflow`, `check.jobs`) with an acceptance line naming them:
  secrets-and-credentials 1.8, pr-review-and-merge 1.2 and 1.4, docs-and-changelog 1.3,
  ci-cd-release 1 and 3, scripting-python 1.1 and 1.10, scripting-powershell 1.7,
  wpf-design-system 6.1, wpf-powershell-gui 6. `check-rules.py` fails an `overlay-ci` rule whose
  workflow or job does not exist in the template. The docs' acceptance lines match.
- `core-status.py`: an `overlay-ci` rule fails when its workflow or job is not installed, and
  passes or fails from the job's result with `--ci` (latest default-branch run) or `--ci-results
  FILE`. New consumer-owned `standards-local/proofs.json` records how a rule is proved (ci job,
  test file or dated review); a valid record reports the rule `proved`, counted apart from `pass`,
  and an unknown rule, weaker kind, missing file or job, or stale review is a problem. A missing
  `Stacks` row in `parameters.md` is now a problem and fails `--require-lint-config`, which
  otherwise checked nothing.
- `merge-pr.py`: no longer passes `--delete-branch` to `gh pr merge`, whose local step failed from a
  worktree whose base branch is checked out elsewhere or from a detached HEAD after the merge had
  landed, and was then reported as a refusal. The remote branch is deleted through the API and the
  local branch only when no worktree holds it; a non-zero gh exit on a merged PR is never reported
  as refused.
- Tests in `tests/test_core_ci.py`, including a planted secret the scan must catch despite an ignore
  file, an allow comment and a permissive config in the same PR. Core CI installs the pinned scanner
  for it and lints the template workflows.
- The core's own `kit.yml`, `visual.yml` and `gallery-release.yml` pin every action by full commit SHA.

## 2026-10-20 (v0.54.0, token-efficiency standard for an agent home)

- New `hermes/token-efficiency.md`: where an agent home's model spend goes and the setting for each
  part (cache lifetime per session source, compression and pruning, shell output and terse voice,
  delegation pinning and turn ceiling, budgets for scheduled jobs and sub-agents). Source: the
  agent-home token audit of 2026-10-13 (30 days of per-call usage). Values the audit did not
  measure (prune threshold, turn ceiling, per-job budgets, tool savings) are not invented: each
  has the measurement that sets it.
- `hermes/configurations.md` section 11, `hermes/README.md`, `README.md` and `CONSUMING.md` point at it.

## 2026-10-20 (v0.53.0, consumer report audit: every open item closed or marked)

Every item in consumer reports #115 and #117 was checked against v0.52.0; the checklist is in #118.
This release closes every item that was partly or not done and is not settling.

- Shared denylist: `checks/denylist.txt` named the terms it protects. It is now
  `checks/denylist.sha256` (sha256 per term); `check-sanitised.py` hashes every span of one to four
  words and reports a hit by place, never by term, and `--hash TERM` prints the line to add.
  `ci-cd-release.md` section 2 states the private term guard rule.
- Owner decisions on three settling items: the pre-run gate library stays a documented pattern
  (`hermes/configurations.md` 16); count floors and change caps are registered as a `should` rule
  (`automation-safety.7`); `ButtonLink` is documented in the kit README.
- `rules.json`: 33 new entries for rules added in v0.50.0, v0.52.0 and here (web-shell 1 to 10,
  web-api-runtime 1.7, 3.3, 5.7 and 7, web-ui 12 and 26, notifications 9, local-ops-app 17 and 18,
  data-safety-sqlite 7.1 to 7.4, iac-governance 7, pr-review-and-merge 3, secrets 2, web-build 4,
  7, 8.1 and 10); five section entries extended for the rules added to them.
- `web-api-runtime.md`: group lookups limited to referenced groups, batched (20 ids, 4 in flight),
  400 and 429 handling and a generation guard (1.7); no CORS at the hosting platform (3.3); export
  retry at 2, 5 and 10 seconds with a 2,000-span buffer (5.7).
- `web-shell.md`: platform sign-in as its own column in the client-runtime table (no browser
  token, sections 1, 2 and 5.2 do not apply); no silent sign-in frame in a module; the shared
  descriptor type and host hook; font faces, root selectors and portals under the module scope;
  new section 10 (one `AppShell` per module, rail `brandSlot`, mount, route, adding a module).
- `web-build.md`: `ToolManifest` gains `visibleTo`, `hiddenWithPermission` and `hue`, `NavLink`
  gains `previewFlag`, with the helpers and a test; the `TOOLS` array and `ICON_MAP` rule are for a
  single app; search indexes file text with a highlighted passage and reports index health.
- `rbac.md`: preview ceiling and stored-role drift. `iac-governance.md`: vendor secrets as tagged
  placeholders; the lock rule points pipeline deletes at the destroy workflow.
- `ci-cd-release.md`: merges use the declared method, a quiet period with one merge per pass,
  branch deploys that never hold the deploy token, ringed device releases.
  `pr-review-and-merge.md`: the review bot as a fail-closed required check; the triage marker
  parser ships as the overlay's `scripts/triage_marker.py` with a self-test.
- Kit: `kitThemeInit()` (a Vite HTML transform) and `hasCurrentThemeInit()` in the new
  `theme-init` entry deliver the theme script without pasting; `web-ui.md` section 12 and the kit
  README say so. The kit README documents `iconBadge` and `brandSlot`.
- Overlay: `core-status.py --require-lint-config` fails a declared stack with no lint config, and
  `core-drift.yml` runs it. `core-status.py` reports a local component named like a kit export in a
  file that never imports the kit as a stand-in, so the UI stays partial. The overlay README names
  `standards-local/` as the only consumer-owned folder and says where a consumer's own scripts go.
- `hermes/setup.py`: `--claude`, `--no-claude`, `--safe-restart` and `--no-safe-restart`; it
  removes the wrapper scripts of retired core jobs it wrote. `CONSUMING.md` lists each config key
  with the release that added it and points the scope rule at the CONTRIBUTING test, as does the
  generated `core-practices` skill. `claude/README.md` says what "required" means in the opt-in step.
- Safe restart: a chat turn in flight (a live, unexpired turn lease) counts as busy, and an
  unreadable model slot or cron run list counts as busy, with tests.
- `check-hermes-skills.py` fails a hand-written shared skill that carries a date or a ticket id.
- `hermes/configurations.md`: signal-only script jobs, the weekly dependency-major review, memory
  and context jobs, and the plugin-directory route for a runtime that cannot see entry points.
- `lint/README.md`: UI009 and UI010 in the table; the ratchet is not for a UI consumer.
  `kit/MIGRATION.md`: optional kit entries excluded from the typecheck, and the path for an app the
  core was taken from. README vendoring: word-boundary deny terms, optional entries left out whole.
- `local-ops-app.md`: the stack rows name the kit as the only UI and chart library; the first
  sign-in never takes focus. `secrets-and-credentials.md`: a row for a local job calling a
  user-delegated API.
- `wpf-powershell-gui.md`: the three remaining empty `catch` blocks report their error.
  `wpf-design-system.md`: no nav active bar in the fixed dimensions.
- `CHANGELOG.md`: every older heading carries the release that shipped it, the missing v0.31.0
  heading is restored, the v0.48.0 to v0.52.0 headings carry their release date in version order,
  and an issue link is a bare number.

## 2026-10-20 (v0.52.0, new patterns and kit fixes from consumer reports)

- Kit: a critical banner carries `role="alert"` (critical only). A numeric table header aligns
  right (`.table th.cell-num`). `NavItem` takes `iconBadge` (a count or `'dot'`, defaults to a
  numeric `badge`) shown on the icon while the rail is collapsed. `Rail` takes `brandSlot` for a
  tool switcher. New `ButtonLink` renders an anchor through `safeHref`. The accent names ship as
  data in `accents.json` (export `./accents.json`).
- Tokens: `tokens/layers.css` declares `@layer base, core;`.
- Standards: new `standards/web-shell.md` (multi-module shell), web-build 8.1 one local gate and
  section 12, email renderer and CI guard (notifications 9), count floors and change caps
  (automation-safety 7), hash-checked plans and split deletes (iac-governance 7), bearer rules and
  dev identity (web-api-runtime 7), heartbeat watch and runner-lost alert (local-ops-app 17 and
  18), pre-run gate library (hermes/configurations 16).

## 2026-10-20 (v0.51.0, PowerShell, WPF and logging fixes)

- One logger: `wpf-powershell-gui.md` section 8 and the scaffold no longer carry their own
  `Write-CMTraceLog`; both point at `cmtrace-logging.md` section 2. The old copy defaulted the
  component to the script path and lacked the null-path guard, ASCII scrub and rotation. The log
  path snippet creates the folder with .NET and sets `$script:LogComponent`.
- `Write-Warning` and stdout: `Write-CMTraceLog` skips its failure warning when
  `$script:LogQuiet` is `$true`. `cmtrace-logging.md` section 7 states the `powershell.exe -File`
  rule and the test (stdout is exactly `True` or `False`, with a valid and an unwritable log path).
- Trial switch naming: `TrialRun` is canonical; `WhatIf`, `Trial`, `TrialMode` and `TestMode` stay
  accepted aliases. The CI row in `cmtrace-logging.md` lists `TrialRun`. `standards/rules.json`
  `scripting-powershell.1.2` and the generated `core-practices` skill say the same. No lint under
  `lint/` checks these names.
- `wpf-powershell-gui.md`: "four make the difference" is now "three" (items 9 to 11). The NuGet
  bootstrap example captures its error instead of an empty catch. The owner-account capture prompt
  uses a named constant instead of a literal account id. The reference path is no longer broken by
  a mechanical name replacement, and the section 12 heading reads as a heading.
- `wpf-design-system.md`: the sidebar avatar uses neutral initials. The tracked-label example no
  longer sets `Margin` on a `Run` (invalid); it uses an `InlineUIContainer`. The TextBox template
  takes `Padding` on the border, as section 3 of the GUI doc says. The TabItem template draws a
  hairline pill instead of an accent bottom border, matching the no-edge-bar rule.

## 2026-10-20 (v0.50.1, generated core-practices skill keeps the rule level)

- `hermes/build_skills.py` writes the `level` of each rule (`must` or `should`) into a new Level
  column. It dropped it, so a `should` rule read as mandatory in the generated skill. The skill
  intro now says what each level means. `--self-test` proves the level survives, and CI runs it.

## 2026-10-20 (v0.50.0, web, API, auth, data and CI standards fixes)

- `rbac.md`: audit and server-side View-As are `[target]` (phase 3, in review), no longer `[enforced]`. Rule 1.3 now says every route is covered by at least one guard and may stack a blanket guard with a specific one. `hasPermission` is `checkPermission`. The `accessPrefixes` field is declared in `ToolManifest` (`web-build.md`). The old standard name is a link. App-role claims are not an evaluator input.
- `web-build.md`: the dev bypass is development or test only, with a boot preflight.
- `web-api-runtime.md`: writes include every POST not on a read-shaped allowlist, the origin guard returns 403 from whichever layer refuses, no stock access logger, the shared package carries security helpers, new rules 6.3 (full bearer validation) and 6.4 (dev identity).
- `web-client-runtime.md`: scope covers polling apps, either MSAL cache policy qualifies, new rules 1.3 (validated return target) and 1.4 (account change clears state).
- `pr-review-and-merge.md` and `ci-cd-release.md`: the merge commit rule and the `identity` check no longer conflict (merge commit noreply, branch commits may use the organisation address), garbled text fixed, core sync PRs are exempt from the changelog entry rule.
- `secrets-and-credentials.md`: named 0600 token cache exception and the long-lived token (classic PAT) risk path.
- `docs-and-changelog.md`: 1.3 is a review rule, `check-changelog.py` is not proof of it.
- `identity-and-people-data.md` has numbered sections. `rules.json` gains entries for it and `notifications.md` and the new rules above.
- `rules.json`: the 31 rules tagged `overlay-ci` that have no template workflow are retagged `review`. No new template workflow ships because actions must be pinned by SHA and none is vetted.
- `hermes/configurations.md` and `hermes/tools.json`: usage ledger retention.
- `web-ui.md`: rule 9 covers the hub as home in a multi-tool shell, the accent in a multi-tool shell and the kit's exported accent list, a Home button row in section 25, vendored-consumer adoption proof, theme script injected from the kit, new section 26 (several apps on one origin, `appId`).
- `local-ops-app.md`: one deny-by-default gate for Host, Origin, headers and body cap, with a route-table test.
- `pr-review-and-merge.md`: declared merge method and merge queue, one branch pattern parameter, one triage marker pattern shared by lane and planner, changelog entry timing when the docs home is elsewhere.
- `ci-cd-release.md`, `secrets-and-credentials.md`, `web-build.md`: free-plan assumption and paid-plan exception, monorepo version exception, deploy health on three polls from a newer process, named-operator approval fallback, auth model per app type, one Node pin across workspaces.
- `data-safety-sqlite.md`: new section 7 (server databases, backups and restore drills, migration screen, audit chain).
- `hermes/configurations.md`: skill date and ticket count, idle proof covers every runtime for safe restart.
- `iac-governance.md`, `scripting-python.md`, `scripting-powershell.md`: leftover `overlay-ci` acceptance labels retagged `review`.
- Not changed here: the generated `core-practices` skill still drops `level` (fix is in `hermes/build_skills.py`, owned by another PR).
- Note on history: older headings without a version (for example `2026-10-12 (single token source)`) and the missing v0.31.0 heading are left as they are. v0.31.0 was never published as a heading; v0.30.0 is followed by v0.32.0.

## 2026-10-20 (v0.49.0, nightly: modes, config v2, ops-center apply-at-once, vendored record, upward report)

- Nightly UI modes: `workflow`, `ops-center` and `vendored`. `local` stays as an alias of `ops-center`.
- Config version 2. A version 1 `consumer.json` is migrated in place with `consumer.json.v1.bak` beside it.
  `apply.claude` and `apply.safe_restart` default off; the claude step is skipped quietly when the CLI is
  absent. `apply_setup.py --safe-restart` installs the safe restart job only on request.
- `hermes/ops_center.py`: apply at once behind a local gate. The gate runs on the current pin first, in an
  isolated worktree of the committed default branch; the sync lands only when it passes before and after,
  and rolls back otherwise. A failure on the current pin is reported as the consumer's.
- `vendored` mode keeps `{release, source_hash}` on the operator machine; `core-status.py --vendored` reads it.
- `core-status.py`: a declared stack whose lint has no config is a failure, not a silent skip.
- `check-exceptions.py` flags a baseline file whose `EXC-` ids are not in the exceptions table.
- `hermes/report.py`: one `consumer-report` issue per account, one machine-owned section, edited only when
  it changed, sanitised first, never a pull request.
- `check-sanitised.py` and `check-consumer-neutral.py` gain `--file`; the neutral check matches whole words.
- New `checks/check-kit-comments.py`; kit comments no longer name a doc file.
- `tests/` with unit tests, run in CI.

## 2026-10-20 (v0.48.0, the core states what it is for: one direction, four ways in, one way up)

- **README gains a `Direction` section**: the core is the mandatory baseline for UI design, web
  frontend and backend practice, proven CI workflows, and agent runtime practice. It names the
  four ways to take the core (`workflow`, `ops-center`, `vendored`, `agent-home`), the
  baseline-first rule (sync and adapt through call-site-keeping adapters before any swap),
  core-owned vs consumer-owned paths, and the rule that the core names no build: a build
  contributes designs by role, never by name. "Consuming the core", "What an overlay may and
  may not do" and "Contributing back" now match it. (#118, #115, #117)
- **CONSUMING.md rewritten as the agent's runbook**: setup per way, a table of every step the
  nightly applies with what it changes and its opt-out key, `consumer.json` v2 with every key
  and default, and the upward path. The nightly never installs `caveman-compress`: one truth
  with `hermes/configurations.md` 11.3. (#115, #117)
- **CONTRIBUTING.md gains "Reporting from a consumer"**, and the new issue template
  `.github/ISSUE_TEMPLATE/consumer-report.md` carries its outline: one report issue per
  account, labels `consumer-report` and `settling`, the owner approves items and the owning
  account opens the pull request. The scope test resolves "contribute it back" against
  "machine-specific stays local": parameterise it or keep it local. Evidence rules:
  layout-only screenshots, measured numbers as ratios and deltas. A repo the core was first
  taken from feeds later changes as any other consumer does, pull request by pull request.
  Core changelog issue references are bare numbers, never owner-qualified URLs. (#115, #117)
- `kit/MIGRATION.md` gains step 0, baseline-first: sync first, adapters that keep call sites
  where they are, and a monorepo's shared UI package as the baseline plus additions;
  `standards/web-ui.md` 0.11 counts adapters over kit parts as adoption and local parts
  duplicating a kit role as not. (#115, #117)
- `standards/local-ops-app.md` gains the overlay row and the deploy rule: the app consumes
  the core in the `ops-center` way, kit from `kit-core/`, tokens from `tokens-core/`, local
  additions in `src/`, and the build runs against the synced copies. (#117)

## 2026-10-19 (v0.47.4, Hermes config guidance: reasoning key, fallback proof, board retirement)

- `hermes/configurations.md` names `agent.reasoning_overrides`, the key Hermes reads, instead of
  `prompt_caching.reasoning_overrides`.
- New section 15: prove the fallback with a stub-model run, the built-in `default` board cannot be
  removed, and the order for retiring a board.

## 2026-10-19 (v0.47.3, overlay keeps the core source on upgrade)

- `corehash.core_repo()` records a legacy `repo=` lock value as `core_repo` in the machine-local
  `consumer.json` the first time it falls back to it. The sync rewrites the lock without that line,
  so an overlay set up before `hermes/setup.py` recorded `core_repo` failed its sync handover and
  every later run with "Cannot tell where the core lives". A config it cannot parse or write is left
  alone and reported.

## 2026-10-19 (v0.47.2, nightly calls the Claude Code step quietly)

- `hermes/nightly.py` runs `apply_claude.py --quiet`. Without it, a clean run printed "claude setup
  matches the core decisions", which the nightly counts as a problem, so a consumer with nothing to
  change failed the job with exit 1.

## 2026-10-19 (v0.47.1, caveman-compress checks its tools only when a file is due)

- `apply_claude.py` decides which registered memory files are due (new or changed and at least
  `min_bytes`) before it looks for the caveman-compress skill, Python 3.10+ and the `claude` CLI. A
  consumer whose memory file is under the threshold no longer fails the nightly sync on tools it
  does not need. A due file with the tools missing still reports MISSING and names the file.

## 2026-10-18 (v0.47.0, kit wave 2: app library parts promoted)

- Three optional kit entries, each on an optional peer dependency so the kit root keeps zero
  runtime dependencies: `kit-core/charts` (recharts), `kit-core/graph` (`@xyflow/react`, with
  `graph.css`) and `kit-core/api-reference` (Scalar, with `api-reference.css`, themed by the kit
  tokens, following the kit theme, no fonts and no telemetry).
- Root parts: `FormSection`, `ErrorState`, `SelectionBar`, `ListFooter`, the media query hooks, a
  removable `Badge`, `ProgressBar meter`, `Skeleton variant="list"`, `data-tip-side` placement and a
  `selection` prop on `Table`.
- `CardHead` gains `variant` (`card`, `panel`, `label`), `count` and `level` instead of a second
  section head part. `kit/MIGRATION.md` maps the old app part names onto the kit parts.
- Vendor sheets load into `core.vendor`, nested in `core`, so the core sheets keep one layer block.
- Gallery specimens for every new part. Visual baselines for the new specimens come from the visual
  workflow dispatch. The gallery page state sizes to its content, so the wayfinding baseline no
  longer grows with the gallery length.

## 2026-10-18 (v0.46.0, Claude Code secrets rule)

- `claude/tools.json` gains the `mcp-secrets` rule (a literal token in the user config is reported) and
  the advisory `claude-ai-connectors` rule. `apply_claude.py` checks the first nightly.

## 2026-10-18 (v0.45.0, Claude Code setup standard)

- New `claude/` registry and `apply_claude.py`, run by the nightly sync: rtk hook, context-mode,
  codebase-memory-mcp as the single code-graph standard at user scope, token-savior rejected, and
  caveman-compress mandatory for the user-level memory file. No per-session or per-repo commands.
- `hermes/configurations.md` section 11.3 points at it.

## 2026-10-18 (v0.44.0, safe restart in the nightly sync)

- The nightly sync now installs and refreshes the safe restart job on macOS: both scripts, the
  launchd agent and the job, created paused. Consumers stay in lockstep with no manual install.

## 2026-10-18 (v0.43.0, safe Hermes restart)

- New `hermes/safe-restart/` and `hermes/configurations.md` section 14: a self-disabling restart job
  that waits for idle work, restarts Hermes once from outside the gateway, verifies it and reports.

## 2026-10-18 (v0.42.0, local model guidance for Hermes)

- New `hermes/configurations.md` section 13 and shared skill `core-local-model`: set the real
  per-slot window, cap cron, kanban and gateway concurrency to the slot count (kanban has no default
  cap), treat long timeouts as a capacity signal, and route every failure to a human.

## 2026-10-18 (v0.41.0, parts promoted from a consumer library, and the kit as a workspace package)

- Kit: new `Breadcrumb` and `Pagination`, `Mono`, `RelativeTime`, `CopyButton` (announces the copy),
  `formatRelative` and `freshness`, `Forbidden` and `NotFound` page states, `SearchInput` (with an
  optional focus hotkey), `ProgressBar` (determinate or indeterminate), `TextDiff` with `diffLines`,
  `ImpersonationBanner`, the crash-screen `ErrorBoundary`, and the `IconShield` and `IconCopy` icons.
  They were generic parts of a consumer's own library; app branding and heavy-dependency parts stay
  in the app.
- The overlay sync writes `kit-core/package.json` (from `kit/consumer/package.json`), so a monorepo
  adds the synced kit to its workspace and imports `kit-core` with no path alias. The content hash
  skips `node_modules`, `dist` and `.tsbuildinfo` inside a synced copy, so installing is never drift.
- kit/README.md: the workspace route, and how an app's own component library becomes a layer on the
  kit instead of being deleted. MIGRATION.md points to it.

## 2026-10-17 (v0.40.1, an excepted UI adoption passes the drift check)

- `core-status.py` reports `ui: excepted` instead of `partial` while an active, named exception covers
  web-ui.md 0.11, so `--require-ui-adopted` passes during a dated migration. The exception still expires
  and CI fails once its review date passes.

## 2026-10-17 (v0.40.0, the UI is adopted whole or not at all)

- New rule web-ui.md 0.11: a UI consumer uses the shell, tokens and kit as shipped. Syncing the overlay
  is not adoption. Lint rule UI010 flags any app stylesheet that redefines a core token, a baseline in
  `ui-lint.json` is refused, and `core-status.py` reports `ui: adopted` or `partial`
  (`--require-ui-adopted` fails the drift workflow). `kit/MIGRATION.md` gives the order.
- Kit: new `Alert` (inline status message), `Select size="sm"`, a keyboard-operable clickable `Card`
  (`interactive` with `onClick`), the `--text-on-accent` token, and the app font and ink on `body` so
  portaled parts match.
- Fixes the gaps a consumer raised in #101.

## 2026-10-17 (v0.39.1, known history is allowlisted in check-authors)

- `checks/check-authors.py` skips the commits already in `main` whose author email is not a noreply
  address (squash merges before `merge-pr.py` existed), listed by full hash. Rewriting `main` was
  rejected: it would break every clone and tag. New commits are still checked.

## 2026-10-17 (v0.39.0, merges never write a personal or work email into history)

- New rule `pr-review-and-merge.md 1.18` (registered, check core-ci): a squash or merge commit carries only a
  noreply author email. GitHub builds the squash commit with the opener's primary account email even when
  every branch commit is noreply, which put a work address into this repo's main. The rule asks for three
  layers: the account keeps its email private, clones set a noreply `user.email`, and merges go through the new
  overlay script `scripts/merge-pr.py`, which squash merges with `--author-email <id>+<login>@users.noreply...`,
  reads the merge commit back and exits 1 on any other address. Section 5 and the checklist carry the flag.
- `merge-pr.py` ships to every overlay on the next sync (it is in the refreshed overlay scripts).
- CONTRIBUTING.md tells contributors to merge that way.

## 2026-10-17 (v0.38.0, an overlay never names the core's owner)

- **The overlay `standards.lock` no longer carries a `repo=` line.** The source is resolved on the machine
  that runs the scripts: `CORE_REPO` in the environment (CI sets it from a repository variable, which
  `core-update.yml` now reads), then `core_repo` in the machine-local `consumer.json`, which
  `hermes/setup.py` writes from the core clone's own remote and `nightly.py` passes to the overlay scripts.
  A sync rewrites an old lock without the line. `scripts/check-core-sync.py` (the offline drift check every
  overlay runs) now fails if a lock names a repo, so the leak cannot come back. `core-status.py` no longer
  prints or reports the repo. Existing overlays pick all of this up on their next sync.
- New `checks/check-consumer-neutral.py` (in CI) fails when anything that ships to a consumer (standards,
  tokens, lint, kit source, the overlay template, the Hermes skills) names the owner login or core repo slug
  read from the clone's origin remote or a private denylist.
- `checks/check-authors.py` skips merge commits. GitHub builds a pull request's merge commit with the
  opener's account email, so a contributor with a work primary email failed the check on a branch whose own
  commits were all noreply. The branch commits are still checked.
- `hermes/tools.json` records `quota` as adopt (optional) and `homeassistant` as reject (not approved for any
  consumer), so the nightly audit stops reporting both as undecided. `hermes/configurations.md` section 4
  says consumers keep unapproved plugins disabled.

## 2026-10-17 (v0.37.2, setup keeps a renamed core-nightly job)

- `hermes/setup.py` finds its cron job by the wrapper script, not the name, so a consumer can rename
  `core-nightly` to its own naming rule (configurations.md section 2) without a rerun creating a second
  job. New `--name` and `--deliver` options. A rerun no longer resets the delivery target to `origin`
  unless `--deliver` is given.
- `CONSUMING.md` step 3 documents the two options.

## 2026-10-17 (v0.37.1, managed hosts consume the core through a deploy key)

- Secrets and Credentials rule 4 and the identity table now cover a managed host that reads a
  private repo, not only CI: one read-only deploy key per host, private half backed up in the
  secret store. This is the same process CI consumers already use.
- `hermes/README.md` section 3 adds "Managed hosts (converged from git)": pin a release in the
  host's repo, sync skills from the convergence script over the host's deploy key, and do not run
  `setup.py` or the nightly job on a host whose setup is applied from git.

## 2026-10-17 (v0.37.0, What's new can link to the full changelog)

- Kit: `BuildCard` and `ReleaseNotesDialog` take an optional `link` ({ href, label }) shown in the
  dialog foot, for the full changelog in the docs home. Only http and https links render
  (`safeReleaseLink`). `ReleaseNote.date` is optional, so notes summarised by an API render without a
  date. A release can carry its own `link`, for a dialog that lists releases from several tools, and
  `BuildCard` takes a `seenKey` so the New pill returns when the notes change without a version
  change.
- `web-ui.md` section 22: notes that must follow the user's permissions are served by the app's API
  behind the tool's own permission, never shipped in the bundle.

## 2026-10-17 (v0.36.4, the standard covers only what it lists)

- The nightly job no longer reports enabled plugins that `tools.json` has no decision on, and no
  longer tells agents to contribute one. That prompt led a consumer agent to write its own
  smart-home plugin into the shared standard. Machine-specific plugins are out of scope;
  `CONSUMING.md` and `hermes/README.md` now say so.

## 2026-10-17 (v0.36.3, an agent can consume the core from nothing)

- `CONSUMING.md` now states the operator's one-sentence instruction, how to clone to a permanent
  path, what to do when the UI repos are unknown (run without `--ui`, report, rerun later) and how to
  recover a clone whose pull is blocked by generated files. `README.md` carries the clone command.
- `hermes/setup.py` refuses a clone under `/tmp`, `/var/folders` or the Hermes scratch folder, which
  macOS clears and which would silently break the nightly job.

## 2026-10-17 (v0.36.2, agents find the consumer steps on their own)

- New `AGENTS.md` at the root, which Hermes loads automatically when a session opens in the repo. It
  sends an agent on a machine without the `core-nightly` job to `CONSUMING.md`, and contributors to
  `CONTRIBUTING.md`.
- `caveman-compress` stays optional and manual (owner decision): the nightly job never installs it.

## 2026-10-17 (v0.36.1, keep the core clone clean)

- v0.36.0 committed a compiled `hermes/__pycache__` file. Running the nightly job rewrote it, which
  left the consumer's clone dirty and could block the fast-forward pull. Removed it, added a
  `.gitignore` for bytecode, and `nightly.py` no longer writes bytecode.

## 2026-10-17 (v0.36.0, consumers apply the standard themselves)

- New `CONSUMING.md`, linked from the top of `README.md`: the steps an agent follows the first time
  it reads this repo. They set up the nightly job and verify it.
- New `hermes/setup.py`: one-time, idempotent consumer setup. Writes the consumer file, the cron
  wrapper and the Hermes cron job `core-nightly`, removes the superseded `core-skills-sync` job, and
  runs the job once.
- New `hermes/nightly.py`, the nightly job: pull with retries and self-handover, core skills sync,
  Hermes setup, then UI consumers moved to the newest release through their core-update workflow
  (or a local clone), with a pull request open over a day reported.
- New `hermes/apply_setup.py` replaces `audit_setup.py`: installs the rtk binary and plugin and the
  caveman skill from `tools.json` (version 2: install commands per tool, plus settings) instead of
  only reporting. `nightly_sync.sh` is now a shim onto `nightly.py`, so existing consumers move over.
- `caveman-compress` changes from adopted to adapted and optional: the Hermes skills security scan
  blocks it (verdict dangerous), so the job does not install it. `configurations.md` 1.5, section 11.3.
- A tag push now publishes its GitHub release (`gallery-release.yml`). v0.34.3 and v0.35.0 were tags
  without releases, so UI consumers, which move only to published releases, never received them.

## 2026-10-17 (v0.35.0, Hermes token economy and the contribution model)

- `hermes/configurations.md` 1.4. New section 11, token economy: decisions for rtk (adapted),
  caveman (adapted) and caveman-compress (adopted), each with install and enable, scope across
  interactive, cron agent jobs and sub-agents, a never-rewrite list, recovery of dropped output and
  how to measure the saving. New section 12, context, memory and output size (compression trigger,
  tail protection, proactive pruning, memory caps, prompt caching), with the open items.
- New `hermes/tools.json` decision registry, `hermes/audit_setup.py` and
  `checks/check-hermes-tools.py` (in CI). The audit reports MISSING required tools and UNDECIDED
  plugins. `hermes/nightly_sync.sh` runs it and exits 4 on a difference; `CORE_APPLY=1` lets it run a
  missing plugin's own install command. The script now also works from a git worktree.
- New shared skill `core-token-economy`, installed by the existing nightly skills sync.
- `ingest/hermes-token-economy-gap.md`: why the category was missed (ingest per source, lessons only,
  no return signal, self-referential audit) and the process fixes, plus the sibling review.
- `CONTRIBUTING.md`, `README.md` and `hermes/README.md`: the repo owner is the final say and every
  consumer account is that same owner, so any consumer account opens and merges its own pull request
  once `ci` and `visual` pass. Category survey added to the ingest rule.

## 2026-10-17 (v0.34.3, rebase rule)

- `CONTRIBUTING.md`: rebase on the current `origin/main` before pushing and before merging, never
  take a whole side of a conflict or write from a stale copy, so a later change cannot clobber an
  earlier one.

## 2026-10-17 (v0.34.2, Hermes scheduled job hygiene)

- `hermes/configurations.md` 1.3, section 2. Three new entries: gates hash material input apart
  from ambient context, the failure watcher covers every enabled job by default with a reasoned
  opt-out list, and a nightly script job removes finished one-shot jobs and prunes dead job ids from
  the registries.

## 2026-10-16 (v0.34.1, art mark and surface hardening)

- Art mark input. `hue` and `hot` must match a plain token name (`/^[a-z][a-z0-9-]*$/`), anything
  else falls back to the default hue. A `src` holding a quote, parenthesis, backslash or control
  character (line breaks included) still renders as a plain image but stays out of the CSS mask
  variable, and the sheen and slide layers are hidden for that mark. `size` is clamped to 1 to
  1024 (non-finite gives 28), `intensity` to 0 to 3 (non-finite gives 1), and non-finite anchor
  numbers are skipped. New exports `isArtHue` and `isArtSrcSafe`.
- Art mark layout. A feed window with a width or height of 0 no longer divides by zero, the feed
  anchors are skipped.
- Art mark motion. Pausing now stops every animated layer, pseudo-elements included (the sheen and
  the bar), and wins over the recipe rules. The beacon picture animation only runs inside a live
  host or on host hover and focus, like the other recipes.
- Art mark pause hook. A tab that is already hidden at mount pauses at once, and an
  IntersectionObserver batch uses the latest entry instead of any entry.
- Page header. The tinted block is opt-in again: `PageHeader wash`, or `data-wash` on a hand-written
  `.page-header`. A plain `.page-header` keeps the pre-0.34.0 look. A consumer that took the wash
  from 0.34.0 adds `wash` (or the attribute) to keep it.
- Shell canvas. The wash is a fixed pseudo-element layer behind the content, not
  `background-attachment: fixed`, and the shell is an isolated stacking context.
- Tokens. `--danger-hover` in dark moves from `#f2757c` to `#ff9fa4` so hover is distinguishable
  from `--danger`, still certified on every surface. The solid danger button hover is `--danger-700`
  instead of a brightness filter. Every accent block was checked to define `--accent-rgb` and a test
  now keeps it so.
- Kit CSS. The page and card title tracking uses `--track-display` and `--track-title` instead of
  raw em values.
- Docs. `kit/README.md` states that a consumer copying `kit/src/` keeps `fonts/` (the woff2 files
  and the licence) next to `styles/kit.css`.

## 2026-10-16 (v0.34.0, surfaces, art mark, bundled fonts)

- Tokens. The surface ladder is re-cut as a blue-dark luminance ladder at one hue (canvas, then
  five steps, with `--surface-inset` moving the other way) and the light set mirrors it. Card over
  canvas is 1.135 in dark and 1.231 in light, and the borders step up so `--border-default` and
  `--border-strong` read on every surface. The four text inks are re-fitted and the elevation
  steps gain a hairline ring and a top light. Danger and urgent inks and the danger border are
  re-fitted so status text keeps 4.5:1 on every surface including hover and pressed. New tokens:
  `--card-sheen`, `--header-wash`, `--canvas-wash`. Certification: the quaternary ink is now gated
  at 4.5:1 on the canvas, the card and the raised panel (set `ground`), up from the disabled-only
  rule. Consumers that pin an old surface hex in a test or a screenshot update it.
- Kit CSS. The shell root paints `--canvas-wash`, the page header becomes a tinted block with a
  full hairline ring, the card face takes `--card-sheen`, card and page titles move to weights 650
  and 700, card head icons take the accent ink, and a generic `.hue-chip` (hue dot on a hue tint,
  text stays primary ink) is added.
- Kit. `ArtMark` (a picture with a glow and a layered effect on top, `ART_EFFECTS`, `artAnchorVars`,
  `useArtPaused`) with seven recipes: `beacon`, `glint`, `signal`, `ring`, `scan`, and the new
  generic `lightning` and `fire`. Durations come from `--dur-pulse`, colours from kit hue tokens,
  nothing animates except transform, opacity and filter, and it is static under reduced motion.
  Effects only run inside an element with `data-art-host`. Gallery specimens `surfaces` and
  `art-mark` (neutral sample picture) and tests with axe.
- Fonts. Geist and Geist Mono ship as variable woff2 files in `kit/src/fonts/` with `@font-face`
  (weights 100 to 900, `font-display: swap`) in `kit.css`, so the first face in the type tokens
  renders without a network fetch. The licence (SIL Open Font License 1.1) is in the same folder.
  `standards/web-ui.md` section 4 now says fonts ship with the kit when tokens name them. An app
  that loaded these faces from a third-party host drops that link.

## 2026-10-16 (v0.33.5, changelog guard)

- CI. `check-changelog.py` fails a pull request that changes shipped content while leaving
  `CHANGELOG.md` untouched. The rule was prose in CONTRIBUTING.md and PR 78 broke it with CI
  green, so the release history went incomplete silently. `CONTRIBUTING.md` now also states the
  release step: tag the merge commit after each shipped change.

## 2026-10-16 (v0.33.4, shared nightly sync)

- Tooling. `hermes/nightly_sync.sh` makes the updater itself a shared artifact: it pulls this
  repo, runs `hermes/sync_skills.py`, and reports only when something changed or failed, so
  every consuming Hermes instance can run the same nightly schedule entry instead of a
  hand-rolled per-instance script. The consuming section of `hermes/README.md` names it as the
  standard schedule entry with a cron example.

## 2026-10-16 (v0.33.3, plan-limit failover)

- Documentation only. hermes/configurations.md section 3 gains two entries. A plan-limit 429
  (reset more than 30 seconds away) rotates the credential pool at once and no rate-limit wait
  exceeds 30 seconds. Before this, a seat plan hitting its usage window parked every turn for
  10 minutes before failover, because the agent retries the same credential first and honours
  Retry-After up to 600 seconds. Adding a pool account can clear the provider's suppression list
  and re-seed removed credentials, so the pool is re-checked after every add.

## 2026-10-16 (v0.33.2, README restoration and clobber guards)

- The README was restored in full. A pull request on 2026-10-14 had replaced its body with a
  placeholder line, silently dropping every section from "What lives here" to the FAQ; the two
  sections that pull request added (Hermes sharing rules, consumer vendoring exclusions) are kept
  and folded into their proper places.
- New check `check-placeholders.py`: markdown may not carry placeholder prose standing in for
  removed content. It runs in CI after the ASCII check.
- `check-authors.py` now also fails a commit whose `Co-authored-by` trailer names an assistant or
  tool, enforcing the standing "no attribution" rule mechanically.

## 2026-10-16 (v0.33.1, consumer vendoring notes)

- Documentation only. The overlay README gained a section on keeping vendored copies intact:
  consumers must exclude the vendored directories and `targets.map` destinations from formatters
  and secret scanners, or pre-commit fixers break the drift hash and gitleaks trips on WPF
  `Key="..."` attributes. Found while syncing a consumer to v0.33.0.

## 2026-10-15 (v0.33.0, step through the presenter)

- web-ui.md section 20: the presenter gains previous and next controls next to the dots. Items keep
  rotating on their own. Previous, next and a dot jump straight to an item and restart the rotation
  timer, so an operator can step through faster without the next tick cutting the chosen item short.
  Before this, the dots were the only way to move, they are hidden on narrow screens, and a dot
  click left the old timer running.
- Kit: `FeedStrip` renders the two step buttons (ghost, icon only, `Previous item` and `Next item`)
  when it holds more than one item, wrapping at both ends. New icon `IconChevronLeft`. Unit tests
  cover stepping, wrapping, the timer restart and the single-item case.
- New optional behaviour on an existing component, a minor bump while the core is below 1.0.

## 2026-10-15 (v0.32.0, content stays inside its box)

- web-ui.md 0.10 (new): text never escapes, or is cut off by, the control, chip or card that holds
  it, at any supported width. Controls size with `min-height`, a single-line control holds one line
  (or truncates with an ellipsis and a tooltip), a title with a description is an option card and
  not a button, and no element borrows a kit control class and restyles its box inline. A console
  had reused `className="btn"` on its own card-style option buttons as a hover hook. Once the kit
  arrived, the kit button recipe (fixed 34px height, `nowrap`, `line-height: 1`, centring) applied
  under the inline styles, and every two-line option rendered centred with its description hanging
  out of the bottom.
- Kit: `.btn`, `.hub-btn`, `.badge` and `.tab` size with `min-height` instead of a fixed `height`,
  so taller content grows the control instead of spilling out. Single-line controls render exactly
  as before.
- UI lint UI009 (new): flags an element that carries a kit control class (`btn`, `hub-btn`,
  `badge`, `tab`, `seg-btn`, `input`, `select`, `kbd`) and restyles its box in an inline style.
  Containers such as `.card` size to content and are not flagged. Fixtures cover the template
  literal, braced string and plain string forms and the false-positive cases.
- `kit/visual/overflow.ts` (new): the in-page detector for text that escapes the nearest painted
  box or is clipped without an ellipsis. The visual gate runs it over the gallery in both themes
  at full width and at 720 pixels. `kit/scripts/overflow-probe.mjs` (new) runs the same detector
  over any app's routes through an already running browser's DevTools endpoint and exits 1 on a
  finding. web-ui.md section 9 adds it to the verification gate.
- New rule and lint check, a minor bump while the core is below 1.0.

## 2026-10-14 (v0.31.0, shareable Hermes skills and plugins)

- `standards/hermes.md` (new): which Hermes content is shared through the core (skills named
  `core-*`, plugin source and non-secret configuration) and what always stays local (MCP and
  gateway configuration, boards, secrets, anything naming an instance).
- An example shared skill and its overlay copy show the shape. The heading for this release was
  missing until v0.53.0 restored it.

## 2026-10-14 (v0.30.0, idempotent doc publishing and routing as data)

- docs-and-changelog.md 1.8 (new): the publisher that writes approved pages to the docs home runs
  single-flight under a lock, records each page as it publishes, refuses a create whose title already
  exists and checks the created title came back unchanged. Section 4 adds a duplicate title gap to
  the coverage audit. A scheduled and a manual publisher run had published the same approved set
  twice, so the docs home carried "(2)" copies that readers found instead of the record.
- local-ops-app.md 16 (new): what reaches the action queue is routing data. Collectors emit one
  candidate shape, ordered data rules route candidates and analyzer items, a person who addressed
  the operator directly is considered when no rule names them, every must-consider candidate ends as
  an item or a recorded drop reason, and a route-elsewhere click writes the rule. Our analyzer prompt
  had grown a dated rule per missed input and still missed the next one.
- Two new rules, a minor bump while the core is below 1.0.

## 2026-10-14 (v0.29.0, web API and client runtime practice)

- New `standards/web-api-runtime.md` with 20 rules: per-user group cache (short TTL, single-flight,
  bounded LRU, failures never cached, writes read groups live), the directory token cached and
  dropped on a 401, Access-Control-Max-Age 7200 with an origin guard, Server-Timing for listed
  origins and one personal-data-free log line per request, telemetry named from declared route
  templates only, keyless ingestion, per-API caps, flush on SIGTERM, the lightweight exporter, and
  one shared runtime package with no runtime dependencies.
- New `standards/web-client-runtime.md` with 23 rules: one auth boot that routes the return target
  in-app, renewal by refresh token only where framing is denied, interaction required only for real
  session expiry, loop guard before redirect, single-flight redirect, errors matched by name and
  code, the API client (bearer only to the API base, GET dedupe, stale-while-revalidate, identity
  reads persisted as stale, invalidate drops in-flight GETs, polls that never navigate and pause
  while hidden), lazy routes with idle prefetch and vendor chunks, one shared client package and
  token cache per origin, and the live feed strip from one endpoint.
- README: both docs in the standards table, vendoring for a consumer that carries no record of the
  core, and the per-app rollout practice (package first, one pull request per app, every route in
  both themes, `appId` on a shared origin).
- hermes/configurations.md 1.1: parallel workers on one repo, shell portability on macOS, and
  proving work before reporting it.
- Rules registry: 43 new rules (223 in total), `core-practices` regenerated.

## 2026-10-14 (v0.28.0, triage markers name the findings they answer)

- pr-review-and-merge.md 1.8: the triage marker names the finding ids it answers and the merge lane
  clears only those. A reply that answered one high finding had cleared every high on the head, so a
  real finding merged. Stricter rule, a minor bump while the core is below 1.0.

## 2026-10-14 (v0.27.2, visible light hover and modal keys)

- Tokens: in light mode `--surface-2` to `--surface-5` step a little deeper (`#f4f6fa`, `#e4e9f1`,
  `#d9dfea`, `#ccd4e2`). `--surface-3` had landed on the canvas value, so a ghost button or chip
  hover on the canvas (header, toolbars) was invisible. Hover now clears the canvas at 1.077 and a
  white card at 1.219. Cards, canvas, inset and dark are unchanged, every certification passes.
- Kit: `Modal` skips its own keys (Cmd or Ctrl and Enter submit) only when the caller's
  `onKeyDown` prevents the event, never because a child (an editor, a combobox) already did.
- Tests for both. The visual gate passes on the existing baselines (the step change sits inside
  its colour threshold).

## 2026-10-14 (v0.27.1, review fixes for the console gap release)

- Kit: `CategoricalHue` and `isCategoricalHue` keep their meaning (the six series hues), so
  existing consumer types and guards are unchanged. The wider set is the new `MarkHue` and
  `isMarkHue`, which every `hue` prop (Badge, Pill, Tone, HueTile, Card, StatTile, Stat, Modal,
  dialogs, EmptyState, Avatar, nav icons) now takes. `SeriesHue` and `isSeriesHue` stay as aliases.
- Kit: `Modal` keeps a caller `aria-labelledby` (it wins over the generated name) and merges a
  caller `aria-describedby` with the subtitle. `size="full"` uses the dynamic viewport height.
- Kit: toasts keep caller ids and generated ids apart internally, so a generated `toast-N` can
  never replace or dismiss a caller toast that happens to use the same id.
- Kit: `RadioGroup` relies on the native fieldset and legend for its name (no explicit role).
  `Radio` ignores `defaultChecked` inside a group. `Switch` keeps a caller `aria-labelledby` and a
  disabled switch never submits its hidden input. `Checkbox` draws the dash and the check from the
  native state and re-applies `indeterminate` on every render, so a click never leaves a stale dash.
- Docs: web-ui.md 17 and the kit README name `MarkHue`. Three new tests and updated ones.

## 2026-10-14 (v0.27.0, light cards, status buttons, choice controls and console gaps)

- Tokens: the light surface ladder puts white cards on a light grey canvas. `--surface-1` is
  `#ffffff` in light (the canvas is a cool light grey), the steps above it descend from white for
  states on a card (table heads, hover, chips, pressed), and the inset well stays white with the
  field border. Borders and `--elev-1` carry the separation, so apps no longer override the card
  colour per theme. Dark is unchanged. Every certification still passes (named accents
  regenerate their light chip tint from the new surface), and the light descriptions quote the
  new luminance and border ratios.
- Tokens: two extra categorical hues taken by name only, `--hue-yellow` and `--hue-ink` (the
  solid neutral, near black in light and a light slate in dark), each with a deep stop. They are
  certified as marks on every content surface and with white text at the gloss peak, are listed
  in `categorical_extra` (`extraHues` in tokens.ts, Tailwind `hue-yellow` and `hue-ink`) and never
  enter the series rotation, the avatar hash or the accent withholding. New certify rules cover
  white on the solid success, warning and danger buttons and the subtle button inks on their tints.
- Kit: `Button` variants `success` and `warning` (solid deep fill, white text) and
  `success-subtle`, `warning-subtle` and `danger-subtle` (status tint, hairline and ink).
- Kit: new `Checkbox`, `Radio`, `RadioGroup` and `Switch`. Native checkbox and radio inputs with a
  drawn box, visible label, optional description, `hideLabel`, `disabled`, `size` sm or md and
  `indeterminate`, a fieldset radio group (`options` or children, controlled or not, orientation,
  hint and error), and a `role="switch"` button with an optional hidden form input.
- Kit: `Modal` takes `hideHead` (the title still names the dialog: a string becomes aria-label,
  any other title a hidden heading, the close button floats), sizes `wide` and `full`, and passes
  `data-*` and other HTML attributes through to the panel (a passed `onKeyDown` runs first).
- Kit: `Segmented` options take an `icon`, and `iconOnly` shows only the icon with the label kept
  as the accessible name and the tooltip.
- Kit: `Select` takes a typed `labelledBy` (aria-labelledby) for a select outside a Field.
- Kit: new `Stat` and `StatRow`, the light KPI card (label, value with an optional status ink,
  hint, hue icon tile, optional click and selected ring) in a wrapping, labelled row. `StatTile`
  stays the deep-fill hero tile.
- Kit: `ThemeProvider` stores a System pick as `system`, so an app default other than system no
  longer overrides it on the next visit. `themeInitScript(key, defaultChoice)` applies the same
  default before first paint and leaves a stored `system` to the OS.
- Kit: `Rail` builds a standard status line from `environment` (an accent badge), `v<version>`
  and `statusText`, with `showVersion={false}` when the footer already shows the version. An app
  `status` is rendered as given, so the version never shows twice.
- Kit: toasts dedupe by `id` only. `toast(..., { id })` replaces the toast with that id in place
  and restarts its timer, and calls without an id always stack, so the same text twice and JSX
  messages show.
- Kit: `CATEGORICAL_HUES` stays the six series hues (`SeriesHue`), `EXTRA_HUES` and `isSeriesHue`
  are new, and `CategoricalHue` (every `hue` prop) now accepts the extra hues.
- Docs: web-ui.md sections 2, 7, 17 and 19 and the kit README describe all of the above. Gallery:
  new Stats and Choices specimens, status buttons, extra hue tiles, Segmented icons, a labelled
  Select, headless and wide dialogs and an in-place toast. Visual baselines refreshed.

## 2026-10-13 (v0.26.0, merge lane preflight and decision handoffs)

- PR review and merge 1.1: five new rules in section 1, registered with check kind test.
  `pr-review-and-merge.1.13` preflight runs every gate (tests, hygiene, conflicts, a policy dry
  run listing the owner sign-offs, open-change overlap) before the push and fails closed.
  `pr-review-and-merge.1.14` self-review against the reviewers' own prompts, recorded in a file
  bound to a hash of the diff. `pr-review-and-merge.1.15` infrastructure noise is re-run only
  when every failed job matches a named pattern, capped per head (refines 1.12).
  `pr-review-and-merge.1.16` deletes owned by another open change wait on it and re-arm after
  it merges, never offered as a sign-off. `pr-review-and-merge.1.17` a fixer that needs the
  owner returns a structured decision with head-pinned option buttons, and missed findings are
  appended to the finding catalog. Checklist lines added.

## 2026-10-13 (v0.25.0, owner apply guard)

- IaC governance 1.1: new rule 1.11, owner applies never delete open work's objects. An owner
  apply of a root that an open branch already applied from is checked against the resources open
  pull requests declare in that root, and refused on a match unless the owner names the pull
  request. Checklist line added. Registered as `iac-governance.1.11` (check kind test).

## 2026-10-13 (v0.24.0, shared Hermes practice and local ops performance)

- New `hermes/` area: `configurations.md` (chat display, scheduled jobs behind pre-run gates,
  credential pools, plugin middleware versus hooks, service-manager pitfalls, skill descriptions,
  interpreter floor), the `core-` naming rule for shared skills, `build_skills.py` (generates the
  `core-practices` skill from the rules registry) and `sync_skills.py` (installs `core-*` skills
  into a consumer with hashes, reports and keeps hand edits, removes skills that left the core).
- New check `checks/check-hermes-skills.py` (in CI): shared skills are `core-` named with a valid
  front matter, and `core-practices` is current.
- Local ops app 1.2: new section 15, performance and polling budget (stale-while-revalidate with
  single flight, background live checks, per-upstream rate budgets, one poller per dataset and a
  badges endpoint, hidden-tab pauses, lazy routes with idle prefetch, gzip with ETag revalidation,
  keep-alive). Section 6 now marks only people data `no-store`, section 7 caches serve stale while
  refreshing. Registry: `local-ops-app.15`, statements of `.6` and `.7` updated.
- README: layout row, the Hermes section, the new check.

## 2026-10-13 (v0.23.0, actionable state is server truth)

- Live actions 1.1: four new rules. Rule 11, an object shows action buttons only when the server
  marks it `needs_action` from the same live preconditions its handler checks (no disabled buttons
  standing in for that). Rule 12, upstream drift (a moved base, a new run attempt) starts the
  refresh automatically once per new version. Rule 13, every needs-action object carries at least
  one action that moves it, and records that can never apply are dropped. Rule 14, a failed live
  read never hides an object, and live reads refresh in the background.
- Rules registry: `live-actions.1.11` to `live-actions.1.14`, checklist and test list updated.

## 2026-10-13 (v0.22.2, third round of kit review fixes)

- Kit: new `safeHref(url)`. `NavItem`, the `Header` home link and `DefaultLink` pass their href
  through it, so a javascript, data, vbscript or any other non web scheme (after trimming, control
  character stripping and case folding) renders a plain anchor without an href and never reaches
  the router adapter. Relative paths, fragments and http, https, mailto and tel URLs pass.
  Development builds warn once.
- Kit: `openCommandPalette()` obeys the same guard as Cmd or Ctrl and K, so the palette never
  stacks on another open dialog.
- Kit: `useNow` raises an interval under one second to one second and falls back to the default
  for one that is not a finite number, like `FeedStrip`.
- Kit: popovers and menus portal into a body-level layer root (`layerRoot()`) instead of
  `<main>`, so an animated transform on `<main>` cannot misplace them. Focus return and the
  `--z-popover` layer are unchanged.
- Kit: `sideEffects` is `**/*.css`, and the README tells consuming packages to declare the same,
  so bundlers never tree-shake the style sheets.

## 2026-10-13 (v0.22.1, second round of kit review fixes)

- Kit: the open mobile drawer registers as a modal layer, so global shortcuts and Cmd or Ctrl and K
  pause while it is open. A prevented `NavItem` click (an unsaved changes guard) keeps the drawer
  open.
- Kit: `Menu` keeps the trigger's own ref, `onClick` and `onKeyDown` (they run first, and
  `preventDefault` in them stops the menu), under React 18 and React 19.
- Kit: `appId` must match `APP_ID_PATTERN` (letters, digits, `-`, `_`, at most 64), otherwise
  `storageKeys` throws, so ids with separators can never build overlapping keys.
- Kit: `AccentProvider` puts the previous root accent back on unmount. `FeedStrip` falls back to the
  default rotation for an interval under one second or not a number. A pending two-key shortcut no
  longer completes from inside a text field.

## 2026-10-13 (v0.22.0, per-app storage, banner dismissals, row activation)

- Kit: optional `AppShell appId` (and `StorageScope`, `useStorageKeys`, `storageKeys`) scopes the
  build card and announcement keys per app, as `shell.<appId>.build.seen` and
  `shell.<appId>.announce.dismissed`, for apps that share one origin. Theme and rail pin stay
  global. Without `appId` the keys are unchanged, so existing apps are unaffected.
- Kit: dismissing one announcement no longer erases another. `useDismissed` re-reads storage and
  merges on every dismiss (newest 200 ids kept), banners on one page share the list, and the
  `storage` event syncs other tabs. `readDismissed`, `addDismissed` and `DISMISSED_CAP` are exported.
- Kit: `AnnouncementStack` owns the dismissed list and hides dismissed banners before it sorts and
  caps to five (`visibleAnnouncements`), so a dismissal lets the sixth banner in. New optional
  `onDismiss` on the stack. `AnnouncementBanner` still works on its own.
- Kit: `Table` rows no longer activate from clicks or keys on interactive content inside a cell
  (buttons, links, fields, labels, menuitem, checkbox and button roles, contenteditable,
  `[data-no-row-activate]`) or from an event a handler already prevented. Helpers
  `isFromInteractiveDescendant` and `ROW_INTERACTIVE_SELECTOR` are exported. The table body is no
  longer remounted on every filter change, so a focused row keeps focus.
- Kit: opening a `Menu` with Enter, Space, ArrowDown or a click focuses the first enabled item
  (ArrowUp the last).
- Kit: the open mobile drawer traps Tab and locks page scroll. Cmd or Ctrl and K no longer opens
  the palette over another open dialog. `themeInitScript` escapes `<` in the storage key. Media
  query listeners fall back to `addListener` where `addEventListener` is missing (`onMediaChange`).
- `hub-layer.css`: the row entrance animation is scoped to the kit table (`.table tbody tr`), so
  app tables that do not use the kit are no longer animated. An audit of both sheets found no
  other bare element selector (`fieldset.seg` and `div.tone` are class qualified).

## 2026-10-13 (v0.21.1, kit types under React 18)

- Kit: the shell context types `menuButtonRef` as `Ref<HTMLButtonElement>` instead of
  `RefObject<HTMLButtonElement | null>`. With React 18 types the old shape is not assignable to a
  button `ref`, so a consumer pinned to React 18 failed its typecheck on `Header`. The new type
  compiles under React 18 and React 19 types. Found on the first consumer that pins React 18.

## 2026-10-13 (v0.21.0, element rules below the core layer)

- web-ui.md section 7 and kit/README.md: since v0.17.0 the core sits in `@layer core`, so an app's
  bare element rules (`a`, headings, `table`, `th`, `td`) beat kit classes and restyle kit tables and
  links. New recipe: declare `@layer base, core;` in a first stylesheet and put element defaults in
  `base`. Found on the first consumer upgrade, where scheduled-job table rows lost their height.

## 2026-10-13 (v0.20.0, visual gate)

- Kit visual gate: Playwright screenshots of every gallery specimen in dark and light against
  committed linux baselines, and axe in a real browser with color-contrast on (both themes, with
  the dialog and the sheet open, zero violations). New `visual` workflow in the pinned Playwright
  image, `npm run visual` and `npm run visual:update` (regenerates the baselines in CI and
  downloads them, or `-- --docker` locally). The `visual` job runs on every pull request and is
  required next to `ci` (three consecutive green runs, and a CI regenerated set matched the
  committed baselines byte for byte).
- Gate determinism: the clock is installed and paused before load, reduced motion is forced, the
  theme comes from the `gallery.theme` storage key, and `?gate` shows fixed sample release notes.
- Finding: the feed strip pager dots are 8 by 20 pixel targets and fail axe `target-size` (WCAG
  2.2, 24 by 24). The gate turns that one rule off until the kit component grows the dots. Colour
  contrast passes everywhere in both themes.
- Gallery: the stick figure card is an even three by two grid with pose names, and the Hues for
  data card is a legend (name, bar at the chart value, value) that keeps its own height.
- Releases attach `kit-gallery-<tag>.zip` (new `gallery-release` workflow) and every pull request
  uploads the built gallery as the `kit-gallery` artifact.

## 2026-10-13 (v0.19.0, docs restructure and rule scopes)

- `web-ui.md` 4.0: every token it names is a current token from `tokens.json`, `hub-layer.css` or
  the kit (the retired `--c-*` palette and the `ds-*` class map are gone), source-app file paths
  replaced by kit components, and sections 15 to 24 state each rule once and link to the section
  that owns it. Section numbers and rule ids are unchanged. The stat tile class is settled:
  `StatTile` renders `.kpi-tile`, which `hub-layer.css` styles, and `.stat-tile` is kept on the same
  element for older markup only. Section 14 describes the entrance cascade and the route entrance in
  token names, and behaviour timings by their kit constants. Facts aligned with the kit: rail
  `--rail-w` (58px), `--sidebar-w`, the 900px drawer breakpoint, announcement body 500 characters.
- New check `checks/check-token-names.py`, in the README Checks block and core CI: fails when a
  standards doc names a `--token` that is not in `tokens.json`, not declared by `hub-layer.css` and
  not declared by `kit/src/**/*.css`.
- `checks/check-links.py` now also checks heading anchors (`doc.md#anchor` and `#anchor`).
- Fixed the broken anchor in `rbac.md` to `web-build.md#4-auth-platform-level-auth`.
- Rules registry: 64 new rules for `rbac.md`, `data-safety-sqlite.md`, `ci-cd-release.md`,
  `local-ops-app.md`, `wpf-design-system.md` and `wpf-powershell-gui.md` (169 in total). Check
  kinds are `overlay-ci`, `test` or `review`. `wpf-powershell-gui.md` sections are now numbered so
  rules can name them (anchors in `cmtrace-logging.md` updated).
- `applies_to` gains `powershell`, `python` and `iac` (with `web`, `wpf`, `local-ops`, `all`). The
  scripting and IaC rules move from `all` to their stack.
- Consumer-visible: `scripts/core-status.py` reads an optional `Stacks` row in
  `standards-local/parameters.md`. When it lists the overlay's stacks, rules for other stacks are
  left out of the report and listed under `out_of_scope`, and new or changed rules upstream are
  filtered the same way. With no row, or an empty one, every rule is reported as before. Nothing to
  do on upgrade.
- README groups the standards as foundations, components, patterns, app types and engineering,
  with each doc's scope.

## 2026-10-13 (v0.18.0, lint for layout edge bars, hook dialogs and scripts)

- UI001 also reports an edge bar built from layout: a first or last `grid-template-columns` (or
  `grid-template` columns) track of 6px or less in a file where a painted cell stretches or takes
  full height, and a non-pseudo element 6px or less wide with a painted background. Dots (height
  at most twice the width) are not bars. Same `edge-ok` escape, reported on the line of the narrow
  track or the narrow width.
- UI002 no longer flags `confirm(...)` or `prompt(...)` when the file binds the name itself, for
  example `const { confirm, dialog } = useConfirm()` or `const { prompt } = usePrompt()`.
  `window.confirm`, `window.alert`, `window.prompt` and a bare call the file never binds are still
  flagged, and so is a bare `confirm(` next to an alias such as `const { confirm: ask }`.
- New `lint/script_lint.py`: PS001 non-ASCII PowerShell, PS002 section 5 header fields and
  approved Verb-Noun function names (verb list embedded, no `pwsh` needed), PS003 empty catch,
  PY001 shell command lines (`shell=True`, `os.system`, `os.popen`, `subprocess.getoutput`), PY002
  ruff `target-version` equal to the floor. Same `core-exception` suppression and ratchet baseline
  as the UI lint. It runs only when the overlay adds `standards-local/script-lint.json`, otherwise
  it prints one skip line and passes. Fixtures in `lint/script-fixtures`, `--self-test` in core CI.
- Rules registry: `scripting-powershell.1.4`, `scripting-powershell.1.6` and `scripting-python.1.8`
  are now `lint` rules (PS003, PS002, PY001). `scripting-powershell.1.7` and `scripting-python.1.10`
  stay `overlay-ci`, with PS001 and PY002 as supporting checks. `check-rules.py` knows the script
  lint, and `core-status.py` fails a rule on supporting findings but never passes it on them.
- Overlay template: `core-drift.yml` runs the script lint (a skip until configured) and the README
  lists `standards-local/script-lint.json`. `check-exceptions.py` skips markers inside the synced
  core copies, so the lint fixtures in `lint-core/` never need rows in an overlay's table. Nothing
  to do on upgrade.

## 2026-10-13 (v0.17.0, kit gaps from the first full adoptions)

- Kit `Spinner` (xs, sm, md, lg, hidden from screen readers unless labelled, still under reduced
  motion) on the new `--dur-spin` token, and `live` on `Pill` and `Badge` for rows that are still
  working.
- New status token `urgent` (with `-dim` and `-border`), the orange high-priority step between
  warning and danger, in both themes and certified by `tokens/build.py` (ink on every content
  surface and on its tint). Badge, Pill, StatusDot and Segmented take the `urgent` tone. The
  Tailwind preset maps it too.
- `Table`: `rowClassName(row)`, `rowProps(row)`, and an optional controlled `sort` with
  `onSortChange`. Uncontrolled stays the default.
- `Segmented`: per-option `tone` (a dot and a tinted badge) and `badge` count.
- `Modal`: `onClose(reason)` gets `'escape'`, `'backdrop'` or `'close'`. Handlers without an
  argument keep working. Focus returns to the panel when the focused node inside unmounts.
- `hub-layer.css` and `kit.css` now sit in one cascade layer, `@layer core`, so unlayered app CSS
  wins by default. The gallery renders pixel for pixel the same in both themes.
- `Input size="sm"` matches the Segmented height. `SearchTrigger compact` (`true` or `"auto"`
  below 640px) is icon-only with the shortcut kept in the accessible name. `CommandPalette`
  `onQueryChange`. `AnnouncementBanner` `action` slot, and `dismissible: false` from the stack.
- `Rail status` line under the build card, and `NavItem` `softBadge` with an optional `working`
  spinner.
- `gen-changelog.mjs`: `--path <dir>` reads only the commits touching a folder, and `--allow-empty`
  (or `CHANGELOG_ALLOW_EMPTY=1`) now also covers an empty or missing history for compile-only
  builds. Default behaviour is unchanged.
- Gallery: a Working and live states specimen, urgent marks, Segmented tone and badge, banner
  actions, the compact input, a controlled table sort, the rail status and a soft nav badge.

## 2026-10-13 (v0.16.0, engineering practice standards)

- Eight new docs, each with a section 1 of numbered rules (the failure each prevents and its
  acceptance line), detail sections and a checklist: `scripting-powershell.md`,
  `scripting-python.md`, `secrets-and-credentials.md`, `automation-safety.md`,
  `pr-review-and-merge.md`, `live-actions.md`, `docs-and-changelog.md` and `iac-governance.md`.
- Rules registry: 80 new rules (`<doc>.1.<n>`, `applies_to: all`), 105 in total. Check kinds are
  `overlay-ci`, `test` or `review`, so they report as unverified in `core-status.py` until an
  overlay wires a check or records an exception.
- Overlay parameters sheet: optional rows for the Python floor, the secret store, the docs home,
  the live-action tombstone TTL, the change freeze calendar and the IaC back-port window.
- Cross-links only in existing docs: `cmtrace-logging.md` section 8 points at the PowerShell
  standard, `ci-cd-release.md` section 9 at the secrets and PR flow docs, `local-ops-app.md`
  section 13 at live actions. No existing rule changed.
- README lists the new docs. New ingest record `ingest/source-2-operating-practice.md`.

## 2026-10-13 (v0.15.0, private-core CI recipe)

- README: "CI that builds the app" walks a consumer through restoring the synced copies in CI from a
  private core with a read-only deploy key: key pair, secret, the admin step on the core, the workflow
  steps, verification, rotation. Step 5 no longer says CI never needs the core, the mirrors item and a
  new FAQ entry for `Permission denied (publickey)` point at it.

## 2026-10-13 (v0.14.0, sync from a checkout)

- Overlay sync: `CORE_CHECKOUT=<path>` makes `sync-core.py` clone from an existing checkout of the core
  instead of `gh`, so CI can sync with a read-only deploy key and a restore can run offline. README
  shows the CI recipe.

## 2026-10-13 (v0.13.0, consumer update practices)

- README: the local updater pattern from the first consumer without remote CI (test the release on
  the committed code in a copy, hold when the current pin already fails, gate before and after
  applying with rollback, commit by name, one work item per problem set), the `tsc -b` pitfall with
  a linked `node_modules`, and why mirrors and backups should leave the synced copies out (plus the
  gitleaks false positive on the WPF token dictionaries).
- README: the sync section names every synced folder, the release notes generator, the sync
  handover with its one-time double sync from v0.11.0, and the Python 3.9 floor. The `git add`
  example now stages all synced paths.

## 2026-10-13 (v0.12.0, the shared React kit)

- New `kit/`: the shared React kit for React 18 and 19, plain TSX with no runtime dependencies,
  styled only with tokens on the hub-layer recipes. Theme (light, dark, system, circle reveal) and
  accent, the shell (AppShell, hover rail with pin, Header, PageHeader, Toolbar), primitives
  (Button, Card, Badge, StatTile with count-up, Tabs, Segmented, fields, sortable Table,
  EmptyState, Tooltip), overlays (Modal with focus trap and layered Escape, useConfirm,
  usePrompt, Toaster with Undo, Popover, Menu), the required chrome (CommandPalette, BuildCard
  with release notes, FeedStrip, announcements, ShortcutLayer) and the chart theme with the
  withheld-hue palette. A gallery with theme and accent switchers, 55 unit tests, axe on the
  gallery in both themes (14 scans, zero violations), and a kit CI job. The kit passes the UI
  lint with zero findings.
- Overlays: sync copies `kit/src/` to `kit-core/` and the release notes generator to
  `scripts/gen-changelog.mjs`. The sync now refreshes its own tooling first and hands over to the
  new copy when it changed, so a tooling change applies in one run. Upgrading from v0.11.0 or
  earlier: run `sync-core.py` twice this once (the first run installs the handover).
- web-ui sections 6, 7, 8, 14 and 18 point at the kit instead of files in the source app. Section
  18 and the stat tile recipe now use the v0.10 tokens (gloss, shade, key shadow, on-fill inks,
  `--dur-chart`), and section 14 names where behaviour timings live.
- `check-links.py` scans the git file set like the other checks, so installed dependencies never
  count. The overlay parameters sheet names the accent model instead of a raw rgb value.

## 2026-10-12 (v0.11.0, rules registry and overlay status)

- New `standards/rules.json`: 25 enforceable rules with a stable id, the section an exception names,
  statement, acceptance and check kind. All 8 UI lint rules, the contrast gate, the web-ui
  non-negotiables and the behavioural-layer acceptance lines are registered. `checks/check-rules.py`
  validates it against the docs and the lint and prints coverage per doc (the other docs register
  their rules in the docs restructure).
- New overlay `scripts/core-status.py`: one JSON report of the pin, every registered rule's status
  (pass, excepted, fail, unverified), expiring exceptions and, with `--latest`, rules new or changed
  upstream. It is what a nightly job reads to raise work items.
- UI lint, breaking for anyone using v0.9 baselines: exceptions are rule-scoped. A
  `core-exception` marker suppresses only findings of the rule its row names, and a ratchet baseline
  ties each rule's counts to the exception naming that rule (`--write-baseline` no longer takes
  `--exception` and refuses when a rule with findings has no row). The self-test now covers the whole
  ratchet: write, hold, a new finding, a missing exception and expiry.
- UI006 points at web-ui section 4, which now states the ASCII punctuation rule. Rules 0.1 and 0.7,
  section 17 acceptance and the section 9 gate table name the UI lint instead of scripts that only
  existed in the source app. A leftover phrase in section 1 now names the app accent.
- `check-exceptions.py` warns when an exception names a rule that is not registered.

## 2026-10-12 (v0.10.0, the core passes its own rules)

- `tokens/hub-layer.css` now passes the UI lint with zero findings, and core CI lints it with no
  baseline: 101 raw durations, 31 colour literals, 6 raw z-indexes and one theme-branching selector
  moved onto tokens. Durations snap to the scale (within 25 percent). The two live pulses (1.8s and
  2.4s) are one heartbeat, `--dur-pulse`.
- New tokens: `--dur-travel`, `--dur-enter`, `--dur-page`, `--dur-chart`, `--dur-pulse`,
  `--stagger-step`, `--shadow-xs`, `--shadow-key`, `--shadow-lift`, `--shadow-pop`, `--backdrop`,
  `--sheen` and the `--on-fill-*` group. Light mode shadows in the recipes follow the elevation light
  formula (navy tinted, lighter) instead of reusing the dark values.
- Contrast is certified at the gloss peak of every deep tile (`base+overlay` references in
  `certify`). That found tile hint text at 3.80:1 on amber and 4.23:1 on teal. Fixed by lowering the
  tile gloss from 12 to 8 percent and moving `--hue-amber-d` to OKLCH L 0.47 like the other deep
  stops. White text on the accent fill now also certifies `--accent-fill` and `--accent-fill-d`.
  293 of 293 checks pass, and every named accent passes the new rule.
- Decorative assets (the presenter figure, the build card) declare their own timing variables once
  at the asset root instead of adding 36 art timings to the global token set.
- New `checks/check-css-vars.py`: every `var()` without a fallback in the core CSS must resolve.
- UI lint: UI008 now also catches `@media (prefers-color-scheme)` in app CSS, and skips token files
  and certified accent blocks, where theme branching belongs.
- web-ui section 14 lists the duration scale, dialogs exit on `--dur-base` (the old 170ms and the
  0.8x rule disagreed), and a corrupted heading ("Entrance cascade") is restored.

## 2026-10-12 (v0.9.0, UI lint and overlay tooling)

- New `lint/ui_lint.py`: the static web-ui rules as one stdlib linter (UI001 edge bars, UI002 native
  dialogs, UI003 colour literals, UI004 raw z-index, UI005 raw durations, UI006 typographic
  characters, UI007 accent set outside the root, UI008 theme branching). Suppression only through
  `edge-ok` (data marks) or an active `core-exception: EXC-NNN`. An adoption ratchet: a baseline
  tied to one active exception, CI fails only on new findings, and an expired exception ends it.
  Core CI runs `--self-test` against fixtures (27 seeded findings, zero on the clean fixtures).
- Overlays: sync now copies `lint/` to `lint-core/` and `kit/src/` to `kit-core/` (when present),
  refreshes the overlay scripts from the template on every sync, and `core-drift.yml` runs the UI
  lint with `standards-local/ui-lint.json`.
- Known gap: `tokens/hub-layer.css` itself still carries 101 raw durations, 31 colour literals and 6
  raw z-indexes. Moving it onto motion and colour tokens is the next core change.

## 2026-10-12 (v0.9.0, single token source)

- `tokens/tokens.json` is now the one token source and `tokens/build.py` generates `tokens.css`,
  `tokens.ts`, `tailwind.preset.cjs`, WPF dictionaries (`tokens/wpf/`) and `tokens/CONTRAST.md`.
  CI runs `build.py --check`, which fails on a stale output or any failed contrast rule (259 checks).
  The hand-kept mode blocks had drifted, now they are generated from one declaration. Verified
  identical to the previous sheet in all 12 OS, theme and print combinations, apart from the fixes below.
- Contrast fixes, measured: `--danger` was 4.15:1 (dark) and 4.19:1 (light) on hover rows, now
  `#f46067` and `#ba0517`, 4.55:1 or better on every content surface. Light categorical marks
  green, amber and teal now clear 3:1 on every content surface (`0 137 65`, `168 104 0`, `0 133 122`).
- Named accents are generated and certified from a seed: cobalt (default), blue, indigo, violet,
  fuchsia, rose, red, orange, hub, amber, gold, green, teal, cyan. They replace the alpha-derived
  accent blocks in `hub-layer.css`, whose chips and borders shifted contrast per surface. New
  tokens: `--accent-seed` (exact brand colour, identity marks only), `--accent-withheld-hue`,
  `--accent-rgb-d`, `--accent-fill`, `--accent-fill-d`. Custom accents: `build.py --accent NAME=#hex`
  in an overlay prints a certified block.
- Accent discipline (web-ui rule 2, sections 12 and 16): an accent may share a categorical hue's
  family, and that hue is then withheld from data in that app. Replaces the ban on accents near a
  categorical hue and the per-app accent tables.
- web-ui section 2 now describes the token architecture over `tokens.json` instead of a second
  palette. The `--c-*` table it carried disagreed with `tokens.css` on every surface and ink.
  Tailwind builds take `tailwind.preset.cjs`.
- `hub-layer.css` defines no tokens of its own. The brand nav icon uses the certified ink.
- local-ops-app section 14 uses the `indigo` named accent.

## 2026-10-12 (v0.9.0, sanitisation hardening)

- `check-sanitised.py` also reads private denylists kept outside the repo
  (`~/.config/build-standards-core/denylist.txt`, or `CORE_PRIVATE_DENYLIST`) without printing their
  terms, and fails on any real email address.
- New `check-authors.py` in CI: every commit must use a GitHub noreply email.
- New `checks/hooks/pre-commit` runs all checks locally, private terms included.
- Removed source residue: the KB provenance lines in web-ui and web-build, a product name in
  `tokens.css`, and the business-initial wordmark class (now `.brand-wordmark`, web-ui section 6).

## 2026-10-12 (v0.8.0)

- Source of truth: the standards in this repo outrank every implementation, including the app a
  rule came from. The "code is ground truth" lines in web-ui, web-build, rbac, local-ops-app and
  cmtrace-logging now point to the README section.
- Explicit exceptions: overlays record a time-boxed exception per app in
  `standards-local/exceptions.md` (ID, rule, scope, deviation, reason, owner, approved, review by,
  at most 180 days) and mark deviating lines with `core-exception: EXC-NNN`. The overlay template
  ships `scripts/check-exceptions.py`, and `core-drift.yml` runs it.

## 2026-10-12 (v0.7.1)

- Wording: README now names `sync-core.py latest` in the upgrade steps.

## 2026-10-12 (v0.7.0, lockstep)

- Overlay: `check-core-sync.py --latest`, `sync-core.py latest`, `update-core.py`, optional `targets.map`, and a `core-update.yml` workflow that opens an auto-merging pull request on a new release.
- README: Upgrading, Staying in lockstep, and What is and is not shared.

## 2026-10-11 (v0.1.0)

- Editing pass on ten standards (ci-cd-release, cmtrace-logging, data-safety-sqlite, identity-and-people-data, local-ops-app, notifications, rbac, web-build, wpf-design-system, wpf-powershell-gui): neutral voice, generic references, placeholder tidy-up, one PR per doc.
- Folded `standards/web-ui-hub-layer.md` into `standards/web-ui.md` as sections 15 to 24 and removed the separate doc. Retitled the doc "Web UI Design System".

## 2026-10-10 (v0.1.0, first import)

- Initial import of the first source repo's build standards, sanitised: web UI, web build, CI/CD
  and release, RBAC, data safety, identity and people data, local ops apps, notifications,
  logging and the two WPF docs. See `ingest/source-1-device-standards.md`.
- Added the sanitisation, ASCII and link checks and the CI workflow that runs them.

## 2026-10-10 (v0.1.0, hub layer)

- Added `standards/web-ui-hub-layer.md`: per-app accent token, categorical hues, tone and selection surfaces, no edge bars, stat tile and glow, count-up, desktop icon rail, announcements and pulse feed, request analytics, build card, Undo versus confirm, shell chrome. Linked from `web-ui.md`.

## 2026-10-10 (v0.1.0, overlay template)

- Added `templates/overlay/`: pin file, sync script and local parameters sheet for a business overlay repo.

## 2026-10-11 (v0.1.0, consumption docs and nav icons)

- Rewrote `README.md`: contents, what lives in the core versus an overlay, the flow diagram, step by step consumption, the tighten-only rule, contribution flow, versioning, checks, adding a source repo, FAQ.
- `standards/web-ui.md` section 6: nav icons are one neutral colour in every state.

## 2026-10-11 (v0.1.1, nav icon hues)

- `standards/web-ui.md` section 6: nav icons are colour-coded per destination, replacing the same-day uniform-colour rule.

## 2026-10-11 (v0.2.0, overlay template v2)

- `templates/overlay/scripts/sync-core.py` resolves paths from its own location, so it works from any directory and from an overlay in a subfolder. Found by following the README in a fresh repo.
- Added `scripts/check-core-sync.py` and `.github/workflows/core-drift.yml` to the template, with README steps for the read-only `CORE_READ_TOKEN` secret the private core requires.

## 2026-10-11 (v0.2.1, consistency pass)

- `standards/web-ui.md`: font fallbacks are an overlay choice; sections 12 and 16 now say they are one accent rule in two spellings; added a table of which hub gates are enforced, recommended or review-only.

## 2026-10-11 (v0.3.0, core-drift action)

- Added the composite action `.github/actions/core-drift`: a same-organization consumer needs no secret. The template workflow uses it; the token workflow stays as `core-drift-token.yml.example` for other owners. README step 5 documents both modes.

## 2026-10-11 (v0.4.0, required chrome and day one)

- `standards/web-ui.md` section 25: required chrome for every app with a sidebar (rail, icon hues, build card with a working what's-new, live feed strip, banners, palette, theme toggle) with acceptance lines, and the deploy pitfall that empties a git-built changelog.
- README: day-one checklist for accounts that own their own repos, with a troubleshooting table. Token mode is the path for any owner other than the core's.

## 2026-10-12 (v0.4.0, portable tokens)

- Added `tokens/` (`tokens.css`, `hub-layer.css`) so an app on any stack can match the look. `sync-core.py` copies it to `tokens-core/` and the drift check and action compare it.

## 2026-10-12 (v0.5.0, offline drift check)

- The overlay template's default `core-drift.yml` is now an offline check: `sync-core.py` records `content_sha256` in `standards.lock` and `check-core-sync.py` recomputes it. No secret, no `gh`, no access to the core is needed, so it works for any GitHub owner. Token and organization modes remain as optional examples. Older locks without the field are tolerated.
- Scripts print one plain message when the core cannot be read (which account `gh` is signed in as, and what to check) instead of a stack trace.
- README step 5, the day-one list and the troubleshooting table are rewritten for this.

## 2026-10-12 (v0.6.0, personal owner)

- The core moved to a personal GitHub account so accounts outside the original organization can be invited. Removed what only worked inside an organization: the composite action, the organization and remote workflow examples, and the fleet files. CI in an overlay uses the offline hash check only.
- Token and hub-layer stylesheet headers no longer name a business.
- Note: on a free personal private repo, collaborators have write access and branch protection is not enforced; changes still go by pull request by convention.

