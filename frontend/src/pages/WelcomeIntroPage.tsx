import { AlertTriangle, ChevronRight, Clock3, FileText, GitBranch } from 'lucide-react'
import type { User } from '../types'

const CAPABILITIES = [
  {
    icon: AlertTriangle,
    tone: 'conflict',
    title: 'Conflict Detection',
    desc: 'Spots contradictions before stale facts corrupt answers.',
  },
  {
    icon: Clock3,
    tone: 'temporal',
    title: 'Temporal Memory',
    desc: 'Tracks what changed while keeping history intact.',
  },
  {
    icon: FileText,
    tone: 'provenance',
    title: 'Source Provenance',
    desc: 'Links every active claim to its origin and evidence.',
  },
]

export function WelcomeIntroPage({
  user,
  onContinue,
  onStartTour,
}: {
  onStartTour?: () => void
  user: User
  onContinue: () => void
}) {
  const displayName = user.display_name?.trim() || user.email?.split('@')[0] || ''

  return (
    <div className="welcome-canvas">
      <div className="welcome-container">
        <header className="welcome-header">
          <div className="welcome-brand">
            <div className="brand-mark" aria-hidden="true">
              <GitBranch size={17} />
            </div>
            <span>MemoryMesh</span>
          </div>
          {displayName && <span className="welcome-user-pill">Welcome, {displayName}</span>}
        </header>

        <section className="welcome-hero-block">
          <h1>AI memory that knows what changed, what conflicts, and what&apos;s still true.</h1>
          <p>
            Standard AI memory piles up outdated and conflicting notes until context disappears.
            MemoryMesh evaluates every update, separates environments, and preserves verified history.
          </p>
        </section>

        {/* Central SaaS Memory Resolution Illustration */}
        <section
          className="welcome-illustration"
          aria-label="Illustration showing how Python 3.10 and Python 3.12 updates are resolved into active production, active testing, and preserved historical memories"
        >
          <svg
            className="welcome-svg"
            viewBox="0 0 820 210"
            role="img"
            aria-label="MemoryMesh resolving Python 3.10 and Python 3.12 statements into Production, Testing, and Historical records"
          >
            <defs>
              <linearGradient id="wm-stage" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#f8fafc" />
                <stop offset="100%" stopColor="#f0fdfa" />
              </linearGradient>
              <marker id="wm-arrow-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#0f766e" />
              </marker>
              <marker id="wm-arrow-sky" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#0284c7" />
              </marker>
              <marker id="wm-arrow-indigo" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#6366f1" />
              </marker>
            </defs>

            <rect x="0" y="0" width="820" height="210" rx="18" fill="url(#wm-stage)" />

            {/* Incoming curved paths */}
            <path d="M 224 44 C 280 44, 290 105, 344 105" fill="none" stroke="#cbd5e1" strokeWidth="1.6" />
            <path d="M 224 105 L 344 105" fill="none" stroke="#94a3b8" strokeWidth="1.7" strokeDasharray="4 4" className="wm-flow" />
            <path d="M 224 166 C 280 166, 290 105, 344 105" fill="none" stroke="#cbd5e1" strokeWidth="1.6" />

            {/* Outgoing resolved paths */}
            <path d="M 464 105 C 516 105, 520 40, 568 40" fill="none" stroke="#0f766e" strokeWidth="1.8" strokeDasharray="4 4" className="wm-flow" markerEnd="url(#wm-arrow-teal)" />
            <path d="M 464 105 L 568 105" fill="none" stroke="#0284c7" strokeWidth="1.8" markerEnd="url(#wm-arrow-sky)" />
            <path d="M 464 105 C 516 105, 520 170, 568 170" fill="none" stroke="#6366f1" strokeWidth="1.6" strokeDasharray="3 3" markerEnd="url(#wm-arrow-indigo)" />

            {/* Left: Incoming Unstructured Statements */}
            <g transform="translate(26, 22)">
              <rect width="198" height="42" rx="10" fill="#ffffff" stroke="#e2e8f0" strokeWidth="1.1" />
              <circle cx="16" cy="21" r="4" fill="#94a3b8" />
              <text x="28" y="18" fill="#64748b" fontSize="9.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                EARLIER NOTE
              </text>
              <text x="28" y="32" fill="#0f172a" fontSize="11.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Project uses Python 3.10
              </text>
            </g>

            <g transform="translate(26, 84)">
              <rect width="198" height="42" rx="10" fill="#fffbeb" stroke="#fde68a" strokeWidth="1.2" />
              <circle cx="16" cy="21" r="4" fill="#d97706" />
              <text x="28" y="18" fill="#b45309" fontSize="9.5" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                CONFLICTING UPDATE
              </text>
              <text x="28" y="32" fill="#0f172a" fontSize="11.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Upgraded to Python 3.12
              </text>
            </g>

            <g transform="translate(26, 146)">
              <rect width="198" height="42" rx="10" fill="#ffffff" stroke="#e2e8f0" strokeWidth="1.1" />
              <circle cx="16" cy="21" r="4" fill="#0284c7" />
              <text x="28" y="18" fill="#0369a1" fontSize="9.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                SCOPED CONTEXT
              </text>
              <text x="28" y="32" fill="#0f172a" fontSize="11.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Testing still uses Python 3.10
              </text>
            </g>

            {/* Center: MemoryMesh Resolution Hub */}
            <g transform="translate(344, 65)">
              <rect width="120" height="80" rx="16" fill="#0f172a" />
              <circle cx="60" cy="28" r="11" fill="#0f766e" opacity="0.28" className="wm-pulse" />
              <circle cx="60" cy="28" r="5" fill="#2dd4bf" />
              <text x="60" y="51" textAnchor="middle" fill="#ffffff" fontSize="12" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                MemoryMesh
              </text>
              <text x="60" y="66" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontWeight="500" fontFamily="Plus Jakarta Sans, sans-serif">
                Verify · Scope · Link
              </text>
            </g>

            {/* Right: Organized, Conflict-Aware Memories */}
            <g transform="translate(574, 18)">
              <rect width="220" height="44" rx="10" fill="#ffffff" stroke="#99f6e4" strokeWidth="1.3" />
              <rect x="12" y="10" width="84" height="15" rx="7.5" fill="#0f766e" />
              <text x="54" y="20.5" textAnchor="middle" fill="#ffffff" fontSize="8.5" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                PRODUCTION
              </text>
              <text x="104" y="21" fill="#0f766e" fontSize="9.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Active now
              </text>
              <text x="12" y="37" fill="#0f172a" fontSize="12" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                Python 3.12 · Verified source
              </text>
            </g>

            <g transform="translate(574, 83)">
              <rect width="220" height="44" rx="10" fill="#ffffff" stroke="#bae6fd" strokeWidth="1.3" />
              <rect x="12" y="10" width="66" height="15" rx="7.5" fill="#0284c7" />
              <text x="45" y="20.5" textAnchor="middle" fill="#ffffff" fontSize="8.5" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                TESTING
              </text>
              <text x="86" y="21" fill="#0369a1" fontSize="9.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Coexists safely
              </text>
              <text x="12" y="37" fill="#0f172a" fontSize="12" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                Python 3.10 · Scoped context
              </text>
            </g>

            <g transform="translate(574, 148)">
              <rect width="220" height="44" rx="10" fill="#ffffff" stroke="#c7d2fe" strokeWidth="1.2" />
              <rect x="12" y="10" width="76" height="15" rx="7.5" fill="#eef2ff" />
              <text x="50" y="20.5" textAnchor="middle" fill="#4f46e5" fontSize="8.5" fontWeight="700" fontFamily="Plus Jakarta Sans, sans-serif">
                HISTORICAL
              </text>
              <text x="96" y="21" fill="#64748b" fontSize="9.5" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Preserved
              </text>
              <text x="12" y="37" fill="#475569" fontSize="12" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
                Python 3.10 · Prior release
              </text>
            </g>
          </svg>
        </section>

        {/* Three Capabilities — Clean Typographic Strip */}
        <section className="welcome-pillars" aria-label="Core capabilities">
          {CAPABILITIES.map(cap => {
            const Icon = cap.icon
            return (
              <div key={cap.title} className="welcome-pillar">
                <span className={`welcome-pillar-icon ${cap.tone}`} aria-hidden="true">
                  <Icon size={17} />
                </span>
                <div>
                  <h2>{cap.title}</h2>
                  <p>{cap.desc}</p>
                </div>
              </div>
            )
          })}
        </section>

        {/* Exactly Two Navigation Buttons */}
        <footer className="welcome-cta">
          {onStartTour && (
            <button type="button" className="button outline" onClick={onStartTour}>
              Take the guided tour
            </button>
          )}
          <button type="button" className="button primary" onClick={onContinue}>
            <span>Go to Dashboard</span>
            <ChevronRight size={15} />
          </button>
        </footer>
      </div>
    </div>
  )
}
