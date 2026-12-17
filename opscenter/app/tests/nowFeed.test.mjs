import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { appPath, nowCount, nowGroups, nowMode, nowRows, openState } from '../src/lib/nowFeed.ts'

const item = (id, state, lane = 'build', over = {}) => ({ id, lane, state, title: id, what: null, next: null, since: null, links: [], app: null, repo: null, ...over })
const feed = (items, over = {}) => {
  const counts = { needs_you: 0, running: 0, waiting: 0, stuck: 0, finished: 0 }
  for (const i of items) counts[i.state] += 1
  return {
    configured: true,
    fetched_utc: 'x',
    states: Object.keys(counts).map((key) => ({ key, label: key })),
    lanes: [{ key: 'build', label: 'Builds' }, { key: 'jobs', label: 'Jobs' }],
    counts,
    lane_counts: {},
    badge: { needs_you: counts.needs_you, stuck: counts.stuck, running: counts.running },
    items,
    truncated: 0,
    errors: [],
    ...over,
  }
}

test('no provider hides the feed, no answer yet is loading', () => {
  assert.equal(nowMode({ configured: false }), 'hidden')
  assert.equal(nowMode(null), 'loading')
  assert.equal(nowMode(undefined), 'loading')
})

test('an empty feed is quiet only when every lane answered', () => {
  assert.equal(nowMode(feed([])), 'quiet')
  assert.equal(nowMode(feed([], { errors: [{ source: 'jobs', error: 'x' }] })), 'list')
  assert.equal(nowMode(feed([item('a', 'running')])), 'list')
})

test('the tab opens on the address state, else the first state with rows, else Needs me', () => {
  const f = feed([item('a', 'stuck'), item('b', 'finished')])
  assert.equal(openState(f, 'running'), 'running')
  assert.equal(openState(f, 'bogus'), 'stuck')
  assert.equal(openState(f, null), 'stuck')
  assert.equal(openState(feed([]), null), 'needs_you')
})

test('rows are filtered by state and lane and grouped in lane order', () => {
  const f = feed([item('a', 'running', 'jobs'), item('b', 'running', 'build'), item('c', 'stuck', 'build')])
  assert.deepEqual(nowRows(f, 'running', '').map((i) => i.id), ['a', 'b'])
  assert.deepEqual(nowRows(f, 'running', 'jobs').map((i) => i.id), ['a'])
  assert.deepEqual(nowGroups(f, 'running', '').map((g) => g.lane.key), ['build', 'jobs'])
  assert.deepEqual(nowGroups(f, 'finished', ''), [])
})

test('a row of a lane the feed does not list is not drawn', () => {
  assert.deepEqual(nowGroups(feed([item('a', 'running', 'ghost')]), 'running', ''), [])
})

test('the tab count is needs me plus stuck, and zero with no provider', () => {
  assert.equal(nowCount(feed([item('a', 'needs_you'), item('b', 'stuck'), item('c', 'running')])), 2)
  assert.equal(nowCount({ configured: false }), 0)
  assert.equal(nowCount(null), 0)
})

test('only an address inside the app is a router link', () => {
  assert.equal(appPath('/action/alerts'), '/action/alerts')
  for (const bad of [null, '', '//evil.test', 'https://x.test', 'javascript:1']) assert.equal(appPath(bad), null, String(bad))
})

test('the Live tab draws the feed only when the provider answered', () => {
  const hub = readFileSync(new URL('../src/pages/ActionHub.tsx', import.meta.url), 'utf8')
  assert.match(hub, /feedOn && <LiveNow \/>/)
  assert.match(hub, /nowFeed\?\.configured/)
})
