// What a chat waits on me for: command approvals, questions and, when the consumer has an app that shows cards, those cards. The server adds
// its routes only when a consumer turns the feature on, so a 404 from GET api/chat-approvals means it is off and the panel is hidden. This file
// holds the types and the decisions, free of React and the data layer, so tests/chatApprovals.test.mjs can load it as it is.

export interface WaitingChat {
  id: string
  title: string
  link: string
}

export interface WaitingCard {
  type: 'review' | 'choice' | 'checklist' | 'form'
  title: string
  subtitle: string
  action?: string
  verb?: string
  multiple?: boolean
  fields?: { label: string; value: string; kind?: string; options?: string[]; required?: boolean }[]
  options?: { title: string; detail: string }[]
  items?: { text: string; section: string; done: boolean }[]
}

export type WaitingKind = 'command' | 'question' | 'card' | 'secret' | 'prompt'

export interface WaitingItem {
  id: string
  kind: WaitingKind
  source: string
  digest: string
  answerable: boolean
  reason: string
  created_utc: string
  age_s: number
  chat: WaitingChat
  process?: { pid: number; kind: string }
  command?: string
  description?: string
  choices?: string[]
  questions?: { qid: string; question: string; choices: string[]; multi_select: boolean }[]
  card?: WaitingCard
}

export interface Waiting {
  generated_utc: string
  items: WaitingItem[]
  reporting: { pid: number; kind: string; updated_utc: string }[]
  complete: boolean
  unreadable: Record<string, string>
  problems: string[]
  recent?: WaitingRecord[]
  record_problem?: string
}

/** One line of the record of answers. A history for me: answers given in a chat are not in it. */
export interface WaitingRecord {
  at_utc: string
  id: string
  kind: string
  what: string
  choice: string
  chat: string
  status: string
  via: string
}

export interface WaitingAnswer {
  id: string
  digest: string
  choice?: 'once' | 'deny' | 'approve' | 'decline'
  answers?: Record<string, string>
  picks?: number[]
  ticked?: number[]
  values?: Record<string, string | boolean>
}

export type WaitingResult = { status: 'applied' | 'handed_off' | 'gone' | 'changed' | 'refused' | 'failed'; detail: string }

export type WaitingState = { configured: false } | ({ configured: true } & Waiting)

export const KIND_TEXT: Record<WaitingKind, string> = {
  command: 'command approval',
  question: 'question',
  card: 'app card',
  secret: 'password or secret',
  prompt: 'prompt',
}

/** The kinds that are only linked. A password, secret or code is typed in the chat, never here. */
export function linkOnly(kind: WaitingKind): boolean {
  return kind === 'secret' || kind === 'prompt'
}

export function titleOf(item: WaitingItem): string {
  if (item.kind === 'command') return 'Approve a command'
  if (item.kind === 'question') return 'A chat has a question'
  if (item.kind === 'card') return item.card?.title || 'An app card'
  return 'A chat needs a password, secret or code'
}

/** Only applied and handed_off are a success. */
export function landed(status: string): boolean {
  return status === 'applied' || status === 'handed_off'
}

export function answerOk(r: WaitingResult): boolean {
  return landed(r.status)
}

/** True when the record of answers has something to show: rows from the last day, or a problem reading it. */
export function recordShown(d: Waiting): boolean {
  return (d.recent?.length ?? 0) > 0 || Boolean(d.record_problem)
}

/** Why the list cannot be called complete, as sentences. Empty only when the server says it read everything. */
export function readProblems(d: Waiting): string[] {
  return [...(d.problems ?? []), ...Object.entries(d.unreadable ?? {}).map(([k, v]) => `${k}: ${v}`)]
}

/** What the panel shows. A quiet list is never shown as an empty one: nothing is hidden unless every source was read and none is waiting. */
export function panelView(d: Waiting | null | undefined): 'hidden' | 'silent' | 'partial' | 'list' {
  if (!d) return 'hidden'
  if (d.items.length === 0 && d.complete) return 'hidden'
  if (d.reporting.length === 0) return 'silent'
  return readProblems(d).length > 0 ? 'partial' : 'list'
}
