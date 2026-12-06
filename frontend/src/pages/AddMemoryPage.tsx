import { useState } from 'react'
import type { FormEvent } from 'react'
import { AlertTriangle, ChevronDown, FileText, LoaderCircle, Plus, Sparkles } from 'lucide-react'
import { post, request } from '../lib/api'
import { DECISION_LABELS, InfoTooltip } from '../components/ui'
import type { NotifyFn } from '../types'

export function AddMemoryPage({
  notify,
  onComplete,
}: {
  notify: NotifyFn
  onComplete: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [fileBusy, setFileBusy] = useState(false)
  const [selectedFileName, setSelectedFileName] = useState('')
  const [uploadWarnings, setUploadWarnings] = useState<string[]>([])
  const [customContext, setCustomContext] = useState(false)
  const [reliability, setReliability] = useState(0.75)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    setBusy(true)
    const f = new FormData(form)
    let metadata: any = {}
    try {
      metadata = JSON.parse(String(f.get('metadata') || '{}'))
    } catch {
      notify('Additional metadata must be valid JSON.', 'error')
      setBusy(false)
      return
    }
    const body: any = {
      statement: f.get('statement'),
      context: (f.get('context') === '__custom' ? f.get('context_custom') : f.get('context')) || null,
      source_type: f.get('source_type'),
      source_name: f.get('source_name') || null,
      source_reference: f.get('source_reference') || null,
      source_author: f.get('source_author') || null,
      source_reliability: Number(f.get('source_reliability') || 0.75),
      metadata,
    }
    const date = f.get('effective_date')
    if (date) body.effective_date = new Date(String(date)).toISOString()

    try {
      const result = await post<any>('/api/memories', body)
      notify(`${DECISION_LABELS[result.decision] || result.decision}: ${result.reason}`)
      form.reset()
      setCustomContext(false)
      setReliability(0.75)
      onComplete()
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const data = new FormData(form)
    const file = data.get('file')
    if (!(file instanceof File) || !file.name || file.size === 0) {
      notify?.('Choose a TXT, PDF, or DOCX file first.', 'error')
      return
    }
    setFileBusy(true)
    setUploadWarnings([])
    try {
      const result = await request<any>('/api/upload', { method: 'POST', body: data })
      const ocr = result.ocr_pages?.length
        ? ` OCR read ${result.ocr_pages.length} scanned page${result.ocr_pages.length === 1 ? '' : 's'}.`
        : ''
      notify(`Processed ${result.statements_processed} statements from ${result.filename}.${ocr}`)
      setUploadWarnings(result.warnings || [])
      form.reset()
      setSelectedFileName('')
      onComplete()
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setFileBusy(false)
    }
  }

  return (
    <div className="form-layout">
      <section className="panel form-panel">
        <div className="panel-head">
          <div>
            <h2>Statement intake</h2>
            <p>New statements are checked for duplicates, temporal updates, and contradictions before saving.</p>
          </div>
        </div>

        <form className="memory-form" onSubmit={submit}>
          <label>
            <span>What would you like MemoryMesh to remember?</span>
            <textarea
              name="statement"
              required
              minLength={4}
              maxLength={10000}
              placeholder="For example: Server A migrated to Python 3.12 on December 1, 2026"
              rows={4}
            />
            <small>Include an explicit entity, context, or effective date when applicable.</small>
          </label>

          <div className="form-two">
            <label>
              <span className="label-with-tip">
                Context
                <InfoTooltip text="Scope facts by environment or domain (e.g. Production vs Testing) so different contexts coexist without conflict." />
              </span>
              <select name="context" onChange={e => setCustomContext(e.target.value === '__custom')}>
                <option value="general">General</option>
                <option value="production">Production</option>
                <option value="staging">Staging</option>
                <option value="testing">Testing</option>
                <option value="development">Development</option>
                <option value="personal">Personal</option>
                <option value="work">Work</option>
                <option value="__custom">Custom context…</option>
              </select>
              {customContext && (
                <input name="context_custom" required maxLength={255} placeholder="e.g. EU production cluster" />
              )}
            </label>

            <label>
              <span className="label-with-tip">
                Effective from
                <InfoTooltip text="When the fact became true in the real world. Providing a date lets MemoryMesh close the previous fact as Historical." />
              </span>
              <input name="effective_date" type="date" />
              <small>Leave blank if no effective date is established.</small>
            </label>
          </div>

          <div className="form-section-rule">Source provenance</div>

          <div className="form-two">
            <label>
              <span>Source type</span>
              <select name="source_type">
                <option value="user_input">Direct user input</option>
                <option value="uploaded_document">Uploaded document</option>
                <option value="external_reference">External reference</option>
                <option value="api">API / integration</option>
                <option value="inference">AI inference</option>
              </select>
            </label>
            <label>
              <span>Source name</span>
              <input name="source_name" placeholder="e.g. Platform migration notes" />
            </label>
          </div>

          <div className="form-two">
            <label>
              <span>Source URL or reference</span>
              <input name="source_reference" placeholder="https://… or ticket ID" />
            </label>
            <label>
              <span>Author (optional)</span>
              <input name="source_author" placeholder="Name or team" />
            </label>
          </div>

          <label className="range-label">
            <span className="range-header">
              <span className="label-with-tip">
                Source reliability
                <InfoTooltip text="How trustworthy this source is (0–100%). Directly weights the memory's confidence score and conflict recommendation." />
              </span>
              <output className="range-value tabular">{Math.round(reliability * 100)}%</output>
            </span>
            <input
              name="source_reliability"
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={reliability}
              onChange={e => setReliability(Number(e.target.value))}
            />
            <div className="range-ends">
              <span>0% · Unverified</span>
              <span>100% · Authoritative</span>
            </div>
          </label>

          <details className="metadata-details">
            <summary>
              <span>Additional JSON metadata</span>
              <ChevronDown size={15} />
            </summary>
            <label>
              <span>Metadata object</span>
              <textarea name="metadata" rows={2} defaultValue="{}" className="mono-input" />
            </label>
          </details>

          <div className="form-submit-row">
            <span className="form-policy-note">Undated disagreements open a pending conflict for review.</span>
            <button type="submit" className="button primary" disabled={busy}>
              {busy ? <LoaderCircle className="spin" size={15} /> : <Sparkles size={15} />}
              <span>{busy ? 'Evaluating…' : 'Evaluate & save memory'}</span>
            </button>
          </div>
        </form>
      </section>

      <aside className="side-stack">
        <section className="panel upload-panel">
          <div className="panel-head">
            <div>
              <h3>Import document</h3>
              <p>Extract statements from TXT, PDF, or DOCX (up to 10 MB)</p>
            </div>
          </div>

          <form onSubmit={upload} className="upload-form">
            <label className="file-drop">
              <input
                name="file"
                type="file"
                accept=".txt,.pdf,.docx"
                required
                onChange={e => setSelectedFileName(e.target.files?.[0]?.name || '')}
              />
              <span className="file-drop-title">
                <Plus size={15} />
                {selectedFileName ? selectedFileName : 'Select a document'}
              </span>
              <small>Retains page/line references. Uses Tesseract OCR on scanned PDFs if installed.</small>
            </label>

            <button type="submit" className="button outline full-width" disabled={fileBusy || !selectedFileName}>
              {fileBusy ? <LoaderCircle className="spin" size={15} /> : <FileText size={15} />}
              <span>{fileBusy ? 'Processing…' : 'Process document'}</span>
            </button>
          </form>

          {uploadWarnings.length > 0 && (
            <div className="upload-warning" role="alert">
              <AlertTriangle size={15} />
              <span>{uploadWarnings.join(' ')}</span>
            </div>
          )}
        </section>

        <section className="panel rules-summary">
          <h3>Evaluation rules</h3>
          <ul>
            <li>
              <strong>Dated update</strong> — Closes the prior record's validity window at the effective date.
            </li>
            <li>
              <strong>Context scoped</strong> — Facts in different environments (e.g. production vs testing) coexist.
            </li>
            <li>
              <strong>Exact duplicate</strong> — Rejected from active duplication while retaining audit history.
            </li>
            <li>
              <strong>Undated conflict</strong> — Marked disputed and queued for manual resolution.
            </li>
          </ul>
        </section>
      </aside>
    </div>
  )
}
