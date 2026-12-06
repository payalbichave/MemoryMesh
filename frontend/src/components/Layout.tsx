import type { ReactNode } from 'react'
import {
  Activity as ActivityIcon,
  AlertTriangle,
  BookOpen,
  CheckCheck,
  ChevronRight,
  Clock3,
  Compass,
  Database,
  FileText,
  GitBranch,
  GitMerge,
  HelpCircle,
  Layers3,
  Link2,
  LogOut,
  Menu,
  Network,
  Plus,
  Search,
  Settings2,
  ShieldCheck,
  X,
  MessagesSquare,
  Gauge,
} from 'lucide-react'
import type { Page, Stats, User } from '../types'

export type NavGroup = 'Workspace' | 'Review' | 'Insights' | 'Manage'

export const NAV_ITEMS: { id: Page; label: string; icon: any; group: NavGroup }[] = [
  { id: 'overview', label: 'Overview', icon: Layers3, group: 'Workspace' },
  { id: 'chat', label: 'Memory chat', icon: MessagesSquare, group: 'Workspace' },
  { id: 'add', label: 'Add memory', icon: Plus, group: 'Workspace' },
  { id: 'memories', label: 'All memories', icon: BookOpen, group: 'Workspace' },
  { id: 'resolution', label: 'Conflicts', icon: GitMerge, group: 'Review' },
  { id: 'timeline', label: 'Temporal timeline', icon: Clock3, group: 'Review' },
  { id: 'dependencies', label: 'Dependencies', icon: Link2, group: 'Review' },
  { id: 'graph', label: 'Memory graph', icon: Network, group: 'Insights' },
  { id: 'provenance', label: 'Source provenance', icon: FileText, group: 'Insights' },
  { id: 'confidence', label: 'Confidence analysis', icon: ShieldCheck, group: 'Insights' },
  { id: 'benchmark', label: 'Accuracy benchmark', icon: Gauge, group: 'Insights' },
  { id: 'activity', label: 'Activity history', icon: ActivityIcon, group: 'Manage' },
  { id: 'settings', label: 'Settings', icon: Settings2, group: 'Manage' },
  { id: 'health', label: 'System health', icon: Database, group: 'Manage' },
  { id: 'help', label: 'Help & guide', icon: HelpCircle, group: 'Manage' },
]

const PAGE_SUBTITLES: Record<Page, string> = {
  chat: 'Ask questions answered from verified memory, or teach it something new. Contradictions are raised, never guessed.',
  benchmark: 'Reproducible comparison of MemoryMesh against naive memory on dated, scoped and conflicting facts.',
  overview: 'Current state of your memory store, pending reviews, and recent changes.',
  add: 'Evaluate a statement against existing memories or import a document with provenance.',
  memories: 'Filter and inspect structured facts, contexts, confidence scores, and validity windows.',
  graph: 'Inspect entities, stored facts, sources, contexts, and causal edges.',
  detection: 'Undated disagreements and source conflicts flagged for review.',
  resolution: 'Review claims that disagree and record which one stands. Every decision is kept in the audit trail.',
  timeline: 'Track how entity attributes changed across effective dates.',
  provenance: 'Trace stored claims back to their source records and supporting quotes.',
  confidence: 'Breakdown of the weighted evidence factors behind each confidence score.',
  dependencies: 'Link dependent memories so upstream updates flag downstream checks.',
  search: 'Ask questions answered from verified memory, or teach it something new. Contradictions are raised, never guessed.',
  activity: 'Chronological audit log of ingestion, detection, and resolution events.',
  settings: 'Manage workspace identity, entity aliases, and local processing details.',
  health: 'Database connectivity, graph persistence, OCR, OAuth, and optional provider status.',
  help: 'Learn where to go, what each memory status means, and replay the guided tour.',
}

export function Layout({
  user,
  page,
  setPage,
  stats,
  sidebarOpen,
  setSidebarOpen,
  onStartTour,
  onLogout,
  toast,
  onDismissToast,
  children,
}: {
  user: User
  page: Page
  setPage: (p: Page) => void
  stats: Stats | null
  sidebarOpen: boolean
  setSidebarOpen: (open: boolean) => void
  onStartTour: () => void
  onLogout: () => void
  toast: { kind: 'success' | 'error'; message: string } | null
  onDismissToast: () => void
  children: ReactNode
}) {
  const navPage = page === 'search' ? 'chat' : page
  const pageTitle = NAV_ITEMS.find(n => n.id === navPage)?.label || 'Overview'
  const initials = (user.display_name || user.email || 'U').slice(0, 1).toUpperCase()
  const activeNavGroup = NAV_ITEMS.find(n => n.id === navPage)?.group || 'Workspace'

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <div className="brand-mark" aria-hidden="true">
            <GitBranch size={16} />
          </div>
          <div className="brand-text">
            <strong>MemoryMesh</strong>
            <span>{user.is_demo ? 'Demo workspace' : 'Private workspace'}</span>
          </div>
          <button
            type="button"
            className="icon-btn mobile-only"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="nav-scroll">
          {(['Workspace', 'Review', 'Insights', 'Manage'] as const).map(group => (
            <div className="nav-group" key={group}>
              <div className="nav-heading">{group}</div>
              {NAV_ITEMS.filter(item => item.group === group).map(item => (
                <button
                  type="button"
                  key={item.id}
                  className={`nav-item ${page === item.id ? 'active' : ''}`}
                  onClick={() => {
                    setPage(item.id)
                    setSidebarOpen(false)
                  }}
                >
                  <item.icon size={16} />
                  <span>{item.label}</span>
                  {item.id === 'resolution' && stats?.pending_conflicts ? (
                    <span className="nav-count" aria-label={`${stats.pending_conflicts} pending`}>
                      {stats.pending_conflicts}
                    </span>
                  ) : null}
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="user-card">
            <div className="avatar" aria-hidden="true">{initials}</div>
            <div className="user-meta">
              <strong>{user.display_name || 'MemoryMesh user'}</strong>
              <small>{user.email}</small>
            </div>
            <button
              type="button"
              className="icon-btn"
              onClick={onLogout}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn mobile-only"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <nav className="breadcrumb" aria-label="Breadcrumb">
              <span>{activeNavGroup}</span>
              <ChevronRight size={14} />
              <strong>{pageTitle}</strong>
            </nav>
            {user.is_demo && (
              <span className="demo-pill" title="Isolated sample dataset for evaluation">
                Sample Demo Data
              </span>
            )}
          </div>

          <div className="top-actions">
            <button
              type="button"
              className="button outline top-tour-btn"
              onClick={onStartTour}
              title="Launch interactive walkthrough"
            >
              <Compass size={14} />
              <span>Quick tour</span>
            </button>
            <button
              type="button"
              className="top-search"
              onClick={() => setPage('chat')}
              title="Ask your memory (Ctrl+K)"
            >
              <Search size={14} />
              <span>Ask your memory…</span>
              <kbd>Ctrl K</kbd>
            </button>
          </div>
        </header>

        <div className="content-wrap">
          <div className="page-heading">
            <div>
              <h1>{pageTitle}</h1>
              <p>{PAGE_SUBTITLES[page]}</p>
            </div>
            {page !== 'add' && (
              <button
                type="button"
                className="button primary"
                onClick={() => setPage('add')}
              >
                <Plus size={15} />
                Add memory
              </button>
            )}
          </div>

          {children}
        </div>
      </main>

      {toast && (
        <div className={`toast ${toast.kind}`} role="status" aria-live="polite">
          {toast.kind === 'success' ? <CheckCheck size={16} /> : <AlertTriangle size={16} />}
          <span>{toast.message}</span>
          <button type="button" onClick={onDismissToast} aria-label="Dismiss">
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  )
}
