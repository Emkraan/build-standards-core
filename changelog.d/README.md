# Change fragments

Every change that touches shipped content adds one file here, named `YYYY-MM-DD-<slug>.md` (the date of
the work, lowercase letters, digits and hyphens in the slug). The file is the change log entry for that
one change:

```
reviews: a stale plan card names the plan

- Changed: what changed, in the words of a reader of the change log.
- Added: new files, tests or settings.
- Adoption risk: low. Why.
```

- The first line is the heading text. No parentheses, no `#`, no version.
- The second line is blank. The rest is the body, the bullets an entry has always had.
- Never edit `CHANGELOG.md`. The fold (`checks/fold-fragments.py`, run by `.github/workflows/fold.yml`
  after a merge) gives the entry the next version, writes it at the top of `CHANGELOG.md` and deletes
  the fragment. The release step then tags it.

Because a pull request only adds its own file, any number of pull requests can be open and merge in any
order without touching the same line. `python3 checks/fold-fragments.py --check` validates the folder.
