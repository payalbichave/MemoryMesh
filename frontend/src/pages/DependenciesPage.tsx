import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Link2, Plus, X } from 'lucide-react'
import { post, request } from '../lib/api'
import { EmptyState, InfoTooltip, SectionHeader, StatusBadge } from '../components/ui'
import type { Memory, NotifyFn } from '../types'

export function DependenciesPage({
  notify,
  onOpen,
}: {
  notify: NotifyFn
  onOpen: (m: Memory) => void
}) {
  const [memories, setMemories] = useState<Memory[]>([])
  const [items, setItems] = useState<any[]>([])
  const [parent, setParent] = useState('')
  const [dependent, setDependent] = useState('')
  const [relationship, setRelationship] = useState('depends on')

  const load = useCallback(() => {
    request<any>('/api/memories?page_size=200').then(r => setMemories(r.items))
    request<any>('/api/dependencies').then(r => setItems(r.items))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function add(e: FormEvent) {
    e.preventDefault()
    try {
      await post('/api/dependencies', {
        parent_memory_id: Number(parent),
        dependent_memory_id: Number(dependent),
        relationship,
      })
      notify('Dependency relationship added.')
      setParent('')
      setDependent('')
      load()
    } catch (err: any) {
      notify(err.message, 'error')
    }
  }

  async function remove(id: number) {
    try {
      await request(`/api/dependencies/${id}`, { method: 'DELETE' })
      notify('Dependency removed.')
      load()
    } catch (err: any) {
      notify(err.message, 'error')
    }
  }

  async function revalidate(id: number) {
    const note = window.prompt('How was this dependency checked?')
    if (!note?.trim()) return
    try {
      await post(`/api/dependencies/${id}/revalidate`, { note })
      notify('Dependency marked as verified.')
      load()
    } catch (err: any) {
      notify(err.message, 'error')
    }
  }

  return (
    <>
      <section className="panel dependency-form">
        <div className="panel-head">
          <div>
            <h2 className="label-with-tip">
              Link dependent memories
              <InfoTooltip text="When a parent fact is replaced, linked dependent facts automatically turn 'revalidate' until you confirm they still hold." />
            </h2>
            <p>When a parent fact is superseded, dependent records are flagged for revalidation.</p>
          </div>
        </div>

        <form onSubmit={add} className="dependency-fields">
          <label>
            <span>Parent memory</span>
            <select required value={parent} onChange={e => setParent(e.target.value)}>
              <option value="">Select a memory…</option>
              {memories.map(m => (
                <option key={m.id} value={m.id}>
                  #{m.id} · {m.entity}: {m.attribute} = {m.value}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span>Dependent memory</span>
            <select required value={dependent} onChange={e => setDependent(e.target.value)}>
              <option value="">Select a memory…</option>
              {memories.map(m => (
                <option key={m.id} value={m.id}>
                  #{m.id} · {m.entity}: {m.attribute} = {m.value}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span>Relationship</span>
            <input
              value={relationship}
              onChange={e => setRelationship(e.target.value)}
              placeholder="e.g. compatibility depends on"
            />
          </label>

          <button type="submit" className="button primary" disabled={!parent || !dependent}>
            <Plus size={15} />
            <span>Add dependency</span>
          </button>
        </form>
      </section>

      <SectionHeader
        title="Dependency map"
        description="Flagged records remain marked for revalidation until reviewed."
        action={<span className="result-count tabular">{items.length} {items.length === 1 ? 'link' : 'links'}</span>}
      />

      <div className="dependency-list">
        {items.length ? (
          items.map(d => (
            <div className="panel dependency-row" key={d.id}>
              <button type="button" className="dep-memory" onClick={() => onOpen(d.parent)}>
                <span className="dep-label">PARENT</span>
                <strong>
                  {d.parent?.entity}: {d.parent?.value}
                </strong>
                <small className="tabular">
                  #{d.parent?.id} · {d.parent?.attribute}
                </small>
              </button>

              <div className="dep-connector">
                <span className="dep-rel-text">{d.relationship}</span>
                <ArrowRight size={15} className="muted-icon" />
                <StatusBadge status={d.status} />
                {d.status === 'revalidate' && (
                  <button type="button" className="text-button" onClick={() => revalidate(d.id)}>
                    Mark checked
                  </button>
                )}
              </div>

              <button type="button" className="dep-memory" onClick={() => onOpen(d.dependent)}>
                <span className="dep-label">DEPENDENT</span>
                <strong>
                  {d.dependent?.entity}: {d.dependent?.value}
                </strong>
                <small className="tabular">
                  #{d.dependent?.id} · {d.dependent?.attribute}
                </small>
              </button>

              <button
                type="button"
                className="icon-btn"
                onClick={() => remove(d.id)}
                title="Remove dependency"
                aria-label="Remove dependency"
              >
                <X size={15} />
              </button>
            </div>
          ))
        ) : (
          <div className="panel">
            <EmptyState
              icon={Link2}
              title="No dependencies yet"
              text="Link two memories above to track downstream revalidation."
            />
          </div>
        )}
      </div>
    </>
  )
}
