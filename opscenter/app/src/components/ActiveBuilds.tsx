// The active builds panel: agent work that is running, stuck, failed or finished, from the consumer's own feed. It shows on the Action Center
// and on the Operations overview. A row can carry the pull request that holds the work and one plain sentence on what happened or what to do.
// It reads and links, and draws a Stop button only on a row the consumer's builds provider marked stoppable (standards/automation-safety.md):
// the button asks the server for a dry run, shows what it would stop, wants the build title typed, and then reports the read back and never
// the signal alone. The decisions live in lib/activeBuilds.ts so a test can load them without the browser.

import { Button, useConfirm } from '@kit'
import { useState } from 'react'
import type { ActiveBuild, StopAnswer } from '../lib/activeBuilds'
import { postActiveBuildStop, useActiveBuilds } from '../lib/data'
import { canStop, orderedBuilds, panelMode, prLine, rowAge, rowNote, safeLink, stateWord, stopRequest, stopResultText, summaryLine } from '../lib/activeBuilds'
import './ActiveBuilds.css'

function StopButton({ build, reload }: { build: ActiveBuild; reload: () => void }) {
  const { confirm, dialog } = useConfirm()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const go = async () => {
    setBusy(true)
    setMsg(null)
    try {
      // The dry run first: it changes nothing and gives the approval for the row as the server reads it now.
      const dry = await postActiveBuildStop(stopRequest(build.id))
      const plan = dry.would_stop
      if (!plan) throw new Error('The server gave no plan, nothing was stopped.')
      const done: { answer: StopAnswer | null } = { answer: null }
      const ok = await confirm({
        title: `Stop ${plan.title}?`,
        body: 'This signals the build process and its direct children. Anything it was doing stops where it is. I read the build source again afterwards and tell you whether it ended.',
        confirmLabel: 'Stop build',
        danger: true,
        requireText: plan.title,
        requireTextLabel: `Type ${plan.title} to confirm`,
        action: async () => {
          done.answer = await postActiveBuildStop(stopRequest(build.id, plan))
        },
      })
      if (ok && done.answer) setMsg({ ok: done.answer.stopped, text: stopResultText(done.answer) })
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy(false)
      reload()
    }
  }
  return (
    <>
      <Button size="sm" variant="danger" loading={busy} disabled={busy} onClick={go} aria-label={`Stop ${build.title}`}>
        Stop
      </Button>
      {msg && (
        <p className="ac-builds-detail ac-builds-stopmsg" role={msg.ok ? 'status' : 'alert'}>
          {msg.text}
        </p>
      )}
      {dialog}
    </>
  )
}

export default function ActiveBuilds() {
  const { data, refresh } = useActiveBuilds()
  const mode = panelMode(data)
  if (mode === 'hidden' || !data || !data.configured) return null
  const now = Date.now() / 1000
  const summary = summaryLine(data.counts)
  return (
    <section className="ac-builds" aria-labelledby="ac-builds-h">
      <h2 id="ac-builds-h">
        Active builds {summary && <span className="muted">({summary})</span>}
      </h2>
      {mode === 'error' && (
        <p className="ac-builds-note" role="status">
          I could not read the build source: {data.error}. This is not the same as nothing running.
        </p>
      )}
      {mode === 'quiet' && <p className="muted ac-builds-note">Nothing is running, stuck or failed.</p>}
      {mode === 'list' && (
        <ul>
          {orderedBuilds(data.builds).map((b) => {
            const href = safeLink(b.url)
            const title = href ? (
              <a href={href} target="_blank" rel="noreferrer noopener">
                {b.title}
              </a>
            ) : (
              <span>{b.title}</span>
            )
            const pr = prLine(b.pr)
            const note = rowNote(b, now)
            return (
              <li key={b.id} data-state={b.state}>
                <span className="ac-builds-state">{stateWord(b.state)}</span>
                <span className="ac-builds-title">{title}</span>
                <span className="ac-builds-age muted">{[b.activity, rowAge(b, now)].filter(Boolean).join(', ')}</span>
                {pr && (
                  <span className="ac-builds-pr">
                    {pr.href ? (
                      <a
                        className="ac-builds-pr-link"
                        href={pr.href}
                        target="_blank"
                        rel="noreferrer noopener"
                        aria-label={`Pull request ${pr.number}, opens the pull request`}
                      >
                        #{pr.number}
                      </a>
                    ) : (
                      <span className="ac-builds-pr-num">#{pr.number}</span>
                    )}
                    <span className="muted">{pr.text}</span>
                  </span>
                )}
                {canStop(b) && <StopButton build={b} reload={refresh} />}
                {note && <p className="ac-builds-detail muted">{note}</p>}
              </li>
            )
          })}
        </ul>
      )}
      {data.truncated > 0 && <p className="muted ac-builds-note">{data.truncated} more not shown.</p>}
    </section>
  )
}
