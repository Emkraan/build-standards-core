spend: Team seats are numbered and an estimate is told apart from the billed spend

- Changed: the Spend page numbers the Team seats (Team 1, Team 2) in pool order when there is more than one account of that kind, follows the seat in use for the session and weekly tiles, and says the next account serves when a weekly cap is reached. A single seat reads as before. A card shows the account email when the provider sends one, and a standby or last resort badge instead of fallback.
- Added: `server/modules/model_accounts.py` passes the optional `email`, `auth` (a short lowercase word) and `token_expires_utc` of a reading, and a `spend` flagged `estimate` with `estimate_note` and `estimate_since_utc`. An estimate is not recorded as a billed spend snapshot.
- Changed: a spend flagged as an estimate is labelled Hermes estimate on the tile, the card and the daily chart note, and it is never used as the billed base of the month projection or of the outside Hermes figure.
- Added: 2 tests in `server/modules/model_accounts_test.py` and 4 in `app/tests/spendSeats.test.mjs` (wired into `npm test`). DESIGN 12 model accounts paragraph names the optional fields.
- Adoption risk: low. A provider that sends none of the new fields gets the page as before. The seat number needs a second Team account to show.
