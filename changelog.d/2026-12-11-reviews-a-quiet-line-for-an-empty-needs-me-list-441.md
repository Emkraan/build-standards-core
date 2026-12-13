reviews: a quiet line for an empty Needs me list

- Added: `QuietLine` in `pages/reviews/parts.tsx` and its `.rh-quiet` style, one line with a still success dot that replaces the large empty state where the page has other sections that carry content.
- Changed: an empty Needs me list on a repo page and on the team page uses it. The text is unchanged.
- Not changed: the platform Needs me empty state keeps its explanation of what lands there, and the vendor secrets list keeps the plain empty state, because it also shows when the source could not be read and must not read as all clear.
- Added: 3 tests in `app/tests/quietLine.test.mjs`, wired into `npm test`.
- Adoption risk: low. A consumer page that imports `parts` gains an export, nothing is removed.
