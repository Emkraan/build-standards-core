// QuietLine (pages/reviews/parts.tsx): the one quiet line for an empty Needs me list, and where it is and is not used.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const parts = read('../src/pages/reviews/parts.tsx')

test('QuietLine is a status line with a still success dot and the text beside it', () => {
  assert.match(parts, /export function QuietLine\(\{ children \}: \{ children: ReactNode \}\)/)
  assert.match(parts, /<p className="rh-quiet" role="status">/)
  assert.match(parts, /<StatusDot tone="success" pulse=\{false\} label="All clear" \/>/)
  assert.match(read('../src/pages/ReviewsHub.css'), /\.rh-quiet \{[^}]*display: flex/)
})

test('an empty Needs me list on a repo and on the team page uses it', () => {
  assert.match(read('../src/pages/RepoReviews.tsx'), /<QuietLine>\{`Nothing in \$\{repo\.label \|\| slug\} waits on me\.`\}<\/QuietLine>/)
  assert.match(read('../src/pages/TeamReviews.tsx'), /<QuietLine>Nothing in team waits on me\.<\/QuietLine>/)
})

test('a list that can be empty because a source is unreadable keeps the plain empty state', () => {
  assert.match(read('../src/components/PrivilegedReviews.tsx'), /<EmptyState compact title=\{s\.status === 'ok' \?/)
})
