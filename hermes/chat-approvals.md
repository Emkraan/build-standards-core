# Chats waiting on a person, answered in the ops center

Version: 1.0 | Last reviewed: 2026-12-31 | Status: current | Scope: a consumer that runs the Hermes agent and the ops center and wants
to answer what a chat waits on from the ops center page

A chat can wait on a person: a command it wants to run, a question it asked, a password it needs. The prompt lives only in the memory of
the agent process that raised it, so nothing outside that process can see it, and a person who is away from the chat does not know. This
optional feature lists what each agent process waits on in the Action Center and answers a command or a question from there.

**It is off unless a consumer turns it on.** A consumer that does not enable the plugin and does not set the ops center flag gets no route, no
import, no file, no lane and no panel. Nothing in `hermes/tools.json` lists the plugin, so `apply_setup.py` does not install it.

## What runs

| Piece | Where | Job |
|---|---|---|
| `chat-approvals` plugin | `hermes/plugins/chat-approvals`, copied by the consumer into the agent home `plugins/` folder | Runs inside every agent process that enables it. Writes one file per process with what that process waits on, and applies one answer to its own request. |
| Server module | `opscenter/server/modules/chat_approvals.py`, slot `opscenter/server/slots/chat_approvals.py` | Reads those files, serves the list and writes an answer for the plugin to apply. Loaded only when `OPSCENTER_CHAT_APPROVALS` is on. |
| Panel | `opscenter/app/src/components/ChatApprovals.tsx` | The buttons, at the top of the Action Center. Lazy loaded, hidden when the server answers 404. |
| Needs me lane | `approvals` lane in `opscenter/server/modules/now_feed.py` | One row per waiting item and one stuck row when a read failed. Present only while the flag is on, and only where the work feed itself is on. |
| App cards (optional) | `opscenter/server/modules/chat_approval_cards.py`, behind the provider | Cards an app asked a person to approve or fill in. Imported only when a provider supplies cards. |

The agent keeps every unanswered prompt in the memory of the process that raised it. The desktop backend and the gateway are separate
processes with separate lists, so each loads the plugin and reports its own file.

## Turn it on

1. Copy the plugin: `cp -R hermes/plugins/chat-approvals <agent home>/plugins/` and enable it with `hermes plugins enable chat-approvals`.
2. Restart the agent processes that should report. The agent reads plugins only at start.
3. Set `OPSCENTER_CHAT_APPROVALS=1` for the ops center server and restart it.
4. Both sides must name the same folder. The plugin writes under `<agent home>/chat-approvals`. The server reads `CHAT_APPROVALS_DIR`, else
   `<OPSCENTER_AGENT_HOME>/chat-approvals`. When the agent home and `OPSCENTER_AGENT_HOME` differ, set `CHAT_APPROVALS_DIR` on both sides.
5. Check the folder `<agent home>/chat-approvals/pending`. It holds one file per reporting process.

Until a process restarts, its requests do not appear. They still appear in the chat as before. The panel says so when no process is reporting.

To turn it off, disable the plugin, restart the same processes, unset the flag, and delete the folder.

## What is listed and what can be answered

| Kind | Buttons |
|---|---|
| Command approval | Approve once and Deny. Never always and never for the session. |
| Question | The listed choices, or a typed answer, only when the question can be shown whole. A question that cannot is a link to the chat. |
| App card (optional) | The card's own controls. The answer is sent into that chat as a message by the consumer's provider. |
| Password, secret, code or vault prompt | Listed by kind only. Never read, never stored, never answered here. The row links to the chat. |
| A request kind the plugin does not know | Shown with a link and a note. Never answered by guess. |

A row names its chat by title and links to it as `hermes://open/<session id>` when the id is a plain session id.

## Rules the code keeps

- A command approval offers only once and deny. A request for always or session is refused with a 400 and the request stays waiting.
- An answer names one request id and the digest of what the person was shown. It expires after 60 seconds (the plugin refuses anything older than
  120), is claimed by rename so it is applied once, and a request that changed in between is refused as `changed`.
- A request that is no longer waiting reports `gone`, never `applied`.
- A card answer is handed to the app that sends it into the chat, so the ops center reports `handed_off` and never `applied`. A second answer
  inside three minutes is refused.
- Command and question text is redacted with the agent's own redactor. When that helper is missing the text is withheld, never shown raw.
- Fail closed. A source the plugin cannot read is reported as `unreadable: <why>`, an unreadable or unknown file is a problem, a live process
  that stopped reporting is a problem, and a provider call that raises is a problem. The panel shows a notice and the lane gets a stuck row.
  "Nothing is waiting" is said only when at least one process is reporting and every source was read.
- An unanswered answer file is withdrawn when no process picked it up, so it cannot land later.
- Folders under the plugin folder are 0700 and files are 0600.
- The plugin's `pre_tool_call` hook refuses an agent tool call whose arguments touch the answers folder or the answer route.

## The routes

`GET /api/chat-approvals` and `POST /api/chat-approvals/answer`. Both pass the ops center gate (Host and Origin checks, no CORS, never cached).
The gate serves a request only when its Host names an address the ops center is configured to answer on, and refuses a cross-site write. The
answer route also refuses any content type other than JSON, so a plain cross-site form post cannot reach it. When the consumer supplies an `authorize` method, it is asked for
`chatapprovals.read` and `chatapprovals.answer`.

Files under the plugin folder:

| Path | Written by | Meaning |
|---|---|---|
| `pending/<pid>.json` | Plugin, every process | What that process waits on, rewritten when it changes and every 5 seconds as a heartbeat. A file whose process is gone is dropped. A file from a live process not rewritten for 20 seconds is reported as a problem. |
| `answers/<id>.json` | Ops center | One answer. |
| `results/<id>.json` | Plugin | applied, gone, expired, refused, changed or failed. |

## The record of answers

Every answer sent from the Ops Center adds one line to `answered.jsonl` in the plugin folder (mode 0600, the newest 500 kept): when, what was
asked, what was chosen, which chat, how it ended (`applied`, `handed_off`, `gone`, `changed`, `refused` or `failed`) and where it came from. Where is
`this computer` for a loopback peer and `another device (<address>)` for any other, read from the connection and never from a header. The page
shows the last 24 hours (up to 10) under the list as a collapsed "Answered here" row, and `GET /api/chat-approvals` carries them as `recent`
with `record_problem` when a line or the file could not be read.

- It is a history only: time, outcome and origin. It is never read to decide anything and never answers anything.
- A password, secret or code prompt, a request that is no longer waiting, and a request that changed after the person looked are stored with no
  text, so the record never holds words typed at a secret prompt and never pairs a choice with something the person did not see. A command is stored
  as the plugin lists it, already redacted.
- A line that cannot be written never undoes the answer. The result says the record was not written.
- A record that cannot be read is a problem on the page, never an empty history. A line that cannot be parsed is counted and skipped.
- It is not evidence. An answer given in a chat or on the phone is not in it, and the plugin's guard only stops chat tools, so a process of the
  same operating system user can still write or edit the file. The work feed never reads it.
- The file is inside the folder the guard already protects, so a chat's tools are refused from it like the answers folder.

## The optional provider and the app cards

Without a provider the list holds command approvals and questions only, the card module is never imported, and nothing errors. A consumer
that has an app showing cards sets `OPSCENTER_APPROVALS_PROVIDER` to `path/to/file.py:ClassName`. Every method is optional:

| Method | Job |
|---|---|
| `sessions(keys)` | Maps the session keys the plugin reported to `{id, title}`. Display only, a failure only loses the title. |
| `cards(now)` | Returns the cards that ask (review, choice, checklist, form) in a chat the person has not written in since, each as `{session_id, message_id, index, card, created, title}`. It raises when it cannot read, and that is shown as a problem, never as an empty list. |
| `chat_open(session_id)` | True when an answer has somewhere to go. |
| `deliver(session_id, text, title)` | Sends one answered card into its chat. Without it cards are listed as not answerable. |
| `authorize(headers, action, key)` | Returns an actor, or a falsy value to refuse. |

## What a same-user process could still do

The pre-tool guard is **not a security boundary**. It is a guard against a mistake or an instruction, such as an agent that was told to approve
its own command. The agent, the agent processes, the ops center and every script the person runs normally run as one operating system user. Any
process of that user can:

- Write an answer file into the answers folder itself. It must name a real request id and the digest of what is waiting, but it can read both
  from the pending folder, so the files stop a mistake and a blind guess, not a deliberate forgery.
- Call the answer route with a local Host header and no Origin header. Only a browser page on another site is stopped by the origin check.
- Read the ops center session or the agent's memory, or attach a debugger to an agent process and settle a request directly.
- Run a shell command the guard cannot see, such as a script written earlier, or a path built from pieces. The guard looks at the arguments of
  one tool call and nothing else.
- Drive a browser to the ops center and click the button. The guard does not see what a click does.

The guard refuses file tools by the path they act on and other tool calls whose arguments name the answers folder or could call the route.
Source files, searches and notes may name the route. A device the consumer lets through the gate (extra allowed hosts or LAN access) can approve a
command like any other write, so allow only devices that should.

What stops an agent from approving its own command is the guard, the single-use digest with its expiry, and the person's own review of the list.
Stopping a hostile process of the same user needs a separate account for the agent, which this does not attempt. Run the agent under its own
account where that matters.

## Tests

- `python3 -m unittest test_chat_approvals_plugin` in `tests/` runs the plugin checks (file modes, the guard, expired and gone answers, an
  unreadable internal) and then the real-module checks. The real-module part runs `tests/chat_approvals_real_driver.py` once per agent tree,
  because two versions cannot share an interpreter, in a throwaway process with a scratch agent home. Trees come from
  `CHAT_APPROVALS_HERMES_TREES` (a path list), default `<agent home>/hermes-agent`, and the interpreter from `CHAT_APPROVALS_HERMES_PYTHON`. With no
  tree the real-module part is skipped and says so, which is the case in CI.
- `python3 -m unittest chat_approvals_test` in `opscenter/server/modules` covers the list, the optional cards, the answer, the record of answers, the lane, the slot
  off and on, and the routes over real loopback HTTP.
- `node --test opscenter/app/tests/chatApprovals.test.mjs` covers the panel decisions.

## Changelog

- 2026-12-31: first version.
- 2026-12-31: every answer is recorded and the last day of answers is shown under the list.
