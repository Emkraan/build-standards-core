import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gatehelp  # noqa: E402
import gatelib  # noqa: E402
import sprint_close_gate as g  # noqa: E402


class SprintCloseGate(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        d = Path(self._d.name)
        self._old = (gatelib.STATE_DIR, g.SCANNER, g.PAYLOAD, g.STATE, g.DECISIONS, g.RETRY_S)
        g.RETRY_S = 0
        gatelib.STATE_DIR = str(d / "gate")
        g.SCANNER = str(d / "scan.py")
        g.PAYLOAD = str(d / "payload.json")
        g.STATE = str(d / "state.json")
        g.DECISIONS = str(d / "needs-me.json")

    def tearDown(self):
        gatelib.STATE_DIR, g.SCANNER, g.PAYLOAD, g.STATE, g.DECISIONS, g.RETRY_S = self._old
        self._d.cleanup()

    def scanner(self, payload, rc=0, raw=None):
        text = raw if raw is not None else json.dumps(payload)
        Path(g.SCANNER).write_text(f"import sys\nsys.stdout.write({text!r})\nsys.exit({rc})\n")

    def ticket(self, key, **kw):
        t = {
            "key": key,
            "status": "In Progress",
            "summary": "s",
            "commits": [],
            "prs": [],
            "open_prs": [],
            "decision_lines": [],
        }
        t.update(kw)
        return t

    def test_no_change_and_no_decision_is_silent(self):
        self.scanner({"tickets": [self.ticket("T-1")], "fingerprint_changed": []})
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_new_evidence_wakes_with_the_payload_file_and_the_commit_step(self):
        self.scanner(
            {
                "sprint": "S9",
                "tickets": [self.ticket("T-1", commits=[1, 2])],
                "fingerprint_changed": ["T-1"],
            }
        )
        out, code = gatehelp.run_gate(g.main)
        self.assertEqual(code, 0)
        self.assertIn("sprint S9, 1 ticket(s) with new evidence: T-1", out)
        self.assertIn("--commit", out)
        self.assertIn("commits 2", out)
        self.assertEqual(json.loads(Path(g.PAYLOAD).read_text())["needs_me_decisions"], [])

    def test_a_skipped_ticket_never_wakes(self):
        self.scanner(
            {"tickets": [self.ticket("T-1", skip_reason="closed")], "fingerprint_changed": ["T-1"]}
        )
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_possible_evidence_under_other_keys_is_listed(self):
        t = self.ticket("T-1", candidate_evidence=[{"key": "T-9", "commits": 3}])
        self.scanner({"tickets": [t], "fingerprint_changed": ["T-1"]})
        self.assertIn("POSSIBLE EVIDENCE under other keys", gatehelp.run_gate(g.main)[0])
        self.assertIn("T-9 (3 commits)", gatehelp.run_gate(g.main)[0])

    def decide(self, key="T-1", question="q", at="2026-10-28T10:00:00Z", **kw):
        Path(g.DECISIONS).write_text(
            json.dumps({key: dict({"question": question, "at": at, "decision": "close"}, **kw)})
        )
        Path(g.STATE).write_text(json.dumps({"tickets": {key: {"needs_me": {"question": "q"}}}}))

    def test_an_unapplied_owner_decision_wakes_even_with_no_new_evidence(self):
        self.scanner({"tickets": [self.ticket("T-1")], "fingerprint_changed": []})
        self.decide(note="done")
        out, _ = gatehelp.run_gate(g.main)
        self.assertIn("OWNER DECISION T-1: close", out)
        self.assertIn("owner note: done", out)

    def test_an_applied_or_stale_question_decision_is_not_pending(self):
        self.scanner({"tickets": [self.ticket("T-1")], "fingerprint_changed": []})
        self.decide(question="an older question")
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))
        self.decide()
        Path(g.STATE).write_text(
            json.dumps(
                {
                    "tickets": {
                        "T-1": {
                            "needs_me": {"question": "q"},
                            "decision_applied": {"at": "2026-10-28T10:00:00Z"},
                        }
                    }
                }
            )
        )
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_a_decision_for_a_closed_ticket_is_ignored(self):
        self.scanner(
            {"tickets": [self.ticket("T-1", skip_reason="closed")], "fingerprint_changed": []}
        )
        self.decide()
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_scanner_failures_back_off_and_the_second_one_wakes(self):
        self.scanner({}, rc=3)
        first = gatehelp.run_gate(g.main)[0]
        second = gatehelp.run_gate(g.main)[0]
        self.assertTrue(gatehelp.is_silent(first))
        self.assertIn("scanner is failing", second)

    def test_non_json_and_tracker_errors_are_failures_not_wakes_on_the_first_tick(self):
        self.scanner(None, raw="not json")
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))
        self.assertIn("not JSON", gatehelp.run_gate(g.main)[0])
        self.scanner({"error": "tracker 502"})
        gatelib.save_health("sprint-close", {"failures": 0, "last_alert_epoch": 0})
        gatehelp.run_gate(g.main)
        self.assertIn("tracker 502", gatehelp.run_gate(g.main)[0])

    def test_a_backlog_ticket_with_new_work_wakes_with_the_sprint_id(self):
        self.scanner(
            {
                "sprint_id": 77,
                "tickets": [],
                "fingerprint_changed": [],
                "backlog": [self.ticket("B-1", commits=[1], prs=[1], open_prs=[])],
                "backlog_changed": ["B-1", "B-9"],
            }
        )
        out = gatehelp.run_gate(g.main)[0]
        self.assertIn("BACKLOG tickets in no sprint", out)
        self.assertIn("Active sprint id 77", out)
        self.assertIn("- B-1 [In Progress] s | commits 1 | PRs 1 (open 0)", out)
        self.assertNotIn("B-9", out)

    def test_a_stranded_ticket_lists_its_merged_prs_and_a_skipped_one_never_wakes(self):
        row = self.ticket(
            "R-1", merged_prs=[{"repo": "org/app", "number": 5}, {"repo": "org/lib", "number": 6}]
        )
        skip = self.ticket("R-2", merged_prs=[], skip_reason="held")
        self.scanner({"tickets": [], "rollover": [row, skip], "rollover_changed": ["R-1", "R-2"]})
        out = gatehelp.run_gate(g.main)[0]
        self.assertIn("- R-1 [In Progress] s | merged PRs app#5, lib#6", out)
        self.assertNotIn("R-2", out)
        self.scanner({"tickets": [], "rollover": [skip], "rollover_changed": ["R-2"]})
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_a_parked_ticket_wakes_once_it_is_newly_due(self):
        due = self.ticket("V-1", after="2026-12-01", check="the deploy log")
        self.scanner({"tickets": [], "verify_due": [due], "verify_due_new": ["V-1"]})
        out = gatehelp.run_gate(g.main)[0]
        self.assertIn("VERIFY DUE tickets", out)
        self.assertIn("- V-1 [In Progress] s | due 2026-12-01 | read: the deploy log", out)
        self.scanner({"tickets": [], "verify_due": [due], "verify_due_new": []})
        self.assertTrue(gatehelp.is_silent(gatehelp.run_gate(g.main)[0]))

    def test_a_failing_extra_pass_alerts_on_the_second_failure_and_never_reads_as_quiet(self):
        self.scanner({"tickets": [], "backlog_error": "backlog read failed"})
        first = gatehelp.run_gate(g.main)[0]
        second = gatehelp.run_gate(g.main)[0]
        self.assertTrue(gatehelp.is_silent(first))
        self.assertIn("backlog read failed", second)

    def test_a_scan_that_fails_once_is_retried_before_it_counts(self):
        calls = []
        good = {"tickets": [self.ticket("T-1")], "fingerprint_changed": ["T-1"], "sprint": "S1"}
        real = g.scan_once

        def flaky():
            calls.append(1)
            return (
                (None, "[SPRINT-CLOSE GATE ALERT] x", "blip")
                if len(calls) == 1
                else (good, None, None)
            )

        g.scan_once = flaky
        try:
            out = gatehelp.run_gate(g.main)[0]
        finally:
            g.scan_once = real
        self.assertEqual(len(calls), 2)
        self.assertIn("1 ticket(s) with new evidence: T-1", out)

    def on(self, day):
        real = g._today
        g._today = lambda: datetime.date.fromisoformat(day)
        self.addCleanup(setattr, g, "_today", real)

    def wakes(self):
        out = gatehelp.run_gate(g.main)[0]
        return "" if gatehelp.is_silent(out) else out

    def state(self, **tickets):
        Path(g.STATE).write_text(json.dumps({"tickets": tickets}))

    def held(self, status="Open", **kw):
        blocker = {"key": "T-9", "status": status, "summary": "the network change"}
        t = self.ticket("T-1", open_blockers=[blocker], last_disposition="held 2026-12-01", **kw)
        self.scanner({"tickets": [t], "fingerprint_changed": []})

    def test_a_plain_hold_on_an_open_blocker_wakes_once_per_blocker_status(self):
        self.held()
        self.assertIn("- BLOCKED T-1 [In Progress] s | blocked by T-9 [Open]", self.wakes())
        self.assertEqual(self.wakes(), "")
        self.held(status="In Review")
        self.assertIn("T-9 [In Review]", self.wakes())

    def test_a_blocked_ticket_with_an_ask_or_a_skip_reason_stays_asleep(self):
        self.on("2026-12-01")
        self.held()
        self.state(**{"T-1": {"needs_me": {"question": "q", "since": "2026-12-01"}}})
        self.assertEqual(self.wakes(), "")
        self.state()
        self.held(skip_reason="closed")
        self.assertEqual(self.wakes(), "")

    def ask(self, since="2026-12-01", **kw):
        self.state(**{"T-1": dict({"needs_me": {"question": "q", "since": since}}, **kw)})
        self.scanner({"tickets": [self.ticket("T-1")], "fingerprint_changed": []})

    def test_an_unanswered_ask_wakes_every_three_days(self):
        self.ask()
        for day, text in (
            ("2026-12-03", ""),
            ("2026-12-04", "waiting 3 days"),
            ("2026-12-06", ""),
            ("2026-12-07", "waiting 6 days"),
        ):
            self.on(day)
            out = self.wakes()
            self.assertEqual(bool(out), bool(text), day)
            self.assertIn(text, out)

    def test_the_age_falls_back_to_the_disposition_and_an_unreadable_one_is_quiet(self):
        self.on("2026-12-10")
        self.ask(since="", disposition="held 2026-12-01 waiting on an answer")
        self.assertIn("waiting 9 days", self.wakes())
        self.ask(since="soon")
        self.assertEqual(self.wakes(), "")

    def test_an_answered_ask_is_left_to_the_decision(self):
        self.on("2026-12-10")
        self.ask(decision_applied={"at": "2026-12-09"})
        Path(g.DECISIONS).write_text(
            json.dumps({"T-1": {"question": "q", "at": "2026-12-09", "decision": "close"}})
        )
        self.assertEqual(self.wakes(), "")

    def test_an_ask_whose_ticket_left_the_scan_is_listed_once(self):
        self.on("2026-12-02")
        self.ask()
        self.scanner({"tickets": [], "fingerprint_changed": []})
        self.assertIn("- ORPHAN ASK T-1 | since 2026-12-01 | q", self.wakes())
        self.assertEqual(self.wakes(), "")

    def test_an_unreadable_seen_file_costs_one_wake_not_a_crash(self):
        self.on("2026-12-10")
        self.ask()
        Path(gatelib.STATE_DIR).mkdir(parents=True, exist_ok=True)
        Path(g._seen_file("stale-ask")).write_text("not json")
        self.assertIn("STALE ASK T-1", self.wakes())
        self.assertEqual(self.wakes(), "")


if __name__ == "__main__":
    unittest.main()
