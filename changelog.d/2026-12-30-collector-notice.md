app: a missed collector and a stale analysis show on every page

- Fixed: the board already computed `lapsed` per signal source and `synth_stale` for the analysis, and no page read either. Both now show as a warning in the notice tray of every page, with a link to the scheduled jobs.
- Added: `app/src/components/CollectorNotice.tsx`, `app/src/lib/collectorNotices.ts` and tests.
- Adoption risk: none without a collector schedule, where the server writes no verdict and nothing shows. With it set, a source that is late now raises a notice.
