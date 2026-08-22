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
