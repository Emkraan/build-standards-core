opscenter: a refused merge names the code owner team it waits on

- Added: `server/modules/codeowner_wait.py` works out which code owner approval a pull request still needs, and for which files, from CODEOWNERS on the base branch, the changed files and who approved. `live_truth.code_owner_wait` caches it.
- Changed: a platform review card whose merge did not queue names that team and its files. "Retry merge" moves under "More actions" for as long as the approval is missing.
- Changed: the merge queue error no longer prints the merge method in brackets.
- Adoption risk: low. The new read happens only for a card whose merge was refused. It needs a token that can read team membership. Without that the card stays as it was.
