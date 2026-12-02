# Visual parity gate

Parity is judged from the page, not from text. This folder holds the golden set and the fixtures the gate renders against (issue 404, item 1).

## What the gate does

`node tools/parity.mjs run` (from `opscenter/app`, after `npm run build`, with `CHROME_BIN` set) renders every route in `routes.json` against
`fixtures/api.json`, in both themes and at two widths, and compares each render to the golden set:

- a pixel diff: a render fails when more than 0.5 percent of its pixels differ by more than 16 on any colour channel, or when its size differs from the golden
- a structural diff: card titles in order, and per card the column headers, button labels, badge, step and note text and the QR count

The clock is frozen at `2026-11-30T12:00:00Z`, so a relative time reads the same on every run. An `/api` path that `fixtures/api.json` does not list answers 404,
which is a provider that is not configured (the page hides or shows its empty state). Provider-fed cards render from the fixture provider, so a card that
depends on a consumer provider is covered. Add a path and its answer to `fixtures/api.json` to cover another card.

`node tools/parity.mjs list` prints which routes have a golden set. Each release carries the same list in its notes: the routes with a golden set, the
routes with part of one, and the routes without. A route with no golden image is not declared at parity.

## The golden set

Every file in `golden/` is named by its route. The slug is the route with its slashes turned into hyphens, and `/` is `home`.

| File | Holds |
|---|---|
| `<slug>.light.wide.png` | the reference page, light theme, 1440 by 900 viewport, the whole page height |
| `<slug>.light.narrow.png` | light theme, 390 by 844 |
| `<slug>.dark.wide.png` | dark theme, 1440 by 900 |
| `<slug>.dark.narrow.png` | dark theme, 390 by 844 |
| `<slug>.structure.json` | `{"cards": [{"title", "buttons", "columns", "rows", "text", "badge", "qrCodes"}]}`, the shape of `app/tests/fixtures/deviceAccessCapture.json` |

A route is declared at parity only with all four images and the structure. The images come from the reference on its host, taken by the owner, with the
fixture data of `fixtures/api.json` loaded in it, or with the same values. The core never makes a golden image out of its own render: `node tools/parity.mjs capture`
writes its own renders to `parity/out/` (not tracked) to look at beside the reference.

Use documentation addresses only (`192.0.2.x`, `example.test`) in anything shown in a golden image, and scrub it as the contributing guide says.

## CI

The `opscenter-app` workflow runs the unit tests of the pure parts, then `run` against `golden/`, which fails the pull request on drift, and a self test: `capture`
then `run --golden` against that capture, which fails when the render is not repeatable. The release workflow appends the coverage list to the release notes.
`--require-all` turns a route with no golden set into a failure. It is off until the owner has supplied the set.
