import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { ownPrGuide, platformGuide, repoGuide, teamGuide } from '../src/lib/buttonGuide.ts'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const labels = (rows) => rows.map((r) => r.label)
const cases = [
  platformGuide({}),
  platformGuide({ plan: true }),
  platformGuide({ retry: true }),
  platformGuide({ retry: true, owners: true }),
  platformGuide({ holds: true }),
  platformGuide({ threads: true }),
  ownPrGuide({ triage: true, approve: 'merge', ready: true, accept: true, label: 'on-hold', discuss: true }),
  ownPrGuide({ approve: 'anyway' }),
  repoGuide({}),
  repoGuide({ approve: true, rerun: true }),
  teamGuide('signoff', 'merge'),
  teamGuide('ready_to_merge', 'merge'),
  teamGuide('escalated', 'approve'),
  teamGuide('direction', null),
]

test('a platform card names the button it shows', () => {
  assert.deepEqual(labels(platformGuide({})), ['Approve as me', 'Request changes', 'Open PR', 'Discuss with the assistant'])
  assert.deepEqual(labels(platformGuide({ retry: true, holds: true }))[0], 'Retry merge')
  assert.deepEqual(labels(platformGuide({ threads: true })), ['Request changes', 'Open PR', 'Discuss with the assistant'])
})

test('a merge that waits on another team folds the retry and never leads with it', () => {
  const rows = platformGuide({ retry: true, owners: true })
  assert.equal(rows[0].label, 'Request changes')
  const retry = rows.find((r) => r.label === 'Retry merge')
  assert.equal(retry.more, true)
  assert.match(retry.when, /after the team/)
  assert.equal(platformGuide({ retry: true })[0].more, undefined)
  const src = read('../src/pages/PlatformReviews.tsx')
  assert.match(src, /\{owners && !locked && <CodeOwnerWaitLines w=\{owners\} \/>\}/)
})

test('the emergency merge is only named when a window holds the change, and sits under More actions', () => {
  assert.ok(!labels(platformGuide({})).includes('Merge now (ECR override)'))
  const row = platformGuide({ holds: true }).find((r) => r.label === 'Merge now (ECR override)')
  assert.equal(row.more, true)
})

test('held plan runs are mentioned only when the card has them', () => {
  assert.match(platformGuide({ plan: true })[0].does, /held plan runs/)
  assert.doesNotMatch(platformGuide({})[0].does, /plan runs/)
})

test('repo and team cards name only the buttons they show', () => {
  assert.deepEqual(labels(repoGuide({})), ['Open PR', 'Discuss with the assistant'])
  assert.deepEqual(labels(repoGuide({ approve: true, rerun: true })), ['Approve this head', 'Re-run failed', 'Open PR', 'Discuss with the assistant'])
  assert.equal(teamGuide('signoff', 'merge')[0].label, 'Approve and merge')
  assert.equal(teamGuide('ready_to_merge', 'merge')[0].label, 'Merge')
  assert.deepEqual(labels(teamGuide('direction', null)), ['Open PR', 'Discuss with the assistant'])
})

test('one of my own PRs names only the buttons it shows', () => {
  assert.deepEqual(labels(ownPrGuide({})), ['Open PR'])
  assert.deepEqual(labels(ownPrGuide({ approve: 'anyway', discuss: true })), ['Approve anyway', 'Open PR', 'Discuss with the assistant'])
  assert.match(ownPrGuide({ label: 'on-hold' })[0].does, /Removes on-hold/)
})

test('every label in a guide is a label the page draws', () => {
  const src = ['../src/pages/PlatformReviews.tsx', '../src/pages/RepoReviews.tsx', '../src/pages/TeamReviews.tsx', '../src/components/DiscussPr.tsx'].map(read).join('\n')
  for (const l of new Set(cases.flatMap(labels))) assert.ok(src.includes(l), `no button says ${l}`)
})

test('every row says what the click does and when to click it', () => {
  for (const r of cases.flat()) {
    assert.ok(r.does.length > 20 && r.when.length > 20, r.label)
    assert.ok(!/;/.test(r.does + r.when), r.label)
  }
})

test('discuss and the emergency merge are folded on every card', () => {
  for (const p of ['PlatformReviews', 'RepoReviews', 'TeamReviews']) {
    const src = read(`../src/pages/${p}.tsx`)
    for (const m of src.matchAll(/<DiscussPr/g)) assert.ok(src.lastIndexOf('<MoreActions>', m.index) > src.lastIndexOf('</MoreActions>', m.index), p)
  }
  const page = read('../src/pages/PlatformReviews.tsx')
  const at = page.indexOf('Merge now (ECR override)\n')
  assert.ok(page.lastIndexOf('<MoreActions>', at) > page.lastIndexOf('</MoreActions>', at))
})
