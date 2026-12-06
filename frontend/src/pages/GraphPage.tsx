import { useEffect, useRef, useState } from 'react'
import cytoscape from 'cytoscape'
import { Maximize2, Network, Search, ZoomIn, ZoomOut } from 'lucide-react'
import { request } from '../lib/api'
import { EmptyState, StatusBadge } from '../components/ui'
import type { Memory } from '../types'

function shortenLabel(text: string, max = 22): string {
  const clean = (text || '').replace(/\s+/g, ' ').trim()
  return clean.length > max ? `${clean.slice(0, max - 1)}…` : clean
}

export function GraphPage({ onOpen }: { onOpen: (m: Memory) => void }) {
  const ref = useRef<HTMLDivElement>(null)
  const cyRef = useRef<cytoscape.Core | null>(null)
  const [query, setQuery] = useState('')
  const [type, setType] = useState('all')
  const [showSources, setShowSources] = useState(true)
  const [layoutMode, setLayoutMode] = useState<'cose' | 'breadthfirst' | 'concentric'>('cose')
  const [count, setCount] = useState({ nodes: 0, edges: 0 })
  const [error, setError] = useState('')
  const [inspected, setInspected] = useState<any>(null)

  useEffect(() => {
    setInspected(null)
    let cy: cytoscape.Core | null = null
    request<any>('/api/graph')
      .then(data => {
        setError('')
        const filteredNodes = data.nodes.filter((n: any) => {
          if (!showSources && (n.type === 'source' || n.type === 'context')) return false
          const matchesQuery = !query || n.label.toLowerCase().includes(query.toLowerCase())
          const matchesType =
            type === 'all' ||
            (type === 'memories'
              ? n.type === 'memory'
              : type === 'entities'
                ? n.type === 'entity'
                : n.type === 'source')
          return matchesQuery && matchesType
        })
        const ids = new Set(filteredNodes.map((n: any) => n.id))
        const filteredEdges = data.edges.filter((e: any) => ids.has(e.source) && ids.has(e.target))
        setCount({ nodes: filteredNodes.length, edges: filteredEdges.length })
        if (!ref.current || filteredNodes.length === 0) {
          cyRef.current = null
          return
        }

        const layoutConfig: any =
          layoutMode === 'cose'
            ? {
                name: 'cose',
                animate: false,
                fit: true,
                padding: 55,
                randomize: true,
                nodeRepulsion: () => 500000,
                idealEdgeLength: () => 185,
                edgeElasticity: () => 80,
                gravity: 0.25,
                numIter: 1000,
                nodeOverlap: 32,
                componentSpacing: 130,
              }
            : layoutMode === 'concentric'
              ? {
                  name: 'concentric',
                  animate: false,
                  fit: true,
                  padding: 55,
                  minNodeSpacing: 65,
                  concentric: (node: any) =>
                    node.data('kind') === 'entity' ? 4 : node.data('kind') === 'memory' ? 3 : 2,
                }
              : {
                  name: 'breadthfirst',
                  animate: false,
                  directed: true,
                  avoidOverlap: true,
                  spacingFactor: 1.9,
                  roots: filteredNodes.filter((n: any) => n.type === 'entity').map((n: any) => n.id),
                  padding: 55,
                }

        cy = cytoscape({
          container: ref.current,
          elements: [
            ...filteredNodes.map((n: any) => ({
              data: {
                id: n.id,
                label: shortenLabel(n.type === 'memory' && n.memory?.value ? n.memory.value : n.label, 22),
                fullLabel: n.label,
                kind: n.type,
                status: n.status,
                memory: n.memory,
              },
            })),
            ...filteredEdges.map((e: any) => ({
              data: {
                id: e.id,
                source: e.source,
                target: e.target,
                label:
                  e.type === 'MEMORY_SUPERSEDES_MEMORY'
                    ? 'supersedes'
                    : e.type === 'MEMORY_CONTRADICTS_MEMORY'
                      ? 'contradicts'
                      : e.type === 'MEMORY_DEPENDS_ON_MEMORY'
                        ? 'depends'
                        : e.type === 'MEMORY_CORROBORATES_MEMORY'
                          ? 'supports'
                          : '',
                relation: e.type,
              },
            })),
          ],
          layout: layoutConfig,
          style: [
            {
              selector: 'node',
              style: {
                'background-color': '#0f766e',
                'background-opacity': 1,
                label: 'data(label)',
                'font-size': 11,
                'font-family': 'Inter, DM Sans, sans-serif',
                color: '#0f172a',
                'font-weight': 600,
                'text-wrap': 'wrap',
                'text-max-width': '110px',
                'text-valign': 'bottom',
                'text-margin-y': 7,
                'text-background-color': '#ffffff',
                'text-background-opacity': 0.94,
                'text-background-padding': '3px',
                width: 24,
                height: 24,
                'border-width': 2,
                'border-color': '#ffffff',
              },
            },
            {
              selector: 'node[kind="entity"]',
              style: {
                'background-color': '#0f172a',
                color: '#0f172a',
                width: 34,
                height: 34,
                'font-size': 12,
                'font-weight': 700,
              },
            },
            {
              selector: 'node[kind="source"]',
              style: {
                'background-color': '#d97706',
                shape: 'round-rectangle',
                width: 20,
                height: 20,
                'font-size': 10.5,
                'text-max-width': '95px',
              },
            },
            {
              selector: 'node[kind="context"]',
              style: {
                'background-color': '#64748b',
                shape: 'diamond',
                width: 20,
                height: 20,
              },
            },
            { selector: 'node[status="historical"]', style: { 'background-color': '#6366f1' } },
            { selector: 'node[status="disputed"]', style: { 'background-color': '#dc2626' } },
            { selector: 'node[status="rejected"]', style: { 'background-color': '#94a3b8' } },
            {
              selector: 'edge',
              style: {
                width: 1.4,
                'line-color': '#cbd5e1',
                'target-arrow-color': '#cbd5e1',
                'target-arrow-shape': 'triangle',
                'curve-style': 'bezier',
                'font-size': 10,
                color: '#334155',
                'font-weight': 600,
                label: 'data(label)',
                'text-background-color': '#ffffff',
                'text-background-opacity': 0.94,
                'text-background-padding': '2px',
              },
            },
            {
              selector: 'edge[relation="MEMORY_SUPERSEDES_MEMORY"]',
              style: { 'line-color': '#6366f1', 'target-arrow-color': '#6366f1', width: 2.2 },
            },
            {
              selector: 'edge[relation="MEMORY_CONTRADICTS_MEMORY"]',
              style: { 'line-color': '#dc2626', 'target-arrow-color': '#dc2626', width: 2.2 },
            },
            {
              selector: 'edge[relation="MEMORY_DEPENDS_ON_MEMORY"]',
              style: {
                'line-color': '#0f766e',
                'target-arrow-color': '#0f766e',
                'line-style': 'dashed',
              },
            },
            {
              selector: ':selected',
              style: { 'border-width': 3, 'border-color': '#0f172a' },
            },
          ],
        })
        cyRef.current = cy

        cy.fit(undefined, 44)
        cy.on('tap', 'node', e => {
          const node = e.target
          node.select()
          cy?.nodes().not(node).unselect()
          const connections = node.connectedEdges().map((edge: any) => {
            const other = edge.source().id() === node.id() ? edge.target() : edge.source()
            return {
              id: other.id(),
              label: other.data('fullLabel') || other.data('label'),
              kind: other.data('kind'),
              status: other.data('status'),
              memory: other.data('memory'),
              relation: edge.data('label') || 'related',
            }
          })
          setInspected({
            id: node.id(),
            label: node.data('fullLabel') || node.data('label'),
            kind: node.data('kind'),
            status: node.data('status'),
            memory: node.data('memory'),
            connections,
          })
        })
      })
      .catch((e: any) => setError(e.message))
    return () => {
      cy?.destroy()
      cyRef.current = null
    }
  }, [query, type, showSources, layoutMode, onOpen])

  function zoomBy(factor: number) {
    const cy = cyRef.current
    if (!cy) return
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } })
  }

  return (
    <div className="graph-layout">
      <div className="toolbar graph-tools">
        <div className="search-field">
          <Search size={15} />
          <input
            placeholder="Find entity, source, or value…"
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
        </div>
        <div className="filter-select">
          <select value={type} onChange={e => setType(e.target.value)} aria-label="Filter node types">
            <option value="all">All node types</option>
            <option value="memories">Memories</option>
            <option value="entities">Entities</option>
            <option value="sources">Sources</option>
          </select>
        </div>
        <div className="filter-select">
          <select
            value={layoutMode}
            onChange={e => setLayoutMode(e.target.value as any)}
            aria-label="Graph layout"
          >
            <option value="cose">Force cluster layout</option>
            <option value="concentric">Concentric layout</option>
            <option value="breadthfirst">Hierarchy layout</option>
          </select>
        </div>
        <button
          type="button"
          className={`button ${showSources ? 'primary' : 'outline'}`}
          onClick={() => setShowSources(v => !v)}
          title="Toggle source and context nodes"
        >
          {showSources ? 'Hide sources' : 'Show sources'}
        </button>
        <div className="graph-zoom-group">
          <button type="button" className="icon-btn" onClick={() => zoomBy(1.25)} aria-label="Zoom in" title="Zoom in">
            <ZoomIn size={16} />
          </button>
          <button type="button" className="icon-btn" onClick={() => zoomBy(0.8)} aria-label="Zoom out" title="Zoom out">
            <ZoomOut size={16} />
          </button>
          <button
            type="button"
            className="button outline"
            onClick={() => cyRef.current?.fit(undefined, 44)}
            title="Fit graph to view"
          >
            <Maximize2 size={14} />
            <span>Fit</span>
          </button>
        </div>
        <span className="result-count tabular">
          {count.nodes} nodes · {count.edges} edges
        </span>
      </div>

      <div className="panel graph-panel">
        <div className="graph-legend">
          <span>
            <i className="entity-node" /> Entity
          </span>
          <span>
            <i className="active-node" /> Active
          </span>
          <span>
            <i className="historical-node" /> Historical
          </span>
          <span>
            <i className="disputed-node" /> Disputed
          </span>
          <span>
            <i className="rejected-node" /> Rejected
          </span>
          {showSources && (
            <>
              <span>
                <i className="source-node" /> Source
              </span>
              <span>
                <i className="context-node" /> Context
              </span>
            </>
          )}
          <small>Scroll to zoom · drag to pan</small>
        </div>

        {error ? (
          <div className="graph-error">{error}</div>
        ) : count.nodes === 0 ? (
          <EmptyState
            icon={Network}
            title="No graph nodes to display"
            text="Add memories or adjust your filter to visualize entity and provenance relationships."
          />
        ) : (
          <div className="cy-graph" ref={ref} aria-label="Interactive memory graph" />
        )}
      </div>

      {inspected ? (
        <div className="panel graph-inspector">
          <div className="graph-inspector-main">
            <div className="graph-inspector-top">
              <span className={`graph-node-kind ${inspected.kind}`}>{inspected.kind}</span>
              <StatusBadge status={inspected.status} />
            </div>
            <h3>{inspected.memory?.statement || inspected.label}</h3>
            {inspected.memory && (
              <dl className="graph-inspector-meta">
                <div>
                  <dt>Value</dt>
                  <dd>{inspected.memory.value}</dd>
                </div>
                <div>
                  <dt>Context</dt>
                  <dd>{inspected.memory.context || 'general'}</dd>
                </div>
                <div>
                  <dt>Confidence</dt>
                  <dd className="tabular">{Math.round(inspected.memory.confidence * 100)}%</dd>
                </div>
                <div>
                  <dt>Source</dt>
                  <dd>{inspected.memory.source?.name || 'Unavailable'}</dd>
                </div>
              </dl>
            )}
          </div>

          <div className="graph-neighbors">
            <strong>Connected nodes</strong>
            {inspected.connections?.length ? (
              inspected.connections.map((neighbor: any) => (
                <button
                  type="button"
                  key={neighbor.id}
                  className="graph-neighbor"
                  onClick={() =>
                    neighbor.memory
                      ? onOpen(neighbor.memory)
                      : setInspected({ ...neighbor, connections: [] })
                  }
                >
                  <span>{neighbor.label}</span>
                  <small>
                    {neighbor.relation} · {neighbor.kind}
                  </small>
                </button>
              ))
            ) : (
              <small>No connected records.</small>
            )}
          </div>
        </div>
      ) : (
        <div className="graph-hint">
          <Network size={14} />
          <span>Click any node to inspect its full statement, provenance, and connected records.</span>
        </div>
      )}
    </div>
  )
}
