// Plans page on the real built app, driven in a headless Chrome: a same-name archive or restore asks Replace or Keep both
// instead of failing, Delete needs the typed name and lands in Recently deleted, Undo brings it back, and the duplicate
// pills show. One local server serves dist/ and a fake /api that keeps the plans in memory and records every POST.
// Run: npm run build && node --test tests/plansDelete.test.mjs (also part of npm run test:browser).
// Every waitFor expression must be safe before the page has a body: evaluate() throws on a page error, so an unguarded
// document.body.innerText fails the test on a slow runner instead of polling again.
// Skips with a stated reason when dist/ or Chrome is missing on a machine with no browser provided. In CI, or with
// CHROME_BIN set, it fails instead (tests/browserGate.mjs).
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { dirname, extname, join, normalize } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { browserGate } from './browserGate.mjs'
import { closeTab, openTab, sharedBrowser } from './sharedBrowser.mjs'

const APP = join(dirname(fileURLToPath(import.meta.url)), '..')
const DIST = join(APP, 'dist')
const CHROME =
  process.env.CHROME_BIN ||
  ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium'].find((path) => existsSync(path)) ||
  '/usr/bin/google-chrome'
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const copy = (id, title, files = 1) => ({ id, title, updated_utc: '2026-12-10T20:16:00Z', size: 2400, files })
const front = (id, title, extra = {}) => ({
  id: `${id}/GOAL.md`, name: 'GOAL.md', path: `/x/${id}/GOAL.md`, section: 'projects', project: id.split('/').pop(), archived: id.startsWith('archive/'),
  type: 'record', type_label: 'Record', title, status: 'current', summary: '', next: '', owner: '', updated: '2026-12-10', tickets: [], ticket_status: {},
  front_matter: true, sbar: false, version: '1', mtime: '2026-12-10T20:16:00Z', size: 2400, ...extra,
})
const project = (id, title, extra = {}) => ({
  id, slug: id.split('/').pop(), archived: id.startsWith('archive/'), title, status: 'active', updated: '2026-12-10', version: '1', tracker: null,
  docs: [front(id, title)], ...extra,
})

function plansPayload(state) {
  const live = state.live.map((p) => ({ ...p, twin: state.archived.some((a) => a.slug === p.slug) ? { id: `archive/projects/${p.slug}`, where: 'archive', title: 'Old copy', updated: '2026-12-10' } : null, similar: [] }))
  return {
    generated_utc: new Date().toISOString(), root: '/x', projects: live, library: [],
    archived: { projects: state.archived.map((p) => ({ ...p, twin: state.live.some((l) => l.slug === p.slug) ? { id: `projects/${p.slug}`, where: 'live', title: 'Live', updated: '2026-12-10' } : null, similar: [] })), library: [] },
    counts: { projects: state.live.length, library: 0, archived: state.archived.length },
    trash: state.trash, trash_days: 30, jira: { state: 'none', checked_utc: '', errors: [] },
  }
}

function fakeBackend(state) {
  const json = (res, code, body) => res.writeHead(code, { 'content-type': 'application/json' }).end(JSON.stringify(body))
  return (req, res, path) => {
    if (!path.startsWith('/api/')) return false
    if (path === '/api/tackle' && req.method === 'GET') return json(res, 200, { sessions: state.sessions || {}, runtime: { configured: !state.noRuntime } }), true
    if (path === '/api/plans' && req.method === 'GET') return json(res, 200, plansPayload(state)), true
    if (req.method === 'POST' && path.startsWith('/api/plans/')) {
      let body = ''
      req.on('data', (c) => {
        body += c
      })
      req.on('end', () => {
        const b = JSON.parse(body || '{}')
        state.posted.push({ ...b, api: path })
        if (path === '/api/plans/archive') {
          const slug = b.path.split('/').pop()
          const taken = state.archived.find((a) => a.slug === slug)
          const mine = state.live.find((l) => l.slug === slug)
          if (taken && !b.on_conflict) {
            return json(res, 409, { error: 'archive/projects/' + slug + ' already exists. Choose Replace or Keep both.', collision: { verb: 'archive', path: b.path, destination: `archive/projects/${slug}`, keep_both_to: `archive/projects/${slug}-2`, existing: copy(`archive/projects/${slug}`, 'Old copy'), incoming: copy(b.path, mine.title, 2) } })
          }
          state.live = state.live.filter((l) => l.slug !== slug)
          if (b.on_conflict === 'keep_both') state.archived.push({ ...mine, slug: `${slug}-2`, id: `archive/projects/${slug}-2`, archived: true })
          else {
            if (taken) state.trash.push({ name: `20261210T203000Z__archive__projects__${slug}`, path: `archive/projects/${slug}`, title: 'Old copy', kind: 'project', files: 1, deleted_utc: '2026-12-10T20:30:00Z', days_left: 30 })
            state.archived = state.archived.filter((a) => a.slug !== slug).concat([{ ...mine, id: `archive/projects/${slug}`, archived: true }])
          }
          return json(res, 200, { moved: true, from: b.path, to: `archive/projects/${slug}`, replaces: b.on_conflict === 'replace' && taken ? `archive/projects/${slug}` : '' })
        }
        if (path === '/api/plans/delete') {
          const slug = b.path.split('/').pop()
          const pool = b.path.startsWith('archive/') ? 'archived' : 'live'
          const hit = state[pool].find((p) => p.slug === slug)
          state[pool] = state[pool].filter((p) => p.slug !== slug)
          state.trash.push({ name: `20261210T204500Z__${b.path.replace(/\//g, '__')}`, path: b.path, title: hit.title, kind: 'project', files: 1, deleted_utc: '2026-12-10T20:45:00Z', days_left: 30 })
          return json(res, 200, { deleted: true, from: b.path, trash: 'x', days: 30 })
        }
        if (path === '/api/plans/undelete') {
          const row = state.trash.find((t) => t.name === b.name)
          state.trash = state.trash.filter((t) => t.name !== b.name)
          const slug = row.path.split('/').pop()
          state.live.push(project(`projects/${slug}`, row.title))
          return json(res, 200, { moved: true, from: row.name, to: row.path })
        }
        if (path === '/api/plans/restore') {
          const slug = b.path.split('/').pop()
          const mine = state.archived.find((a) => a.slug === slug)
          const taken = state.live.find((l) => l.slug === slug)
          if (taken && !b.on_conflict) {
            return json(res, 409, { error: 'projects/' + slug + ' already exists. Choose Replace or Keep both.', collision: { verb: 'restore', path: b.path, destination: `projects/${slug}`, keep_both_to: `projects/${slug}-2`, existing: copy(`projects/${slug}`, taken.title, 2), incoming: copy(b.path, mine.title) } })
          }
          state.archived = state.archived.filter((a) => a.slug !== slug)
          if (b.on_conflict === 'keep_both') state.live.push(project(`projects/${slug}-2`, mine.title))
          else {
            if (taken) state.trash.push({ name: `20261210T203000Z__projects__${slug}`, path: `projects/${slug}`, title: taken.title, kind: 'project', files: 2, deleted_utc: '2026-12-10T20:30:00Z', days_left: 30 })
            state.live = state.live.filter((l) => l.slug !== slug).concat([project(`projects/${slug}`, mine.title)])
          }
          return json(res, 200, { moved: true, from: b.path, to: `projects/${slug}`, replaces: b.on_conflict === 'replace' && taken ? `projects/${slug}` : '' })
        }
        if (path === '/api/plans/follow-up') {
          if (state.noRuntime) return json(res, 501, { error: 'no runtime configured' })
          state.sessions = { [`plan-${b.slug}`]: { title: 'Follow up', state: 'running', live: true, session_id: `s-${b.slug}`, started: '2026-12-11T10:00:00Z', session: `s-${b.slug}`, pid: 1, log: '' } }
          return json(res, 200, { fp: `plan-${b.slug}`, ...state.sessions[`plan-${b.slug}`] })
        }
        return json(res, 404, { error: 'not in fixture' })
      })
      return true
    }
    return json(res, 404, { error: 'not in fixture' }), true
  }
}

function serve(backend) {
  const srv = createServer((req, res) => {
    const path = normalize(decodeURIComponent((req.url || '/').split('?')[0]))
    if (backend(req, res, path)) return
    const file = join(DIST, path === '/' || path === '.' ? 'index.html' : path)
    if (!file.startsWith(DIST) || !existsSync(file)) return res.writeHead(404).end()
    res.writeHead(200, { 'content-type': TYPES[extname(file)] || 'application/octet-stream' }).end(readFileSync(file))
  })
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve(srv)))
}

async function cdpSession(wsUrl) {
  assert.ok(wsUrl, 'headless Chrome did not expose a page')
  const ws = new WebSocket(wsUrl)
  await new Promise((r) => ws.addEventListener('open', r))
  let id = 0
  const pending = new Map()
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data)
    if (m.id && pending.has(m.id)) (pending.get(m.id)(m), pending.delete(m.id))
  })
  const send = (method, params = {}) =>
    new Promise((r) => {
      const i = ++id
      pending.set(i, r)
      ws.send(JSON.stringify({ id: i, method, params }))
    })
  const evaluate = async (expression) => {
    const m = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (m.result?.exceptionDetails) throw new Error(JSON.stringify(m.result.exceptionDetails))
    return m.result?.result?.value
  }
  const waitFor = async (expression, what, ms = 8000) => {
    const end = Date.now() + ms
    while (Date.now() < end) {
      if (await evaluate(expression)) return
      await sleep(100)
    }
    throw new Error(`timed out waiting for ${what}`)
  }
  return { send, evaluate, waitFor, close: () => ws.close() }
}


const skip = browserGate({ chrome: CHROME, dist: DIST })
const BTN = `((re) => [...document.querySelectorAll('button')].find((e) => re.test(e.textContent.trim())))`
const DIALOG = `document.querySelector('[role="alertdialog"], [role="dialog"]')`
const DBTN = `((re) => [...${DIALOG}.querySelectorAll('button')].find((e) => re.test(e.textContent.trim())))`
const fresh = () => ({
  posted: [],
  live: [project('projects/shared-build', 'Shared build'), project('projects/spare-plan', 'Spare plan')],
  archived: [project('archive/projects/shared-build', 'Old copy')],
  trash: [],
})

async function withApp(state, body, view = '') {
  const srv = await serve(fakeBackend(state))
  const browser = await sharedBrowser(CHROME)
  const tab = await openTab(browser)
  try {
    const s = await cdpSession(tab.wsUrl)
    await s.send('Page.enable')
    await s.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 1400, deviceScaleFactor: 1, mobile: false })
    await s.send('Page.navigate', { url: `http://127.0.0.1:${srv.address().port}/index.html#/plans${view}` })
    await body(s)
    s.close()
  } finally {
    await closeTab(browser, tab.id)
    srv.close()
  }
}
const cardsReady = (s) => s.waitFor(`(document.body?.innerText || '').includes('Spare plan')`, 'the Plans cards')
const clickIn = (s, re, scope = 'document') => s.evaluate(`(() => { const b = [...${scope}.querySelectorAll('button')].find((e) => ${re}.test(e.textContent.trim())); if (!b) return false; b.click(); return true })()`)

test('a same-name archive asks Replace or Keep both with both copies shown, and the duplicate pill is on the card', { skip, timeout: 60000 }, async () => {
  const state = fresh()
  await withApp(state, async (s) => {
    await cardsReady(s)
    assert.ok((await s.evaluate('document.body.innerText')).includes('Also archived'), 'the live card says its twin is archived')
    // The card Archive asks first, then hits the collision.
    await clickIn(s, '/^Archive$/')
    await s.waitFor(`!!${DIALOG} && /Archive Shared build/.test(${DIALOG}.innerText)`, 'the archive confirm')
    await clickIn(s, '/^Archive$/', DIALOG)
    await s.waitFor(`!!${DIALOG} && ${DIALOG}.innerText.includes('Already in the archive')`, 'the collision dialog')
    const text = await s.evaluate(`${DIALOG}.innerText`)
    for (const want of ['Old copy', 'Shared build', 'archive/projects/shared-build-2', 'Replace archived copy', 'Keep both']) assert.ok(text.includes(want), `the dialog shows ${want}`)
    assert.ok(!text.includes('Rename one of them'), 'the rename advice is gone')
    await clickIn(s, '/^Keep both$/', DIALOG)
    await s.waitFor(`!(document.body?.innerText || '').includes('Already in the archive')`, 'the dialog closing')
    const last = state.posted.at(-1)
    assert.equal(last.api, '/api/plans/archive')
    assert.equal(last.on_conflict, 'keep_both')
    assert.deepEqual(state.archived.map((a) => a.slug).sort(), ['shared-build', 'shared-build-2'])
  })
})

test('a restore onto a live copy asks first, and Replace sends the choice and parks the live copy in Recently deleted', { skip, timeout: 60000 }, async () => {
  const state = fresh()
  await withApp(
    state,
    async (s) => {
      await s.waitFor(`(document.body?.innerText || '').includes('Old copy')`, 'the archive')
      await clickIn(s, '/^Restore$/')
      await s.waitFor(`!!${DIALOG} && ${DIALOG}.innerText.includes('A live copy exists')`, 'the restore collision')
      assert.ok((await s.evaluate(`${DIALOG}.innerText`)).includes('Replace live copy'))
      await clickIn(s, '/^Replace live copy$/', DIALOG)
      await s.waitFor(`!${DIALOG}`, 'the dialog closing')
      assert.equal(state.posted.at(-1).api, '/api/plans/restore')
      assert.equal(state.posted.at(-1).on_conflict, 'replace')
      assert.equal(state.trash.length, 1, 'the live copy it replaced is in the trash')
      await s.waitFor(`(document.body?.innerText || '').includes('Recently deleted')`, 'the trash section')
    },
    '?view=archive',
  )
})

test('Delete needs the typed slug, lands in Recently deleted, and Undo brings it back', { skip, timeout: 60000 }, async () => {
  const state = fresh()
  await withApp(state, async (s) => {
    await cardsReady(s)
    await s.evaluate(`(() => { const card = [...document.querySelectorAll('.pl-proj')].find((c) => c.innerText.includes('Spare plan')); [...card.querySelectorAll('button')].find((b) => /^Delete$/.test(b.textContent.trim())).click(); return true })()`)
    await s.waitFor(`!!${DIALOG} && ${DIALOG}.innerText.includes('Delete Spare plan?')`, 'the delete confirm')
    assert.equal(await s.evaluate(`${DBTN}(/^Delete$/).disabled`), true, 'Delete stays disabled until the slug is typed')
    await s.evaluate(`(() => { const i = ${DIALOG}.querySelector('input'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; set.call(i, 'spare-plan'); i.dispatchEvent(new Event('input', { bubbles: true })); return true })()`)
    await s.waitFor(`${DBTN}(/^Delete$/).disabled === false`, 'the confirm enabling')
    await clickIn(s, '/^Delete$/', DIALOG)
    await s.waitFor(`!(document.body?.innerText || '').includes('Spare plan')`, 'the card leaving')
    assert.equal(state.posted.at(-1).api, '/api/plans/delete')
    assert.equal(state.trash.length, 1)
    // Archive tab: Recently deleted with Undo.
    await s.evaluate(`location.hash = '#/plans?view=archive'`)
    await s.waitFor(`(document.body?.innerText || '').includes('Recently deleted')`, 'the trash section')
    assert.ok((await s.evaluate('document.body.innerText')).includes('30 days left'))
    await clickIn(s, '/^Undo$/')
    await s.waitFor(`!${BTN}(/^Undo$/)`, 'the trash emptying')
    assert.equal(state.posted.at(-1).api, '/api/plans/undelete')
    assert.deepEqual(state.live.map((p) => p.slug).sort(), ['shared-build', 'spare-plan'])
  })
})

test('review pills, the wrap up strip, the document cap and the long summary show on the Plans page', { skip, timeout: 60000 }, async () => {
  const state = fresh()
  const trackerOf = (slug, extra) => ({
    ...front(`projects/${slug}`, slug, { name: 'tracker.md', type: 'tracker', type_label: 'Tracker', status: 'active', summary: 'Short.', progress: { done: 1, total: 3 } }),
    ...extra,
  })
  const doc = (slug, n) => front(`projects/${slug}`, `Doc ${n}`, { id: `projects/${slug}/doc-${n}.md`, name: `doc-${n}.md` })
  state.live = [
    project('projects/stuck-one', 'Stuck one', { tracker: trackerOf('stuck-one'), review: { closed_out: true, open_steps: 2, quiet_days: 0, wrap_up: false, stuck: { handoffs: 2, reasons: ['Work landed after the last write'] }, waiting: null } }),
    project('projects/waiting-one', 'Waiting one', { tracker: trackerOf('waiting-one'), review: { closed_out: true, open_steps: 2, quiet_days: 0, wrap_up: false, stuck: null, waiting: { handoffs: 2, reasons: [], open_steps: 2 } } }),
    project('projects/wrap-one', 'Wrap one', { tracker: trackerOf('wrap-one', { wrap_steps: ['Update the runbook'] }), review: { closed_out: false, open_steps: 1, quiet_days: 0, wrap_up: true, stuck: null, waiting: null } }),
    project('projects/long-one', 'Long one', {
      tracker: trackerOf('long-one', { summary: 'Long summary. '.repeat(40) }),
      docs: [1, 2, 3, 4, 5].map((n) => doc('long-one', n)),
      review: { closed_out: false, open_steps: 2, quiet_days: 9, wrap_up: false, stuck: null, waiting: null },
    }),
  ]
  state.archived = []
  await withApp(state, async (s) => {
    await s.waitFor(`(document.body?.innerText || '').includes('Long one')`, 'the Plans cards')
    const text = (await s.evaluate('document.body.innerText')).replace(/Built, waiting on docs and ticket close/i, 'Built, waiting on docs and ticket close')
    for (const want of ['Stuck', 'Waiting', 'Quiet 9 days', 'Built, waiting on docs and ticket close', 'Wrapping up', 'Update the runbook', '2 more'])
      assert.ok(text.includes(want), `the page shows ${want}`)
    const grid = await s.evaluate(`[...document.querySelectorAll('.pl-grid')].map((g) => g.innerText).join(' ')`)
    assert.ok(!grid.includes('Wrap one'), 'the wrap up build left the active grid')
    assert.ok(!text.includes('Doc 4'), 'only three documents show')
    await clickIn(s, '/^2 more$/')
    await s.waitFor(`(document.body?.innerText || '').includes('Doc 5')`, 'the rest of the documents')
    assert.ok(await s.evaluate(`!!document.querySelector('.pl-summary[data-clamped]')`), 'the long summary is clamped')
    await clickIn(s, '/^Show more$/')
    await s.waitFor(`!document.querySelector('.pl-summary[data-clamped]')`, 'the summary opening')
  })
})

test('Follow up starts a session for the tracker and the card then offers Open session, and with no runtime it says so', { skip, timeout: 60000 }, async () => {
  const state = fresh()
  state.noRuntime = true
  await withApp(state, async (s) => {
    await cardsReady(s)
    await clickIn(s, '/^Follow up$/')
    await s.waitFor(`(document.body?.innerText || '').includes('no runtime configured')`, 'the no runtime message')
    assert.equal(state.posted.at(-1).api, '/api/plans/follow-up')
    state.noRuntime = false
    await clickIn(s, '/^Follow up$/')
    await s.waitFor(`[...document.querySelectorAll('a')].some((a) => a.textContent.trim() === 'Open session')`, 'the Open session link')
    assert.equal(state.posted.at(-1).slug, 'shared-build')
  })
})
