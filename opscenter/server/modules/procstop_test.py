"""procstop: it signals only the recorded ids that still run the caller's own command line, plus their direct children, and refuses on any
doubt. The module has no name pattern kill in it."""

import signal
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import procstop  # noqa: E402

TABLE = [
    (100, 1, "runner --build-7 start"),
    (101, 100, "child one"),
    (102, 100, "child two"),
    (200, 1, "runner --build-9 start"),
    (300, 1, "something else"),
]


def accept7(cmd):
    return "--build-7" in cmd


class Sent:
    def __init__(self):
        self.calls = []

    def __call__(self, pid, sig):
        self.calls.append((pid, sig))


class Stop(unittest.TestCase):
    def run_it(self, pids, accept=accept7, table=None):
        sent = Sent()
        out = procstop.stop_pids(
            pids, accept, table=lambda: TABLE if table is None else table, kill=sent
        )
        return out, sent

    def test_it_signals_the_recorded_id_and_its_direct_children_only(self):
        out, sent = self.run_it([100])
        self.assertEqual(sorted(p for p, _ in sent.calls), [100, 101, 102])
        self.assertEqual(out["errors"], [])
        self.assertTrue(all(s == signal.SIGTERM for _, s in sent.calls))

    def test_a_reused_id_that_no_longer_matches_is_never_signalled(self):
        out, sent = self.run_it([200])
        self.assertEqual(sent.calls, [])
        self.assertIn("no longer the build", out["errors"][0])

    def test_a_gone_id_and_an_empty_table_signal_nothing(self):
        self.assertEqual(self.run_it([999])[1].calls, [])
        out, sent = self.run_it([100], table=[])
        self.assertEqual(sent.calls, [])
        self.assertTrue(out["errors"])

    def test_a_bad_id_list_is_refused(self):
        for bad in ([], [1], [True], ["100"], None, list(range(2, 40))):
            out, sent = self.run_it(bad)
            self.assertEqual((sent.calls, bool(out["errors"])), ([], True))

    def test_the_module_has_no_name_pattern_kill(self):
        src = (HERE / "procstop.py").read_text()
        body = src.split('"""', 2)[2]
        for word in ("p" + "kill", "kill" + "all", "pgrep", "killpg"):
            self.assertNotIn(word, body)


if __name__ == "__main__":
    unittest.main()
