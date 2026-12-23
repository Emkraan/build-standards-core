freeze: one stamp reader for the board and the merge side

- Fixed: a freeze window stamp with a UTC offset crashed the board and two lanes, and read as no freeze in the
  bypass lane. It is now converted to the file's zone (#465).
- Changed: a window whose stamps cannot be read holds merges, has no bypass and is named on the board header
  (`unreadable` in freeze.json). A freeze file that exists but cannot be parsed holds the own pull request lane.
- Changed: an open ended window is on in every reader, and a go-live never holds a merge (12.98).
- Added: `opscenter/engine/freeze_stamp.py`.
- Adoption risk: low. A file with well formed naive stamps reads as before.
