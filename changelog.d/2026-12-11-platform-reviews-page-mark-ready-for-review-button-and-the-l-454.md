platform reviews page: Mark ready for review button and the Live column on Recently shipped

- Added: on My PRs, a parked draft whose hold carries `can_mark_ready` shows `Mark ready for review`. The confirm shows what the server said a merge would apply (`ready_says`) and, for a draft whose gate is not met, that the click skips the wait. The card flips to the marked ready state at once and the server keeps it there until the code host agrees.
- Added: a Live column on Recently shipped (live, not yet live, could not check), with the apps and the lane's detail in the tooltip. Empty when the lane has no verdict.
- Adoption risk: none on its own. The button only appears when the server sends `can_mark_ready`, which needs the mark-ready change (`POST /api/platform-reviews/mark-ready`) to be merged first.
