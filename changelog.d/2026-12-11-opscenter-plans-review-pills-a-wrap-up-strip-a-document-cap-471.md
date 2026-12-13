opscenter: Plans review pills, a wrap up strip, a document cap and a clamped summary

- Added: the Plans page shows a `Stuck`, `Waiting`, `All tickets closed` or `Quiet N days` pill from the `review` flags of the engine change, so an active tracker the Behind check cannot catch is visible.
- Added: a project whose only open steps are documentation or a ticket close moves out of the active grid into a `Built, waiting on docs and ticket close` strip that lists those steps.
- Added: a project card lists three documents and opens the rest from `N more`. A tracker summary over 420 characters clamps to five lines with `Show more`.
- Added: one browser test in `tests/plansDelete.test.mjs` for the pills, the strip, the cap and the summary.
- Adoption risk: low. A server without the review flags shows none of the new pills and keeps every project in the grid. Needs the engine change (#469) for the flags.
