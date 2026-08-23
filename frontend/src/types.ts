/** 与 spec §3 Agent 契约对齐的前端类型。 */

export interface ToolUsage {
  count: number
  last_used: number
}

export interface Tool {
  id: number
  name: string
  kind: string
  version: string | null
  path: string | null
  origin: string | null
  description: string
  ai_description: string
  usage: ToolUsage | null
}

export interface Envelope<T> {
  items: T[]
  total: number
}

export interface Stats {
  total: number
  by_kind: Record<string, number>
  never_used: number
  last_scan_at: number | null
}

export interface ScanReport {
  counts: Record<string, number>
  skipped: string[]
  total: number
  started_at: number
  finished_at: number
}

export interface DoctorCheck {
  name: string
  ok: boolean
  detail: string
}

export interface UsageEvent {
  id: number
  name: string
  ts: number
}

export interface TrendPoint {
  day: number
  count: number
}

export interface TopUsage {
  name: string
  count: number
  last_used: number
}

export interface UsageStats {
  total_events: number
  today_events: number
  active_7d: number
  never_used: number
  top: TopUsage[]
  trend: TrendPoint[]
}

export interface Provider {
  id: string
  name: string
  base_url: string
  default_model: string
  models: string[]
}

export interface LlmSettings {
  provider: string
  base_url: string
  model: string
  has_key: boolean
  api_key_masked: string | null
  from_env: boolean
}

export interface ConnectionTest {
  ok: boolean
  detail: string
}
