"""A fake of the GitHub REST API behind the `gh api -i` process hook of gh_cache, for tests.

Purpose: The tests of gh_cache and of every site that reads through it need a gh that answers `gh api -i`
with a status line, an Etag header, a Link header and a body, and that answers 304 to a matching
If-None-Match. Nothing here reaches GitHub. Assign an instance to gh_cache._run (or mock.patch.object it).
A 304 is not charged by GitHub, so FakeGh.charged() counts every answer except a 304.
"""

from __future__ import annotations

import hashlib
import json
import threading
from types import SimpleNamespace

REASON = {
    200: "OK",
    304: "Not Modified",
    403: "Forbidden",
    404: "Not Found",
    429: "Too Many Requests",
    500: "Server Error",
}


def reply(code, etag=None, body=None, link=None, headers=None, stderr="", rc=None):
    """The process result of one `gh api -i` call, CRLF line ends like the real tool."""
    head = f"HTTP/2.0 {code} {REASON.get(code, 'X')}\r\nContent-Type: application/json\r\n"
    if etag:
        head += f"Etag: {etag}\r\n"
    if link:
        head += f"Link: {link}\r\n"
    for k, v in (headers or {}).items():
        head += f"{k}: {v}\r\n"
    text = body if isinstance(body, str) else (json.dumps(body) if body is not None else "")
    return SimpleNamespace(
        returncode=rc if rc is not None else (0 if code == 200 else 1),
        stdout=head + "\r\n" + text,
        stderr=stderr,
    )


def etag_of(body):
    return 'W/"' + hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12] + '"'


class FakeGh:
    def __init__(self):
        self.res = {}
        self.queued = {}
        self.queued_any = []
        self.log = []  # (path, if-none-match or None, status)
        self._lock = threading.Lock()
        self.delay = 0.0

    def set(self, path, body, etag="auto", more=False):
        """Define (or change) the resource at path. etag None means the answer carries no Etag."""
        self.res[path] = {
            "body": body,
            "etag": etag_of(body) if etag == "auto" else etag,
            "more": more,
        }

    def queue(self, path, *replies):
        """Replies sent first, in order, for one path (an outage, a rate limit, a malformed body)."""
        self.queued.setdefault(path, []).extend(replies)

    def queue_any(self, *replies):
        self.queued_any.extend(replies)

    def __call__(self, argv, **kw):
        path = argv[-1]
        inm = None
        if "-H" in argv:
            inm = argv[argv.index("-H") + 1].split(": ", 1)[1]
        if self.delay:
            import time

            time.sleep(self.delay)
        with self._lock:
            if self.queued.get(path):
                out = self.queued[path].pop(0)
            elif self.queued_any:
                out = self.queued_any.pop(0)
            elif path not in self.res:
                out = reply(404, body={"message": "Not Found"}, stderr="gh: Not Found (HTTP 404)")
            else:
                r = self.res[path]
                link = '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=9>; rel="last"'
                if r["etag"] and inm == r["etag"]:
                    out = reply(304)
                else:
                    out = reply(
                        200, etag=r["etag"], body=r["body"], link=link if r["more"] else None
                    )
            code = out.stdout.split(" ", 2)[1] if out.stdout.startswith("HTTP/") else "?"
            self.log.append((path, inm, code))
        return out

    def charged(self):
        """Calls GitHub would count against the hourly limit: everything except a 304."""
        return sum(1 for _, _, code in self.log if code != "304")

    def statuses(self):
        return [code for _, _, code in self.log]

    def paths(self):
        return [p for p, _, _ in self.log]

    def clear_log(self):
        self.log.clear()
