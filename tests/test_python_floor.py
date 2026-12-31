"""Every Python file ships on the documented floor (3.9), so a consumer whose
runner or system interpreter is that version can run the scripts it is given.
A single newer construct in an overlay script turns every consumer pull request
red, and the failure reads as a test failure in the consumer, far from its cause.

Two kinds of breakage are checked. Syntax newer than the floor (a match
statement, parenthesised context managers) fails to parse. A newer runtime API
parses fine on the floor and raises only when the line runs, which is how
`zip(a, b, strict=True)` (3.10) reached consumers: valid syntax everywhere, a
TypeError on the floor.
"""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLOOR = (3, 9)
ROOTS = ("templates", "checks", "scripts", "opscenter", "hermes", "tools")
SKIP_PARTS = {"node_modules", ".test-work", ".git", "__pycache__", "fixtures"}
# Calls that parse on the floor and raise there: (callable, keyword, version added).
NEWER_CALL_KEYWORDS = (("zip", "strict", "3.10"),)


def python_files():
    for name in ROOTS:
        base = ROOT / name
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.py")):
            if SKIP_PARTS & set(f.parts):
                continue
            yield f


def newer_call_keywords(tree):
    """[(line, callable, keyword, version)] for calls the floor cannot run."""
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        for call, keyword, version in NEWER_CALL_KEYWORDS:
            if name != call:
                continue
            for kw in node.keywords:
                if kw.arg == keyword:
                    out.append((node.lineno, call, keyword, version))
    return out


class PythonFloor(unittest.TestCase):
    def test_every_shipped_script_parses_on_the_floor(self):
        checked, bad = 0, []
        for f in python_files():
            checked += 1
            try:
                ast.parse(f.read_text(encoding="utf-8"), feature_version=FLOOR)
            except SyntaxError as e:
                bad.append(f"{f.relative_to(ROOT)}:{e.lineno}: {e.msg}")
        self.assertGreater(checked, 50, "found almost no files: the roots are wrong")
        self.assertEqual(bad, [], "syntax newer than the floor:\n" + "\n".join(bad))

    def test_no_shipped_script_calls_a_keyword_the_floor_lacks(self):
        bad = []
        for f in python_files():
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for line, call, keyword, version in newer_call_keywords(tree):
                bad.append(f"{f.relative_to(ROOT)}:{line}: {call}(..., {keyword}=) needs {version}")
        self.assertEqual(bad, [], "calls newer than the floor:\n" + "\n".join(bad))

    def test_the_guard_catches_the_call_that_broke_a_consumer(self):
        tree = ast.parse("def f(a, b):\n    return list(zip(a, b, strict=True))\n")
        self.assertEqual(newer_call_keywords(tree), [(2, "zip", "strict", "3.10")])

    def test_the_guard_leaves_a_floor_safe_call_alone(self):
        tree = ast.parse("def f(a, b):\n    return list(zip(a, b))\n")
        self.assertEqual(newer_call_keywords(tree), [])


if __name__ == "__main__":
    unittest.main()
