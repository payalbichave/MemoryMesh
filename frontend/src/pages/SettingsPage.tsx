import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Check, GitBranch, LoaderCircle, Plus, X } from 'lucide-react'
import { post, request } from '../lib/api'
import { EmptyState, LoadingState } from '../components/ui'
import type { NotifyFn } from '../types'

const AUTH_LABELS: Record<string, string> = {
  google: 'Google OAuth 2.0',
  local: 'Email & password',
  demo: 'Demonstration workspace',
}

export function SettingsPage({ notify }: { notify: NotifyFn }) {
  const [data, setData] = useState<any>(null)
  const [name, setName] = useState('')
  const [aliasData, setAliasData] = useState<any>({ items: [], entities: [] })
  const [canonical, setCanonical] = useState('')
  const [aliasName, setAliasName] = useState('')
  const [loading, setLoading] = useState(true)
  const [aliasBusy, setAliasBusy] = useState(false)

  useEffect(() => {
    Promise.all([request<any>('/api/settings'), request<any>('/api/entity-aliases')])
      .then(([settings, aliases]) => {
        setData(settings)
        setName(settings.display_name || '')
        setAliasData(aliases)
        setCanonical(aliases.entities[0]?.entity || '')
      })
      .finally(() => setLoading(false))
  }, [])

  async function save() {
    try {
      await request('/api/settings', { method: 'PUT', body: JSON.stringify({ display_name: name }) })
      notify('Settings saved.')
    } catch (e: any) {
      notify(e.message, 'error')
    }
  }

  async function refreshAliases() {
    const result = await request<any>('/api/entity-aliases')
    setAliasData(result)
  }

  async function addAlias(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAliasBusy(true)
    try {
      await post('/api/entity-aliases', { canonical_entity: canonical, alias: aliasName })
      setAliasName('')
      await refreshAliases()
      notify(`Alias added for ${canonical}.`)
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setAliasBusy(false)
    }
  }

  async function removeAlias(item: any) {
    if (
      !window.confirm(
        `Remove "${item.alias}" as an alias for ${item.canonical_entity}? Stored memories will remain unchanged.`
      )
    ) {
      return
    }
    try {
      await request(`/api/entity-aliases/${item.id}`, { method: 'DELETE' })
      await refreshAliases()
      notify('Entity alias removed.')
    } catch (e: any) {
      notify(e.message, 'error')
    }
  }

  if (loading) return <LoadingState label="Loading settings…" />

  return (
    <div className="settings-layout">
      <section className="panel settings-card">
        <div className="panel-head">
          <div>
            <h2>Profile</h2>
            <p>Workspace display name, email, and sign-in method</p>
          </div>
          <span className="status-tag neutral">
            {AUTH_LABELS[data?.auth_provider || 'local'] || data?.auth_provider}
          </span>
        </div>

        <div className="settings-fields">
          <label>
            <span>Display name</span>
            <input value={name} maxLength={120} onChange={e => setName(e.target.value)} />
          </label>
          <label>
            <span>Email address</span>
            <input value={data?.email || ''} readOnly aria-describedby="email-note" />
            <small id="email-note" className="field-note">Your sign-in email can't be changed here.</small>
          </label>
        </div>

        <button type="button" className="button primary" onClick={save}>
          Save profile
        </button>
      </section>

      <section className="panel settings-card">
        <div className="panel-head">
          <div>
            <h2>Processing & authentication</h2>
            <p>Active rule engine and external provider configuration</p>
          </div>
        </div>

        <div className="setting-rows">
          <div className="setting-row">
            <div>
              <span>Memory decision engine</span>
              <strong>Deterministic rules</strong>
            </div>
            <span className="status-tag good">Available</span>
          </div>

          <div className="setting-row">
            <div>
              <span>Google OAuth 2.0</span>
              <strong>{data?.google_oauth_configured ? 'Configured' : 'Not configured'}</strong>
            </div>
            <span className={`status-tag ${data?.google_oauth_configured ? 'good' : 'neutral'}`}>
              {data?.google_oauth_configured ? 'Enabled' : 'Setup required'}
            </span>
          </div>

          <div className="setting-row">
            <div>
              <span>OpenAI refinement</span>
              <strong>{data?.ai_provider_configured ? 'Configured' : 'Not configured'}</strong>
            </div>
            <span className={`status-tag ${data?.ai_provider_configured ? 'good' : 'neutral'}`}>
              {data?.ai_provider_configured ? 'Connected' : 'Optional'}
            </span>
          </div>

          <div className="setting-row">
            <div>
              <span>Embedding model</span>
              <strong>{data?.embedding_model}</strong>
            </div>
            <span className="status-tag neutral">Configured</span>
          </div>
        </div>

        <p className="settings-note">
          Extraction, conflict detection, and structured retrieval run deterministically without external AI credentials.
        </p>
      </section>

      <section className="panel settings-card aliases-card">
        <div className="panel-head">
          <div>
            <h2>Entity aliases</h2>
            <p>Map alternate names to a canonical entity without merging unrelated records.</p>
          </div>
        </div>

        <form className="alias-form" onSubmit={addAlias}>
          <label>
            <span>Canonical entity</span>
            <select
              value={canonical}
              onChange={e => setCanonical(e.target.value)}
              required
              disabled={!aliasData.entities.length}
            >
              {aliasData.entities.map((entity: any) => (
                <option key={entity.entity} value={entity.entity}>
                  {entity.entity} - {entity.memory_count} memories
                </option>
              ))}
            </select>
          </label>

          <label>
            <span>Alternate name</span>
            <input
              value={aliasName}
              maxLength={255}
              onChange={e => setAliasName(e.target.value)}
              placeholder="e.g. Srv-A"
              required
            />
          </label>

          <button
            className="button primary"
            type="submit"
            disabled={aliasBusy || !aliasData.entities.length}
          >
            {aliasBusy ? <LoaderCircle className="spin" size={14} /> : <Plus size={14} />}
            <span>Add alias</span>
          </button>
        </form>

        <p className="alias-note">
          Aliases apply to incoming facts and search queries. Existing records are never rewritten, and names that already own separate memories cannot be merged.
        </p>

        <div className="alias-list">
          {aliasData.items.length ? (
            aliasData.items.map((item: any) => (
              <div className="alias-row" key={item.id}>
                <div>
                  <strong>{item.alias}</strong>
                  <small>Alias for {item.canonical_entity}</small>
                </div>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Remove alias ${item.alias}`}
                  title="Remove alias"
                  onClick={() => removeAlias(item)}
                >
                  <X size={14} />
                </button>
              </div>
            ))
          ) : (
            <EmptyState
              icon={GitBranch}
              title="No entity aliases"
              text="Add an alternate name above to resolve future statements to an existing entity."
            />
          )}
        </div>
      </section>

      <section className="panel settings-card aliases-card">
        <div className="panel-head">
          <div>
            <h2>Isolation & security</h2>
            <p>Account boundaries enforced by the backend</p>
          </div>
        </div>
        <div className="privacy-points">
          <span>
            <Check size={14} /> User-scoped database queries
          </span>
          <span>
            <Check size={14} /> PBKDF2-SHA256 password hashing & JWT sessions
          </span>
          <span>
            <Check size={14} /> Parameterized SQLAlchemy queries
          </span>
          <span>
            <Check size={14} /> Demo workspace isolated from personal accounts
          </span>
        </div>
      </section>
    </div>
  )
}
