### The agent runtime's session database

An agent runtime keeps its sessions in one database file that only grows. `server/modules/session_store.py` shows its size, trend, free disk, what is using it and what a compaction would give back, and offers one action that compacts it. The page is the Session database item of Host and access, `/platform/host/session-store`.

- **Slot.** `OPSCENTER_SESSION_STORE_PROVIDER`. With it unset there is no route, no import and no page. The provider supplies `status()` and `compact(by, reason)`, and an optional `authorize` for `sessionstore.read` and `sessionstore.compact`. The core names no runtime, file or path.
- **The consumer does the work.** A compaction stops the runtime, so `compact` starts it in a process of its own and returns. It must bring the runtime back even when the compaction fails.
- **Refusals.** `POST /api/session-store/compact` needs `confirm: true`, comes only from a client on the host itself, and starts only when a fresh status says `can_compact` is true. It is refused while one runs and for a minute after one was started, so a second click starts nothing. The reason is the one the button shows.
- **A failed read.** A status that raises, is not an object or carries an error is an error with `can_compact` false. It is not cached and is never drawn as an empty healthy card. A status that does not list the running work makes the confirm say so.
- **Not here.** The schedule that records the size history, the thresholds behind the warnings and the compaction itself stay in the consumer.
