import { useEffect, useState } from 'react'
import { fetchToolDetail } from '../api'
import { formatTime, relativeUsage } from '../format'
import type { Tool } from '../types'

/** 右侧详情抽屉：展示 Tool 契约全字段（含 usage 与 ai_description）。 */
export function ToolDrawer({
  tool,
  onClose,
}: {
  tool: Tool
  onClose: () => void
}) {
  const [detail, setDetail] = useState<Tool>(tool)

  useEffect(() => {
    setDetail(tool)
    let alive = true
    fetchToolDetail(tool.id)
      .then((fresh) => {
        if (alive) setDetail(fresh) // 行数据可能过期，静默换最新详情
      })
      .catch(() => {
        /* 拉取失败时保留行数据，抽屉仍可用 */
      })
    return () => {
      alive = false
    }
  }, [tool])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const u = detail.usage

  return (
    <>
      <div className="drawer-mask" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-label={`${detail.name} 详情`}>
        <header className="drawer-head">
          <div>
            <h2 className="drawer-title">{detail.name}</h2>
            <span className={`kind-chip kind-${detail.kind}`}>{detail.kind}</span>
          </div>
          <button type="button" className="btn ghost" onClick={onClose}>
            关闭
          </button>
        </header>

        <dl className="drawer-fields">
          <dt>版本</dt>
          <dd>{detail.version ?? '-'}</dd>
          <dt>路径</dt>
          <dd className="mono">{detail.path ?? '-'}</dd>
          <dt>来源 (origin)</dt>
          <dd className="mono">{detail.origin ?? '-'}</dd>
          <dt>描述</dt>
          <dd>{detail.description || '-'}</dd>
          <dt>能力描述 (ai)</dt>
          <dd>{detail.ai_description || <span className="muted">未生成</span>}</dd>
          <dt>调用次数</dt>
          <dd>{u ? String(u.count) : '从未使用'}</dd>
          <dt>最近使用</dt>
          <dd>
            {u ? `${relativeUsage(u.last_used)}（${formatTime(u.last_used)}）` : '-'}
          </dd>
          <dt>ID</dt>
          <dd className="mono">{String(detail.id)}</dd>
        </dl>
      </aside>
    </>
  )
}
