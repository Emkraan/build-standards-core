#!/usr/bin/env bash
# test-local.sh - run the same tests CI runs, on this machine (Python suite, then the ops center app).
#
#   scripts/test-local.sh            everything
#   scripts/test-local.sh --python   only the Python suite
#   scripts/test-local.sh --app      only the app (installs its packages from package-lock.json on first run)
#
# The Python suite takes several minutes, so it is not part of the pre-push hook (that runs the lint, scripts/preflight.sh).
# The tests ignore this machine's global git settings (tests/support.py), so they behave the same here as in CI.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 2
want=${1:-all}
rc=0
if [ "$want" = all ] || [ "$want" = --python ]; then
  echo "== python: unittest discover (CI: checks.yml)"
  python3 -m unittest discover -s tests -p "test_*.py" || rc=1
fi
if [ "$want" = all ] || [ "$want" = --app ]; then
  echo "== app: typecheck and unit tests (opscenter/app)"
  (
    cd opscenter/app || exit 2
    [ -d node_modules ] || npm ci --no-audit --no-fund --ignore-scripts || exit 1
    npm run --silent typecheck && npm test
  ) || rc=1
fi
exit $rc
