import type {
  ConnectionTest,
  DoctorCheck,
  Envelope,
  LlmSettings,
  Provider,
  ScanReport,
  Stats,
  Tool,
  UsageEvent,
  UsageStats,
} from './types'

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

export async function fetchDoctor(): Promise<Envelope<DoctorCheck>> {
  return getJson<Envelope<DoctorCheck>>('/api/doctor')
}

export async function fetchHookSnippet(): Promise<string> {
  const body = await getJson<{ snippet: string }>('/api/hook/snippet')
  return body.snippet
}

export async function fetchUsageLog(limit = 200): Promise<Envelope<UsageEvent>> {
  return getJson<Envelope<UsageEvent>>(`/api/usage/log?limit=${limit}`)
}

export async function fetchUsageStats(): Promise<UsageStats> {
  return getJson<UsageStats>('/api/usage/stats')
}

// ---------- LLM 设置（与 CLI toolscope config 同源） ----------

export async function fetchSettings(): Promise<LlmSettings> {
  return getJson<LlmSettings>('/api/settings')
}

export async function fetchProviders(): Promise<Envelope<Provider>> {
  return getJson<Envelope<Provider>>('/api/settings/providers')
}

export interface SettingsUpdate {
  provider?: string
  base_url?: string
  model?: string
  api_key?: string
}

export async function saveSettings(body: SettingsUpdate): Promise<LlmSettings> {
  const res = await fetch('/api/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const detail = await res.text().catch(() => '')
    throw new Error(`保存失败：HTTP ${res.status} ${detail}`)
  }
  return (await res.json()) as LlmSettings
}

export async function testConnection(): Promise<ConnectionTest> {
  const res = await fetch('/api/settings/test', { method: 'POST' })
  if (!res.ok) throw new Error(`测试失败：HTTP ${res.status}`)
  return (await res.json()) as ConnectionTest
}
