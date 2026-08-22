import { useEffect, useMemo, useState } from 'react'
import { fetchStats, fetchTools } from '../api'
import { useDebouncedValue } from '../useDebouncedValue'
import type { Tool } from '../types'
import { PAGE_SIZE, Pager, ToolTable } from './ToolTable'
import { ToolDrawer } from './ToolDrawer'

/** spec 锁定的 kind 全集；tab 顺序固定，无数据的类型不显示。 */
const KIND_ORDER = [
  'app', 'formula', 'cask', 'binary', 'npm', 'pipx', 'uv', 'cargo',
] as const

export function ToolsView() {
  const [input, setInput] = useState('')
  const q = useDebouncedValue(input, 300) // AC：300ms 防抖后才发请求
  const [kind, setKind] = useState<string>('')
  const [sort, setSort] = useState<'name' | 'recent'>('name')
  const [page, setPage] = useState(0)
  const [tools, setTools] = useState<Tool[] | null>(null)
  const [total, setTotal] = useState(0)
  const [kindsPresent, setKindsPresent] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<Tool | null>(null)

  // tab 标签来自 /api/stats 的 by_kind（一次性）
  useEffect(() => {
    fetchStats()
      .then((s) => {
        setKindsPresent(
          KIND_ORDER.filter((k) => (s.by_kind[k] ?? 0) > 0),
        )
      })
      .catch(() => setKindsPresent([])) // stats 失败不阻塞列表
  }, [])

  useEffect(() => {
    setPage(0)
    let alive = true
    fetchTools({ q: q || undefined, kind: kind || undefined, sort })
      .then((env) => {
        if (!alive) return
        setTools(env.items)
        setTotal(env.total)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      alive = false
    }
  }, [q, kind, sort])

  const pageCount = useMemo(
    () => Math.max(1, Math.ceil(total / PAGE_SIZE)),
    [total],
  )
  const pageItems = useMemo(() => {
    const list = tools ?? []
    return list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)
  }, [tools, page])

  return (
    <section className="tools-view">
      <div className="toolbar">
        <input
          className="search"
          type="search"
          placeholder="搜索名称 / 描述 / 能力描述…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          aria-label="搜索工具"
        />
        <select
          className="select"
          value={sort}
          onChange={(e) => setSort(e.target.value === 'recent' ? 'recent' : 'name')}
          aria-label="排序方式"
        >
          <option value="name">按名称</option>
          <option value="recent">最近更新</option>
        </select>
      </div>

      <div className="kind-tabs" role="tablist" aria-label="类型筛选">
        <button
          type="button"
          role="tab"
          aria-selected={kind === ''}
          className={`tab${kind === '' ? ' active' : ''}`}
          onClick={() => setKind('')}
        >
          全部
        </button>
        {kindsPresent.map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={kind === k}
            className={`tab${kind === k ? ' active' : ''}`}
            onClick={() => setKind(k)}
          >
            {k}
          </button>
        ))}
      </div>

      {error && <div className="error-banner">加载失败：{error}</div>}
      {!error && tools === null && <div className="loading">加载中…</div>}
      {!error && tools !== null && total === 0 && (
        <p className="empty-hint">
          {q ? `没有匹配「${q}」的工具。` : '尚无数据，请先到总览页扫描。'}
        </p>
      )}

      {pageItems.length > 0 && (
        <>
          <ToolTable tools={pageItems} onSelect={setSelected} />
          <Pager page={page} pageCount={pageCount} onChange={setPage} />
        </>
      )}

      {selected && <ToolDrawer tool={selected} onClose={() => setSelected(null)} />}
    </section>
  )
}
