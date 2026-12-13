tests: the pre-push tests run from preflight.sh, the one entry point

- Changed: `scripts/preflight.sh` now runs `scripts/test-local.sh --pre-push` from its `extra_checks` after the lint, and `checks/hooks/pre-push` only calls the preflight. A person running `scripts/preflight.sh` and the hook get the same gate.
- Adoption risk: low. The hook runs the same lint and the same tests as before, in the same order.
