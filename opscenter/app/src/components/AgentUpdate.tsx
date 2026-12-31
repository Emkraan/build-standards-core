// Agent update (Operations, Host and access): the installed version, whether an update is available and which, whether the operator's local
// customisation is in place (only when a check command is set), what the after-update step recorded, and one button that runs the update.
// The update restarts the agent gateway, so the confirm says what that cuts off, the server refuses while anything runs (an explicit second
// confirm, Update anyway, overrides that one refusal) and the update runs detached so it survives a restart of this server. The check uses
// the network, so the server answers from a cache and Check now refreshes it. A failed check shows as failed, never as up to date.
// The wording and the decisions are in lib/agentUpdateSlot.ts.
import { Alert, Button, Card, CardHead, Pill, Skeleton, useConfirm } from '@kit'
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { AgentUpdateRefused, postAgentUpdate, postAgentUpdateCheck, useAgentUpdate } from '../lib/agentUpdateData'
import { busyLines, checkLine, patchLine, recordLine, runLine, updateTone } from '../lib/agentUpdateSlot'
import { relTime } from '../lib/data'
import { stamp } from '../lib/time'
import { KeyValues } from '../pages/infra/parts'
import { LoadError } from './StateBlocks'

const when = (iso: string | null | undefined) => (iso ? `${stamp(iso)} (${relTime(iso)})` : 'unknown time')

export default function AgentUpdate() {
  const { data, error, refresh, mutate } = useAgentUpdate()
  const { confirm: ask, dialog } = useConfirm()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const running = !!data?.run?.running
  const refreshing = !!data?.refreshing
  // Poll every 3 s while the update or a check runs, so the log tail and the verdict show as they happen.
  useEffect(() => {
    if (!running && !refreshing) return
    const id = window.setInterval(refresh, 3_000)
    return () => window.clearInterval(id)
  }, [running, refreshing, refresh])

  if (!data) return error ? <LoadError title="The agent update status did not load" error={error} /> : <Skeleton variant="card" label="Loading the agent update status" />
  const { tone, word } = updateTone(data)
  const pill = (
    <Pill tone={tone} dot>
      {word}
    </Pill>
  )
  if (data.error) {
    return (
      <Card tone="amber">
        <CardHead title="Agent update" controls={pill} />
        <p>Status unreadable: {data.error}</p>
      </Card>
    )
  }

  const c = data.check
  const patches = patchLine(data, relTime)
  const patchBad = data.patches?.state === 'missing' || data.patches?.state === 'unknown'
  const checkFailed = c?.state === 'failed'
  const locked = busy || running || !!data.marker || refreshing

  const send = async (anyway: boolean): Promise<void> => {
    setBusy(true)
    setErr('')
    try {
      const started = await postAgentUpdate(anyway)
      mutate(() => ({ ...data, ...started }))
    } catch (e) {
      if (e instanceof AgentUpdateRefused && e.kind === 'busy') {
        const [first, ...rest] = busyLines(e.busy, e.unreadable)
        const second = await ask({
          title: 'Update anyway while the agent is busy?',
          body: (
            <>
              <p>{first}</p>
              {rest.length > 0 && (
                <ul>
                  {rest.map((l) => (
                    <li key={l}>{l}</li>
                  ))}
                </ul>
              )}
              <p>The update restarts the gateway and cuts these off. Whatever they were doing is lost.</p>
            </>
          ),
          confirmLabel: 'Update anyway',
          danger: true,
        })
        if (second) {
          await send(true)
          return
        }
      } else {
        setErr(e instanceof Error ? e.message : String(e))
      }
    } finally {
      setBusy(false)
    }
  }

  const update = async () => {
    const ok = await ask({
      title: `Update the agent${c?.target ? ` to ${c.target}` : ''}?`,
      body: (
        <p>
          The update restarts the agent gateway, so scheduled jobs and the API on this host stop for a short while and running chats are cut off. The agent app needs
          reopening afterwards. If anything is running now, you get a second question before it starts.
        </p>
      ),
      confirmLabel: 'Update',
      danger: true,
    })
    if (ok) await send(false)
  }

  const checkNow = () => {
    setBusy(true)
    setErr('')
    postAgentUpdateCheck()
      .then((d) => mutate(() => ({ ...data, ...d })))
      .catch((e) => setErr(e instanceof Error ? e.message : String(e)))
      .finally(() => setBusy(false))
  }

  const rows: [string, ReactNode][] = [
    ['Installed', data.installed?.line || `Unreadable${data.installed?.error ? `: ${data.installed.error}` : ''}`],
    ['Update', checkLine(data, relTime)],
    ...(patches === null ? [] : [['Local customisation', patches] as [string, ReactNode]]),
    ['After-update record', recordLine(data, when)],
    ['Last update from here', runLine(data, when)],
  ]
  const updateReason = locked ? (running || data.marker ? 'An update is running' : refreshing ? 'A check is already running' : undefined) : data.can_update ? undefined : data.update_reason || 'Not possible right now'
  const checkReason = running || data.marker ? 'An update is running' : refreshing ? 'A check is already running' : undefined
  return (
    <Card tone={patchBad || (!!data.run && !data.run.running && !data.run.ok) ? 'red' : checkFailed || c?.state === 'available' ? 'amber' : undefined}>
      {dialog}
      <CardHead title="Agent update" subtitle={`Channel ${data.channel ?? 'stable'}`} controls={pill} />
      {running && <p>The update is running. Reopen the agent app when it finishes.</p>}
      {!running && data.run?.ok && <p>The last update finished. Reopen the agent app.</p>}
      {checkFailed && <Alert tone="warning" title="The last update check failed, so I cannot say whether the agent is up to date. Check now tries again." />}
      {data.patches?.state === 'missing' && (
        <Alert tone="warning" title="The local customisation is not in place. The after-update step puts it back, and a row that stays red needs an edit to the customisation." />
      )}
      <KeyValues rows={rows} />
      {data.run?.log_tail && (
        <pre className="agent-update-log" aria-label="Update log">
          {data.run.log_tail}
        </pre>
      )}
      {err && (
        <Alert tone="danger" title="The update did not start">
          {err}
        </Alert>
      )}
      <div className="infra-area-foot hermes-actions">
        <Button size="sm" variant="danger" loading={busy && !refreshing} disabledReason={updateReason} onClick={update}>
          Update
        </Button>
        <Button size="sm" variant="secondary" disabledReason={busy ? 'Working' : checkReason} onClick={checkNow}>
          Check now
        </Button>
        <span className="infra-muted">Restarts the agent gateway and cuts off running chats. The check runs in the background and can take a minute.</span>
      </div>
    </Card>
  )
}
