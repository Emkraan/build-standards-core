tests: the pre-push hook runs the tests CI runs

- Changed: the pre-push hook now runs `scripts/test-local.sh --pre-push` after the lint. It runs the Python suite as one job per test module, several at a time (about two minutes for all 203 modules, against nine minutes in one process), and the app typecheck and unit tests, each only when the diff against `origin/main` touches it. A diff of only text, change fragments and app files skips the Python suite; one with no app, kit or token change skips the app.
- Fixed: the seven test files that strip `GIT_*` variables from the environment now keep `GIT_CONFIG_*`, so the isolation from a developer's global git settings holds in them too.
- Adoption risk: low. CI already runs the same tests; the hook only moves the failure from the pull request to the push.
