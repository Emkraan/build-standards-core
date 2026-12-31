// What each button on a review card does and when to click it. The rows are built from the same facts that decide
// which buttons the card shows, so the guide never names a button that is not there. Pure, no React.

export interface GuideRow {
  label: string
  does: string
  when: string
  /** The button sits under More actions, not in the main column. */
  more?: boolean
}

export const OPEN_PR_ROW: GuideRow = {
  label: 'Open PR',
  does: 'Opens the PR on the code host. Nothing is approved or run.',
  when: 'You want to read the diff or the conversation yourself.',
}
export const DISCUSS_ROW: GuideRow = {
  label: 'Discuss with the assistant',
  does: 'Opens an assistant session with this PR loaded. Nothing is approved or run.',
  when: 'You have a question, or want something changed before you decide.',
  more: true,
}
const REQUEST_CHANGES_ROW: GuideRow = {
  label: 'Request changes',
  does: 'Opens a box for an optional comment, then posts a changes-requested review as you and rejects any held plan runs.',
  when: 'Something must change before this can merge.',
}

/** A platform card that needs me. `threads`: approved already, open conversations hold the merge.
    `owners`: approved already, another team's code owner approval is missing, so the retry is not the way on. */
export function platformGuide(o: { threads?: boolean; retry?: boolean; owners?: boolean; holds?: boolean; plan?: boolean }): GuideRow[] {
  if (o.threads) return [REQUEST_CHANGES_ROW, OPEN_PR_ROW, DISCUSS_ROW]
  const plan = o.plan ? ' It also approves the held plan runs.' : ''
  const main: GuideRow = o.retry
    ? {
        label: 'Retry merge',
        does: `Approves again as you and queues the merge that did not queue.${plan}`,
        when: o.owners ? 'Only after the team named on the card approved.' : 'The error shown on the card is fixed or was temporary.',
        ...(o.owners ? { more: true } : {}),
      }
    : o.holds
      ? {
          label: 'Approve, merge in window',
          does: `Approves the PR as you now. The merge waits for the change window.${plan}`,
          when: 'You have read the brief and the change can wait for its window.',
        }
      : {
          label: 'Approve as me',
          does: `Approves the PR as you and queues the merge.${plan}`,
          when: 'You have read the brief and accept the risks it lists.',
        }
  const rows = main.more ? [REQUEST_CHANGES_ROW, OPEN_PR_ROW, main] : [main, REQUEST_CHANGES_ROW, OPEN_PR_ROW]
  if (o.holds)
    rows.push({
      label: 'Merge now (ECR override)',
      does: 'Approves and merges right away, outside the change window, as an emergency change. It asks for a reason, which is recorded.',
      when: 'Only for an emergency that cannot wait for the window.',
      more: true,
    })
  return [...rows, DISCUSS_ROW]
}

/** A repo card that needs me. */
export function repoGuide(o: { approve?: boolean; rerun?: boolean }): GuideRow[] {
  const rows: GuideRow[] = []
  if (o.approve)
    rows.push({
      label: 'Approve this head',
      does: 'Gives the owner approval on exactly this commit. A new push drops it. The merge lane takes the PR next.',
      when: 'You have read what the check flagged and accept it.',
    })
  if (o.rerun)
    rows.push({
      label: 'Re-run failed',
      does: 'Starts the failed checks again on the same commit. Nothing is approved.',
      when: 'The failure looks temporary, for example a network error.',
    })
  return [...rows, OPEN_PR_ROW, DISCUSS_ROW]
}

/** A team card that needs me. `act` is null when the card has no decision button of its own. */
export function teamGuide(kind: string | undefined, act: 'merge' | 'approve' | null): GuideRow[] {
  const rows: GuideRow[] = []
  if (kind === 'signoff')
    rows.push({
      label: 'Approve and merge',
      does: 'Records your sign-off on this commit and merges the PR.',
      when: 'You accept the rules listed on the card.',
    })
  else if (act === 'merge')
    rows.push({
      label: 'Merge',
      does: 'Merges the PR now with your maintainer bypass.',
      when: 'The PR is yours and you are done with it.',
    })
  else if (act === 'approve')
    rows.push({
      label: 'Approve as me',
      does: 'Approves the PR as you. The review lane merges it on its next pass.',
      when: 'You have read why it was escalated and accept it.',
    })
  return [...rows, OPEN_PR_ROW, DISCUSS_ROW]
}

/** One of my own PRs on the platform. `label` is the hold label the card offers to remove. */
export function ownPrGuide(o: {
  triage?: boolean
  approve?: 'merge' | 'anyway' | null
  ready?: boolean
  accept?: boolean
  label?: string | null
  discuss?: boolean
}): GuideRow[] {
  const rows: GuideRow[] = []
  if (o.triage)
    rows.push({
      label: 'Triage findings',
      does: 'Opens the list of review findings on this commit so you can answer each one. Nothing merges.',
      when: 'The automated review raised findings and the PR waits on your call.',
    })
  if (o.approve === 'anyway')
    rows.push({
      label: 'Approve anyway',
      does: 'Signs off and merges now, even though the PR waits on another one.',
      when: 'You know the other PR does not matter for this one.',
    })
  else if (o.approve)
    rows.push({
      label: 'Approve and merge',
      does: 'Checks the PR again, then merges this exact commit with your admin bypass.',
      when: 'You accept the policy rules listed on the card.',
    })
  if (o.ready)
    rows.push({
      label: 'Mark ready for review',
      does: 'Marks the draft ready. It merges nothing itself, but the merge lane can take the PR once every check is green.',
      when: 'The work is finished and you want it to ship.',
    })
  if (o.accept)
    rows.push({
      label: 'Accept the risk',
      does: 'Applies the override label for the blocking findings you already triaged on this commit. It does not merge. A new push removes it.',
      when: 'You triaged the findings and accept them as they are.',
    })
  if (o.label)
    rows.push({
      label: 'Remove hold label',
      does: `Removes ${o.label} from the PR. If nothing else holds it, the merge lane takes it next.`,
      when: 'The reason you held it is gone.',
    })
  return [...rows, OPEN_PR_ROW, ...(o.discuss ? [DISCUSS_ROW] : [])]
}
