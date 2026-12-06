import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, ArrowUp, Check, GitMerge, History, LoaderCircle, RotateCcw, ShieldCheck } from 'lucide-react'
import { post } from '../lib/api'
import { DECISION_LABELS, StatusBadge } from '../components/ui'
import type { NotifyFn, Page } from '../types'

type Citation = {
  id: number
  entity: string
  attribute: string
  value: string
  context: string
  status: string
  confidence: number
  source: string | null
  valid_from?: string | null
  valid_to?: string | null
}

type Outcome = {
  statement: string
  decision: string
  reason: string
  memory: Citation
  conflict_id: number | null
  existing: Citation | null
  replaced: Citation | null
  resolved?: string
}

type Turn =
  | { id: number; role: 'user'; content: string }
  | {
      id: number
      role: 'assistant'
      mode: 'answer' | 'learned' | 'error'
      content: string
      citations?: Citation[]
      baseline?: { reply: string; memory_id: number; differs: boolean } | null
      outcomes?: Outcome[]
      llmUsed?: boolean
    }

const STORAGE_KEY = 'memorymesh_chat_v1'

const PROMPTS: { label: string; text: string }[] = [
  { label: 'Ask about a conflict', text: 'What database does the production database use?' },
  { label: 'Ask about history', text: 'What Python version did the staging server use previously?' },
  { label: 'Teach a fact', text: 'The billing API uses Redis.' },
  { label: 'Contradict it', text: 'The billing API uses MySQL.' },
  { label: 'Record a dated change', text: 'The staging server upgraded to Python 3.13 on December 6, 2026.' },
]

function loadTurns(): Turn[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Turn[]) : []
  } catch {
    return []
  }
}

function factText(c: Citation) {
  if (c.attribute === 'statement') return c.value
  const scope = c.context && c.context !== 'general' ? ` (${c.context})` : ''
  return `${c.entity} · ${c.attribute}${scope}: ${c.value}`
}

export function ChatPage({
  notify,
  onRefresh,
  onNavigate,
}: {
  notify: NotifyFn
  onRefresh: () => void
  onNavigate: (page: Page) => void
}) {
  const [turns, setTurns] = useState<Turn[]>(loadTurns)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [resolving, setResolving] = useState<number | null>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(turns.slice(-40)))
    } catch {
      /* storage can be unavailable; the conversation still works in memory */
    }
    endRef.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }, [turns])

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  async function send(text = draft) {
    const message = text.trim()
    if (message.length < 2 || busy) return
    const history = turns
      .filter(t => t.role === 'user' || (t.role === 'assistant' && t.mode !== 'error'))
      .slice(-8)
      .map(t => ({ role: t.role, content: t.content }))
    setTurns(t => [...t, { id: Date.now(), role: 'user', content: message }])
    setDraft('')
    setBusy(true)
    try {
      const r = await post<any>('/api/chat', { message, history })
      setTurns(t => [
        ...t,
        {
          id: Date.now() + 1,
          role: 'assistant',
          mode: r.mode,
          content: r.reply,
          citations: r.citations,
          baseline: r.baseline,
          outcomes: r.outcomes,
          llmUsed: r.llm_used,
        },
      ])
      if (r.mode === 'learned') onRefresh()
    } catch (e: any) {
      setTurns(t => [...t, { id: Date.now() + 1, role: 'assistant', mode: 'error', content: e.message || 'Something went wrong.' }])
    } finally {
      setBusy(false)
      inputRef.current?.focus()
    }
  }

  async function resolve(turnId: number, outcome: Outcome, action: 'accept_new' | 'keep_existing') {
    if (!outcome.conflict_id) return
    setResolving(outcome.conflict_id)
    try {
      await post(`/api/conflicts/${outcome.conflict_id}/resolve`, { action, note: 'Resolved from Memory chat' })
      const label = action === 'accept_new' ? `Using ${outcome.memory.value}` : `Kept ${outcome.existing?.value}`
      setTurns(ts =>
        ts.map(t =>
          t.id === turnId && t.role === 'assistant'
            ? { ...t, outcomes: t.outcomes?.map(o => (o.conflict_id === outcome.conflict_id ? { ...o, resolved: label } : o)) }
            : t,
        ),
      )
      notify('Conflict resolved and recorded.')
      onRefresh()
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setResolving(null)
    }
  }

  return (
    <div className="mc">
      <section className="mc-thread panel" aria-label="Conversation">
        <div className="mc-scroll">
          {turns.length === 0 ? (
            <div className="mc-empty">
              <h2>Talk to your memory</h2>
              <p>
                Ask a question and get an answer from verified facts, with sources. Tell it something new and it checks
                that against what it already knows before saving. If the two disagree, it asks you instead of guessing.
              </p>
              <div className="mc-prompts">
                {PROMPTS.map(p => (
                  <button type="button" key={p.text} onClick={() => send(p.text)}>
                    <span className="mc-prompt-label">{p.label}</span>
                    <span>{p.text}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <ol className="mc-turns">
              {turns.map(t =>
                t.role === 'user' ? (
                  <li key={t.id} className="mc-turn mc-user">
                    <p>{t.content}</p>
                  </li>
                ) : (
                  <li key={t.id} className={`mc-turn mc-assistant ${t.mode === 'error' ? 'is-error' : ''}`}>
                    <p className="mc-reply">{t.content}</p>

                    {t.mode === 'answer' && t.citations && t.citations.length > 0 && (
                      <div className="mc-citations">
                        <span className="mc-caption">Based on</span>
                        <ul>
                          {t.citations.slice(0, 4).map(c => (
                            <li key={c.id}>
                              <StatusBadge status={c.status} />
                              <span className="mc-cite-text">{factText(c)}</span>
                              <span className="mc-cite-meta">
                                #{c.id}
                                {c.source ? ` · ${c.source}` : ''}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {t.mode === 'answer' && t.baseline?.differs && (
                      <div className="mc-compare">
                        <span className="mc-compare-label">
                          <AlertTriangle size={14} aria-hidden="true" /> A plain memory would have answered
                        </span>
                        <p>“{t.baseline.reply}”</p>
                        <small>It picks the most recent matching note and ignores dates, environments and open conflicts.</small>
                      </div>
                    )}

                    {t.mode === 'learned' &&
                      t.outcomes?.map(o => (
                        <div className={`mc-outcome decision-${o.decision.toLowerCase()}`} key={o.memory.id}>
                          <div className="mc-outcome-head">
                            <span className="mc-decision">
                              {o.decision === 'PENDING' ? (
                                <GitMerge size={14} />
                              ) : o.decision === 'REPLACE' || o.decision === 'HISTORY' ? (
                                <History size={14} />
                              ) : (
                                <ShieldCheck size={14} />
                              )}
                              {DECISION_LABELS[o.decision] || o.decision}
                            </span>
                            <span className="mc-cite-meta">Memory #{o.memory.id}</span>
                          </div>
                          {o.conflict_id && o.existing && (
                            <div className="mc-choice">
                              {o.resolved ? (
                                <span className="mc-resolved">
                                  <Check size={14} /> {o.resolved}
                                </span>
                              ) : (
                                <>
                                  <button
                                    type="button"
                                    className="button primary"
                                    disabled={resolving === o.conflict_id}
                                    onClick={() => resolve(t.id, o, 'accept_new')}
                                  >
                                    Use {o.memory.value}
                                  </button>
                                  <button
                                    type="button"
                                    className="button outline"
                                    disabled={resolving === o.conflict_id}
                                    onClick={() => resolve(t.id, o, 'keep_existing')}
                                  >
                                    Keep {o.existing.value}
                                  </button>
                                  <button type="button" className="text-button" onClick={() => onNavigate('resolution')}>
                                    Compare sources
                                  </button>
                                </>
                              )}
                            </div>
                          )}
                        </div>
                      ))}

                    {t.mode !== 'error' && (
                      <span className="mc-engine">{t.llmUsed ? 'Written by AI from verified records' : 'Verified rule-based answer'}</span>
                    )}
                  </li>
                ),
              )}
              {busy && (
                <li className="mc-turn mc-assistant mc-thinking" role="status">
                  <LoaderCircle size={15} className="spin" /> Checking memory…
                </li>
              )}
            </ol>
          )}
          <div ref={endRef} />
        </div>

        <form
          className="mc-composer"
          onSubmit={e => {
            e.preventDefault()
            send()
          }}
        >
          <label htmlFor="mc-input" className="sr-only">
            Message
          </label>
          <textarea
            id="mc-input"
            ref={inputRef}
            value={draft}
            rows={1}
            maxLength={2000}
            placeholder="Ask a question, or tell MemoryMesh something new…"
            onChange={e => setDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
          />
          <button type="submit" className="mc-send" disabled={busy || draft.trim().length < 2} aria-label="Send message">
            {busy ? <LoaderCircle size={16} className="spin" /> : <ArrowUp size={16} />}
          </button>
        </form>
      </section>

      <aside className="mc-side" aria-label="How Memory chat works">
        <div className="panel mc-side-card">
          <h3>How it decides</h3>
          <dl>
            <div>
              <dt>Questions</dt>
              <dd>Answered only from stored facts that are valid now, in the right environment. Open conflicts are said out loud.</dd>
            </div>
            <div>
              <dt>Statements</dt>
              <dd>Checked like any new memory: duplicates are skipped, dated changes keep history, contradictions wait for you.</dd>
            </div>
          </dl>
        </div>
        {turns.length > 0 && (
          <div className="panel mc-side-card">
            <h3>Try next</h3>
            <div className="mc-side-prompts">
              {PROMPTS.map(p => (
                <button type="button" key={p.text} onClick={() => send(p.text)} disabled={busy}>
                  {p.text}
                </button>
              ))}
            </div>
            <button type="button" className="text-button mc-clear" onClick={() => setTurns([])}>
              <RotateCcw size={13} /> Clear conversation
            </button>
          </div>
        )}
      </aside>
    </div>
  )
}
