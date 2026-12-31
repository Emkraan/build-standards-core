"""Tests for chat_approvals.py and chat_approval_cards.py: the merged waiting list, the optional app cards, applying one answer, the routes, and
the rule that a consumer that did not turn this on sees nothing change.

Run: python3 -m unittest chat_approvals_test
Why: the list must never read as empty when it could not be read, an answer must name one request and be applied once, a command can only be
     approved once or denied, and a consumer with no app (no provider) must get command approvals and questions with no error. The Hermes side
     has its own tests (tests/test_chat_approvals_plugin.py). Here a thread plays the plugin: it claims the answer file and writes the result.
"""

from __future__ import annotations

import http.client
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import app  # noqa: E402
import chat_approvals as ca  # noqa: E402
import now_feed as nf  # noqa: E402
import registry as reg  # noqa: E402
import swr  # noqa: E402

NOW = 1_800_000_000.0
CMD_DIGEST = "a" * 24


def pending_doc(pid, items, now=NOW, process="serve", sources=None, updated=None):
    return {
        "schema": 1,
        "pid": pid,
        "process": process,
        "home": "x",
        "sources": sources or {"approval.gate": "ok"},
        "items": items,
        "updated": now if updated is None else updated,
    }


def command(rid="rq1", session="20261230_000000_abc123", digest=CMD_DIGEST, created=NOW - 30):
    return {
        "id": f"gate:{rid}",
        "kind": "command",
        "source": "approval.gate",
        "session_id": session,
        "command": "rm -rf /tmp/x",
        "description": "delete",
        "choices": ["once", "deny"],
        "answerable": True,
        "reason": "",
        "digest": digest,
        "created": created,
    }


def question(rid="cl1", digest="b" * 24):
    return {
        "id": f"clarify:{rid}",
        "kind": "question",
        "source": "approval.clarify_gateway",
        "session_id": "",
        "questions": [
            {
                "qid": "q0",
                "question": "Which one?",
                "choices": ["red", "blue"],
                "multi_select": False,
            }
        ],
        "answerable": True,
        "reason": "",
        "digest": digest,
        "created": NOW - 10,
    }


def secret_item(digest="c" * 24):
    return {
        "id": "srq:srq-1",
        "kind": "secret",
        "source": "srq",
        "session_id": "",
        "answerable": False,
        "reason": "needs a password, secret or code typed in the chat, never answered here",
        "digest": digest,
        "created": NOW - 5,
    }


REVIEW = {
    "type": "review",
    "title": "Make both fixes stick",
    "action": "Approve",
    "fields": [{"label": "1", "kind": "long", "value": "do it"}],
}
CHOICE = {
    "type": "choice",
    "title": "How?",
    "options": [{"title": "A", "detail": "first"}, {"title": "B"}],
}


def raw_card(card=REVIEW, session="s1", message=1, index=0, created=NOW - 60, title="Card chat"):
    return {
        "session_id": session,
        "message_id": message,
        "index": index,
        "card": card,
        "created": created,
        "title": title,
    }


class Provider:
    """A consumer's provider. Each part is optional, the tests build the shapes they need."""

    def __init__(self, titles=None, cards=None, deliver=True, open_chats=("s1",), boom=None):
        self.titles = titles or {}
        self.card_list = cards or []
        self.sent = []
        self.open_chats = set(open_chats)
        self.boom = boom
        if deliver:
            self.deliver = self._deliver

    def sessions(self, keys):
        if self.boom == "sessions":
            raise OSError("db locked")
        return {k: self.titles[k] for k in keys if k in self.titles}

    def cards(self, now):
        if self.boom == "cards":
            raise OSError("db locked")
        return list(self.card_list)

    def chat_open(self, session_id):
        return session_id in self.open_chats

    def _deliver(self, session_id, text, title):
        self.sent.append((session_id, text, title))


class SessionsOnly:
    def sessions(self, keys):
        return {}


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._env = dict(os.environ)
        self.addCleanup(self._restore)
        self.root = Path(self.tmp.name) / "chat-approvals"
        for name in ("pending", "answers", "results"):
            (self.root / name).mkdir(parents=True)
        ca._handed_off.clear()

    def _restore(self):
        os.environ.clear()
        os.environ.update(self._env)

    def write_pending(self, doc):
        (self.root / "pending" / f"{doc['pid']}.json").write_text(json.dumps(doc))

    def build(self, provider=None, **kw):
        return ca.build(
            NOW, base=self.root, provider=provider, alive=kw.pop("alive", lambda pid: True), **kw
        )


class ProcessFiles(Env):
    def test_a_fresh_file_is_read(self):
        self.write_pending(pending_doc(10, [command()]))
        procs, problems = ca.read_processes(NOW, self.root, lambda pid: True)
        self.assertEqual([p["pid"] for p in procs], [10])
        self.assertEqual(problems, [])

    def test_a_dead_process_is_ignored_and_its_old_file_removed(self):
        self.write_pending(pending_doc(11, [command()], updated=NOW - 500))
        procs, problems = ca.read_processes(NOW, self.root, lambda pid: False)
        self.assertEqual((procs, problems), ([], []))
        self.assertFalse((self.root / "pending" / "11.json").exists())

    def test_a_dead_process_with_a_recent_file_is_kept_for_now(self):
        self.write_pending(pending_doc(12, [command()], updated=NOW - 5))
        procs, _ = ca.read_processes(NOW, self.root, lambda pid: False)
        self.assertEqual(procs, [])
        self.assertTrue((self.root / "pending" / "12.json").exists())

    def test_a_stale_file_of_a_live_process_is_a_problem_not_an_empty_list(self):
        self.write_pending(pending_doc(13, [command()], updated=NOW - 60))
        procs, problems = ca.read_processes(NOW, self.root, lambda pid: True)
        self.assertEqual(procs, [])
        self.assertIn("has not reported", problems[0])

    def test_an_unreadable_or_unknown_file_is_a_problem(self):
        (self.root / "pending" / "14.json").write_text("{not json")
        (self.root / "pending" / "15.json").write_text(
            json.dumps({"schema": 9, "pid": 15, "items": []})
        )
        procs, problems = ca.read_processes(NOW, self.root, lambda pid: True)
        self.assertEqual(procs, [])
        self.assertEqual(len(problems), 2)
        self.assertTrue(all(p.startswith("cannot read") for p in problems))

    def test_the_folder_is_the_setting_else_the_agent_home(self):
        os.environ["CHAT_APPROVALS_DIR"] = str(self.root)
        self.assertEqual(ca.base_dir(), self.root)
        del os.environ["CHAT_APPROVALS_DIR"]
        os.environ["OPSCENTER_AGENT_HOME"] = self.tmp.name
        self.assertEqual(ca.base_dir(), Path(self.tmp.name) / "chat-approvals")


class MergedList(Env):
    def test_no_process_reporting_is_not_complete(self):
        feed = self.build()
        self.assertEqual(feed["items"], [])
        self.assertFalse(
            feed["complete"],
            "an empty list with nobody reporting must not read as 'nothing waiting'",
        )
        self.assertEqual(feed["reporting"], [])

    def test_with_no_provider_commands_and_questions_list_with_no_error(self):
        self.write_pending(pending_doc(20, [command(), question(), secret_item()]))
        feed = self.build()
        self.assertTrue(feed["complete"])
        self.assertEqual(feed["problems"], [])
        self.assertEqual(
            [i["id"] for i in feed["items"]],
            ["gate:rq1", "clarify:cl1", "srq:srq-1"],
            "oldest first",
        )
        self.assertFalse(any(i["kind"] == "card" for i in feed["items"]))
        by_id = {i["id"]: i for i in feed["items"]}
        self.assertEqual(by_id["gate:rq1"]["chat"]["link"], "hermes://open/20261230_000000_abc123")
        self.assertEqual(by_id["clarify:cl1"]["chat"]["link"], "")
        self.assertEqual(by_id["gate:rq1"]["age_s"], 30)
        self.assertEqual(by_id["gate:rq1"]["process"], {"pid": 20, "kind": "serve"})

    def test_a_provider_adds_the_chat_title(self):
        self.write_pending(pending_doc(21, [command()]))
        feed = self.build(
            Provider(
                titles={
                    "20261230_000000_abc123": {"id": "20261230_000000_abc123", "title": "Fix it"}
                }
            )
        )
        self.assertEqual(feed["items"][0]["chat"]["title"], "Fix it")

    def test_a_gateway_session_key_maps_to_the_stored_session(self):
        self.write_pending(pending_doc(22, [command(session="agent:main:dm:1")]))
        feed = self.build(
            Provider(titles={"agent:main:dm:1": {"id": "stored-id-1", "title": "Phone chat"}})
        )
        self.assertEqual(feed["items"][0]["chat"]["id"], "stored-id-1")
        self.assertEqual(feed["items"][0]["chat"]["link"], "hermes://open/stored-id-1")

    def test_a_key_that_is_not_a_chat_id_gets_no_link(self):
        self.write_pending(pending_doc(23, [command(session="agent:main:dm:1")]))
        self.assertEqual(self.build()["items"][0]["chat"]["link"], "")

    def test_a_title_lookup_that_fails_only_loses_the_title(self):
        self.write_pending(pending_doc(24, [command()]))
        feed = self.build(Provider(boom="sessions"))
        self.assertTrue(feed["complete"])
        self.assertEqual(len(feed["items"]), 1)

    def test_an_unreadable_source_in_a_process_is_reported(self):
        self.write_pending(
            pending_doc(
                25,
                [],
                sources={"approval.gate": "unreadable: approval.gate._gateway_queues is gone"},
            )
        )
        feed = self.build()
        self.assertFalse(feed["complete"])
        self.assertIn("25:approval.gate", feed["unreadable"])

    def test_an_item_with_a_bad_id_is_dropped_and_reported(self):
        bad = command()
        bad["id"] = "../../etc/passwd"
        self.write_pending(pending_doc(26, [bad]))
        feed = self.build()
        self.assertEqual(feed["items"], [])
        self.assertFalse(feed["complete"])


class OptionalCards(Env):
    def test_no_provider_never_imports_the_card_module(self):
        code = (
            f"import sys; sys.path[:0] = [{str(HERE)!r}, {str(HERE.parent)!r}]; import chat_approvals as c; "
            f"c.build(base={str(self.root)!r}, alive=lambda p: True); print('chat_approval_cards' in sys.modules)"
        )
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        )
        self.assertEqual(out.stdout.strip(), "False")

    def test_a_provider_without_cards_is_a_complete_list_with_no_cards(self):
        self.write_pending(pending_doc(30, [command()]))
        feed = self.build(SessionsOnly())
        self.assertTrue(feed["complete"])
        self.assertEqual(feed["problems"], [])

    def test_an_unanswered_card_is_listed_with_its_chat(self):
        self.write_pending(pending_doc(31, []))
        feed = self.build(Provider(cards=[raw_card()]))
        card = feed["items"][0]
        self.assertEqual(
            (card["kind"], card["card"]["type"], card["answerable"]), ("card", "review", True)
        )
        self.assertEqual(card["chat"]["link"], "hermes://open/s1")
        self.assertTrue(feed["complete"])

    def test_a_provider_that_cannot_deliver_lists_cards_as_not_answerable(self):
        self.write_pending(pending_doc(32, []))
        feed = self.build(Provider(cards=[raw_card()], deliver=False))
        self.assertFalse(feed["items"][0]["answerable"])
        self.assertTrue(feed["items"][0]["reason"])

    def test_a_card_source_that_cannot_be_read_is_a_problem_never_empty(self):
        self.write_pending(pending_doc(33, [command()]))
        feed = self.build(Provider(boom="cards"))
        self.assertFalse(feed["complete"])
        self.assertIn("could not run cards", feed["problems"][0])
        self.assertEqual([i["id"] for i in feed["items"]], ["gate:rq1"], "the commands still list")

    def test_a_card_the_page_cannot_read_is_a_problem(self):
        self.write_pending(pending_doc(34, []))
        feed = self.build(Provider(cards=[{"session_id": "s1"}]))
        self.assertFalse(feed["complete"])
        self.assertEqual(feed["items"], [])

    def test_a_card_that_does_not_ask_is_a_problem_not_a_listing(self):
        self.write_pending(pending_doc(35, []))
        feed = self.build(Provider(cards=[raw_card({"type": "weather", "place": "x"})]))
        self.assertFalse(feed["complete"])

    def test_card_text_review_choice_checklist_form(self):
        import chat_approval_cards as cc

        review = cc.card_item(raw_card())["card"]
        self.assertTrue(
            cc.card_text(review, {"choice": "approve"}).startswith(
                "Approved: Make both fixes stick."
            )
        )
        self.assertTrue(cc.card_text(review, {"choice": "decline"}).startswith("Declined:"))
        with self.assertRaises(ValueError):
            cc.card_text(review, {"choice": "maybe"})
        choice = cc.card_item(raw_card(CHOICE))["card"]
        self.assertIn(": B.", cc.card_text(choice, {"picks": [1]}))
        for bad in (
            {"picks": [5]},
            {"picks": []},
            {"picks": [0, 1]},
            {"picks": ["0"]},
            {"picks": [True]},
            {},
        ):
            with self.assertRaises(ValueError):
                cc.card_text(choice, bad)
        checklist = cc.card_item(
            raw_card(
                {
                    "type": "checklist",
                    "title": "Left",
                    "verb": "done",
                    "items": [{"text": "one"}, {"text": "two"}],
                }
            )
        )["card"]
        text = cc.card_text(checklist, {"ticked": [0]})
        self.assertIn("Done: one", text)
        self.assertIn("Not yet: two", text)
        with self.assertRaises(ValueError):
            cc.card_text(checklist, {"ticked": [9]})
        form = cc.card_item(
            raw_card(
                {
                    "type": "form",
                    "title": "Details",
                    "fields": [
                        {"label": "Name", "kind": "text", "required": True},
                        {"label": "Size", "kind": "choice", "options": ["S", "L"]},
                        {"label": "Count", "kind": "number"},
                        {"label": "Rush", "kind": "toggle"},
                    ],
                }
            )
        )["card"]
        text = cc.card_text(form, {"values": {"0": "Bob", "1": "L", "2": "3", "3": True}})
        self.assertIn("Name: Bob", text)
        self.assertIn("Rush: yes", text)
        for bad in (
            {"values": {"1": "L"}},
            {"values": {"0": "x", "1": "XL"}},
            {"values": {"0": "x", "2": "many"}},
            {},
        ):
            with self.assertRaises(ValueError):
                cc.card_text(form, bad)

    def test_card_text_is_plain_ascii_with_no_dash_or_semicolon(self):
        import chat_approval_cards as cc

        text = cc.card_text(cc.card_item(raw_card())["card"], {"choice": "approve"})
        self.assertNotIn(";", text)
        self.assertTrue(text.isascii())


class FakePlugin:
    """Plays the plugin's side for one request: claims the answer file, writes the result file."""

    def __init__(self, root, stem, status="applied", detail="approved once", delay=0.2):
        self.root, self.stem, self.status, self.detail, self.delay = (
            Path(root),
            stem,
            status,
            detail,
            delay,
        )
        self.seen = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        path = self.root / "answers" / f"{self.stem}.json"
        end = time.time() + 8
        while time.time() < end:
            if path.exists():
                time.sleep(self.delay)
                claimed = path.with_name(f"{self.stem}.claimed")
                os.rename(path, claimed)
                self.seen = json.loads(claimed.read_text())
                claimed.unlink()
                ca._write_private(
                    self.root / "results" / f"{self.stem}.json",
                    {"status": self.status, "detail": self.detail, "at": time.time()},
                )
                return
            time.sleep(0.05)

    def start(self):
        self.thread.start()
        return self


class Answering(Env):
    def setUp(self):
        super().setUp()
        self.write_pending(pending_doc(40, [command(), question(), secret_item()]))

    def body(self, item_id="gate:rq1", digest=CMD_DIGEST, **extra):
        return dict({"id": item_id, "digest": digest}, **extra)

    def answer(self, body, **kw):
        return ca.answer(
            body,
            base=self.root,
            alive=lambda pid: True,
            now=time.time(),
            timeout=kw.pop("timeout", 3),
            **kw,
        )

    def fresh(self, items):
        self.write_pending(pending_doc(40, items, now=time.time()))

    def test_a_command_approved_once_reaches_the_process(self):
        self.fresh([command(created=time.time() - 30)])
        fake = FakePlugin(self.root, "gate-rq1").start()
        res = self.answer(self.body(choice="once"))
        fake.thread.join(5)
        self.assertEqual(res["status"], "applied")
        self.assertEqual(fake.seen["id"], "gate:rq1")
        self.assertEqual(fake.seen["choice"], "once")
        self.assertEqual(fake.seen["digest"], CMD_DIGEST)
        self.assertAlmostEqual(fake.seen["expires"] - fake.seen["issued"], ca.ANSWER_TTL_S, delta=1)

    def test_session_and_always_cannot_be_sent(self):
        self.fresh([command()])
        for wide in ("session", "always", "ALWAYS", "", None):
            with self.assertRaises(ca.ApprovalError):
                self.answer(self.body(choice=wide))
        self.assertEqual(list((self.root / "answers").glob("*")), [], "nothing was written")

    def test_a_request_that_is_not_waiting_reports_gone(self):
        self.fresh([command()])
        self.assertEqual(self.answer(self.body("gate:other", choice="once"))["status"], "gone")

    def test_a_changed_request_is_refused(self):
        self.fresh([command()])
        res = self.answer(self.body(digest="f" * 24, choice="once"))
        self.assertEqual(res["status"], "changed")
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_a_secret_prompt_is_never_answered(self):
        self.fresh([secret_item()])
        res = self.answer(self.body("srq:srq-1", digest="c" * 24, answers={"q0": "hunter2"}))
        self.assertEqual(res["status"], "refused")
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_an_unreadable_list_does_not_answer(self):
        (self.root / "pending" / "40.json").write_text("{not json")
        res = self.answer(self.body(choice="once"))
        self.assertEqual(res["status"], "gone")
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_a_question_carries_its_answers(self):
        self.fresh([question()])
        fake = FakePlugin(self.root, "clarify-cl1", detail="answered").start()
        res = self.answer(self.body("clarify:cl1", digest="b" * 24, answers={"q0": "blue"}))
        fake.thread.join(5)
        self.assertEqual(res["status"], "applied")
        self.assertEqual(fake.seen["answers"], {"q0": "blue"})

    def test_bad_bodies_are_rejected(self):
        self.fresh([command(), question()])
        for bad in (
            None,
            [],
            {},
            {"id": "gate:rq1"},
            {"id": "gate:rq1", "digest": "zz"},
            {"id": "a b", "digest": CMD_DIGEST},
        ):
            with self.assertRaises(ca.ApprovalError):
                self.answer(bad)
        with self.assertRaises(ca.ApprovalError):
            self.answer(self.body("clarify:cl1", digest="b" * 24, answers=["blue"]))

    def test_a_process_that_never_answers_leaves_nothing_behind(self):
        self.fresh([command()])
        res = self.answer(self.body(choice="deny"), timeout=0.6)
        self.assertEqual(res["status"], "failed")
        self.assertIn("nothing was applied", res["detail"])
        self.assertEqual(
            list((self.root / "answers").glob("*")),
            [],
            "an unclaimed answer is withdrawn, it cannot land later",
        )

    def test_the_plugins_own_verdict_is_passed_on(self):
        self.fresh([command()])
        fake = FakePlugin(
            self.root, "gate-rq1", status="gone", detail="the request is not waiting any more"
        ).start()
        res = self.answer(self.body(choice="once"))
        fake.thread.join(5)
        self.assertEqual(res["status"], "gone")

    def test_answer_files_and_folders_are_private(self):
        self.fresh([command()])
        seen = []
        original = ca._write_private

        def spy(path, doc):
            original(path, doc)
            seen.append(stat.S_IMODE(Path(path).stat().st_mode))

        ca._write_private = spy
        try:
            self.answer(self.body(choice="once"), timeout=0.3)
        finally:
            ca._write_private = original
        self.assertEqual(seen, [0o600])
        for name in ("answers", "results"):
            self.assertEqual(stat.S_IMODE((self.root / name).stat().st_mode), 0o700)

    def test_two_answers_for_one_request_are_not_both_applied(self):
        self.fresh([command()])
        results = []
        fake = FakePlugin(self.root, "gate-rq1", delay=0.6).start()
        threads = [
            threading.Thread(
                target=lambda: results.append(self.answer(self.body(choice="once"))["status"])
            )
            for _ in range(2)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        fake.thread.join(5)
        self.assertEqual(sorted(results), ["applied", "refused"])


class CardAnswering(Env):
    def setUp(self):
        super().setUp()
        self.created = time.time() - 10
        self.write_pending(pending_doc(50, [], now=time.time()))

    def item(self, provider):
        return ca.build(time.time(), base=self.root, provider=provider, alive=lambda pid: True)[
            "items"
        ][0]

    def send(self, provider, item, **extra):
        body = dict({"id": item["id"], "digest": item["digest"]}, **extra)
        return ca.answer(body, provider, base=self.root, alive=lambda pid: True)

    def test_a_card_answer_goes_into_its_chat_once(self):
        provider = Provider(cards=[raw_card(created=self.created)])
        item = self.item(provider)
        res = self.send(provider, item, choice="approve")
        self.assertEqual(
            res["status"],
            "handed_off",
            "the desktop app sends it, so it is never reported as applied",
        )
        self.assertEqual(provider.sent[0][0], "s1")
        self.assertTrue(provider.sent[0][1].startswith("Approved: Make both fixes stick."))
        self.assertEqual(self.send(provider, item, choice="approve")["status"], "refused")
        self.assertEqual(len(provider.sent), 1, "a double click sends it once")

    def test_a_card_whose_chat_closed_reports_failed(self):
        provider = Provider(cards=[raw_card(CHOICE, created=self.created)], open_chats=())
        res = self.send(provider, self.item(provider), picks=[0])
        self.assertEqual(res["status"], "failed")
        self.assertEqual(provider.sent, [])

    def test_a_delivery_that_raises_ends_as_failed(self):
        provider = Provider(cards=[raw_card(CHOICE, created=self.created)])

        def boom(*a):
            raise RuntimeError("bridge is down")

        provider.deliver = boom
        res = self.send(provider, self.item(provider), picks=[0])
        self.assertEqual((res["status"], res["detail"]), ("failed", "bridge is down"))

    def test_a_card_with_no_way_to_deliver_is_refused(self):
        provider = Provider(cards=[raw_card(created=self.created)], deliver=False)
        res = self.send(provider, self.item(provider), choice="approve")
        self.assertEqual(res["status"], "refused")

    def test_a_bad_card_answer_is_a_400_and_sends_nothing(self):
        provider = Provider(cards=[raw_card(CHOICE, created=self.created)])
        with self.assertRaises(ca.ApprovalError):
            self.send(provider, self.item(provider), picks=[9])
        self.assertEqual(provider.sent, [])

    def test_an_answered_card_is_gone(self):
        provider = Provider(cards=[raw_card(CHOICE, created=self.created)])
        item = self.item(provider)
        provider.card_list = []
        self.assertEqual(self.send(provider, item, picks=[0])["status"], "gone")


class AnswerRecord(Env):
    """The record of answers: a history for the person, with no words stored for a prompt that is never answered here."""

    def setUp(self):
        super().setUp()
        self.write_pending(pending_doc(50, [command(), secret_item(), question()], now=time.time()))

    def answer(self, body, **kw):
        kw.setdefault("timeout", 0.4)
        return ca.answer(body, base=self.root, alive=lambda pid: True, now=time.time(), **kw)

    def rows(self):
        return ca.recent(time.time(), self.root)

    def test_an_answer_is_recorded_with_its_outcome_and_origin(self):
        fake = FakePlugin(self.root, "gate-rq1").start()
        self.answer(
            {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"},
            via="this computer",
            timeout=3,
        )
        fake.thread.join(5)
        rows, problem = self.rows()
        self.assertEqual(problem, "")
        self.assertEqual(
            {k: rows[0][k] for k in ("kind", "what", "choice", "status", "via")},
            {
                "kind": "command",
                "what": "rm -rf /tmp/x",
                "choice": "approve once",
                "status": "applied",
                "via": "this computer",
            },
        )
        self.assertEqual(stat.S_IMODE(ca.log_file(self.root).stat().st_mode), 0o600)

    def test_an_answer_that_did_not_land_is_recorded_as_such(self):
        self.answer({"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "deny"})
        self.assertEqual(self.rows()[0][0]["status"], "failed")

    def test_a_question_answer_and_a_card_pick_are_recorded_in_words(self):
        fake = FakePlugin(self.root, "clarify-cl1").start()
        self.answer({"id": "clarify:cl1", "digest": "b" * 24, "answers": {"q0": "blue"}}, timeout=3)
        fake.thread.join(5)
        row = self.rows()[0][0]
        self.assertEqual(
            (row["kind"], row["what"], row["choice"]), ("question", "Which one?", "blue")
        )
        provider = Provider(cards=[raw_card(CHOICE, created=time.time() - 10)])
        item = [i for i in self.build(provider)["items"] if i["kind"] == "card"][0]
        res = ca.answer(
            {"id": item["id"], "digest": item["digest"], "picks": [1]},
            provider,
            base=self.root,
            alive=lambda pid: True,
        )
        self.assertEqual(res["status"], "handed_off")
        row = self.rows()[0][0]
        self.assertEqual((row["kind"], row["what"], row["choice"]), ("card", "How?", "B"))

    def test_nothing_typed_at_a_secret_prompt_or_a_vanished_request_is_stored(self):
        self.answer({"id": "srq:srq-1", "digest": "c" * 24, "answers": {"q0": "hunter2"}})
        self.answer({"id": "gate:other", "digest": CMD_DIGEST, "answers": {"q0": "hunter2"}})
        self.assertNotIn("hunter2", ca.log_file(self.root).read_text())
        rows = self.rows()[0]
        self.assertEqual([r["status"] for r in rows], ["gone", "refused"])
        self.assertEqual([(r["what"], r["choice"]) for r in rows], [("", ""), ("", "")])

    def test_a_request_that_changed_is_recorded_without_the_words_the_person_did_not_see(self):
        res = self.answer({"id": "gate:rq1", "digest": "f" * 24, "choice": "once"})
        self.assertEqual(res["status"], "changed")
        row = self.rows()[0][0]
        self.assertEqual((row["status"], row["what"], row["choice"]), ("changed", "", ""))

    def test_an_item_the_page_cannot_read_in_full_never_undoes_the_answer(self):
        odd = dict(question(), questions=5)
        row = ca._entry(odd, odd["id"], {"answers": {"q0": "x"}}, {"status": "applied"}, NOW, "")
        self.assertEqual((row["what"], row["status"]), ("", "applied"))

    def test_old_answers_drop_out_and_a_bad_line_is_reported(self):
        ca.record({"at": time.time() - 2 * 86400, "id": "old"}, self.root)
        ca.record({"at": time.time(), "id": "new"}, self.root)
        with ca.log_file(self.root).open("a") as handle:
            handle.write("{broken\n")
        rows, problem = self.rows()
        self.assertEqual([r["id"] for r in rows], ["new"])
        self.assertIn("cannot be read", problem)

    def test_a_record_that_cannot_be_read_is_a_problem_never_an_empty_history(self):
        ca.log_file(self.root).mkdir()  # a folder where the file should be
        rows, problem = self.rows()
        self.assertEqual(rows, [])
        self.assertIn("cannot read the record of answers", problem)

    def test_the_record_is_trimmed_and_only_the_newest_rows_are_listed(self):
        keep, ca.LOG_KEEP = ca.LOG_KEEP, 3
        self.addCleanup(setattr, ca, "LOG_KEEP", keep)
        for n in range(5):
            ca.record({"at": time.time(), "id": str(n)}, self.root)
        self.assertEqual([r["id"] for r in self.rows()[0]], ["4", "3", "2"])
        self.assertEqual(len(ca.log_file(self.root).read_text().splitlines()), 3)

    def test_a_record_that_cannot_be_written_does_not_undo_the_answer(self):
        def full(entry, base=None):
            raise OSError("disk full")

        real, ca.record = ca.record, full
        self.addCleanup(setattr, ca, "record", real)
        res = self.answer({"id": "gate:other", "digest": CMD_DIGEST, "choice": "once"})
        self.assertEqual(res["status"], "gone")
        self.assertIn("could not be written to the record", res["detail"])

    def test_the_origin_is_this_computer_only_for_a_loopback_address(self):
        for peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertEqual(ca.origin_of(peer), "this computer", peer)
        self.assertEqual(ca.origin_of("192.0.2.7"), "another device (192.0.2.7)")
        self.assertEqual(ca.origin_of("not an address"), "another device (not an address)")
        self.assertEqual(ca.origin_of(""), "unknown")

    def test_the_work_feed_read_does_not_touch_the_record(self):
        os.environ["CHAT_APPROVALS_DIR"] = str(self.root)
        self.assertNotIn("recent", ca.get())
        self.assertFalse(ca.log_file().exists())
        full = ca.get_with_record()
        self.assertEqual((full["recent"], full["record_problem"]), ([], ""))


class NeedsMeRows(Env):
    def test_rows_for_each_kind(self):
        self.write_pending(pending_doc(60, [command(), question(), secret_item()]))
        rows = ca.now_items(self.build())
        self.assertEqual(len(rows), 3)
        self.assertTrue(rows[0]["title"].startswith("Approve a command: rm -rf"))
        self.assertEqual(rows[0]["links"][0]["url"], "hermes://open/20261230_000000_abc123")
        self.assertIn("password", rows[2]["title"])
        for row in rows:
            self.assertNotIn(";", json.dumps(row))
            self.assertTrue(json.dumps(row, ensure_ascii=False).isascii())


class NowLane(Env):
    def setUp(self):
        super().setUp()
        os.environ.pop("OPSCENTER_NOW_LANES", None)
        os.environ.pop("OPSCENTER_CHAT_APPROVALS", None)
        swr.invalidate(nf.CACHE_KEY)
        self.addCleanup(swr.invalidate, nf.CACHE_KEY)

    def test_off_the_lanes_are_exactly_the_ones_there_were(self):
        self.assertEqual(nf.core_lanes(), list(nf.CORE_LANES))
        os.environ["OPSCENTER_NOW_LANES"] = "alerts"
        self.assertEqual([k for k, _ in nf.core_lanes()], ["alerts"])

    def test_on_the_approvals_lane_is_added_and_the_lane_filter_still_applies(self):
        os.environ["OPSCENTER_CHAT_APPROVALS"] = "1"
        self.assertEqual([k for k, _ in nf.core_lanes()], ["approvals", "alerts", "platform"])
        os.environ["OPSCENTER_NOW_LANES"] = "platform"
        self.assertEqual([k for k, _ in nf.core_lanes()], ["platform"])
        os.environ["OPSCENTER_NOW_LANES"] = "approvals"
        self.assertEqual([k for k, _ in nf.core_lanes()], ["approvals"])
        os.environ["OPSCENTER_NOW_LANES"] = "none"
        self.assertEqual(nf.core_lanes(), [])

    def test_the_lane_has_needs_me_rows_and_a_stuck_row_when_unreadable(self):
        feed = self.build_feed(
            pending_doc(70, [command()], sources={"approval.gate": "unreadable: moved"})
        )
        approvals = [i for i in feed["items"] if i["lane"] == "approvals"]
        states = {i["id"]: i["state"] for i in approvals}
        self.assertEqual(sum(1 for s in states.values() if s == "needs_you"), 1)
        self.assertEqual(states["approvals:unreadable"], "stuck")
        self.assertEqual(feed["lane_counts"]["approvals"]["needs_you"], 1)

    def test_a_quiet_complete_lane_adds_nothing(self):
        feed = self.build_feed(pending_doc(71, []))
        self.assertEqual([i for i in feed["items"] if i["lane"] == "approvals"], [])

    def test_nobody_reporting_adds_no_row_because_no_chat_app_is_running(self):
        feed = self.build_feed(None)
        self.assertEqual([i for i in feed["items"] if i["lane"] == "approvals"], [])
        self.assertEqual(feed["errors"], [])

    def build_feed(self, doc):
        os.environ["OPSCENTER_CHAT_APPROVALS"] = "1"
        os.environ["OPSCENTER_NOW_LANES"] = "approvals"
        os.environ["CHAT_APPROVALS_DIR"] = str(self.root)
        if doc is not None:
            now = time.time()
            doc = dict(doc, updated=now, pid=os.getpid())
            doc["items"] = [dict(i, created=now - 30) for i in doc["items"]]
            (self.root / "pending" / f"{os.getpid()}.json").write_text(json.dumps(doc))
        return nf.build(None, time.time())


class Slot(Env):
    def test_off_there_is_no_route_and_nothing_is_imported(self):
        import optional

        os.environ.pop("OPSCENTER_CHAT_APPROVALS", None)
        probe = reg.Registry()
        self.assertNotIn("chat_approvals", optional.register(probe))
        self.assertNotIn("/api/chat-approvals", {p for _, p in probe.paths()})

    def test_off_values_are_off(self):
        import optional

        for off in ("", "0", "false", "off", "no"):
            os.environ["OPSCENTER_CHAT_APPROVALS"] = off
            self.assertNotIn("chat_approvals", optional.register(reg.Registry()), off)

    def test_the_flag_turns_on_two_routes_and_no_background_task(self):
        import optional

        os.environ["OPSCENTER_CHAT_APPROVALS"] = "1"
        os.environ.pop("OPSCENTER_APPROVALS_PROVIDER", None)
        probe = reg.Registry()
        self.assertIn("chat_approvals", optional.register(probe))
        self.assertEqual(
            {p for _, p in probe.paths() if "chat-approvals" in p},
            {"/api/chat-approvals", "/api/chat-approvals/answer"},
        )
        self.assertEqual(probe.background, [])

    def test_the_list_is_never_cached_by_the_browser(self):
        import gate

        self.assertEqual(gate.cache_control("GET", "/api/chat-approvals"), "no-store")


class Served(Env):
    """The routes over real loopback HTTP, through the gate."""

    def setUp(self):
        super().setUp()
        os.environ["CHAT_APPROVALS_DIR"] = str(self.root)
        self.registry = reg.Registry()
        ca.register(self.registry, None)
        dist = Path(self.tmp.name) / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<html></html>")
        self.srv = app.make_server(self.registry, dist)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pending_now(self, items):
        now = time.time()
        doc = pending_doc(os.getpid(), [dict(i, created=now - 30) for i in items], now=now)
        (self.root / "pending" / f"{os.getpid()}.json").write_text(json.dumps(doc))

    def call(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        hdrs.update(headers or {})
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=data, headers=hdrs)
        res = conn.getresponse()
        text = res.read()
        conn.close()
        return res.status, (json.loads(text) if text else {}), res

    def test_the_list_is_served_without_cors_and_not_cached(self):
        self.pending_now([command()])
        code, data, res = self.call("GET", "/api/chat-approvals")
        self.assertEqual((code, data["complete"], len(data["items"])), (200, True, 1))
        self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
        self.assertEqual(res.getheader("Cache-Control"), "no-store")

    def test_the_list_refuses_a_rebound_host(self):
        self.assertEqual(
            self.call("GET", "/api/chat-approvals", headers={"Host": "evil.example"})[0], 403
        )

    def test_an_answer_reaches_the_process_over_http(self):
        self.pending_now([command()])
        fake = FakePlugin(self.root, "gate-rq1").start()
        code, data, _ = self.call(
            "POST",
            "/api/chat-approvals/answer",
            {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"},
        )
        fake.thread.join(5)
        self.assertEqual((code, data["status"]), (200, "applied"))
        self.assertEqual(fake.seen["choice"], "once")

    def test_always_is_a_400_over_http_and_writes_nothing(self):
        self.pending_now([command()])
        code, data, _ = self.call(
            "POST",
            "/api/chat-approvals/answer",
            {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "always"},
        )
        self.assertEqual(code, 400)
        self.assertIn("nothing wider", data["error"])
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_a_cross_origin_answer_is_refused(self):
        self.pending_now([command()])
        body = {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"}
        code, _, _ = self.call(
            "POST", "/api/chat-approvals/answer", body, headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(code, 403)
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_a_simple_cross_site_post_is_refused(self):
        self.pending_now([command()])
        raw = json.dumps({"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"}).encode()
        code, _, _ = self.call(
            "POST", "/api/chat-approvals/answer", raw=raw, headers={"Content-Type": "text/plain"}
        )
        self.assertEqual(code, 415)
        self.assertEqual(list((self.root / "answers").glob("*")), [])

    def test_the_answer_route_is_not_a_get(self):
        self.assertNotEqual(self.call("GET", "/api/chat-approvals/answer")[0], 200)

    def test_an_answer_from_the_host_is_recorded_as_this_computer_and_listed(self):
        self.pending_now([command()])
        fake = FakePlugin(self.root, "gate-rq1").start()
        self.call(
            "POST",
            "/api/chat-approvals/answer",
            {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"},
        )
        fake.thread.join(5)
        code, data, _ = self.call("GET", "/api/chat-approvals")
        self.assertEqual(code, 200)
        self.assertEqual(data["record_problem"], "")
        self.assertEqual(
            [(r["what"], r["choice"], r["status"], r["via"]) for r in data["recent"]],
            [("rm -rf /tmp/x", "approve once", "applied", "this computer")],
        )
        self.assertRegex(data["recent"][0]["at_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_a_peer_on_the_network_is_named_in_the_record(self):
        self.pending_now([command()])
        fake = FakePlugin(self.root, "gate-rq1").start()
        route, groups = self.registry.match("POST", "/api/chat-approvals/answer")
        route.handler(
            reg.Request(
                "POST",
                "/api/chat-approvals/answer",
                {},
                {"id": "gate:rq1", "digest": CMD_DIGEST, "choice": "once"},
                {"Content-Type": "application/json"},
                groups,
                "192.0.2.7",
            )
        )
        fake.thread.join(5)
        self.assertEqual(ca.recent()[0][0]["via"], "another device (192.0.2.7)")

    def test_an_authorizer_that_refuses_closes_both_routes(self):
        class Deny:
            def authorize(self, headers, action, key):
                return None

        registry = reg.Registry()
        ca.register(registry, Deny())
        route, groups = registry.match("GET", "/api/chat-approvals")
        with self.assertRaises(PermissionError):
            route.handler(reg.Request("GET", "/api/chat-approvals", {}, None, {}, groups))
        route, groups = registry.match("POST", "/api/chat-approvals/answer")
        with self.assertRaises(PermissionError):
            route.handler(
                reg.Request(
                    "POST",
                    "/api/chat-approvals/answer",
                    {},
                    {},
                    {"Content-Type": "application/json"},
                    groups,
                )
            )


if __name__ == "__main__":
    unittest.main()
