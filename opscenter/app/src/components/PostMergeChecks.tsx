// A merged pull request leaves every page, so a check that can only run after the merge (the first live run of a changed job, a dashboard value, an
// apply) would leave no trace. This card lists each one until it has a verdict. The server decides status, age and what needs attention. With no
// provider configured (GET api/post-merge answers 404) it draws nothing.
import { Card, CardHead, EmptyState } from '@kit'
import { usePostMerge } from '../lib/data'
import type { PostMergeItem } from '../lib/postMerge'
import { postMergeCardState, spanText } from '../lib/postMerge'
import { ErrorLine, Line, LinkButton, ReviewItem, StateLegend, Tag } from '../pages/reviews/parts'

function CheckItem({ i }: { i: PostMergeItem }) {
  const failed = i.status === 'failed'
  const passed = i.status === 'passed'
  const ends = [i.due && `Due ${i.due}`, i.closer && `Closed by ${i.closer}`].filter(Boolean).join(' \u00b7 ')
  return (
    <ReviewItem
      state={postMergeCardState(i)}
      top={
        <>
          <Tag tone="neutral">
            {i.repo.split('/').pop()} #{i.pr}
          </Tag>
          <Tag tone={failed ? 'alert' : passed ? 'good' : 'neutral'}>{failed ? 'check failed' : passed ? 'check passed' : 'waiting for its event'}</Tag>
          {i.stale && <Tag tone="warn">{i.problem}</Tag>}
        </>
      }
      title={i.title}
      meta={
        <>
          Added {spanText(i.age_hours)} ago &middot; {i.owner}
        </>
      }
      actions={i.url ? <LinkButton href={i.url}>Open PR</LinkButton> : undefined}
    >
      <Line>{i.check}</Line>
      {ends && !passed && <Line>{ends}</Line>}
      {i.note && <Line>{i.note}</Line>}
    </ReviewItem>
  )
}

export function PostMergeChecks() {
  const { data, error } = usePostMerge()
  if (data ? !data.configured : !error) return null
  const view = data?.configured ? data : null
  const items = view?.items ?? []
  const problem = view?.error || error
  return (
    <Card as="section">
      <CardHead
        title="Merged, check pending"
        subtitle="Merged PRs with a check that can only run after the merge. Each waits for the event named in its check and is closed with the evidence. A passed check leaves after a day. A failed one stays until it is dealt with."
      />
      {problem && <ErrorLine>{problem}</ErrorLine>}
      {items.length > 0 ? (
        <div className="rh-list">
          <StateLegend
            states={['stuck', 'waiting', 'ready']}
            labels={{ stuck: 'Failed, past its due date, or its closer is gone', waiting: 'Waiting for its event', ready: 'Passed' }}
          />
          {items.map((i) => (
            <CheckItem key={i.key} i={i} />
          ))}
        </div>
      ) : (
        !problem && <EmptyState compact title="No post-merge checks waiting." />
      )}
    </Card>
  )
}
