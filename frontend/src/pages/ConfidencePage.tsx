import { useEffect, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from 'recharts'
import { request } from '../lib/api'
import { EmptyState } from '../components/ui'

export function ConfidencePage() {
  const [data, setData] = useState<any[]>([])
  const [avg, setAvg] = useState(0)

  useEffect(() => {
    request<any>('/api/analytics/confidence').then(r => {
      setData(r.items)
      setAvg(r.average)
    })
  }, [])

  return (
    <>
      <div className="confidence-summary">
        <section className="panel score-card">
          <div>
            <span className="section-kicker">Workspace average</span>
            <div className="score-big tabular">{Math.round(avg * 100)}%</div>
            <p>
              Weighted from source reliability, extraction certainty, corroboration, verification,
              and open contradiction penalties.
            </p>
          </div>
        </section>

        <section className="panel confidence-method">
          <h3>Scoring formula</h3>
          <p>Recency alone never increases confidence.</p>
          <code className="formula-block">
            0.20 + 0.35 × source + 0.35 × extraction + 0.10 × corroboration + verification − contradiction
          </code>
          <small>Individual factor values are stored alongside each memory record.</small>
        </section>
      </div>

      <section className="panel confidence-chart-panel">
        <div className="panel-head">
          <div>
            <h2>Confidence distribution</h2>
            <p>Per-record score across stored memories</p>
          </div>
          <span className="result-count tabular">{data.length} {data.length === 1 ? 'record' : 'records'}</span>
        </div>

        {data.length ? (
          <div className="confidence-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.slice(0, 40)} margin={{ top: 12, right: 16, bottom: 26, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis
                  dataKey="memory_id"
                  tick={{ fontSize: 12, fill: '#334155' }}
                  label={{ value: 'Memory ID', position: 'insideBottom', offset: -16, fontSize: 12, fill: '#0f172a' }}
                />
                <YAxis
                  domain={[0, 1]}
                  tickFormatter={x => `${Math.round(x * 100)}%`}
                  width={48}
                  tick={{ fontSize: 12, fill: '#334155' }}
                />
                <ChartTooltip
                  formatter={(v: any) => [`${Math.round(Number(v) * 100)}%`, 'Confidence']}
                  labelFormatter={x => `Memory #${x}`}
                  contentStyle={{
                    borderRadius: 6,
                    border: '1px solid #cbd5e1',
                    boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
                    fontSize: 13,
                  }}
                />
                <Bar dataKey="confidence" fill="#0f766e" radius={[3, 3, 0, 0]} maxBarSize={32} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState
            icon={ShieldCheck}
            title="No confidence data yet"
            text="Each stored memory receives an explainable confidence score."
          />
        )}
      </section>

      <section className="panel factor-list">
        <div className="panel-head">
          <div>
            <h2>Score factors</h2>
            <p>Breakdown for every memory record</p>
          </div>
        </div>
        <div className="factor-table">
          {data.map(d => (
            <div className="factor-row" key={d.memory_id}>
              <div className="factor-entity">
                <strong>{d.entity}</strong>
                <small className="tabular">
                  {d.value} · #{d.memory_id}
                </small>
              </div>
              <div className="factor-meter">
                <div style={{ width: `${d.confidence * 100}%` }} />
              </div>
              <strong className="factor-pct tabular">{Math.round(d.confidence * 100)}%</strong>
              <small className="factor-formula">{d.factors?.formula || 'Weighted evidence score'}</small>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}
