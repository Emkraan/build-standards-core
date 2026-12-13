// Date: 2026-12-11
// Purpose: the CI tab shows the tones the server decided and applies none of its own. Null or missing tones leave the tiles neutral
// (nothing to judge), a tone brings a verdict word so colour is never the only signal, and the page source reads the helper.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { backupPill, toneHint, toneOf } from '../src/lib/runnerTones.ts'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('null state: no tones, null tones and unknown words judge nothing', () => {
  assert.equal(toneOf(undefined, 'queue'), undefined)
  assert.equal(toneOf(null, 'backup'), undefined)
  assert.equal(toneOf({ queue: null, backup: null }, 'queue'), undefined)
  assert.equal(toneOf({ queue: 'purple' }, 'queue'), undefined)
  assert.equal(toneHint('queue', undefined), undefined)
})

test('on state: each known tone passes through and the warning and danger tones carry a word', () => {
  const t = { queue: 'warning', backup: 'danger' }
  assert.equal(toneOf(t, 'queue'), 'warning')
  assert.equal(toneOf(t, 'backup'), 'danger')
  assert.equal(toneOf({ queue: 'success' }, 'queue'), 'success')
  assert.equal(toneHint('queue', 'warning'), 'backing up')
  assert.equal(toneHint('backup', 'danger'), 'reported a problem')
  assert.equal(toneHint('backup', 'warning'), 'older than expected')
  assert.equal(toneHint('backup', 'success'), undefined)
})

test('the backup pill follows the server, and falls back to the old rule only without a verdict', () => {
  assert.equal(backupPill({ backup: 'warning' }, 'ok'), 'warning')
  assert.equal(backupPill({ backup: 'danger' }, 'failed'), 'danger')
  assert.equal(backupPill(undefined, 'ok'), 'success')
  assert.equal(backupPill({ backup: null }, 'failed'), 'neutral')
})

test('the CI tab reads data.tones and keeps no threshold of its own', () => {
  const src = read('../src/pages/infra/Ci.tsx')
  assert.match(src, /toneOf\(data\.tones, 'queue'\)/)
  assert.match(src, /toneOf\(data\.tones, 'backup'\)/)
  assert.doesNotMatch(src, /queued\.length\s*[>]/)
})
