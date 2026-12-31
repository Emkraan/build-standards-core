sessions: archive again, and check our calls into the agent after an update

- Fixed: finished auto-fix sessions are archived again, and the session-children plugin hides and
  archives again. An agent update had removed the methods both called, and the failure was swallowed.
- Changed: the merge lane reports a failing archive once per distinct error.
- Added: `hermes/after-update/hermes_api_check.py`, which finds calls into the agent that no longer exist,
  and the opt in `api_check` setting that runs it after each agent update.
- Adoption risk: low. The check is off until the after-update settings file asks for it.
