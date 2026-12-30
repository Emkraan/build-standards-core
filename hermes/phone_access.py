#!/usr/bin/env python3
"""Set up and check phone access to the agent over its API server (standards/hermes-api-access.md).

One command line for the whole procedure, stdlib only, Python 3.9. It holds no host, address or
account value: every machine-only value is a parameter.

  plugin           install the pinned push plugin (rule hermes-api-access.6). With --check it changes
                   nothing and exits 1 when the installed plugin differs from the pin
  key              stage the API server flag and a bearer key in the agent env file, only when missing
  tls              create the private certificate authority and the edge certificate, only when missing
  edge             run the reference TLS edge in front of the loopback API server. It also serves the public
                   trust page and the authority certificate (rule hermes-api-access.11.3) and forks a chat the
                   phone does not own so a send works (rule hermes-api-access.12, off with --no-fork-on-send)
  install          write the edge's service definition, load it and keep it running after a reboot, safe
                   to run again (rules hermes-api-access.9 and 11.1)
  start, stop, restart, health
                   run the installed edge service from the command line: start loads it (or kicks a loaded one that is
                   not running), stop unloads it, restart kicks it and waits until it runs again, health reads the
                   service, both listeners and a TLS handshake and exits 1 when any of them is not ok
  status           read the service state and the certificate as they are now, never from a file the
                   installer wrote (rules hermes-api-access.11.1 and 11.2). Prints JSON
  pair             run the plugin's own pair command on this host (it shows the one-time link as a QR)
  gateway-check    prove the gateway log lists only the API server as connected (rule hermes-api-access.8)

The plugin source is data. The registry entry for the plugin in hermes/tools.json carries `pin`
(repository, path, commit, version). A consumer overrides any field with --pin-file (KEY=value lines,
keys repository, path, commit and version) or with --repository, --path, --commit and --version. The
order is parameter, then pin file, then registry. A consumer whose plugin source is private supplies
its own source this way and the core never names it.

Exit codes: 0 ok, 1 drift or a failed check, 2 a bad parameter or pin.
Nothing here prints the API key or a pairing link.
"""

from __future__ import annotations

import argparse
import contextlib
import html
import http.client
import json
import os
import plistlib
import re
import secrets
import select
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "hermes" / "tools.json"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PIN_KEYS = ("repository", "path", "commit", "version")
KEY_NAME = "API_SERVER_KEY"
FLAG_NAME = "API_SERVER_ENABLED"
KEY_MIN = 16
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


class UsageError(Exception):
    """A bad parameter or pin: the command exits 2."""


def agent_home(arg: str | None) -> Path:
    return Path(arg or os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()


# ---- plugin: the pinned source and its drift check ----------------------------------------------


def read_pin_file(path: Path) -> dict:
    out: dict = {}
    for line in path.read_text(encoding="utf8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in PIN_KEYS:
            out[key.strip()] = value.strip()
    return out


def resolve_pin(entry_id: str, overrides: dict, pin_file: str | None) -> tuple[dict, str]:
    """(pin, plugin name). Parameter over pin file over registry, and the commit must be a full sha."""
    tools = json.loads(REGISTRY.read_text(encoding="utf8"))["tools"]
    entry = next((t for t in tools if t.get("id") == entry_id), None)
    if not entry or "plugin" not in entry:
        raise UsageError(f"{entry_id}: no plugin entry in hermes/tools.json")
    pin = dict(entry.get("pin") or {})
    if pin_file:
        try:
            pin.update({k: v for k, v in read_pin_file(Path(pin_file).expanduser()).items() if v})
        except OSError as exc:
            raise UsageError(f"pin file {pin_file}: {exc.strerror}") from exc
    pin.update({k: v for k, v in overrides.items() if v})
    missing = [k for k in ("repository", "path", "commit") if not pin.get(k)]
    if missing:
        raise UsageError(
            f"{entry_id}: no {', '.join(missing)} in the registry, the pin file or the parameters"
        )
    if not SHA_RE.match(pin["commit"]):
        raise UsageError(
            f"{entry_id}: commit must be a full 40 character sha, never a branch or tag"
        )
    return pin, entry["plugin"]


def installed_commit(dest: Path) -> str:
    try:
        return (dest / ".pinned-sha").read_text(encoding="utf8").strip()
    except OSError:
        return ""


def fetch_plugin(pin: dict, work: Path) -> Path:
    """Fetch exactly the pinned commit and return the plugin directory. Raises RuntimeError on any mismatch."""

    def git(*args: str) -> str:
        r = subprocess.run(
            ["git", "-C", str(work), *args], capture_output=True, text=True, timeout=300
        )
        if r.returncode != 0:
            raise RuntimeError(f"git {args[0]} failed: {(r.stdout + r.stderr).strip()[-300:]}")
        return r.stdout.strip()

    git("init", "-q")
    git("fetch", "-q", "--depth", "1", pin["repository"], pin["commit"])
    if git("rev-parse", "FETCH_HEAD") != pin["commit"]:
        raise RuntimeError("the fetched commit does not match the pin")
    r = subprocess.run(
        ["git", "-C", str(work), "archive", "FETCH_HEAD", pin["path"]],
        capture_output=True,
        timeout=300,
    )
    if r.returncode != 0:
        raise RuntimeError(f"path {pin['path']} is not in commit {pin['commit'][:12]}")
    subprocess.run(["tar", "-x", "-C", str(work)], input=r.stdout, check=True, timeout=300)
    src = work / pin["path"]
    if not (src / "plugin.yaml").is_file():
        raise RuntimeError(f"no plugin.yaml at {pin['path']} in {pin['commit'][:12]}")
    return src


def yaml_version(plugin_yaml: Path) -> str:
    m = re.search(r"^version:\s*\"?([^\s\"]+)", plugin_yaml.read_text(encoding="utf8"), re.M)
    return m.group(1) if m else ""


def cmd_plugin(args: argparse.Namespace) -> int:
    pin, plugin = resolve_pin(
        args.id,
        {k: getattr(args, k) for k in PIN_KEYS},
        args.pin_file,
    )
    dest = agent_home(args.home) / "plugins" / plugin
    have = installed_commit(dest)
    print(f"pinned:    {pin['commit']} {pin.get('version', '')}".rstrip())
    print(f"installed: {have or 'none'}")
    if args.check:
        if have == pin["commit"] and (dest / "plugin.yaml").is_file():
            print("ok")
            return 0
        print("drift")
        return 1
    if have == pin["commit"] and (dest / "plugin.yaml").is_file():
        print(f"{plugin} already at the pinned commit")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                src = fetch_plugin(pin, Path(tmp))
            except (RuntimeError, subprocess.SubprocessError) as exc:
                print(f"not installed: {exc}", file=sys.stderr)
                return 1
            got = yaml_version(src / "plugin.yaml")
            if pin.get("version") and got != pin["version"]:
                print(
                    f"not installed: plugin.yaml says {got or 'nothing'}, the pin says "
                    f"{pin['version']}. Review the commit and update the pin.",
                    file=sys.stderr,
                )
                return 1
            staged = dest.with_name(dest.name + ".new")
            shutil.rmtree(staged, ignore_errors=True)
            shutil.copytree(src, staged)
            (staged / ".pinned-sha").write_text(pin["commit"] + "\n", encoding="utf8")
            shutil.rmtree(dest, ignore_errors=True)
            os.replace(staged, dest)
        print(f"installed {plugin} {got} at {pin['commit'][:12]}")
        print("A new plugin version loads at the next gateway restart.")
    if args.no_enable:
        return 0
    r = subprocess.run(["hermes", "plugins", "enable", plugin], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"enable failed: {(r.stdout + r.stderr).strip()[-300:]}", file=sys.stderr)
        return 1
    return 0


# ---- key: stage the API server once --------------------------------------------------------------


def env_value(env: Path, name: str) -> str:
    try:
        for line in env.read_text(encoding="utf8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip("\"'")
    except OSError:
        pass
    return ""


def cmd_key(args: argparse.Namespace) -> int:
    env = Path(args.env_file).expanduser() if args.env_file else agent_home(args.home) / ".env"
    add = []
    made = False
    if len(env_value(env, KEY_NAME)) < KEY_MIN:
        add.append(f"{KEY_NAME}={secrets.token_urlsafe(32)}")
        made = True
    if env_value(env, FLAG_NAME).lower() not in ("true", "1", "yes"):
        add.append(f"{FLAG_NAME}=true")
    if add:
        env.parent.mkdir(parents=True, exist_ok=True)
        existing = env.read_text(encoding="utf8") if env.exists() else ""
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        fd = os.open(env, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf8") as fh:
            fh.write(prefix + "\n".join(add) + "\n")
    if env.exists():
        os.chmod(env, 0o600)
    length = len(env_value(env, KEY_NAME))
    # The name, the length and a boolean only, never the value (rule hermes-api-access.2).
    print(f"{KEY_NAME}: length {length}, ok {length >= KEY_MIN}, created now {made}")
    print("The API server starts at the next gateway restart.")
    return 0 if length >= KEY_MIN else 1


# ---- tls: a private authority and the edge certificate -------------------------------------------


def openssl(*args: str, cwd: Path | None = None) -> str:
    r = subprocess.run(["openssl", *args], capture_output=True, text=True, cwd=cwd, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"openssl {args[0]} failed: {(r.stdout + r.stderr).strip()[-300:]}")
    return r.stdout


def covers(meta: dict, hosts: list[str], ips: list[str]) -> bool:
    return sorted(meta.get("hosts", [])) == sorted(hosts) and sorted(meta.get("ips", [])) == sorted(
        ips
    )


def strong_leaf(leaf: Path) -> bool:
    """False for a certificate a phone refuses: a SHA-1 signature, which some openssl builds still use by
    default when signing a request, or no authority key identifier."""
    text = openssl("x509", "-in", str(leaf), "-noout", "-text")
    return "sha1" not in text.lower() and "Authority Key Identifier" in text


def cmd_tls(args: argparse.Namespace) -> int:
    hosts, ips = args.host, args.ip
    if not hosts and not ips:
        raise UsageError("tls needs at least one --host or --ip: the names the edge is reached by")
    d = Path(args.dir).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    meta_file = d / "meta.json"
    try:
        meta = json.loads(meta_file.read_text(encoding="utf8"))
    except (OSError, ValueError):
        meta = {}
    leaf, leaf_key = d / "edge.crt", d / "edge.key"
    ca, ca_key = d / "ca.crt", d / "ca.key"
    if ca.is_file() and ca_key.is_file():
        print("authority present, kept")
    else:
        openssl("ecparam", "-genkey", "-name", "prime256v1", "-noout", "-out", str(ca_key))
        (d / "ca.cnf").write_text(
            "[req]\ndistinguished_name=dn\nx509_extensions=v3\nprompt=no\n[dn]\nCN=Private edge authority\n"
            "[v3]\nbasicConstraints=critical,CA:true\nkeyUsage=critical,keyCertSign,cRLSign\n"
            "subjectKeyIdentifier=hash\n",
            encoding="utf8",
        )
        openssl(
            "req", "-x509", "-new", "-sha256", "-key", str(ca_key), "-days", str(args.ca_days),
            "-config", str(d / "ca.cnf"), "-out", str(ca),
        )  # fmt: skip
        meta = {}
        print("authority created")
    fresh = (
        leaf.is_file()
        and leaf_key.is_file()
        and covers(meta, hosts, ips)
        and strong_leaf(leaf)
        and subprocess.run(
            ["openssl", "x509", "-checkend", str(30 * 86400), "-noout", "-in", str(leaf)],
            capture_output=True,
        ).returncode
        == 0
    )
    if fresh:
        print("edge certificate present, covers the names, not expiring within 30 days, kept")
    else:
        alt = [f"DNS.{i + 1}={h}" for i, h in enumerate(hosts)] + [
            f"IP.{i + 1}={ip}" for i, ip in enumerate(ips)
        ]
        (d / "leaf.cnf").write_text(
            "[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN="
            + (hosts or ips)[0]
            + "\n[v3]\nbasicConstraints=CA:false\nkeyUsage=digitalSignature\n"
            "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n"
            "subjectAltName=@alt\n[alt]\n" + "\n".join(alt) + "\n",
            encoding="utf8",
        )
        openssl("ecparam", "-genkey", "-name", "prime256v1", "-noout", "-out", str(leaf_key))
        openssl(
            "req", "-new", "-key", str(leaf_key), "-config", str(d / "leaf.cnf"),
            "-out", str(d / "edge.csr"),
        )  # fmt: skip
        openssl(
            "x509", "-req", "-sha256", "-in", str(d / "edge.csr"), "-CA", str(ca), "-CAkey", str(ca_key),
            "-CAserial",
            str(d / "ca.srl"),
            "-CAcreateserial", "-days", str(args.days), "-extfile", str(d / "leaf.cnf"),
            "-extensions", "v3", "-out", str(leaf),
        )  # fmt: skip
        meta = {"hosts": hosts, "ips": ips}
        print("edge certificate issued")
    meta_file.write_text(json.dumps(meta), encoding="utf8")
    for f in (ca_key, leaf_key, meta_file):
        os.chmod(f, 0o600)
    fp = openssl("x509", "-in", str(ca), "-noout", "-fingerprint", "-sha256").strip()
    print(f"install this certificate on the phone and trust it: {ca}")
    print(fp)
    return 0


# ---- certificate facts and the trust page (rules hermes-api-access.11.2 and 11.3) -----------------

TRUST_PATH = "/lan-trust"
CA_PATH = "/lan-trust/ca.crt"
DEFAULT_PORT = 9123
DEFAULT_TRUST_PORT = 9124


def _openssl_text(*args: str) -> str | None:
    """The output of one openssl call, or None for any failure: an unreadable file never reads as fine."""
    try:
        r = subprocess.run(["openssl", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _not_after(text: str) -> str | None:
    m = re.search(r"notAfter=(.+)", text)
    if not m:
        return None
    try:
        when = datetime.strptime(" ".join(m.group(1).split()), "%b %d %H:%M:%S %Y GMT")
    except ValueError:
        return None
    return when.replace(tzinfo=timezone.utc).strftime("%Y-%m-%d")


def _fingerprint(text: str) -> str | None:
    m = re.search(r"Fingerprint=([0-9A-Fa-f:]{95})\b", text)
    return m.group(1).upper() if m else None


def certificate_facts(tls_dir: Path, addresses: list[str] | None = None) -> dict:
    """What the certificate files say right now: expiry, the names and addresses it covers, the authority
    fingerprint. ok is false for an unreadable file, an expired certificate, or an address in
    `addresses` that the certificate does not cover. Never raises."""
    out = {
        "ok": False,
        "reasons": [],
        "server_expires": None,
        "ca_expires": None,
        "names": [],
        "ips": [],
        "ca_fingerprint": None,
        "uncovered": [],
    }
    leaf, ca = tls_dir / "edge.crt", tls_dir / "ca.crt"
    end = _openssl_text("x509", "-in", str(leaf), "-noout", "-enddate")
    full = _openssl_text("x509", "-in", str(leaf), "-noout", "-text")
    ca_end = _openssl_text("x509", "-in", str(ca), "-noout", "-enddate", "-fingerprint", "-sha256")
    if end is None or full is None:
        out["reasons"].append("the edge certificate cannot be read")
    else:
        out["server_expires"] = _not_after(end)
        m = re.search(r"Subject Alternative Name:[^\n]*\n\s*([^\n]+)", full)
        for part in (m.group(1) if m else "").split(","):
            kind, _, value = part.strip().partition(":")
            if kind == "DNS" and value:
                out["names"].append(value)
            elif kind == "IP Address" and value:
                out["ips"].append(value)
        expired = subprocess.run(
            ["openssl", "x509", "-checkend", "0", "-noout", "-in", str(leaf)], capture_output=True
        ).returncode
        if expired != 0:
            out["reasons"].append("the edge certificate has expired")
    if ca_end is None:
        out["reasons"].append("the authority certificate cannot be read")
    else:
        out["ca_expires"] = _not_after(ca_end)
        out["ca_fingerprint"] = _fingerprint(ca_end)
        if not out["ca_fingerprint"]:
            out["reasons"].append("the authority fingerprint cannot be read")
    covered = {x.lower() for x in out["names"]} | set(out["ips"])
    out["uncovered"] = [a for a in (addresses or []) if a.lower() not in covered]
    if out["uncovered"]:
        out["reasons"].append("the certificate does not cover: " + ", ".join(out["uncovered"]))
    out["ok"] = not out["reasons"] and out["server_expires"] is not None
    return out


def default_route_address() -> str | None:
    """The address of this host on its default route, found without sending a packet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return None


def trust_addresses(facts: dict) -> list[str]:
    """Every address in the certificate, the default route first, then the other addresses, then names."""
    first = default_route_address()
    ips = sorted(facts["ips"], key=lambda ip: (ip != first, ip))
    return ips + sorted(facts["names"])


def trust_page(facts: dict, trust_port: int, edge_port: int) -> bytes:
    """The public trust page: the authority fingerprint, steps for iPhone and Android and one link per address."""
    esc = html.escape
    base = (lambda a: f"http://{a}:{trust_port}{TRUST_PATH}") if trust_port else (
        lambda a: f"https://{a}:{edge_port}{TRUST_PATH}"
    )  # fmt: skip
    links = "".join(
        f'<li><a href="{esc(base(a))}">{esc(a)}</a></li>' for a in trust_addresses(facts)
    )
    fp = esc(facts.get("ca_fingerprint") or "unknown")
    body = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        "<title>Trust this host</title></head><body>"
        "<h1>Trust this host</h1>"
        f'<p><a href="{CA_PATH}">Download the authority certificate</a> (ca.crt, public).</p>'
        f"<p>SHA-256 fingerprint to compare after installing: <code>{fp}</code></p>"
        "<h2>iPhone</h2><ol>"
        "<li>Tap Download the authority certificate above, then Allow.</li>"
        "<li>Open Settings, General, VPN &amp; Device Management, tap the downloaded profile, "
        "then Install.</li>"
        "<li>Open Settings, General, About, Certificate Trust Settings and turn the certificate on. "
        "The app cannot connect until this is on.</li>"
        "<li>Go back to the Ops Center on the computer for the next step.</li></ol>"
        "<h2>Android</h2><ol>"
        "<li>Open Settings, Security, Encryption and credentials, Install a certificate.</li>"
        "<li>Choose CA certificate (not VPN and app user certificate) and select the download.</li>"
        "</ol>"
        f"<h2>Addresses</h2><p>Use the address your phone can reach.</p><ul>{links}</ul>"
        "</body></html>"
    )
    return body.encode("ascii", "replace")


def serve_trust(handler, trust: dict) -> bool:
    """Answer the two public trust paths on a request handler. True when it answered, so the caller stops.
    Only the authority's public certificate is ever read, by a fixed name, and never the key."""
    path = handler.path.split("?", 1)[0]
    if handler.command not in ("GET", "HEAD") or path not in (TRUST_PATH, CA_PATH):
        return False
    d = Path(trust["dir"])
    if path == CA_PATH:
        try:
            data = (d / "ca.crt").read_bytes()
        except OSError:
            handler.send_error(404, "no authority certificate")
            return True
        if b"BEGIN CERTIFICATE" not in data or b"PRIVATE KEY" in data:
            handler.send_error(404, "no authority certificate")
            return True
        ctype = "application/x-x509-ca-cert"
        extra = [("Content-Disposition", 'attachment; filename="ca.crt"')]
    else:
        data = trust_page(
            certificate_facts(d), trust.get("trust_port") or 0, trust.get("edge_port") or 0
        )
        ctype, extra = "text/html; charset=utf-8", []
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    for k, v in extra:
        handler.send_header(k, v)
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data)
    return True


def make_trust_handler(trust: dict):
    """The plain http listener: the trust page and the authority certificate, and a redirect to https on the
    host the client typed for anything else. The sign in and the API are never served over it."""

    class Trust(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "edge"

        def log_message(self, format, *args):
            # A request line that never parsed (https sent to this http port) leaves no path to name.
            path = getattr(self, "path", None)
            what = (
                f"{self.command} {path.split('?', 1)[0]}"
                if path
                else "unreadable request, not http"
            )
            getattr(self.server, "log", edge_log)(f"edge-trust: {self.client_address[0]} {what}")

        def _go(self):
            if serve_trust(self, trust):
                return
            facts = certificate_facts(Path(trust["dir"]))
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if host not in {x.lower() for x in facts["names"]} | set(facts["ips"]):
                self.send_error(
                    400, "unknown host"
                )  # never redirect to a name the certificate lacks
                return
            to = f"https://{host}:{trust['edge_port']}{quote(self.path, safe='/?=&%:')}"
            self.send_response(308)
            self.send_header("Location", to)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _go

    return Trust


def serve_trust_listener(bind: str, port: int, trust: dict) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((bind, port), make_trust_handler(trust))
    server.daemon_threads = True
    return server


# ---- edge: the reference TLS front ---------------------------------------------------------------


# ---- fork on send: a chat the phone cannot continue (rule hermes-api-access.12) -------------------

SESSION_ROUTE = re.compile(r"^/api/sessions/([^/?#]+)(/[^?#]*)?$")
CHAT_SUFFIXES = ("/chat", "/chat/stream")
SESSION_ID_HEADER = "X-Hermes-Session-Id"
STREAM_OPENERS = (b"run.started", b"message.started")
PERMISSION_DENIED = (
    b'{"error": {"message": "permission_denied", "type": "invalid_request_error", '
    b'"param": null, "code": "permission_denied"}}'
)


class ForkStore:
    """{original session id: phone-owned copy id}, kept in a file so a restart keeps every pairing.

    The file is written atomically with mode 0600 and holds session ids only, never a key."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.pairs: dict = {}
        try:
            data = json.loads(self.path.read_text(encoding="utf8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            self.pairs = {
                k: v
                for k, v in data.items()
                if isinstance(k, str) and isinstance(v, str) and k and v
            }

    def get(self, original: str) -> str | None:
        return self.pairs.get(original)

    def snapshot(self) -> dict:
        return dict(self.pairs)

    def add(self, original: str, copy: str) -> None:
        self.pairs[original] = copy
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.pairs, indent=2, sort_keys=True), encoding="utf8")
        os.chmod(temp, 0o600)
        os.replace(temp, self.path)


class IdSwap:
    """Streaming replace of the copy's id by the original's across chunk boundaries.

    Only a tail that could be the start of the copy's id is held back, so a streamed answer is never delayed."""

    def __init__(self, copy: str, original: str):
        self.copy, self.original, self.held = copy.encode(), original.encode(), b""

    def feed(self, chunk: bytes) -> bytes:
        data = (self.held + chunk).replace(self.copy, self.original)
        keep = 0
        for size in range(min(len(self.copy) - 1, len(data)), 0, -1):
            if data.endswith(self.copy[:size]):
                keep = size
                break
        self.held = data[len(data) - keep :] if keep else b""
        return data[: len(data) - keep] if keep else data

    def flush(self) -> bytes:
        out, self.held = self.held, b""
        return out


def session_route(path: str):
    """(session id, suffix) for /api/sessions/{id}[/rest], else None. The suffix is "" for the bare session."""
    found = SESSION_ROUTE.match(path.partition("?")[0])
    return (found.group(1), found.group(2) or "") if found else None


def turn_target(method: str, path: str, body: bytes | None):
    """(asked session id, build) for a request that starts a turn, else None.

    build(session id) gives the (path, body) to send for that session. Two shapes exist: the session
    chat routes (id in the path) and POST /v1/runs (id in the JSON body, what a phone app sends)."""
    if method != "POST":
        return None
    route = session_route(path)
    if route and route[1] in CHAT_SUFFIXES:
        query = path.partition("?")[2]
        return route[0], lambda sid: (
            f"/api/sessions/{sid}{route[1]}" + (f"?{query}" if query else ""),
            body,
        )
    if path.partition("?")[0].rstrip("/") == "/v1/runs" and body:
        try:
            data = json.loads(body)
        except ValueError:
            return None
        asked = data.get("session_id") if isinstance(data, dict) else None
        if isinstance(asked, str) and asked:
            return asked, lambda sid: (path, json.dumps({**data, "session_id": sid}).encode())
    return None


def is_ownership_refusal(status: int, body: bytes) -> bool:
    """True when the API server refused a turn because another surface owns the chat."""
    if status != 409:
        return False
    try:
        return (json.loads(body).get("error") or {}).get("code") == "permission_denied"
    except (ValueError, AttributeError):
        return False


def stream_verdict(buffered: bytes):
    """Read the start of a chat stream. True: refused (an error event naming permission_denied).
    False: a real event arrived, so the stream is the answer. None: only openers so far."""
    for block in buffered.split(b"\n\n")[:-1]:
        name = next((ln[7:].strip() for ln in block.split(b"\n") if ln.startswith(b"event:")), b"")
        if name == b"error" and b"permission_denied" in block:
            return True
        if name and name not in STREAM_OPENERS:
            return False
    return None


def hide_copies(rows: list, pairs: dict) -> list:
    """Drop each copy from a session list and carry its activity onto the original the phone knows."""
    copies = set(pairs.values())
    by_id = {r.get("id"): r for r in rows if isinstance(r, dict)}
    out = []
    for row in rows:
        if not isinstance(row, dict) or row.get("id") in copies:
            continue
        twin = by_id.get(pairs.get(row.get("id")))
        if twin:
            row = dict(row)
            for key in ("last_active", "message_count", "preview"):
                if key in twin:
                    row[key] = twin[key]
        out.append(row)
    return out


def make_handler(upstream: str, trust: dict | None = None, forks: ForkStore | None = None):
    parts = urlsplit(upstream)
    host, port = parts.hostname or "127.0.0.1", parts.port or 80

    class Edge(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "edge"

        def log_request(self, code="-", size="-"):
            """One line per answer: method, path and status. The path is cut at the query, which can
            carry a credential, and headers and bodies are never logged."""
            status = getattr(code, "value", code)
            sys.stderr.write(f"edge: {self.command} {self.path.split('?', 1)[0]} -> {status}\n")

        def log_message(self, format, *args):
            pass  # an error answer is already one log_request line with its status

        def _tunnel(self):
            up = socket.create_connection((host, port), timeout=30)
            lines = [f"{self.command} {self.path} HTTP/1.1"]
            lines += [f"{k}: {v}" for k, v in self.headers.items() if k.lower() != "host"]
            lines.insert(1, f"Host: {host}:{port}")
            up.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
            up.settimeout(None)
            self.connection.settimeout(None)
            socks = [self.connection, up]
            self.close_connection = True
            while True:
                ready, _, _ = select.select(socks, [], [], 300)
                if not ready:
                    break
                for s in ready:
                    data = s.recv(65536)
                    if not data:
                        up.close()
                        return
                    (up if s is self.connection else self.connection).sendall(data)
            up.close()

        def _headers(self):
            """The request headers for the upstream. The length is left out: the sender computes it."""
            skip = HOP_BY_HOP | {"host", "content-length"}
            return {k: v for k, v in self.headers.items() if k.lower() not in skip}

        def _open(self, path, body):
            conn = http.client.HTTPConnection(host, port, timeout=300)
            try:
                conn.request(self.command, path, body=body, headers=self._headers())
                return conn, conn.getresponse()
            except OSError:
                conn.close()
                return None, None

        def _swaps(self, resp):
            """One IdSwap per known copy when the answer is JSON or an event stream, else none."""
            if forks is None:
                return []
            kind = resp.getheader("Content-Type") or ""
            if "json" not in kind and "event-stream" not in kind:
                return []
            return [IdSwap(copy, original) for original, copy in forks.snapshot().items()]

        def _relay(self, conn, resp, prefix=b""):
            """Send an upstream answer on. prefix is the part already read from it. A swapped answer
            changes length, so it is sent without a length and closed at the end like a stream."""
            swaps = self._swaps(resp)
            known = resp.getheader("Content-Length") is not None and not swaps
            self.send_response(resp.status)
            for k, v in resp.getheaders():
                low = k.lower()
                if low in HOP_BY_HOP or (low == "content-length" and not known):
                    continue
                if swaps and low == SESSION_ID_HEADER.lower():
                    for swap in swaps:
                        v = swap.feed(v.encode()).decode() + swap.flush().decode()
                self.send_header(k, v)
            if not known:
                self.send_header("Connection", "close")  # a stream (events) ends when upstream ends
                self.close_connection = True
            self.end_headers()

            def push(chunk):
                for swap in swaps:
                    chunk = swap.feed(chunk)
                if chunk:
                    self.wfile.write(chunk)
                    self.wfile.flush()

            if prefix:
                push(prefix)
            while True:
                chunk = resp.read1(65536) if hasattr(resp, "read1") else resp.read(65536)
                if not chunk:
                    break
                push(chunk)
            for index, swap in enumerate(swaps):
                tail = swap.flush()
                for later in swaps[index + 1 :]:
                    tail = later.feed(tail)
                if tail:
                    self.wfile.write(tail)
            conn.close()

        def _answer(self, status, body, kind="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _fork(self, original):
            """Fork a chat the phone cannot continue. The copy's id, or None when Hermes refused."""
            headers = {k: v for k, v in self._headers().items() if k.lower() != "content-type"}
            headers["Content-Type"] = "application/json"
            conn = http.client.HTTPConnection(host, port, timeout=300)
            try:
                conn.request("POST", f"/api/sessions/{original}/fork", body=b"{}", headers=headers)
                answer = conn.getresponse()
                raw = answer.read()
                if answer.status not in (200, 201):
                    return None
                copy = (json.loads(raw).get("session") or {}).get("id")
            except (OSError, ValueError, AttributeError):
                return None
            finally:
                conn.close()
            return copy if isinstance(copy, str) and copy else None

        def _turn(self, asked, build):
            """A turn as asked. On an ownership refusal it is sent again to a phone-owned copy."""
            known = forks.get(asked)
            conn, resp = self._open(*build(known or asked))
            if resp is None:
                return self.send_error(502, "upstream unreachable")
            if known:
                return self._relay(conn, resp)
            refused, prefix = False, b""
            kind = resp.getheader("Content-Type") or ""
            if resp.status == 409:
                prefix = resp.read()
                refused = is_ownership_refusal(409, prefix)
            elif resp.status == 200 and "event-stream" in kind:
                while True:
                    chunk = resp.read1(65536) if hasattr(resp, "read1") else resp.read(65536)
                    if not chunk:
                        break
                    prefix += chunk
                    verdict = stream_verdict(prefix)
                    if verdict is not None:
                        refused = verdict
                        break
            if not refused:
                if resp.status == 409:  # refused for another reason: already read, pass it on
                    conn.close()
                    return self._answer(409, prefix)
                return self._relay(conn, resp, prefix)
            conn.close()
            with forks.lock:
                copy = forks.get(asked) or self._fork(asked)
                if not copy:
                    return self._answer(409, PERMISSION_DENIED)
                forks.add(asked, copy)
            sys.stderr.write("edge: forked a chat so the phone can continue it\n")
            conn, resp = self._open(*build(copy))
            if resp is None:
                return self.send_error(502, "upstream unreachable")
            return self._relay(conn, resp)

        def _list(self, path, body):
            """The plain session list, with each copy hidden and its activity carried to the original."""
            conn, resp = self._open(path, body)
            if resp is None:
                return self.send_error(502, "upstream unreachable")
            raw = resp.read()
            conn.close()
            try:
                data = json.loads(raw)
                data["data"] = hide_copies(data.get("data") or [], forks.snapshot())
                raw = json.dumps(data).encode()
            except (ValueError, AttributeError, TypeError):
                pass  # not a list we can read: pass it on as it came
            self._answer(resp.status, raw, resp.getheader("Content-Type") or "application/json")

        def _proxy(self):
            if trust and serve_trust(self, trust):
                return  # the public trust page needs no key and never reaches the upstream
            if "websocket" in self.headers.get("Upgrade", "").lower():
                return self._tunnel()
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            path = self.path
            if forks is not None:
                target = turn_target(self.command, path, body)
                if target:
                    return self._turn(*target)
                route = session_route(path)
                known = forks.snapshot()
                if route and route[0] in known and not (self.command == "DELETE" and not route[1]):
                    # a request for a forked chat goes to its copy (a bare DELETE names the real chat)
                    query = path.partition("?")[2]
                    path = f"/api/sessions/{known[route[0]]}{route[1]}" + (
                        f"?{query}" if query else ""
                    )
                elif self.command == "GET" and path.partition("?")[0] == "/api/sessions" and known:
                    return self._list(path, body)
            conn, resp = self._open(path, body)
            if resp is None:
                return self.send_error(502, "upstream unreachable")
            self._relay(conn, resp)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_HEAD = _proxy

    return Edge


def edge_log(line: str) -> None:
    sys.stderr.write(line + "\n")


HANDSHAKE_SECONDS = 10


class EdgeServer(ThreadingHTTPServer):
    """The TLS listener. Each handshake runs in its connection's own thread with a time limit, so a
    client that connects and says nothing cannot keep the next one waiting. A failed handshake is one
    log line with the client address and the reason, since that is how a phone that does not trust the
    authority shows up here."""

    daemon_threads = True

    def __init__(self, address, handler, ctx: ssl.SSLContext):
        self.ctx = ctx
        self.log = edge_log
        self.handshake_seconds = HANDSHAKE_SECONDS
        super().__init__(address, handler)

    def finish_request(self, request, client_address):
        request.settimeout(self.handshake_seconds)
        try:
            tls = self.ctx.wrap_socket(request, server_side=True)
        except OSError as exc:  # ssl.SSLError and the timeout are both OSError
            reason = getattr(exc, "reason", None) or type(exc).__name__
            self.log(f"edge: {client_address[0]} handshake failed: {reason}")
            return
        try:
            tls.settimeout(None)
            super().finish_request(tls, client_address)
        except (
            ssl.SSLError
        ) as exc:  # with TLS 1.3 a refused certificate is only heard at the first read
            self.log(f"edge: {client_address[0]} connection failed: {exc.reason}")
        except (ConnectionError, TimeoutError):
            pass  # the client went away
        finally:
            with contextlib.suppress(OSError):
                tls.shutdown(socket.SHUT_WR)
            tls.close()


def serve_edge(
    bind: str,
    port: int,
    upstream: str,
    tls_dir: Path,
    trust: dict | None = None,
    forks: ForkStore | None = None,
) -> ThreadingHTTPServer:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(tls_dir / "edge.crt"), str(tls_dir / "edge.key"))
    return EdgeServer((bind, port), make_handler(upstream, trust, forks), ctx)


def cmd_edge(args: argparse.Namespace) -> int:
    tls_dir = Path(args.dir).expanduser()
    if not (tls_dir / "edge.crt").is_file():
        raise UsageError(f"no edge certificate in {tls_dir}: run the tls command first")
    up = urlsplit(args.upstream)
    if up.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise UsageError("the upstream must be the loopback API server (rule hermes-api-access.1)")
    trust = {"dir": str(tls_dir), "trust_port": args.trust_port, "edge_port": args.port}
    forks = None
    if not args.no_fork_on_send:
        forks = ForkStore(
            Path(args.forks_file).expanduser()
            if args.forks_file
            else agent_home(None) / "phone" / "forks.json"
        )
    server = serve_edge(args.bind, args.port, args.upstream, tls_dir, trust, forks)
    print(f"edge listening on {args.bind}:{args.port} for {args.upstream}", flush=True)
    if args.trust_port:
        plain = serve_trust_listener(args.bind, args.trust_port, trust)
        threading.Thread(target=plain.serve_forever, daemon=True).start()
        print(f"trust page on {args.bind}:{args.trust_port}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


# ---- install and status: the edge as a service the core owns (rules hermes-api-access.9 and 11.1) ----

SERVICE_WAIT = 15.0


def launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=60)


def _domain() -> str:
    return f"gui/{os.getuid()}"


def service_state(label: str, port: int | None = None, trust_port: int | None = None) -> dict:
    """The state the platform reports now. None means it cannot be read, never a guess."""
    out = {"loaded": None, "running": None, "pid": None, "port_open": None, "trust_port_open": None}
    try:
        r = launchctl("print", f"{_domain()}/{label}")
    except (OSError, subprocess.SubprocessError):
        r = None
    if r is not None:
        out["loaded"] = r.returncode == 0
        if r.returncode == 0:
            m = re.search(r"\bpid = (\d+)", r.stdout)
            out["pid"] = int(m.group(1)) if m else None
            out["running"] = bool(m) or bool(re.search(r"state = running", r.stdout))
        else:
            out["running"] = False

    def listening(n):
        if not n:
            return None
        try:
            with socket.create_connection(("127.0.0.1", n), timeout=2):
                return True
        except OSError:
            return False

    out["port_open"], out["trust_port_open"] = listening(port), listening(trust_port)
    return out


def read_override(path: str | None) -> dict:
    """KEY=value lines a consumer keeps beside the service. They are merged into the environment, never replaced."""
    env = {}
    if path:
        try:
            lines = Path(path).expanduser().read_text(encoding="utf8").splitlines()
        except OSError:
            lines = []
        for line in lines:
            k, sep, v = line.partition("=")
            if sep and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k.strip()):
                env[k.strip()] = v.strip()
    return env


def edge_plist(args: argparse.Namespace, log: Path) -> bytes:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "edge",
        "--dir", str(Path(args.dir).expanduser().resolve()),
        "--port", str(args.port),
        "--trust-port", str(args.trust_port),
        "--bind", args.bind,
        "--upstream", args.upstream,
    ]  # fmt: skip
    plist = {
        "Label": args.label,
        "ProgramArguments": cmd,
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }
    env = read_override(args.override_file)
    if env:
        plist["EnvironmentVariables"] = env
    return plistlib.dumps(plist)


def _wait(label: str, want_loaded: bool, wait: float) -> bool:
    end = time.monotonic() + wait
    while True:
        if (launchctl("print", f"{_domain()}/{label}").returncode == 0) == want_loaded:
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.5)


def cmd_install(args: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,100}", args.label):
        raise UsageError("install needs --label, a reverse DNS style service name you choose")
    tls_dir = Path(args.dir).expanduser()
    if not (tls_dir / "edge.crt").is_file():
        raise UsageError(f"no edge certificate in {tls_dir}: run the tls command first")
    if urlsplit(args.upstream).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise UsageError("the upstream must be the loopback API server (rule hermes-api-access.1)")
    if not args.no_key:
        cmd_key(argparse.Namespace(env_file=args.env_file, home=args.home))
    agents = Path(args.agents_dir).expanduser()
    agents.mkdir(parents=True, exist_ok=True)
    log = agent_home(args.home) / "logs" / f"{args.label}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    target = agents / f"{args.label}.plist"
    for old in args.replace_label:
        if old == args.label:
            continue
        gone = agents / f"{old}.plist"
        if gone.exists() and not args.no_load:
            launchctl("bootout", f"{_domain()}/{old}")
            _wait(old, False, SERVICE_WAIT)
        if gone.exists():
            gone.unlink()
            print(f"older service definition removed: {old}")
    want = edge_plist(args, log)
    same = target.is_file() and target.read_bytes() == want
    if not same:
        tmp = target.with_suffix(".plist.tmp")
        tmp.write_bytes(want)
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
    print("service definition " + ("unchanged" if same else "written") + f": {target}")
    if args.no_load:
        return 0
    state = service_state(args.label)
    if same and state["loaded"] and state["running"]:
        print("service loaded and running, kept")
        return 0
    if state["loaded"]:
        launchctl("bootout", f"{_domain()}/{args.label}")
        if not _wait(args.label, False, SERVICE_WAIT):
            print("error: the old agent did not unload", file=sys.stderr)
            return 1
    r = launchctl("bootstrap", _domain(), str(target))
    if r.returncode != 0 or not _wait(args.label, True, SERVICE_WAIT):
        print(
            f"error: the service is not loaded: {(r.stderr or '').strip()[-200:]}", file=sys.stderr
        )
        return 1
    print("service loaded")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    facts = certificate_facts(Path(args.dir).expanduser(), args.address)
    svc = service_state(args.label, args.port, args.trust_port) if args.label else None
    print(
        json.dumps({"certificate": facts, "service": svc, "trust_port": args.trust_port}, indent=2)
    )
    bad = not facts["ok"] or (
        svc is not None and (svc["loaded"] is False or svc["running"] is False)
    )
    return 1 if bad else 0


# ---- start, stop, restart and health: the supported way to run the installed edge (issue 404, item 3) ----------------------------


def _plist_path(args: argparse.Namespace) -> Path:
    return Path(args.agents_dir).expanduser() / f"{args.label}.plist"


def _running(args: argparse.Namespace) -> bool:
    st = service_state(args.label)
    return st["loaded"] is True and st["running"] is True


def _wait_running(args: argparse.Namespace, wait: float) -> bool:
    end = time.monotonic() + wait
    while True:
        if _running(args):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.5)


def cmd_start(args: argparse.Namespace) -> int:
    """Load the installed service, or kick a loaded one that is not running. Never writes a definition: install does that."""
    state = service_state(args.label)
    if state["loaded"] and state["running"]:
        print("service already running")
        return 0
    if state["loaded"]:
        launchctl("kickstart", f"{_domain()}/{args.label}")
    else:
        target = _plist_path(args)
        if not target.is_file():
            raise UsageError(f"no service definition at {target}: run the install command first")
        r = launchctl("bootstrap", _domain(), str(target))
        if r.returncode != 0:
            print(
                f"error: the service did not load: {(r.stderr or '').strip()[-200:]}",
                file=sys.stderr,
            )
            return 1
    if not _wait_running(args, SERVICE_WAIT):
        print("error: the service is not running", file=sys.stderr)
        return 1
    print("service running")
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    """Unload the service. It stays unloaded until start or the next login, because the definition is kept."""
    if service_state(args.label)["loaded"] is False:
        print("service already stopped")
        return 0
    launchctl("bootout", f"{_domain()}/{args.label}")
    if not _wait(args.label, False, SERVICE_WAIT):
        print("error: the service did not unload", file=sys.stderr)
        return 1
    print("service stopped")
    return 0


def cmd_restart(args: argparse.Namespace) -> int:
    """Kick a loaded service so it starts again at once, or start it when it is not loaded."""
    if service_state(args.label)["loaded"]:
        launchctl("kickstart", "-k", f"{_domain()}/{args.label}")
        if not _wait_running(args, SERVICE_WAIT):
            print("error: the service did not come back", file=sys.stderr)
            return 1
        print("service restarted")
        return 0
    return cmd_start(args)


def tls_handshake(port: int, ca: Path | None) -> bool | None:
    """True when the edge completes a TLS handshake on the loopback, checked against the authority when its certificate is there. None when
    the port is closed (a different fact from a failed handshake, and service_state already says it)."""
    try:
        raw = socket.create_connection(("127.0.0.1", port), timeout=3)
    except OSError:
        return None
    with raw:
        if ca and ca.is_file():
            ctx = ssl.create_default_context(cafile=str(ca))
            ctx.verify_flags &= (
                ~ssl.VERIFY_X509_STRICT
            )  # the private authority is not a public CA, so the strict profile does not apply
        else:
            ctx = ssl._create_unverified_context()
        ctx.check_hostname = False
        try:
            with ctx.wrap_socket(raw):
                return True
        except (ssl.SSLError, OSError):
            return False


def cmd_health(args: argparse.Namespace) -> int:
    """One JSON answer for the edge: the service, both ports, the handshake and the certificate. Exit 1 when anything is not ok."""
    tls_dir = Path(args.dir).expanduser() if args.dir else None
    svc = service_state(args.label, args.port, args.trust_port or None)
    handshake = tls_handshake(args.port, (tls_dir / "ca.crt") if tls_dir else None)
    facts = certificate_facts(tls_dir) if tls_dir else None
    checks = {
        "service_running": svc["loaded"] is True and svc["running"] is True,
        "edge_port_open": svc["port_open"] is True,
        "tls_handshake": handshake is True,
        "trust_port_open": True if not args.trust_port else svc["trust_port_open"] is True,
        "certificate_ok": True if facts is None else bool(facts.get("ok")),
    }
    ok = all(checks.values())
    print(json.dumps({"ok": ok, "checks": checks, "service": svc}, indent=2))
    return 0 if ok else 1


# ---- pair: the plugin's own command --------------------------------------------------------------


def cmd_pair(args: argparse.Namespace) -> int:
    _, plugin = resolve_pin(args.id, {}, args.pin_file)
    return subprocess.call(["hermes", plugin, "pair"])


# ---- gateway-check: the retired bot is gone (rule hermes-api-access.8) ---------------------------

CONNECTED = re.compile(r"[^\x00-\x7f] (\S+) connected\s*$")
RUNNING = re.compile(r"Gateway running with (\d+) platform")
STOPPED = re.compile(r"all adapters disconnected")


def connected_platforms(lines) -> tuple[set, int]:
    """The platforms the gateway reported connected in its latest start, and the count it announced."""
    now: set = set()
    last: tuple[set, int] = (set(), -1)
    for line in lines:
        if STOPPED.search(line):
            now = set()
            continue
        m = CONNECTED.search(line)
        if m:
            now.add(m.group(1))
        m = RUNNING.search(line)
        if m:
            last = (set(now), int(m.group(1)))
    return last


def cmd_gateway_check(args: argparse.Namespace) -> int:
    log = (
        Path(args.log).expanduser() if args.log else agent_home(args.home) / "logs" / "gateway.log"
    )
    try:
        with open(log, encoding="utf8", errors="replace") as fh:
            platforms, count = connected_platforms(fh)
    except OSError as exc:
        print(f"cannot read the gateway log {log}: {exc.strerror}", file=sys.stderr)
        return 2
    if count < 0:
        print(
            "no gateway start found in the log: restart the gateway and run this again",
            file=sys.stderr,
        )
        return 2
    print(f"connected: {', '.join(sorted(platforms)) or 'none'} (the gateway announced {count})")
    if platforms == {args.platform} and count == 1:
        print("ok")
        return 0
    print(f"fail: expected only {args.platform}")
    return 1


# ---- command line --------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("--home", help="agent home (default HERMES_HOME or ~/.hermes)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def pin_args(s):
        s.add_argument("--id", default="phone-push", help="registry entry id")
        s.add_argument("--pin-file", help="KEY=value lines: repository, path, commit, version")

    s = sub.add_parser("plugin", help="install the pinned push plugin, or --check it")
    pin_args(s)
    for k in PIN_KEYS:
        s.add_argument(f"--{k}")
    s.add_argument("--check", action="store_true", help="change nothing, exit 1 on drift")
    s.add_argument("--no-enable", action="store_true", help="do not run hermes plugins enable")
    s.set_defaults(fn=cmd_plugin)

    s = sub.add_parser("key", help="stage the API server flag and key once")
    s.add_argument("--env-file")
    s.set_defaults(fn=cmd_key)

    s = sub.add_parser("tls", help="create the private authority and the edge certificate once")
    s.add_argument(
        "--dir", required=True, help="directory for the authority and certificate (mode 0700)"
    )
    s.add_argument("--host", action="append", default=[], help="a DNS name the edge is reached by")
    s.add_argument("--ip", action="append", default=[], help="an IP address the edge is reached by")
    s.add_argument("--days", type=int, default=397)
    s.add_argument("--ca-days", type=int, default=1825)
    s.set_defaults(fn=cmd_tls)

    s = sub.add_parser("edge", help="run the reference TLS edge")
    s.add_argument("--dir", required=True)
    s.add_argument("--port", type=int, default=9123)
    s.add_argument("--bind", default="0.0.0.0")
    s.add_argument("--upstream", default="http://127.0.0.1:8642")
    s.add_argument(
        "--trust-port",
        type=int,
        default=DEFAULT_TRUST_PORT,
        help="plain http port for the public trust page, 0 turns it off",
    )
    s.add_argument(
        "--forks-file",
        default=None,
        help="where the edge keeps its fork pairings (default <agent home>/phone/forks.json)",
    )
    s.add_argument(
        "--no-fork-on-send",
        action="store_true",
        help="turn off fork on send: a chat the phone does not own then answers 409 as Hermes sends it",
    )
    s.set_defaults(fn=cmd_edge)

    s = sub.add_parser("install", help="write, load and verify the edge service, safe to repeat")
    s.add_argument("--dir", required=True, help="the directory of the tls command")
    s.add_argument("--label", required=True, help="the service name, a value you choose")
    s.add_argument("--agents-dir", default="~/Library/LaunchAgents")
    s.add_argument("--port", type=int, default=DEFAULT_PORT)
    s.add_argument("--trust-port", type=int, default=DEFAULT_TRUST_PORT)
    s.add_argument("--bind", default="0.0.0.0")
    s.add_argument("--upstream", default="http://127.0.0.1:8642")
    s.add_argument("--override-file", help="KEY=value lines merged into the service environment")
    s.add_argument(
        "--replace-label", action="append", default=[], help="an older service to remove"
    )
    s.add_argument("--env-file")
    s.add_argument("--no-key", action="store_true", help="do not stage the API key")
    s.add_argument("--no-load", action="store_true", help="write the definition only")
    s.set_defaults(fn=cmd_install)

    s = sub.add_parser("status", help="the service and the certificate as they are now, as JSON")
    s.add_argument("--dir", required=True)
    s.add_argument("--label", help="the service name, to read its state")
    s.add_argument("--port", type=int, default=DEFAULT_PORT)
    s.add_argument("--trust-port", type=int, default=DEFAULT_TRUST_PORT)
    s.add_argument("--address", action="append", default=[], help="an address the page offers")
    s.set_defaults(fn=cmd_status)

    def svc_args(s, with_dir=False):
        s.add_argument("--label", required=True, help="the service name used at install")
        s.add_argument("--agents-dir", default="~/Library/LaunchAgents")
        s.add_argument("--port", type=int, default=DEFAULT_PORT)
        s.add_argument("--trust-port", type=int, default=DEFAULT_TRUST_PORT)
        if with_dir:
            s.add_argument(
                "--dir", help="the directory of the tls command, to read the certificate"
            )

    for name, fn, text in (
        ("start", cmd_start, "start the installed edge service"),
        ("stop", cmd_stop, "stop the edge service, keeping its definition"),
        ("restart", cmd_restart, "restart the edge service and wait until it runs"),
        ("health", cmd_health, "service, ports, TLS handshake and certificate, exit 1 when not ok"),
    ):
        s = sub.add_parser(name, help=text)
        svc_args(s, with_dir=name == "health")
        s.set_defaults(fn=fn)

    s = sub.add_parser("pair", help="run the plugin's own pair command")
    pin_args(s)
    s.set_defaults(fn=cmd_pair)

    s = sub.add_parser("gateway-check", help="the gateway log lists only the API server")
    s.add_argument("--log", help="gateway log (default <home>/logs/gateway.log)")
    s.add_argument("--platform", default="api_server")
    s.set_defaults(fn=cmd_gateway_check)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.fn(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
