### A dated reminder that closes itself, and the curation close command

Two small pieces that both keep finished or due work from going unnoticed.

**The close command.** `server/modules/eng_curate.py close TD-123 --evidence "..." [--status closed|fixed|shipped|accepted] [--dry-run]` records a finished debt or improvement entry the same way every time. The Status line of that one entry becomes `<word> <date> <evidence> Earlier: <old status>`, so Undo on the page still restores the old line. Nothing else in the file changes, and a page decision (a snooze) recorded for the entry is cleared. It reuses `eng_backlog.rewrite_status`, so it takes the same file lock and writes atomically, and the date is the one the module stamps every other entry with.

- Evidence with a semicolon, an em or en dash, any other non-ASCII character, a control character or the text `Earlier:` is refused with exit 2 and the message names the character and its position.
- An unknown or ambiguous id is refused with exit 2 and nothing is written.
- The entry already reading the same word and date prints `already recorded` and changes nothing, so a repeat is safe.
- `--dry-run` prints the new Status line and writes nothing.
- A member of a workstream (a Members list, or a `folded into` status) prints a reminder naming the workstream. Closing the last member does not close the workstream, the owner updates it by hand.
- `accepted` applies to debt only.

**The deadline reminder.** `server/modules/deadline_reminder.py` is a library over `automation_actions` for work with a date after which something breaks. A consumer builds one `Reminder` (item id, subject, deadline, `lead_days`, `urgent_days`, `zone`, owner, the consequence and the thing to do, and a `check` callable) and calls `sync` from its data refresh. By the calendar day in the zone: before the lead window nothing is raised and the check is not called, then `early` (priority medium), `urgent` (high, the last `urgent_days` up to and including the deadline day) and `overdue` (critical, from the day after). The text is rewritten at most once a day and the priority changes in place, so one board entry moves up and a Resolve on the board keeps holding.

- **The check.** It returns `done`, `pending` or `unread` with a detail. `done` closes an open item in any phase. `pending` and `unread` keep the date reminder. An exception, a missing key, a wrong shape or an unknown state is read as `unread`, so a check that cannot tell never closes the item. The answer is cached per item and the check is called at most once every `read_every_s` seconds (1800), after an `unread` every `retry_after_error_s` (600). A dry run may call the check but writes neither the cache nor the item.
- **Self closing and regression.** Raising an item that closed earlier reopens it, so a later regression is raised again.
- **Safe by construction.** No button, no draft, no approve step. The module imports nothing that can reach out (a test reads its imports) and reads no environment setting, so every value is an argument and the settings table has no entry for it. An unknown zone is an error, never UTC.
- **Not here.** What the check reads (a code host, a cloud, a file) and the words of the card stay in the consumer. A consumer that wants its own words passes `card`.
