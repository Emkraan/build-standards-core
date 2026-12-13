#!/usr/bin/env bash
# test-local.sh - run the tests CI runs (the Python suite, then the ops center app), on this machine.
#
#   scripts/test-local.sh              everything, in parallel
#   scripts/test-local.sh --python     only the Python suite
#   scripts/test-local.sh --app        only the app (installs its packages from package-lock.json on first run)
#   scripts/test-local.sh --pre-push   what the pre-push hook runs: each half only when the diff against origin/main touches it
#
# The Python suite runs one process per test file, several at once (JOBS, default half the cores), and prints only the files that
# fail. The same suite run in one process takes about nine minutes. The tests ignore this machine's global git settings
# (tests/support.py), so they behave the same here as in CI.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 2
mode=${1:-all}

ncpu=$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)
JOBS=${JOBS:-$(( ncpu > 3 ? ncpu / 2 : 2 ))}

changed() { # paths changed against origin/main plus anything uncommitted
  local base
  base=$(git merge-base origin/main HEAD 2>/dev/null) || return 1
  { git diff --name-only "$base" HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u
}

# The ops center unit tests live beside their modules (opscenter/<area>/*_test.py); tests/test_opscenter_lanes.py runs them all in one
# process in CI. Here each file is its own job, with every area on the path as that wrapper puts them.
OC_AREAS="lanes server server/modules server/modules/reports gates engine people tracker tools"

python_jobs() { # one "<dir> <module>" per line
  local f a
  for f in tests/test_*.py; do
    case "$f" in tests/test_opscenter_lanes.py) continue ;; esac
    echo "tests $(basename "$f" .py)"
  done
  echo "tests test_opscenter_lanes.LaneChecks"
  for a in $OC_AREAS; do
    for f in opscenter/$a/*_test.py; do [ -f "$f" ] && echo "opscenter/$a $(basename "$f" .py)"; done
  done
}

run_python() {
  local out jobs n
  out=$(mktemp -d)
  jobs=$(python_jobs)
  n=$(printf '%s\n' "$jobs" | wc -l | tr -d ' ')
  echo "== python: $n test modules, $JOBS at a time (CI: checks.yml)"
  local pp="" a
  for a in $OC_AREAS; do pp="$pp:$PWD/opscenter/$a"; done
  export PYTHONPATH="${pp#:}"
  # CI has no global git settings; a hooks directory or signing key on this machine would break the tests' scratch repositories.
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  printf '%s\n' "$jobs" | awk -v o="$out" '{print $1, $2, o}' | xargs -P "$JOBS" -L1 sh -c \
    'cd "$0" && python3 -m unittest "$1" > "$2/$1.log" 2>&1 || echo "$1" >> "$2/failed"'
  if [ -s "$out/failed" ]; then
    for t in $(sort "$out/failed"); do echo "---- $t"; tail -40 "$out/$t.log"; done
    echo "python: FAIL ($(wc -l < "$out/failed" | tr -d ' ') modules)"
    rm -rf "$out"; return 1
  fi
  rm -rf "$out"; echo "python: ok"
}

run_app() {
  echo "== app: typecheck and unit tests (opscenter/app)"
  (
    cd opscenter/app || exit 2
    [ -d node_modules ] || npm ci --no-audit --no-fund --ignore-scripts || exit 1
    npm run --silent typecheck && npm test
  )
}

rc=0
case "$mode" in
  --pre-push)
    files=$(changed) || { echo "test-local: no origin/main to compare with, skipping (run scripts/test-local.sh)"; exit 0; }
    [ -n "$files" ] || exit 0
    # Python unless the diff is only the app, text and change fragments; the app only when it or what it imports changed.
    if printf '%s\n' "$files" | grep -qvE '^opscenter/app/|\.md$|^changelog\.d/|^opscenter/design\.d/'; then run_python || rc=1; fi
    if printf '%s\n' "$files" | grep -qE '^opscenter/app/|^kit/|^tokens/|^opscenter/tokens/'; then run_app || rc=1; fi
    ;;
  --python) run_python || rc=1 ;;
  --app) run_app || rc=1 ;;
  all|*) run_python || rc=1; run_app || rc=1 ;;
esac
[ "$rc" -eq 0 ] || echo "test-local: FAIL. Fix, then push again."
exit $rc
