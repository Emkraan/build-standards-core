hermes: the contribution skill covers porting a consumer feature and handing a consumer repo to the porter

- Changed: `hermes/skills/core-improvement-pr/SKILL.md` section 1 asks to confirm with `git grep` that the code lives in the core before planning a core pull request, routes agent runtime defects to the backlog instead, and withdraws an improvement whose measured cost dropped to noise after a local fix.
- Changed: section 3 covers porting a feature built on a consumer (`git apply --check` first, then by hand piece by piece) and the three tiers every piece is sorted into (core, parameter, optional module or slot with a null adapter, where off means no route, no page and no file).
- Changed: section 3 and section 6 describe the change fragment in `changelog.d/` instead of a `CHANGELOG.md` entry, and section 6 adds two bullets, answer a fair review concern in the description, and rerun a hung or failed run only after its cancel has landed.
- Added: section 7, making a consumer repo complete for the core owner (zero mirror drift, synthetic samples with guard and boot tests, a drift audit, a written handoff with a lockstep rule and an unattended session bootstrap).
- Adoption risk: none. Skill text only, no code or setting changes.
