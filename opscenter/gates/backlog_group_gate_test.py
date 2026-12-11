import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import backlog_group_gate as g  # noqa: E402
import gatehelp  # noqa: E402
import gatelib  # noqa: E402


def tool(d, body):
    p = Path(d) / "eng_curate.py"
    p.write_text(textwrap.dedent(body))
    return str(p)


class BacklogGroupGate(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self._old = (gatelib.STATE_DIR, g.TOOL)
        gatelib.STATE_DIR = self._d.name

    def tearDown(self):
        gatelib.STATE_DIR, g.TOOL = self._old
        self._d.cleanup()

    def pending(self, payload, rc=0):
        g.TOOL = tool(
            self._d.name, f"import sys, json\nprint(json.dumps({payload!r}))\nsys.exit({rc})\n"
        )
        return gatehelp.run_gate(g.main)

    def test_a_quiet_backlog_is_silent_and_writes_nothing(self):
        out, code = self.pending({"wake": False, "entries": [], "new": 0, "eligible": 4})
        self.assertTrue(gatehelp.is_silent(out))
        self.assertEqual(code, 0)
        self.assertFalse(Path(g.out_path()).exists())

    def test_new_entries_wake_with_their_ids_and_write_the_file(self):
        data = {
            "wake": True,
            "new": 2,
            "eligible": 9,
            "last_pass": None,
            "oversized": [{"id": "IMP-9", "grew": True}, {"id": "IMP-8", "grew": False}],
            "entries": [
                {"id": "IMP-1", "new": True},
                {"id": "IMP-2", "new": False},
                {"id": "TD-3", "new": True},
            ],
        }
        out, code = self.pending(data)
        self.assertEqual(code, 0)
        self.assertIn("2 new open single entries (of 9 eligible), last grouping pass never", out)
        self.assertIn("New: IMP-1, TD-3", out)
        self.assertIn("that grew: IMP-9", out)
        self.assertEqual(json.loads(Path(g.out_path()).read_text())["eligible"], 9)

    def test_a_failing_tool_is_silent_until_the_third_failure(self):
        results = []
        for _ in range(3):
            out, _ = self.pending({"error": "no backlog file"}, rc=2)
            results.append(gatehelp.is_silent(out))
        self.assertEqual(results, [True, True, False])
        self.assertIn("pending is failing", out)

    def test_output_without_a_wake_verdict_counts_as_a_failure(self):
        for _ in range(2):
            self.pending({"eligible": 1})
        out, _ = self.pending({"eligible": 1})
        self.assertIn("pending is failing", out)

    def test_a_good_answer_resets_the_failure_streak(self):
        self.pending({"error": "x"}, rc=2)
        self.pending({"wake": False})
        self.assertEqual(gatelib.load_health("backlog-group")["failures"], 0)


if __name__ == "__main__":
    unittest.main()
