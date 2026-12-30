import assert from 'node:assert/strict'
import { test } from 'node:test'
import { reviewRepos } from '../src/lib/reviewRepos.ts'

test('every configured repo gets a tab under its label, in the configured order', () => {
  assert.deepEqual(reviewRepos([{ slug: 'site', label: 'Site' }, { slug: 'tools' }]), [
    { slug: 'site', label: 'Site' },
    { slug: 'tools', label: 'tools' },
  ])
})

test('no list is no tabs, and a repo never takes the address of a fixed tab', () => {
  assert.deepEqual(reviewRepos(undefined), [])
  assert.deepEqual(reviewRepos([{ slug: 'team' }, { slug: 'platform' }]), [])
})
