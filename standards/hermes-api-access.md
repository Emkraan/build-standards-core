# Hermes API-Only Access and Phone Pairing Standard

Version: 1.3 | Last reviewed: 2026-12-02 | Status: current | Scope: local-ops

This standard covers how a phone app reaches the agent on a host over the gateway's own API server
and nothing else, how that app is paired, how alerts reach the phone while the app is closed, and
how the older surfaces (the dashboard service and a chat-platform bot) are retired. It carries no
host, address, account value of a consumer. Every machine-only value is a parameter in the
consumer's own parameters file. The runnable procedure for the key, the TLS edge, the push plugin,
pairing and the retired bot check is [api-access-setup.md](../hermes/api-access-setup.md).

## 1. One surface, loopback behind a TLS edge

The agent is reached by the desktop app, the command line and the phone app, and the phone app uses
only the gateway's API server. No dashboard service runs, and no second isolated copy of it runs for
the phone. The API server stays bound to loopback. A small TLS edge, signed by the consumer's
private certificate authority, is the only listener on the LAN. It forwards to the API server and
filters (section 4). Beyond that it serves only the public trust page and the authority's public
certificate (section 11). It holds no credential and makes no access decision, so a client that
reaches the edge still needs the key (section 2).

Why: a dashboard sign-in password is effectively shell access to the host, and each extra surface
needs its own credential, its own restart handling and its own exposure review. One surface is one
thing to secure.

## 2. The key lives in one place and is never shown

Authentication is the API server bearer key, at least 16 characters, generated once into the agent
home env file (mode 0600). That file is the only copy. Status views, logs, tests and chat replies
print the key name, its length and a boolean, never the value. A rotation replaces the value in
place and invalidates every earlier pairing code.

## 3. Transport is HTTPS on a private certificate authority

The edge serves HTTPS with a certificate from the consumer's private authority. Plain HTTP is never
offered on the LAN. The certificate covers only the names and addresses the edge is reached by, and
the pairing code (section 5) offers only those hosts. A client without the authority's certificate
fails closed.

## 4. The edge narrows the session list

The phone app should show the sessions the desktop app shows plus its own chats, not every cron run
and tool run in the session store. The edge narrows the plain session list to that set of sources
by rewriting the query or merging one request per source. A request that names a source or a title
passes through unchanged. A client-sent exclusion list is ignored, so the filter cannot be bypassed
by leaving something out. The set of sources is a parameter.

## 5. The pairing code stays on the host

One pairing code is one link that carries the API address, the key and the connection to use. It is
served only to a client on the loopback interface, by POST, and a LAN client gets 403. The Ops
Center or console shows it as a QR for 60 seconds. It is never rendered as text, logged, cached or
placed in a URL query. The hosts it offers are limited to those the edge certificate covers.

The link is the one format the app scans, and the core cannot guess it. A consumer states it as a template with `{host}`, `{port}` and `{key}` and names the
file that holds the key (ops center design 12.113), and the core fills the three values, each percent encoded, at the moment of the request. A consumer
with no template has no code button, and the page says what to set.

## 6. Alerts while the app is closed use a pinned push plugin

Alerts reach a closed app through a push plugin on the agent. The plugin is installed from a
reviewed commit, never from a branch: the registry (`pin` in the `phone-push` entry of
`hermes/tools.json`) records the repository, the path and the full commit as data a consumer can
override, the installer (`python3 hermes/phone_access.py plugin`) verifies the commit it installed,
and its `--check` mode exits non-zero when the installed plugin differs from the pin. A consumer
whose plugin source is private supplies its own repository, path, commit and version with a pin file
or parameters, and the core never names it. The plugin's native handlers ride the API server, so alert
pairing needs no dashboard. Alert pairing from the console wraps the plugin's own pair, list, test
and remove commands, runs on the loopback interface only, shows the one-time link as a QR for 60
seconds and never logs it. Only the scheduled briefing the owner chose is a push. Every other
scheduled job delivers locally.

The push relay can see that a push happened and when. State that in the page that describes alerts.

## 7. Retiring a dashboard service

1. List every script, card and document that names the dashboard (its port, its service label, its
   idle endpoint) and give each a gateway-only replacement in one table before changing anything.
2. Land the replacements and deploy them. A restart tool that relied on the dashboard's idle proof
   now reads the gateway's health twice, restarts through the draining restart command, checks the
   session store for work that is mid-turn, and treats a desktop-app backend as interactive work it
   never restarts or kills. Say plainly what the replacement proves less than the dashboard did.
3. Stop the service last, with the desktop app closed, because the desktop app only starts its own
   backend when it finds none running. Keep the service definition in place (or a copy beside it)
   for one quiet day, then remove it in a follow-up change.
4. Confirm the port is closed, the gateway and the edge answer, and the desktop app has started its
   own backend.

## 8. Retiring a chat-platform bot

Remove its blocks from the agent config and its keys from the env file (including commented-out
old values), take it out of every scheduled job's delivery target, restart the gateway, and check
the gateway log shows only the API server as a connected platform. The check is
`python3 hermes/phone_access.py gateway-check`: it reads the latest gateway start in the log and
exits non-zero when any other platform connected or the gateway announced more than one. Keep a backup of the removed
config in a scratch folder and delete it once the rollback window passes. Revoke the bot token at
the provider, because removing it from the host does not invalidate it. Replace any health check
that read the bot's authorization with a check of the API server's exposure: key length, loopback
bind and no allow-all flags.

## 9. The edge installer is idempotent

The installer for the edge and its service definition can be run again at any time. It stages the
key only when missing, merges any local override file instead of replacing it, removes the older
service definitions if they exist, waits until an unloading agent has gone before it bootstraps the
new one, and exits non-zero when the agent is not loaded at the end. A test of the installer covers
a second run.

## 10. Design assumption: the phone can reach the host

The phone is always on a network that can reach the host. This standard is designed for that case
and verifies nothing about a phone that is not. The pairing code is only issued for hosts the edge
certificate covers (section 3), so a phone away from the host's network needs its own route to the
edge. Providing that route is the consumer's choice, and nothing here builds or plans for it.

## 11. The core runs the edge and shows the real certificate

A phone that cannot reach the edge, or does not trust its certificate, fails with a generic error, so
the console owns the whole path from the host to the phone and states what it reads, never what a
script once wrote.

1. **The core owns the edge's lifecycle.** The installer of section 9 writes the service definition and
   the edge starts, restarts and comes back after a reboot with no terminal step. The console reads
   the service state (loaded, running, port) from the platform's service manager and the listener, not
   from a file the installer wrote, and shows unknown when it cannot read it.
2. **The page shows the certificate as it is on disk.** It reads the expiry, the names the certificate
   covers and its SHA-256 fingerprint from the certificate files at request time. An unreadable file
   or a certificate that does not cover an address the page offers reads as not OK, never as fine.
3. **The edge serves a public trust page and nothing else of its own.** On its own port it serves the
   trust page and the authority's public certificate described in the ops center standard (section 22,
   rule 4) so a phone can install the certificate before it has one. Every other path forwards. The
   edge still holds no credential, makes no access decision and logs no pairing code.

**Acceptance (test):** with a scratch directory and a scratch port, the installer run twice leaves one
service definition, a killed edge is back after the service manager restarts it, the page shows the
expiry and fingerprint of a fixture certificate, a certificate that lacks an address reads as not OK,
and a request for the trust page needs no key while any other path still does.

## 12. The edge forks a chat the phone cannot continue

The agent gives every chat one owning surface so two writers never corrupt a transcript, and its API
server refuses a turn on a chat that another surface (the desktop app or the command line) started. The
phone then shows a permission error on every chat the user began at the desk, while push alerts for the
same chats keep arriving. The fork route of the API server is the supported way across, so the edge uses
it.

1. **A refused turn is forked once and sent to the copy.** The phone starts a turn with a run request that
   carries the chat id in its body (the shape a phone app sends) or with a session chat route. The API
   server refuses it three ways: a 409 with the code `permission_denied` on the run request, the same 409
   on the chat route, and a 200 whose stream carries an `error` event naming `permission_denied` after the
   opening events. On any of them the edge calls the API server's own fork route with the phone's
   credentials, sends the turn again to the copy (the run request with its chat id replaced), and keeps the
   pairing. A chat the phone owns, any other 409 and a fork the API server refuses pass through exactly as
   they came. The agent marks the original as branched, as the command line's branch command does, and the
   user is told so.
2. **The phone sees one chat.** Every later request for the original id goes to the copy, except a delete
   of the bare chat, which names the real one. The copy's id is turned back into the original in the
   session id header and in every JSON and event-stream answer, across chunk boundaries, without delaying
   a streamed answer. The copy is left out of the plain session list and its activity (last activity,
   message count, preview) shows on the original.
3. **The pairing survives a restart and holds no secret.** The edge keeps the pairs in one file, written
   atomically with mode 0600, that holds chat ids only. Its location is a parameter and a switch turns the
   whole behaviour off. This is the one place the edge does more than forward and narrow (sections 1 and
   4): it makes one write on the API server, the fork, and only on a refusal.

**Acceptance (test):** against a fake API server, a refused run request is forked once and the second send
makes no second fork, the chat route and the stream-style refusal are forked too, a phone-owned chat and a
409 for another reason pass through untouched, the phone only ever reads the original id (including an id
split across chunks), the copy is hidden from the list, a pairing is reused by a new edge reading the same
file (mode 0600, no key in it), and a failed fork answers the refusal as it came.
