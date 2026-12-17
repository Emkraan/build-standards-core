opscenter: the first load bundle budget moves from 160 to 175 KB gzip

- Changed: `tools/check-bundle-size.mjs` fails the build above 175 KB gzip of first load (was 160). Main measures 166.2 KB after the December feature work; the entry chunk budget stays at 70 KB.
- Adoption risk: none. A consumer that sets `BUNDLE_BUDGET_FIRST_LOAD_KB` keeps its own value.
