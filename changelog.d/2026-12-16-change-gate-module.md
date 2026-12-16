opscenter: an optional change gate switch and waiver module

- Added: `server/modules/change_gate.py` and its slot `server/slots/change_gate.py`. A consumer that sets `OPSCENTER_CHANGE_GATE_PROVIDER` gets `GET /api/change-gate`, `GET /api/change-gate/waivers`, `POST /api/change-gate/bypass` and `POST /api/change-gate/waiver`: a switch for the gate's exemption of the owner's own pull requests, and a per head waiver that says one pull request needs no change. The code host is the provider, so the core names no host, repository or variable.
- Added: the writer rules on both writes: `confirm: true`, `dry_run` runs every guard and writes nothing, the result is read back (a change that did not take is a 502), a failed read before a write refuses it, and every change is logged to `change-gate-log.jsonl`.
- Added: tests for both states in `server/modules/change_gate_test.py`. With no provider no route is registered and no file is created. With a fixture host the tests cover the switch, the case oddity, a failed read, the waiver guards, the 140 character cut, revoke, who counts as active, a host that does not echo the status, a missing provider method and a failed log write.
- Added: the setting `OPSCENTER_CHANGE_GATE_PROVIDER` and a design section.
- Adoption risk: low. Off by default and nothing else changes. A consumer opts in with a provider that supplies the code host methods.
