// What a chat waits on me for, with buttons that answer it in place. A command can only be approved once or denied. A password, secret or code
// prompt is only linked, it is never answered here. When the list could not be read in full this says so: a quiet list is never shown as an
// empty one. The panel is hidden when the feature is off (a 404 from the server).
import { Button, Checkbox, Input, Select, Textarea, useToast } from '@kit'
import { useState } from 'react'
import type { WaitingAnswer, WaitingCard, WaitingItem, WaitingRecord } from '../lib/chatApprovals'
import { answerOk, KIND_TEXT, landed, linkOnly, panelView, readProblems, recordShown, titleOf } from '../lib/chatApprovals'
import { postWaitingAnswer, useWaiting } from '../lib/chatApprovalsData'
import { spanWords, stamp } from '../lib/time'
import { ErrorLine, LinkButton, ReviewItem, Tag } from '../pages/reviews/parts'
import { Section } from './ds/Section'
import './ChatApprovals.css'

type Note = { ok: boolean; text: string } | null

function useAnswer(item: WaitingItem, reload: () => void) {
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<Note>(null)
  const { toast } = useToast()
  const send = async (body: Omit<WaitingAnswer, 'id' | 'digest'>) => {
    setBusy(true)
    setNote(null)
    try {
      const r = await postWaitingAnswer({ id: item.id, digest: item.digest, ...body })
      const ok = answerOk(r)
      setNote({ ok, text: r.detail || r.status })
      // The row leaves the list once it is answered, so the result also goes to a toast.
      toast(ok ? 'success' : 'error', r.status === 'applied' ? 'Answered' : ok ? 'Handed to the chat' : `Not applied: ${r.status}`, {
        description: r.detail,
      })
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy(false)
      setTimeout(reload, 1200)
    }
  }
  return { busy, note, send }
}

function OpenChat({ item }: { item: WaitingItem }) {
  if (!item.chat.link) return null
  return (
    <LinkButton href={item.chat.link} external={false}>
      Open the chat
    </LinkButton>
  )
}

function CommandBody({ item, reload }: { item: WaitingItem; reload: () => void }) {
  const { busy, note, send } = useAnswer(item, reload)
  return (
    <>
      <pre className="ca-cmd" aria-label="Command waiting for approval">
        {item.command}
      </pre>
      {item.description && <p className="ca-why">{item.description}</p>}
      <div className="ca-actions">
        <Button size="sm" loading={busy} disabled={!item.answerable} onClick={() => send({ choice: 'once' })}>
          Approve once
        </Button>
        <Button size="sm" variant="danger" loading={busy} onClick={() => send({ choice: 'deny' })}>
          Deny
        </Button>
        <OpenChat item={item} />
      </div>
      {!item.answerable && <p className="ca-why">{item.reason}</p>}
      {note && <ErrorLine ok={note.ok}>{note.text}</ErrorLine>}
    </>
  )
}

function QuestionBody({ item, reload }: { item: WaitingItem; reload: () => void }) {
  const { busy, note, send } = useAnswer(item, reload)
  const [text, setText] = useState<Record<string, string>>({})
  const qs = item.questions ?? []
  const ready = qs.length > 0 && qs.every((q) => (text[q.qid] ?? '').trim() !== '')
  return (
    <>
      {qs.map((q) => (
        <div className="ca-q" key={q.qid}>
          <p className="ca-qtext">{q.question}</p>
          {item.answerable &&
            (q.choices.length > 0 ? (
              <>
                <Select
                  aria-label={q.question}
                  value={q.choices.includes(text[q.qid] ?? '') ? text[q.qid] : ''}
                  onChange={(e) => setText({ ...text, [q.qid]: e.target.value })}
                >
                  <option value="">Choose</option>
                  {q.choices.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </Select>
                <Textarea
                  aria-label={`${q.question} (my own answer)`}
                  placeholder="Or type a different answer"
                  rows={2}
                  value={q.choices.includes(text[q.qid] ?? '') ? '' : (text[q.qid] ?? '')}
                  onChange={(e) => setText({ ...text, [q.qid]: e.target.value })}
                />
              </>
            ) : (
              <Textarea aria-label={q.question} rows={2} value={text[q.qid] ?? ''} onChange={(e) => setText({ ...text, [q.qid]: e.target.value })} />
            ))}
        </div>
      ))}
      <div className="ca-actions">
        {item.answerable && (
          <Button size="sm" loading={busy} disabled={!ready} onClick={() => send({ answers: text })}>
            Send answer
          </Button>
        )}
        <OpenChat item={item} />
      </div>
      {!item.answerable && <p className="ca-why">{item.reason}</p>}
      {note && <ErrorLine ok={note.ok}>{note.text}</ErrorLine>}
    </>
  )
}

// Only drawn when the consumer has an app that shows cards and supplied them. With no such app no item has this kind.
function CardBody({ item, card, reload }: { item: WaitingItem; card: WaitingCard; reload: () => void }) {
  const { busy, note, send } = useAnswer(item, reload)
  const [picks, setPicks] = useState<number[]>([])
  const [ticked, setTicked] = useState<number[]>((card.items ?? []).flatMap((it, n) => (it.done ? [n] : [])))
  const [values, setValues] = useState<Record<string, string | boolean>>(
    Object.fromEntries((card.fields ?? []).map((f, n) => [String(n), f.kind === 'toggle' ? f.value === 'true' : f.value])),
  )
  const flip = (list: number[], n: number) => (list.includes(n) ? list.filter((i) => i !== n) : [...list, n])
  const missing = card.type === 'form' && (card.fields ?? []).some((f, n) => f.required && !String(values[String(n)] ?? '').trim() && f.kind !== 'toggle')
  const locked = !item.answerable
  return (
    <>
      {card.subtitle && <p className="ca-why">{card.subtitle}</p>}
      {card.type === 'review' && (
        <>
          <dl className="ca-fields">
            {(card.fields ?? []).map((f) => (
              <div key={`${f.label}-${f.value}`}>
                <dt>{f.label}</dt>
                <dd>{f.value}</dd>
              </div>
            ))}
          </dl>
          <div className="ca-actions">
            <Button size="sm" loading={busy} disabled={locked} onClick={() => send({ choice: 'approve' })}>
              {card.action || 'Approve'}
            </Button>
            <Button size="sm" variant="danger" loading={busy} disabled={locked} onClick={() => send({ choice: 'decline' })}>
              Decline
            </Button>
          </div>
        </>
      )}
      {card.type === 'choice' && (
        <>
          <ul className="ca-opts">
            {(card.options ?? []).map((o, n) => (
              <li key={o.title}>
                <Checkbox
                  checked={picks.includes(n)}
                  onCheckedChange={() => setPicks(card.multiple ? flip(picks, n) : picks.includes(n) ? [] : [n])}
                  label={o.detail ? `${o.title}: ${o.detail}` : o.title}
                />
              </li>
            ))}
          </ul>
          <div className="ca-actions">
            <Button size="sm" loading={busy} disabled={locked || picks.length === 0} onClick={() => send({ picks })}>
              Send answer
            </Button>
          </div>
        </>
      )}
      {card.type === 'checklist' && (
        <>
          <ul className="ca-opts">
            {(card.items ?? []).map((it, n) => (
              <li key={`${it.section}-${it.text}`}>
                <Checkbox checked={ticked.includes(n)} onCheckedChange={() => setTicked(flip(ticked, n))} label={it.section ? `${it.text} (${it.section})` : it.text} />
              </li>
            ))}
          </ul>
          <div className="ca-actions">
            <Button size="sm" loading={busy} disabled={locked} onClick={() => send({ ticked })}>
              Send answer
            </Button>
          </div>
        </>
      )}
      {card.type === 'form' && (
        <>
          {(card.fields ?? []).map((f, n) => {
            const key = String(n)
            const set = (v: string | boolean) => setValues({ ...values, [key]: v })
            const label = f.label || `Field ${n + 1}`
            return (
              <div className="ca-q" key={`${key}-${f.label}`}>
                {f.kind === 'toggle' ? (
                  <Checkbox checked={values[key] === true} onCheckedChange={(v) => set(Boolean(v))} label={label} />
                ) : (
                  <>
                    <p className="ca-qtext">
                      {label}
                      {f.required ? ' (required)' : ''}
                    </p>
                    {f.kind === 'choice' ? (
                      <Select aria-label={label} value={String(values[key] ?? '')} onChange={(e) => set(e.target.value)}>
                        <option value="">Choose</option>
                        {(f.options ?? []).map((o) => (
                          <option key={o} value={o}>
                            {o}
                          </option>
                        ))}
                      </Select>
                    ) : f.kind === 'long' ? (
                      <Textarea aria-label={label} rows={3} value={String(values[key] ?? '')} onChange={(e) => set(e.target.value)} />
                    ) : (
                      <Input aria-label={label} type={f.kind === 'number' ? 'number' : 'text'} value={String(values[key] ?? '')} onChange={(e) => set(e.target.value)} />
                    )}
                  </>
                )}
              </div>
            )
          })}
          <div className="ca-actions">
            <Button size="sm" loading={busy} disabled={locked || missing} onClick={() => send({ values })}>
              Send answer
            </Button>
          </div>
        </>
      )}
      <div className="ca-actions">
        <OpenChat item={item} />
      </div>
      {locked && <p className="ca-why">{item.reason}</p>}
      {note && <ErrorLine ok={note.ok}>{note.text}</ErrorLine>}
    </>
  )
}

function LinkOnlyBody({ item }: { item: WaitingItem }) {
  return (
    <>
      <p className="ca-why">{item.reason || 'This is answered in the chat.'}</p>
      <div className="ca-actions">
        <OpenChat item={item} />
      </div>
    </>
  )
}

function Waiting({ item, reload }: { item: WaitingItem; reload: () => void }) {
  return (
    <ReviewItem
      state="needs_you"
      top={
        <>
          <Tag tone="alert">{KIND_TEXT[item.kind]}</Tag>
          <Tag tone="neutral">waiting {spanWords(item.age_s)}</Tag>
          {item.chat.title && <Tag tone="info">{item.chat.title}</Tag>}
        </>
      }
      title={titleOf(item)}
    >
      {item.kind === 'command' && <CommandBody item={item} reload={reload} />}
      {item.kind === 'question' && <QuestionBody item={item} reload={reload} />}
      {item.kind === 'card' && item.card && <CardBody item={item} card={item.card} reload={reload} />}
      {linkOnly(item.kind) && <LinkOnlyBody item={item} />}
    </ReviewItem>
  )
}

/** What was answered from here in the last day. A history, not evidence: an answer given in a chat is not in it. */
function Answered({ rows, problem }: { rows: WaitingRecord[]; problem?: string }) {
  if (rows.length === 0 && !problem) return null
  return (
    <details className="ca-recent">
      <summary>Answered here in the last 24 hours ({rows.length})</summary>
      {problem && <ErrorLine>{problem}.</ErrorLine>}
      <ul className="ca-opts">
        {rows.map((r) => (
          <li key={`${r.at_utc}-${r.id}-${r.status}`}>
            <Tag tone={landed(r.status) ? 'neutral' : 'alert'}>{landed(r.status) ? r.choice : `not applied: ${r.status}`}</Tag>{' '}
            <span className="ca-what">{r.what || r.id}</span>
            <p className="ca-why">
              {stamp(r.at_utc)} from {r.via}
              {r.chat ? `, ${r.chat}` : ''}
            </p>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function ChatApprovals() {
  const { data, error, reload } = useWaiting()
  if (!data) {
    if (!error) return null
    return (
      <Section className="ca-panel" title="Waiting on me in chats" tone="danger">
        <ErrorLine>The waiting list could not be read ({error}). Check the chats directly.</ErrorLine>
      </Section>
    )
  }
  if (!data.configured) return null
  const view = panelView(data)
  const answered = <Answered rows={data.recent ?? []} problem={data.record_problem} />
  if (view === 'hidden') return recordShown(data) ? <div className="ca-panel">{answered}</div> : null
  return (
    <Section className="ca-panel" title="Waiting on me in chats" count={data.items.length} countTone={data.items.length ? 'warning' : 'neutral'}>
      {view === 'silent' && <ErrorLine>No agent process is reporting what it waits on, so commands and questions in chats cannot be listed here.</ErrorLine>}
      {view === 'partial' && <ErrorLine>This list cannot be read in full: {readProblems(data).join('. ')}. Answer in the chat until it reads again.</ErrorLine>}
      {data.items.map((it) => (
        <Waiting key={it.id} item={it} reload={reload} />
      ))}
      {answered}
    </Section>
  )
}
