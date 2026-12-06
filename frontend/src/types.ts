export type OnboardingState = {
  tourCompleted?: boolean
  welcomeDismissed?: boolean
  checklistDismissed?: boolean
  viewedMemories?: boolean
  triedSearch?: boolean
}

export type User = {
  id: number
  email: string
  display_name: string
  auth_provider?: string
  is_demo?: boolean
  settings?: Record<string, any>
}

export type AuthProviders = {
  google_enabled: boolean
  google_redirect_uri: string
  email_enabled: boolean
  demo_enabled: boolean
}

export type Source = {
  id?: number
  source_type?: string
  name?: string
  reference?: string | null
  author?: string | null
  reliability?: number
  recorded_at?: string
}

export type Memory = {
  id: number
  entity: string
  entity_type?: string
  attribute: string
  value: string
  normalized_value?: string
  statement: string
  context: string
  status: string
  confidence: number
  confidence_factors: Record<string, any>
  extraction_method?: string
  source_id?: number
  source?: Source | null
  valid_from?: string | null
  valid_from_inferred?: boolean
  valid_to?: string | null
  recorded_at: string
  superseded_at?: string | null
  superseded_by_id?: number | null
  verification_status?: string
  supporting_text?: string
  document_location?: string | null
  metadata?: Record<string, any>
}

export type Stats = {
  total_memories: number
  active_memories: number
  historical_memories: number
  superseded_memories: number
  pending_conflicts: number
  resolved_conflicts: number
  rejected_memories: number
  source_count: number
  average_confidence: number
  activity_by_day: { date: string; count: number }[]
  recent_activity: any[]
  status_breakdown: Record<string, number>
}

export type Page =
  | 'overview'
  | 'chat'
  | 'benchmark'
  | 'add'
  | 'memories'
  | 'graph'
  | 'detection'
  | 'resolution'
  | 'timeline'
  | 'provenance'
  | 'confidence'
  | 'dependencies'
  | 'search'
  | 'activity'
  | 'settings'
  | 'health'
  | 'help'

export type NotifyFn = (message: string, kind?: 'success' | 'error') => void
