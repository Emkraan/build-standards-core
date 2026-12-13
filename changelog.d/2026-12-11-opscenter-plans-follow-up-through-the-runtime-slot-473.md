opscenter: Plans Follow up through the runtime slot

- Added: `POST /api/plans/follow-up` `{slug, context?}` starts one runtime session for a live project tracker with fp `plan-<slug>`, through the runtime slot of `server/runtime_slot.py`. The prompt is built on the server from the index (tracker path, ticket status, review flags, events that landed after the last write and the open Next steps) and states one neutral set of rules: verify against live, ask at a decision, never archive or delete, send nothing. A second press returns the live session. With no runtime command the route answers 501 `no runtime configured` and nothing starts.
- Added: a `Follow up` button on each active project card, which becomes `Open session` while the session is live, and a toast with the reason when the runtime is not configured.
- Not ported: the existing session picker. It reads a consumer's own session database, which the runtime slot contract has no verb for. A consumer that wants it can add a `sessions` verb to its runtime command and a later change can list from it.
- Added: tests for the prompt (flags, no tracker, unknown slug), the route against a fake runtime (start, second press, unknown slug, 501 by default) and one browser test for the button.
- Adoption risk: low. One new POST route, no new setting. A consumer with no runtime command sees the button answer 501 with the reason.
