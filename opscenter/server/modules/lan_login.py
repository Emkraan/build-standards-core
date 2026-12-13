"""
lan_login.py
Purpose: The LAN login store of the ops center (standards/local-ops-app.md section 22, rules 1, 2 and 5): the login file, the password check, the
         lockout, the trusted device records and the gate decision, so a consumer does not write its own (issue 404, item 2g).
Date:    2026-12-02
Notes:   This is the decision and storage half. It makes no socket, binds nothing and serves no page: the server asks `decide(peer, ...)` for each
         request and acts on the answer, and the sign in form, the cookie header and the bind are the server's (section 22, rules 2 and 3). The
         password is never stored or returned: only a salted PBKDF2-HMAC-SHA256 hash of at least 600000 rounds. A device or session token is 256
         random bits shown once to the caller and kept only as a SHA-256 hash. The file is mode 0600 and written by replace, so a crash leaves
         the old one. A missing, unreadable or damaged file means no login, and no login means loopback only (rule 1).

Files:   login file   {"v": 1, "user", "salt", "rounds", "hash", "password_changed"}      set by `set_password`, which signs every device out
         state file   {"v": 1, "devices": [{"id", "token_hash", "label", "created", "last_used", "expires"}], "sessions": [{"token_hash", "expires"}]}

Rules:   decide(peer_ip, path, token=None) -> "allow" | "login" | "deny" | "locked"
             a loopback peer is always allowed; every other peer needs a valid token, else a page is sent to the login form ("login") and an /api
             route answers 401 ("deny"); only the health path stays open; five wrong passwords from one address inside five minutes lock it until the oldest of them is five minutes old (both numbers are parameters)
         device: stays signed in 180 days from its last use (the expiry slides), at most 25, offered only over https (`trust=True` at sign in)
         session: 12 hours, no slide; a new password signs out every device and session
         list and revoke are for a loopback peer only: the routes refuse the rest (phone_pairing.py), this module never sees a peer for them
API:     LanLogin(login_path, state_path, clock=time.time, rounds=600000, lock_after=5, lock_seconds=300)
         .enabled()  .set_password(user, password)  .sign_in(peer, user, password, https, label)  .decide(peer, path, token)
         .devices()  .sign_out(device_id)  .sign_out_all()  .provider_facts(https, ...)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from pathlib import Path

MIN_ROUNDS = 600_000
DEVICE_DAYS = 180
MAX_DEVICES = 25
SESSION_SECONDS = 12 * 3600
LOCK_AFTER = 5
LOCK_SECONDS = 300
HEALTH_PATHS = ("/api/health",)
MAX_LABEL = 80
MAX_TRACKED = 1024  # addresses the lockout remembers at once
TOUCH_SECONDS = 3600  # a trusted device is written back at most this often when it is used


def _iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(v):
    return dt.datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()


def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def is_loopback(peer):
    """The socket's peer address, never a header (rule 2). An address that does not parse is not loopback."""
    try:
        return ipaddress.ip_address(str(peer).split("%")[0]).is_loopback
    except ValueError:
        return False


class LanLogin:
    def __init__(
        self,
        login_path,
        state_path,
        clock=time.time,
        rounds=MIN_ROUNDS,
        lock_after=LOCK_AFTER,
        lock_seconds=LOCK_SECONDS,
    ):
        self.login_path, self.state_path = Path(login_path), Path(state_path)
        self.clock, self.rounds = clock, max(int(rounds), MIN_ROUNDS)
        self.lock_after = max(int(lock_after), 1)
        self.lock_seconds = max(int(lock_seconds), 1)
        self.fails = {}  # address -> times of the wrong passwords still inside the window
        self.lock = threading.Lock()

    # ---- the login file (rule 1) ----
    def _login(self):
        try:
            got = json.loads(self.login_path.read_text(encoding="utf8"))
            ok = (
                got.get("v") == 1
                and isinstance(got.get("user"), str)
                and got["user"]
                and isinstance(got.get("salt"), str)
                and isinstance(got.get("hash"), str)
                and isinstance(got.get("rounds"), int)
                and got["rounds"] >= MIN_ROUNDS
            )
            return got if ok else None
        except (OSError, ValueError, AttributeError):
            return None

    def enabled(self):
        """True only when a valid login file exists. Any doubt is False, and False means loopback only."""
        return self._login() is not None

    def _write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf8") as fh:
            json.dump(data, fh)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def set_password(self, user, password):
        """Set the login. The password is checked for length and never kept. Every device and session is signed out."""
        if not isinstance(user, str) or not user.strip() or len(user) > 64:
            raise ValueError("the user name is empty or too long")
        if not isinstance(password, str) or len(password) < 12:
            raise ValueError("the password must be at least 12 characters")
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), self.rounds)
        self._write(
            self.login_path,
            {
                "v": 1,
                "user": user.strip(),
                "salt": salt,
                "rounds": self.rounds,
                "hash": digest.hex(),
                "password_changed": _iso(self.clock()),
            },
        )
        self.sign_out_all()

    def _check(self, user, password):
        got = self._login()
        if not got or not isinstance(user, str) or not isinstance(password, str):
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(got["salt"]), got["rounds"]
        )
        same_user = hmac.compare_digest(user.encode(), got["user"].encode())
        return hmac.compare_digest(digest.hex(), got["hash"]) and same_user

    # ---- the state file (rule 5) ----
    def _state(self):
        try:
            got = json.loads(self.state_path.read_text(encoding="utf8"))
            if got.get("v") == 1:
                return {
                    "devices": list(got.get("devices", [])),
                    "sessions": list(got.get("sessions", [])),
                }
        except (OSError, ValueError, AttributeError):
            pass
        return {"devices": [], "sessions": []}

    def _save(self, st):
        self._write(self.state_path, {"v": 1, **st})

    def _prune(self, st, now):
        st["devices"] = [d for d in st["devices"] if _parse(d["expires"]) > now]
        st["sessions"] = [s for s in st["sessions"] if _parse(s["expires"]) > now]

    # ---- sign in and the lockout (rule 2) ----
    def _recent(self, peer, now):
        """The wrong passwords of this address inside the window. Older ones stop counting, so a slip last week is not a strike now."""
        recent = [t for t in self.fails.get(peer, ()) if now - t < self.lock_seconds]
        if recent:
            self.fails[peer] = recent
        else:
            self.fails.pop(peer, None)
        return recent

    def locked(self, peer):
        with self.lock:
            return len(self._recent(peer, self.clock())) >= self.lock_after

    def _record_failure(self, peer, now):
        with self.lock:
            if (
                len(self.fails) >= MAX_TRACKED
            ):  # bounded: drop the addresses whose strikes all expired, then the oldest
                for key in list(self.fails):
                    self._recent(key, now)
                while len(self.fails) >= MAX_TRACKED:
                    self.fails.pop(min(self.fails, key=lambda k: self.fails[k][-1]))
            self.fails.setdefault(peer, []).append(now)

    def sign_in(self, peer, user, password, https=False, label="", trust=False):
        """The token for a valid user and password, shown once, else None. A trusted device needs https (rule 5). Five wrong passwords from one
        address lock that address for five minutes, and a locked address is refused without checking the password."""
        if is_loopback(peer) or not self.enabled() or self.locked(peer):
            return None
        if not self._check(user, password):
            self._record_failure(peer, self.clock())
            return None
        with self.lock:
            self.fails.pop(peer, None)
        now = self.clock()
        token = secrets.token_urlsafe(32)
        st = self._state()
        self._prune(st, now)
        if trust and https:
            if len(st["devices"]) >= MAX_DEVICES:
                st["devices"].sort(key=lambda d: d["last_used"])
                st["devices"].pop(
                    0
                )  # the least recently used leaves, so a new device is never refused
            st["devices"].append(
                {
                    "id": secrets.token_hex(8),
                    "token_hash": _hash_token(token),
                    "label": " ".join(str(label).split())[:MAX_LABEL] or "Device",
                    "created": _iso(now),
                    "last_used": _iso(now),
                    "expires": _iso(now + DEVICE_DAYS * 86400),
                }
            )
        else:
            st["sessions"].append(
                {"token_hash": _hash_token(token), "expires": _iso(now + SESSION_SECONDS)}
            )
        self._save(st)
        return token

    def decide(self, peer, path, token=None):
        """What the server does with a request: allow it, send a page to the login form, answer 401, or refuse a locked address."""
        if is_loopback(peer) or not self.enabled():
            # No login means loopback only (rule 1): a non loopback peer reaching here means the server bound wider than it should, so refuse.
            return "allow" if is_loopback(peer) else "deny"
        if path in HEALTH_PATHS:
            return "allow"
        if self.locked(peer):
            return "locked"
        if token and self._valid(token):
            return "allow"
        return "deny" if path.startswith("/api/") else "login"

    def _valid(self, token):
        want, now = _hash_token(token), self.clock()
        st = self._state()
        if any(
            hmac.compare_digest(s["token_hash"], want) and _parse(s["expires"]) > now
            for s in st["sessions"]
        ):
            return True
        for d in st["devices"]:
            if hmac.compare_digest(d["token_hash"], want) and _parse(d["expires"]) > now:
                if now - _parse(d["last_used"]) >= TOUCH_SECONDS:
                    d["last_used"], d["expires"] = (
                        _iso(now),
                        _iso(now + DEVICE_DAYS * 86400),
                    )  # the 180 days slide from use, written at most hourly so a page of requests is not a page of file writes
                    self._save(st)
                return True
        return False

    # ---- the trusted devices list and the sign outs (loopback only at the route) ----
    def devices(self):
        """The rows phone_pairing.trusted() takes: {id, label, last_used, expires}. No token and no hash ever leaves here."""
        st = self._state()
        self._prune(st, self.clock())
        return [{k: d[k] for k in ("id", "label", "last_used", "expires")} for d in st["devices"]]

    def sign_out(self, device_id):
        st = self._state()
        before = len(st["devices"])
        st["devices"] = [d for d in st["devices"] if d["id"] != device_id]
        self._save(st)
        return {"ok": len(st["devices"]) < before}

    def sign_out_token(self, token):
        """End the session or device that holds this token (the browser's own sign out). Nothing else is touched."""
        want = _hash_token(token)
        st = self._state()
        st["sessions"] = [
            s for s in st["sessions"] if not hmac.compare_digest(s["token_hash"], want)
        ]
        st["devices"] = [d for d in st["devices"] if not hmac.compare_digest(d["token_hash"], want)]
        self._save(st)

    def sign_out_all(self):
        st = self._state()
        count = len(st["devices"])
        self._save({"devices": [], "sessions": []})
        return {"ok": True, "count": count}

    def provider_facts(
        self,
        https,
        dns=None,
        server_expires=None,
        ca_fingerprint=None,
        open_url=None,
        named_trust_url=None,
        targets=None,
    ):
        """The `lan()` answer of the phone provider: whether a login exists, whether https is on, and the addresses the consumer's edge reports."""
        return {
            "lan_login": self.enabled(),
            "https": https,
            "dns": dns,
            "server_expires": server_expires,
            "ca_fingerprint": ca_fingerprint,
            "open_url": open_url,
            "named_trust_url": named_trust_url,
            "targets": targets or [],
        }
