reviews: every configured repo has its own tab

- Fixed: the Pull requests tabs come from the server's `repo_reviews` list and labels. They were two fixed names, so a consumer's own repo address fell back to the platform tab. The search palette lists the same repos.
- Fixed: a server with no review configuration says that no review queue is configured, not that the queue was never updated.
- Added: with the people slot in its data file form the server answers `GET /api/action-center/replied` from `people/replied.json` (empty when the file is missing). The reopen write stays absent.
- Adoption risk: low. The two old tabs show only when their repos are in `repo_reviews`.
