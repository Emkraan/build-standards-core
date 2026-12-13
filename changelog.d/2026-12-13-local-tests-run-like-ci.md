tests: the suite passes on a developer machine, not only in CI

- Fixed: the Python tests build throwaway git repositories, and a developer machine's global git settings (a hooks directory, a signing key) made `git commit` in them fail, so 79 tests failed locally and passed in CI. `tests/support.py` now ignores the global and system git config before any test starts git.
- Fixed: the edge certificate that `phone_access.py tls` writes had no authority key identifier, which a strict TLS client (Python's default since 3.13) rejects, and which OpenSSL 4 no longer adds on its own. The leaf now carries `subjectKeyIdentifier` and `authorityKeyIdentifier`.
- Added: `scripts/test-local.sh` runs the same Python suite, app typecheck and app unit tests as CI (installing the app packages from the lockfile on first run), and CONTRIBUTING.md says the pre-push hook runs the lint only.
- Adoption risk: low. The certificate change only adds two standard extensions.
