import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import disk_cleanup as dc  # noqa: E402
import registry as reg  # noqa: E402

OLD = 10 * 3600  # seconds older than the 2 h bar


def make(root, name, age_s=OLD, files=("a.bin",)):
    d = Path(root) / name
    d.mkdir(parents=True)
    for f in files:
        (d / f).write_text("x" * 2048)
    t = time.time() - age_s
    for p in [*d.iterdir(), d]:
        os.utime(p, (t, t))
    return d


def runs_cat(root, **extra):
    c = {
        "id": "runs",
        "label": "Run folders",
        "why": "left behind by a test runner",
        "policy": "auto",
        "clean": True,
        "kind": "age_dirs",
        "roots": [str(root)],
        "name_glob": "run-*",
        "min_age_hours": 2,
        "emergency_age_hours": 0.25,
        "busy_process": ["worker"],
        "busy_age_hours": 6,
        "keep_newest": 1,
        "protected": ["run-keep"],
    }
    c.update(extra)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.d = Path(self.tmp.name)
        self.root = self.d / "root"
        self.root.mkdir()
        os.environ["OPSCENTER_STATE_DIR"] = str(self.d / "state")
        self.procs = ["/bin/zsh", "python3 something.py"]
        self.cwds = []
        self.used = 50.0
        patches = [
            mock.patch.object(dc, "process_commands", lambda: list(self.procs)),
            mock.patch.object(dc, "process_cwds", lambda: list(self.cwds)),
            mock.patch.object(
                dc,
                "usage",
                lambda cfg: {
                    "total_gb": 500.0,
                    "free_gb": 500 - self.used * 5,
                    "used_pct": self.used,
                },
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.environ.pop, "OPSCENTER_STATE_DIR", None)

    def cfg(self, *cats, **extra):
        return dc.load_config({"categories": list(cats) or [runs_cat(self.root)], **extra})


class Config(Base):
    def test_a_root_that_is_the_filesystem_root_or_home_is_refused(self):
        for bad in ("/", os.path.expanduser("~"), os.path.dirname(os.path.expanduser("~"))):
            with self.assertRaises(dc.DiskError, msg=bad):
                self.cfg(runs_cat(self.root, roots=[bad]))

    def test_bad_shapes_are_a_500_with_a_reason(self):
        for raw in (
            [],
            {"categories": []},
            {"categories": [{"id": "Bad Id"}]},
            {"categories": [runs_cat(self.root, policy="always")]},
            {"categories": [runs_cat(self.root), runs_cat(self.root)]},
            {"categories": [runs_cat(self.root, roots=["relative/path"])]},
            {"categories": [runs_cat(self.root, max_items=0)]},
            {"categories": [runs_cat(self.root)], "pressure_pct": 90, "emergency_pct": 80},
            {"categories": [{"id": "c", "kind": "cache_dirs", "entries": []}]},
        ):
            with self.assertRaises(dc.DiskError) as e:
                dc.load_config(raw)
            self.assertEqual(e.exception.status, 500)

    def test_clean_is_off_unless_the_config_approves_it(self):
        cfg = self.cfg({k: v for k, v in runs_cat(self.root).items() if k != "clean"})
        self.assertFalse(cfg["categories"][0]["clean"])


class Scan(Base):
    def test_only_old_unprotected_matching_folders_are_eligible(self):
        make(self.root, "run-old")
        make(self.root, "run-young", age_s=600)
        make(self.root, "run-keep")
        make(self.root, "other-old")
        (self.root / "run-link").symlink_to(self.root / "run-old")
        (self.root / "run-file").write_text("x")
        out = dc.scan(self.cfg())
        items = {i["name"]: i for i in out["categories"][0]["items"]}
        self.assertEqual(sorted(items), ["run-keep", "run-old", "run-young"])
        self.assertTrue(items["run-old"]["ok"])
        self.assertFalse(items["run-young"]["ok"])
        self.assertEqual(items["run-keep"]["note"], "kept: protected")
        self.assertEqual(out["categories"][0]["eligible"], 1)
        self.assertTrue(json.loads(dc.state_file().read_text())["checked_utc"])

    def test_a_git_checkout_and_a_working_process_keep_a_folder(self):
        make(self.root, "run-git", files=(".git",))
        make(self.root, "run-busy")
        self.cwds = [str(self.root / "run-busy" / "sub")]
        items = {i["name"]: i for i in dc.scan(self.cfg())["categories"][0]["items"]}
        self.assertIn("git checkout", items["run-git"]["note"])
        self.assertIn("working in it", items["run-busy"]["note"])
        self.assertEqual(sum(i["ok"] for i in items.values()), 0)

    def test_a_busy_process_raises_the_bar_and_keeps_the_newest(self):
        make(self.root, "run-a", age_s=4 * 3600)
        make(self.root, "run-b", age_s=8 * 3600)
        make(self.root, "run-c", age_s=9 * 3600)
        self.assertEqual(dc.scan(self.cfg())["categories"][0]["eligible"], 3)
        self.procs.append("/usr/bin/worker --serve")
        items = {i["name"]: i for i in dc.scan(self.cfg())["categories"][0]["items"]}
        self.assertFalse(items["run-a"]["ok"])  # under the busy bar of 6 h
        self.assertTrue(items["run-b"]["ok"])
        self.assertTrue(items["run-c"]["ok"])

    def test_the_newest_stay_while_the_busy_process_runs(self):
        make(self.root, "run-a", age_s=8 * 3600)
        make(self.root, "run-b", age_s=9 * 3600)
        self.procs.append("/usr/bin/worker --serve")
        items = {i["name"]: i for i in dc.scan(self.cfg())["categories"][0]["items"]}
        self.assertFalse(items["run-a"]["ok"])
        self.assertIn("newest", items["run-a"]["note"])
        self.assertTrue(items["run-b"]["ok"])

    def test_the_emergency_line_lowers_the_bar(self):
        make(self.root, "run-a", age_s=3600)
        make(self.root, "run-b", age_s=3 * 3600)
        self.assertEqual(dc.scan(self.cfg())["categories"][0]["eligible"], 1)
        self.used = 96
        self.assertEqual(dc.scan(self.cfg())["categories"][0]["eligible"], 2)

    def test_an_unreadable_process_list_refuses_the_scan(self):
        make(self.root, "run-old")
        with (
            mock.patch.object(dc, "process_commands", side_effect=OSError("no ps")),
            self.assertRaises(OSError),
        ):
            dc.scan(self.cfg())

    def test_a_missing_root_is_an_empty_category_not_an_error(self):
        out = dc.scan(self.cfg(runs_cat(self.d / "nowhere")))
        self.assertEqual(out["categories"][0]["items"], [])

    def test_the_map_sizes_the_children_of_the_map_roots(self):
        make(self.root, "big", files=("f1", "f2"))
        out = dc.scan(self.cfg(map_roots=[{"path": str(self.root), "hint": "h"}]), with_map=True)
        self.assertEqual([e["name"] for e in out["map"]["entries"]], ["big"])
        self.assertEqual(out["map"]["entries"][0]["hint"], "h")


class Clean(Base):
    def test_a_dry_run_lists_and_removes_nothing(self):
        d = make(self.root, "run-old")
        out = dc.clean(self.cfg(), ["runs"])
        self.assertTrue(out["dry_run"])
        self.assertEqual([r["ok"] for r in out["results"]], [None])
        self.assertTrue(d.exists())
        self.assertIsNone(dc.read_state()["last_clean"])

    def test_a_real_clean_removes_reads_back_and_records_the_run(self):
        old, young = make(self.root, "run-old"), make(self.root, "run-young", age_s=60)
        out = dc.clean(self.cfg(), ["runs"], dry_run=False)
        self.assertEqual([r["ok"] for r in out["results"]], [True])
        self.assertIn("read back", out["results"][0]["message"])
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())
        self.assertEqual(out["after"], [{"id": "runs", "eligible": 0}])
        self.assertEqual(dc.read_state()["last_clean"]["removed"], 1)

    def test_a_category_the_config_did_not_approve_is_refused(self):
        d = make(self.root, "run-old")
        cfg = self.cfg(runs_cat(self.root, clean=False))
        with self.assertRaises(dc.DiskError) as e:
            dc.clean(cfg, ["runs"], dry_run=False)
        self.assertEqual(e.exception.status, 403)
        self.assertTrue(d.exists())

    def test_an_unknown_category_and_a_bad_list_are_400(self):
        for cats in (["nope"], "runs", [1]):
            with self.assertRaises(dc.DiskError) as e:
                dc.clean(self.cfg(), cats)
            self.assertEqual(e.exception.status, 400)

    def test_an_item_touched_after_the_scan_stays(self):
        d = make(self.root, "run-old")
        calls = {"n": 0}

        def procs():
            calls["n"] += 1
            if calls["n"] == 2:  # the live re-check right before the delete
                os.utime(d, None)
            return list(self.procs)

        with mock.patch.object(dc, "process_commands", procs):
            out = dc.clean(self.cfg(), ["runs"], dry_run=False)
        self.assertEqual([r["ok"] for r in out["results"]], [False])
        self.assertIn("kept:", out["results"][0]["message"])
        self.assertTrue(d.exists())

    def test_over_the_cap_removes_none_and_names_them(self):
        for n in "abc":
            make(self.root, f"run-{n}")
        with self.assertRaises(dc.OverCap) as e:
            dc.clean(self.cfg(runs_cat(self.root, max_items=2)), ["runs"], dry_run=False)
        self.assertEqual(len(e.exception.rows), 3)
        self.assertEqual(e.exception.status, 409)
        self.assertEqual(len(list(self.root.iterdir())), 3)

    def test_an_unreadable_process_list_refuses_a_real_clean(self):
        d = make(self.root, "run-old")
        with (
            mock.patch.object(dc, "process_commands", side_effect=OSError("no ps")),
            self.assertRaises(OSError),
        ):
            dc.clean(self.cfg(), ["runs"], dry_run=False)
        self.assertTrue(d.exists())

    def test_a_path_outside_its_root_is_refused_at_the_delete(self):
        outside = make(self.d, "elsewhere")
        item = {"path": str(outside), "root": str(self.root), "name": "x"}
        row = {"category": "runs", "name": "x", "path": str(outside), "mb": 0}
        out = dc._delete(self.cfg()["categories"][0], item, row, dc.now_utc(), False)
        self.assertFalse(out["ok"])
        self.assertTrue(outside.exists())

    def test_a_symlink_is_never_followed(self):
        target = make(self.d, "precious")
        (self.root / "run-link").symlink_to(target)
        dc.clean(self.cfg(), ["runs"], dry_run=False)
        self.assertTrue((target / "a.bin").exists())

    def test_the_auto_policy_runs_auto_always_and_pressure_only_under_pressure(self):
        cache = self.d / "cache"
        cache.mkdir()
        (cache / "blob").write_text("x" * 100)
        caches = {
            "id": "caches",
            "policy": "pressure",
            "clean": True,
            "kind": "cache_dirs",
            "entries": [{"id": "tool-a", "path": str(cache), "processes": ["tool-a"]}],
        }
        old = make(self.root, "run-old")
        cfg = self.cfg(runs_cat(self.root), caches)
        dc.clean(cfg, auto=True, dry_run=False)
        self.assertFalse(old.exists())
        self.assertTrue((cache / "blob").exists())
        self.used = 86
        out = dc.clean(cfg, auto=True, dry_run=False)
        self.assertEqual([r["category"] for r in out["results"]], ["caches"])
        self.assertTrue(cache.is_dir())  # the folder stays, its contents go
        self.assertEqual(list(cache.iterdir()), [])

    def test_a_cache_in_use_by_its_tool_stays(self):
        cache = self.d / "cache"
        cache.mkdir()
        (cache / "blob").write_text("x")
        caches = {
            "id": "caches",
            "policy": "manual",
            "clean": True,
            "kind": "cache_dirs",
            "entries": [{"id": "tool-a", "path": str(cache), "processes": ["tool-a"]}],
        }
        self.procs.append("/usr/bin/tool-a run")
        out = dc.clean(self.cfg(caches), ["caches"], dry_run=False)
        self.assertEqual(out["results"], [])
        self.assertTrue((cache / "blob").exists())

    def test_two_runs_at_once_refuse_the_second(self):
        fh = dc._lock()
        try:
            with self.assertRaises(dc.DiskError) as e:
                dc.scan(self.cfg())
            self.assertEqual(e.exception.status, 409)
        finally:
            fh.close()


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.file = self.d / "disk.json"
        self.file.write_text(json.dumps({"categories": [runs_cat(self.root)]}))
        os.environ["OPSCENTER_DISK_CONFIG"] = str(self.file)
        self.addCleanup(os.environ.pop, "OPSCENTER_DISK_CONFIG", None)

    def call(self, name, body=None, headers=None, provider=None):
        r = reg.Registry()
        dc.register(r, provider)
        handler = next(x.handler for x in r.routes if x.name == name)
        method = "GET" if name == "disk.get" else "POST"
        return handler(reg.Request(method, "/x", body=body, headers=headers or {}))

    def test_the_routes_are_exactly_these_three(self):
        r = reg.Registry()
        dc.register(r, None)
        self.assertEqual(
            {(x.method, x.path) for x in r.routes},
            {("GET", "/api/disk"), ("POST", "/api/disk/scan"), ("POST", "/api/disk/clean")},
        )

    def test_get_and_scan_answer_and_a_clean_defaults_to_a_dry_run(self):
        d = make(self.root, "run-old")
        self.assertIsNone(self.call("disk.get")["checked_utc"])
        self.assertEqual(self.call("disk.scan", {})["categories"][0]["eligible"], 1)
        out = self.call("disk.clean", {"categories": ["runs"]})
        self.assertTrue(out["dry_run"])
        self.assertTrue(d.exists())

    def test_a_real_clean_needs_the_typed_confirm_naming_the_categories(self):
        d = make(self.root, "run-old")
        for body in (
            {"categories": ["runs"], "dry_run": False},
            {"categories": ["runs"], "dry_run": False, "confirm": "yes"},
            {"categories": [], "dry_run": False, "confirm": ""},
            {"dry_run": False, "confirm": "runs"},
        ):
            status, out = self.call("disk.clean", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", out)
        self.assertTrue(d.exists())
        out = self.call("disk.clean", {"categories": ["runs"], "dry_run": False, "confirm": "runs"})
        self.assertFalse(out["dry_run"])
        self.assertFalse(d.exists())

    def test_a_forwarded_request_may_not_clean_but_may_read(self):
        make(self.root, "run-old")
        status, out = self.call(
            "disk.clean", {"categories": ["runs"]}, headers={"X-Forwarded-For": "10.0.0.9"}
        )
        self.assertEqual(status, 403)
        self.assertEqual(
            self.call("disk.get", headers={"X-Forwarded-For": "10.0.0.9"})["categories"], []
        )

    def test_a_provider_with_authorize_decides_and_the_null_default_refuses(self):
        root = self.root

        class P:
            def authorize(self, headers, action, key=None):
                return "me" if headers.get("X-User") == "me" else None

            def config(self):
                return {"categories": [runs_cat(root)]}

        for name, body in (
            ("disk.get", None),
            ("disk.scan", {}),
            ("disk.clean", {"categories": ["runs"]}),
        ):
            status, out = self.call(name, body, provider=P())
            self.assertEqual(status, 403, name)
        self.assertEqual(
            self.call("disk.get", headers={"X-User": "me"}, provider=P())["categories"], []
        )

    def test_over_the_cap_is_a_409_pair_with_the_rows(self):
        for n in "abc":
            make(self.root, f"run-{n}")
        self.file.write_text(json.dumps({"categories": [runs_cat(self.root, max_items=1)]}))
        status, out = self.call(
            "disk.clean", {"categories": ["runs"], "dry_run": False, "confirm": "runs"}
        )
        self.assertEqual((status, out["cap"], len(out["rows"])), (409, 1, 3))

    def test_a_broken_config_is_a_500_pair_and_no_config_a_404(self):
        self.file.write_text("{not json")
        self.assertEqual(self.call("disk.get")[0], 500)
        os.environ.pop("OPSCENTER_DISK_CONFIG")
        self.assertEqual(self.call("disk.get")[0], 404)

    def test_the_provider_form_serves_its_config(self):
        os.environ.pop("OPSCENTER_DISK_CONFIG")
        root = self.root
        make(root, "run-old")

        class P:
            def config(self):
                return {"categories": [runs_cat(root)]}

        self.assertEqual(self.call("disk.scan", {}, provider=P())["categories"][0]["eligible"], 1)


class Cli(Base):
    def test_the_command_line_runs_the_cron_policy(self):
        d = make(self.root, "run-old")
        f = self.d / "disk.json"
        f.write_text(json.dumps({"categories": [runs_cat(self.root)]}))
        self.assertEqual(dc.main(["--config", str(f), "clean", "--auto", "--dry-run"]), 0)
        self.assertTrue(d.exists())
        self.assertEqual(dc.main(["--config", str(f), "clean", "--auto"]), 0)
        self.assertFalse(d.exists())
        self.assertEqual(dc.main(["--config", str(f), "clean"]), 1)


if __name__ == "__main__":
    unittest.main()
