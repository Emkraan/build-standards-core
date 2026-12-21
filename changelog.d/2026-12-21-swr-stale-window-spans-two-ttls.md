opscenter: a long-TTL cached view keeps its stale-while-revalidate window

- Changed: `opscenter/server/modules/swr.py` `cached_at` widens the stale window to at least two TTLs. A view whose TTL reached `MAX_STALE_S` (30 minutes) expired straight into an inline compute, so a page waited on the upstream every time the TTL ran out instead of getting the last value at once and a background refresh. A slow upstream behind such a view made the page wait its full cold time once per TTL.
- Added: `swr_test.py` proves a TTL past `max_stale` still serves the old value at once while one refresh runs.
- Adoption risk: low. Only views with a TTL above half of `max_stale` change, and they now serve a value up to two TTLs old while the refresh runs, the same rule every shorter view already had.
