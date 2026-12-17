// Plans Follow up with a session picker. It shows only when the runtime declared the optional `sessions` verb
// (useRuntimeCaps). The brief is built on the server from the real tracker. This modal only chooses where it goes:
// a new session, or a chat that is already open. Without the verb the Follow up button posts straight away and
// this file is never rendered.
import { Button, Field, Input, Modal, ModalSection, Pill, Segmented, Textarea, useToast } from '@kit'
import { useEffect, useState } from 'react'
import type { PlanProject, RuntimeChat } from '../lib/data'
import { fetchRuntimeChats, postPlanFollowUp, useTackleSessions } from '../lib/data'
import { relAgo } from '../lib/time'
import './PlanFollowUp.css'

type Target = 'new' | 'existing'

export function FollowUpModal({ p, onClose }: { p: PlanProject; onClose: () => void }) {
  const { toast } = useToast()
  const { reload } = useTackleSessions()
  const [target, setTarget] = useState<Target>('new')
  const [ctx, setCtx] = useState('')
  const [q, setQ] = useState('')
  const [chats, setChats] = useState<RuntimeChat[] | null>(null)
  const [pick, setPick] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const stuck = p.review?.stuck

  useEffect(() => {
    if (target !== 'existing') return
    let live = true
    const t = setTimeout(
      () => {
        fetchRuntimeChats(q.trim())
          .then((r) => {
            if (!live) return
            setChats(r)
            setPick((cur) => (r.some((c) => c.id === cur) ? cur : ''))
          })
          .catch((e) => {
            if (!live) return
            setChats([])
            setErr(e instanceof Error ? e.message : String(e))
          })
      },
      q ? 250 : 0,
    )
    return () => {
      live = false
      clearTimeout(t)
    }
  }, [target, q])

  const blocked = target === 'existing' && !pick
  const start = async () => {
    if (blocked || busy) return
    setBusy(true)
    setErr('')
    try {
      await postPlanFollowUp(p.slug, ctx.trim(), target === 'existing' ? pick : '')
      reload()
      toast('success', target === 'existing' ? 'Sending the brief to that chat' : 'Follow up started', { description: p.title })
      onClose()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      size="md"
      title={p.tracker ? `Follow up: ${p.title}` : `Create tracker: ${p.title}`}
      subtitle={`state/plans/projects/${p.slug}`}
      cancelLabel="Cancel"
    >
      <ModalSection title="What it does">
        <p className="pfu-note">
          {p.tracker
            ? 'The session gets the open steps, the ticket status and what landed since the last write. It checks each step against live, does the ones that are the owner\'s, stops at the ones that need a decision, and rewrites the tracker.'
            : 'The session reads the documents in this folder, checks live, and writes the first tracker.'}
        </p>
        {stuck && (
          <p className="pfu-stuck">
            <Pill tone="warning" dot>
              Stuck
            </Pill>{' '}
            {stuck.reasons.join('. ')}. The nightly reconcile has handed it over {stuck.handoffs} times.
          </p>
        )}
      </ModalSection>
      <ModalSection title="Where it goes">
        <Segmented
          label="Session"
          value={target}
          onChange={setTarget}
          options={[
            { value: 'new', label: 'New session' },
            { value: 'existing', label: 'Existing session' },
          ]}
        />
        {target === 'existing' && (
          <div className="pfu-chats">
            <Input
              type="search"
              placeholder="Find a chat by title"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              aria-label="Find a chat by title"
            />
            {chats === null ? (
              <p className="pfu-note">Loading chats...</p>
            ) : chats.length === 0 ? (
              <p className="pfu-note">No open chats match.</p>
            ) : (
              <ul className="pfu-list" role="radiogroup" aria-label="Existing sessions">
                {chats.map((c) => (
                  <li key={c.id}>
                    <button
                      type="button"
                      role="radio"
                      aria-checked={pick === c.id}
                      className={`pfu-chat${pick === c.id ? ' on' : ''}`}
                      onClick={() => setPick(c.id)}
                    >
                      <span className="pfu-chat-title">{c.title}</span>
                      <span className="pfu-chat-meta">
                        {c.source}
                        {c.last_active ? ` \u00b7 ${relAgo(c.last_active)}` : ''}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </ModalSection>
      <ModalSection title="Anything to add">
        <Field label="Additional context" optional hint="Cmd+Enter starts.">
          <Textarea
            rows={3}
            value={ctx}
            onChange={(e) => setCtx(e.target.value)}
            placeholder="Optional. Anything the session should know first."
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) void start()
            }}
          />
        </Field>
        <div className="pfu-btns">
          <Button size="sm" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="primary" onClick={() => void start()} loading={busy} disabledReason={blocked ? 'Pick a chat first' : undefined}>
            {target === 'existing' ? 'Send to that chat' : 'Start a session'}
          </Button>
        </div>
        {err && (
          <p className="pfu-err" role="alert">
            {err}
          </p>
        )}
      </ModalSection>
    </Modal>
  )
}
