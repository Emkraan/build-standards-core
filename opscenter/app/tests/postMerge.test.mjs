import assert from 'node:assert/strict'
import { test } from 'node:test'
import { postMergeCardState, postMergeOpen, spanText } from '../src/lib/postMerge.ts'

const view = (over) => ({ configured: true, items: [], open: 0, failed: 0, error: null, ...over })

test('the tab adds a count only when the server has one', () => {
  assert.equal(postMergeOpen(null), undefined)
  assert.equal(postMergeOpen({ configured: false }), undefined)
  assert.equal(postMergeOpen(view({ open: null, error: 'the store could not be read' })), undefined)
  assert.equal(postMergeOpen(view({ open: 3 })), 3)
})

test('a failed or overdue check is stuck, a passed one is ready, the rest wait', () => {
  assert.equal(postMergeCardState({ status: 'failed', stale: false }), 'stuck')
  assert.equal(postMergeCardState({ status: 'pending', stale: true }), 'stuck')
  assert.equal(postMergeCardState({ status: 'pending', stale: false }), 'waiting')
  assert.equal(postMergeCardState({ status: 'passed', stale: false }), 'ready')
})

test('an age reads in plain words', () => {
  assert.deepEqual([null, 0.4, 1.2, 1.6, 47, 72].map(spanText), ['unknown', 'under an hour', '1 hour', '2 hours', '47 hours', '3 days'])
})
