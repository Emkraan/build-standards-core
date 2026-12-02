import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { test } from 'node:test'
import { coverage, coverageMarkdown, diffStructure, imageName, slug, structureName, wantedImages } from '../parity/lib.mjs'

const routes = JSON.parse(readFileSync(new URL('../parity/routes.json', import.meta.url), 'utf8')).routes
const lock = JSON.parse(readFileSync(new URL('../routes.lock.json', import.meta.url), 'utf8')).routes

test('a route name becomes a file name by its slashes, and the root is home', () => {
  assert.equal(slug('/'), 'home')
  assert.equal(slug('/platform/host/devices'), 'platform-host-devices')
  assert.equal(slug('/Action/'), 'action')
  assert.equal(imageName('/infra', 'dark', 'narrow'), 'infra.dark.narrow.png')
  assert.equal(structureName('/'), 'home.structure.json')
  assert.equal(wantedImages('/x').length, 4, 'two themes and two viewports')
})

test('every route the app serves without a parameter is on the parity list, so a new page cannot skip the gate', () => {
  for (const r of lock.filter((x) => x !== '*' && !x.includes(':'))) assert.ok(routes.includes(r), `${r} is missing from parity/routes.json`)
  assert.ok(routes.includes('/platform/host/devices'), 'the Device access view is on the list')
  assert.equal(new Set(routes.map(slug)).size, routes.length, 'no two routes share a file name')
})

test('a route is at parity only with all four images and the structure, and one with none is listed as not at parity', () => {
  const full = [...wantedImages('/infra'), structureName('/infra')]
  const rows = coverage(['/infra', '/debt', '/links'], [...full, imageName('/debt', 'light', 'wide'), 'unrelated.png'])
  assert.deepEqual(rows.map((r) => r.status), ['full', 'partial', 'none'])
  assert.equal(rows[1].missing.length, 4)
  assert.deepEqual(coverage(['/infra'], full.slice(1))[0].status, 'partial', 'a missing image is never full')
  const md = coverageMarkdown(rows)
  assert.match(md, /1 of 3 routes are declared at parity/)
  assert.match(md, /A route with no golden image is not declared at parity\./)
  assert.match(md, /\*\*Without a golden image \(not at parity\)\*\*\n- `\/links`/)
})

test('the committed golden folder lists routes only by names the gate knows', () => {
  const files = readdirSync(new URL('../parity/golden/', import.meta.url)).filter((f) => f !== '.gitkeep')
  const known = new Set(routes.flatMap((r) => [...wantedImages(r), structureName(r)]))
  for (const f of files) assert.ok(known.has(f), `${f} is not a golden file name of any route`)
})

const golden = { cards: [{ title: 'Example phone app', badge: 'Running', buttons: ['Show pairing code for host.local'], columns: [], text: ['The code hides after 60 seconds.'], qrCodes: 0 }] }

test('the structural diff passes the same card and names each missing title, button, column, text, badge and QR', () => {
  const same = { cards: [{ title: 'Example phone app', badge: 'Running', buttons: ['Show pairing code for host.local', 'Test connection'], columns: [], text: ['x. The code hides after 60 seconds. y'], qrCodes: 0 }] }
  assert.deepEqual(diffStructure(golden, same), [])
  const bad = { cards: [{ title: 'Example phone app', badge: null, buttons: [], columns: [], text: [], qrCodes: 2 }] }
  const out = diffStructure({ cards: [{ ...golden.cards[0], columns: ['Device'], qrCodes: 0 }] }, bad)
  assert.equal(out.length, 5, JSON.stringify(out))
  assert.match(out.join('\n'), /button missing: Show pairing code for host\.local/)
  assert.match(out.join('\n'), /column missing: Device/)
  assert.match(out.join('\n'), /text missing: The code hides/)
  assert.match(out.join('\n'), /badge is null/)
  assert.match(out.join('\n'), /2 QR codes, golden 0/)
  assert.match(diffStructure(golden, { cards: [] })[0], /card titles differ/)
  assert.match(diffStructure(golden, { cards: [...same.cards, { title: 'Extra' }] })[0], /card titles differ/)
})
