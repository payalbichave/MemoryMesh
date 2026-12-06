import { useEffect, useState } from 'react'
import { ArrowRight, ChevronRight, Clock3, FileText, GitBranch, ShieldCheck } from 'lucide-react'
import { post, request } from '../lib/api'
import { StatusBadge } from '../components/ui'
import type { Memory, NotifyFn } from '../types'

export function MemoryDetailsPage({
  memory: initial,
  onOpen,
  notify,
}: {
  memory: Memory
  onOpen: (m: Memory) => void
  notify: NotifyFn
}) {
  const [m, setM] = useState(initial)
  const [history, setHistory] = useState<Memory[]>([])
  const [value, setValue] = useState(initial.value)
  const [note, setNote] = useState('Correction')
  const [editing, setEditing] = useState(false)

  useEffect(() => {
    setValue(initial.value)
    setEditing(false)
    request<any>(`/api/memories/${initial.id}`)
      .then(setM)
      .catch(() => setM(initial))
    request<any>(`/api/memories/${initial.id}/history`)
      .then(r => setHistory(r.items))
      .catch(() => {})
  }, [initial])

  async function correct() {
    try {
      const result = await post<Memory>(`/api/memories/${m.id}/correct`, { value, note })
      notify('Correction recorded with an audit link to the previous memory.')
      setEditing(false)
      onOpen(result)
    } catch (e: any) {
      notify(e.message, 'error')
    }
  }

  return (
    <div className="detail-grid">
      <section className="panel detail-main">
        <div className="detail-label-row">
          <StatusBadge status={m.status} />
          <span className="mono-id">MEMORY #{m.id}</span>
        </div>

        <h2 className="detail-statement">{m.statement}</h2>

        <dl className="detail-structured">
          <div>
            <dt>Entity</dt>
            <dd>{m.entity}</dd>
          </div>
          <div>
            <dt>Attribute</dt>
            <dd>{m.attribute}</dd>
          </div>
          <div>
            <dt>Value</dt>
            <dd>{m.value}</dd>
          </div>
          <div>
            <dt>Context</dt>
            <dd>{m.context}</dd>
          </div>
        </dl>

        <div className="detail-section">
          <h3>
            <Clock3 size={15} />
            Temporal validity
          </h3>
          <div className="validity-line">
            <div>
              <small>Valid from</small>
              <strong className="tabular">
                {m.valid_from ? new Date(m.valid_from).toLocaleString() : 'No effective date'}
              </strong>
            </div>
            <ArrowRight size={16} className="muted-icon" />
            <div>
              <small>Valid until</small>
              <strong className="tabular">
                {m.valid_to ? new Date(m.valid_to).toLocaleString() : 'Open ended'}
              </strong>
            </div>
          </div>

          <dl className="detail-meta-grid">
            <div>
              <dt>Recorded at</dt>
              <dd className="tabular">{new Date(m.recorded_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt>Verification</dt>
              <dd>{m.verification_status || 'unverified'}</dd>
            </div>
            <div>
              <dt>Extraction</dt>
              <dd>{m.extraction_method || 'rule-based'}</dd>
            </div>
          </dl>
        </div>

        <div className="detail-section">
          <div className="detail-section-head">
            <h3>
              <ShieldCheck size={15} />
              Confidence explanation
            </h3>
            <strong className="confidence-number tabular">{Math.round(m.confidence * 100)}%</strong>
          </div>
          <div className="large-confidence-bar">
            <div style={{ width: `${Math.round(m.confidence * 100)}%` }} />
          </div>
          <div className="factor-chips">
            {Object.entries(m.confidence_factors || {})
              .filter(([k]) => k !== 'formula')
              .map(([k, v]) => (
                <span key={k}>
                  {k.replaceAll('_', ' ')}{' '}
                  <strong className="tabular">
                    {typeof v === 'number' ? `${Math.round(v * 100)}%` : String(v)}
                  </strong>
                </span>
              ))}
          </div>
          {m.confidence_factors?.formula && (
            <code className="formula-note">{m.confidence_factors.formula}</code>
          )}
        </div>

        <div className="detail-section">
          <div className="detail-section-head">
            <h3>
              <GitBranch size={15} />
              Version history
            </h3>
            <span className="subtle-count tabular">
              {history.length} version{history.length === 1 ? '' : 's'}
            </span>
          </div>
          <div className="history-list">
            {history.map(h => (
              <button
                type="button"
                key={h.id}
                className={`history-row ${h.id === m.id ? 'current' : ''}`}
                onClick={() => onOpen(h)}
              >
                <span className={`memory-bullet ${h.status}`} />
                <div className="history-row-body">
                  <strong>{h.value}</strong>
                  <small className="tabular">
                    {h.status} · {h.valid_from ? new Date(h.valid_from).toLocaleDateString() : 'date not set'}
                  </small>
                </div>
                <ChevronRight size={15} />
              </button>
            ))}
          </div>
        </div>

        <div className="detail-section correction-box">
          <button type="button" className="button outline" onClick={() => setEditing(v => !v)}>
            {editing ? 'Cancel correction' : 'Correct this memory'}
          </button>
          {editing && (
            <div className="correction-fields">
              <label>
                <span>Corrected value</span>
                <input value={value} onChange={e => setValue(e.target.value)} />
              </label>
              <label>
                <span>Correction note</span>
                <input value={note} onChange={e => setNote(e.target.value)} />
              </label>
              <button type="button" className="button primary" onClick={correct}>
                Save correction
              </button>
            </div>
          )}
        </div>
      </section>

      <aside className="side-stack">
        <section className="panel source-card">
          <div className="panel-head">
            <h3>
              <FileText size={15} />
              Source provenance
            </h3>
          </div>
          {m.source ? (
            <>
              <div className="source-type-pill">{m.source.source_type?.replaceAll('_', ' ')}</div>
              <h4>{m.source.name}</h4>
              <dl className="source-details">
                <div>
                  <dt>Reference</dt>
                  <dd>{m.source.reference || 'None'}</dd>
                </div>
                <div>
                  <dt>Author</dt>
                  <dd>{m.source.author || 'Not specified'}</dd>
                </div>
                <div>
                  <dt>Reliability</dt>
                  <dd className="tabular">{Math.round((m.source.reliability || 0) * 100)}%</dd>
                </div>
                <div>
                  <dt>Location</dt>
                  <dd>{m.document_location || 'Direct statement'}</dd>
                </div>
              </dl>
            </>
          ) : (
            <p className="muted">Source record unavailable.</p>
          )}
        </section>

        <section className="panel evidence-card">
          <h3>Supporting evidence</h3>
          <blockquote>{m.supporting_text || m.statement}</blockquote>
          <small className="tabular">Captured {new Date(m.recorded_at).toLocaleString()}</small>
        </section>
      </aside>
    </div>
  )
}
