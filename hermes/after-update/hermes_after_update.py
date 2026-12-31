#!/usr/bin/env python3
"""Hermes after update: run the operator's own step right after any Hermes update.

Purpose: An update replaces files in the agent install, which undoes any local customisation the
         operator keeps there (a patch, a setting, a file). This script waits while the update marker
         <agent home>/.hermes-update-in-progress is held by a live process, then runs the operator's
         step at once. The desktop app removes the marker before it relaunches the agent, so the step
         lands before the relaunch. It works the same for the app's update button and for a terminal
         `hermes update --keep-stash`: both hold the same marker.
         The operator supplies the step. With nothing supplied this script does nothing and writes
         nothing. Meant to be run about every 60 seconds by a scheduler that lets one run last as long
         as an update does (a launchd agent, see README.md), never by the agent's own cron.
Step:    A check command and an apply command, or a hook script. The check command exits 0 when the
         customisation is in place, 10 when it is missing and needs applying, anything else when it
         cannot tell. The apply command makes it so and exits 0.
           HERMES_AFTER_UPDATE_CHECK   check command (split like a shell line, run with no shell)
           HERMES_AFTER_UPDATE_APPLY   apply command
           HERMES_AFTER_UPDATE_HOOK    hook script (default <agent home>/scripts/after-update.sh),
                                       run as `bash <hook> check` and `bash <hook> apply`
         A command in the environment wins over the hook. Either command may be absent: without a check
         the apply command runs after each update and after any change of the install's commit.
Other:   HERMES_HOME                   agent home (default ~/.hermes)
         HERMES_UPDATE_CHECKOUT        install checkout (default <agent home>/hermes-agent)
         HERMES_AFTER_UPDATE_STATUS    status record (default <agent home>/state/after-update.json)
         HERMES_AFTER_UPDATE_WAIT_S    longest one run holds for an update (default 2700)
         HERMES_AFTER_UPDATE_POLL_S    marker poll interval while holding (default 0.5)
         HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S, HERMES_AFTER_UPDATE_APPLY_TIMEOUT_S (defaults 60, 300)
         The commands run with HERMES_HOME and HERMES_AFTER_UPDATE_TRIGGER (update, drift or release).
Calls:   Optional. An update can remove a function the operator's own scripts and plugins call, and the
         failure shows only when one next runs. With "api_check" in the settings file, hermes_api_check.py
         (installed beside this script) resolves those calls against the install once per new commit, and
         anything missing makes the record `attention`.
Services: Optional. A background service the agent install feeds (a relay, a worker) keeps running the
         stock files when the update restarts it before the step has written its files. Once the step is in
         place the services the operator names are restarted when they started before the newest file the
         step writes and serve no open connection. Off until both are named, and nothing is restarted
         that is busy.
           HERMES_AFTER_UPDATE_SERVICES       launchd labels, separated by commas or spaces
           HERMES_AFTER_UPDATE_PATCHED_FILES  files the step writes, relative to the checkout, separated
                                              by commas or new lines
           HERMES_AFTER_UPDATE_SETTINGS       JSON file with the same two lists as "services" and
                                              "patched_files" (default <agent home>/scripts/after-update.json),
                                              read on every run. A variable wins over the file.
           HERMES_AFTER_UPDATE_LAUNCHCTL, _LSOF, _PS (tool paths), HERMES_AFTER_UPDATE_SERVICE_SETTLE_S
           (how long to wait for a restarted service to come back, default 15)
         `hermes_after_update.py services [--since EPOCH]` runs only this part. Exit 0 nothing to do or
         restarted, 3 left alone because it is busy, 1 it could not be judged or restarted.
Exit:    0 when it did nothing or the step is in place, 1 when the step needs the operator. Prints the
         status record as one JSON line only when it acted.
Python 3.9, stdlib only.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

HOME = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()
MARKER = HOME / ".hermes-update-in-progress"
CHECKOUT = Path(os.environ.get("HERMES_UPDATE_CHECKOUT") or HOME / "hermes-agent")
HOOK = Path(os.environ.get("HERMES_AFTER_UPDATE_HOOK") or HOME / "scripts" / "after-update.sh")
STATUS = Path(os.environ.get("HERMES_AFTER_UPDATE_STATUS") or HOME / "state" / "after-update.json")
IN_PLACE, MISSING = 0, 10
EMPTY_MARKER_STALE_S = 600  # an empty marker this old is not one being written


def number(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


WAIT_S = number("HERMES_AFTER_UPDATE_WAIT_S", 2700)
POLL_S = number("HERMES_AFTER_UPDATE_POLL_S", 0.5)
CHECK_TIMEOUT_S = number("HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S", 60)
APPLY_TIMEOUT_S = number("HERMES_AFTER_UPDATE_APPLY_TIMEOUT_S", 300)


SETTINGS = Path(
    os.environ.get("HERMES_AFTER_UPDATE_SETTINGS") or HOME / "scripts" / "after-update.json"
)
SERVICES_SETTING = os.environ.get("HERMES_AFTER_UPDATE_SERVICES", "").strip()
PATCHED_FILES_SETTING = os.environ.get("HERMES_AFTER_UPDATE_PATCHED_FILES", "").strip()
LAUNCHCTL = os.environ.get("HERMES_AFTER_UPDATE_LAUNCHCTL") or "/bin/launchctl"
LSOF = os.environ.get("HERMES_AFTER_UPDATE_LSOF") or "/usr/sbin/lsof"
PS = os.environ.get("HERMES_AFTER_UPDATE_PS") or "/bin/ps"
SERVICE_SETTLE_S = number("HERMES_AFTER_UPDATE_SERVICE_SETTLE_S", 15)
SERVICE_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
API_CHECK = Path(__file__).resolve().with_name("hermes_api_check.py")
API_STATUS = HOME / "state" / "api-check.json"
API_TIMEOUT_S = 330
API_RECHECK_S = number("HERMES_AFTER_UPDATE_API_RECHECK_S", 600)

CHECK_CMD = os.environ.get("HERMES_AFTER_UPDATE_CHECK", "").strip()
APPLY_CMD = os.environ.get("HERMES_AFTER_UPDATE_APPLY", "").strip()


def commands() -> tuple[list[str] | None, list[str] | None]:
    """(check, apply). Each is None when the operator supplied none. The hook is looked for on every
    run, so one dropped in later is used without touching the scheduler."""
    hook = ["/bin/bash", str(HOOK)] if HOOK.is_file() else None
    return (
        shlex.split(CHECK_CMD) if CHECK_CMD else (hook + ["check"] if hook else None),
        shlex.split(APPLY_CMD) if APPLY_CMD else (hook + ["apply"] if hook else None),
    )


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it exists, it is another user's
    except (OverflowError, ValueError):
        return False
    return True


def updating() -> bool:
    """True while a live process holds the update marker. A marker left by a dead one is ignored.

    The marker body is the owner's pid, the start time (never read here), an optional creation time
    and optional `delegate:<pid> ...` lines. Any listed pid that is alive holds the install."""
    try:
        raw = MARKER.read_text(encoding="utf8", errors="replace")
        age = time.time() - MARKER.stat().st_mtime
    except FileNotFoundError:
        return False
    except OSError:
        return True  # present and unreadable: unjudgeable, so treated as held
    lines = raw.splitlines()
    heads = [ln.split()[0] for ln in lines[:1] if ln.split()]
    for ln in lines[2:]:
        if ln.startswith("delegate:") and ln.split():
            heads.append(ln.split()[0][len("delegate:") :])
    pids = [int(h) for h in heads if h.isdigit() and int(h) > 1]
    if not pids:
        return (
            age < EMPTY_MARKER_STALE_S
        )  # empty or odd: one being written, until it is clearly stale
    return any(alive(p) for p in pids)


def run(cmd: list[str], timeout: float, trigger: str) -> tuple[int, str]:
    env = dict(os.environ, HERMES_HOME=str(HOME), HERMES_AFTER_UPDATE_TRIGGER=trigger)
    return execute(cmd, timeout, env)


def execute(cmd: list[str], timeout: float, env: dict) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout:g} seconds: {cmd[0]}"
    except (OSError, ValueError) as exc:
        return 127, f"{type(exc).__name__}: {exc}"
    return p.returncode, (p.stdout + p.stderr).strip()


def head() -> str:
    rc, out = run(["git", "-C", str(CHECKOUT), "rev-parse", "--short", "HEAD"], 10, "")
    return out if rc == 0 else ""


def read_status() -> dict:
    try:
        data = json.loads(STATUS.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_status(state: str, trigger: str, detail: str, at_head: str) -> dict:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = {
        "at": now,
        "state": state,
        "trigger": trigger,
        "detail": detail[-600:],
        "head": at_head,
    }
    tmp = STATUS.with_name(STATUS.name + ".tmp")
    tmp.write_text(json.dumps(record), encoding="utf8")
    os.replace(tmp, STATUS)
    return record


# ---------------------------------------------------------------- services that predate the step


def declared() -> tuple[list[str], list[str], list[str]]:
    """(services, patched files, problems) the operator named. A variable wins over the settings
    file, per list. An entry that is not a plain launchd label, or a file that is absolute or climbs
    out of the checkout, is dropped and named in the problems, never used."""
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}

    def pick(setting: str, key: str, split: str) -> list[str]:
        if setting:
            items = re.split(split, setting)
        else:
            listed = data.get(key)
            items = [str(i) for i in listed] if isinstance(listed, list) else []
        return [i.strip() for i in items if i.strip()]

    problems: list[str] = []
    services: list[str] = []
    for label in pick(SERVICES_SETTING, "services", r"[,\s]+"):
        if not SERVICE_LABEL.match(label):
            problems.append(f"service name ignored, not a plain launchd label: {label[:60]}")
        elif label not in services:
            services.append(label)
    files: list[str] = []
    for rel in pick(PATCHED_FILES_SETTING, "patched_files", r"[,\n]"):
        parts = PurePosixPath(rel).parts
        if PurePosixPath(rel).is_absolute() or ".." in parts or not parts:
            problems.append(f"patched file ignored, not inside the checkout: {rel[:60]}")
        elif rel not in files:
            files.append(rel)
    return services, files, problems


def patched_at(files: list[str]) -> float:
    """When the newest declared file was written, 0 when none can be read."""
    newest = 0.0
    for rel in files:
        try:
            newest = max(newest, (CHECKOUT / rel).stat().st_mtime)
        except OSError:
            continue
    return newest


def service_pid(label: str) -> tuple[int | None, str]:
    """(pid launchd runs the service as, why not). The pid is None when it is not running. A
    launchctl that cannot be read is a reason, never read as 'not running'."""
    rc, out = execute([LAUNCHCTL, "list"], 15, dict(os.environ))
    if rc != 0:
        return None, f"launchctl list could not be read (code {rc}), so {label} was not judged"
    for line in out.splitlines():
        cols = line.split("\t")
        if len(cols) == 3 and cols[2].strip() == label and cols[0].strip().isdigit():
            return int(cols[0]), ""
    return None, ""


def started_at(pid: int) -> float | None:
    # the start time is parsed, so its words must not be localised
    env = dict(os.environ, LC_ALL="C")
    rc, out = execute([PS, "-o", "lstart=", "-p", str(pid)], 10, env)
    if rc != 0 or not out.strip():
        return None
    try:
        return time.mktime(time.strptime(" ".join(out.split()), "%a %b %d %H:%M:%S %Y"))
    except ValueError:
        return None


def served_connections(pid: int) -> int | None:
    """How many established connections the process serves, None when lsof cannot say. Its own
    outbound connections do not count: only those whose local port is one it listens on. With no
    listening port found every established connection counts."""
    rc, out = execute([LSOF, "-nP", "-a", "-p", str(pid), "-iTCP", "-FnT"], 20, dict(os.environ))
    if rc not in (0, 1):
        return None
    records: list[dict] = []
    cur: dict | None = None
    for line in out.splitlines():
        if line.startswith("f"):
            cur = {}
            records.append(cur)
        elif cur is not None and line.startswith("n"):
            cur["name"] = line[1:]
        elif cur is not None and line.startswith("TST="):
            cur["state"] = line[4:]
    listening = {
        r["name"].rsplit(":", 1)[-1] for r in records if r.get("state") == "LISTEN" and "name" in r
    }
    count = 0
    for r in records:
        if r.get("state") != "ESTABLISHED" or "->" not in r.get("name", ""):
            continue
        local = r["name"].split("->", 1)[0]
        if not listening or local.rsplit(":", 1)[-1] in listening:
            count += 1
    return count


def restart_if_stale(label: str, changed: float) -> tuple[str, str]:
    """(outcome, message) for one service: `none` (not running, or newer than the files), `restarted`,
    `busy` (open connections, or they could not be read, left alone) or `failed`. Anything that cannot
    be read counts as busy or failed, never as safe to restart."""
    pid, why = service_pid(label)
    if pid is None:
        return ("failed", why) if why else ("none", "")
    started = started_at(pid)
    if started is None:
        return "failed", f"{label} (pid {pid}) start time could not be read, so it was not judged"
    if started >= changed:
        return "none", ""
    conns = served_connections(pid)
    if conns is None:
        return (
            "busy",
            f"{label} (pid {pid}) predates the patched files and its connections could not be read, not restarted",
        )
    if conns:
        word = "connection" if conns == 1 else "connections"
        return (
            "busy",
            f"{label} (pid {pid}) predates the patched files and has {conns} open {word}, not restarted",
        )
    target = f"gui/{os.getuid()}/{label}"
    rc, out = execute([LAUNCHCTL, "kickstart", "-k", target], 30, dict(os.environ))
    if rc != 0:
        return (
            "failed",
            f"launchctl kickstart -k {target} failed (code {rc}): {' '.join(out.split())[:200]}",
        )
    deadline = time.time() + SERVICE_SETTLE_S
    while True:
        now_pid, _ = service_pid(label)
        if now_pid is not None and now_pid != pid:
            return (
                "restarted",
                f"restarted {label} (pid {pid} predated the patched files, now pid {now_pid})",
            )
        if time.time() >= deadline:
            return (
                "failed",
                f"{label} did not come back with a new pid within {SERVICE_SETTLE_S:g} seconds",
            )
        time.sleep(min(POLL_S, 0.5))


def restart_stale_services(since: float | None = None) -> tuple[str, str]:
    """Restart each declared service that started before the declared files were written and serves
    nothing. (outcome, message): `failed` if any failed or a setting is unusable, else `busy` if any was
    left alone, else `restarted` if any was, else `none`. Nothing declared is `none`."""
    services, files, problems = declared()
    if not services and not problems:
        return "none", ""
    messages = list(problems)
    outcomes = ["failed"] * len(problems)
    changed = since if since is not None else patched_at(files)
    if services and not files and since is None:
        messages.append("services are named but no patched files, so no service can be judged")
        outcomes.append("failed")
    elif services and not changed:
        messages.append("none of the named patched files could be read, so no service was judged")
        outcomes.append("failed")
    else:
        for label in services:
            outcome, message = restart_if_stale(label, changed)
            outcomes.append(outcome)
            if message:
                messages.append(message)
    for outcome in ("failed", "busy", "restarted"):
        if outcome in outcomes:
            return outcome, ". ".join(messages)
    return "none", ""


# ---------------------------------------------------------------- calls our own code makes into the agent


def api_settings() -> dict | None:
    """The `api_check` setting: true, or {"dirs": [...], "skip": [...]}. None when it is off."""
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None
    wanted = data.get("api_check") if isinstance(data, dict) else None
    if not wanted:
        return None
    wanted = wanted if isinstance(wanted, dict) else {}

    def names(key: str) -> list[str]:
        listed = wanted.get(key)
        return [str(i) for i in listed if str(i).strip()] if isinstance(listed, list) else []

    dirs = [str(Path(d).expanduser()) for d in names("dirs")]
    if not dirs:
        dirs = [str(d) for d in (HOME / "scripts", HOME / "plugins") if d.is_dir()]
    return {"dirs": dirs, "skip": names("skip")}


def read_api() -> dict:
    try:
        data = json.loads(API_STATUS.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def api_due(now_head: str) -> bool:
    """True when the check is on and has not looked at this commit, or its last finding is old
    enough to look at again."""
    if api_settings() is None:
        return False
    last = read_api()
    if last.get("head") != now_head:
        return True
    return bool(last.get("problem")) and time.time() - float(last.get("epoch") or 0) > API_RECHECK_S


def api_problem(now_head: str) -> str:
    """What the check found wrong, "" when nothing or off. It runs once per commit, and a finding is
    looked at again after API_RECHECK_S so that a fix made by hand clears it."""
    settings = api_settings()
    if settings is None:
        return ""
    if not api_due(now_head):
        return str(read_api().get("problem") or "")
    cmd = [sys.executable, str(API_CHECK), *[f"--skip={n}" for n in settings["skip"]]]
    env = dict(os.environ, HERMES_HOME=str(HOME), HERMES_UPDATE_CHECKOUT=str(CHECKOUT))
    code, out = execute(cmd + settings["dirs"], API_TIMEOUT_S, env)
    problem = ""
    if code != 0:
        found = [ln for ln in out.splitlines() if ln.startswith(("MISSING:", "CANNOT:"))]
        problem = " ".join(found) or out[-300:] or f"the agent call check ended with code {code}"
    API_STATUS.parent.mkdir(parents=True, exist_ok=True)
    record = {"head": now_head, "epoch": time.time(), "problem": problem[:600]}
    API_STATUS.write_text(json.dumps(record), encoding="utf8")
    return record["problem"]


def settle(trigger: str, detail: str, now_head: str, last: dict) -> dict | None:
    """The step is in place. Bring the declared services up to date and record the outcome. A service
    left alone or a failed restart is `attention` with its reason, written once and looked at again on
    the next run, which is cheap, so it turns `ok` as soon as the service is idle."""
    outcome, note = restart_stale_services()
    problem = api_problem(now_head)
    if outcome in ("busy", "failed") or problem:
        # a finding leads, so that it survives the record's length limit
        note = " ".join(x for x in (problem, note if outcome != "none" else "") if x)
        if (
            last.get("state") == "attention"
            and last.get("detail") == note[-600:]
            and last.get("head") == now_head
        ):
            return None
        return write_status("attention", trigger, note, now_head)
    if outcome == "restarted":
        detail = f"{detail} {note}"
    return write_status("ok", trigger, detail, now_head)


def hold_for_update() -> bool:
    """Wait for the marker to go. True when the update is over, False when the wait ran out."""
    deadline = time.time() + WAIT_S
    while updating():
        if time.time() > deadline:
            return False
        time.sleep(POLL_S)
    return True


def tick() -> dict | None:
    """Run once. Returns the record written, or None when there was nothing to do."""
    check, apply = commands()
    if check is None and apply is None and api_settings() is None:
        return None
    trigger = "drift"
    if updating():
        trigger = "update"
        write_status(
            "waiting", trigger, "An update is running. The step runs when it finishes.", head()
        )
        if not hold_for_update():
            return write_status(
                "waiting", trigger, "The update is still running. Looking again shortly.", head()
            )
    now_head = head()
    last = read_status()
    due = api_due(now_head)

    if check is None and apply is None:  # only the agent call check is on
        if not due and last.get("state") not in ("waiting", "attention"):
            return None
        trigger = trigger if trigger == "update" else "release"
        return settle(trigger, "The agent calls were checked.", now_head, last)

    code, out = run(check, CHECK_TIMEOUT_S, trigger) if check else (MISSING, "")
    if check and code not in (IN_PLACE, MISSING):
        if last.get("state") == "attention" and last.get("head") == now_head:
            return None  # reported already for this release, not repeated every minute
        return write_status(
            "attention", trigger, out or f"The check ended with code {code}.", now_head
        )
    if check is None and trigger == "drift":
        # Without a check drift cannot be seen, but a changed commit shows an update that started
        # and ended between two runs. The first run only records where things stand.
        if not last:
            return write_status("ok", "baseline", "Recorded the install's commit.", now_head)
        if last.get("head") == now_head:
            return settle("release", "The step is in place.", now_head, last) if due else None
        trigger = "release"
    if code == IN_PLACE:
        # a record still at attention turns ok here, so a step put right by hand stops asking
        if trigger == "drift" and last.get("state") not in ("waiting", "attention") and not due:
            return None
        return settle(trigger, "The step is in place.", now_head, last)
    if trigger == "drift" and last.get("state") == "attention" and last.get("head") == now_head:
        return None  # it failed on this release already, so it is not run again every minute
    if apply is None:
        return write_status(
            "attention",
            trigger,
            "The check says the step is missing and no apply command is set.",
            now_head,
        )
    code, out = run(apply, APPLY_TIMEOUT_S, trigger)
    if code != 0:
        return write_status(
            "attention", trigger, out or f"The apply command ended with code {code}.", now_head
        )
    if check:
        code, out = run(check, CHECK_TIMEOUT_S, trigger)
        if code != IN_PLACE:
            return write_status(
                "attention",
                trigger,
                out or f"The check still ended with code {code} after the apply.",
                now_head,
            )
    return settle(trigger, "The step was applied.", now_head, last)


def services_command(args: list[str]) -> int:
    """`services [--since EPOCH]`: only the services part. Exit 0 nothing to do or restarted, 3 left alone
    because it is busy, 1 it could not be judged or restarted, 2 a bad argument."""
    since = None
    if args:
        try:
            if len(args) != 2 or args[0] != "--since":
                raise ValueError
            since = float(args[1])
        except ValueError:
            print("usage: hermes_after_update.py services [--since EPOCH]", file=sys.stderr)
            return 2
    outcome, message = restart_stale_services(since)
    if message:
        print(message)
    return {"none": 0, "restarted": 0, "busy": 3}.get(outcome, 1)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["services"]:
        return services_command(argv[1:])
    record = tick()
    if record is not None:
        print(json.dumps(record))
    return 1 if record is not None and record["state"] == "attention" else 0


if __name__ == "__main__":
    sys.exit(main())
