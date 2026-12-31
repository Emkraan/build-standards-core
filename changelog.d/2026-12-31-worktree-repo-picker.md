ops center: a repo picker on the Worktrees page, and local time on extension pages

- Fixed: the Worktrees page showed only the first configured repo. `GET /api/worktrees` now also returns `repos` and `repo_key`, and with two or more repos the page has a Repository picker.
- Fixed: a row time on an extension page that is a full ISO stamp shows in local time. Any other text shows as it came.
- Adoption risk: low. With one repo the page does not change. Rebuild the app to get both fixes.
