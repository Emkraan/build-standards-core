core ci: the attribution check runs on the documented Python floor again

- Fixed: `cmd_attribution` in the overlay's `core-ci.py` called `zip(..., strict=True)`, which needs Python 3.10. The floor for every shipped script and for core CI is 3.9, where that call raises `TypeError: zip() takes no keyword arguments`, so the attribution check failed on every pull request of a consumer whose runner carries 3.9, and the consumer's own test of its preflight failed with it. The same length check is now written on the floor.
- Added: a test that every shipped Python file parses on the floor, and that none calls a keyword the floor lacks. Syntax newer than the floor fails to parse, but a newer runtime API parses everywhere and raises only when the line runs, which is how this one reached consumers.
- Adoption risk: none. The check behaves as before on a newer interpreter and now also on the floor.
