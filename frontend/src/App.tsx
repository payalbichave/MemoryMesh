import { useCallback, useEffect, useState, useRef } from 'react'
import type { FormEvent } from 'react'
import { LoaderCircle, ArrowLeft } from 'lucide-react'
import { post, request, setToken } from './lib/api'
import { Layout } from './components/Layout'
import { GuidedTour } from './components/GuidedTour'
import { LandingPage } from './pages/LandingPage'
import { WelcomeIntroPage } from './pages/WelcomeIntroPage'
import { ChatPage } from './pages/ChatPage'
import { MemoryDetailsPage } from './pages/MemoryDetailsPage'
import { BenchmarkPage } from './pages/BenchmarkPage'
import { OverviewPage } from './pages/OverviewPage'
import { AddMemoryPage } from './pages/AddMemoryPage'
import { MemoriesPage } from './pages/MemoriesPage'
import { GraphPage } from './pages/GraphPage'
import { ConflictsPage } from './pages/ConflictsPage'
import { TimelinePage } from './pages/TimelinePage'
import { ProvenancePage } from './pages/ProvenancePage'
import { ConfidencePage } from './pages/ConfidencePage'
import { DependenciesPage } from './pages/DependenciesPage'
import { ActivityPage } from './pages/ActivityPage'
import { SettingsPage } from './pages/SettingsPage'
import { HealthPage } from './pages/HealthPage'
import { HelpPage } from './pages/HelpPage'
import type { AuthProviders, Memory, OnboardingState, Page, Stats, User } from './types'

// The server only sends short codes so a crafted link cannot put arbitrary text on the sign-in page.
const GOOGLE_AUTH_ERRORS: Record<string, string> = {
  cancelled: 'Google sign-in was cancelled. Try again when you are ready.',
  not_configured: 'Google sign-in is not set up on this server. Use email or the demo workspace.',
  state: 'Your Google sign-in session expired or was started in another browser. Please try again.',
  verify_failed: 'Google could not confirm your account. Please try again.',
  unverified_email: 'Your Google account needs a verified email address to sign in.',
  reserved: 'This Google account cannot be used here. Use the demo workspace button instead.',
  deactivated: 'This account has been deactivated.',
  default: 'Google sign-in did not complete. Please try again.',
}

function App() {
  const [tokenState, updateToken] = useState(sessionStorage.getItem('memorymesh_token') || '')
  const [user, setUser] = useState<User | null>(null)
  const [page, setPage] = useState<Page>('overview')
  const [openMemory, setOpenMemory] = useState<Memory | null>(null)
  const [introSeen, setIntroSeen] = useState(true)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [stats, setStats] = useState<Stats | null>(null)
  const [toast, setToast] = useState<{ kind: 'success' | 'error'; message: string } | null>(null)
  const [loading, setLoading] = useState(true)
  const [refresh, setRefresh] = useState(0)
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')
  const [authBusy, setAuthBusy] = useState(false)
  const [demoBusy, setDemoBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [providers, setProviders] = useState<AuthProviders | null>(null)
  const [onboarding, setOnboarding] = useState<OnboardingState>({})
  const [tourOpen, setTourOpen] = useState(false)
  const [tourStep, setTourStep] = useState(0)

  const toastTimer = useRef<number | undefined>(undefined)
  const notify = useCallback((message: string, kind: 'success' | 'error' = 'success') => {
    setToast({ message, kind })
    // Restart the timer so an older message can't hide a newer one early; errors stay a little longer.
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(null), kind === 'error' ? 7000 : 5000)
  }, [])

  const reload = useCallback(() => setRefresh(x => x + 1), [])

  const updateOnboarding = useCallback(
    (patch: Partial<OnboardingState>) => {
      setOnboarding(prev => {
        const next = { ...prev, ...patch }
        if (tokenState) {
          const baseSettings = user?.settings || {}
          request('/api/settings', {
            method: 'PUT',
            body: JSON.stringify({ settings: { ...baseSettings, onboarding: next } }),
          }).catch(() => {})
        }
        return next
      })
    },
    [tokenState, user]
  )

  useEffect(() => {
    const onUnauthorized = () => {
      updateToken('')
      setUser(null)
      setTourOpen(false)
      setAuthMode('login')
      setAuthError('Your session expired. Please sign in again.')
      setPage('overview')
    }
    window.addEventListener('memorymesh:unauthorized', onUnauthorized)
    return () => window.removeEventListener('memorymesh:unauthorized', onUnauthorized)
  }, [])

  useEffect(() => {
    request<AuthProviders>('/api/auth/providers')
      .then(setProviders)
      .catch(() => {})
  }, [])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const oauthCode = params.get('oauth_code')
    const oauthError = params.get('auth_error')
    if (oauthError) {
      setAuthError(GOOGLE_AUTH_ERRORS[oauthError] || GOOGLE_AUTH_ERRORS.default)
      window.history.replaceState({}, '', window.location.pathname)
      return
    }
    if (oauthCode) {
      setAuthBusy(true)
      window.history.replaceState({}, '', window.location.pathname)
      post<any>('/api/auth/google/exchange', { code: oauthCode })
        .then(result => {
          setToken(result.access_token)
          updateToken(result.access_token)
          setUser(result.user)
          setPage('overview')
        })
        .catch((e: any) => setAuthError(e.message || 'Google sign-in failed.'))
        .finally(() => setAuthBusy(false))
    }
  }, [])

  useEffect(() => {
    if (!tokenState) {
      setLoading(false)
      setUser(null)
      return
    }
    setLoading(true)
    Promise.all([
      request<User>('/api/auth/me'),
      request<Stats>('/api/dashboard/stats'),
      request<any>('/api/settings').catch(() => null),
    ])
      .then(([me, dashboard, settingsData]) => {
        const mergedUser = settingsData ? { ...me, settings: settingsData.settings } : me
        setUser(mergedUser)
        setStats(dashboard)
        setOnboarding((settingsData?.settings?.onboarding as OnboardingState) || {})
      })
      .catch(() => {
        setToken('')
        updateToken('')
        setUser(null)
      })
      .finally(() => setLoading(false))
  }, [tokenState, refresh])

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (user) setPage('chat')
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [user])

  useEffect(() => {
    if (!user) return
    if (page === 'memories' && !onboarding.viewedMemories) {
      updateOnboarding({ viewedMemories: true })
    } else if ((page === 'chat' || page === 'search') && !onboarding.triedSearch) {
      updateOnboarding({ triedSearch: true })
    }
  }, [page, user, onboarding.viewedMemories, onboarding.triedSearch, updateOnboarding])

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAuthBusy(true)
    setAuthError('')
    const form = new FormData(event.currentTarget)
    const payload: any = { email: form.get('email'), password: form.get('password') }
    if (authMode === 'register') payload.display_name = form.get('display_name') || ''
    try {
      const result = await post<any>(
        `/api/auth/${authMode === 'login' ? 'login' : 'register'}`,
        payload
      )
      setToken(result.access_token)
      updateToken(result.access_token)
      setUser(result.user)
      setPage('overview')
    } catch (e: any) {
      setAuthError(e.message)
    } finally {
      setAuthBusy(false)
    }
  }

  async function loginDemo() {
    setDemoBusy(true)
    setAuthError('')
    try {
      const result = await post<any>('/api/auth/demo', {})
      setToken(result.access_token)
      updateToken(result.access_token)
      setUser(result.user)
      setPage('overview')
    } catch (e: any) {
      setAuthError(e.message)
    } finally {
      setDemoBusy(false)
    }
  }

  function logout() {
    setToken('')
    updateToken('')
    setUser(null)
    setTourOpen(false)
    setOpenMemory(null)
    setAuthMode('login')
    setPage('overview')
  }

  // Opens the full record (history, sources, confidence, correction) for any memory clicked in the app.
  const openDetails = useCallback((memory: Memory) => {
    setOpenMemory(memory)
    window.scrollTo?.({ top: 0 })
  }, [])

  // Moving to another page always closes an open memory record.
  const navigate = useCallback((next: Page) => {
    setOpenMemory(null)
    setPage(next)
  }, [])

  useEffect(() => {
    if (!user) {
      setIntroSeen(true)
      return
    }
    const seen = localStorage.getItem(`memorymesh_intro_seen_${user.id}`) === '1'
    setIntroSeen(seen)
  }, [user?.id])

  const completeWelcomeIntro = useCallback(() => {
    if (user) {
      localStorage.setItem(`memorymesh_intro_seen_${user.id}`, '1')
    }
    setIntroSeen(true)
    setPage('overview')
  }, [user])

  function startTour() {
    setTourStep(0)
    setPage('overview')
    setTourOpen(true)
  }

  function closeTour() {
    setTourOpen(false)
    if (!onboarding.tourCompleted) {
      updateOnboarding({ tourCompleted: true })
    }
  }

  if (!tokenState || !user) {
    return (
      <LandingPage
        mode={authMode}
        setMode={setAuthMode}
        submit={authenticate}
        onDemoLogin={loginDemo}
        providers={providers}
        busy={authBusy}
        demoBusy={demoBusy}
        error={authError}
        setError={setAuthError}
      />
    )
  }

  if (loading) {
    return (
      <div className="page-loader">
        <LoaderCircle className="spin" size={20} />
        <span>Loading workspace…</span>
      </div>
    )
  }

  if (!introSeen) {
    return (
      <WelcomeIntroPage
        user={user}
        onContinue={completeWelcomeIntro}
        onStartTour={() => {
          completeWelcomeIntro()
          startTour()
        }}
      />
    )
  }

  return (
    <Layout
      user={user}
      page={page}
      setPage={navigate}
      stats={stats}
      sidebarOpen={sidebarOpen}
      setSidebarOpen={setSidebarOpen}
      onStartTour={startTour}
      onLogout={logout}
      toast={toast}
      onDismissToast={() => setToast(null)}
    >
      {openMemory ? (
        <div className="detail-view">
          <button type="button" className="detail-back" onClick={() => setOpenMemory(null)}>
            <ArrowLeft size={15} aria-hidden="true" />
            <span>Back</span>
          </button>
          <MemoryDetailsPage
            key={openMemory.id}
            memory={openMemory}
            onOpen={memory => {
              openDetails(memory)
              reload()
            }}
            notify={notify}
          />
        </div>
      ) : (
        <>
      {page === 'overview' && (
        <OverviewPage
          user={user}
          stats={stats}
          onboarding={onboarding}
          onUpdateOnboarding={updateOnboarding}
          onStartTour={startTour}
          onNavigatePage={navigate}
          goAdd={() => setPage('add')}
        />
      )}
      {/* AI memory search was merged into Memory chat; old links to 'search' land here too. */}
      {(page === 'chat' || page === 'search') && <ChatPage notify={notify} onRefresh={reload} onNavigate={navigate} />}
      {page === 'benchmark' && <BenchmarkPage />}
      {page === 'add' && <AddMemoryPage notify={notify} onComplete={reload} />}
      {page === 'memories' && <MemoriesPage notify={notify} onOpen={openDetails} onGoAdd={() => setPage('add')} />}
      {page === 'graph' && <GraphPage onOpen={openDetails} />}
      {page === 'detection' && (
        <ConflictsPage
          mode="resolution"
          notify={notify}
          onRefresh={reload}
          onOpen={openDetails}
        />
      )}
      {page === 'resolution' && (
        <ConflictsPage
          mode="resolution"
          notify={notify}
          onRefresh={reload}
          onOpen={openDetails}
        />
      )}
      {page === 'timeline' && <TimelinePage onOpen={openDetails} />}
      {page === 'provenance' && <ProvenancePage onOpen={openDetails} />}
      {page === 'confidence' && <ConfidencePage />}
      {page === 'dependencies' && <DependenciesPage notify={notify} onOpen={openDetails} />}
      {page === 'activity' && <ActivityPage />}
      {page === 'settings' && <SettingsPage notify={notify} />}
      {page === 'health' && <HealthPage />}
      {page === 'help' && (
        <HelpPage
          onNavigate={navigate}
          onStartTour={startTour}
          onResetChecklist={() => {
            updateOnboarding({ checklistDismissed: false, welcomeDismissed: false })
            setPage('overview')
          }}
        />
      )}
        </>
      )}

      {tourOpen && (
        <GuidedTour
          stepIndex={tourStep}
          onStepChange={setTourStep}
          onNavigate={navigate}
          onClose={closeTour}
        />
      )}
    </Layout>
  )
}

export default App
