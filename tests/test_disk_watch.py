import os
import shutil
import subprocess
import sys
import unittest
from collections import namedtuple

from support import ROOT, Work, load

WATCH = ROOT / "hermes" / "disk-watch" / "hermes_disk_watch.py"
w = load("hermes_disk_watch", "hermes/disk-watch/hermes_disk_watch.py")
GIB = 2**30
Usage = namedtuple("Usage", "total used free")


class Fake:
    """Swap shutil.disk_usage for a chosen free size, or an error."""

    def __init__(self, free_gib=None, error=None):
        self.free_gib, self.error, self.seen = free_gib, error, []

    def __enter__(self):
        self.real = shutil.disk_usage

        def usage(path):
            self.seen.append(str(path))
            if self.error:
                raise self.error
            return Usage(500 * GIB, 0, int(self.free_gib * GIB))

        shutil.disk_usage = usage
        return self

    def __exit__(self, *exc):
        shutil.disk_usage = self.real


class DiskWatch(Work):
    def setUp(self):
        super().setUp()
        self.saved = {
            k: os.environ.get(k)
            for k in ("HERMES_HOME", "HERMES_DISK_WATCH_PATH", "HERMES_DISK_LOW_GIB")
        }
        os.environ["HERMES_HOME"] = str(self.dir)
        os.environ.pop("HERMES_DISK_WATCH_PATH", None)
        os.environ.pop("HERMES_DISK_LOW_GIB", None)
        self.addCleanup(self.restore)

    def restore(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_plenty_of_room_prints_nothing(self):
        with Fake(free_gib=60):
            self.assertEqual(w.check(), [])

    def test_under_the_limit_names_free_total_and_the_limit(self):
        with Fake(free_gib=6.6):
            (line,) = w.check()
        self.assertIn("6.6 GiB of 500 GiB", line)
        self.assertIn("under the 10 GiB limit", line)
        self.assertTrue(line.isascii())

    def test_exactly_at_the_limit_is_healthy(self):
        with Fake(free_gib=10):
            self.assertEqual(w.check(), [])

    def test_an_unreadable_volume_fails_closed(self):
        with Fake(error=OSError("Input/output error")):
            (line,) = w.check()
        self.assertIn("could not be read", line)
        self.assertIn("Input/output error", line)

    def test_the_limit_is_a_parameter_and_a_bad_value_falls_back(self):
        os.environ["HERMES_DISK_LOW_GIB"] = "50"
        with Fake(free_gib=30):
            self.assertEqual(len(w.check()), 1)
        for bad in ("abc", "0", "-5"):
            os.environ["HERMES_DISK_LOW_GIB"] = bad
            self.assertEqual(w.low_limit(), 10.0, bad)

    def test_a_path_not_created_yet_is_measured_on_its_nearest_parent(self):
        os.environ["HERMES_DISK_WATCH_PATH"] = str(self.dir / "later" / "deeper")
        with Fake(free_gib=60) as fake:
            w.check()
        self.assertEqual(fake.seen, [str(self.dir)])

    def test_the_script_exits_one_with_a_line_and_zero_with_nothing(self):
        env = {**os.environ, "HERMES_DISK_LOW_GIB": "99999999"}
        low = subprocess.run([sys.executable, str(WATCH)], env=env, capture_output=True, text=True)
        self.assertEqual((low.returncode, low.stdout.count("\n")), (1, 1))
        env["HERMES_DISK_LOW_GIB"] = "0.000001"
        ok = subprocess.run([sys.executable, str(WATCH)], env=env, capture_output=True, text=True)
        self.assertEqual((ok.returncode, ok.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
