# Hermes update watch

An update that fails the same way every time is invisible: the Desktop update hand-off writes its
result to a log, the install stays on the old release, and nothing reads the log. This watch reads
it. It is a read-only script and an hourly job with no agent, so it costs no tokens, makes no
network call, and prints nothing while the install is healthy.

## What it checks

1. **The newest Desktop update hand-off.** The hand-off log is `<agent home>/logs/desktop-update-handoff.log`.
   A run opens at the line `adopted the Desktop's update marker` and closes at
   `hermes update exit code: N`. The newest run fails the watch when `N` is not 0, naming the exit
   code, how many hand-offs in a row failed, when the last good one finished, and the refusal text the
   updater printed. A run that opened more than 60 minutes ago and has no exit line fails as stuck.
   A later good run clears the failure. Exit code 2 means the updater refused to start because it
   found another update holding the install (the hand-off's own delegate counted as a stranger).
2. **The age of the install.** The date of the install checkout's current commit, older than 14 days
   (a parameter) fails the watch. This also catches updates started from a terminal, which never
   reach the log, and an install that is stuck on an old release for any other reason.

A missing log is healthy (no Desktop hand-off has run). A log that exists but cannot be read, or a
checkout whose commit date cannot be read, fails the watch: an unreadable source is never taken as
good. Every message is plain ASCII and names the log path.

## Install

The nightly sync (`hermes/apply_setup.py`) does it, on by default, and keeps it in lockstep: it copies
`hermes_update_watch.py` into `<agent home>/scripts/` and creates one job, `hermes-update-watch`
(no agent, hourly at minute 7, notices to every connected home channel, and only a failure sends
anything). A job that already runs the script is never touched, so a consumer may rename it or point
its notices elsewhere with `hermes cron edit`. `--check` reports a stale or missing piece and changes
nothing. Turn it off with `python3 hermes/setup.py --no-update-watch` (`apply.update_watch` is
`false` in `consumer.json`) or `apply_setup.py --no-update-watch`.

## Parameters

| Environment variable | Default | Meaning |
|---|---|---|
| `HERMES_HOME` | `~/.hermes` | the agent home |
| `HERMES_UPDATE_HANDOFF_LOG` | `<agent home>/logs/desktop-update-handoff.log` | the hand-off log to read |
| `HERMES_UPDATE_CHECKOUT` | `<agent home>/hermes-agent` | the install checkout whose commit date is read |
| `HERMES_UPDATE_MAX_BEHIND_DAYS` | `14` | days before the install counts as behind |

Exit codes: 0 healthy, 1 a problem was found or a source could not be read.

## Reading a failure

- **Exit code 2 with "another update is already running" naming a young process.** The updater
  refused its own hand-off. The marker the hand-off wrote records its delegate's start time to the
  whole second, and an updater that compares it with its own sub-second start time at a tighter
  tolerance does not recognise itself. Updating the agent to a release that accepts a whole-second
  record for its own process fixes it, and so does a local tolerance patch until then. Check that the
  marker file `<agent home>/.hermes-update-in-progress` is not left behind by a hand-off that died.
- **Install behind with no failed hand-off.** Nothing started an update. Run it from the Desktop
  app or with `hermes update`.

## Test

`tests/test_update_watch.py`: synthetic log lines and scratch git repositories with back-dated
commits, the real entry point through a subprocess, and the installer against a fake `hermes` CLI.
