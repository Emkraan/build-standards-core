lanes: a cancelled duplicate check no longer holds a pull request out of the merge queue

- Fixed: when two runs of one check start together and the first is cancelled, the code host can refuse the enqueue although the later run passed. The enqueue now re-runs a cancelled run that a later success of the same check replaced, waits for it and tries once more.
- Changed: each run is re-run at most once per head, recorded in `queue-heal.json`. A cancelled check with no later success, an unreadable check list or an unreadable record re-runs nothing.
- Adoption risk: low. It acts only on a refusal that names a cancelled check, and an approval can take up to 90 seconds longer in that case.
