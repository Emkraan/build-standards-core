"""The automerge workflow_run list must name every workflow that runs on pull_request."""

import pathlib
import re
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"


def _top_level(text, key):
    match = re.search(rf"^{key}:\s*$", text, re.M)
    if not match:
        return ""
    rest = text[match.end() :]
    end = re.search(r"^\S", rest, re.M)
    return rest[: end.start()] if end else rest


def _name(text):
    return re.search(r"^name:\s*(\S+)", text, re.M).group(1)


class AutomergeWakeups(unittest.TestCase):
    def test_workflow_run_list_covers_every_pull_request_workflow(self):
        listed = None
        expected = set()
        for path in sorted(WORKFLOWS.glob("*.yml")):
            text = path.read_text()
            on = _top_level(text, "on")
            name = _name(text)
            if name == "automerge":
                found = re.search(r"workflow_run:\s*\n\s*workflows:\s*\[([^\]]*)\]", on)
                self.assertIsNotNone(found, "automerge has no workflow_run.workflows list")
                listed = {w.strip().strip("\"'") for w in found.group(1).split(",") if w.strip()}
            elif re.search(r"^  pull_request:", on, re.M):
                expected.add(name)
        self.assertIsNotNone(listed)
        self.assertEqual(listed, expected)


if __name__ == "__main__":
    unittest.main()
