import type { Envelope, ScanReport, Stats, Tool } from './types'

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`GET ${url} 失败：HTTP ${res.status}`)
  return (await res.json()) as T
}

export async function fetchStats(): Promise<Stats> {
  return getJson<Stats>('/api/stats')
}

export interface ToolsQuery {
  q?: string
  kind?: string
  unusedDays?: number
  sort?: 'name' | 'recent'
}

export async function fetchTools(
  query: ToolsQuery = {},
): Promise<Envelope<Tool>> {
  const params = new URLSearchParams()
  if (query.q) params.set('q', query.q)
  if (query.kind) params.set('kind', query.kind)
  if (query.unusedDays !== undefined) {
    params.set('unused_days', String(query.unusedDays))
  }
  if (query.sort) params.set('sort', query.sort)
  const qs = params.toString()
  return getJson<Envelope<Tool>>(`/api/tools${qs ? `?${qs}` : ''}`)
}

/** 行数据可能过期（usage 变化），打开抽屉时按 id 拉取最新详情。 */
export async function fetchToolDetail(id: number): Promise<Tool> {
  return getJson<Tool>(`/api/tools/${id}`)
}

export async function triggerScan(): Promise<ScanReport> {
  const res = await fetch('/api/scan', { method: 'POST' })
  if (!res.ok) throw new Error(`扫描失败：HTTP ${res.status}`)
  return (await res.json()) as ScanReport
}
