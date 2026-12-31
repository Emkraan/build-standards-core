core-ci: the commit rule lets the revert commits of git through

- Fixed: `core-ci.py commitlint` refused the subject `Revert "..."` that git and the Revert button write,
  so a rollback opened with one click failed its checks. A commit with that subject and the line
  `This reverts commit <sha>` passes now, as it does with commitlint itself. Pull request titles still
  need the Conventional Commit form, for example `revert(scope): take back the change`.
- Adoption risk: low. Nothing that passed before fails now.
