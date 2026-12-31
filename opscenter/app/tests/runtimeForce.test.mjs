// Date: 2026-12-30
// The confirm of the forced restart lists only work it cuts off, and an unread list is never "nothing".
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { cutLines } from '../src/lib/runtimeForce.ts'

const name = (k) => k.toUpperCase()

test('an unread list is a warning and an empty one says so', () => {
  assert.match(cutLines(undefined, name)[0], /could not be read/)
  assert.match(cutLines([], name)[0], /^Nothing/)
})

test('work that lives elsewhere is not listed, gateway and unmarked work is', () => {
  const lines = cutLines([{ kind: 'cron', label: 'a' }, { kind: 'session', label: 'b', where: 'gateway' }, { kind: 'session', label: 'c', where: 'desktop' }], name)
  assert.deepEqual(lines, ['This cuts off 2 running items:', 'CRON "a"', 'SESSION "b"'])
  assert.match(cutLines([{ kind: 'session', label: 'c', where: 'desktop' }], name)[0], /^Nothing/)
})

test('a long list is cut at six and counts the rest', () => {
  const lines = cutLines(Array.from({ length: 9 }, (_, i) => ({ kind: 'cron', label: `j${i}` })), name)
  assert.equal(lines.length, 8)
  assert.equal(lines.at(-1), 'and 3 more')
})
