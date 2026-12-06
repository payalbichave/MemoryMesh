import { ArrowLeft, ArrowRight, Check, X } from 'lucide-react'
import type { Page } from '../types'

type TourStep = {
  title: string
  page: Page
  summary: string
  nextAction: string
}

const TOUR_STEPS: TourStep[] = [
  {
    title: 'Welcome to your MemoryMesh workspace',
    page: 'overview',
    summary:
      'Overview gives you a live snapshot of total facts, currently active memories, pending conflicts awaiting review, and recent audit activity.',
    nextAction: 'Next, let’s see how new facts are added and evaluated.',
  },
  {
    title: 'Add & evaluate memories',
    page: 'add',
    summary:
      'Enter plain-English statements (or upload TXT, PDF, or DOCX files). Include a context (like Production or Testing) or an effective date to track changes over time.',
    nextAction: 'Every statement is checked for updates, duplicates, or conflicts before saving.',
  },
  {
    title: 'Browse All memories & history',
    page: 'memories',
    summary:
      'Filter facts by status (Active, Historical, Disputed, Rejected) and click any row to inspect its source provenance, confidence formula, and version chain.',
    nextAction: 'Dated updates automatically mark older versions as Historical.',
  },
  {
    title: 'Detect & resolve conflicts',
    page: 'resolution',
    summary:
      'When two undated statements disagree, MemoryMesh never silently overwrites them. Review both claims side by side here and choose Accept new, Keep existing, Keep both, or Edit value and accept.',
    nextAction: 'Every decision is permanently recorded in Activity history.',
  },
  {
    title: 'Talk to your memory',
    page: 'chat',
    summary:
      'Memory chat answers questions from verified facts with sources, and learns from what you tell it. When a new statement contradicts an existing fact, it asks you which one is right instead of guessing.',
    nextAction: 'Each answer also shows what a plain “latest note wins” memory would have said. Press Ctrl+K anytime to open it.',
  },
  {
    title: 'Visualize the Memory graph',
    page: 'graph',
    summary:
      'Explore how entities, memories, sources, and dependencies connect. Red edges highlight contradictions, purple edges show superseded history, and dashed edges mark dependencies.',
    nextAction: 'Click any node on the canvas to inspect its full record.',
  },
  {
    title: 'See the accuracy benchmark',
    page: 'benchmark',
    summary:
      'A reproducible test of dated changes, out-of-order history, environments and contradictions, comparing MemoryMesh with two naive memory strategies. Every question and answer is listed.',
    nextAction: 'It runs in a separate database and never touches your memories.',
  },
]

export function GuidedTour({
  stepIndex,
  onStepChange,
  onNavigate,
  onClose,
}: {
  stepIndex: number
  onStepChange: (index: number) => void
  onNavigate: (page: Page) => void
  onClose: () => void
}) {
  const step = TOUR_STEPS[stepIndex] || TOUR_STEPS[0]
  const isFirst = stepIndex === 0
  const isLast = stepIndex === TOUR_STEPS.length - 1

  function go(nextIdx: number) {
    const clamped = Math.max(0, Math.min(TOUR_STEPS.length - 1, nextIdx))
    onStepChange(clamped)
    onNavigate(TOUR_STEPS[clamped].page)
  }

  return (
    <div className="tour-overlay" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      <div className="tour-card">
        <div className="tour-top">
          <span className="mono-id tabular">
            GUIDED TOUR · STEP {stepIndex + 1} OF {TOUR_STEPS.length}
          </span>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Skip tour">
            <X size={16} />
          </button>
        </div>

        <h2 id="tour-title">{step.title}</h2>
        <p className="tour-summary">{step.summary}</p>
        <div className="tour-tip">{step.nextAction}</div>

        <div className="tour-dots" aria-hidden="true">
          {TOUR_STEPS.map((s, idx) => (
            <span key={s.title} className={idx === stepIndex ? 'active' : idx < stepIndex ? 'done' : ''} />
          ))}
        </div>

        <div className="tour-actions">
          <button type="button" className="button subtle" onClick={onClose}>
            Skip tour
          </button>
          <div className="tour-nav-btns">
            {!isFirst && (
              <button type="button" className="button outline" onClick={() => go(stepIndex - 1)}>
                <ArrowLeft size={14} />
                <span>Back</span>
              </button>
            )}
            {isLast ? (
              <button
                type="button"
                className="button primary"
                onClick={() => {
                  onNavigate('overview')
                  onClose()
                }}
              >
                <Check size={14} />
                <span>Finish tour</span>
              </button>
            ) : (
              <button type="button" className="button primary" onClick={() => go(stepIndex + 1)}>
                <span>Next</span>
                <ArrowRight size={14} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
