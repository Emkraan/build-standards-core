// The Completed log caps its day groups: the newest week first, a click adds another week, a filter shows every match.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DAY_PAGE, olderDays, visibleDays } from '../src/lib/dayCap.ts'

const days = Array.from({ length: 20 }, (_, i) => `d${i}`)

test('the newest week shows first and the rest is counted', () => {
  assert.equal(DAY_PAGE, 7)
  assert.deepEqual(visibleDays(days, DAY_PAGE, false), days.slice(0, 7))
  assert.equal(olderDays(days.length, DAY_PAGE, false), 13)
})

test('each click adds a week until nothing is left', () => {
  assert.equal(visibleDays(days, DAY_PAGE * 2, false).length, 14)
  assert.equal(olderDays(days.length, DAY_PAGE * 3, false), 0)
  assert.equal(visibleDays(days, DAY_PAGE * 3, false).length, 20)
})

test('a filter shows every match and hides the button', () => {
  assert.equal(visibleDays(days, DAY_PAGE, true).length, 20)
  assert.equal(olderDays(days.length, DAY_PAGE, true), 0)
})

test('a short log and a bad cap never throw or go negative', () => {
  assert.deepEqual(visibleDays(['a', 'b'], DAY_PAGE, false), ['a', 'b'])
  assert.equal(olderDays(2, DAY_PAGE, false), 0)
  assert.deepEqual(visibleDays(days, -3, false), [])
  assert.equal(olderDays(5, -3, false), 5)
  assert.deepEqual(visibleDays([], DAY_PAGE, false), [])
})
