// Worktree cleanup (Platform, Host and access, Worktrees; opscenter/DESIGN.md 12.117). The last scan of the repo's git worktrees, grouped by
// what the server decided: merged and safe, has work, idle, keep. Removing is the acting path and follows the writer rules: a dry run
// first (a live read, nothing touched), a typed confirm of the folder names, the server's approval repeated, and the server's read
// back shown as the result. A failure keeps the dialog open with the server's words. The tab exists only when the slot answers
// (pages/operations/sections.ts), the client applies no rule of its own about what is safe.
import { Alert, Button, Card, CardHead, EmptyState, Pill, Select, Skeleton, useConfirm } from '@kit'
import { useState } from 'react'
import { relTime } from '../lib/data'
import { pickWorktreeRepo, postWorktreePlan, postWorktreeRemove, postWorktreeScan, useWorktrees } from '../lib/worktreesData'
import type { WorktreeRow, WorktreeStateKey } from '../lib/worktreesSlot'
import { confirmText, countsFor, keepRepos, lostLine, needsBackup, REMOVABLE_STATES, removeVerdict, repoChoices, splitBatch, STATE_LABEL } from '../lib/worktreesSlot'
import { StatRow } from './StatRow'
import { LoadError } from './StateBlocks'
import './Worktrees.css'

const TONE: Record<WorktreeStateKey, 'success' | 'warning' | 'neutral'> = { remove: 'success', review: 'warning', idle: 'neutral' }

export default function Worktrees() {
  const { data, error, reload, mutate } = useWorktrees()
  const { confirm: ask, dialog } = useConfirm()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ tone: 'success' | 'danger' | 'warning'; title: string; lines: string[] } | null>(null)
  if (!data) return error ? <LoadError title="Worktrees did not load" error={error} /> : <Skeleton variant="lines" count={4} label="Loading worktrees" />
  const repo = data.repo_key
  const repos = repoChoices(data)

  const pick = async (key: string) => {
    setBusy(true)
    setMsg(null)
    try {
      const next = await pickWorktreeRepo(key)
      mutate(() => next)
    } catch (e) {
      setMsg({ tone: 'danger', title: `${key} did not load`, lines: [e instanceof Error ? e.message : String(e)] })
    } finally {
      setBusy(false)
    }
  }

  const scan = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const fresh = await postWorktreeScan(repo)
      mutate((d) => keepRepos(fresh, d))
    } catch (e) {
      setMsg({ tone: 'danger', title: 'The scan failed', lines: [e instanceof Error ? e.message : String(e)] })
    } finally {
      setBusy(false)
    }
  }

  // Dry run first. Nothing is touched until the typed confirm succeeds and the server's read back says so.
  const remove = async (rows: WorktreeRow[]) => {
    const batch = splitBatch(rows)
    if (!batch.ok) {
      setMsg({ tone: 'warning', title: 'Not sent', lines: [batch.why] })
      return
    }
    const paths = rows.map((r) => r.path)
    setBusy(true)
    setMsg(null)
    try {
      const plan = await postWorktreePlan(repo, paths)
      const blocked = plan.rows.filter((r) => !r.removable)
      if (blocked.length > 0) {
        setMsg({ tone: 'warning', title: 'Kept by the server', lines: blocked.map((r) => `${r.name}: ${(r.reasons || []).join(', ') || 'not removable'}`) })
        return
      }
      const work = plan.rows.some((r) => needsBackup(r.state || ''))
      const done = await ask({
        title: `Remove ${plan.rows.length === 1 ? plan.rows[0]?.name : `${plan.rows.length} worktrees`}?`,
        body: (
          <ul className="wt-plan">
            {plan.rows.map((r) => (
              <li key={r.path}>
                <strong>{r.name}</strong>: {lostLine({ state: r.state || 'remove', dirty_files: r.dirty_files ?? 0, ahead: r.ahead ?? 0 })}
              </li>
            ))}
          </ul>
        ),
        confirmLabel: 'Remove',
        danger: true,
        requireText: plan.confirm_with,
        requireTextLabel: `Type ${plan.confirm_with} to confirm`,
        action: async () => {
          const r = await postWorktreeRemove(repo, paths, plan.approval, plan.confirm_with, work, countsFor(plan.rows))
          const verdict = removeVerdict(r.results)
          if (r.state) mutate((d) => keepRepos(r.state, d))
          if (!verdict.ok) throw new Error(verdict.lines.join(' / '))
          setMsg({ tone: 'success', title: 'Removed and read back', lines: verdict.lines })
        },
      })
      if (!done) setTimeout(reload, 300)
    } catch (e) {
      setMsg({ tone: 'danger', title: 'Nothing was removed', lines: [e instanceof Error ? e.message : String(e)] })
    } finally {
      setBusy(false)
    }
  }

  const groups = REMOVABLE_STATES.map((k) => ({ key: k, rows: data[k] as WorktreeRow[] }))
  const safe = data.remove.length
  return (
    <div className="wt-stack">
      {dialog}
      <p className="wt-lede">
        The git worktrees of this repo, sorted by what the last scan found. Removing one shows a dry run first, then asks for the folder names
        typed back, and the result below is what the server read back from git and the disk.
      </p>
      <StatRow
        label="Worktree summary"
        stats={[
          { key: 'safe', label: 'Merged', value: safe, sub: `${data.remove_mb} MB` },
          { key: 'review', label: 'Has work', value: data.review.length, sub: `${data.review_mb} MB` },
          { key: 'idle', label: 'Idle', value: data.idle.length, sub: `${data.idle_mb} MB` },
          { key: 'keep', label: 'Kept', value: data.keep.length, sub: `${data.keep_mb} MB` },
        ]}
      />
      {msg && (
        <Alert tone={msg.tone} title={msg.title}>
          {msg.lines.join(' / ')}
        </Alert>
      )}
      <Card>
        <CardHead
          title="Last scan"
          subtitle={data.checked_utc ? `Scanned ${relTime(data.checked_utc)}, ${data.total} worktrees, ${data.total_mb} MB.` : 'Not scanned yet.'}
          controls={
            <>
              {repos.length > 0 && (
                <Select
                  aria-label="Repository"
                  value={repo ?? ''}
                  onChange={(e) => void pick(e.target.value)}
                  disabled={busy}
                  options={repos.map((r) => ({ value: r, label: r }))}
                />
              )}
              <Button variant="secondary" size="sm" onClick={() => void scan()} disabled={busy}>
                Scan now
              </Button>
              {safe > 1 && (
                <Button variant="secondary" size="sm" onClick={() => void remove(data.remove)} disabled={busy}>
                  Remove {safe} merged
                </Button>
              )}
            </>
          }
        />
      </Card>
      {data.total === 0 && <EmptyState compact pose="idle" title={data.checked_utc ? 'No worktrees besides the main one.' : 'Scan to see the worktrees.'} />}
      {groups
        .filter((g) => g.rows.length > 0)
        .map((g) => (
          <Card key={g.key}>
            <CardHead title={STATE_LABEL[g.key]} subtitle={`${g.rows.length} worktree${g.rows.length === 1 ? '' : 's'}`} />
            <ul className="wt-list">
              {g.rows.map((r) => (
                <li key={r.path} className="wt-row">
                  <span className="wt-main">
                    <span className="wt-name">{r.name}</span>
                    <span className="wt-meta">
                      {r.branch}
                      {r.pr ? `, pull request ${r.pr.number} ${r.pr.state.toLowerCase()}` : ', no pull request'}, {r.size_mb} MB
                      {r.last_commit ? `, last commit ${relTime(r.last_commit)}` : ''}
                    </span>
                    <span className="wt-meta">{(r.reasons || []).join(', ')}</span>
                  </span>
                  <span className="wt-actions">
                    <Pill tone={TONE[g.key]}>{g.key === 'remove' ? 'merged' : g.key === 'review' ? 'has work' : 'idle'}</Pill>
                    <Button variant="secondary" size="sm" onClick={() => void remove([r])} disabled={busy} aria-label={`Remove ${confirmText([r.path])}`}>
                      Remove
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ))}
    </div>
  )
}
