import { useCallback, useEffect, useState } from 'react'
import { Archive, BookOpen, ChevronRight, Filter, Search } from 'lucide-react'
import { post, request } from '../lib/api'
import { EmptyState, InfoTooltip, LoadingState, StatusBadge } from '../components/ui'
import type { Memory, NotifyFn } from '../types'

export function MemoriesPage({
  notify,
  onOpen,
  onGoAdd,
}: {
  notify: NotifyFn
  onOpen: (m: Memory) => void
  onGoAdd?: () => void
}) {
  const [data, setData] = useState<Memory[]>([])
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(true)

  const load = useCallback(() => {
    setBusy(true)
    request<any>(
      `/api/memories?page_size=200${status ? `&status=${status}` : ''}${q ? `&q=${encodeURIComponent(q)}` : ''}`
    )
      .then(r => setData(r.items))
      .catch(e => notify(e.message, 'error'))
      .finally(() => setBusy(false))
  }, [status, q, notify])

  useEffect(() => {
    load()
  }, [load])

  async function archive(m: Memory) {
    if (!window.confirm(`Archive memory #${m.id}? It will remain in your audit history.`)) return
    try {
      await post(`/api/memories/${m.id}/archive`, {})
      notify('Memory archived.')
      load()
    } catch (e: any) {
      notify(e.message, 'error')
    }
  }

  return (
    <>
      <div className="toolbar">
        <div className="search-field">
          <Search size={15} />
          <input
            placeholder="Search facts, entities, or values…"
            value={q}
            onChange={e => setQ(e.target.value)}
            aria-label="Search memories"
          />
        </div>

        <div className="filter-select">
          <Filter size={14} />
          <select value={status} onChange={e => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="">All statuses</option>
            {['active', 'historical', 'future', 'disputed', 'rejected', 'corrected', 'archived'].map(s => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>

        <span className="result-count tabular">{data.length} {data.length === 1 ? 'record' : 'records'}</span>
      </div>

      <div className="panel memories-table">
        <div className="table-head">
          <span>Memory / Entity</span>
          <span>Context</span>
          <span>Validity</span>
          <span className="label-with-tip">
            Confidence
            <InfoTooltip text="Weighted score from source reliability, extraction certainty, corroboration, and dispute penalties." />
          </span>
          <span>Status</span>
          <span className="sr-only">Actions</span>
        </div>

        {busy ? (
          <LoadingState label="Loading memory records…" />
        ) : data.length ? (
          data.map(m => (
            <div
              className="memory-row"
              key={m.id}
              onClick={() => onOpen(m)}
              role="button"
              tabIndex={0}
              onKeyDown={e => e.key === 'Enter' && onOpen(m)}
            >
              <div className="memory-primary">
                <span className={`memory-bullet ${m.status}`} aria-hidden="true" />
                <div>
                  <strong>
                    {m.attribute}: {m.value}
                  </strong>
                  <small>
                    {m.entity} · <span className="tabular">#{m.id}</span>
                  </small>
                </div>
              </div>

              <div className="table-context">
                <span className="context-tag">{m.context || 'general'}</span>
              </div>

              <div className="table-date tabular">
                <span>{m.valid_from ? `From ${new Date(m.valid_from).toLocaleDateString()}` : 'Start unknown'}</span>
                <small>{m.valid_to ? `Until ${new Date(m.valid_to).toLocaleDateString()}` : 'No end date'}</small>
              </div>

              <div className="confidence-cell tabular">
                <div className="confidence-bar" aria-hidden="true">
                  <div style={{ width: `${Math.round(m.confidence * 100)}%` }} />
                </div>
                <span>{Math.round(m.confidence * 100)}%</span>
              </div>

              <div>
                <StatusBadge status={m.status} />
              </div>

              <div className="row-actions">
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Archive memory ${m.id}`}
                  title="Archive"
                  onClick={e => {
                    e.stopPropagation()
                    archive(m)
                  }}
                >
                  <Archive size={15} />
                </button>
                <ChevronRight size={15} className="muted-icon" />
              </div>
            </div>
          ))
        ) : (
          <EmptyState
            icon={BookOpen}
            title="No memories found"
            text={status || q ? 'No records match your current filter. Clear filters or add a new statement.' : 'Your memory store is empty. Add your first statement to see how MemoryMesh tracks facts.'}
            action={!status && !q && onGoAdd ? 'Add your first memory' : undefined}
            onClick={!status && !q && onGoAdd ? onGoAdd : undefined}
          />
        )}
      </div>
    </>
  )
}
