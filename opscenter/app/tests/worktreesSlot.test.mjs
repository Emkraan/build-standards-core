// Date: 2026-12-11
// The worktree cleanup page decisions (opscenter/DESIGN.md 12.117): the slot is off on a 404, a removal is a dry run first, the typed
// confirm is the sorted folder names, one row with work per request, and a result counts only when every row says ok.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/worktreesSlot.ts'

test('the slot is off only when marked off, unknown until answered', () => {
  assert.equal(m.worktreeSlot(null), 'unknown')
  assert.equal(m.worktreeSlot(m.WORKTREES_OFF), 'off')
  assert.equal(m.worktreeSlot({ slot: undefined }), 'on')
  assert.equal(m.WORKTREES_OFF.total, 0)
})

test('the typed confirm is the folder names, sorted, joined with commas', () => {
  assert.equal(m.confirmText(['/r/wt/zeta', '/r/wt/alpha/']), 'alpha,zeta')
  assert.equal(m.confirmText(['/r/wt/one']), 'one')
})

test('one row with work per request, merged rows batch freely', () => {
  const r = (state) => ({ state })
  assert.equal(m.splitBatch([r('remove'), r('remove'), r('review')]).ok, true)
  assert.equal(m.splitBatch([r('review'), r('idle')]).ok, false)
  assert.equal(m.needsBackup('idle'), true)
  assert.equal(m.needsBackup('remove'), false)
})

test('counts repeat what the dry run read, so a moved row is refused by the server', () => {
  assert.deepEqual(m.countsFor([{ path: '/a', dirty_files: 2, ahead: 1 }, { path: '/b' }]), { '/a': { dirty_files: 2, ahead: 1 }, '/b': { dirty_files: 0, ahead: 0 } })
})

test('a result counts only when every row is ok, an empty answer confirms nothing', () => {
  assert.equal(m.removeVerdict([{ path: '/a/x', ok: true, message: 'removed' }]).ok, true)
  assert.equal(m.removeVerdict([{ path: '/a/x', ok: true, message: 'removed' }, { path: '/a/y', ok: false, message: 'kept' }]).ok, false)
  assert.equal(m.removeVerdict([]).ok, false)
  assert.equal(m.removeVerdict(undefined).ok, false)
})

test('the page says what would be lost in plain words', () => {
  assert.match(m.lostLine({ state: 'remove', dirty_files: 0, ahead: 0 }), /merged/)
  assert.match(m.lostLine({ state: 'review', dirty_files: 1, ahead: 3 }), /1 changed file and 3 commits/)
})

test('the page sends a dry run before any real call and never decides what is safe', () => {
  const page = readFileSync(new URL('../src/components/Worktrees.tsx', import.meta.url), 'utf8')
  assert.ok(page.indexOf('postWorktreePlan') < page.indexOf('postWorktreeRemove('), 'plan comes first')
  assert.match(page, /requireText: plan\.confirm_with/)
  assert.doesNotMatch(page, /size_mb\s*[<>]|dirty_files\s*===?\s*0/)
})

test('the repo picker needs more than one repo, and a scan answer keeps the list', () => {
  assert.deepEqual(m.repoChoices(null), [])
  assert.deepEqual(m.repoChoices({}), [])
  assert.deepEqual(m.repoChoices({ repos: ['alpha'] }), [])
  assert.deepEqual(m.repoChoices({ repos: ['alpha', 'beta'] }), ['alpha', 'beta'])
  assert.deepEqual(m.keepRepos({ total: 2 }, { repos: ['alpha', 'beta'] }).repos, ['alpha', 'beta'])
})
