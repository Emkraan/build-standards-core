core-ci: a dropped connection no longer fails the core fetch

- Fixed: the `core-fetch` step of `core-ci-reusable.yml` tries the fetch of the core three times, with 5 and 15 seconds in between. One dropped connection to GitHub turned every later step red, although nothing was wrong with the pull request.
- Added: a test that runs the step against a git whose first fetches fail.
- Adoption risk: low. A fetch that works the first time runs as before.
