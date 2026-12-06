import { Activity as ActivityIcon, Check, ChevronRight, Compass, GitMerge, X, Zap } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from 'recharts'
import { EmptyState, SectionHeader, readableActivity, readableEventType } from '../components/ui'
import type { OnboardingState, Page, Stats, User } from '../types'

export function OverviewPage({
  user,
  stats,
  onboarding,
  onUpdateOnboarding,
  onStartTour,
  onNavigatePage,
  goAdd,
}: {
  user: User
  stats: Stats | null
  onboarding: OnboardingState
  onUpdateOnboarding: (patch: Partial<OnboardingState>) => void
  onStartTour: () => void
  onNavigatePage: (page: Page) => void
  goAdd: () => void
}) {
  const activitySeries = stats?.activity_by_day || []
  const totalEvents7d = activitySeries.reduce((n, day) => n + day.count, 0)
  const avgPct = Math.round((stats?.average_confidence || 0) * 100)
  const total = Math.max(1, stats?.total_memories || 0)

  const totalConflicts = (stats?.pending_conflicts ?? 0) + (stats?.resolved_conflicts ?? 0)
  const checklistItems = [
    {
      id: 'first_memory',
      done: (stats?.total_memories ?? 0) > 0,
      title: 'Add your first memory',
      detail: 'Store a statement or upload a document to see how MemoryMesh extracts entities and provenance.',
      actionLabel: 'Add memory',
      onAction: () => onNavigatePage('add'),
    },
    {
      id: 'view_memories',
      done: Boolean(onboarding.viewedMemories),
      title: 'View saved memories',
      detail: 'Inspect structured facts, contexts, confidence scores, and validity windows.',
      actionLabel: 'All memories',
      onAction: () => onNavigatePage('memories'),
    },
    {
      id: 'detect_conflict',
      done: totalConflicts > 0,
      title: 'Detect a conflict',
      detail: 'Submit an undated statement that disagrees with an active fact to see conflict detection in action.',
      actionLabel: totalConflicts > 0 ? 'View conflicts' : 'Try in Add memory',
      onAction: () => onNavigatePage(totalConflicts > 0 ? 'resolution' : 'add'),
    },
    {
      id: 'resolve_conflict',
      done: (stats?.resolved_conflicts ?? 0) > 0,
      title: 'Resolve a conflict',
      detail: 'Review competing claims side-by-side and choose which record should remain active.',
      actionLabel: 'Conflicts',
      onAction: () => onNavigatePage('resolution'),
    },
    {
      id: 'try_search',
      done: Boolean(onboarding.triedSearch),
      title: 'Ask Memory chat a question',
      detail: 'Ask about the current value, the history ("previously"), or one environment. Answers come with their sources.',
      actionLabel: 'Memory chat',
      onAction: () => onNavigatePage('chat'),
    },
  ]

  const completedCount = checklistItems.filter(i => i.done).length
  const showWelcome =
    !user.is_demo && (stats?.total_memories ?? 0) === 0 && !onboarding.welcomeDismissed && !onboarding.tourCompleted
  const showChecklist = !onboarding.checklistDismissed

  const metrics = [
    {
      label: 'Total memories',
      value: stats?.total_memories ?? 0,
      note: 'Stored in workspace',
      action: () => onNavigatePage('memories'),
    },
    {
      label: 'Active records',
      value: stats?.active_memories ?? 0,
      note: 'Currently valid',
      action: () => onNavigatePage('memories'),
    },
    {
      label: 'Pending conflicts',
      value: stats?.pending_conflicts ?? 0,
      note: stats?.pending_conflicts ? 'Requires review' : 'Queue clear',
      highlight: Boolean(stats?.pending_conflicts),
      action: () => onNavigatePage('resolution'),
    },
    {
      label: 'Historical versions',
      value: stats?.historical_memories ?? 0,
      note: 'Closed validity bounds',
      action: () => onNavigatePage('timeline'),
    },
  ]

  const breakdownRows = [
    { label: 'Active', count: stats?.active_memories ?? 0, tone: 'active' },
    { label: 'Historical', count: stats?.historical_memories ?? 0, tone: 'historical' },
    { label: 'Pending review', count: stats?.pending_conflicts ?? 0, tone: 'pending' },
    { label: 'Rejected', count: stats?.rejected_memories ?? 0, tone: 'rejected' },
  ]

  return (
    <div className="overview-stack">
      {showWelcome && (
        <section className="panel welcome-banner" aria-label="Welcome to MemoryMesh">
          <div className="welcome-copy">
            <h2>Welcome to MemoryMesh, {user.display_name || 'there'}</h2>
            <p>
              Your workspace is ready. MemoryMesh tracks how facts change over time, keeps source provenance,
              and flags contradictions instead of silently overwriting truth. Take a 1-minute tour or start
              with the checklist below.
            </p>
          </div>
          <div className="welcome-actions">
            <button type="button" className="button primary" onClick={onStartTour}>
              <Compass size={15} />
              <span>Start interactive tour</span>
            </button>
            <button
              type="button"
              className="button outline"
              onClick={() => onUpdateOnboarding({ welcomeDismissed: true })}
            >
              Dismiss
            </button>
          </div>
        </section>
      )}

      {showChecklist && (
        <section className="panel checklist-card" aria-label="Getting Started checklist">
          <div className="checklist-head">
            <div>
              <h2>Getting Started</h2>
              <p>Follow these 5 steps to experience conflict-aware memory end-to-end.</p>
            </div>
            <div className="checklist-head-right">
              <span className="tabular-chip">
                {completedCount} of {checklistItems.length} completed
              </span>
              <button
                type="button"
                className="icon-btn"
                title="Hide checklist"
                aria-label="Hide Getting Started checklist"
                onClick={() => onUpdateOnboarding({ checklistDismissed: true })}
              >
                <X size={15} />
              </button>
            </div>
          </div>

          <div className="checklist-progress-track" aria-hidden="true">
            <div
              className="checklist-progress-fill"
              style={{ width: `${Math.round((completedCount / checklistItems.length) * 100)}%` }}
            />
          </div>

          <div className="checklist-rows">
            {checklistItems.map(item => (
              <div className={`checklist-row ${item.done ? 'is-done' : ''}`} key={item.id}>
                <span className={`checklist-check ${item.done ? 'done' : ''}`} aria-hidden="true">
                  {item.done ? <Check size={13} /> : null}
                </span>
                <div className="checklist-text">
                  <strong>{item.title}</strong>
                  <small>{item.detail}</small>
                </div>
                <button type="button" className="button outline checklist-btn" onClick={item.onAction}>
                  <span>{item.actionLabel}</span>
                  <ChevronRight size={14} />
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="metric-strip" aria-label="Workspace summary">
        {metrics.map(item => (
          <button
            type="button"
            className={`metric-cell ${item.highlight ? 'has-alert' : ''}`}
            key={item.label}
            onClick={item.action}
          >
            <span className="metric-label">{item.label}</span>
            <strong className="metric-value tabular">{item.value.toLocaleString()}</strong>
            <span className="metric-note">{item.note}</span>
          </button>
        ))}
      </section>

      <div className="overview-grid">
        <section className="panel overview-chart-panel">
          <div className="panel-head">
            <div>
              <h2>Processing activity</h2>
              <p>Events recorded over the past 7 days</p>
            </div>
            <span className="tabular-chip">{totalEvents7d} {totalEvents7d === 1 ? 'event' : 'events'}</span>
          </div>

          {stats?.recent_activity?.length ? (
            <div className="activity-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activitySeries} margin={{ top: 12, right: 8, bottom: 0, left: -18 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis
                    dataKey="date"
                    tickFormatter={d => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short' })}
                    tick={{ fontSize: 12, fill: '#475569' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 12, fill: '#475569' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <ChartTooltip
                    labelFormatter={(date: any) => new Date(`${date}T00:00:00`).toLocaleDateString()}
                    formatter={(v: any) => [`${v} events`, 'Activity']}
                    contentStyle={{
                      borderRadius: 6,
                      border: '1px solid #cbd5e1',
                      boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
                      fontSize: 13,
                    }}
                  />
                  <Bar dataKey="count" fill="#0f766e" radius={[3, 3, 0, 0]} maxBarSize={36} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              icon={ActivityIcon}
              title="No activity yet"
              text="Add a memory or import a document to populate processing history."
              action="Add memory"
              onClick={goAdd}
            />
          )}
        </section>

        <section className="panel overview-integrity-panel">
          <div className="panel-head">
            <div>
              <h2>Store integrity</h2>
              <p>Confidence and status distribution</p>
            </div>
            <button type="button" className="text-button" onClick={() => onNavigatePage('confidence')}>
              Details <ChevronRight size={14} />
            </button>
          </div>

          <div className="integrity-kpi">
            <div>
              <span className="kpi-caption">Mean confidence</span>
              <strong className="tabular">{avgPct}%</strong>
            </div>
            <div className="kpi-right">
              <span className="kpi-caption">Tracked sources</span>
              <strong className="tabular">{stats?.source_count ?? 0}</strong>
            </div>
          </div>

          <div className="integrity-bars">
            {breakdownRows.map(row => {
              const width = Math.min(100, Math.round((row.count / total) * 100))
              return (
                <div className="integrity-row" key={row.label}>
                  <div className="integrity-row-top">
                    <span>{row.label}</span>
                    <strong className="tabular">{row.count}</strong>
                  </div>
                  <div className="meter-track">
                    <div className={`meter-fill ${row.tone}`} style={{ width: `${row.count ? Math.max(4, width) : 0}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      </div>

      <section>
        <SectionHeader
          title="Recent activity"
          description="Latest ingestion, conflict, and resolution events"
          action={
            <button type="button" className="text-button" onClick={() => onNavigatePage('activity')}>
              View full log <ChevronRight size={14} />
            </button>
          }
        />

        <div className="panel ledger-list">
          {stats?.recent_activity?.length ? (
            stats.recent_activity.slice(0, 6).map((a: any) => (
              <div className="ledger-row" key={a.id}>
                <span className={`event-badge ${a.event_type?.includes('conflict') ? 'amber' : 'teal'}`}>
                  {a.event_type?.includes('conflict') ? <GitMerge size={14} /> : <Zap size={14} />}
                </span>
                <div className="ledger-main">
                  <strong>{readableActivity(a.message)}</strong>
                  <small>{new Date(a.created_at).toLocaleString()}</small>
                </div>
                <span className="mono-tag">{readableEventType(a.event_type)}</span>
              </div>
            ))
          ) : (
            <div className="empty-inline">Recent memory evaluations and resolutions will appear here.</div>
          )}
        </div>
      </section>
    </div>
  )
}
