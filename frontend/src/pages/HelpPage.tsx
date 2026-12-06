import { ChevronRight, Compass, ListChecks } from 'lucide-react'
import type { Page } from '../types'
import { StatusBadge } from '../components/ui'

type Task = { title: string; summary: string; area: string; section: string; page: Page }

const TASKS: Task[] = [
  {
    title: 'Ask or teach in plain language',
    summary: 'Ask what is true now, before, or in one environment, with sources. Or state a fact and see how it was handled; contradictions come back as a choice. Press Ctrl K from anywhere.',
    area: 'Workspace',
    section: 'Memory chat',
    page: 'chat',
  },
  {
    title: 'Add a fact or upload a document',
    summary: 'Write a clear statement, then add an effective date or context if it applies. MemoryMesh checks it against what you already have before saving.',
    area: 'Workspace',
    section: 'Add memory',
    page: 'add',
  },
  {
    title: 'Settle a contradiction',
    summary: 'Compare both claims side by side, then accept the new one, keep the existing one, keep both, or edit the memory.',
    area: 'Review',
    section: 'Conflicts',
    page: 'resolution',
  },
  {
    title: 'See how a fact changed over time',
    summary: 'Every dated update closes the previous version and keeps it. The timeline shows each version per entity.',
    area: 'Review',
    section: 'Temporal timeline',
    page: 'timeline',
  },
  {
    title: 'Explore how entities and sources connect',
    summary: 'Select a node to read its statement and see its neighbours. Hide sources for an entity-only view.',
    area: 'Insights',
    section: 'Memory graph',
    page: 'graph',
  },
  {
    title: 'See how accurate MemoryMesh is',
    summary: 'Compare MemoryMesh with naive memory on dated, scoped and conflicting facts. Every question and answer is shown.',
    area: 'Insights',
    section: 'Accuracy benchmark',
    page: 'benchmark',
  },
  {
    title: 'Get flagged when an upstream fact changes',
    summary: 'Link a memory to the one it depends on. When the parent is replaced, the link is marked for revalidation.',
    area: 'Review',
    section: 'Dependencies',
    page: 'dependencies',
  },
]

const DECISIONS: { input: string; outcome: string; result: string[] }[] = [
  { input: 'The same fact again', outcome: 'Not stored twice. A new source counts as corroboration.', result: ['rejected'] },
  { input: 'A change with an effective date', outcome: 'The old version is closed on that date and kept in history.', result: ['historical', 'active'] },
  { input: 'The same attribute in a different context', outcome: 'Both are kept, each scoped to its own context.', result: ['active', 'active'] },
  { input: 'A contradiction with no date', outcome: 'Both claims are held until you decide which one stands.', result: ['disputed'] },
]

const STATUSES: { status: string; text: string }[] = [
  { status: 'active', text: 'Currently true. Used to answer questions about the present.' },
  { status: 'historical', text: 'Replaced by a dated update. Still used for questions about the past.' },
  { status: 'disputed', text: 'Part of an open conflict waiting for your decision.' },
  { status: 'future', text: 'Takes effect on a later date and is not active yet.' },
  { status: 'rejected', text: 'An exact duplicate, or a claim you turned down.' },
  { status: 'corrected', text: 'Edited by hand. The original stays linked for audit.' },
]

const SECTIONS = [
  { id: 'help-tasks', label: 'Common tasks' },
  { id: 'help-decisions', label: 'How new facts are handled' },
  { id: 'help-statuses', label: 'Memory statuses' },
  { id: 'help-agents', label: 'Connect an AI agent' },
  { id: 'help-shortcuts', label: 'Shortcuts' },
]

function jumpTo(id: string) {
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  document.getElementById(id)?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
}

export function HelpPage({
  onNavigate,
  onStartTour,
  onResetChecklist,
}: {
  onNavigate: (page: Page) => void
  onStartTour: () => void
  onResetChecklist: () => void
}) {
  return (
    <div className="hg">
      <div className="hg-main">
        <section className="hg-intro">
          <h2>Every fact is checked before it changes your memory</h2>
          <p>
            MemoryMesh compares each new statement with what you already know, then keeps, replaces, or holds it for
            review. Start with the guided tour, or go straight to the task you have in mind.
          </p>
          <div className="hg-intro-actions">
            <button type="button" className="button primary" onClick={onStartTour}>
              <Compass size={15} aria-hidden="true" />
              <span>Start the guided tour</span>
            </button>
            <button type="button" className="button outline" onClick={onResetChecklist}>
              <ListChecks size={15} aria-hidden="true" />
              <span>Show getting started checklist</span>
            </button>
          </div>
        </section>

        <section className="hg-section" id="help-tasks" aria-labelledby="help-tasks-title">
          <header className="hg-section-head">
            <h2 id="help-tasks-title">Common tasks</h2>
            <p>Pick what you want to do. Each row opens the right page.</p>
          </header>
          <ul className="hg-tasks">
            {TASKS.map(task => (
              <li key={task.page}>
                <button type="button" className="hg-task" onClick={() => onNavigate(task.page)}>
                  <span className="hg-task-body">
                    <span className="hg-task-title">{task.title}</span>
                    <span className="hg-task-summary">{task.summary}</span>
                  </span>
                  <span className="hg-task-where">
                    <span className="hg-task-area">{task.area}</span>
                    <span>{task.section}</span>
                  </span>
                  <ChevronRight size={16} className="hg-task-chevron" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="hg-section" id="help-decisions" aria-labelledby="help-decisions-title">
          <header className="hg-section-head">
            <h2 id="help-decisions-title">How new facts are handled</h2>
            <p>When you add a statement, MemoryMesh compares it with existing memories about the same entity and attribute.</p>
          </header>
          <div className="hg-decisions" role="table" aria-label="What happens to a new fact">
            <div className="hg-decision hg-decision-head" role="row">
              <span role="columnheader">You add</span>
              <span role="columnheader">What happens</span>
              <span role="columnheader">Resulting status</span>
            </div>
            {DECISIONS.map(row => (
              <div className="hg-decision" role="row" key={row.input}>
                <span className="hg-decision-input" role="cell">{row.input}</span>
                <span className="hg-decision-outcome" role="cell">{row.outcome}</span>
                <span className="hg-decision-result" role="cell">
                  {row.result.map((s, i) => (
                    <StatusBadge key={`${s}-${i}`} status={s} />
                  ))}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="hg-section" id="help-statuses" aria-labelledby="help-statuses-title">
          <header className="hg-section-head">
            <h2 id="help-statuses-title">Memory statuses</h2>
            <p>These badges appear in All memories, the timeline, and the graph.</p>
          </header>
          <dl className="hg-statuses">
            {STATUSES.map(item => (
              <div className="hg-status" key={item.status}>
                <dt><StatusBadge status={item.status} /></dt>
                <dd>{item.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="hg-section" id="help-agents" aria-labelledby="help-agents-title">
          <header className="hg-section-head">
            <h2 id="help-agents-title">Connect an AI agent</h2>
            <p>
              MemoryMesh ships with an MCP server, so Claude and other AI agents can use it as long-term memory. Agents
              get the same rules you do: they can't overwrite a fact silently, and contradictions come back to you.
            </p>
          </header>
          <dl className="hg-statuses">
            <div className="hg-status">
              <dt><code>recall</code></dt>
              <dd>Answer a question from verified memory, with sources.</dd>
            </div>
            <div className="hg-status">
              <dt><code>remember</code></dt>
              <dd>Store a fact through the decision engine and report what happened.</dd>
            </div>
            <div className="hg-status">
              <dt><code>resolve_conflict</code></dt>
              <dd>Record your decision after the agent asks which value is right.</dd>
            </div>
          </dl>
          <p className="hg-footnote">Setup steps are in <code>mcp/README.md</code> in the project folder.</p>
        </section>

        <section className="hg-section" id="help-shortcuts" aria-labelledby="help-shortcuts-title">
          <header className="hg-section-head">
            <h2 id="help-shortcuts-title">Shortcuts</h2>
          </header>
          <dl className="hg-keys">
            <div className="hg-key">
              <dt><kbd>Ctrl</kbd><kbd>K</kbd></dt>
              <dd>Open Memory chat from any page</dd>
            </div>
          </dl>
          <p className="hg-footnote">
            Something not working?{' '}
            <button type="button" className="text-button" onClick={() => onNavigate('health')}>
              Check system health
            </button>
          </p>
        </section>
      </div>

      <aside className="hg-rail" aria-label="On this page">
        <nav>
          <p className="hg-rail-title">On this page</p>
          <ul>
            {SECTIONS.map(s => (
              <li key={s.id}>
                <button type="button" onClick={() => jumpTo(s.id)}>{s.label}</button>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
    </div>
  )
}
