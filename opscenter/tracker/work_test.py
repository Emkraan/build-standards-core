"""The work tracker adapter: driver call errors, the active sprint and the sprint and backlog views, the guarded writes
and the changes page, against a fake driver command and state file. No real tracker is called."""

import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="work-test-"))
STATE = TMP / "fake-state.json"

FAKE = r"""
import json, os, sys
st_path = os.environ["FAKE_TRACKER"]
st = json.load(open(st_path))
tool, args = sys.argv[1], json.loads(sys.argv[2])
st.setdefault("calls", []).append([tool, args])
def done(obj):
    json.dump(st, open(st_path, "w"))
    print(json.dumps({"result": {"content": [{"text": json.dumps(obj)}]}}))
    sys.exit(0)
if st.get("mode") == "error":
    print(json.dumps({"result": {"isError": True, "content": [{"text": "boom"}]}}))
    sys.exit(0)
if st.get("mode") == "exit":
    sys.stderr.write("driver broke")
    sys.exit(3)
if st.get("mode") == "garbage":
    print("not json")
    sys.exit(0)
if tool == "atlassianUserInfo":
    done({"account_id": "me-1"})
if tool == "searchJiraIssuesUsingJql":
    jql = args["jql"]
    import re as _re
    m = _re.search(r"sprint = (\d+)", jql)
    if m and m.group(1) in st.get("by_sprint", {}):
        done({"issues": st["by_sprint"][m.group(1)]})
    if "closedSprints()" in jql:
        done({"issues": st["search"].get("closed", [])})
    key = "changes" if "Approvers" in jql else ("backlog" if "futureSprints()" in jql and "assignee = currentUser()" in jql and "sprint =" not in jql and "openSprints() AND" not in jql else ("sprint" if "sprint = " in jql else "active"))
    done({"issues": st["search"].get(key, [])})
if tool == "getJiraIssue":
    done({"fields": st["issues"][args["issueIdOrKey"]]})
if tool == "editJiraIssue":
    f = st["issues"][args["issueIdOrKey"]]
    if "summary" in args["fields"]:
        f["summary"] = args["fields"]["summary"]
    if "customfield_10020" in args["fields"] or "summary" not in args["fields"]:
        sp = args["fields"].get("customfield_10020", "x")
        f["customfield_10020"] = [] if sp is None else [{"id": sp, "state": "active", "name": "S1"}]
    done({})
if tool == "createJiraIssue":
    st["created"] = args
    st["issues"]["ABC-100"] = {"summary": args["summary"], "status": {"name": "To Do", "statusCategory": {"key": "new"}}, "assignee": {"accountId": "me-1"}, "customfield_10020": []}
    done({"key": "ABC-100"})
if tool == "getTransitionsForJiraIssue":
    done({"transitions": st["transitions"]})
if tool == "transitionJiraIssue":
    f = st["issues"][args["issueIdOrKey"]]
    f["status"] = st["after_status"]
    done({})
done({"error": "unexpected tool " + tool})
"""
(TMP / "fake.py").write_text(FAKE)
PARAMS_FILE = str(TMP / "tracker-params.json")
os.environ.update(
    OPSCENTER_ROOT=str(TMP),
    OPSCENTER_STATE_DIR=str(TMP / "state"),
    OPSCENTER_TRACKER_PARAMS=str(TMP / "tracker-params.json"),
    FAKE_TRACKER=str(STATE),
)
(TMP / "tracker-params.json").write_text(
    json.dumps(
        {
            "driver_cmd": [sys.executable, str(TMP / "fake.py")],
            "site_id": "site-1",
            "browse_url": "https://tracker.example/browse/",
            "project": "ABC",
            "team_clause": 'cf[1] = "team-1"',
            "change_jql": "project = CHG AND Approvers = currentUser()",
            "change_pending_statuses": ["Awaiting approval"],
            "change_inflight_statuses": ["Implementing"],
            "change_fields": {
                "planned_start": "customfield_5",
                "planned_end": "customfield_6",
                "risk": "customfield_7",
            },
            "portal_url_template": "https://portal.example/{key}",
        }
    )
)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "server" / "modules"))
import params  # noqa: E402
import swr  # noqa: E402
import work  # noqa: E402

importlib.reload(params)
importlib.reload(work)


def issue(key, status="To Do", cat="new", assignee="me-1", sprints=None, pts=None):
    return {
        "key": key,
        "fields": {
            "summary": "Summary " + key,
            "status": {"name": status, "statusCategory": {"key": cat}},
            "issuetype": {"name": "Task"},
            "priority": {"name": "High"},
            "assignee": {"displayName": "Someone", "accountId": assignee},
            "customfield_10020": sprints if sprints is not None else [],
            "customfield_10016": pts,
        },
    }


ACTIVE = {"id": 11, "name": "Sprint 11", "state": "active", "boardId": 3}


class Work(unittest.TestCase):
    def setUp(self):
        # Another test module may have pointed the shared params module at its own file: point it back.
        os.environ["OPSCENTER_TRACKER_PARAMS"] = PARAMS_FILE
        importlib.reload(params)
        for k in list(swr._cache) if hasattr(swr, "_cache") else []:
            swr._cache.pop(k, None)
        work._ME.clear()
        self.state = {
            "search": {
                "active": [issue("ABC-1", sprints=[ACTIVE])],
                "sprint": [
                    issue("ABC-1", sprints=[ACTIVE], pts=3),
                    issue("ABC-2", assignee="other", sprints=[ACTIVE]),
                ],
                "backlog": [issue("ABC-9")],
                "changes": [],
            },
            "issues": {
                "ABC-9": issue("ABC-9")["fields"],
                "ABC-1": issue("ABC-1", sprints=[ACTIVE])["fields"],
                "ABC-2": issue("ABC-2", assignee="other")["fields"],
                "ABC-3": issue("ABC-3", "Closed", "done", sprints=[ACTIVE])["fields"],
            },
            "transitions": [
                {
                    "id": "11",
                    "name": "Start",
                    "to": {"name": "In Progress", "statusCategory": {"key": "indeterminate"}},
                },
                {
                    "id": "21",
                    "name": "Close",
                    "to": {"name": "Done", "statusCategory": {"key": "done"}},
                },
            ],
            "after_status": {"name": "In Progress", "statusCategory": {"key": "indeterminate"}},
        }
        self.save()

    def save(self):
        STATE.write_text(json.dumps(self.state))

    def calls(self):
        return json.loads(STATE.read_text()).get("calls", [])

    def test_the_board_address_comes_from_the_browse_url_and_is_empty_without_one(self):
        self.assertEqual(
            work._board_url(3), "https://tracker.example/secure/RapidBoard.jspa?rapidView=3"
        )
        self.assertEqual(work._board_url(None), "")
        with mock.patch.object(work, "BROWSE", ""):
            self.assertEqual(work._board_url(3), "")

    def test_driver_failures_become_tracker_errors(self):
        for mode, text in (
            ("error", "tool error"),
            ("exit", "driver exit 3"),
            ("garbage", "non-JSON"),
        ):
            self.state["mode"] = mode
            self.save()
            with self.assertRaises(work.TrackerError) as cm:
                work.call("atlassianUserInfo", {})
            self.assertIn(text, str(cm.exception))

    def test_the_sprint_view_scopes_to_the_project_and_team_and_marks_mine(self):
        got = work.sprint(fresh=True)
        self.assertEqual(got["sprint"]["id"], 11)
        rows = {r["key"]: r for r in got["items"]}
        self.assertTrue(rows["ABC-1"]["mine"] and not rows["ABC-2"]["mine"])
        self.assertEqual(
            (rows["ABC-1"]["points"], rows["ABC-1"]["url"]),
            (3, "https://tracker.example/browse/ABC-1"),
        )
        jqls = [a["jql"] for t, a in self.calls() if t == "searchJiraIssuesUsingJql"]
        self.assertTrue(
            jqls[0].startswith('project = ABC AND cf[1] = "team-1" AND sprint in openSprints()')
        )
        self.assertTrue(
            any(
                "sprint = 11" in j and 'cf[1] = "team-1"' in j and "currentUser()" in j
                for j in jqls
            )
        )

    def test_the_backlog_view_and_my_open_item(self):
        b = work.backlog(fresh=True)
        self.assertEqual([i["key"] for i in b["items"]], ["ABC-9"])
        self.assertEqual(work.my_open_item("ABC-9")["view"], "backlog")
        with self.assertRaises(KeyError):
            work.my_open_item("ABC-404")

    def closed_issue(self, key, sprints, cat="done", pts=None):
        return issue(key, "Done" if cat == "done" else "To Do", cat, sprints=sprints, pts=pts)

    def sprint_fixture(self):
        c1 = {
            "id": 5,
            "name": "Sprint 5",
            "state": "closed",
            "startDate": "2026-09-01T00:00:00Z",
            "endDate": "2026-09-15T00:00:00Z",
            "completeDate": "2026-09-15T01:00:00Z",
        }
        c2 = {
            "id": 6,
            "name": "Sprint 6",
            "state": "closed",
            "startDate": "2026-09-16T00:00:00Z",
            "endDate": "2026-09-30T00:00:00Z",
        }
        act = dict(ACTIVE, startDate="2026-10-01T00:00:00Z")
        self.state["search"]["closed"] = [
            self.closed_issue("ABC-20", [c1, c2]),
            self.closed_issue("ABC-21", [c2]),
        ]
        self.state["search"]["active"] = [issue("ABC-1", sprints=[act])]
        self.state["by_sprint"] = {
            "5": [
                self.closed_issue("ABC-20", [c1, c2], "done", 3),
                self.closed_issue("ABC-22", [c1], "done", 2),
            ],
            "6": [
                self.closed_issue("ABC-20", [c1, c2], "done", 3),
                self.closed_issue("ABC-21", [c2], "new", 5),
            ],
            "11": [self.closed_issue("ABC-1", [act], "new", 1)],
        }
        self.save()
        return c1, c2, act

    def test_closed_sprints_are_read_from_the_sprint_field_newest_first_and_cached(self):
        self.sprint_fixture()
        got = work.closed_sprints(fresh=True)
        self.assertEqual([s["id"] for s in got["sprints"]], [6, 5])
        self.assertEqual(got["sprints"][1]["complete"], "2026-09-15T01:00:00Z")
        jql = [a["jql"] for t, a in self.calls() if "closedSprints()" in a.get("jql", "")][0]
        self.assertTrue(
            jql.startswith('project = ABC AND cf[1] = "team-1" AND sprint in closedSprints()')
        )

    def test_the_trend_counts_items_done_points_and_carried_oldest_first_with_the_active_last(self):
        self.sprint_fixture()
        rows = work.sprint_trend(fresh=True)["sprints"]
        self.assertEqual([r["id"] for r in rows], [5, 6, 11])
        by = {r["id"]: r for r in rows}
        # sprint 5: two items, both done, 5 points; ABC-20 sits in sprint 6 which started later, so one was carried
        self.assertEqual(
            (
                by[5]["items"],
                by[5]["done"],
                by[5]["points"],
                by[5]["points_done"],
                by[5]["carried"],
            ),
            (2, 2, 5.0, 5.0, 1),
        )
        self.assertEqual(
            (by[6]["items"], by[6]["done"], by[6]["points_done"], by[6]["carried"]), (2, 1, 3.0, 0)
        )
        self.assertTrue(by[11]["active"] and not by[5]["active"])

    def test_a_closed_sprint_view_only_opens_an_id_from_the_closed_list(self):
        self.sprint_fixture()
        got = work.sprint(fresh=True, sprint_id="6")
        self.assertEqual((got["sprint"]["id"], len(got["items"])), (6, 2))
        for bad, code in (("abc", 400), ("999", 404), ("11", 404)):
            with self.assertRaises(work.TrackerError) as cm:
                work.sprint(fresh=True, sprint_id=bad)
            self.assertEqual(cm.exception.code, code, bad)
        self.assertEqual(work.sprint(fresh=True)["sprint"]["id"], 11)

    def test_a_sprint_provider_replaces_the_read(self):
        prov = TMP / "sprint_provider.py"
        prov.write_text(
            "class P:\n"
            "    def tracker_closed_sprints(self, limit):\n"
            "        return [{'id': 1, 'name': 'One', 'start': '2026-01-01', 'end': '2026-01-14'}]\n"
            "    def tracker_sprint_items(self, sid):\n"
            "        return [{'key': 'X-1', 'status_category': 'done', 'points': 2, 'later_sprint': False}]\n"
        )
        os.environ["OPSCENTER_TRACKER_SPRINT_PROVIDER"] = f"{prov}:P"
        self.addCleanup(os.environ.pop, "OPSCENTER_TRACKER_SPRINT_PROVIDER", None)
        self.sprint_fixture()
        rows = work.sprint_trend(fresh=True)["sprints"]
        self.assertEqual([r["id"] for r in rows], [1, 11])
        self.assertEqual((rows[0]["items"], rows[0]["points_done"]), (1, 2.0))
        self.assertFalse(
            [1 for t, a in self.calls() if "closedSprints()" in a.get("jql", "")],
            "no closed sprint search through the driver",
        )

    def test_an_invalid_key_is_refused_before_any_call(self):
        with self.assertRaises(work.TrackerError) as cm:
            work.sprint_move("not a key")
        self.assertEqual(cm.exception.code, 400)

    def test_sprint_move_confirms_on_read_back(self):
        out = work.sprint_move("ABC-9")
        self.assertEqual(out["moved_to"]["id"], 11)
        self.assertIn("editJiraIssue", [t for t, _ in self.calls()])

    def test_remove_and_transition_only_touch_my_own_items_and_never_close(self):
        with self.assertRaises(work.TrackerError) as cm:
            work.sprint_remove("ABC-2")
        self.assertEqual(cm.exception.code, 403)
        with self.assertRaises(work.TrackerError) as cm:
            work.transition("ABC-2", "11")
        self.assertEqual(cm.exception.code, 403)
        self.assertTrue(work.sprint_remove("ABC-1", what_if=True)["what_if"])
        with self.assertRaises(work.TrackerError) as cm:
            work.transition(
                "ABC-1", "21"
            )  # a done category transition runs through the closure process
        self.assertEqual(cm.exception.code, 403)
        out = work.transition("ABC-1", "11")
        self.assertEqual(out["status"], "In Progress")
        with self.assertRaises(work.TrackerError) as cm:
            work.sprint_remove("ABC-3")
        self.assertEqual(cm.exception.code, 409)  # a closed item stays in the record

    def test_changes_pending_the_owner_come_from_the_configured_query_and_fields(self):
        row = issue("CHG-1", "Awaiting approval")
        row["fields"].update(
            reporter={"displayName": "Req"},
            created="2099-01-01T00:00:00Z",
            customfield_5="2099-02-01",
            customfield_6="2099-02-02",
            customfield_7={"value": "High"},
        )
        self.state["search"]["changes"] = [row]
        self.save()
        got = work.approvals(fresh=True)
        r = got["pending"][0]
        self.assertEqual(
            (r["key"], r["requester"], r["risk"], r["planned_start"]),
            ("CHG-1", "Req", "High", "2099-02-01"),
        )
        self.assertEqual(r["portal_url"], "https://portal.example/CHG-1")
        jql = next(a["jql"] for t, a in self.calls() if "Approvers" in a.get("jql", ""))
        self.assertIn('status in ("Awaiting approval")', jql)
        self.assertIn("ORDER BY customfield_5 ASC", jql)

    def test_no_change_query_means_empty_changes(self):
        saved = work.CHANGE_BASE_JQL
        work.CHANGE_BASE_JQL = ""
        try:
            self.assertEqual(work.approvals(fresh=True)["pending"], [])
        finally:
            work.CHANGE_BASE_JQL = saved


class WriteBacklog(Work):
    def test_create_makes_a_labelled_item_for_the_owner_and_reads_it_back(self):
        out = work.create_issue("  Tidy   the runbook ", "bau", "why", "Low")
        self.assertEqual(
            (out["key"], out["summary"], out["label"], out["project"]),
            ("ABC-100", "Tidy the runbook", "BAU", "ABC"),
        )
        sent = json.loads(STATE.read_text())["created"]
        self.assertEqual(sent["projectKey"], "ABC")
        self.assertEqual(sent["issueTypeName"], "Task")
        self.assertEqual(sent["assignee_account_id"], "me-1")
        self.assertEqual(
            sent["additional_fields"], {"labels": ["BAU"], "priority": {"name": "Low"}}
        )

    def test_unplanned_and_planned_labels_and_a_bad_class_or_summary(self):
        self.assertEqual(work.create_issue("x", "unplanned")["label"], "Unplanned")
        self.assertIsNone(work.create_issue("x")["label"])
        for args in (("", "planned"), ("x", "weird")):
            with self.assertRaises(work.TrackerError) as e:
                work.create_issue(*args)
            self.assertEqual(e.exception.code, 400)

    def test_what_if_creates_nothing(self):
        out = work.create_issue("Plan it", "planned", what_if=True)
        self.assertTrue(out["what_if"])
        self.assertNotIn("created", json.loads(STATE.read_text()))

    def test_update_changes_the_summary_of_my_item_and_refuses_someone_elses_or_nothing(self):
        out = work.update_issue("ABC-1", summary=" New  title ")
        self.assertEqual(out["changes"], ["summary"])
        self.assertEqual(json.loads(STATE.read_text())["issues"]["ABC-1"]["summary"], "New title")
        with self.assertRaises(work.TrackerError) as e:
            work.update_issue("ABC-2", summary="mine now")
        self.assertEqual(e.exception.code, 403)
        with self.assertRaises(work.TrackerError):
            work.update_issue("ABC-1")
        with self.assertRaises(work.TrackerError):
            work.update_issue("ABC-1", summary="   ")
        self.assertTrue(work.update_issue("ABC-1", summary="x", what_if=True)["what_if"])


if __name__ == "__main__":
    unittest.main()
