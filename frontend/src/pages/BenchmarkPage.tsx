import { Fragment, useEffect, useState } from 'react'
import { Check, ChevronDown, ChevronRight, X } from 'lucide-react'
import { request } from '../lib/api'
import { LoadingState } from '../components/ui'

type Strategy = { id: string; label: string; correct: number; accuracy: number }
type Result = {
  scenario: string
  category: string
  question: string
  expected: string
  answers: Record<string, string>
  correct: Record<string, boolean>
}
type Benchmark = {
  question_count: number
  scenario_count: number
  strategies: Strategy[]
  categories: ({ category: string; questions: number } & Record<string, number | string>)[]
  scenarios: { id: string; title: string; category: string; summary: string; statements: string[] }[]
  results: Result[]
  method: string
}

const STRATEGY_HELP: Record<string, string> = {
  memorymesh: 'Checks dates, environments and open conflicts before answering.',
  latest_note: 'Answers from the most recently stored note that matches the question.',
  top_match: 'Answers from the single note with the most words in common with the question.',
}

export function BenchmarkPage() {
  const [data, setData] = useState<Benchmark | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<number | null>(null)

  useEffect(() => {
    request<Benchmark>('/api/benchmark')
      .then(setData)
      .catch((e: any) => setError(e.message))
  }, [])

  if (error) return <div className="panel bm-error">{error}</div>
  if (!data) return <LoadingState label="Running the benchmark…" />

  const ids = data.strategies.map(s => s.id)
  const best = data.strategies.find(s => s.id === 'memorymesh')
  const naive = Math.max(...data.strategies.filter(s => s.id !== 'memorymesh').map(s => s.accuracy))

  return (
    <div className="bm">
      <section className="panel bm-hero" aria-labelledby="bm-title">
        <div className="bm-hero-copy">
          <h2 id="bm-title">How often each memory gives the right answer</h2>
          <p>
            {data.question_count} questions across {data.scenario_count} situations where memory usually goes wrong:
            dated changes, history recorded out of order, different environments, and contradictions nobody resolved.
          </p>
          {best && (
            <p className="bm-takeaway">
              MemoryMesh answered {best.correct} of {data.question_count} correctly, {Math.round((best.accuracy - naive) * 100)} points
              more than the best naive approach.
            </p>
          )}
        </div>
        <ul className="bm-bars">
          {data.strategies.map(s => (
            <li key={s.id} className={s.id === 'memorymesh' ? 'is-primary' : ''}>
              <div className="bm-bar-label">
                <strong>{s.label}</strong>
                <span>{STRATEGY_HELP[s.id]}</span>
              </div>
              <div className="bm-bar-track" aria-hidden="true">
                <div className="bm-bar-fill" style={{ width: `${Math.round(s.accuracy * 100)}%` }} />
              </div>
              <span className="bm-bar-value tabular">{Math.round(s.accuracy * 100)}%</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="bm-section" aria-labelledby="bm-cat-title">
        <h2 id="bm-cat-title">By situation</h2>
        <div className="panel bm-table-wrap">
          <table className="bm-table">
            <thead>
              <tr>
                <th scope="col">Situation</th>
                <th scope="col" className="num">Questions</th>
                {data.strategies.map(s => (
                  <th scope="col" className="num" key={s.id}>
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.categories.map(c => (
                <tr key={c.category}>
                  <th scope="row">{c.category}</th>
                  <td className="num tabular">{c.questions}</td>
                  {ids.map(id => (
                    <td className="num tabular" key={id}>
                      {c[id]} / {c.questions}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bm-section" aria-labelledby="bm-q-title">
        <h2 id="bm-q-title">Every question</h2>
        <p className="bm-sub">Select a row to see what each approach answered.</p>
        <div className="panel bm-table-wrap">
          <table className="bm-table bm-questions">
            <thead>
              <tr>
                <th scope="col">Question</th>
                <th scope="col">Correct answer</th>
                {data.strategies.map(s => (
                  <th scope="col" className="num" key={s.id}>
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.results.map((r, i) => (
                <Fragment key={i}>
                  <tr className="bm-row">
                    <th scope="row">
                      <button type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>
                        {open === i ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        <span>
                          {r.question}
                          <small>{r.scenario}</small>
                        </span>
                      </button>
                    </th>
                    <td>{r.expected}</td>
                    {ids.map(id => (
                      <td className="num" key={id}>
                        {r.correct[id] ? (
                          <Check size={16} className="bm-ok" aria-label="Correct" />
                        ) : (
                          <X size={16} className="bm-bad" aria-label="Wrong" />
                        )}
                      </td>
                    ))}
                  </tr>
                  {open === i && (
                    <tr className="bm-detail">
                      <td colSpan={2 + ids.length}>
                        <dl>
                          {data.strategies.map(s => (
                            <div key={s.id}>
                              <dt>{s.label}</dt>
                              <dd>{r.answers[s.id]}</dd>
                            </div>
                          ))}
                        </dl>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bm-section bm-method" aria-labelledby="bm-method-title">
        <h2 id="bm-method-title">How this is measured</h2>
        <p>
          Each situation starts from an empty, separate database, so your own memories are never read or changed. Statements are
          added in the order shown, then each question is asked. An answer counts as correct only if it contains the expected value
          and none of the outdated or wrong ones. For contradictions, the correct answer is to say the information is disputed and
          name both values.
        </p>
        <p>
          The results are the same on every run: only the built-in rules are used and no external AI service is called. The
          questions focus on dates, environments and conflicts. Sentences phrased very differently from these patterns are stored
          as plain notes unless an OpenAI key is configured.
        </p>
      </section>
    </div>
  )
}
