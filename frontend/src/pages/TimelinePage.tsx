import { useCallback, useEffect, useState } from 'react'
import { Clock3, Search } from 'lucide-react'
import { request } from '../lib/api'
import { EmptyState, StatusBadge } from '../components/ui'
import type { Memory } from '../types'

export function TimelinePage({ onOpen }: { onOpen: (m: Memory) => void }) {
  const [rows, setRows] = useState<Memory[]>([])
  const [entity, setEntity] = useState('')
  const [status, setStatus] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  const load = useCallback(() => {
    const params = new URLSearchParams()
    if (entity) params.set('entity', entity)
    if (status) params.set('status', status)
    if (from) params.set('from_date', new Date(from).toISOString())
    if (to) params.set('to_date', new Date(to).toISOString())
    request<any>(`/api/timeline?${params}`)
      .then(r => setRows(r.items))
      .catch(() => {})
  }, [entity, status, from, to])

  useEffect(() => {
    load()
  }, [load])

  const byEntity = rows.reduce<Record<string, Memory[]>>((acc, m) => {
    ;(acc[m.entity] ||= []).push(m)
    return acc
  }, {})

  return (
    <>
      <div className="toolbar timeline-filters">
        <div className="search-field">
          <Search size={15} />
          <input
            placeholder="Filter by entity…"
            value={entity}
            onChange={e => setEntity(e.target.value)}
            aria-label="Filter timeline by entity"
          />
        </div>
        <label className="date-filter">
          <span>From</span>
          <input type="date" value={from} onChange={e => setFrom(e.target.value)} />
        </label>
        <label className="date-filter">
          <span>To</span>
          <input type="date" value={to} onChange={e => setTo(e.target.value)} />
        </label>
        <div className="filter-select">
          <select value={status} onChange={e => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="">All statuses</option>
            {['active', 'historical', 'future', 'disputed'].map(s => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
      </div>

      {Object.keys(byEntity).length ? (
        Object.entries(byEntity).map(([name, records]) => (
          <section className="panel timeline-entity" key={name}>
            <div className="timeline-entity-head">
              <span className="entity-avatar" aria-hidden="true">
                {name.replace(/^the\s+/i, '').slice(0, 1).toUpperCase()}
              </span>
              <div>
                <h3>{name}</h3>
                <span className="tabular">{records.length} recorded {records.length === 1 ? 'fact' : 'facts'}</span>
              </div>
            </div>

            <div className="timeline-track">
              {records.map(m => (
                <button
                  type="button"
                  key={m.id}
                  className="timeline-item"
                  onClick={() => onOpen(m)}
                >
                  <span className={`timeline-dot ${m.status}`} aria-hidden="true" />
                  <div className="timeline-date tabular">
                    {m.valid_from ? new Date(m.valid_from).toLocaleDateString() : 'Date not set'}
                    {m.valid_to ? ` — ${new Date(m.valid_to).toLocaleDateString()}` : ' — ongoing'}
                  </div>
                  <div className="timeline-value">
                    <strong>
                      {m.attribute}: {m.value}
                    </strong>
                    <span className="tabular">
                      {m.context} · {Math.round(m.confidence * 100)}% confidence
                    </span>
                  </div>
                  <StatusBadge status={m.status} />
                </button>
              ))}
            </div>
          </section>
        ))
      ) : (
        <div className="panel">
          <EmptyState
            icon={Clock3}
            title="No timeline records"
            text="Add facts with an effective date or clear your current filters."
          />
        </div>
      )}
    </>
  )
}
