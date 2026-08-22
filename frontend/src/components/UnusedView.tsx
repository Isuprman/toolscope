import { useEffect, useMemo, useState } from 'react'
import { fetchTools } from '../api'
import type { Tool } from '../types'
import { PAGE_SIZE, Pager, ToolTable } from './ToolTable'
import { ToolDrawer } from './ToolDrawer'

/** Unused 快捷视图：90 天未用（含从未使用）的条目。 */
export function UnusedView() {
  const [tools, setTools] = useState<Tool[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState<Tool | null>(null)

  useEffect(() => {
    let alive = true
    fetchTools({ unusedDays: 90 })
      .then((env) => {
        if (!alive) return
        setTools(env.items)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      alive = false
    }
  }, [])

  const pageCount = useMemo(
    () => Math.max(1, Math.ceil((tools?.length ?? 0) / PAGE_SIZE)),
    [tools],
  )
  const pageItems = useMemo(() => {
    const list = tools ?? []
    return list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)
  }, [tools, page])

  return (
    <section className="unused-view">
      <p className="view-hint">
        以下工具 90 天内未被使用（含从未使用），可作为卸载清理候选。
      </p>
      {error && <div className="error-banner">加载失败：{error}</div>}
      {!error && tools === null && <div className="loading">加载中…</div>}
      {!error && tools !== null && tools.length === 0 && (
        <p className="empty-hint">没有 90 天未用的工具，一切都在活跃使用中。</p>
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
