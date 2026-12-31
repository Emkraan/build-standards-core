import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from support import ROOT, Work, load

SCRIPT = ROOT / "hermes" / "after-update" / "hermes_after_update.py"
PLIST = ROOT / "hermes" / "after-update" / "ai.hermes.after-update.plist"
apply_setup = load("apply_setup_after_update", "hermes/apply_setup.py")

# A stand-in operator step. `check` exits with the number in the file "want" (0 in place, 10
# missing). `apply` records a call, and makes the step in place unless the file "broken" exists.
STEP = """
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
want = int(open(os.path.join(here, "want")).read())
if sys.argv[1] == "check":
    open(os.path.join(here, "calls"), "a").write("check:" + os.environ["HERMES_AFTER_UPDATE_TRIGGER"] + "\\n")
    sys.exit(want)
open(os.path.join(here, "calls"), "a").write("apply\\n")
if os.path.exists(os.path.join(here, "broken")):
    print("could not apply")
    sys.exit(3)
open(os.path.join(here, "want"), "w").write("0")
"""


CHECKER = """
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, "api-calls"), "a").write("run\\n")
if os.path.exists(os.path.join(here, "gone")):
    print("MISSING: store.sessions.gone, used by job.py")
    sys.exit(10)
print("OK: fine")
"""


def git(repo, *args):
    cfg = ["-c", "user.name=t", "-c", "user.email=noreply"]
    subprocess.run(["git", "-C", str(repo), *cfg, *args], check=True, capture_output=True)


class AfterUpdate(Work):
    """The script against a scratch agent home and a stand-in step, never the real one."""

    def setUp(self):
        super().setUp()
        self.home = self.dir / "home"
        (self.home / "scripts").mkdir(parents=True)
        self.step = self.dir / "step.py"
        self.step.write_text(STEP, encoding="utf8")
        self.put("want", "0")
        self.repo = self.dir / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")

    def put(self, name, text):
        (self.dir / name).write_text(text, encoding="utf8")

    def module(self, **extra):
        env = {
            "HERMES_HOME": str(self.home),
            "HERMES_UPDATE_CHECKOUT": str(self.repo),
            "HERMES_AFTER_UPDATE_POLL_S": "0.05",
            "HERMES_AFTER_UPDATE_CHECK": "",
            "HERMES_AFTER_UPDATE_APPLY": "",
            "HERMES_AFTER_UPDATE_HOOK": "",
        }
        env.update(extra)
        with mock.patch.dict(os.environ, env):
            return load("hermes_after_update", "hermes/after-update/hermes_after_update.py")

    def with_commands(self, **extra):
        py, step = sys.executable, self.step
        return self.module(
            HERMES_AFTER_UPDATE_CHECK=f"{py} {step} check",
            HERMES_AFTER_UPDATE_APPLY=f"{py} {step} apply",
            **extra,
        )

    def calls(self):
        try:
            return (self.dir / "calls").read_text(encoding="utf8").split()
        except FileNotFoundError:
            return []

    def applied(self):
        return [c for c in self.calls() if c == "apply"]

    def marker(self, text):
        (self.home / ".hermes-update-in-progress").write_text(text, encoding="utf8")

    def unmark(self):
        (self.home / ".hermes-update-in-progress").unlink()

    def status(self):
        return json.loads((self.home / "state" / "after-update.json").read_text(encoding="utf8"))

    def sleeper(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(proc.kill)
        return proc


class Quiet(AfterUpdate):
    def test_nothing_supplied_does_nothing_at_all(self):
        au = self.module()
        self.marker(f"{os.getpid()}\n")
        self.assertIsNone(au.tick())
        self.assertFalse((self.home / "state").exists())

    def test_a_step_in_place_with_no_update_is_silent(self):
        self.assertIsNone(self.with_commands().tick())
        self.assertEqual(self.applied(), [])
        self.assertFalse((self.home / "state").exists())

    def test_a_missing_step_is_applied_and_recorded(self):
        self.put("want", "10")
        rec = self.with_commands().tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "drift"))
        self.assertEqual(self.applied(), ["apply"])
        self.assertEqual(self.status()["state"], "ok")


class AttentionClears(AfterUpdate):
    def test_a_step_put_right_by_hand_turns_the_record_ok_once(self):
        self.put("want", "10")
        self.put("broken", "")
        au = self.with_commands()
        self.assertEqual(au.tick()["state"], "attention")
        self.assertIsNone(au.tick(), "still failing: not reported twice")
        self.put("want", "0")
        self.assertEqual(au.tick()["state"], "ok")
        self.assertEqual(self.status()["state"], "ok")
        self.assertIsNone(au.tick(), "and it is quiet again after that")


class Waiting(AfterUpdate):
    def test_nothing_runs_while_the_update_runs_and_the_step_lands_when_it_ends(self):
        proc = self.sleeper()
        self.marker(f"{proc.pid}\n1\nct:1.000\n")
        self.put("want", "10")
        seen = []

        def finish():
            seen.append(self.calls())
            self.unmark()

        timer = threading.Timer(0.4, finish)
        timer.start()
        self.addCleanup(timer.cancel)
        rec = self.with_commands().tick()
        self.assertEqual(seen, [[]], "the step must not run while the update runs")
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "update"))
        self.assertEqual(self.applied(), ["apply"])

    def test_a_delegate_line_holds_the_install_when_the_owner_is_gone(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        proc = self.sleeper()
        au = self.module()
        self.marker(f"{gone.pid}\n1\nct:1.000\ndelegate:{proc.pid} ct:2.000\n")
        self.assertTrue(au.updating())
        proc.kill()
        proc.wait()
        self.assertFalse(au.updating())

    def test_a_marker_left_by_a_dead_process_is_ignored(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        self.marker(f"{gone.pid}\n")
        self.assertFalse(self.module().updating())

    def test_the_start_time_line_is_never_read_as_a_process(self):
        self.marker(f"{2**31 - 5}\n{os.getpid()}\n")  # line 2 names a live pid: not an owner
        self.assertFalse(self.module().updating())

    def test_an_empty_marker_holds_only_while_it_is_young(self):
        au = self.module()
        self.marker("")
        self.assertTrue(au.updating())
        old = time.time() - 3600
        os.utime(self.home / ".hermes-update-in-progress", (old, old))
        self.assertFalse(au.updating())

    def test_a_long_update_is_left_for_the_next_run_which_records_it_done(self):
        self.marker(f"{os.getpid()}\n")
        au = self.with_commands(HERMES_AFTER_UPDATE_WAIT_S="0.1")
        self.assertEqual(au.tick()["state"], "waiting")
        self.assertEqual(self.calls(), [])
        self.unmark()
        self.assertEqual(au.tick()["state"], "ok")

    def test_an_update_that_ended_with_the_step_intact_still_records_ok(self):
        self.marker(f"{os.getpid()}\n")
        au = self.with_commands()
        timer = threading.Timer(0.2, self.unmark)
        timer.start()
        self.addCleanup(timer.cancel)
        rec = au.tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "update"))
        self.assertEqual(self.applied(), [])


class Failures(AfterUpdate):
    def test_a_check_that_cannot_tell_is_reported_once_per_release(self):
        self.put("want", "2")
        au = self.with_commands()
        self.assertEqual(au.tick()["state"], "attention")
        self.assertIsNone(au.tick())
        self.assertEqual(self.applied(), [])

    def test_an_apply_that_fails_is_reported_and_not_repeated_every_run(self):
        self.put("want", "10")
        self.put("broken", "")
        au = self.with_commands()
        rec = au.tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("could not apply", rec["detail"])
        self.assertIsNone(au.tick())
        self.assertEqual(self.applied(), ["apply"])

    def test_an_apply_the_check_does_not_confirm_is_attention(self):
        self.put("want", "10")
        py = sys.executable
        au = self.module(
            HERMES_AFTER_UPDATE_CHECK=f"{py} {self.step} check",
            HERMES_AFTER_UPDATE_APPLY=f"{py} -c pass",
        )
        self.assertEqual(au.tick()["state"], "attention")

    def test_a_missing_step_with_no_apply_command_is_attention(self):
        self.put("want", "10")
        au = self.module(HERMES_AFTER_UPDATE_CHECK=f"{sys.executable} {self.step} check")
        rec = au.tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("no apply command", rec["detail"])

    def test_a_command_that_does_not_exist_is_attention_not_a_crash(self):
        au = self.module(HERMES_AFTER_UPDATE_CHECK=str(self.dir / "absent-command"))
        self.assertEqual(au.tick()["state"], "attention")

    def test_a_command_that_hangs_is_stopped(self):
        au = self.module(
            HERMES_AFTER_UPDATE_CHECK=f"{sys.executable} -c 'import time; time.sleep(30)'",
            HERMES_AFTER_UPDATE_CHECK_TIMEOUT_S="0.3",
        )
        rec = au.tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("timed out", rec["detail"])

    def test_the_record_is_cut_to_a_short_tail(self):
        self.put("want", "10")
        self.put("broken", "")
        long_step = self.dir / "long.py"
        long_step.write_text(
            "import sys\nprint('x' * 5000)\nsys.exit(10 if sys.argv[1] == 'check' else 3)\n",
            encoding="utf8",
        )
        py = sys.executable
        au = self.module(
            HERMES_AFTER_UPDATE_CHECK=f"{py} {long_step} check",
            HERMES_AFTER_UPDATE_APPLY=f"{py} {long_step} apply",
        )
        self.assertLessEqual(len(au.tick()["detail"]), 600)


class Hook(AfterUpdate):
    def hook(self):
        path = self.home / "scripts" / "after-update.sh"
        path.write_text(
            f"#!/bin/bash\nexec '{sys.executable}' '{self.step}' \"$1\"\n", encoding="utf8"
        )
        return path

    def test_the_hook_at_the_conventional_path_is_found(self):
        self.hook()
        self.put("want", "10")
        rec = self.module().tick()
        self.assertEqual(rec["state"], "ok")
        self.assertEqual(self.applied(), ["apply"])

    def test_a_command_in_the_environment_wins_over_the_hook(self):
        self.hook()
        self.put("want", "10")
        marker = self.dir / "env-apply-ran"
        py = sys.executable
        au = self.module(
            HERMES_AFTER_UPDATE_CHECK=f"{py} {self.step} check",
            HERMES_AFTER_UPDATE_APPLY=f"{py} -c \"open(r'{marker}', 'w').write('x')\"",
        )
        self.assertEqual(au.tick()["state"], "attention")  # the stand-in apply changed nothing
        self.assertTrue(marker.exists())
        self.assertEqual(self.applied(), [])

    def test_a_hook_path_from_the_environment_is_used(self):
        other = self.dir / "elsewhere.sh"
        other.write_text(
            f"#!/bin/bash\nexec '{sys.executable}' '{self.step}' \"$1\"\n", encoding="utf8"
        )
        self.put("want", "10")
        self.assertEqual(self.module(HERMES_AFTER_UPDATE_HOOK=str(other)).tick()["state"], "ok")


class WithoutACheck(AfterUpdate):
    """An apply command alone: it runs after an update, and when the install's commit changes."""

    def apply_only(self):
        return self.module(HERMES_AFTER_UPDATE_APPLY=f"{sys.executable} {self.step} apply")

    def test_the_first_run_records_a_baseline_and_applies_nothing(self):
        rec = self.apply_only().tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "baseline"))
        self.assertEqual(self.applied(), [])
        self.assertIsNone(self.apply_only().tick())

    def test_a_new_commit_between_runs_runs_the_apply_once(self):
        au = self.apply_only()
        au.tick()
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "y")
        rec = au.tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "release"))
        self.assertIsNone(au.tick())
        self.assertEqual(self.applied(), ["apply"])

    def test_an_update_in_flight_always_runs_the_apply(self):
        self.marker(f"{os.getpid()}\n")
        au = self.apply_only()
        timer = threading.Timer(0.2, self.unmark)
        timer.start()
        self.addCleanup(timer.cancel)
        rec = au.tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "update"))
        self.assertEqual(self.applied(), ["apply"])


class EntryPoint(AfterUpdate):
    def run_script(self, **extra):
        env = dict(
            os.environ,
            HERMES_HOME=str(self.home),
            HERMES_UPDATE_CHECKOUT=str(self.repo),
            HERMES_AFTER_UPDATE_CHECK=f"{sys.executable} {self.step} check",
            HERMES_AFTER_UPDATE_APPLY=f"{sys.executable} {self.step} apply",
        )
        env.update(extra)
        return subprocess.run(
            [sys.executable, str(SCRIPT)], capture_output=True, text=True, env=env, timeout=60
        )

    def test_quiet_and_zero_when_nothing_happened(self):
        res = self.run_script()
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))

    def test_applied_prints_one_json_line_and_exits_zero(self):
        self.put("want", "10")
        res = self.run_script()
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout)["state"], "ok")

    def test_attention_exits_one(self):
        self.put("want", "10")
        self.put("broken", "")
        res = self.run_script()
        self.assertEqual(res.returncode, 1)
        self.assertEqual(json.loads(res.stdout)["state"], "attention")

    def test_with_nothing_supplied_it_exits_zero_and_prints_nothing(self):
        res = self.run_script(HERMES_AFTER_UPDATE_CHECK="", HERMES_AFTER_UPDATE_APPLY="")
        self.assertEqual((res.returncode, res.stdout), (0, ""))

    def test_the_source_is_ascii(self):
        text = SCRIPT.read_text(encoding="utf8")
        text.encode("ascii")


# Stand-ins for the platform tools the services part calls. State is one file per fact in a folder:
#   services          one "<label> <pid>" per line, what launchctl list shows as running
#   start-<pid>       the epoch the process started (ps)
#   lsof-<pid>        the raw lsof -FnT output for the process
#   lsof_broken       when present lsof fails
#   kick_fails        when present kickstart fails
#   stays             when present a kickstart leaves the same pid running
#   list_fails        when present launchctl list fails
TOOL = """#!{python}
import os, sys, time
here = {here!r}
args = sys.argv[1:]
def read(name):
    try:
        return open(os.path.join(here, name)).read()
    except OSError:
        return None
def log(line):
    open(os.path.join(here, "tool.log"), "a").write(line + "\\n")
tool = os.path.basename(sys.argv[0])
if tool == "launchctl":
    if args[:1] == ["list"]:
        if read("list_fails") is not None:
            sys.exit(113)
        print("PID\\tStatus\\tLabel")
        for line in (read("services") or "").splitlines():
            label, pid = line.split()
            print(pid + "\\t0\\t" + label)
        print("-\\t0\\tcom.example.idle")
    elif args[:2] == ["kickstart", "-k"]:
        log("kick " + args[2])
        if read("kick_fails") is not None:
            print("Could not find service")
            sys.exit(113)
        if read("stays") is None:
            label = args[2].rsplit("/", 1)[-1]
            rows = [l.split() for l in (read("services") or "").splitlines()]
            open(os.path.join(here, "services"), "w").write(
                "".join(r[0] + " " + (str(int(r[1]) + 1000) if r[0] == label else r[1]) + "\\n" for r in rows))
            for r in rows:
                if r[0] == label:
                    open(os.path.join(here, "start-" + str(int(r[1]) + 1000)), "w").write(str(time.time()))
elif tool == "ps":
    log("ps LC_ALL=" + os.environ.get("LC_ALL", ""))
    start = read("start-" + args[-1])
    if start is None:
        sys.exit(1)
    print(time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(float(start))))
elif tool == "lsof":
    if read("lsof_broken") is not None:
        sys.exit(2)
    out = read("lsof-" + args[args.index("-p") + 1])
    if out is None:
        sys.exit(1)
    print(out, end="")
"""
LISTEN = "f5\nn*:9119\nTST=LISTEN\n"
SERVED = "f6\nn127.0.0.1:9119->127.0.0.1:50000\nTST=ESTABLISHED\n"
OUTBOUND = "f7\nn127.0.0.1:50001->127.0.0.1:8642\nTST=ESTABLISHED\n"
LABEL = "com.example.relay"
PATCHED = "agent/patched.py"


class Services(AfterUpdate):
    """Services that predate the step's files are restarted once the step is in place, never while busy."""

    def setUp(self):
        super().setUp()
        self.tools = self.dir / "tools"
        self.tools.mkdir()
        self.bin = {}
        for name in ("launchctl", "ps", "lsof"):
            path = self.tools / name
            path.write_text(
                TOOL.format(python=sys.executable, here=str(self.tools)), encoding="utf8"
            )
            path.chmod(0o755)
            self.bin[name] = str(path)
        (self.repo / "agent").mkdir()
        self.patched = self.repo / PATCHED
        self.patched.write_text("x", encoding="utf8")
        self.patched_at = time.time() - 100
        os.utime(self.patched, (self.patched_at, self.patched_at))
        self.run_service(4321, started=self.patched_at - 500, lsof=LISTEN)

    def run_service(self, pid, started, lsof, label=LABEL):
        with open(self.tools / "services", "a", encoding="utf8") as f:
            f.write(f"{label} {pid}\n")
        (self.tools / f"start-{pid}").write_text(str(started), encoding="utf8")
        (self.tools / f"lsof-{pid}").write_text(lsof, encoding="utf8")

    def flag(self, name, on=True):
        path = self.tools / name
        if on:
            path.write_text("", encoding="utf8")
        else:
            path.unlink()

    def tool_log(self):
        try:
            return (self.tools / "tool.log").read_text(encoding="utf8").splitlines()
        except FileNotFoundError:
            return []

    def kicks(self):
        return [line for line in self.tool_log() if line.startswith("kick ")]

    def configured(self, **extra):
        env = {
            "HERMES_AFTER_UPDATE_SERVICES": LABEL,
            "HERMES_AFTER_UPDATE_PATCHED_FILES": PATCHED,
            "HERMES_AFTER_UPDATE_LAUNCHCTL": self.bin["launchctl"],
            "HERMES_AFTER_UPDATE_PS": self.bin["ps"],
            "HERMES_AFTER_UPDATE_LSOF": self.bin["lsof"],
            "HERMES_AFTER_UPDATE_SERVICE_SETTLE_S": "2",
            **extra,
        }
        return self.with_commands(**env)

    def test_nothing_named_never_touches_a_service(self):
        self.put("want", "10")
        rec = self.with_commands(HERMES_AFTER_UPDATE_LAUNCHCTL=self.bin["launchctl"]).tick()
        self.assertEqual((rec["state"], rec["detail"]), ("ok", "The step was applied."))
        self.assertEqual(self.tool_log(), [])

    def test_an_idle_service_older_than_the_files_is_restarted_after_the_step(self):
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "drift"))
        self.assertIn(f"restarted {LABEL}", rec["detail"])
        self.assertEqual(self.kicks(), [f"kick gui/{os.getuid()}/{LABEL}"])
        self.assertIsNone(self.configured().tick(), "and it is quiet once the service is current")
        self.assertEqual(len(self.kicks()), 1)

    def test_the_restart_follows_an_update_that_was_running(self):
        proc = self.sleeper()
        self.marker(f"{proc.pid}\n1\nct:1.000\n")
        self.put("want", "10")
        timer = threading.Timer(0.3, self.unmark)
        timer.start()
        self.addCleanup(timer.cancel)
        rec = self.configured().tick()
        self.assertEqual((rec["state"], rec["trigger"]), ("ok", "update"))
        self.assertEqual(len(self.kicks()), 1)

    def test_a_step_already_in_place_still_settles_the_services_after_an_update(self):
        proc = self.sleeper()
        self.marker(f"{proc.pid}\n1\nct:1.000\n")
        timer = threading.Timer(0.3, self.unmark)
        timer.start()
        self.addCleanup(timer.cancel)
        rec = self.configured().tick()
        self.assertEqual(rec["trigger"], "update")
        self.assertEqual(self.applied(), [])
        self.assertEqual(len(self.kicks()), 1)

    def test_a_service_that_started_after_the_files_is_left_alone(self):
        (self.tools / "services").write_text("", encoding="utf8")
        self.run_service(777, started=self.patched_at + 10, lsof=LISTEN)
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual((rec["state"], rec["detail"]), ("ok", "The step was applied."))
        self.assertEqual(self.kicks(), [])

    def test_a_service_that_is_not_running_is_skipped(self):
        (self.tools / "services").write_text("", encoding="utf8")
        self.put("want", "10")
        self.assertEqual(self.configured().tick()["state"], "ok")
        self.assertEqual(self.kicks(), [])

    def test_a_busy_service_is_left_alone_then_restarted_once_idle(self):
        (self.tools / "lsof-4321").write_text(LISTEN + SERVED, encoding="utf8")
        self.put("want", "10")
        au = self.configured()
        rec = au.tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("1 open connection, not restarted", rec["detail"])
        self.assertEqual(self.kicks(), [])
        self.assertIsNone(au.tick(), "the same reason is not written twice")
        (self.tools / "lsof-4321").write_text(LISTEN, encoding="utf8")
        rec = au.tick()
        self.assertEqual(rec["state"], "ok")
        self.assertIn(f"restarted {LABEL}", rec["detail"])
        self.assertEqual(len(self.kicks()), 1)

    def test_its_own_outbound_connection_is_not_a_reason_to_wait(self):
        (self.tools / "lsof-4321").write_text(LISTEN + OUTBOUND, encoding="utf8")
        self.put("want", "10")
        self.assertEqual(self.configured().tick()["state"], "ok")
        self.assertEqual(len(self.kicks()), 1)

    def test_an_unreadable_lsof_counts_as_busy(self):
        self.flag("lsof_broken")
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("connections could not be read", rec["detail"])
        self.assertEqual(self.kicks(), [])

    def test_an_unreadable_start_time_is_not_judged(self):
        (self.tools / "start-4321").unlink()
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("start time could not be read", rec["detail"])
        self.assertEqual(self.kicks(), [])

    def test_a_failed_kickstart_is_attention(self):
        self.flag("kick_fails")
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("kickstart -k", rec["detail"])
        self.assertIn("Could not find service", rec["detail"])

    def test_a_service_that_does_not_come_back_is_attention(self):
        self.flag("stays")
        self.put("want", "10")
        rec = self.configured(HERMES_AFTER_UPDATE_SERVICE_SETTLE_S="0.3").tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("did not come back", rec["detail"])

    def test_an_unreadable_launchctl_is_not_read_as_nothing_running(self):
        self.flag("list_fails")
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("launchctl list could not be read", rec["detail"])

    def test_a_service_with_no_files_named_is_reported_not_skipped(self):
        self.put("want", "10")
        rec = self.configured(HERMES_AFTER_UPDATE_PATCHED_FILES="").tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("no patched files", rec["detail"])
        self.assertEqual(self.kicks(), [])

    def test_files_that_cannot_be_read_are_reported_not_skipped(self):
        self.patched.unlink()
        self.put("want", "10")
        rec = self.configured().tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("none of the named patched files", rec["detail"])
        self.assertEqual(self.kicks(), [])

    def test_the_newest_of_several_files_decides(self):
        other = self.repo / "agent" / "other.py"
        other.write_text("y", encoding="utf8")
        newer = (
            self.patched_at + 700
        )  # after the service started, which was 500 before the first file
        os.utime(other, (newer, newer))
        (self.tools / "services").write_text("", encoding="utf8")
        self.run_service(888, started=self.patched_at + 300, lsof=LISTEN)
        self.put("want", "10")
        self.configured(HERMES_AFTER_UPDATE_PATCHED_FILES=f"{PATCHED}, agent/other.py").tick()
        self.assertEqual(len(self.kicks()), 1, "newer than the first file, older than the second")

    def test_a_name_that_is_not_a_label_or_a_path_outside_the_checkout_is_named_and_unused(self):
        self.put("want", "10")
        rec = self.configured(
            HERMES_AFTER_UPDATE_SERVICES=f"{LABEL} ../x&rm",
            HERMES_AFTER_UPDATE_PATCHED_FILES=f"{PATCHED}, ../outside, /etc/hosts",
        ).tick()
        self.assertEqual(rec["state"], "attention")
        self.assertIn("service name ignored", rec["detail"])
        self.assertIn("../x&rm"[:20], rec["detail"])
        self.assertIn("patched file ignored", rec["detail"])
        self.assertEqual([k for k in self.kicks() if LABEL not in k], [])

    def test_the_settings_file_is_read_and_a_variable_wins_over_it(self):
        settings = self.home / "scripts" / "after-update.json"
        settings.write_text(
            json.dumps({"services": [LABEL], "patched_files": [PATCHED]}), encoding="utf8"
        )
        self.put("want", "10")
        tools = {
            "HERMES_AFTER_UPDATE_LAUNCHCTL": self.bin["launchctl"],
            "HERMES_AFTER_UPDATE_PS": self.bin["ps"],
            "HERMES_AFTER_UPDATE_LSOF": self.bin["lsof"],
        }
        self.assertEqual(self.with_commands(**tools).tick()["state"], "ok")
        self.assertEqual(len(self.kicks()), 1)
        (self.tools / "services").write_text("", encoding="utf8")
        self.run_service(999, started=self.patched_at - 5, lsof=LISTEN, label="com.example.other")
        self.put("want", "10")
        self.with_commands(HERMES_AFTER_UPDATE_SERVICES="com.example.other", **tools).tick()
        self.assertEqual(self.kicks()[-1], f"kick gui/{os.getuid()}/com.example.other")

    def test_a_damaged_settings_file_means_nothing_named(self):
        (self.home / "scripts" / "after-update.json").write_text("{not json", encoding="utf8")
        self.put("want", "10")
        rec = self.with_commands(HERMES_AFTER_UPDATE_LAUNCHCTL=self.bin["launchctl"]).tick()
        self.assertEqual((rec["state"], rec["detail"]), ("ok", "The step was applied."))
        self.assertEqual(self.tool_log(), [])

    def test_the_start_time_is_read_in_the_c_locale(self):
        self.put("want", "10")
        self.configured(LC_ALL="de_DE.UTF-8").tick()
        self.assertIn("ps LC_ALL=C", self.tool_log())

    def test_nothing_runs_without_a_step_even_when_services_are_named(self):
        rec = self.module(
            HERMES_AFTER_UPDATE_SERVICES=LABEL,
            HERMES_AFTER_UPDATE_PATCHED_FILES=PATCHED,
            HERMES_AFTER_UPDATE_LAUNCHCTL=self.bin["launchctl"],
        ).tick()
        self.assertIsNone(rec)
        self.assertEqual(self.tool_log(), [])

    def command(self, *args, **extra):
        au = self.configured(**extra)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = au.main(["services", *args])
        return code, out.getvalue()

    def test_the_services_command_exit_codes(self):
        (self.tools / "lsof-4321").write_text(LISTEN + SERVED, encoding="utf8")
        code, out = self.command()
        self.assertEqual(code, 3)
        self.assertIn("open connection", out)
        (self.tools / "lsof-4321").write_text(LISTEN, encoding="utf8")
        self.flag("kick_fails")
        self.assertEqual(self.command()[0], 1)
        self.flag("kick_fails", False)
        self.assertEqual(self.command()[0], 0)
        self.assertEqual(self.command()[0], 0, "now current: nothing to do")
        self.assertEqual(self.command("--since", "x")[0], 2)
        self.assertEqual(self.command("--bogus")[0], 2)

    def test_the_services_command_takes_the_time_from_since(self):
        code, out = self.command(
            "--since", str(time.time() - 1000), HERMES_AFTER_UPDATE_PATCHED_FILES=""
        )
        self.assertEqual((code, out), (0, ""), "the service started after that time: left alone")
        code, out = self.command("--since", str(time.time()), HERMES_AFTER_UPDATE_PATCHED_FILES="")
        self.assertEqual(code, 0)
        self.assertIn("restarted", out)

    def test_the_services_command_needs_no_step(self):
        self.assertEqual(self.command()[0], 0)
        self.assertEqual(self.applied(), [])
        self.assertEqual(self.calls(), [])


class Install(Work):
    """apply_setup.ensure_after_update against a scratch agent home and a fake launchctl."""

    def setup_for(self, apply, loaded=False):
        s = apply_setup.Setup(self.dir / "home", apply=apply, binaries=False, after_update=True)
        s.launch_agents = self.dir / "agents"
        s.calls = []

        def launchctl(*args):
            s.calls.append(args[0])
            return 0 if (args[0] != "print" or loaded) else 1

        s.launchctl = launchctl
        return s

    def ensure(self, s):
        with mock.patch.object(apply_setup.sys, "platform", "darwin"):
            s.ensure_after_update()

    def test_it_is_off_unless_asked_for(self):
        self.assertFalse(apply_setup.Setup(self.dir, apply=True, binaries=False).after_update)

    def test_installs_the_script_and_a_60_second_agent_for_this_home(self):
        s = self.setup_for(True)
        self.ensure(s)
        home = self.dir / "home"
        self.assertEqual(
            (home / "scripts" / "hermes_after_update.py").read_text(encoding="utf8"),
            SCRIPT.read_text(encoding="utf8"),
        )
        plist = (self.dir / "agents" / "ai.hermes.after-update.plist").read_text(encoding="utf8")
        self.assertIn("<key>StartInterval</key><integer>60</integer>", plist)
        self.assertIn(str(home / "scripts" / "hermes_after_update.py"), plist)
        self.assertNotIn("__HERMES_HOME__", plist)
        self.assertNotIn("__HOME__", plist)
        self.assertTrue((home / "scripts" / "hermes_api_check.py").is_file())
        self.assertEqual(s.calls, ["print", "bootout", "bootstrap"])
        self.assertEqual(s.missing, [])
        self.assertEqual(len(s.changed), 3)

    def test_a_second_run_changes_nothing(self):
        self.ensure(self.setup_for(True))
        s = self.setup_for(True, loaded=True)
        self.ensure(s)
        self.assertEqual((s.changed, s.missing, s.calls), ([], [], ["print"]))

    def test_check_mode_reports_and_writes_nothing(self):
        s = self.setup_for(False)
        self.ensure(s)
        self.assertFalse((self.dir / "home").exists())
        self.assertFalse((self.dir / "agents").exists())
        self.assertEqual(len(s.missing), 3)
        self.assertEqual(s.calls, ["print"])

    def test_a_stale_script_is_replaced(self):
        (self.dir / "home" / "scripts").mkdir(parents=True)
        (self.dir / "home" / "scripts" / "hermes_after_update.py").write_text("old\n")
        s = self.setup_for(True, loaded=True)
        self.ensure(s)
        self.assertIn("after-update script installed", s.changed)

    def test_a_load_failure_is_reported(self):
        s = self.setup_for(True)
        s.launchctl = lambda *a: 1
        self.ensure(s)
        self.assertEqual(s.missing, ["after-update launchd agent failed to load"])

    def test_off_macos_nothing_is_done(self):
        s = self.setup_for(True)
        with mock.patch.object(apply_setup.sys, "platform", "linux"):
            s.ensure_after_update()
        self.assertEqual((s.changed, s.missing, s.calls), ([], [], []))

    def test_the_template_is_valid_and_has_no_consumer_value(self):
        text = PLIST.read_text(encoding="utf8")
        text.encode("ascii")
        self.assertIn("<key>RunAtLoad</key><true/>", text)
        self.assertIn("/usr/bin/python3", text)

    def test_run_all_installs_it_only_when_asked(self):
        registry = self.dir / "tools.json"
        registry.write_text('{"tools": [], "settings": []}', encoding="utf8")
        for flag, expected in ((False, 0), (True, 1)):
            s = apply_setup.Setup(
                self.dir / "h", apply=False, binaries=False, update_watch=False, after_update=flag
            )
            calls = []
            s.ensure_after_update = lambda calls=calls: calls.append(1)
            with mock.patch.object(apply_setup, "REGISTRY", registry):
                s.run_all()
            self.assertEqual(len(calls), expected)


class ApiCheckStep(AfterUpdate):
    """The opt in agent call check: it runs without a step, once per commit, and reports what is gone."""

    def on(self, **env):
        (self.home / "scripts" / "after-update.json").write_text('{"api_check": true}', "utf8")
        self.put("api.py", CHECKER)
        mod = self.module(**env)
        mod.API_CHECK = self.dir / "api.py"
        return mod

    def runs(self):
        try:
            return len((self.dir / "api-calls").read_text(encoding="utf8").split())
        except FileNotFoundError:
            return 0

    def test_off_by_default(self):
        self.assertIsNone(self.module().tick())
        self.assertFalse((self.home / "state").exists())

    def test_once_per_commit(self):
        mod = self.on()
        self.assertEqual(mod.tick()["state"], "ok")
        self.assertIsNone(mod.tick())
        self.assertEqual(self.runs(), 1)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "update")
        self.assertEqual(mod.tick()["state"], "ok")
        self.assertEqual(self.runs(), 2)

    def test_a_missing_call_needs_attention_and_clears_when_fixed(self):
        self.put("gone", "1")
        mod = self.on()
        record = mod.tick()
        self.assertEqual(record["state"], "attention")
        self.assertIn("MISSING: store.sessions.gone", record["detail"])
        self.assertIsNone(mod.tick())  # said once, not every minute
        (self.dir / "gone").unlink()
        mod.API_RECHECK_S = 0.0
        self.assertEqual(mod.tick()["state"], "ok")

    def test_runs_after_an_update_the_step_already_survived(self):
        self.on()
        mod = self.with_commands()
        mod.API_CHECK = self.dir / "api.py"
        mod.tick()
        before = self.runs()
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "update")
        self.put("gone", "1")
        self.assertEqual(mod.tick()["state"], "attention")
        self.assertEqual(self.runs(), before + 1)
        self.assertEqual(self.applied(), [])


if __name__ == "__main__":
    unittest.main()
