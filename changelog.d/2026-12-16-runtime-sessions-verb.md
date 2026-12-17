runtime: the command can list open chats and a Follow up can go into one

- Changed: `POST /api/plans/follow-up` accepts `session_id` and sends the brief into a chat the runtime lists. A chat it does not list answers 400.
- Added: the optional `sessions` verb of the runtime command, declared in `OPSCENTER_RUNTIME_VERBS`, and `GET /api/runtime/sessions` (registered only when declared). Tests cover the null state and the on state.
- Adoption risk: low. Without the setting nothing registers and nothing is sent, so a consumer sees no change.
