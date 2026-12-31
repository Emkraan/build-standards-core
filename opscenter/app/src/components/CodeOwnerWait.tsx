// A PR I approved that still needs another team's code owner approval (server/modules/codeowner_wait.py). My approval
// does not count for files that team owns, so a retry cannot merge it. The card names the team and the files.
import type { CodeOwnerWait } from '../lib/data'
import { Line } from '../pages/reviews/parts'

export const waitTeams = (w: CodeOwnerWait) => w.teams.map((t) => t.label).join(', ')

export function CodeOwnerWaitLines({ w }: { w: CodeOwnerWait }) {
  return (
    <>
      {w.teams.map((t) => (
        <Line key={t.label}>
          Your approval is on the code host. The merge also needs an approval from <b>{t.label}</b>, the code owner of{' '}
          {t.files.slice(0, 5).map((f, i) => (
            <span key={f}>
              {i ? ', ' : ''}
              <code>{f}</code>
            </span>
          ))}
          {t.files.length > 5 ? ` and ${t.files.length - 5} more` : ''}. Retrying the merge cannot work until they approve.
        </Line>
      ))}
    </>
  )
}
