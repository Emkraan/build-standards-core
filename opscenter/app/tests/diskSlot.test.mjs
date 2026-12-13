// Date: 2026-12-11
// The disk cleanup page decisions (DESIGN.md 12.134): the slot is off on a 404, a category the config does not approve has no
// Clean button, a clean is a dry run first, the typed confirm is the sorted category ids, and a result counts only when every row says ok.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/diskSlot.ts'

test('the slot is off only when marked off, unknown until answered', () => {
  assert.equal(m.diskSlot(null), 'unknown')
  assert.equal(m.diskSlot(m.DISK_OFF), 'off')
  assert.equal(m.diskSlot({ slot: undefined }), 'on')
  assert.deepEqual(m.DISK_OFF.categories, [])
})

test('a category without the approval, with an error, or with nothing eligible has no Clean button', () => {
  assert.equal(m.canClean({ cleanable: true, eligible: 2 }), true)
  assert.equal(m.canClean({ cleanable: false, eligible: 2 }), false)
  assert.match(m.gateReason({ cleanable: false, eligible: 2 }), /Scan only/)
  assert.equal(m.canClean({ cleanable: true, eligible: 0 }), false)
  assert.equal(m.canClean({ cleanable: true, eligible: 2, error: 'boom' }), false)
  assert.equal(m.gateReason({ cleanable: true, eligible: 2 }), null)
})

test('the typed confirm is the category ids, sorted, joined with commas', () => {
  assert.equal(m.confirmText(['run-folders', 'caches']), 'caches,run-folders')
  assert.equal(m.confirmText(['caches']), 'caches')
})

test('pressure follows the thresholds the server sent and claims nothing without them', () => {
  const disk = (u) => ({ disk: { total_gb: 1, free_gb: 1, used_pct: u }, pressure_pct: 85, emergency_pct: 95 })
  assert.equal(m.pressureOf(disk(50)), 'ok')
  assert.equal(m.pressureOf(disk(85)), 'pressure')
  assert.equal(m.pressureOf(disk(96)), 'emergency')
  assert.equal(m.pressureOf({ disk: null }), 'unknown')
  assert.equal(m.pressureOf({ disk: { used_pct: 99 } }), 'unknown')
})

test('sizes read in plain units', () => {
  assert.equal(m.fmtMb(12.4), '12 MB')
  assert.equal(m.fmtMb(2048), '2.0 GB')
  assert.equal(m.fmtMb(undefined), '0 MB')
})

test('a result counts only when every row is ok, an empty answer confirms nothing', () => {
  assert.equal(m.cleanVerdict([{ name: 'a', ok: true, message: 'removed' }]).ok, true)
  assert.equal(m.cleanVerdict([{ name: 'a', ok: true, message: 'removed' }, { name: 'b', ok: false, message: 'still there' }]).ok, false)
  assert.equal(m.cleanVerdict([{ name: 'a', ok: null, message: 'would remove' }]).ok, false)
  assert.equal(m.cleanVerdict([]).ok, false)
  assert.equal(m.cleanVerdict(undefined).ok, false)
})

test('the read back scan flags a category that still lists eligible items', () => {
  assert.deepEqual(m.leftover([{ id: 'a', eligible: 0 }, { id: 'b', eligible: 2 }]), ['b'])
  assert.deepEqual(m.leftover(undefined), [])
})

test('the page sends a dry run before any real call and never decides what is safe', () => {
  const page = readFileSync(new URL('../src/components/Disk.tsx', import.meta.url), 'utf8')
  assert.ok(page.indexOf('postDiskPlan') < page.indexOf('postDiskClean('), 'plan comes first')
  assert.match(page, /requireText: typed/)
  assert.match(page, /if \(!canClean\(cat\)\) return/)
  assert.doesNotMatch(page, /size_mb\s*[<>]|eligible_mb\s*[<>]/)
})

test('the app asks the server for the dry run flag and the typed confirm', () => {
  const data = readFileSync(new URL('../src/lib/diskData.ts', import.meta.url), 'utf8')
  assert.match(data, /dry_run: true/)
  assert.match(data, /dry_run: false, confirm/)
  assert.match(data, /404/)
})
