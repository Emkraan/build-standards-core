"""gh_cache tests: conditional reads, pagination, the rate limit hold, the disk store and immutable reads.

Purpose: Every test uses a fake gh (gh_cache_testkit.FakeGh) behind gh_cache._run or a scratch shim binary.
Nothing here reaches GitHub and nothing writes to the live cache directory.
Run: python3 -m unittest gh_cache_test
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gh_cache as gc  # noqa: E402
import gh_cache_testkit as kit  # noqa: E402
from gh_cache_testkit import FakeGh, reply  # noqa: E402

P = "repos/o/r/pulls/5/files?per_page=100"
Q = "repos/o/r/pulls/6/files?per_page=100"


class MyError(Exception):
    def __init__(self, msg, code=502):
        super().__init__(msg)
        self.code = code


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gh-cache-test-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "cache"
        self.saved = (
            gc._run,
            gc._now,
            gc.ETAG_MAX_ENTRIES,
            gc.IMMUTABLE_MAX_ENTRIES,
            gc.MEMORY_MAX_BYTES,
        )
        gc.configure(None)
        gc.reset()
        self.fake = FakeGh()
        gc._run = self.fake
        self.clock = [1_000_000.0]
        gc._now = lambda: self.clock[0]
        self.addCleanup(self.restore)

    def restore(self):
        gc._run, gc._now, gc.ETAG_MAX_ENTRIES, gc.IMMUTABLE_MAX_ENTRIES, gc.MEMORY_MAX_BYTES = (
            self.saved
        )
        gc.configure(None)
        gc.reset()

    def new_process(self):
        """What a restart does to the cache: memory gone, the directory stays."""
        gc.reset()

    def read(self, path=P, **kw):
        return gc.conditional_get(path, gh="/fake/gh", **kw)


class ConditionalReads(Base):
    def test_first_read_is_unconditional_and_keeps_the_etag(self):
        self.fake.set(P, [{"filename": "a"}], etag='W/"a"')
        self.assertEqual(self.read(), [{"filename": "a"}])
        self.assertEqual(self.fake.log, [(P, None, "200")])
        self.assertEqual(self.fake.res[P]["etag"], 'W/"a"')

    def test_an_unchanged_read_sends_the_etag_replays_and_is_not_charged(self):
        self.fake.set(P, [{"filename": "a"}], etag='W/"a"')
        self.read()
        again = self.read()
        self.assertEqual(again, [{"filename": "a"}])
        self.assertEqual(self.fake.log[1], (P, 'W/"a"', "304"))
        self.assertEqual(self.fake.charged(), 1)

    def test_argv_is_gh_api_include_with_the_conditional_header(self):
        seen = []
        inner = self.fake

        def spy(argv, **kw):
            seen.append(argv)
            return inner(argv, **kw)

        gc._run = spy
        self.fake.set(P, [1], etag='W/"a"')
        self.read()
        self.read()
        self.assertEqual(seen[0], ["/fake/gh", "api", "-i", P])
        self.assertEqual(seen[1], ["/fake/gh", "api", "-i", "-H", 'If-None-Match: W/"a"', P])

    def test_a_changed_resource_replaces_the_cache_and_the_etag(self):
        self.fake.set(P, [1])
        self.read()
        self.fake.set(P, [1, 2])
        self.assertEqual(self.read(), [1, 2])
        self.assertEqual(self.read(), [1, 2])
        self.assertEqual(self.fake.statuses(), ["200", "200", "304"])
        self.assertEqual(self.fake.log[2][1], self.fake.res[P]["etag"])

    def test_a_replay_is_a_copy_the_caller_cannot_change(self):
        self.fake.set(P, [{"filename": "a"}])
        self.read()[0]["filename"] = "mutated"
        self.assertEqual(self.read()[0]["filename"], "a")
        self.assertEqual(self.read()[0]["filename"], "a")

    def test_an_error_keeps_the_last_good_value_and_never_reads_as_empty(self):
        self.fake.set(P, [1, 2])
        self.read()
        self.fake.queue(P, reply(500, stderr="gh: Server Error (HTTP 500)"))
        with self.assertRaises(gc.GhCacheError) as cm:
            self.read()
        self.assertEqual(cm.exception.status, 500)
        self.assertFalse(cm.exception.rate_limited)
        self.assertEqual(self.read(), [1, 2])
        self.assertEqual(self.fake.statuses(), ["200", "500", "304"])

    def test_a_304_with_nothing_cached_is_an_error_not_an_empty_list(self):
        self.fake.queue(P, reply(304))
        with self.assertRaises(gc.GhCacheError):
            self.read()

    def test_a_malformed_body_is_an_error_and_is_not_cached(self):
        self.fake.queue(P, reply(200, etag='W/"x"', body="not json"))
        with self.assertRaises(gc.GhCacheError):
            self.read()
        self.fake.set(P, [1])
        self.read()
        self.assertIsNone(self.fake.log[1][1], "the bad answer left no etag behind")

    def test_a_200_with_a_nonzero_exit_is_an_error(self):
        self.fake.queue(P, reply(200, etag='W/"x"', body=[1], rc=1))
        with self.assertRaises(gc.GhCacheError):
            self.read()

    def test_no_etag_means_the_next_read_is_unconditional(self):
        self.fake.set(P, [1], etag=None)
        self.read()
        self.read()
        self.assertEqual([i for _, i, _ in self.fake.log], [None, None])
        self.assertEqual(self.fake.statuses(), ["200", "200"])

    def test_an_etag_that_disappears_drops_the_entry(self):
        self.fake.set(P, [1])
        self.read()
        self.fake.set(P, [1, 2], etag=None)
        self.read()
        self.read()
        self.assertIsNone(self.fake.log[2][1])

    def test_each_path_has_its_own_etag(self):
        self.fake.set(P, ["p"])
        self.fake.set(Q, ["q"])
        self.read(P)
        self.read(Q)
        self.read(P)
        self.read(Q)
        self.assertEqual(self.fake.log[2], (P, self.fake.res[P]["etag"], "304"))
        self.assertEqual(self.fake.log[3], (Q, self.fake.res[Q]["etag"], "304"))
        self.assertNotEqual(self.fake.res[P]["etag"], self.fake.res[Q]["etag"])

    def test_a_404_is_an_error_with_the_status_and_drops_the_entry(self):
        self.fake.set(P, [1])
        self.read()
        self.fake.queue(
            P, reply(404, body={"message": "Not Found"}, stderr="gh: Not Found (HTTP 404)")
        )
        with self.assertRaises(gc.GhCacheError) as cm:
            self.read()
        self.assertEqual(cm.exception.status, 404)
        self.read()
        self.assertIsNone(self.fake.log[-1][1], "a gone resource must not replay its old body")

    def test_fresh_sends_no_validator_and_still_stores_the_answer(self):
        self.fake.set(P, [1])
        self.read()
        self.read(fresh=True)
        self.assertIsNone(self.fake.log[1][1])
        self.read()
        self.assertEqual(self.fake.statuses(), ["200", "200", "304"])

    def test_the_error_class_is_the_callers(self):
        self.fake.queue(P, reply(500, stderr="gh: boom"))
        with self.assertRaises(MyError) as cm:
            self.read(error=MyError)
        self.assertEqual(cm.exception.code, 502)

    def test_a_gh_that_cannot_run_is_an_error(self):
        def boom(argv, **kw):
            raise FileNotFoundError("no gh")

        gc._run = boom
        with self.assertRaises(gc.GhCacheError):
            self.read()

        def slow(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1)

        gc._run = slow
        with self.assertRaises(MyError):
            self.read(error=MyError)

    def test_a_body_over_the_cap_is_returned_but_never_kept(self):
        saved = gc.MAX_BODY_BYTES
        gc.MAX_BODY_BYTES = 10
        self.addCleanup(setattr, gc, "MAX_BODY_BYTES", saved)
        self.fake.set(P, ["x" * 50])
        self.assertEqual(self.read(), ["x" * 50])
        self.read()
        self.assertEqual(self.fake.statuses(), ["200", "200"])


class Pagination(Base):
    def pages(self, n, per=2):
        """n pages of per items. Page k is the path with &page=k."""
        for k in range(1, n + 1):
            path = gc._page_path(P, k)
            self.fake.set(path, [{"filename": f"f{k}-{i}"} for i in range(per)], more=k < n)

    def test_every_page_is_read_and_joined_in_order(self):
        self.pages(3)
        got = gc.paginated_get(P, gh="/fake/gh")
        self.assertEqual(
            [x["filename"] for x in got], ["f1-0", "f1-1", "f2-0", "f2-1", "f3-0", "f3-1"]
        )
        self.assertEqual(self.fake.paths(), [P, P + "&page=2", P + "&page=3"])

    def test_an_unchanged_list_costs_no_charged_call(self):
        self.pages(3)
        gc.paginated_get(P, gh="/fake/gh")
        self.fake.clear_log()
        again = gc.paginated_get(P, gh="/fake/gh")
        self.assertEqual(len(again), 6)
        self.assertEqual(self.fake.statuses(), ["304", "304", "304"])
        self.assertEqual(self.fake.charged(), 0)

    def test_a_new_item_on_the_last_page_charges_only_that_page(self):
        self.pages(3)
        gc.paginated_get(P, gh="/fake/gh")
        self.fake.clear_log()
        self.fake.set(
            P + "&page=3",
            [{"filename": "f3-0"}, {"filename": "f3-1"}, {"filename": "new"}],
            more=False,
        )
        got = gc.paginated_get(P, gh="/fake/gh")
        self.assertEqual(got[-1]["filename"], "new")
        self.assertEqual(self.fake.statuses(), ["304", "304", "200"])
        self.assertEqual(self.fake.charged(), 1)

    def test_a_full_last_page_is_read_unconditionally_because_a_page_2_may_have_appeared(self):
        full = [{"filename": f"f{i}"} for i in range(gc.PAGE_SIZE)]
        self.fake.set(P, full)  # exactly 100 items, no next link, the etag of the body
        self.assertEqual(len(gc.paginated_get(P, gh="/fake/gh")), 100)
        self.fake.set(
            P, full, more=True
        )  # the 101st item arrived: same page 1 body, a next link now
        self.fake.set(P + "&page=2", [{"filename": "f100"}])
        self.fake.clear_log()
        got = gc.paginated_get(P, gh="/fake/gh")
        self.assertEqual(len(got), 101)
        self.assertIsNone(self.fake.log[0][1], "no validator was sent for a full last page")

    def test_a_failing_page_is_an_error_never_a_short_list(self):
        self.pages(3)
        gc.paginated_get(P, gh="/fake/gh")
        self.fake.queue(P + "&page=2", reply(500, stderr="gh: Server Error (HTTP 500)"))
        with self.assertRaises(gc.GhCacheError):
            gc.paginated_get(P, gh="/fake/gh")
        self.assertEqual(len(gc.paginated_get(P, gh="/fake/gh")), 6)

    def test_a_page_that_is_not_a_list_is_an_error(self):
        self.fake.set(P, {"message": "x"})
        with self.assertRaises(gc.GhCacheError):
            gc.paginated_get(P, gh="/fake/gh")

    def test_a_list_past_max_pages_is_an_error_not_a_truncation(self):
        self.pages(5)
        with self.assertRaises(gc.GhCacheError):
            gc.paginated_get(P, gh="/fake/gh", max_pages=3)

    def test_a_path_without_a_query_gets_a_question_mark(self):
        self.assertEqual(gc._page_path("repos/o/r/x", 2), "repos/o/r/x?page=2")
        self.assertEqual(
            gc._page_path("repos/o/r/x?per_page=100", 2), "repos/o/r/x?per_page=100&page=2"
        )


class Persistence(Base):
    def setUp(self):
        super().setUp()
        gc.configure(self.dir)

    def test_the_cache_survives_a_new_process(self):
        self.fake.set(P, [{"filename": "a"}])
        self.read()
        self.new_process()
        self.assertEqual(self.read(), [{"filename": "a"}])
        self.assertEqual(self.fake.statuses(), ["200", "304"])
        self.assertEqual(self.fake.log[1][1], self.fake.res[P]["etag"])

    def test_it_survives_a_real_second_process(self):
        shim = Path(self.tmp.name) / "gh"
        shim.write_text(
            f"#!{sys.executable}\nimport sys\nargs = sys.argv[1:]\n"
            "inm = args[args.index('-H') + 1] if '-H' in args else ''\n"
            "if inm == 'If-None-Match: W/\"s\"':\n    sys.stdout.write('HTTP/2.0 304 Not Modified\\r\\n\\r\\n')\n    sys.exit(1)\n"
            "sys.stdout.write('HTTP/2.0 200 OK\\r\\nEtag: W/\"s\"\\r\\n\\r\\n[7]')\n"
        )
        shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
        code = (
            f"import sys\nsys.path.insert(0, {os.path.dirname(os.path.abspath(__file__))!r})\nimport gh_cache as g\ng.configure({str(self.dir)!r})\n"
            f"print(g.conditional_get('repos/o/r/z', gh={str(shim)!r}), g.stats()['http_200'], g.stats()['http_304'])"
        )
        runs = [
            subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
            for _ in range(2)
        ]
        self.assertEqual([r.returncode for r in runs], [0, 0], [r.stderr for r in runs])
        outs = [r.stdout.strip() for r in runs]
        self.assertEqual(outs, ["[7] 1 0", "[7] 0 1"])

    def test_files_are_mode_0600_in_a_0700_directory(self):
        self.fake.set(P, [1])
        self.read()
        files = list((self.dir / "etag").glob("*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.dir / "etag").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        self.assertEqual([p for p in (self.dir / "etag").iterdir() if p.name.endswith(".tmp")], [])

    def test_a_corrupt_or_foreign_file_is_a_miss_and_is_removed(self):
        self.fake.set(P, [1])
        self.read()
        f = next((self.dir / "etag").glob("*.json"))
        for junk in (
            "garbage",
            '{"v":1,"kind":"etag","key":"other","at":1,"etag":"e","next":false}\n[1]',
            "",
        ):
            f.write_text(junk)
            self.new_process()
            self.read()
            self.assertIsNone(self.fake.log[-1][1], junk)
            f = next((self.dir / "etag").glob("*.json"))

    def test_a_truncated_body_in_the_file_is_a_miss(self):
        self.fake.set(P, [1, 2, 3])
        self.read()
        f = next((self.dir / "etag").glob("*.json"))
        f.write_text(f.read_text()[:-3])
        self.new_process()
        self.read()
        self.assertIsNone(self.fake.log[-1][1])

    def test_an_entry_unused_for_a_day_is_not_replayed(self):
        self.fake.set(P, [1])
        self.read()
        self.new_process()
        self.clock[0] += gc.ETAG_MAX_AGE_S + 1
        self.read()
        self.assertIsNone(self.fake.log[-1][1])

    def test_prune_removes_old_files_and_keeps_young_ones(self):
        self.fake.set(P, [1])
        self.fake.set(Q, [2])
        self.read(P)
        old = next((self.dir / "etag").glob("*.json"))
        self.read(Q)
        young = [p for p in (self.dir / "etag").glob("*.json") if p != old][0]
        now = 2_000_000_000.0
        os.utime(old, (now - gc.ETAG_MAX_AGE_S - 100, now - gc.ETAG_MAX_AGE_S - 100))
        os.utime(young, (now - 60, now - 60))
        self.clock[0] = now
        gc.prune()
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())

    def test_the_file_count_is_capped_and_the_oldest_go_first(self):
        gc.ETAG_MAX_ENTRIES = 3
        for i in range(6):
            self.fake.set(f"repos/o/r/{i}", [i])
            self.clock[0] += 1
            gc.conditional_get(f"repos/o/r/{i}", gh="/fake/gh")
            files = sorted((self.dir / "etag").glob("*.json"), key=lambda p: p.stat().st_mtime)
            for n, p in enumerate(
                files
            ):  # a distinct mtime per write so the order is the write order
                os.utime(p, (self.clock[0] - len(files) + n, self.clock[0] - len(files) + n))
        gc.prune()
        self.assertLessEqual(len(list((self.dir / "etag").glob("*.json"))), 3)
        self.assertLessEqual(len(gc._mem["etag"]), 3)
        self.assertEqual(sorted(gc._mem["etag"]), sorted(gc._mem["etag"]))
        self.assertIn("repos/o/r/5", gc._mem["etag"], "the newest entry stays")
        self.assertNotIn("repos/o/r/0", gc._mem["etag"], "the oldest entry goes first")

    def test_the_memory_is_bounded_by_bytes(self):
        gc.MEMORY_MAX_BYTES = 200
        for i in range(8):
            self.fake.set(f"repos/o/r/{i}", ["x" * 60])
            gc.conditional_get(f"repos/o/r/{i}", gh="/fake/gh")
        self.assertLessEqual(gc._mem_bytes["etag"], 200)
        self.assertLess(len(gc._mem["etag"]), 8)

    def test_a_replayed_entry_is_written_back_at_most_hourly(self):
        writes = []
        real = gc._write_atomic
        gc._write_atomic = lambda path, data: (writes.append(path), real(path, data))[1]
        self.addCleanup(setattr, gc, "_write_atomic", real)
        self.fake.set(P, [1])
        self.read()
        self.assertEqual(len(writes), 1)
        for _ in range(5):
            self.clock[0] += 300
            self.read()
        self.assertEqual(len(writes), 1, "five quiet replays inside an hour wrote nothing")
        self.clock[0] += 3600
        self.read()
        self.assertEqual(len(writes), 2)

    def test_a_cache_that_cannot_write_still_reads(self):
        self.dir.parent.mkdir(exist_ok=True)
        self.dir.write_text("a file where the directory should be")
        self.fake.set(P, [1])
        self.assertEqual(self.read(), [1])
        self.assertEqual(self.read(), [1])
        self.assertGreater(gc.stats()["write_errors"], 0)
        self.assertEqual(self.fake.statuses(), ["200", "304"])


class Parallel(Base):
    def test_threads_reading_one_path_make_one_call(self):
        self.fake.set(P, [1])
        self.fake.delay = 0.05
        out = []

        def work():
            out.append(self.read())

        ts = [threading.Thread(target=work) for _ in range(12)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(out, [[1]] * 12)
        self.assertEqual(self.fake.charged(), 1)
        self.assertLessEqual(
            len(self.fake.log), 1 + 0, "the waiting threads reused the leader's read"
        )

    def test_threads_reading_different_paths_all_persist(self):
        gc.configure(self.dir)
        paths = [f"repos/o/r/p{i}" for i in range(16)]
        for p in paths:
            self.fake.set(p, [p])
        self.fake.delay = 0.01
        ts = [
            threading.Thread(target=gc.conditional_get, args=(p,), kwargs={"gh": "/fake/gh"})
            for p in paths
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(list((self.dir / "etag").glob("*.json"))), 16)
        self.new_process()
        self.fake.clear_log()
        for p in paths:
            self.assertEqual(gc.conditional_get(p, gh="/fake/gh"), [p])
        self.assertEqual(set(self.fake.statuses()), {"304"})

    def test_a_thread_that_waited_on_a_failed_read_tries_for_itself(self):
        self.fake.set(P, [1])
        self.fake.delay = 0.05
        self.fake.queue(P, reply(500, stderr="gh: boom"))
        results = []

        def work():
            try:
                results.append(self.read())
            except gc.GhCacheError:
                results.append("error")

        ts = [threading.Thread(target=work) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertIn("error", results)
        self.assertIn([1], results)


# The shape of a real rate limit answer, captured from `gh api -i` (ids replaced).
LIMIT_HEADERS = {
    "X-Ratelimit-Limit": "5000",
    "X-Ratelimit-Remaining": "0",
    "X-Ratelimit-Reset": "1000600",
}


def limit_reply(code=403, headers=None):
    return reply(
        code,
        body={"message": "API rate limit exceeded for user ID 1."},
        headers=headers if headers is not None else LIMIT_HEADERS,
        stderr=f"gh: API rate limit exceeded for user ID 1. (HTTP {code})",
    )


class RateLimit(Base):
    def test_a_rate_limit_raises_the_callers_error_flagged_and_is_not_cached(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(MyError) as cm:
            self.read(error=MyError)
        self.assertTrue(gc.is_rate_limited(cm.exception))
        self.assertEqual(cm.exception.status, 403)
        self.assertEqual(gc._mem["etag"], {}, "a failure is never cached")

    def test_with_no_error_class_it_is_RateLimited_a_RuntimeError(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited) as cm:
            self.read()
        self.assertIsInstance(cm.exception, RuntimeError)

    def test_the_hold_runs_until_the_reset_and_starts_no_process(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read()
        st = gc.hold_state()
        self.assertTrue(st["held"])
        self.assertEqual(st["until"], 1_000_600 + 2)
        self.fake.set(P, [1])
        calls = len(self.fake.log)
        for path in (P, Q):
            with self.assertRaises(gc.RateLimited):
                self.read(path)
        self.assertEqual(len(self.fake.log), calls, "no gh call is made into an empty budget")
        self.assertEqual(gc.stats()["held"], 2)

    def test_the_hold_ends_at_the_reset_and_the_next_read_goes_out(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.clock[0] = 1_000_603
        self.fake.set(P, [1])
        self.assertEqual(self.read(), [1])
        self.assertFalse(gc.hold_state()["held"])

    def test_a_429_secondary_limit_uses_retry_after(self):
        self.fake.queue(P, limit_reply(429, {"Retry-After": "90"}))
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.assertEqual(gc.hold_state()["until"], self.clock[0] + 90)

    def test_a_limit_with_no_headers_holds_for_the_default(self):
        self.fake.queue(P, limit_reply(headers={}))
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.assertEqual(gc.hold_state()["until"], self.clock[0] + gc.HOLD_DEFAULT_S)

    def test_the_hold_is_clamped(self):
        self.fake.queue(P, limit_reply(headers={"Retry-After": "999999"}))
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.assertEqual(gc.hold_state()["until"], self.clock[0] + gc.HOLD_MAX_S)

    def test_a_403_that_is_not_a_rate_limit_is_an_error_without_a_hold(self):
        self.fake.queue(
            P,
            reply(
                403,
                body={"message": "Resource not accessible"},
                stderr="gh: Resource not accessible (HTTP 403)",
            ),
        )
        with self.assertRaises(gc.GhCacheError) as cm:
            self.read()
        self.assertFalse(gc.is_rate_limited(cm.exception))
        self.assertFalse(gc.hold_state()["held"])

    def test_the_last_good_value_is_kept_and_served_when_the_caller_allows_stale(self):
        self.fake.set(P, [1, 2])
        self.read()
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.assertEqual(
            self.read(allow_stale=True), [1, 2], "during the hold the last good value serves"
        )
        self.assertEqual(self.fake.charged(), 2)
        with self.assertRaises(gc.RateLimited):
            self.read()  # a caller that does not allow stale still gets the held state
        self.assertEqual(gc.stats()["stale"], 1)

    def test_stale_is_served_on_the_limit_answer_itself(self):
        self.fake.set(P, [1, 2])
        self.read()
        self.fake.queue(P, limit_reply())
        self.assertEqual(self.read(allow_stale=True), [1, 2])

    def test_allow_stale_with_nothing_cached_still_raises(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read(allow_stale=True)

    def test_a_paginated_read_serves_a_fully_cached_list_stale(self):
        for k in (1, 2):
            self.fake.set(gc._page_path(P, k), [k], more=k == 1)
        self.assertEqual(gc.paginated_get(P, gh="/fake/gh"), [1, 2])
        self.fake.queue_any(limit_reply())
        self.assertEqual(gc.paginated_get(P, gh="/fake/gh", allow_stale=True), [1, 2])

    def test_the_hold_survives_a_restart(self):
        gc.configure(self.dir)
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.new_process()
        calls = len(self.fake.log)
        with self.assertRaises(gc.RateLimited):
            self.read()
        self.assertEqual(len(self.fake.log), calls)
        self.assertEqual(stat.S_IMODE((self.dir / "hold.json").stat().st_mode), 0o600)

    def test_release_hold_lets_a_read_go_out(self):
        self.fake.queue(P, limit_reply())
        with self.assertRaises(gc.RateLimited):
            self.read()
        gc.release_hold()
        self.fake.set(P, [1])
        self.assertEqual(self.read(), [1])

    def test_a_rate_limit_text_without_the_status_is_not_a_hold(self):
        self.fake.queue(P, reply(500, stderr="gh: the rate limit word in some other failure"))
        with self.assertRaises(gc.GhCacheError):
            self.read()
        self.assertFalse(gc.hold_state()["held"])


# `gh api -i` as captured from the real tool at an empty budget: LF line ends, the limit in the headers and the
# message in stderr and in the JSON body (ids replaced, headers that do not matter dropped).
REAL_LIMIT_OUT = (
    "HTTP/2.0 403 Forbidden\n"
    "Content-Type: application/json; charset=utf-8\n"
    "X-Ratelimit-Limit: 5000\n"
    "X-Ratelimit-Remaining: 0\n"
    "X-Ratelimit-Reset: 1000600\n"
    "X-Ratelimit-Resource: core\n"
    "X-Ratelimit-Used: 5000\n"
    "\n"
    '{\n\t"message": "API rate limit exceeded for user ID 1.",\n\t"status": "403"\n}'
)


class RealCapture(Base):
    def test_the_real_lf_rate_limit_output_is_a_hold_until_the_reset(self):
        out = SimpleNamespace(
            returncode=1,
            stdout=REAL_LIMIT_OUT,
            stderr="gh: API rate limit exceeded for user ID 1. (HTTP 403)",
        )
        self.fake.queue(P, out)
        with self.assertRaises(gc.RateLimited) as cm:
            self.read()
        self.assertEqual(cm.exception.status, 403)
        self.assertEqual(gc.hold_state()["until"], 1_000_600 + 2)

    def test_lf_output_of_a_200_parses_like_crlf(self):
        text = 'HTTP/2.0 200 OK\nEtag: W/"z"\nLink: <https://x?page=2>; rel="next"\n\n[1]'
        code, headers, body = gc._parse(text)
        self.assertEqual((code, headers["etag"], body), ("200", 'W/"z"', "[1]"))
        self.assertTrue(gc._NEXT.search(headers["link"]))


class ImmutableReads(Base):
    def setUp(self):
        super().setUp()
        gc.configure(self.dir)

    def test_a_key_is_fetched_once(self):
        calls = []

        def fetch():
            calls.append(1)
            return [{"id": 1}]

        self.assertEqual(gc.immutable_get(("jobs", 1, 1), fetch), [{"id": 1}])
        self.assertEqual(gc.immutable_get(("jobs", 1, 1), fetch), [{"id": 1}])
        self.assertEqual(len(calls), 1)
        self.assertEqual(gc.stats()["hits"], 1)

    def test_run_attempt_is_part_of_the_key(self):
        n = []
        gc.immutable_get(("jobs", 7, 1), lambda: n.append(1) or [1])
        gc.immutable_get(("jobs", 7, 2), lambda: n.append(1) or [2])
        self.assertEqual(len(n), 2)

    def test_a_hit_is_a_copy(self):
        gc.immutable_get("k", lambda: {"a": [1]})
        gc.immutable_get("k", lambda: None)["a"].append(2)
        self.assertEqual(gc.immutable_get("k", lambda: None), {"a": [1]})

    def test_it_survives_a_new_process(self):
        gc.immutable_get(("jobs", 1, 1), lambda: [{"id": 1}])
        self.new_process()

        def never():
            raise AssertionError("fetched again after a restart")

        self.assertEqual(gc.immutable_get(("jobs", 1, 1), never), [{"id": 1}])
        files = list((self.dir / "imm").glob("*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)

    def test_a_fetch_error_propagates_and_is_not_kept(self):
        def bad():
            raise RuntimeError("gh down")

        with self.assertRaises(RuntimeError):
            gc.immutable_get("k", bad)
        self.assertEqual(gc.immutable_get("k", lambda: [1]), [1])

    def test_none_and_uncacheable_values_are_returned_but_not_kept(self):
        n = []
        gc.immutable_get("none", lambda: n.append(1))
        gc.immutable_get("none", lambda: n.append(1))
        self.assertEqual(len(n), 2)
        gc.immutable_get(
            "open", lambda: n.append(1) or [{"status": "in_progress"}], cacheable=lambda v: False
        )
        gc.immutable_get(
            "open", lambda: n.append(1) or [{"status": "completed"}], cacheable=lambda v: False
        )
        self.assertEqual(len(n), 4)

    def test_parallel_callers_of_one_key_fetch_once(self):
        n = []
        gate = threading.Event()

        def fetch():
            n.append(1)
            gate.wait(0.1)
            return [1]

        out = []
        ts = [
            threading.Thread(target=lambda: out.append(gc.immutable_get("k", fetch)))
            for _ in range(10)
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(out, [[1]] * 10)
        self.assertEqual(len(n), 1)

    def test_parallel_by_id_reads_all_persist(self):
        ts = [
            threading.Thread(target=gc.immutable_get, args=(("run", i), lambda i=i: [i]))
            for i in range(20)
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(list((self.dir / "imm").glob("*.json"))), 20)

    def test_the_store_is_capped_and_aged(self):
        gc.IMMUTABLE_MAX_ENTRIES = 4
        for i in range(8):
            self.clock[0] += 1
            gc.immutable_get(("run", i), lambda i=i: [i])
        files = sorted((self.dir / "imm").glob("*.json"), key=lambda p: p.stat().st_mtime)
        base = self.clock[0]
        for n, p in enumerate(files):
            os.utime(p, (base - len(files) + n, base - len(files) + n))
        gc.prune()
        self.assertLessEqual(len(list((self.dir / "imm").glob("*.json"))), 4)
        self.assertLessEqual(len(gc._mem["imm"]), 4)
        self.clock[0] += gc.IMMUTABLE_MAX_AGE_S + 10
        gc.prune()
        self.assertEqual(list((self.dir / "imm").glob("*.json")), [])
        n = []
        gc.immutable_get(("run", 7), lambda: n.append(1) or [7])
        self.assertEqual(len(n), 1, "an aged-out entry is fetched again")

    def test_a_hit_during_a_hold_is_served_and_a_miss_raises_without_fetching(self):
        gc.immutable_get("have", lambda: [1])
        gc.note_rate_limit("rate limit exceeded", 600)

        def never():
            raise AssertionError("fetch ran into an empty budget")

        self.assertEqual(gc.immutable_get("have", never), [1])
        with self.assertRaises(gc.RateLimited):
            gc.immutable_get("miss", never)

    def test_a_fetch_that_hits_the_limit_starts_the_hold(self):
        def limited():
            raise RuntimeError("gh api x: API rate limit exceeded (HTTP 403)")

        with self.assertRaises(RuntimeError):
            gc.immutable_get("a", limited)
        self.assertTrue(gc.hold_state()["held"])
        with self.assertRaises(gc.RateLimited):
            gc.immutable_get("b", lambda: [1])


class SharedReaders(Base):
    def comments(self, n=3):
        return [{"id": i, "body": f"c{i}", "user": {"login": "u"}} for i in range(n)]

    def test_issue_comment_lines_has_the_shape_of_the_jq_json_lines(self):
        path = "repos/o/r/issues/9/comments?per_page=100"
        self.fake.set(path, self.comments())
        lines = gc.issue_comment_lines("o/r", 9, gh="/fake/gh")
        self.assertEqual([json.loads(x) for x in lines], self.comments())
        self.assertTrue(all("\n" not in x and ": " not in x[:8] for x in lines))

    def test_a_comment_with_a_unicode_line_separator_stays_one_line(self):
        path = "repos/o/r/issues/9/comments?per_page=100"
        body = "a\u2028b\u2029c\u0085d\ne"
        self.fake.set(path, [{"id": 1, "body": body}])
        lines = gc.issue_comment_lines("o/r", 9, gh="/fake/gh")
        self.assertEqual(len(lines), 1)
        self.assertEqual("\n".join(lines).splitlines(), lines)
        self.assertEqual(json.loads(lines[0])["body"], body)

    def test_a_bare_callable_is_called_with_the_old_argv(self):
        seen = []

        def old(args, timeout=60, raw=False):
            seen.append((args, raw))
            return '{"id":1}\n{"id":2}\n'

        lines = gc.issue_comment_lines("o/r", 9, gh=old)
        self.assertEqual(lines, ['{"id":1}', '{"id":2}'])
        self.assertEqual(
            seen[0][0],
            [
                "api",
                "--paginate",
                "repos/o/r/issues/9/comments?per_page=100",
                "--jq",
                ".[] | @json",
            ],
        )
        self.assertTrue(seen[0][1])
        self.assertEqual(self.fake.log, [])

    def test_a_bound_helper_reads_through_the_cache_with_its_binary_and_error(self):
        path = "repos/o/r/issues/9/comments?per_page=100"
        self.fake.set(path, self.comments(2))

        def helper(args, timeout=60, raw=False):
            raise AssertionError("the helper itself must not be called")

        gc.bind(helper, lambda: "/bound/gh", MyError)
        gc.issue_comment_lines("o/r", 9, gh=helper)
        gc.issue_comment_lines("o/r", 9, gh=helper)
        self.assertEqual(self.fake.statuses(), ["200", "304"])
        self.fake.queue(path, reply(500, stderr="gh: boom"))
        with self.assertRaises(MyError):
            gc.issue_comment_lines("o/r", 9, gh=helper)

    def test_file_names_and_commit_shas_have_the_jq_shapes(self):
        self.fake.set(
            "repos/o/r/pulls/5/files?per_page=100", [{"filename": "a/b.tf"}, {"filename": "c d.md"}]
        )
        self.fake.set(
            "repos/o/r/pulls/5/commits?per_page=100", [{"sha": "1" * 40}, {"sha": "2" * 40}]
        )
        self.assertEqual(gc.pr_file_names("o/r", 5, gh="/fake/gh"), ["a/b.tf", "c d.md"])
        self.assertEqual(gc.pr_commit_shas("o/r", 5, gh="/fake/gh"), ["1" * 40, "2" * 40])

    def test_a_pr_with_no_files_reads_as_an_empty_list_only_from_a_good_answer(self):
        self.fake.set("repos/o/r/pulls/5/files?per_page=100", [])
        self.assertEqual(gc.pr_file_names("o/r", 5, gh="/fake/gh"), [])
        self.fake.queue("repos/o/r/pulls/6/files?per_page=100", reply(500, stderr="gh: boom"))
        with self.assertRaises(gc.GhCacheError):
            gc.pr_file_names("o/r", 6, gh="/fake/gh")


class Defaults(Base):
    """What a consumer that sets nothing gets: no reference host paths, nothing written until a folder is named."""

    def setUp(self):
        super().setUp()
        self._env = dict(os.environ)
        for k in ("GH_CACHE_DIR", "GH_CACHE_GH_BIN", "GH_BIN"):
            os.environ.pop(k, None)
        os.environ["OPSCENTER_ROOT"] = str(Path(self.tmp.name) / "root")
        self.addCleanup(self.restore_env)

    def restore_env(self):
        os.environ.clear()
        os.environ.update(self._env)

    def files(self):
        root = Path(self.tmp.name) / "root"
        return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []

    def test_the_gh_binary_is_named_by_the_cache_variable_then_the_shared_one_then_path(self):
        os.environ["PATH"] = str(Path(self.tmp.name) / "empty")
        self.assertEqual(
            gc.default_gh(), "gh"
        )  # no path baked in: the bare name when gh is not on PATH
        shim = Path(self.tmp.name) / "bin" / "gh"
        shim.parent.mkdir()
        shim.write_text("#!/bin/sh\n")
        shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
        os.environ["PATH"] = str(shim.parent)
        self.assertEqual(gc.default_gh(), str(shim))
        os.environ["GH_BIN"] = "/x/shared-gh"
        self.assertEqual(gc.default_gh(), "/x/shared-gh")
        os.environ["GH_CACHE_GH_BIN"] = "/x/cache-gh"
        self.assertEqual(gc.default_gh(), "/x/cache-gh")

    def test_the_default_folder_is_under_the_ops_center_root(self):
        d = gc.default_dir()
        self.assertEqual(d, Path(self.tmp.name) / "root" / "cache" / "gh-cache")

    def test_null_state_a_read_with_no_folder_configured_writes_nothing(self):
        self.fake.set(P, [{"filename": "a"}])
        self.read()
        self.read()
        self.assertEqual(self.fake.statuses(), ["200", "304"])  # still conditional, from memory
        self.assertEqual(self.files(), [])

    def test_on_state_configure_default_turns_the_disk_store_on_under_the_root(self):
        gc.configure_default()
        self.fake.set(P, [{"filename": "a"}])
        self.read()
        self.assertTrue(self.files())
        self.assertTrue(all(gc.default_dir() in p.parents for p in self.files()))

    def test_the_folder_variable_moves_it_and_off_disables_it(self):
        moved = Path(self.tmp.name) / "moved"
        os.environ["GH_CACHE_DIR"] = str(moved)
        gc.configure_default()
        self.fake.set(P, [{"filename": "a"}])
        self.read()
        self.assertTrue(any(moved.rglob("*.json")))
        self.assertEqual(self.files(), [])
        gc.reset(disk=True)
        os.environ["GH_CACHE_DIR"] = "off"
        gc.configure_default()
        self.read()
        self.assertEqual(self.files(), [])
        self.assertFalse(any(moved.rglob("*.json")))


class Kit(unittest.TestCase):
    def test_the_kit_reply_is_parsed_like_the_real_output(self):
        code, headers, body = gc._parse(
            reply(200, etag='W/"a"', body=[1], link='<x>; rel="next"').stdout
        )
        self.assertEqual(code, "200")
        self.assertEqual(headers["etag"], 'W/"a"')
        self.assertEqual(json.loads(body), [1])
        self.assertTrue(gc._NEXT.search(headers["link"]))
        self.assertEqual(kit.etag_of([1]), kit.etag_of([1]))


if __name__ == "__main__":
    unittest.main()
