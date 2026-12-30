opscenter: who is out reads addresses from the directory pull

- Fixed: `people/team_away.py` read the address of each report from the parameters list. An entry that holds a name only, which the 1:1 board supports, made every read fail. It now uses the same roster the board uses, with the address from the directory pull.
- Changed: a person with no address is shown with that error and no longer stops the read for the rest. A team with no address at all is an error, never a team that is all in.
- Adoption risk: none. A consumer that lists addresses in its parameters sees no change.
