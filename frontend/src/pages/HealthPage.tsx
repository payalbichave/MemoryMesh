import { useEffect, useState } from 'react'
import { Check, ChevronRight, RefreshCw } from 'lucide-react'
import { API_URL, request } from '../lib/api'

export function HealthPage() {
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')

  const load = () =>
    request<any>('/api/health')
      .then(r => {
        setData(r)
        setError('')
      })
      .catch(e => setError(e.message))

  useEffect(() => {
    load()
  }, [])

  const checks = data
    ? [
        {
          name: 'MemoryMesh API',
          status: data.status === 'ok' ? 'healthy' : 'degraded',
          detail: `Version ${data.version}`,
        },
        {
          name: 'Relational storage',
          status: data.database,
          detail: 'Memories, conflicts, sources, and dependencies',
        },
        {
          name: 'Graph persistence',
          status: data.graph === 'relational_database' ? 'healthy' : 'degraded',
          detail: 'Nodes and relation edges queried from primary database',
        },
        {
          name: 'Google OAuth 2.0',
          status: data.google_oauth_configured ? 'healthy' : 'optional',
          detail: data.google_oauth_configured
            ? 'GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET configured'
            : 'Requires GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env',
        },
        {
          name: 'Scanned PDF OCR',
          status: data.ocr_available ? 'healthy' : 'optional',
          detail: data.ocr_available
            ? 'Tesseract runtime available for scanned PDFs'
            : 'Tesseract unavailable; selectable-text PDFs still work',
        },
        {
          name: 'OpenAI refinement',
          status: data.llm_available ? 'healthy' : 'optional',
          detail: data.llm_available
            ? 'API credentials configured'
            : 'Not configured; deterministic rule engine is active',
        },
      ]
    : []

  const overallState = error ? 'error' : data?.status === 'ok' ? 'healthy' : 'degraded'

  return (
    <>
      <div className={`panel health-banner ${overallState}`}>
        <div>
          <strong>
            {error
              ? 'Health check unavailable'
              : data?.status === 'ok'
                ? 'All core subsystems operational'
                : 'System needs attention'}
          </strong>
          <small className="tabular">
            {error || `Last checked ${data?.time ? new Date(data.time).toLocaleString() : '…'}`}
          </small>
        </div>
        <button type="button" className="button outline" onClick={load}>
          <RefreshCw size={14} />
          <span>Refresh status</span>
        </button>
      </div>

      <div className="panel health-list">
        {checks.map(c => (
          <div className="health-row" key={c.name}>
            <span className={`health-icon ${c.status}`}>
              <Check size={15} />
            </span>
            <div className="health-row-body">
              <strong>{c.name}</strong>
              <small>{c.detail}</small>
            </div>
            <span
              className={`status-tag ${
                c.status === 'healthy' || c.status === 'connected'
                  ? 'good'
                  : c.status === 'optional'
                    ? 'neutral'
                    : 'warn'
              }`}
            >
              {c.status}
            </span>
          </div>
        ))}
      </div>

      <section className="panel health-info">
        <h3>Runtime details</h3>
        <dl className="health-meta-rows">
          <div>
            <dt>Processing mode</dt>
            <dd>{data?.processing_mode || 'Unknown'}</dd>
          </div>
          <div>
            <dt>Graph storage</dt>
            <dd>{data?.graph === 'relational_database' ? 'Primary SQL database' : data?.graph || 'Unknown'}</dd>
          </div>
          <div>
            <dt>API documentation</dt>
            <dd>
              <a
                href={`${API_URL}/docs`}
                target="_blank"
                rel="noreferrer"
              >
                Open Swagger docs <ChevronRight size={13} />
              </a>
            </dd>
          </div>
        </dl>
      </section>
    </>
  )
}
