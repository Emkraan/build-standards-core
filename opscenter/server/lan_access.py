#!/usr/bin/env python3
"""LAN access of the ops center server (standards/local-ops-app.md section 22, rules 1, 2, 3 in part and 5): the bind decision, the sign in
form, the session cookie, the Host list and the provider class that connects `modules/lan_login.py` to the Device access page.

  bind_host(env)        127.0.0.1 unless a valid login file exists (rule 1); OPSCENTER_HOST from the environment wins over both
  LanGate               what app.py asks for each request: a decision by the socket's peer address, never by a header (rule 2)
  LanProvider           lan(), trusted(), signout(), signout_all() for phone_pairing.register (rules 5 and 6 stay in the routes)
  set-password command  `python3 lan_access.py set-password [user]` on the host, a hidden prompt, nothing printed (rule 1)

Config (environment): OPSCENTER_LAN_LOGIN_FILE (default ~/.opscenter/lan-login.json), OPSCENTER_LAN_STATE_FILE (default
~/.opscenter/lan-state.json), OPSCENTER_LAN_HTTPS (1 when the listener is served over https by the consumer's edge; trusted devices and the
Secure cookie flag need it, rule 5), OPSCENTER_LAN_TARGETS (comma separated hosts the phone can reach, for the Device access card), OPSCENTER_LAN_LOCK_AFTER (wrong passwords that lock an address, default 5)
and OPSCENTER_LAN_LOCK_SECONDS (the window they count in and the lock, default 300). A value that is not a positive whole number keeps the default.
The core makes no certificate authority and no trust page; those stay the consumer's (rules 3 and 4).
"""

import getpass
import html
import http.cookies
import ipaddress
import os
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "modules"))
import lan_login as ll  # noqa: E402

COOKIE = "opscenter_session"
LOGIN_PATH = "/login"
LOGOUT_PATH = "/logout"
MAX_FORM = 4096
LOOPBACK_BIND = "127.0.0.1"
WIDE_BIND = "0.0.0.0"  # noqa: S104 - the documented LAN bind, only chosen when a valid login file exists


def _flag(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def paths(env=None):
    env = os.environ if env is None else env
    base = Path.home() / ".opscenter"
    return (
        Path(env.get("OPSCENTER_LAN_LOGIN_FILE") or base / "lan-login.json"),
        Path(env.get("OPSCENTER_LAN_STATE_FILE") or base / "lan-state.json"),
    )


def make_login(env=None, clock=None):
    login_path, state_path = paths(env)
    env = os.environ if env is None else env
    extra = {"clock": clock} if clock else {}
    for key, name in (
        ("lock_after", "OPSCENTER_LAN_LOCK_AFTER"),
        ("lock_seconds", "OPSCENTER_LAN_LOCK_SECONDS"),
    ):
        try:
            value = int(env.get(name) or 0)
        except ValueError:
            value = 0  # not a number: the default stands, the gate never fails open on a typo
        if value > 0:
            extra[key] = value
    return ll.LanLogin(login_path, state_path, **extra)


def bind_host(env=None):
    """Rule 1: LAN access is off until a valid login exists and any doubt means loopback. A bind setting from the environment wins."""
    env = os.environ if env is None else env
    if (env.get("OPSCENTER_HOST") or "").strip():
        return env["OPSCENTER_HOST"].strip()
    return WIDE_BIND if make_login(env).enabled() else LOOPBACK_BIND


def https_on(env=None):
    return _flag((os.environ if env is None else env).get("OPSCENTER_LAN_HTTPS"))


def device_label(user_agent, peer):
    """Device type, browser and address (rule 5). Read from the User-Agent, bounded, never trusted for anything but a label."""
    ua = user_agent or ""
    device = next(
        (
            n
            for k, n in (
                ("iPhone", "iPhone"),
                ("iPad", "iPad"),
                ("Android", "Android"),
                ("Windows", "Windows"),
                ("Macintosh", "Mac"),
                ("Linux", "Linux"),
            )
            if k in ua
        ),
        "Device",
    )
    browser = next(
        (
            n
            for k, n in (
                ("Edg/", "Edge"),
                ("Firefox/", "Firefox"),
                ("Chrome/", "Chrome"),
                ("CriOS/", "Chrome"),
                ("Safari/", "Safari"),
            )
            if k in ua
        ),
        "browser",
    )
    return f"{device} {browser} {peer}"[: ll.MAX_LABEL]


def cookie_header(token, https, trusted):
    """Set-Cookie value: HttpOnly, SameSite=Strict, Secure with https, and a lifetime that matches the record."""
    age = ll.DEVICE_DAYS * 86400 if trusted else ll.SESSION_SECONDS
    parts = [f"{COOKIE}={token}", "Path=/", f"Max-Age={age}", "HttpOnly", "SameSite=Strict"]
    if https:
        parts.append("Secure")
    return "; ".join(parts)


def clear_cookie_header(https):
    parts = [f"{COOKIE}=", "Path=/", "Max-Age=0", "HttpOnly", "SameSite=Strict"]
    if https:
        parts.append("Secure")
    return "; ".join(parts)


def token_of(headers):
    raw = headers.get("Cookie") or ""
    try:
        jar = http.cookies.SimpleCookie()
        jar.load(raw)
    except http.cookies.CookieError:
        return None
    morsel = jar.get(COOKIE)
    return morsel.value if morsel and morsel.value else None


def login_page(https, error=""):
    trust = (
        '<label><input type="checkbox" name="trust" value="1"> Trust this device</label>'
        if https
        else ""
    )
    note = f'<p class="err" role="alert">{html.escape(error)}</p>' if error else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in</title>'
        "<style>body{font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#f4f5f7;color:#1b1f24}"
        "@media(prefers-color-scheme:dark){body{background:#14171a;color:#e6e8eb}input{background:#1f2428;color:inherit}}"
        "form{display:grid;gap:12px;width:min(320px,90vw)}input,button{font:inherit;padding:10px;border-radius:6px;border:1px solid #8885}"
        "button{cursor:pointer}.err{color:#c0392b;margin:0}</style></head><body>"
        f'<form method="post" action="{LOGIN_PATH}"><h1>Sign in</h1>{note}'
        '<input name="user" autocomplete="username" placeholder="User name" required>'
        '<input name="password" type="password" autocomplete="current-password" placeholder="Password" required>'
        f'{trust}<button type="submit">Sign in</button></form></body></html>'
    )


class LanGate:
    """The server's view of LAN access. `peer_of(handler)` is the socket's peer address; tests may inject another, nothing reads a header."""

    def __init__(self, login=None, https=False, peer_of=None):
        self.login = login or make_login()
        self.https = https
        self.peer_of = peer_of or (lambda h: h.client_address[0])

    def handle(self, h, method, path):
        """Answer the request when the gate decides it (form, redirect, 401, 429, 403) and return True; return False to let it through."""
        peer = self.peer_of(h)
        if ll.is_loopback(peer):
            return False
        if not self.login.enabled():
            h._send(403, {"error": "LAN access is not set up"})
            return True
        if path == LOGIN_PATH:
            return self._login(h, method, peer)
        if path == LOGOUT_PATH and method == "POST":
            self._logout(h)
            return True
        verdict = self.login.decide(peer, path, token_of(h.headers))
        if verdict == "allow":
            return False
        if verdict == "locked":
            h._send(
                429,
                {"error": "too many attempts, try again later"},
                extra={"Retry-After": str(self.login.lock_seconds)},
            )
        elif verdict == "deny":
            h._send(401, {"error": "sign in required"})
        else:
            self._redirect(h, LOGIN_PATH)
        return True

    def _redirect(self, h, where, extra=None):
        h._send(303, b"", "text/plain; charset=utf-8", {"Location": where, **(extra or {})})

    def _page(self, h, code=200, error=""):
        extra = {
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"
        }
        h._send(code, login_page(self.https, error), "text/html; charset=utf-8", extra)

    def _login(self, h, method, peer):
        if method in ("GET", "HEAD"):
            self._page(h)
            return True
        if method != "POST":
            h._send(405, {"error": "method not allowed"})
            return True
        if self.login.locked(peer):
            h._send(
                429,
                {"error": "too many attempts, try again later"},
                extra={"Retry-After": str(self.login.lock_seconds)},
            )
            return True
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_FORM:
            h._send(413, {"error": "form too large"})
            return True
        form = urllib.parse.parse_qs(h.rfile.read(n).decode("utf-8", "replace"))
        user = (form.get("user") or [""])[0]
        password = (form.get("password") or [""])[0]
        trust = (form.get("trust") or [""])[0] == "1"
        label = device_label(h.headers.get("User-Agent"), peer)
        token = self.login.sign_in(peer, user, password, https=self.https, label=label, trust=trust)
        if token is None:
            self._page(
                h, 401, "Sign in failed."
            )  # the next try, from the sixth wrong one on, is refused with 429 above
            return True
        self._redirect(
            h, "/", {"Set-Cookie": cookie_header(token, self.https, trust and self.https)}
        )
        return True

    def _logout(self, h):
        token = token_of(h.headers)
        if token:
            self.login.sign_out_token(token)
        self._redirect(h, LOGIN_PATH, {"Set-Cookie": clear_cookie_header(self.https)})


class LanProvider:
    """The LAN and trusted devices methods of the phone provider (DESIGN 12.110 and 12.111). Merge it into a consumer provider by delegation."""

    def __init__(self, login=None, https=False, targets=None, **facts):
        self.login, self.https, self.facts = login or make_login(), https, facts
        self.targets = targets if targets is not None else self._env_targets()

    @staticmethod
    def _env_targets():
        out = []
        for host in (os.environ.get("OPSCENTER_LAN_TARGETS") or "").split(","):
            host = host.strip()
            try:
                ipaddress.ip_address(host)
            except ValueError:
                if not host.replace("-", "").replace(".", "").isalnum():
                    continue
            if host:
                out.append({"host": host})
        return out

    def lan(self):
        return self.login.provider_facts(self.https, targets=self.targets, **self.facts)

    def trusted(self):
        return self.login.devices()

    def signout(self, device_id):
        return self.login.sign_out(device_id)

    def signout_all(self):
        return self.login.sign_out_all()


def main(argv):
    if len(argv) >= 2 and argv[1] == "set-password":
        user = argv[2] if len(argv) > 2 else input("User name: ")
        pw = getpass.getpass("Password (at least 12 characters): ")
        if pw != getpass.getpass("Again: "):
            print("The two passwords differ.", file=sys.stderr)
            return 1
        try:
            make_login().set_password(user, pw)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Login set. Every device is signed out. Restart the ops center to bind the network.")
        return 0
    print("usage: lan_access.py set-password [user]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
