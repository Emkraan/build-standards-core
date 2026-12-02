// The visual parity gate runner (issue 404, item 1). Run from opscenter/app after `npm run build`.
//   node tools/parity.mjs list [--format md|json] [--summary <file>]   which routes have a golden set; no browser needed
//   node tools/parity.mjs run [--require-all] [--out <dir>] [--golden <dir>]            render every route with a golden image against parity/fixtures/api.json and
//                                                                      compare: a pixel diff with a tolerance and a structural diff. Exit 1 on drift.
//   node tools/parity.mjs capture [--out <dir>]                        write the rendered images and structures of every route, to look at or to
//                                                                      compare to the reference by eye. They are never copied into parity/golden/.
// A route with no golden image is listed and never declared at parity; --require-all makes that a failure. The golden set (parity/golden/) comes from the
// reference on its host, see parity/README.md. Needs Chrome (CHROME_BIN) for run and capture, like the browser tests.
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { dirname, extname, join, normalize } from 'node:path'
import { fileURLToPath } from 'node:url'
import { coverage, coverageMarkdown, diffStructure, FROZEN_NOW, imageName, PIXEL_TOLERANCE, pixelDiffJs, STRUCTURE_JS, structureName, THEMES, VIEWPORTS } from '../parity/lib.mjs'

const APP = join(dirname(fileURLToPath(import.meta.url)), '..')
const DIST = join(APP, 'dist')
let GOLDEN = join(APP, 'parity', 'golden') // --golden <dir> points the run at another folder (the self test uses a capture of the same build)
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' }

const routes = () => JSON.parse(readFileSync(join(APP, 'parity', 'routes.json'), 'utf8')).routes
const goldenFiles = () => (existsSync(GOLDEN) ? readdirSync(GOLDEN).filter((f) => f !== '.gitkeep') : [])
const flag = (argv, name) => argv.includes(name)
const opt = (argv, name) => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : undefined)

function list(argv) {
  const rows = coverage(routes(), goldenFiles())
  if (opt(argv, '--format') === 'json') console.log(JSON.stringify(rows, null, 2))
  else console.log(coverageMarkdown(rows))
  if (opt(argv, '--summary')) appendFileSync(opt(argv, '--summary'), `${coverageMarkdown(rows)}\n`)
  return 0
}

function serve() {
  const api = JSON.parse(readFileSync(join(APP, 'parity', 'fixtures', 'api.json'), 'utf8'))
  const srv = createServer((req, res) => {
    const path = normalize(decodeURIComponent((req.url || '/').split('?')[0]))
    if (path.startsWith('/api/')) {
      const body = req.method === 'GET' ? api[path] : undefined
      // An unlisted route is a provider that is not configured: the server has none, so 404 (the same as the app meets on a consumer without it).
      res.writeHead(body === undefined ? 404 : 200, { 'content-type': 'application/json' }).end(JSON.stringify(body === undefined ? { error: 'not found' } : body))
      return
    }
    const file = join(DIST, path === '/' || path === '.' ? 'index.html' : path)
    if (!file.startsWith(DIST) || !existsSync(file)) return res.writeHead(404).end()
    res.writeHead(200, { 'content-type': TYPES[extname(file)] || 'application/octet-stream' }).end(readFileSync(file))
  })
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve(srv)))
}

const FREEZE = `(() => { const T = Date.parse(${JSON.stringify(FROZEN_NOW)}), D = Date; class F extends D { constructor(...a) { a.length ? super(...a) : super(T) } static now() { return T } } window.Date = F })()`

async function render(page, origin, route, theme, viewport) {
  await page.setViewportSize(VIEWPORTS[viewport])
  await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' })
  await page.goto(`${origin}#${route}`)
  await page.waitForFunction(() => document.querySelectorAll('#root *').length > 20)
  await page.waitForLoadState('networkidle')
  await page.evaluate(`localStorage.setItem('shell.theme', '${theme}'); document.documentElement.setAttribute('data-theme', '${theme}')`)
  await page.evaluate(() => document.fonts.ready.then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))))
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(600) // data loads and transitions settle; the fixture answers at once
  const png = await page.screenshot({ type: 'png', fullPage: true })
  return { png: png.toString('base64'), structure: await page.evaluate(STRUCTURE_JS) }
}

async function withBrowser(body) {
  if (!existsSync(join(DIST, 'index.html'))) throw new Error('dist/ is missing, run npm run build first')
  const { chromium } = await import('playwright-core')
  const srv = await serve()
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN || undefined,
    args: process.env.CHROME_NO_SANDBOX === '1' ? ['--no-sandbox'] : [],
  })
  try {
    const page = await browser.newPage()
    await page.addInitScript(FREEZE)
    await body(page, `http://127.0.0.1:${srv.address().port}/index.html`)
  } finally {
    await browser.close()
    srv.close()
  }
}

async function run(argv) {
  const rows = coverage(routes(), goldenFiles())
  const out = opt(argv, '--out') || join(APP, 'parity', 'out')
  mkdirSync(out, { recursive: true })
  const failures = []
  const checked = rows.filter((r) => r.present.length)
  await withBrowser(async (s, origin) => {
    for (const row of checked) {
      for (const theme of THEMES) {
        for (const viewport of Object.keys(VIEWPORTS)) {
          const name = imageName(row.route, theme, viewport)
          if (!row.present.includes(name)) continue
          const got = await render(s, origin, row.route, theme, viewport)
          writeFileSync(join(out, name), Buffer.from(got.png, 'base64'))
          const golden = `data:image/png;base64,${readFileSync(join(GOLDEN, name)).toString('base64')}`
          const d = await s.evaluate(pixelDiffJs(golden, `data:image/png;base64,${got.png}`, PIXEL_TOLERANCE.channel))
          const bad = !d.sizeMatches || d.ratio > PIXEL_TOLERANCE.ratio
          console.log(`${bad ? 'FAIL' : 'ok  '} ${row.route} ${theme} ${viewport}: ${(d.ratio * 100).toFixed(3)}% of pixels differ${d.sizeMatches ? '' : ' (the size differs from the golden)'}`)
          if (bad) failures.push(`${name}: ${(d.ratio * 100).toFixed(3)}% differ, tolerance ${PIXEL_TOLERANCE.ratio * 100}%${d.sizeMatches ? '' : ', size differs'}`)
          if (theme === THEMES[0] && viewport === 'wide' && row.present.includes(structureName(row.route))) {
            const diffs = diffStructure(JSON.parse(readFileSync(join(GOLDEN, structureName(row.route)), 'utf8')), got.structure)
            console.log(`${diffs.length ? 'FAIL' : 'ok  '} ${row.route} structure${diffs.length ? `: ${diffs.length} difference(s)` : ''}`)
            for (const x of diffs) failures.push(`${row.route} structure: ${x}`)
          }
        }
      }
    }
  })
  const none = rows.filter((r) => r.status !== 'full')
  console.log(`\n${rows.filter((r) => r.status === 'full').length} of ${rows.length} routes are declared at parity; ${none.length} are not (no complete golden set).`)
  if (flag(argv, '--require-all') && none.length) failures.push(`${none.length} route(s) have no complete golden set: ${none.map((r) => r.route).join(', ')}`)
  if (failures.length) {
    console.error(`\nDrift:\n${failures.map((f) => `- ${f}`).join('\n')}`)
    return 1
  }
  return 0
}

async function capture(argv) {
  const out = opt(argv, '--out') || join(APP, 'parity', 'out')
  mkdirSync(out, { recursive: true })
  await withBrowser(async (s, origin) => {
    for (const route of routes()) {
      for (const theme of THEMES) {
        for (const viewport of Object.keys(VIEWPORTS)) {
          const got = await render(s, origin, route, theme, viewport)
          writeFileSync(join(out, imageName(route, theme, viewport)), Buffer.from(got.png, 'base64'))
          if (theme === THEMES[0] && viewport === 'wide') writeFileSync(join(out, structureName(route)), `${JSON.stringify(got.structure, null, 2)}\n`)
        }
      }
    }
  })
  console.log(`rendered ${routes().length} routes into ${out}`)
  return 0
}

const [cmd, ...rest] = process.argv.slice(2)
if (opt(rest, '--golden')) GOLDEN = opt(rest, '--golden')
const table = { list, run, capture }
if (!table[cmd]) {
  console.error('usage: node tools/parity.mjs list|run|capture')
  process.exit(2)
}
process.exit(await table[cmd](rest))
