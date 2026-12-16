opscenter: the freeze bypass has an optional route layer

- Added: `server/modules/freeze_bypass_routes.py` and its slot `server/slots/freeze_bypass.py`. A consumer that sets `OPSCENTER_FREEZE_BYPASS_PROVIDER` gets `GET /api/freeze-bypass`, `POST /api/freeze-bypass/pr` and `POST /api/freeze-bypass/all` over the existing human freeze bypass engine. Every write needs `confirm: true`, `dry_run: true` writes nothing, the change is read back from the store and a switch that did not take answers 502.
- Added: tests for both states, in `server/modules/freeze_bypass_routes_test.py`. With no provider no route is registered, nothing is imported and no file is created. With a fixture provider the routes cover one pull request, the all switch, qualification, a failing code host read, no freeze window and a refused authorizer.
- Added: the setting `OPSCENTER_FREEZE_BYPASS_PROVIDER` (the fold regenerates the settings table), and a paragraph in `opscenter/DESIGN.md` 12.53.
- Adoption risk: low. Off by default and the engine is unchanged. A consumer opts in with a provider that supplies `authorize`, `read_pr`, `self_login` and optionally `freeze_file`.
