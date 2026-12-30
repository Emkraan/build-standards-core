#!/usr/bin/env python3
"""Tests for eng_backlog.py status reading and eng_curate.py. Synthetic files only, no gh calls."""

from __future__ import annotations

import datetime as dt
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

TD = """# Technical debt

## TD-010: Charting viewer grant drift on dashboards-app

- **Severity**: Medium
- **Description**: The viewer grant in access-policy.tf drifts after every Owner apply.
- **Owner**: Owner
- **Status**: OPEN 2026-10-20

---

## TD-011: Old resolved row (RESOLVED 2026-10-01)

- **Status**: OPEN (2026-09-01)

---

## TD-012: Folded debt row

- **Status**: folded into TD-010 (Charting viewer grant drift) 2026-10-30. Same apply.

---
"""

IMP = """# Improvement backlog

### IMP-200: Action Center collector groups duplicate cards
- **Status**: suggested 2026-10-20
- **Goal**: G3
- **Observed**: ac_collect.py emits two cards for the same PR when the review and the lane both see it.

### IMP-201: Faster plan gate dispatch
- **Status**: DONE 2026-10-24. infra #500 merged.
- **Goal**: G1

### IMP-202: Half built thing
- **Status**: approved 2026-10-10. Part 1 shipped, part 2 still open.

### IMP-203: Superseded idea
- **Status**: Superseded by IMP-200 (same collector change)

### IMP-204: Unknown word status
- **Status**: Investigating 2026-10-29

### IMP-205: In review item
- **Status**: In review, infra #510

### IMP-206: Dated status
- **Status**: 2026-10-12 shipped in infra #490
"""


sys.path.insert(0, str(Path(__file__).resolve().parent))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "td.md").write_text(TD, encoding="utf-8")
        (d / "imp.md").write_text(IMP, encoding="utf-8")
        os.environ.update(
            OPSCENTER_ROOT=str(d),
            ENGBL_TD=str(d / "td.md"),
            ENGBL_IMP=str(d / "imp.md"),
            ENGBL_HANDLED=str(d / "handled.json"),
            ENGBL_CURATION=str(d / "cur.json"),
            ENGBL_PR_ALIASES='{"infra": "acme/infra"}',
            ENGBL_RETIRED_TERMS='{"OldTracker": "OldTracker retired, the new tracker replaced it"}',
            ENGBL_OWNER="Owner",
        )
        import eng_backlog
        import eng_curate

        self.eb = importlib.reload(eng_backlog)
        self.ec = importlib.reload(eng_curate)
        self.dir = d

    def tearDown(self):
        self.tmp.cleanup()

    def row(self, rid):
        rows = [r for r in self.eb.all_rows() if r["id"] == rid]
        self.assertEqual(len(rows), 1, rid)
        return rows[0]


class StatusVocabulary(Base):
    def test_buckets(self):
        want = {
            "TD-010": ("todo", "open"),
            "TD-011": ("done", "open"),  # heading RESOLVED wins over a stale Status line
            "TD-012": ("done", "folded"),
            "IMP-200": ("decide", "suggested"),
            "IMP-201": ("done", "shipped"),
            "IMP-202": ("todo", "approved"),
            "IMP-203": ("done", "withdrawn"),
            "IMP-204": ("decide", "suggested"),
            "IMP-205": ("todo", "in-progress"),
            "IMP-206": ("done", "shipped"),
        }
        for rid, (bucket, _outcome) in want.items():
            self.assertEqual(self.row(rid)["bucket"], bucket, rid)

    def test_canonical_unknown_is_empty(self):
        self.assertEqual(self.eb.canonical("IMP", "Investigating 2026-10-29"), "")
        self.assertEqual(self.eb.canonical("TD", "DONE"), "resolved")
        self.assertEqual(self.eb.canonical("IMP", "Resolved by #444"), "shipped")

    def test_parent_links(self):
        parent = self.row("TD-010")
        child = self.row("TD-012")
        self.assertEqual(child["parent"], "TD-010")
        self.assertEqual(child["parent_uid"], parent["uid"])
        self.assertIn(child["uid"], parent["children"])
        self.assertIn(self.row("IMP-203")["uid"], self.row("IMP-200")["children"])


class Configuration(Base):
    def test_pr_aliases_and_urls_read_as_pull_requests(self):
        refs = self.ec._pr_refs(
            "fixed in infra #500 and infra PR #501, see https://github.com/o/r/pull/7 and other #9"
        )
        self.assertEqual(refs, {("acme/infra", 500), ("acme/infra", 501), ("o/r", 7)})

    def test_the_retired_terms_and_the_owner_come_from_configuration(self):
        self.assertEqual(
            self.ec.RETIRED_TERMS, {"OldTracker": "OldTracker retired, the new tracker replaced it"}
        )
        eid = self.ec.new_entry("TD", "A new debt", "text", "", severity="Low")
        self.assertIn("- **Owner**: Owner", (self.dir / "td.md").read_text())
        self.assertTrue(eid.startswith("TD-"))

    def test_with_nothing_configured_nothing_is_assumed(self):
        for k in ("ENGBL_PR_ALIASES", "ENGBL_RETIRED_TERMS", "ENGBL_OWNER", "ENGBL_REF_PATTERNS"):
            os.environ.pop(k, None)
        import eng_curate

        ec = importlib.reload(eng_curate)
        self.assertEqual((ec.RETIRED_TERMS, ec.PR_ALIASES, ec.OWNER), ({}, {}, ""))
        self.assertEqual(ec._pr_refs("infra #500"), set())


class Acts(Base):
    def test_fold_and_undo(self):
        r = self.row("IMP-204")
        self.eb.set_status(r["uid"], "fold", "same work", target="IMP-200")
        r2 = self.row("IMP-204")
        self.assertEqual(r2["bucket"], "done")
        self.assertEqual(r2["parent"], "IMP-200")
        self.eb.set_status(r2["uid"], "undo")
        self.assertEqual(self.row("IMP-204")["status"], "Investigating 2026-10-29")

    def test_fold_into_itself_refused(self):
        r = self.row("IMP-200")
        with self.assertRaises(ValueError):
            self.eb.set_status(r["uid"], "fold", target="IMP-200")

    def test_undo_without_history_refused(self):
        with self.assertRaises(ValueError):
            self.eb.set_status(self.row("IMP-200")["uid"], "undo")


class Curation(Base):
    def test_add_folds_into_clear_match(self):
        out = self.ec.add(
            "IMP", "Collector emits duplicate Action Center cards", "ac_collect.py doubles PR cards"
        )
        self.assertEqual(out["action"], "update")
        self.assertEqual(out["into"], "IMP-200")
        self.assertIn("Update", self.row("IMP-200")["body"])

    def test_add_new_gets_next_free_id(self):
        out = self.ec.add(
            "IMP", "Teach the Builds page to show Preview host previews", "unrelated topic entirely"
        )
        self.assertEqual(out["action"], "new")
        self.assertEqual(out["id"], "IMP-207")
        self.assertEqual(self.row("IMP-207")["bucket"], "decide")
        # reservations never hand out the same id twice, even before the entry is written
        self.assertEqual(self.ec.reserve_id("IMP"), "IMP-208")
        self.assertEqual(self.ec.reserve_id("IMP"), "IMP-209")

    def test_add_into_and_force_new(self):
        out = self.ec.add("TD", "Another drift", "x", into="TD-010")
        self.assertEqual(out["into"], "TD-010")
        out = self.ec.add(
            "IMP", "Collector emits duplicate Action Center cards", "ac_collect.py", force_new=True
        )
        self.assertEqual(out["action"], "new")

    def test_run_closes_status_that_says_done_but_not_partial(self):
        p = self.dir / "imp.md"
        p.write_text(
            p.read_text().replace(
                "- **Status**: Investigating 2026-10-29",
                "- **Status**: approved 2026-10-01. DONE 10/29, infra #520 merged.",
            ),
            encoding="utf-8",
        )
        out = self.ec.run(gh=False)
        ids = [a[1] for a in out["actions"]]
        self.assertIn("IMP-204", ids)
        self.assertNotIn("IMP-202", ids)  # part 2 still open
        self.assertEqual(self.row("IMP-204")["bucket"], "done")
        log = json.loads((self.dir / "cur.json").read_text())["log"]
        self.assertEqual(log[0]["id"], "IMP-204")
        # one click undo puts it back
        self.eb.set_status(self.row("IMP-204")["uid"], "undo")
        self.assertEqual(self.row("IMP-204")["bucket"], "todo")

    def test_run_folds_parked_twins_without_shared_reference(self):
        extra = """
## TD-020: deploy-hooks holds tenant-wide Console app write

- **Description**: The deploy-hooks managed identity holds tenant-wide Console app write for app assignment.
- **Status**: accepted 2026-10-20, revisit if Console adds scoped app permissions

---

## TD-021: automation account identity gains tenant-wide Console configuration write

- **Description**: The automation account managed identity gains tenant-wide Console configuration write for driver approval.
- **Status**: accepted 2026-10-25, revisit if Graph adds a narrower role

---
"""
        p = self.dir / "td.md"
        p.write_text(p.read_text() + extra, encoding="utf-8")
        out = self.ec.run(gh=False)
        folds = [(a[1], a[2]) for a in out["actions"] if a[0] == "fold"]
        self.assertEqual([f[0] for f in folds], ["TD-021"])
        self.assertIn("folded into TD-020", folds[0][1])
        self.assertEqual(self.row("TD-021")["parent"], "TD-020")
        self.assertEqual(
            self.row("TD-020")["bucket"], "parked"
        )  # the parent keeps its accepted status
        # parked never folds into open work
        self.assertNotEqual(self.row("TD-010")["children"], [self.row("TD-021")["uid"]])

    def test_dismissed_fold_is_never_automatic(self):
        extra = """
## TD-020: deploy-hooks holds tenant-wide Console app write

- **Description**: The deploy-hooks managed identity holds tenant-wide Console app write.
- **Status**: accepted 2026-10-20

---

## TD-021: deploy-hooks also holds tenant-wide Console configuration write

- **Description**: The deploy-hooks managed identity holds tenant-wide Console configuration write.
- **Status**: accepted 2026-10-25

---
"""
        p = self.dir / "td.md"
        p.write_text(p.read_text() + extra, encoding="utf-8")
        self.ec.dismiss(self.row("TD-021")["uid"], "fold:TD-020")
        out = self.ec.run(gh=False)
        self.assertNotIn("TD-021", [a[1] for a in out["actions"]])

    def test_a_blank_or_unknown_dismiss_is_refused_and_writes_nothing(self):
        uid = self.row("IMP-200")["uid"]
        for args in (("", "stale:"), (uid, ""), ("no-such-entry", "stale:"), (None, None)):
            with self.assertRaises(KeyError):
                self.ec.dismiss(*args)
        self.assertFalse((self.dir / "cur.json").exists())

    def test_dismissed_hint_stays_dismissed(self):
        r = self.row("IMP-204")
        self.ec.dismiss(r["uid"], "stale:")
        self.assertIn(
            "stale:", json.loads((self.dir / "cur.json").read_text())["dismissed"][r["uid"]]
        )


class PagePayload(Base):
    def test_every_row_carries_its_hints_and_the_week_log_rides_along(self):
        self.ec.run(dry=False, gh=False)
        data = self.ec.items_with_hints()
        self.assertTrue(data["items"])
        self.assertTrue(all(isinstance(r["hints"], list) for r in data["items"]))
        self.assertEqual(set(data["curation"]), {"generated_utc", "auto_week"})
        hinted = {u for u, h in self.ec.load_state()["hints"].items() if h}
        self.assertEqual({r["uid"] for r in data["items"] if r["hints"]}, hinted)
        self.assertEqual(data["counts"], self.eb.items()["counts"])


WS_IMP = """

### IMP-300: Own-PR card clarity
- **Status**: suggested 2026-10-30 (workstream from the backlog cleanup, folds 3 entries)
- **Goal**: G3
- **Why together**: Own-PR cards hide the hold reason, the next step and the blocking PR.

### IMP-301: Own-PR card names the blocking PR in the hold reason
- **Status**: folded into IMP-300 (Own-PR card clarity) 2026-10-30
- **Observed**: The own-PR card held for a stale plan never says which PR holds it, so the hold reason reads blank. Seen in deploy manifest review on project alpha under ticket ABC-1.

### IMP-302: Own-PR card shows the next step button after a hold clears
- **Status**: folded into IMP-300 (Own-PR card clarity) 2026-10-30
- **Observed**: After the hold clears the own-PR card keeps the old hold reason and no next step button.

### IMP-303: Own-PR card keeps waits on a PR that already merged
- **Status**: folded into IMP-300 (Own-PR card clarity) 2026-10-30
- **Observed**: The own-PR card keeps the hold reason waiting on a PR after that PR merged.

### IMP-310: Charting dashboard for Device enrollment failures
- **Status**: suggested 2026-11-01
- **Observed**: A Charting panel for enrollment failures per day from the Device export table.
"""


class Workstreams(Base):
    def setUp(self):
        super().setUp()
        p = self.dir / "imp.md"
        p.write_text(p.read_text() + WS_IMP, encoding="utf-8")

    def test_workstream_children_are_in_its_document(self):
        rows = self.eb.all_rows()
        idx = self.ec.workstream_index(rows, self.ec.open_rows(rows))
        ws = next(r for r in idx.rows if r["id"] == "IMP-300")
        self.assertIn("blocking PR", ws["title"])
        # a member's status line repeats the parent title and must not weight the document
        self.assertNotIn("folded into", ws["body"])

    def test_add_routes_a_sibling_into_the_workstream(self):
        self.ec.UPDATE_MATCH = 0.99  # only the workstream tier can match
        out = self.ec.add(
            "IMP",
            "Own-PR card hold reason is blank when the hold is a stale plan",
            "The own-PR card hold reason shows nothing.",
        )
        self.assertEqual(out["action"], "update")
        self.assertEqual(out["into"], "IMP-300")
        self.assertTrue(out["workstream"])
        self.assertIn("Update", self.row("IMP-300")["body"])

    def test_add_unrelated_finding_is_still_new(self):
        out = self.ec.add(
            "IMP",
            "Preview host preview links on the Builds page",
            "Show the preview URL beside each build row.",
        )
        self.assertEqual(out["action"], "new")

    def test_run_folds_a_sibling_and_leaves_a_stranger(self):
        self.ec.SUGGEST_FOLD = 0.99  # only the workstream tier can fold
        p = self.dir / "imp.md"
        p.write_text(
            p.read_text()
            + """
### IMP-320: Own-PR card hold reason is blank when the hold is a stale plan
- **Status**: suggested 2026-11-05
- **Observed**: The own-PR card hold reason shows nothing for a stale plan, and the card keeps the old hold reason.

### IMP-321: Preview host preview links on the Builds page
- **Status**: suggested 2026-11-05
- **Observed**: Show the preview URL beside each build row.
""",
            encoding="utf-8",
        )
        out = self.ec.run(gh=False)
        folds = {a[1]: a[2] for a in out["actions"] if a[0] == "fold"}
        self.assertIn("IMP-320", folds)
        self.assertIn("folded into IMP-300", folds["IMP-320"])
        self.assertIn("workstream match", folds["IMP-320"])
        self.assertNotIn("IMP-321", folds)
        self.assertEqual(self.row("IMP-320")["parent"], "IMP-300")

    def test_shared_references_alone_never_route_into_a_workstream(self):
        # a filename, a PR and a ticket shared with a workstream pushed an unrelated entry to 0.31
        self.ec.SUGGEST_FOLD = 0.99
        p = self.dir / "imp.md"
        p.write_text(
            p.read_text()
            + """
### IMP-330: Fail a PR that adds an app with an gateway route but no operations
- **Status**: suggested 2026-11-10
- **Observed**: project alpha merged an app whose deploy manifest declares edge.apim without operations, ABC-1 reviewers missed it.
""",
            encoding="utf-8",
        )
        out = self.ec.run(gh=False)
        self.assertNotIn("IMP-330", [a[1] for a in out["actions"]])

    def test_run_never_folds_across_buckets(self):
        self.ec.SUGGEST_FOLD = 0.99
        p = self.dir / "imp.md"
        p.write_text(
            p.read_text()
            + """
### IMP-320: Own-PR card hold reason is blank when the hold is a stale plan
- **Status**: approved 2026-11-05
- **Observed**: The own-PR card hold reason shows nothing for a stale plan, and the card keeps the old hold reason.
""",
            encoding="utf-8",
        )
        out = self.ec.run(gh=False)
        # the workstream tier only folds within a bucket, an approved entry is never routed by it
        self.assertNotIn("IMP-320", [a[1] for a in out["actions"]])

    def test_run_records_counts_in_the_summary(self):
        self.ec.run(gh=False)
        cur = self.ec.summary()
        self.assertIn("decide", cur["counts"])

    def test_group_folds_members_into_an_existing_workstream(self):
        out = self.ec.group("IMP-300", ["IMP-200"])
        self.assertEqual(out, ["IMP-200"])
        self.assertEqual(self.row("IMP-200")["parent"], "IMP-300")
        self.assertIn("IMP-200", self.row("IMP-300")["body"])
        # one click undo still works
        self.eb.set_status(self.row("IMP-200")["uid"], "undo")
        self.assertEqual(self.row("IMP-200")["bucket"], "decide")

    def test_group_refuses_a_folded_or_foreign_member(self):
        with self.assertRaises(ValueError):
            self.ec.group("IMP-300", ["IMP-301"])  # already folded
        with self.assertRaises(ValueError):
            self.ec.group("IMP-300", ["TD-010"])  # other kind

    def test_workstream_writes_the_entry_and_folds_members(self):
        out = self.ec.workstream(
            "IMP",
            "Charting and enrollment views",
            "Two Charting views over the same Device export.",
            ["IMP-310", "IMP-200"],
        )
        ws = self.row(out["id"])
        self.assertEqual(ws["bucket"], "decide")
        self.assertEqual(
            sorted(ws["children"]), sorted([self.row("IMP-310")["uid"], self.row("IMP-200")["uid"]])
        )
        self.assertEqual(self.row("IMP-310")["parent"], out["id"])

    def test_workstream_needs_two_members(self):
        with self.assertRaises(ValueError):
            self.ec.workstream("IMP", "Solo", "one", ["IMP-310"])


class GroupingPending(Base):
    """The grouping session is woken by new open single entries and shown match hints ."""

    def setUp(self):
        super().setUp()
        p = self.dir / "imp.md"
        p.write_text(p.read_text() + WS_IMP, encoding="utf-8")

    def add_singles(self, n, start=0):
        p = self.dir / "imp.md"
        extra = "".join(
            f"\n### IMP-4{i:02d}: Synthetic distinct topic number {i} alpha{i} beta{i}\n"
            "- **Status**: suggested 2026-11-18\n"
            f"- **Observed**: Synthetic body about gamma{i} delta{i}.\n"
            for i in range(start, start + n)
        )
        p.write_text(p.read_text() + extra, encoding="utf-8")

    def test_held_statuses_and_workstreams_are_not_eligible(self):
        out = self.ec.grouping_pending()
        ids = {x["id"] for x in out["entries"]}
        self.assertNotIn("IMP-300", ids)  # a workstream
        self.assertNotIn("IMP-202", ids)  # approved
        self.assertIn("IMP-310", ids)

    def test_new_entries_wake_it_and_mark_quiets_it(self):
        first = self.ec.grouping_pending()
        self.assertTrue(first["wake"])  # never run before, everything is new
        self.ec.grouping_mark()
        quiet = self.ec.grouping_pending()
        self.assertEqual(quiet["new"], 0)
        self.assertFalse(quiet["wake"])

    def test_two_new_entries_wait_but_three_wake(self):
        self.ec.grouping_mark()
        self.add_singles(2)
        self.assertFalse(self.ec.grouping_pending()["wake"])
        self.add_singles(3, start=10)
        out = self.ec.grouping_pending()

        self.assertEqual(out["new"], 5)
        self.assertTrue(out["wake"])

    def test_a_lone_entry_wakes_after_the_wait(self):
        self.ec.grouping_mark()
        self.add_singles(1)
        self.assertFalse(self.ec.grouping_pending()["wake"])
        old = (self.ec._now() - dt.timedelta(hours=self.ec.GROUP_WAKE_HOURS + 1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        state = self.ec.load_state()
        state["grouping"]["at"] = old
        self.ec.save_state(state)
        self.assertTrue(self.ec.grouping_pending()["wake"])

    def test_hints_name_the_workstream(self):
        out = self.ec.grouping_pending()
        row = next(x for x in out["entries"] if x["id"] == "IMP-310")
        self.assertIn("workstream_hints", row)
        self.assertIn("IMP-300", {w["id"] for w in out["workstreams"]})

    def test_duplicate_shortlist_pairs_a_new_entry_with_its_twin(self):
        p = self.dir / "imp.md"
        p.write_text(
            p.read_text()
            + """
### IMP-330: Own-PR card hold reason is blank when the hold is a stale plan again
- **Status**: suggested 2026-11-18
- **Observed**: The own-PR card hold reason shows nothing when the hold is a stale plan, so the card keeps the old hold reason.
""",
            encoding="utf-8",
        )
        self.ec.grouping_mark()
        p.write_text(
            p.read_text()
            + """
### IMP-331: Own-PR card hold reason shows nothing for a stale plan hold
- **Status**: suggested 2026-11-18
- **Observed**: The own-PR card hold reason is blank for a stale plan hold and the card keeps the old hold reason.
""",
            encoding="utf-8",
        )
        pairs = self.ec.grouping_pending()["duplicate_candidates"]
        self.assertTrue(any({x["a"], x["b"]} == {"IMP-330", "IMP-331"} for x in pairs))

    def test_no_pairs_when_nothing_is_new(self):
        self.ec.grouping_mark()
        self.assertEqual(self.ec.grouping_pending()["duplicate_candidates"], [])

    def test_oversized_workstream_wakes_once_then_waits_for_growth(self):
        self.ec.WS_MAX_MEMBERS = 1  # IMP-300 holds more than one member
        self.ec.grouping_mark()  # marking records the size, nothing has grown
        quiet = self.ec.grouping_pending()
        self.assertTrue(any(x["id"] == "IMP-300" for x in quiet["oversized"]))
        self.assertFalse(quiet["wake"])
        state = self.ec.load_state()
        uid = next(r["uid"] for r in self.eb.all_rows() if r["id"] == "IMP-300")
        state["grouping"]["sizes"][uid] = 0  # as if it had been smaller at the last pass
        self.ec.save_state(state)
        self.assertTrue(self.ec.grouping_pending()["wake"])


class CloseCommand(Base):
    """eng_curate.py close: the Status line of one entry, the evidence rules, the idempotence and the reminders."""

    NOON = dt.datetime(2026, 12, 17, 17, 0, tzinfo=dt.timezone.utc)
    WS = """
## TD-050: Synthetic workstream (NEW 2026-10-30)

- **Severity**: Medium
- **Members** (each keeps its own text, status reads folded into this entry):
  - TD-051: Synthetic member one (was open)
  - TD-052: Synthetic member two (was open)
  - TD-053: Synthetic member three (was open)
- **Owner**: Pat Example
- **Status**: OPEN 2026-10-30 (workstream)

---

## TD-051: Synthetic member one

- **Severity**: Low
- **Owner**: Pat Example
- **Status**: folded into TD-050 (Synthetic workstream) 2026-10-30 (grouped by curation, same theme). Earlier: OPEN 2026-10-01

---

## TD-052: Synthetic member two

- **Owner**: Pat Example
- **Status**: shipped 2026-12-01 in PR 1. Stays open until a build runs. Earlier: folded into TD-050 (Synthetic workstream) 2026-10-30. Earlier: OPEN 2026-10-02

---

## TD-053: Synthetic member three

- **Status**: OPEN 2026-10-05 (listed in the Members of TD-050 only, its status never said folded)

---
"""

    def setUp(self):
        super().setUp()
        self.ec._now = lambda: self.NOON
        self.eb._now = lambda: self.NOON
        p = self.dir / "td.md"
        p.write_text(p.read_text(encoding="utf-8").rstrip("\n") + "\n" + self.WS, encoding="utf-8")

    def text(self, name="td.md"):
        return (self.dir / name).read_text(encoding="utf-8")

    def test_status_line_is_word_date_evidence_earlier(self):
        out = self.ec.close("TD-010", "infra PR 9 merged and live.", "fixed")
        self.assertEqual(out["result"], "closed")
        self.assertEqual(
            self.row("TD-010")["status"],
            "fixed 2026-12-17 infra PR 9 merged and live. Earlier: OPEN 2026-10-20",
        )
        self.assertEqual(self.row("TD-010")["bucket"], "done")

    def test_default_word_is_closed_and_every_word_is_read_as_done_or_parked(self):
        for rid, word, bucket in (
            ("TD-010", "closed", "done"),
            ("IMP-200", "shipped", "done"),
            ("IMP-204", "fixed", "done"),
        ):
            self.ec.close(rid, "Checked.", word)
            self.assertTrue(
                self.row(rid)["status"].startswith(f"{word} 2026-12-17 Checked. Earlier: "), rid
            )
            self.assertEqual(self.row(rid)["bucket"], bucket, rid)
        self.ec.close("TD-011", "A residual that needs an owner.", "accepted")
        self.assertEqual(self.row("TD-011")["bucket"], "done")  # the heading says RESOLVED
        with self.assertRaises(ValueError):
            self.ec.close("IMP-200", "x", "accepted")
        with self.assertRaises(ValueError):
            self.ec.close("TD-010", "x", "wontfix")

    def test_date_is_the_cores_day_stamp(self):
        late = dt.datetime(2026, 12, 18, 2, 30, tzinfo=dt.timezone.utc)
        self.ec._now = lambda: late
        self.ec.close("TD-010", "Checked.")
        self.assertIn("closed 2026-12-18 ", self.row("TD-010")["status"])

    def test_refuses_semicolon_dashes_and_non_ascii_naming_the_character(self):
        cases = (
            ("a; b", "semicolon"),
            ("a \u2014 b", "em dash"),
            ("a \u2013 b", "en dash"),
            ("caf\u00e9", "non-ASCII"),
            ("it\u2019s", "non-ASCII"),
        )
        before = self.text()
        for ev, name in cases:
            with self.assertRaises(ValueError) as cm:
                self.ec.close("TD-010", ev)
            self.assertIn(name, str(cm.exception))
        with self.assertRaises(ValueError):
            self.ec.close("TD-010", "   ")
        with self.assertRaises(ValueError):
            self.ec.close(
                "TD-010", "fine. Earlier: something"
            )  # undo reads the old status after this marker
        self.assertEqual(self.text(), before)

    def test_cli_exit_codes_and_character_in_the_message(self):
        import contextlib
        import io

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self.ec.main(["close", "TD-010", "--evidence", "a; b"]), 2)
            self.assertIn("semicolon", err.getvalue())
            self.assertEqual(self.ec.main(["close", "TD-998", "--evidence", "x"]), 2)
            self.assertIn("TD-998", err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(
                self.ec.main(["close", "TD-010", "--evidence", "Done.", "--status", "fixed"]), 0
            )
        self.assertIn(
            "- **Status**: fixed 2026-12-17 Done. Earlier: OPEN 2026-10-20", out.getvalue()
        )

    def test_unknown_id_is_refused_and_nothing_is_written(self):
        before = (self.text(), self.text("imp.md"))
        for key in ("TD-998", "IMP-998", "nonsense"):
            with self.assertRaises(ValueError) as cm:
                self.ec.close(key, "Checked.")
            self.assertIn("no TD or IMP entry", str(cm.exception))
        self.assertEqual((self.text(), self.text("imp.md")), before)

    def test_second_close_with_the_same_word_and_date_changes_nothing(self):
        self.ec.close("TD-010", "First.", "fixed")
        after = self.text()
        again = self.ec.close("TD-010", "Different evidence.", "fixed")
        self.assertEqual(again["result"], "already recorded")
        self.assertEqual(self.text(), after)
        self.assertNotIn("Different evidence", self.text())
        self.assertEqual(self.ec.close_lines(again)[0][:17], "already recorded:")
        # another word on the same day is a real change and keeps the old line after Earlier:
        self.assertEqual(self.ec.close("TD-010", "Second.", "closed")["result"], "closed")
        self.assertTrue(
            self.row("TD-010")["status"].startswith(
                "closed 2026-12-17 Second. Earlier: fixed 2026-12-17 First."
            )
        )

    def test_dry_run_prints_the_line_and_writes_nothing(self):
        before = (self.text(), self.text("imp.md"))
        out = self.ec.close("TD-010", "Checked.", dry=True)
        self.assertEqual(out["result"], "dry run")
        self.assertEqual((self.text(), self.text("imp.md")), before)
        lines = self.ec.close_lines(out)
        self.assertEqual(
            lines[1], "- **Status**: closed 2026-12-17 Checked. Earlier: OPEN 2026-10-20"
        )

    def test_only_the_named_entry_changes(self):
        before = self.text().splitlines()
        self.ec.close("TD-010", "Checked.")
        after = self.text().splitlines()
        self.assertEqual(len(before), len(after))
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(len(changed), 1)
        self.assertTrue(after[changed[0]].startswith("- **Status**: closed 2026-12-17 Checked."))
        self.assertTrue(self.text().endswith("---\n"))
        self.assertEqual(self.text().count("\n---\n"), before.count("---"))

    def test_improvement_entries_and_the_trailing_newline(self):
        before = self.text("imp.md")
        self.ec.close("IMP-205", "infra #510 merged.", "shipped")
        after = self.text("imp.md")
        self.assertEqual(after.endswith("\n"), before.endswith("\n"))
        self.assertIn(
            "- **Status**: shipped 2026-12-17 infra #510 merged. Earlier: In review, infra #510",
            after,
        )
        self.assertEqual(self.row("IMP-204")["status"], "Investigating 2026-10-29")

    def test_entry_without_a_status_line_gets_one_before_the_separator(self):
        p = self.dir / "td.md"
        p.write_text(
            p.read_text(encoding="utf-8")
            + "\n## TD-060: No status here\n\n- **Severity**: Low\n\n---\n",
            encoding="utf-8",
        )
        self.ec.close("TD-060", "Checked.")
        lines = self.text().splitlines()
        self.assertEqual(lines[-1], "---")
        self.assertEqual(lines[-3], "- **Status**: closed 2026-12-17 Checked.")
        self.assertEqual(self.row("TD-060")["status"], "closed 2026-12-17 Checked.")

    def test_workstream_member_prints_a_reminder_naming_the_workstream(self):
        for rid in (
            "TD-051",
            "TD-052",
            "TD-053",
        ):  # folded, shipped with the fold in Earlier, listed only in the Members
            out = self.ec.close(rid, "Checked.")
            self.assertEqual([w["id"] for w in out["workstreams"]], ["TD-050"], rid)
            reminder = [x for x in self.ec.close_lines(out) if x.startswith("reminder:")]
            self.assertEqual(len(reminder), 1)
            self.assertIn("TD-050", reminder[0])
        plain = self.ec.close("TD-010", "Checked.")
        self.assertEqual(plain["workstreams"], [])
        self.assertFalse([x for x in self.ec.close_lines(plain) if x.startswith("reminder:")])
        # a repeat still names the workstream
        self.assertEqual(
            [w["id"] for w in self.ec.close("TD-051", "Checked.")["workstreams"]], ["TD-050"]
        )

    def test_closing_clears_a_page_decision_recorded_for_the_entry(self):
        uid = self.row("TD-010")["uid"]
        handled = self.dir / "handled.json"
        handled.write_text(
            json.dumps({"handled": {uid: {"act": "snooze"}, "other": {"act": "snooze"}}})
        )
        self.ec.close("TD-010", "Checked.")
        self.assertEqual(json.loads(handled.read_text())["handled"], {"other": {"act": "snooze"}})
        # a dry run leaves it alone
        handled.write_text(json.dumps({"handled": {self.row("IMP-200")["uid"]: {"act": "snooze"}}}))
        self.ec.close("IMP-200", "Checked.", dry=True)
        self.assertEqual(len(json.loads(handled.read_text())["handled"]), 1)


if __name__ == "__main__":
    unittest.main()


class AutoWeek(Base):
    def test_the_week_count_is_the_job_own_log_of_the_last_seven_days(self):
        now = self.ec._now()
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        log = [
            {"at": (now - dt.timedelta(days=d)).strftime(fmt), "what": "close"}
            for d in (0, 1, 6, 8, 30)
        ]
        (self.dir / "cur.json").write_text(json.dumps({"log": log}), encoding="utf-8")
        out = self.ec.summary()
        self.assertEqual(out["auto_week_count"], 3)
        self.assertEqual(len(out["auto_week"]), 3)

    def test_no_log_is_a_zero_not_a_failure(self):
        self.assertEqual(self.ec.summary()["auto_week_count"], 0)


if __name__ == "__main__":
    unittest.main()
