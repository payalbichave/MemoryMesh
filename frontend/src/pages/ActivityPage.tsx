import { useEffect, useState } from 'react'
import { Activity as ActivityIcon, GitMerge, Zap } from 'lucide-react'
import { request } from '../lib/api'
import { EmptyState, readableActivity, readableEventType } from '../components/ui'

export function ActivityPage() {
  const [items, setItems] = useState<any[]>([])
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)

  useEffect(() => {
    request<any>(`/api/activity?page=${page}&page_size=30`).then(r => {
      setItems(r.items)
      setTotal(r.total)
    })
  }, [page])

  const totalPages = Math.max(1, Math.ceil(total / 30))

  return (
    <>
      <div className="activity-summary">
        <span className="tabular-chip">{total} recorded {total === 1 ? 'event' : 'events'}</span>
        <span className="muted">All memory evaluations and conflict resolutions are appended to the audit log.</span>
      </div>

      <div className="panel activity-history">
        {items.length ? (
          items.map(a => (
            <div className="activity-event" key={a.id}>
              <span className={`event-badge ${a.event_type?.includes('conflict') ? 'amber' : 'teal'}`}>
                {a.event_type?.includes('conflict') ? <GitMerge size={14} /> : <Zap size={14} />}
              </span>
              <div className="activity-event-body">
                <strong>{readableActivity(a.message)}</strong>
                <small className="tabular">
                  {readableEventType(a.event_type)} · Event #{a.id}
                </small>
              </div>
              <time className="tabular">{new Date(a.created_at).toLocaleString()}</time>
            </div>
          ))
        ) : (
          <EmptyState
            icon={ActivityIcon}
            title="No activity recorded yet"
            text="Memory operations and resolutions will appear in this audit trail."
          />
        )}

        {total > 30 && (
          <div className="pagination">
            <button
              type="button"
              className="button outline"
              disabled={page === 1}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </button>
            <span className="tabular">
              Page {page} of {totalPages}
            </span>
            <button
              type="button"
              className="button outline"
              disabled={page >= totalPages}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </div>
        )}
      </div>
    </>
  )
}
