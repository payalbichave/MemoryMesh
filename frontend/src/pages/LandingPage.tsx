import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Check,
  ChevronRight,
  Copy,
  Eye,
  EyeOff,
  GitBranch,
  LoaderCircle,
  X,
} from 'lucide-react'
import { API_URL } from '../lib/api'
import type { AuthProviders } from '../types'

export function LandingPage({
  mode,
  setMode,
  submit,
  onDemoLogin,
  providers,
  busy,
  demoBusy,
  error,
  setError,
}: {
  mode: 'login' | 'register'
  setMode: (v: 'login' | 'register') => void
  submit: (e: FormEvent<HTMLFormElement>) => void
  onDemoLogin: () => void
  providers: AuthProviders | null
  busy: boolean
  demoBusy: boolean
  error: string
  setError: (msg: string) => void
}) {
  const [showPassword, setShowPassword] = useState(false)
  const [showGoogleSetup, setShowGoogleSetup] = useState(false)
  const [copiedUri, setCopiedUri] = useState(false)
  const emailRef = useRef<HTMLInputElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)

  const redirectUri = providers?.google_redirect_uri || `${API_URL}/api/auth/google/callback`

  function focusAuth(targetMode: 'login' | 'register') {
    setMode(targetMode)
    setError('')
    window.setTimeout(() => {
      if (targetMode === 'register') {
        nameRef.current?.focus()
      } else {
        emailRef.current?.focus()
      }
    }, 60)
  }

  function startGoogleLogin() {
    setError('')
    if (!providers?.google_enabled) {
      setShowGoogleSetup(true)
      return
    }
    window.location.href = `${API_URL}/api/auth/google/login`
  }

  function copyRedirect() {
    navigator.clipboard?.writeText(redirectUri).then(() => {
      setCopiedUri(true)
      window.setTimeout(() => setCopiedUri(false), 2000)
    })
  }

  return (
    <div className="signin-page">
      <div className="signin-shell">
        <div className="signin-brand">
          <div className="brand-mark" aria-hidden="true">
            <GitBranch size={18} />
          </div>
          <div>
            <strong>MemoryMesh</strong>
            <span>Conflict-Aware Long-Term AI Memory</span>
          </div>
        </div>

        <section className="auth-column signin-card-wrap">
          <div className="auth-card">
              <div className="auth-header">
                <h2>{mode === 'login' ? 'Sign in to workspace' : 'Create your workspace'}</h2>
                <p>
                  {mode === 'login'
                    ? 'Sign in with Google, email, or explore the evaluation demo.'
                    : 'Start a private, isolated memory workspace.'}
                </p>
              </div>

              <button
                type="button"
                className="button google-button full-width"
                onClick={startGoogleLogin}
                disabled={busy || demoBusy}
              >
                <GoogleMark />
                <span>Continue with Google</span>
              </button>

              <div className="auth-divider">
                <span />
                <span>or with email</span>
                <span />
              </div>

              <form onSubmit={submit}>
                {mode === 'register' && (
                  <label>
                    <span>Display name</span>
                    <input ref={nameRef} name="display_name" placeholder="Alex Morgan" autoComplete="name" />
                  </label>
                )}

                <label>
                  <span>Email address</span>
                  <input
                    ref={emailRef}
                    name="email"
                    type="email"
                    placeholder="you@example.com"
                    required
                    autoComplete="email"
                  />
                </label>

                <label>
                  <span>Password</span>
                  <div className="password-wrap">
                    <input
                      name="password"
                      type={showPassword ? 'text' : 'password'}
                      placeholder="At least 8 characters"
                      minLength={8}
                      required
                      autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    />
                    <button
                      type="button"
                      className="password-toggle"
                      onClick={() => setShowPassword(v => !v)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </label>

                {error && (
                  <div className="form-error" role="alert">
                    {error}
                  </div>
                )}

                <button type="submit" className="button primary auth-submit" disabled={busy || demoBusy}>
                  {busy && <LoaderCircle className="spin" size={15} />}
                  <span>{mode === 'login' ? 'Sign in to MemoryMesh' : 'Create account'}</span>
                  <ChevronRight size={15} />
                </button>
              </form>

              <div className="auth-toggle">
                {mode === 'login' ? (
                  <>
                    New to MemoryMesh?{' '}
                    <button
                      type="button"
                      onClick={() => {
                        setMode('register')
                        setError('')
                      }}
                    >
                      Create an account
                    </button>
                  </>
                ) : (
                  <>
                    Already have an account?{' '}
                    <button
                      type="button"
                      onClick={() => {
                        setMode('login')
                        setError('')
                      }}
                    >
                      Sign in
                    </button>
                  </>
                )}
              </div>

              {providers?.demo_enabled !== false && (
                <div className="demo-box">
                  <button
                    type="button"
                    className="button outline full-width"
                    onClick={onDemoLogin}
                    disabled={busy || demoBusy}
                  >
                    {demoBusy && <LoaderCircle className="spin" size={15} />}
                    <span>Open demo workspace</span>
                    <ChevronRight size={14} />
                  </button>
                </div>
              )}
            </div>
          </section>
      </div>

      {showGoogleSetup && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={e => e.target === e.currentTarget && setShowGoogleSetup(false)}
        >
          <div className="confirm-modal" role="dialog" aria-modal="true" aria-labelledby="google-setup-title">
            <button
              type="button"
              className="modal-close"
              onClick={() => setShowGoogleSetup(false)}
              aria-label="Close"
            >
              <X size={17} />
            </button>
            <span className="mono-id">GOOGLE OAUTH 2.0</span>
            <h2 id="google-setup-title">Connect Google Sign-In</h2>
            <p>
              Real Google Sign-In requires an OAuth Client ID and Secret from Google Cloud Console. Add your
              credentials to <code>backend/.env</code> and restart the backend server:
            </p>

            <div className="oauth-setup-box">
              <div className="oauth-setup-row">
                <small>Authorized redirect URI</small>
                <div className="oauth-copy-row">
                  <code>{redirectUri}</code>
                  <button type="button" className="icon-btn" onClick={copyRedirect} title="Copy URI">
                    {copiedUri ? <Check size={14} /> : <Copy size={14} />}
                  </button>
                </div>
              </div>
              <pre className="oauth-env-snippet">{`GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com\nGOOGLE_CLIENT_SECRET=your-client-secret`}</pre>
            </div>

            <div className="modal-actions">
              <button
                type="button"
                className="button outline"
                onClick={() => {
                  setShowGoogleSetup(false)
                  onDemoLogin()
                }}
              >
                Open demo workspace
              </button>
              <button
                type="button"
                className="button primary"
                onClick={() => {
                  setShowGoogleSetup(false)
                  focusAuth('register')
                }}
              >
                Use email instead
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function GoogleMark() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.51h6.44a5.5 5.5 0 0 1-2.39 3.61v3h3.87c2.26-2.08 3.57-5.15 3.57-8.85Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.09A12 12 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.57.38-2.29V6.62H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.38l4-3.09Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.76c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.62l4 3.09c.95-2.84 3.6-4.95 6.72-4.95Z"
      />
    </svg>
  )
}
