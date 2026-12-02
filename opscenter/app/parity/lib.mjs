// The visual parity gate, pure parts (issue 404, item 1): golden file names, which routes have a golden set, the structural diff and the page scripts.
// Nothing here starts a browser, so tests/parity.test.mjs runs it in plain node. tools/parity.mjs is the runner.
//
// A golden set is one folder, parity/golden/, and every file in it is named by its route:
//   <slug>.<theme>.<viewport>.png   the reference image, theme light or dark, viewport wide (1440 x 900) or narrow (390 x 844)
//   <slug>.structure.json           the reference structure: {cards: [{title, buttons?, columns?, rows?, text?, badge?, qrCodes?}]}
// <slug> is the route with its slashes turned into hyphens ("/" is "home", "/platform/host/devices" is "platform-host-devices").
// The images come from the reference on its host, taken by the owner. The core never makes a golden image out of its own render.

export const THEMES = ['light', 'dark']
export const VIEWPORTS = { wide: { width: 1440, height: 900 }, narrow: { width: 390, height: 844 } }
/** Share of pixels allowed to differ before a route fails, and how far one channel may move before a pixel counts as different. */
export const PIXEL_TOLERANCE = { ratio: 0.005, channel: 16 }
/** The frozen clock the runner gives every page, so a relative time ("1 hour ago") draws the same on every run. */
export const FROZEN_NOW = '2026-11-30T12:00:00Z'

export function slug(route) {
  const s = String(route).replace(/^\/+|\/+$/g, '').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase()
  return s || 'home'
}

export const imageName = (route, theme, viewport) => `${slug(route)}.${theme}.${viewport}.png`
export const structureName = (route) => `${slug(route)}.structure.json`

/** Every image a route needs for a full golden set: both themes, both viewports. */
export function wantedImages(route) {
  return THEMES.flatMap((t) => Object.keys(VIEWPORTS).map((v) => imageName(route, t, v)))
}

/**
 * Which routes have a golden set. `files` is the list of file names in the golden folder.
 * full: all four images and the structure, and only then is the route declared at parity. partial: some, not all. none: nothing.
 */
export function coverage(routes, files) {
  const have = new Set(files)
  return routes.map((route) => {
    const wanted = [...wantedImages(route), structureName(route)]
    const present = wanted.filter((f) => have.has(f))
    const status = present.length === wanted.length ? 'full' : present.length ? 'partial' : 'none'
    return { route, slug: slug(route), status, present, missing: wanted.filter((f) => !have.has(f)) }
  })
}

/** The release listing: the routes with and without golden images, as markdown. */
export function coverageMarkdown(rows) {
  const by = (s) => rows.filter((r) => r.status === s)
  const list = (xs) => (xs.length ? xs.map((r) => `- \`${r.route}\``).join('\n') : '- none')
  const at = by('full').length
  return [
    '### Visual parity',
    '',
    `${at} of ${rows.length} routes are declared at parity (a full golden set: light and dark, wide and narrow, and the structure). A route with no golden image is not declared at parity.`,
    '',
    '**With a golden set**',
    list(by('full')),
    '',
    '**With part of a golden set (not at parity)**',
    list(by('partial')),
    '',
    '**Without a golden image (not at parity)**',
    list(by('none')),
    '',
  ].join('\n')
}

const norm = (v) => String(v).replace(/\s+/g, ' ').trim()

/**
 * The structural diff between a golden structure and a rendered one, as a list of differences (empty means the same). It compares what a person reads:
 * card titles in order, and per card the column headers, button labels, badge, step and note text and the QR count. A card the render lacks or adds is a
 * difference. Text matches when the rendered card holds the golden sentence, so a card may carry extra rows of its own data.
 */
export function diffStructure(golden, rendered) {
  const out = []
  const g = golden?.cards ?? []
  const r = rendered?.cards ?? []
  const gt = g.map((c) => norm(c.title))
  const rt = r.map((c) => norm(c.title))
  if (JSON.stringify(gt) !== JSON.stringify(rt)) out.push(`card titles differ: golden ${JSON.stringify(gt)}, rendered ${JSON.stringify(rt)}`)
  for (const gc of g) {
    const rc = r.find((c) => norm(c.title) === norm(gc.title))
    if (!rc) continue
    const body = norm((rc.text ?? []).join(' '))
    const has = (list, what) => (list ?? []).forEach((x) => (what === 'text' ? body.includes(norm(x)) : (rc[what] ?? []).map(norm).includes(norm(x))) || out.push(`${gc.title}: ${what === 'text' ? 'text' : what.slice(0, -1)} missing: ${x}`))
    has(gc.buttons, 'buttons')
    has(gc.columns, 'columns')
    has(gc.text, 'text')
    if (gc.badge && norm(rc.badge ?? '') !== norm(gc.badge)) out.push(`${gc.title}: badge is ${JSON.stringify(rc.badge ?? null)}, golden ${JSON.stringify(gc.badge)}`)
    if (gc.qrCodes !== undefined && rc.qrCodes !== gc.qrCodes) out.push(`${gc.title}: ${rc.qrCodes ?? 0} QR codes, golden ${gc.qrCodes}`)
  }
  return out
}

/** Runs in the page: the card structure a person reads. Returns {cards: [{title, buttons, columns, text, badge, qrCodes}]}. */
export const STRUCTURE_JS = `(() => {
  const flat = (s) => String(s || '').replace(/\\s+/g, ' ').trim()
  const cards = [...document.querySelectorAll('.card')].map((box) => {
    const head = box.querySelector('h2, h3, [class*="card-title"], [class*="CardHead"] *')
    return {
      title: flat(head && head.textContent),
      buttons: [...box.querySelectorAll('button, a.btn, [role="button"]')].map((b) => flat(b.textContent)).filter(Boolean),
      columns: [...box.querySelectorAll('th')].map((t) => flat(t.textContent)),
      // Load and error states are not structure (they come and go with timing), so text inside them is left out.
      text: [...box.querySelectorAll('p, li, dd')].filter((e) => !e.closest('[role="alert"], [class*="empty"], .sb-err, .sb-hint')).map((e) => flat(e.textContent)).filter(Boolean),
      badge: flat((box.querySelector('[class*="pill"], [class*="badge"]') || {}).textContent) || null,
      qrCodes: box.querySelectorAll('svg[role="img"], .trust-qr svg').length,
    }
  })
  return { cards }
})()`

/** Runs in the page: how many pixels differ between two PNG data URLs, resized to the golden. Resolves {width, height, differing, ratio, sizeMatches}. */
export const pixelDiffJs = (goldenUrl, renderedUrl, channel) => `(async () => {
  const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('image did not load')); i.src = src })
  const [a, b] = await Promise.all([load(${JSON.stringify(goldenUrl)}), load(${JSON.stringify(renderedUrl)})])
  const px = (img, w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(img, 0, 0, w, h); return x.getImageData(0, 0, w, h).data }
  const w = a.naturalWidth, h = a.naturalHeight
  const da = px(a, w, h), db = px(b, w, h)
  let differing = 0
  for (let i = 0; i < da.length; i += 4) {
    if (Math.abs(da[i] - db[i]) > ${channel} || Math.abs(da[i + 1] - db[i + 1]) > ${channel} || Math.abs(da[i + 2] - db[i + 2]) > ${channel}) differing++
  }
  return { width: w, height: h, differing, ratio: differing / (w * h), sizeMatches: a.naturalWidth === b.naturalWidth && a.naturalHeight === b.naturalHeight }
})()`
