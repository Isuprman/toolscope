import { useEffect, useMemo, useState } from 'react'
import { fetchTools } from '../api'
import type { Tool } from '../types'
import { Skeleton } from './Skeleton'
import { PAGE_SIZE, Pager, ToolTable } from './ToolTable'

/** 未使用：90 天未用（含从未使用）的清理候选，独立页签。 */
export function UnusedView({
  onSelect,
}: {
  onSelect: (tool: Tool) => void
}) {
  const [tools, setTools] = useState<Tool[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState(0)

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
      <div className="unused-head">
        <div className="unused-count">
          {tools === null ? '…' : tools.length}
        </div>
        <div>
          <h2 className="panel-title">90 天未使用的工具</h2>
          <p className="view-hint">
            含从未使用的条目，可作为卸载清理候选。钩子只记录交互执行的命令，
            被其他程序间接调用的工具不会留下记录，清理前请自行确认。
          </p>
        </div>
      </div>

      {error && <div className="error-banner">加载失败：{error}</div>}
      {!error && tools === null && <Skeleton lines={6} />}
      {!error && tools !== null && tools.length === 0 && (
        <p className="empty-hint">没有 90 天未用的工具，一切都在活跃使用中。</p>
      )}
      {pageItems.length > 0 && (
        <>
          <ToolTable tools={pageItems} onSelect={onSelect} />
          <Pager page={page} pageCount={pageCount} onChange={setPage} />
        </>
      )}
    </section>
  )
}
