opscenter: the runtime restart card can restart without waiting, and says when a compaction runs

- Added: action `force` on `POST /api/hermes-restart`, for a restart script that exposes `force(note, who)`. The card then shows Restart now, without waiting. It needs `confirm: true`, lists what it cuts off, and is refused while a restart or a compaction runs or when the status cannot be read.
- Changed: a status with `running.kind` set to `compaction` reads as down for maintenance on the card and the banner, with no restart steps.
- Adoption risk: none for a script without `force`. A script that adds it must start the restart in a process of its own and return.
