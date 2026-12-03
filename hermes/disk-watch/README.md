# Hermes disk watch

A full disk is silent until it is total. The agent then fails every write (the session store, logs and
state files), a phone app loses its connection, and nothing says why until someone reads a log line
that says `No space left on device`. This watch reads free space before that point. It is a read only
script meant for a scheduled job with no agent, so it costs no tokens, makes no network call, and
prints nothing while the host is healthy.

## What it checks

Free space on the volume that holds the agent home (or the path in `HERMES_DISK_WATCH_PATH`). Under the
limit (10 GiB, a parameter) the script prints one plain ASCII line with the free and total size and
exits 1. A volume that cannot be read fails too, since an unreadable disk is never taken as healthy. A
path that does not exist yet is measured on the volume of its nearest parent. It never deletes,
archives or moves anything: what to clear is the owner's call.

Free space can move a long way in an hour on a busy host (builds, test runs, a model download, caches),
so a limit set from a single reading is a guess. Start at 10 GiB and raise it when the host is short of
room for the largest job it runs.

## Install

Copy the script into `<agent home>/scripts/` and create one job. Only a failure sends a notice.

```bash
cp hermes/disk-watch/hermes_disk_watch.py ~/.hermes/scripts/
hermes cron create --name hermes-disk-watch --no-agent --script hermes_disk_watch.py --deliver all "*/10 * * * *"
```

A consumer that keeps an action list or a board can run the same check there and close the item
itself with a higher clear line than the raise line (for example raise under 10 GiB, clear at 15 GiB), so a
disk that hovers at the limit does not open and close the item on every run. The job above is stateless
and repeats its notice each run while the host is low.

## Parameters

| Environment variable | Default | Meaning |
|---|---|---|
| `HERMES_HOME` | `~/.hermes` | the agent home, the path whose volume is measured |
| `HERMES_DISK_WATCH_PATH` | the agent home | measure this path instead |
| `HERMES_DISK_LOW_GIB` | 10 | free GiB under which the watch fails (a bad or non positive value falls back to 10) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | healthy, nothing printed |
| 1 | low on space or the volume could not be read, one line printed |

Tests: `tests/test_disk_watch.py`.
