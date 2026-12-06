import { useEffect, useState } from 'react'
import { BookOpen, ChevronRight, Clock3, FileText, Filter, ShieldCheck } from 'lucide-react'
import { request } from '../lib/api'
import { EmptyState, StatusBadge } from '../components/ui'
import type { Memory } from '../types'

export function ProvenancePage({ onOpen }: { onOpen: (m: Memory) => void }) {
  const [sources, setSources] = useState<any[]>([])
  const [memories, setMemories] = useState<Memory[]>([])
  const [sourceId, setSourceId] = useState('')

  useEffect(() => {
    request<any>('/api/sources').then(r => setSources(r.items))
    request<any>('/api/memories?page_size=200').then(r => setMemories(r.items))
  }, [])

  const visible = memories.filter(m => !sourceId || String(m.source_id) === sourceId)
  const userInputs = memories.filter(m => m.source?.source_type === 'user_input').length

  return (
    <>
      <section className="metric-strip metric-strip-3" aria-label="Provenance totals">
        <div className="metric-cell static">
          <span className="metric-label">Tracked sources</span>
          <strong className="metric-value tabular">{sources.length}</strong>
        </div>
        <div className="metric-cell static">
          <span className="metric-label">Linked memory records</span>
          <strong className="metric-value tabular">{memories.length}</strong>
        </div>
        <div className="metric-cell static">
          <span className="metric-label">Direct user statements</span>
          <strong className="metric-value tabular">{userInputs}</strong>
        </div>
      </section>

      <div className="toolbar">
        <div className="filter-select">
          <Filter size={14} />
          <select value={sourceId} onChange={e => setSourceId(e.target.value)} aria-label="Filter by source">
            <option value="">All sources</option>
            {sources.map(s => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.memory_count})
              </option>
            ))}
          </select>
        </div>
        <span className="result-count tabular">{visible.length} memories</span>
      </div>

      <div className="provenance-list">
        {visible.length ? (
          visible.map(m => (
            <button
              type="button"
              className="panel provenance-row"
              key={m.id}
              onClick={() => onOpen(m)}
            >
              <div className="provenance-content">
                <div className="provenance-heading">
                  <strong>{m.source?.name || 'Unknown source'}</strong>
                  <span className="source-type-pill">
                    {m.source?.source_type?.replaceAll('_', ' ') || 'unknown'}
                  </span>
                  <StatusBadge status={m.status} />
                </div>
                <p>{m.supporting_text || m.statement}</p>
                <div className="provenance-meta">
                  <span>
                    <BookOpen size={13} /> {m.entity} · {m.attribute}: {m.value}
                  </span>
                  <span className="tabular">
                    <Clock3 size={13} /> {new Date(m.recorded_at).toLocaleString()}
                  </span>
                  <span className="tabular">
                    <ShieldCheck size={13} /> Reliability{' '}
                    {Math.round((m.source?.reliability || 0) * 100)}%
                  </span>
                  {m.document_location && (
                    <span>
                      <FileText size={13} /> {m.document_location}
                    </span>
                  )}
                </div>
              </div>
              <ChevronRight size={16} className="muted-icon" />
            </button>
          ))
        ) : (
          <div className="panel">
            <EmptyState
              icon={FileText}
              title="No provenance records"
              text="Accepted statements will display their source details and supporting quotes here."
            />
          </div>
        )}
      </div>
    </>
  )
}
