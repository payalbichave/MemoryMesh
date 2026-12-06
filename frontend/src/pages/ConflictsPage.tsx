import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Archive, Check, FileText, GitMerge, LoaderCircle, X } from 'lucide-react'
import { post, request } from '../lib/api'
import { EmptyState, InfoTooltip, StatusBadge } from '../components/ui'
import type { Memory, NotifyFn } from '../types'

const ACTION_LABELS: Record<string, string> = {
  accept_new: 'Accept new information',
  keep_existing: 'Keep existing information',
  keep_both: 'Keep both claims',
  modify_existing: 'Edit value and accept',
  reject_new: 'Keep existing information',
}

const ACTION_HELP: Record<string, string> = {
  accept_new: 'The new value becomes the current fact. The existing one is kept as history.',
  keep_existing: 'The existing fact stays current. The new information is marked rejected and kept in the audit log.',
  keep_both: 'Both values stay active. Use this only when both can be true at the same time.',
  modify_existing: 'Enter the correct value. It becomes the current fact, and the existing one is kept as history.',
  reject_new: 'The existing fact stays current. The new information is marked rejected and kept in the audit log.',
}

// What the engine suggests, phrased for a reviewer rather than as an action name.
const RECOMMENDATION_LABELS: Record<string, string> = {
  accept_new: 'Accept new (its source is more reliable)',
  keep_existing: 'Keep existing (its source is more reliable)',
  keep_both: 'No clear winner; compare the sources',
}

const CONFLICT_TYPE_LABELS: Record<string, string> = {
  SOURCE_CONFLICT: 'Sources disagree',
  VALUE_CONTRADICTION: 'Values disagree',
  UNCERTAIN: 'Possible contradiction',
  EXACT_DUPLICATE: 'Duplicate',
}

export function ConflictsPage({
  mode,
  notify,
  onRefresh,
  onOpen,
}: {
  mode: 'detection' | 'resolution'
  notify: NotifyFn
  onRefresh: () => void
  onOpen: (m: Memory) => void
}) {
  const [items, setItems] = useState<any[]>([])
  const [filter, setFilter] = useState(mode === 'resolution' ? 'pending' : '')
  const [target, setTarget] = useState<any>(null)
  const [action, setAction] = useState('accept_new')
  const [note, setNote] = useState('')
  const [modifiedValue, setModifiedValue] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setFilter(mode === 'resolution' ? 'pending' : '')
  }, [mode])

  const load = useCallback(
    () =>
      request<any>(`/api/conflicts${filter ? `?status=${filter}` : ''}`)
        .then(r => setItems(r.items))
        .catch((e: any) => notify(e.message, 'error')),
    [filter, notify]
  )

  useEffect(() => {
    load()
  }, [load])

  async function resolve() {
    if (!target) return
    setBusy(true)
    try {
      await post(`/api/conflicts/${target.id}/resolve`, {
        action,
        note,
        ...(action === 'modify_existing' ? { modified_value: modifiedValue } : {}),
      })
      notify('Conflict resolved and recorded in the audit history.')
      setTarget(null)
      setNote('')
      await load()
      onRefresh()
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="toolbar conflict-toolbar">
        <div className="segmented" role="tablist" aria-label="Conflict status filter">
          {[
            { value: '', label: 'All conflicts' },
            { value: 'pending', label: 'Pending review' },
            { value: 'resolved', label: 'Resolved' },
          ].map(opt => (
            <button
              type="button"
              key={opt.value || 'all'}
              role="tab"
              aria-selected={filter === opt.value}
              className={filter === opt.value ? 'active' : ''}
              onClick={() => setFilter(opt.value)}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <span className="result-count tabular">
          {items.length} conflict{items.length === 1 ? '' : 's'}
        </span>
      </div>

      <div className="conflict-list">
        {items.length ? (
          items.map(c => (
            <section
              className={`panel conflict-card ${c.status === 'pending' ? 'is-pending' : ''}`}
              key={c.id}
            >
              <div className="conflict-head">
                <div className="conflict-head-left">
                  <span className={`conflict-type ${c.status}`}>
                    {CONFLICT_TYPE_LABELS[c.conflict_type] || c.conflict_type?.replaceAll('_', ' ')}
                  </span>
                  <span className="mono-id">CONFLICT #{c.id}</span>
                </div>
                <StatusBadge status={c.status} />
              </div>

              <div className="conflict-comparison">
                {c.existing_memory && (
                  <ClaimCard title="EXISTING CLAIM" memory={c.existing_memory} onOpen={onOpen} />
                )}
                {c.existing_memory && (
                  <div className="versus" aria-hidden="true">
                    vs
                  </div>
                )}
                <ClaimCard title="INCOMING INFORMATION" memory={c.incoming_memory} onOpen={onOpen} />
              </div>

              <div className="conflict-reason">
                <strong className="label-with-tip">
                  Decision rationale
                  <InfoTooltip text="MemoryMesh never overwrites undated disagreements silently. Compare both claims and choose how to resolve them." />
                </strong>
                <p>{c.reason}</p>
                {c.human_approval_required && (
                  <small>
                    <AlertTriangle size={13} /> Human review required
                  </small>
                )}
              </div>

              <dl className="conflict-meta">
                <div>
                  <dt>Recommendation</dt>
                  <dd>{RECOMMENDATION_LABELS[c.recommended_decision] || ACTION_LABELS[c.recommended_decision] || c.recommended_decision}</dd>
                </div>
                <div>
                  <dt>Confidence gap</dt>
                  <dd className="tabular">{Math.round((c.confidence || 0) * 100)}%</dd>
                </div>
                <div>
                  <dt>Created</dt>
                  <dd className="tabular">{new Date(c.created_at).toLocaleString()}</dd>
                </div>
                {c.resolution && (
                  <div>
                    <dt>Resolution</dt>
                    <dd>{c.resolution_note || c.resolution}</dd>
                  </div>
                )}
              </dl>

              {c.status === 'pending' && (
                <div className="conflict-actions">
                  <button
                    type="button"
                    className="button primary"
                    onClick={() => {
                      setTarget(c)
                      setAction('accept_new')
                      setModifiedValue(c.incoming_memory?.value || '')
                    }}
                  >
                    <Check size={14} /> Accept new
                  </button>
                  <button
                    type="button"
                    className="button outline"
                    onClick={() => {
                      setTarget(c)
                      setAction('keep_existing')
                    }}
                  >
                    <Archive size={14} /> Keep existing
                  </button>
                  <button
                    type="button"
                    className="button outline"
                    onClick={() => {
                      setTarget(c)
                      setAction('keep_both')
                    }}
                  >
                    <GitMerge size={14} /> Keep both
                  </button>
                  <button
                    type="button"
                    className="button subtle"
                    onClick={() => {
                      setTarget(c)
                      setAction('modify_existing')
                      setModifiedValue(c.incoming_memory?.value || '')
                    }}
                  >
                    Edit value and accept
                  </button>
                </div>
              )}
            </section>
          ))
        ) : (
          <div className="panel">
            <EmptyState
              icon={mode === 'detection' ? AlertTriangle : GitMerge}
              title="No conflicts to show"
              text={
                filter === 'pending'
                  ? 'Undated disagreements between records will appear here for review.'
                  : 'No conflicts match the selected filter.'
              }
            />
          </div>
        )}
      </div>

      {target && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={e => e.target === e.currentTarget && setTarget(null)}
        >
          <div
            className="confirm-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="resolve-title"
          >
            <button
              type="button"
              className="modal-close"
              onClick={() => setTarget(null)}
              aria-label="Close"
            >
              <X size={17} />
            </button>
            <span className="mono-id">CONFLICT #{target.id}</span>
            <h2 id="resolve-title">{ACTION_LABELS[action]}?</h2>
            <p>
              {ACTION_HELP[action]} The decision is recorded in the activity log.
            </p>

            {action === 'modify_existing' && (
              <label className="modal-field">
                <span>Correct value</span>
                <input
                  value={modifiedValue}
                  onChange={e => setModifiedValue(e.target.value)}
                />
              </label>
            )}

            <label className="modal-field">
              <span>
                Resolution note <small>(optional)</small>
              </span>
              <textarea
                value={note}
                onChange={e => setNote(e.target.value)}
                placeholder="Add context for this decision…"
                rows={2}
              />
            </label>

            <div className="modal-actions">
              <button type="button" className="button outline" onClick={() => setTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="button primary"
                disabled={busy || (action === 'modify_existing' && !modifiedValue.trim())}
                onClick={resolve}
              >
                {busy ? <LoaderCircle className="spin" size={14} /> : <Check size={14} />}
                <span>Confirm resolution</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

function ClaimCard({
  title,
  memory,
  onOpen,
}: {
  title: string
  memory: Memory
  onOpen: (m: Memory) => void
}) {
  return (
    <button type="button" className="claim-card" onClick={() => onOpen(memory)}>
      <span className="claim-eyebrow">{title}</span>
      <strong>{memory.value}</strong>
      <small>
        {memory.entity} · {memory.context}
      </small>
      <div className="claim-status-row">
        <StatusBadge status={memory.status} />
        <span className="tabular">{Math.round(memory.confidence * 100)}% confidence</span>
      </div>
      <div className="claim-source">
        <FileText size={13} />
        <span>{memory.source?.name || 'Unknown source'}</span>
      </div>
    </button>
  )
}
