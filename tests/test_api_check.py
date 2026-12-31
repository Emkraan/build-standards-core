"""The agent call check against a small stand-in agent, so it runs without the agent installed."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from support import ROOT, Work

SCRIPT = ROOT / "hermes" / "after-update" / "hermes_api_check.py"

AGENT = {
    "agent_state.py": """
class Store:
    def __getattr__(self, name):
        raise AttributeError(f"{name} was removed")

    def close(self):
        pass
""",
    "loose.py": """
class Anything:
    def __getattr__(self, name):
        return lambda: None
""",
    "persistence_assembly.py": """
import contextlib
from persistence.parts import Sessions


def profile_scope(home=None):
    return home


class Store:
    def __getattr__(self, name):  # like the real store, its namespaces are not listed by dir()
        if name == "sessions":
            return Sessions()
        raise AttributeError(name)


@contextlib.contextmanager
def open_persistence(scope, eager=False):
    yield Store()
""",
    "persistence/__init__.py": "",
    "persistence/parts.py": """
class Sessions:
    def set_archived(self, sid, value):
        return True
""",
}


class ApiCheck(Work):
    def setUp(self):
        super().setUp()
        self.agent = self.dir / "agent"
        self.ours = self.dir / "scripts"
        self.ours.mkdir()
        for name, text in AGENT.items():
            path = self.agent / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf8")

    def check(self, code, *extra, name="job.py"):
        path = self.ours / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf8")
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--agent", str(self.agent), *extra, str(self.ours)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return r.returncode, r.stdout

    def test_calls_that_exist_pass(self):
        rc, out = self.check("from agent_state import Store\ndb = Store()\ndb.close()\n")
        self.assertEqual(rc, 0, out)

    def test_a_removed_method_is_found_although_the_class_has_a_raising_getattr(self):
        rc, out = self.check("from agent_state import Store\ndb = Store()\ndb.hide('x')\n")
        self.assertEqual(rc, 10, out)
        self.assertIn("MISSING: agent_state.Store.hide, used by job.py", out)

    def test_a_class_that_answers_any_name_is_not_judged(self):
        rc, out = self.check("from loose import Anything\na = Anything()\na.whatever()\n")
        self.assertEqual(rc, 0, out)

    def test_a_call_inside_a_code_string_and_a_factory_is_found(self):
        code = (
            "def open_db():\n    from agent_state import Store\n    return Store()\n"
            "def go():\n    db = open_db()\n    db.hide('x')\n"
            "CODE = 'from agent_state import Gone\\nGone()'\n"
        )
        rc, out = self.check(code)
        self.assertEqual(rc, 10, out)
        self.assertIn("agent_state.Store.hide", out)
        self.assertIn("agent_state.Gone", out)

    def test_a_removed_storage_call_is_found(self):
        code = (
            "from persistence_assembly import open_persistence, profile_scope\n"
            "with open_persistence(profile_scope()) as store:\n"
            "    store.sessions.set_archived('x', True)\n"
            "    store.sessions.set_hidden('x', True)\n"
        )
        rc, out = self.check(code)
        self.assertEqual(rc, 10, out)
        self.assertIn("MISSING: store.sessions.set_hidden", out)
        self.assertNotIn("set_archived,", out)

    def test_a_removed_storage_namespace_is_found(self):
        code = (
            "from persistence_assembly import open_persistence\n"
            "with open_persistence(None) as store:\n"
            "    store.messages.append('x')\n"
        )
        rc, out = self.check(code)
        self.assertEqual(rc, 10, out)
        self.assertIn("MISSING: store.messages", out)

    def test_an_optional_import_and_a_skipped_folder_are_left_alone(self):
        self.check("from agent_state import Gone\n", name="third/theirs.py")
        code = "import agent_state\ntry:\n    from agent_state import Old\nexcept ImportError:\n    Old = None\n"
        rc, out = self.check(code, "--skip", "third")
        self.assertEqual(rc, 0, out)

    def test_the_bootstrap_sees_the_real_home_and_the_rest_a_scratch_home(self):
        seen = self.dir / "seen"
        boot = f"import os\nopen({str(seen)!r}, 'w').write(os.environ['HERMES_HOME'])\n"
        (self.agent / "hermes_bootstrap.py").write_text(boot, encoding="utf8")
        (self.agent / "agent_state.py").write_text(
            "import os\nclass Store:\n    home = os.environ['HERMES_HOME']\n", encoding="utf8"
        )
        code = "from agent_state import Store\n"
        real = str(self.dir / "home")
        with mock.patch.dict(os.environ, {"HERMES_HOME": real}):
            self.assertEqual(self.check(code)[0], 0)
            self.assertEqual(Path(seen.read_text()).resolve(), Path(real).resolve())
            (self.dir / "installs").mkdir()  # the folder above the checkout owns it
            self.assertEqual(self.check(code)[0], 0)
            self.assertEqual(Path(seen.read_text()).resolve(), self.dir.resolve())

    def test_nothing_to_check_is_not_a_pass(self):
        rc, out = self.check("print(1)\n")
        self.assertEqual(rc, 1, out)
        self.assertIn("CANNOT:", out)


if __name__ == "__main__":
    unittest.main()
