changelog: the fold never writes an entry twice

- Fixed: a stacked pull request carries its parent's change fragment, and when it merges after the parent's fold it puts that fragment back on main, so the next fold would publish the parent's entry a second time. The fold now skips a changelog fragment whose date and title are already a `CHANGELOG.md` heading, and a design fragment whose title is already a numbered 12.N section, deletes it and says so in the fold log.
- Added: one test that folds a log holding both an already folded fragment and a new one.
- Adoption risk: low. Only a fragment that duplicates an existing entry changes behaviour.
