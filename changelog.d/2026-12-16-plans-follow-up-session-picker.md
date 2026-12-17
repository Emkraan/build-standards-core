plans: the Follow up button can send the brief into an open chat

- Changed: when the runtime declares the optional `sessions` verb the Follow up button on a project opens a picker (New session or Existing session with a title search). Without the verb the button starts a session at once, as before.
- Added: `components/PlanFollowUp.tsx`, `lib/runtimeCaps.ts` and `tests/planFollowUpPicker.test.mjs` (null state and on state).
- Adoption risk: low. The picker needs the stacked runtime sessions verb change and a runtime that declares it. A consumer that does not sees no change.
