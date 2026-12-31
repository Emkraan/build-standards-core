ops center: the agent update card drops a check made before the last update

- Fixed: after an update the card went on showing the check made before it, up to 6 hours, so it still offered the release that had just been installed. The button accepted it and the watch kept its item open. `modules/agent_update.py` now records the installed version and the checkout commit each check was made against, drops the verdict when either changed or when it is older than the last update, and starts a new check.
- Added: `check_discarded` on `GET /api/agent-update`, the reason a verdict was dropped, and tests for the card, the button and the watch.
- Adoption risk: low. It reads `HERMES_UPDATE_CHECKOUT`, the setting `hermes/after-update` already uses. With the card off nothing changes.
