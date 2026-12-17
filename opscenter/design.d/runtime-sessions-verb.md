### The runtime `sessions` verb (the Follow up session picker, server half)

The runtime command (The runtime slot) gains one optional verb, `sessions`, so a Follow up can go into a chat that is already open instead of a new one. The core never reads a runtime database. The verb is how a consumer shows the chats it has.

- **Null state.** A consumer declares the verb in `OPSCENTER_RUNTIME_VERBS` (comma separated, default none, only `sessions` is known). Without a command or without the declaration `GET /api/runtime/sessions` is not registered (404), `GET /api/tackle` answers `runtime: {configured}` with no `sessions` flag, and a start that names a `target_session` answers 501 before anything runs. The app shows no picker.
- **On state.** `<cmd> sessions '{q, limit, id?}'` answers `{sessions: [{id, title, source, last_active}]}`, newest first. The core keeps only rows that carry a string id, caps each field (title 140), caps the list at 40 and drops every other key. `GET /api/runtime/sessions?q=&limit=` serves it read only. A runtime that fails or answers badly gives 501 `the runtime could not list sessions`.
- **Follow up into a chat.** `POST /api/plans/follow-up {slug, context?, session_id?}` accepts `session_id`. The core asks the verb whether that id is a listed chat (`id` in the payload) and answers 400 `that chat is not open any more` when it is not, so a stale pick never reaches the runtime. A listed chat is passed to `start` as `target_session` and the command sends the brief there. A start without a pick sends no `target_session`.
- **Not changed.** The prompt, the store, the live session reuse and the other verbs. The picker UI is the next change.

