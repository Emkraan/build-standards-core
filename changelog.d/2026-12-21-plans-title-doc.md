opscenter: a plan with no tracker can take its title from a named document

- Added: `title_doc` in `PLANS_CONFIG`. A project folder with no tracker yet takes the title of that document (for example `BRIEF.md`), less a leading `BRIEF:` label, instead of a humanized folder name. Two untracked projects no longer look alike, and a folder slug such as `ops-sweep-2026-12` no longer shows as "Ops sweep 2026 12".
- Unchanged by default: with no `title_doc`, or when that document has no title of its own, the folder name is used as before.
- Adoption risk: none until a consumer sets the key.
