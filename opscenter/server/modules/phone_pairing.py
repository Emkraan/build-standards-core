"""
phone_pairing.py
Purpose: Pairing and alerts for the phone app, on Platform, Host and access (standards/hermes-api-access.md sections 5 and 6): pair a device,
         list the paired devices, send a test notification, remove one, and show whether the API path is healthy. A provider slot: the
         consumer supplies the push plugin's commands, the core owns the routes, the limits and the rules for the one time link.
Date:    2026-11-21
Notes:   Opt in: with no provider (`OPSCENTER_PHONE_PROVIDER` unset) there are no routes and the page shows the setup steps. The pairing link
         is the one secret here. It is issued only on a request that reaches the server on the loopback with no proxy header (a client that came
         through a forwarding proxy, which is what a LAN client looks like, gets 403), by POST, answered with `Cache-Control: no-store`, and it
         is never logged, cached, stored or put in a URL: the handler returns it once in the body and keeps nothing. The page draws it as a QR
         for 60 seconds and never as text. Test, Remove and the test alert are host only the same way (standards/local-ops-app.md section 22, rule 6) and need `confirm: true` in the body, so a stray request changes nothing.

Provider (`path/to/file.py:ClassName`), every method optional, a missing one is the null default:
         status() -> {api_reachable, edge_covers_host, plugin_pinned, plugin_matches_pin, only_api_connected}   each true, false or null (not known)
         devices() -> [{id, name, kind?, paired_at?, last_seen?}]
         pair() -> {link}                                   one time link, a string
         pair_status() -> {state, detail?}                  state is waiting, paired, expired, failed, cancelled or idle
         pair_cancel() -> {ok}                              ends a pairing that is waiting for the phone
         test(device_id) -> {ok, detail?}
         remove(device_id) -> {ok}
         authorize(headers, action, key) -> actor | falsy   actions phone.read, phone.pair, phone.test, phone.remove, host.read, host.connect, host.test, lan.read, lan.signout
                                                            (the first four are the notifications group, the next three the host connection group)
         The host connection group (the app connection QR, DESIGN 12.108) is separate from the notifications group above:
         connection() -> {state, api_up, front_up, front_port, alerts, alerts_plugin?, addresses, name?}
                         state is not_setup, running or down. alerts is not_installed, not_enabled, not_pinned or ready. addresses are the
                         hosts or IPs the phone can reach. api_up and front_up are true, false or null.
         connect(address) -> {link}                         one time link for one of the listed addresses, a string
         connect_test() -> {ok, detail?}                    whether the app can reach this host from the phone network
         The LAN sign in group (the first card of Device access, DESIGN 12.110, standards/local-ops-app.md section 22) is a third group:
         lan() -> {lan_login, https, dns?, server_expires?, ca_fingerprint?, open_url?, named_trust_url?, targets}   lan_login and https are true,
                  false or null. targets are [{host, trust_url, open_url}], one per address the phone can reach. The core draws a QR of each
                  trust_url and never holds a password, a cookie or a key: the gate and its login stay in the consumer.
         The trusted devices group (the second card, DESIGN 12.111) is part of the same LAN group:
         trusted() -> [{id, label, last_used, expires}]     a device signed in over https. last_used and expires are ISO 8601 times. The consumer
                                                            keeps only a hash of each token, and the core never sees a token.
         signout(device_id) -> {ok}                         ends one trusted device
         signout_all() -> {ok, count?}                      ends every trusted device
Routes:  GET  /api/phone-access           {fetched_utc, status, devices, truncated, error}
         GET  /api/phone-access/connection       {fetched_utc, host_only, connection, error}   host_only true and nothing else when it came through a proxy
         GET  /api/phone-access/lan              {fetched_utc, host_only, lan, error}          host_only true and nothing else when it came through a proxy
         GET  /api/phone-access/trusted          {fetched_utc, host_only, devices, truncated, error}   host_only true and nothing else when it came through a proxy
         POST /api/phone-access/trusted/signout  {id, confirm: true} -> {ok}                  loopback only, 403 otherwise
         POST /api/phone-access/trusted/signout-all  {confirm: true} -> {ok, count}            loopback only, 403 otherwise
         POST /api/phone-access/connection/code  {address} -> {link, address, expires_in: 60}  loopback only, 403 otherwise
         POST /api/phone-access/connection/test  {} -> {ok, detail}                            loopback only, 403 otherwise
         POST /api/phone-access/pair      {link, expires_in: 60}                      loopback only, 403 otherwise
         GET  /api/phone-access/pair/status  {state, detail?}   state is null when the provider cannot say
         POST /api/phone-access/pair/cancel  {ok}               loopback only, 403 otherwise
         POST /api/phone-access/test-alert   {confirm: true} -> {total, sent, failed: [{id, detail}]}   a test to every listed device, loopback only
         POST /api/phone-access/test      {id, confirm: true} -> {ok, detail}   loopback only, 403 otherwise
         POST /api/phone-access/remove    {id, confirm: true} -> {ok}           loopback only, 403 otherwise
API:     read(provider)  read_connection(provider)  read_lan(provider)  read_trusted(provider)  read_pair_status(provider)  register(registry, provider)
"""

from __future__ import annotations

import datetime as dt
import json
import re

import optional_provider as op

MAX_DEVICES = 50
MAX_TEXT = 120
PAIR_SECONDS = 60
ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
STATUS_KEYS = (
    "api_reachable",
    "edge_covers_host",
    "plugin_pinned",
    "plugin_matches_pin",
    "only_api_connected",
)
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-real-ip", "forwarded", "via")
PAIR_STATES = ("waiting", "paired", "expired", "failed", "cancelled", "idle")
MAX_ADDRESSES = 8
ADDRESS_PATTERN = re.compile(r"^[A-Za-z0-9._:\[\]-]{1,80}$")
CONNECTION_STATES = ("not_setup", "running", "down")
ALERT_STATES = ("not_installed", "not_enabled", "not_pinned", "ready")


class Refused(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _text(v):
    return " ".join(str(v if v is not None else "").split())[:MAX_TEXT]


def _tri(v):
    return v if isinstance(v, bool) else None


def _device(d):
    if not isinstance(d, dict) or not ID_PATTERN.match(str(d.get("id", ""))):
        return None
    return {k: (_text(d.get(k)) or None) for k in ("name", "kind", "paired_at", "last_seen")} | {
        "id": str(d["id"])
    }


def read(provider):
    """The page's data. A source that fails is an error and never an empty list, because nothing paired and unable to tell differ."""
    out = {
        "fetched_utc": _now(),
        "status": {k: None for k in STATUS_KEYS},
        "devices": [],
        "truncated": 0,
        "error": None,
    }
    st, dev = op.method(provider, "status"), op.method(provider, "devices")
    try:
        if st:
            got = st()
            if isinstance(got, dict):
                out["status"] = {k: _tri(got.get(k)) for k in STATUS_KEYS}
        if dev:
            rows = dev()
            if not isinstance(rows, list):
                raise TypeError("the devices source did not return a list")
            clean = [d for d in (_device(x) for x in rows) if d]
            out["devices"], out["truncated"] = clean[:MAX_DEVICES], max(0, len(clean) - MAX_DEVICES)
    except Exception as exc:  # noqa: BLE001
        out["error"] = _text(f"the phone access source failed ({type(exc).__name__})")
    return out


def _no_store(payload):
    """A raw 200 answer that carries Cache-Control no-store, for a response that holds a one time link."""
    return (
        200,
        json.dumps(payload).encode(),
        "application/json; charset=utf-8",
        {"Cache-Control": "no-store"},
    )


def _port(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 65536 else None


def _connection(got):
    """The provider's connection answer reduced to known words and clean addresses, so the page never draws a value it did not expect."""
    got = got if isinstance(got, dict) else {}
    seen = []
    for a in got.get("addresses") if isinstance(got.get("addresses"), list) else []:
        a = str(a)
        if ADDRESS_PATTERN.match(a) and a not in seen:
            seen.append(a)
    state = got.get("state")
    alerts = got.get("alerts")
    return {
        "name": _text(got.get("name")) or None,
        "state": state if state in CONNECTION_STATES else "down",
        "api_up": _tri(got.get("api_up")),
        "front_up": _tri(got.get("front_up")),
        "front_port": _port(got.get("front_port")),
        "alerts": alerts if alerts in ALERT_STATES else None,
        "alerts_plugin": _text(got.get("alerts_plugin")) or None,
        "addresses": seen[:MAX_ADDRESSES],
    }


def read_connection(provider):
    """The app connection section's data. No connection method means connection is None and the page shows nothing new. A source that fails
    is an error, never a quiet not set up."""
    out = {"fetched_utc": _now(), "host_only": False, "connection": None, "error": None}
    fn = op.method(provider, "connection")
    if not fn:
        return out
    try:
        out["connection"] = _connection(fn())
    except Exception as exc:  # noqa: BLE001
        out["error"] = _text(f"the connection source failed ({type(exc).__name__})")
    return out


URL_PATTERN = re.compile(r"^https?://[A-Za-z0-9._:\[\]-]{1,100}(/[A-Za-z0-9._~%/-]{0,100})?$")
FINGERPRINT_PATTERN = re.compile(r"^[A-Fa-f0-9:]{64,95}$")


def _url(v):
    v = str(v) if isinstance(v, str) else ""
    return v if URL_PATTERN.match(v) else None


def _lan(got):
    """The provider's LAN sign in answer reduced to booleans, clean addresses and links, so the page never draws a value it did not expect."""
    got = got if isinstance(got, dict) else {}
    targets = []
    for row in got.get("targets") if isinstance(got.get("targets"), list) else []:
        row = row if isinstance(row, dict) else {}
        host, trust, opened = (
            str(row.get("host", "")),
            _url(row.get("trust_url")),
            _url(row.get("open_url")),
        )
        if (
            ADDRESS_PATTERN.match(host)
            and trust
            and opened
            and host not in [t["host"] for t in targets]
        ):
            targets.append({"host": host, "trust_url": trust, "open_url": opened})
    fp = got.get("ca_fingerprint")
    return {
        "lan_login": _tri(got.get("lan_login")),
        "https": _tri(got.get("https")),
        "dns": _text(got.get("dns")) or None,
        "server_expires": _text(got.get("server_expires")) or None,
        "ca_fingerprint": fp if isinstance(fp, str) and FINGERPRINT_PATTERN.match(fp) else None,
        "open_url": _url(got.get("open_url")),
        "named_trust_url": _url(got.get("named_trust_url")),
        "targets": targets[:MAX_ADDRESSES],
    }


def read_lan(provider):
    """The LAN sign in card's data. No lan method means lan is None and the page shows nothing new. A source that fails is an error, never a
    quiet LAN login is off."""
    out = {"fetched_utc": _now(), "host_only": False, "lan": None, "error": None}
    fn = op.method(provider, "lan")
    if not fn:
        return out
    try:
        out["lan"] = _lan(fn())
    except Exception as exc:  # noqa: BLE001
        out["error"] = _text(f"the LAN access source failed ({type(exc).__name__})")
    return out


TIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?(\.\d{1,6})?(Z|[+-]\d{2}:?\d{2})?)?$"
)
MAX_TRUSTED = 25


def _time(v):
    v = str(v) if isinstance(v, str) else ""
    return v if TIME_PATTERN.match(v) else None


def _trusted(row):
    if not isinstance(row, dict) or not ID_PATTERN.match(str(row.get("id", ""))):
        return None
    return {
        "id": str(row["id"]),
        "label": _text(row.get("label")) or str(row["id"]),
        "last_used": _time(row.get("last_used")),
        "expires": _time(row.get("expires")),
    }


def read_trusted(provider):
    """The trusted devices list. No trusted method means an empty list and no card. A source that fails is an error, never an empty list."""
    out = {
        "fetched_utc": _now(),
        "host_only": False,
        "devices": [],
        "truncated": 0,
        "error": None,
        "available": False,
    }
    fn = op.method(provider, "trusted")
    if not fn:
        return out
    out["available"] = True
    try:
        rows = fn()
        if not isinstance(rows, list):
            raise TypeError("the trusted devices source did not return a list")
        clean = [d for d in (_trusted(x) for x in rows) if d]
        out["devices"], out["truncated"] = clean[:MAX_TRUSTED], max(0, len(clean) - MAX_TRUSTED)
    except Exception as exc:  # noqa: BLE001
        out["error"] = _text(f"the trusted devices source failed ({type(exc).__name__})")
    return out


def read_pair_status(provider):
    """Where the pairing in progress stands. A provider that cannot say gives state None, and a failing one is a failed state with its reason."""
    fn = op.method(provider, "pair_status")
    if not fn:
        return {"state": None}
    try:
        got = fn()
    except Exception as exc:  # noqa: BLE001
        return {
            "state": "failed",
            "detail": _text(f"the pairing source failed ({type(exc).__name__})"),
        }
    got = got if isinstance(got, dict) else {}
    out = {"state": got.get("state") if got.get("state") in PAIR_STATES else None}
    if got.get("detail"):
        out["detail"] = _text(got["detail"])
    return out


def loopback_only(headers):
    """Device management goes only to a client on the loopback itself. A forwarding header means a proxy relayed the request, so refuse it."""
    low = {str(k).lower() for k in (headers or {})}
    if low & set(PROXY_HEADERS):
        raise Refused("device management works on the host itself only", 403)


def _id_of(body):
    ident = str((body or {}).get("id", ""))
    if not ID_PATTERN.match(ident):
        raise ValueError("id must be a device id")
    if (body or {}).get("confirm") is not True:
        raise ValueError("confirm must be true")
    return ident


def register(r, provider):
    def get(q):
        op.actor_of(q.headers, provider, "phone.read")
        try:
            loopback_only(q.headers)
        except Refused:  # a LAN client sees the host only note and no status or device (section 22 of the ops center standard, rule 6)
            empty = {
                k: None
                for k in (
                    "api_reachable",
                    "edge_covers_host",
                    "plugin_pinned",
                    "plugin_matches_pin",
                    "only_api_connected",
                )
            }
            return {
                "fetched_utc": _now(),
                "host_only": True,
                "status": empty,
                "devices": [],
                "truncated": 0,
                "error": None,
            }
        return read(provider)

    def pair(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "phone.pair")
        fn = op.method(provider, "pair")
        if not fn:
            raise Refused("the provider has no pair method", 501)
        got = fn()
        link = got.get("link") if isinstance(got, dict) else None
        if not isinstance(link, str) or not link:
            raise Refused("the provider returned no link", 502)
        # Raw answer so the response carries no-store, nothing here keeps, logs or caches the link.
        return _no_store({"link": link, "expires_in": PAIR_SECONDS})

    def connection(q):
        op.actor_of(q.headers, provider, "host.read")
        try:
            loopback_only(q.headers)
        except Refused:
            return {"fetched_utc": _now(), "host_only": True, "connection": None, "error": None}
        return read_connection(provider)

    def lan(q):
        op.actor_of(q.headers, provider, "lan.read")
        try:
            loopback_only(q.headers)
        except Refused:
            return {"fetched_utc": _now(), "host_only": True, "lan": None, "error": None}
        return read_lan(provider)

    def trusted(q):
        op.actor_of(q.headers, provider, "lan.read")
        try:
            loopback_only(q.headers)
        except Refused:
            return {
                "fetched_utc": _now(),
                "host_only": True,
                "devices": [],
                "truncated": 0,
                "error": None,
                "available": True,
            }
        out = read_trusted(provider)
        if not out["available"]:
            raise Refused("the provider has no trusted method", 404)
        return out

    def signout(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "lan.signout")
        ident = _id_of(q.payload())
        if (q.payload() or {}).get("confirm") is not True:
            raise ValueError("confirm must be true")
        fn = op.method(provider, "signout")
        if not fn:
            raise Refused("the provider has no signout method", 501)
        got = fn(ident)
        return {"ok": bool(got.get("ok")) if isinstance(got, dict) else bool(got)}

    def signout_all(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "lan.signout")
        if (q.payload() or {}).get("confirm") is not True:
            raise ValueError("confirm must be true")
        fn = op.method(provider, "signout_all")
        if not fn:
            raise Refused("the provider has no signout_all method", 501)
        got = fn()
        count = got.get("count") if isinstance(got, dict) else None
        return {
            "ok": bool(got.get("ok")) if isinstance(got, dict) else bool(got),
            "count": count
            if isinstance(count, int) and not isinstance(count, bool) and count >= 0
            else None,
        }

    def pair_status(q):
        op.actor_of(q.headers, provider, "phone.read")
        return read_pair_status(provider)

    def pair_cancel(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "phone.pair")
        fn = op.method(provider, "pair_cancel")
        if not fn:
            raise Refused("the provider has no pair_cancel method", 501)
        got = fn()
        return {"ok": bool(got.get("ok")) if isinstance(got, dict) else bool(got)}

    def test_alert(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "phone.test")
        if (q.payload() or {}).get("confirm") is not True:
            raise ValueError("confirm must be true")
        devices, test = op.method(provider, "devices"), op.method(provider, "test")
        if not devices or not test:
            raise Refused("the provider cannot list devices and test them", 501)
        rows = devices()
        if not isinstance(rows, list):
            raise TypeError("the devices source did not return a list")
        sent, failed = 0, []
        for dev in [d for d in (_device(x) for x in rows) if d][:MAX_DEVICES]:
            try:
                got = test(dev["id"])
                ok = bool(got.get("ok")) if isinstance(got, dict) else bool(got)
                detail = _text(got.get("detail")) if isinstance(got, dict) else ""
            except Exception as exc:  # noqa: BLE001
                ok, detail = False, _text(f"the test failed ({type(exc).__name__})")
            if ok:
                sent += 1
            else:
                failed.append({"id": dev["id"], "detail": detail or None})
        return {"total": sent + len(failed), "sent": sent, "failed": failed}

    def connect(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "host.connect")
        address = str((q.payload() or {}).get("address", ""))
        fn = op.method(provider, "connect")
        if not fn:
            raise Refused("the provider has no connect method", 501)
        now = read_connection(provider)["connection"] or {}
        if address not in now.get("addresses", []):
            raise ValueError("address must be one of the listed addresses")
        if now.get("state") != "running":
            raise Refused("the app connection is not running", 409)
        got = fn(address)
        link = got.get("link") if isinstance(got, dict) else None
        if not isinstance(link, str) or not link:
            raise Refused("the provider returned no link", 502)
        return _no_store({"link": link, "address": address, "expires_in": PAIR_SECONDS})

    def connect_test(q):
        loopback_only(q.headers)
        op.actor_of(q.headers, provider, "host.test")
        fn = op.method(provider, "connect_test")
        if not fn:
            raise Refused("the provider has no connect_test method", 501)
        got = fn()
        out = {"ok": bool(got.get("ok")) if isinstance(got, dict) else bool(got)}
        if isinstance(got, dict) and got.get("detail"):
            out["detail"] = _text(got["detail"])
        return out

    def act(name, method):
        def run(q):
            loopback_only(q.headers)
            op.actor_of(q.headers, provider, f"phone.{name}")
            ident = _id_of(q.payload())
            fn = op.method(provider, method)
            if not fn:
                raise Refused(f"the provider has no {method} method", 501)
            got = fn(ident)
            ok = bool(got.get("ok")) if isinstance(got, dict) else bool(got)
            out = {"ok": ok}
            if isinstance(got, dict) and got.get("detail"):
                out["detail"] = _text(got["detail"])
            return out

        return run

    r.add("GET", "/api/phone-access", get, name="phone_pairing.get")
    r.add("POST", "/api/phone-access/pair", pair, name="phone_pairing.pair")
    r.add("POST", "/api/phone-access/test", act("test", "test"), name="phone_pairing.test")
    r.add("POST", "/api/phone-access/remove", act("remove", "remove"), name="phone_pairing.remove")
    r.add("GET", "/api/phone-access/connection", connection, name="phone_pairing.connection")
    r.add("POST", "/api/phone-access/connection/code", connect, name="phone_pairing.connect")
    r.add(
        "POST", "/api/phone-access/connection/test", connect_test, name="phone_pairing.connect_test"
    )
    r.add("GET", "/api/phone-access/lan", lan, name="phone_pairing.lan")
    r.add("GET", "/api/phone-access/trusted", trusted, name="phone_pairing.trusted")
    r.add("POST", "/api/phone-access/trusted/signout", signout, name="phone_pairing.signout")
    r.add(
        "POST",
        "/api/phone-access/trusted/signout-all",
        signout_all,
        name="phone_pairing.signout_all",
    )
    r.add("GET", "/api/phone-access/pair/status", pair_status, name="phone_pairing.pair_status")
    r.add("POST", "/api/phone-access/pair/cancel", pair_cancel, name="phone_pairing.pair_cancel")
    r.add("POST", "/api/phone-access/test-alert", test_alert, name="phone_pairing.test_alert")
