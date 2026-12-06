import type { ComponentType, ReactNode } from 'react'
import { useState } from 'react'
import { ChevronRight, Info, LoaderCircle } from 'lucide-react'

export function StatusBadge({ status }: { status?: string }) {
  const normalized = status || 'unknown'
  const label = normalized.replaceAll('_', ' ')
  return (
    <span className={`status-badge ${normalized}`}>
      <span className="status-badge-dot" aria-hidden="true" />
      {label}
    </span>
  )
}

export function InfoTooltip({ text, label = 'More information' }: { text: string; label?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <span
      className="tooltip-wrap"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        className="tooltip-trigger"
        aria-label={label}
        aria-expanded={open}
        onMouseDown={e => e.preventDefault()}
        onFocus={() => setOpen(true)}
        onClick={e => {
          e.preventDefault()
          e.stopPropagation()
          setOpen(true)
        }}
        onBlur={() => setOpen(false)}
      >
        <Info size={13} />
      </button>
      {open && (
        <span className="tooltip-bubble" role="tooltip">
          {text}
        </span>
      )}
    </span>
  )
}

export function EmptyState({
  icon: Icon,
  title,
  text,
  action,
  onClick,
}: {
  icon: ComponentType<{ size?: number }>
  title: string
  text: string
  action?: string
  onClick?: () => void
}) {
  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">
        <Icon size={18} />
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
      {action && onClick && (
        <button type="button" className="button outline" onClick={onClick}>
          {action}
          <ChevronRight size={14} />
        </button>
      )}
    </div>
  )
}

export function LoadingState({ label = 'Loading records...' }: { label?: string }) {
  return (
    <div className="loading-inline" role="status" aria-live="polite">
      <LoaderCircle className="spin" size={16} />
      <span>{label}</span>
    </div>
  )
}

export function SectionHeader({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="section-title-row">
      <div>
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  )
}

export const DECISION_LABELS: Record<string, string> = {
  COEXIST: 'Saved',
  REJECT: 'Duplicate not stored',
  MODIFY: 'Merged into existing fact',
  REPLACE: 'Replaced previous version',
  PENDING: 'Held for review',
}

/** Rewrites legacy "PENDING: entity — attribute" activity messages into plain language. */
export function readableActivity(message: string): string {
  const match = /^(COEXIST|REJECT|MODIFY|REPLACE|PENDING):\s*/.exec(message || '')
  return match ? `${DECISION_LABELS[match[1]]}: ${message.slice(match[0].length)}` : message
}

export function readableEventType(type?: string): string {
  const map: Record<string, string> = {
    memory_processed: 'Memory added',
    document_ingested: 'Document imported',
    conflict_resolved: 'Conflict resolved',
    memory_corrected: 'Memory corrected',
    memory_archived: 'Memory archived',
    memory_search: 'Search',
    dependency_added: 'Dependency added',
    dependency_revalidated: 'Dependency reviewed',
    entity_alias_added: 'Alias added',
    entity_alias_removed: 'Alias removed',
  }
  return (type && map[type]) || (type || '').replaceAll('_', ' ')
}
