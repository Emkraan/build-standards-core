# Hermes after update

An update replaces files in the agent install, so any local customisation an operator keeps there (a
patch to an installed file, a setting, a file dropped into the install) is undone, and the app often
relaunches the agent before the operator notices. This step puts the operator's own customisation back
right after any update, before the app relaunches. It is opt in, and it does nothing until the operator
supplies a step.

## How it works

1. The updater holds `<agent home>/.hermes-update-in-progress` for as long as it runs. The first line is
   the updater's process id, a `delegate:<pid> ...` line names a process it handed the work to. The
   marker is held the same way by the desktop app's update button and by a terminal
   `hermes update --keep-stash`, so one watcher covers both. The desktop app removes the marker before
   it relaunches the agent.
2. A run of `hermes_after_update.py` that finds the marker held by a live process records `waiting`
   and polls it every half second. The moment the marker goes (or its owner is dead) it runs the step,
   so the step lands before the relaunch. A marker left by a dead process is ignored. An empty marker is
   one being written, until it is ten minutes old.
3. With a check command, the step runs only when the check says it is missing, and a run that finds
   everything in place and no update in flight prints nothing and writes nothing. Without one the apply
   command runs after every update, and when the install's commit has changed since the last run (an
   update that began and ended between two runs). The first run without a check records the commit and
   applies nothing.
4. The result goes to a small record, `<agent home>/state/after-update.json`:
   `{"at", "state", "trigger", "detail", "head"}`. `state` is `waiting`, `ok` or `attention`. `trigger` is
   `update` (an update was in flight), `drift` (no update, the check found the step missing), `release`
   (the commit changed with no check to say why) or `baseline`. `detail` is the last 600 characters the
   step printed. A step that failed is not run again every minute: it is reported once per install commit
   (remove the record to force a retry). When the check later finds the step in place, the record turns
   `ok` on the next run.

## What the operator supplies

Either two commands, or one hook script. A command in the environment wins over the hook.

| Source | Meaning |
|---|---|
| `HERMES_AFTER_UPDATE_CHECK` | the check command, split like a shell line and run with no shell. Exit 0 means the customisation is in place, 10 means it is missing and needs the apply command, anything else means it cannot tell (reported as `attention`) |
| `HERMES_AFTER_UPDATE_APPLY` | the apply command. Exit 0 when done. When a check exists it is run again afterwards and must exit 0 |
| `<agent home>/scripts/after-update.sh` (or `HERMES_AFTER_UPDATE_HOOK`) | a bash script run as `after-update.sh check` and `after-update.sh apply` with the same exit codes. Found on every run, so adding it later needs no change to the scheduler |

Both commands run with `HERMES_HOME` and `HERMES_AFTER_UPDATE_TRIGGER` (`update`, `drift` or `release`) in
the environment. Write the step to be idempotent: it runs again on any run where the check says it is
missing. Keep the check cheap (it runs every minute), and keep secrets out of what the commands print,
since the tail lands in the record and the log.

A hook skeleton:

```bash
#!/bin/bash
# <agent home>/scripts/after-update.sh
if [ "$1" = "check" ]; then
  exit 0   # 0 in place, 10 missing, anything else cannot tell
fi
# apply: make the customisation so, then exit 0
exit 0
```

## Services that predate the step

Some agents have a background service next to them (a relay for phones or browsers, a worker) that a
supervisor brings back the moment the update stops it, which can be seconds before the step has written
its files. That service then keeps running the stock files. When the operator names it, the step restarts
it once the step is in place, and only when it is safe:

1. The service is restarted when it is running, started before the newest file the step writes, and
   serves no open connection. Its own outbound connections (a relay to the gateway) do not count.
2. A service with open connections, or whose connections or start time cannot be read, is left alone. The
   record says so as `attention`, once, and the next run looks again (the look costs one process list,
   one start time and one connection listing), so it turns `ok` as soon as the service is idle.
3. A failed restart, a service that does not return with a new process id, an unreadable process list and
   a setting that cannot be used (a name that is not a plain label, a file outside the checkout) are
   `attention` with the reason. Nothing that cannot be read is treated as safe to restart.
4. Both lists are needed. Services without the files that date the change are reported, not guessed.

Off until the operator names a service. Nothing is read or run for it, and no file is created.

| Setting | Meaning |
|---|---|
| `HERMES_AFTER_UPDATE_SERVICES` | launchd labels, separated by commas or spaces |
| `HERMES_AFTER_UPDATE_PATCHED_FILES` | files the step writes, relative to the checkout, separated by commas or new lines |
| `<agent home>/scripts/after-update.json` (or `HERMES_AFTER_UPDATE_SETTINGS`) | `{"services": [...], "patched_files": [...]}`, read on every run. Use this for the scheduler, whose environment the nightly sync owns. A variable wins over the file, per list |

`python3 hermes_after_update.py services [--since EPOCH]` runs only this part (with `--since` the files
are not read and the time is the epoch). It needs no step. Exit 0 nothing to do or restarted, 3 left alone
because it is busy, 1 not judged or not restarted, 2 a bad argument.

## Calls our own code makes into the agent

An update can also remove or rename a function that a local script or plugin calls. Nothing fails until
that code next runs, and a broad `except` around it says nothing. `hermes_api_check.py` reads the scripts,
including the code strings they hand to another interpreter, and resolves their imports, their storage
calls and their method calls on agent classes against the installed agent, in a scratch agent home. It
starts the interpreter the agent's own launcher starts. Nothing is listed by hand, so a new call is
checked from the day it is written.

Off until the settings file asks for it:

```json
{"api_check": {"dirs": ["~/.hermes/scripts", "~/.hermes/plugins"], "skip": ["some-third-party-plugin"]}}
```

`{"api_check": true}` checks `<agent home>/scripts` and `<agent home>/plugins`. It runs once per new
install commit, on an update or at the next run after one. A missing name makes the record `attention` with a
`MISSING:` line naming the call and the file, and it is looked at again every ten minutes until it is
gone. The last result is in `<agent home>/state/api-check.json`.

It runs by hand too: `python3 hermes_api_check.py <folder> [<folder> ...]` exits 0 when everything
resolves, 10 when something is missing and 1 when it could not check. It does not follow an object passed
into a function as an argument, and it imports the agent modules it checks.

## Parameters

| Environment variable | Default | Meaning |
|---|---|---|
| `HERMES_HOME` | `~/.hermes` | the agent home |
| `HERMES_UPDATE_CHECKOUT` | `<agent home>/hermes-agent` | the install checkout whose commit is recorded |
| `HERMES_AFTER_UPDATE_STATUS` | `<agent home>/state/after-update.json` | the status record |
| `HERMES_AFTER_UPDATE_WAIT_S` | 2700 | the longest one run holds for an update, then it records `waiting` and the next run takes over |
| `HERMES_AFTER_UPDATE_POLL_S` | 0.5 | marker poll interval while holding |
| `HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S` | 60 | stop a check that hangs (`attention`) |
| `HERMES_AFTER_UPDATE_APPLY_TIMEOUT_S` | 300 | stop an apply that hangs (`attention`) |
| `HERMES_AFTER_UPDATE_LAUNCHCTL`, `_LSOF`, `_PS` | `/bin/launchctl`, `/usr/sbin/lsof`, `/bin/ps` | the platform tools the services part calls (tests point them at stand-ins) |
| `HERMES_AFTER_UPDATE_SERVICE_SETTLE_S` | 15 | how long a restarted service has to return with a new process id |

Exit codes: 0 when it did nothing or the step is in place, 1 when the step needs the operator. It prints
the record as one JSON line only when it acted.

## Scheduling

It must run about every 60 seconds, from a scheduler that can let one run last as long as an update, and
that is not the agent: the update restarts the agent, so a job inside it can be cut off while it holds.
A launchd agent does it, since launchd never starts a second copy of a job
that is still running, so one run holds across a whole update and the next minute's start finds it done.

The template is `ai.hermes.after-update.plist` (`StartInterval` 60 and `RunAtLoad`, output to
`<agent home>/logs/after-update.log`, `/usr/bin/python3`). Placeholders: `__HERMES_HOME__` and `__HOME__`.

## Install

Opt in. The nightly sync does it on macOS once `apply.after_update` is `true` in `consumer.json`:

```bash
python3 hermes/setup.py --after-update      # keep it on every night (--no-after-update turns it off)
python3 hermes/apply_setup.py --after-update   # or once, by hand (add --check to see what is stale)
```

That copies `hermes_after_update.py` into `<agent home>/scripts/`, writes the launchd agent with the
placeholders filled in, and loads it. Installing it changes nothing about an update until the operator
supplies a step. To do it by hand: copy the script, fill the plist, then
`launchctl bootstrap gui/$(id -u) <plist>`. On another scheduler, run
`python3 <agent home>/scripts/hermes_after_update.py` every minute with the same rule that a run may last
up to the wait limit.

## What is not covered

- Nothing runs while the machine is asleep or logged out (a per-user launchd agent). An update that ends
  in that window is caught on the next run: with a check the drift is found, without one the changed
  commit is.
- A run lands the step before the relaunch only when it began before the update ended, which is every
  update longer than a minute. A shorter update is caught by the next run, which may be after the app
  has relaunched.
- The commands are the operator's own code, run with the operator's rights. Nothing from the update is
  passed to them beyond the trigger word.

Tests: `tests/test_after_update.py` (a stand-in step against a scratch agent home, the marker, the hook,
the entry point, and the installer against a fake `launchctl`).
