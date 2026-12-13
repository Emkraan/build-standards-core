// The Routing tab pages its two long lists and shows a long reason as wrapping text beside a short outcome pill.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ROUTING_PAGE, capRows, moreLabel, splitFate } from '../src/lib/routingPage.ts'

const rows = Array.from({ length: 60 }, (_, i) => i)

test('the first page of rows shows and the button counts what is left', () => {
  assert.equal(ROUTING_PAGE, 25)
  assert.equal(capRows(rows, ROUTING_PAGE).length, 25)
  assert.equal(moreLabel(60, 25), 'Show 25 more (35 left)')
})

test('the last page asks for only what is left and then the button goes away', () => {
  assert.equal(moreLabel(60, 50), 'Show 10 more (10 left)')
  assert.equal(moreLabel(60, 75), '')
  assert.equal(moreLabel(0, 25), '')
  assert.equal(capRows(rows, 75).length, 60)
})

test('a bad cap never throws or goes negative', () => {
  assert.deepEqual(capRows(rows, -4), [])
  assert.equal(moreLabel(10, -4), 'Show 10 more (10 left)')
})

test('a fate splits at the first colon into an outcome and a reason', () => {
  assert.deepEqual(splitFate('Dropped: duplicate of an item: already open'), { kind: 'Dropped', reason: 'duplicate of an item: already open' })
  assert.deepEqual(splitFate('Item: Fix the thing'), { kind: 'Item', reason: 'Fix the thing' })
  assert.deepEqual(splitFate('Not accounted for by the last analysis'), { kind: 'Not accounted for by the last analysis', reason: '' })
  assert.deepEqual(splitFate(''), { kind: '', reason: '' })
})
