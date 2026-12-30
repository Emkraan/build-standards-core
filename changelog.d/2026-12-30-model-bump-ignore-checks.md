model bump lane: a check that always fails by design no longer holds a bump

- Fixed: the model bump lane reads `ignore_checks_regex` (target default, or the policy file it already loads) and drops matching check names before it decides, the same way the own pull request lane already does. A repository that carries a check which always fails by design, such as a preview deployment the host refuses for a non member author, kept a bump pull request with every real check green held for ever, and the lane reports a held head only once, so it also went quiet about it.
- Added: tests for the ignored check, a real red check still holding, a pending check still waiting, and an unreadable pattern ignoring nothing (fail closed).
- Adoption risk: none by default. No pattern is set unless a consumer sets one, and then only the names it matches stop counting.
