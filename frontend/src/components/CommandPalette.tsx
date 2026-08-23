import { useEffect, useMemo, useRef, useState } from 'react'
import { fetchTools, triggerScan } from '../api'
import { useDebouncedValue } from '../useDebouncedValue'
import { NAV, type ViewName } from '../App'
import type { Tool } from '../types'

type Item =
  | { type: 'tool'; tool: Tool }
  | { type: 'page'; key: ViewName; label: string }
  | { type: 'action'; id: 'scan' | 'export'; label: string; hint: string }

const ACTIONS: Array<Extract<Item, { type: 'action' }>> = [
  { type: 'action', id: 'scan', label: '立即扫描', hint: '采集六来源并入库' },
  { type: 'action', id: 'export', label: '导出 Brewfile', hint: '下载 Homebrew 环境清单' },
]

/** ⌘K 命令面板：能力搜索直达工具详情、页面跳转、全局动作。 */
export function CommandPalette({
  onClose,
  onNavigate,
  onOpenTool,
}: {
  onClose: () => void
  onNavigate: (view: ViewName) => void
  onOpenTool: (tool: Tool) => void
}) {
  const [q, setQ] = useState('')
  const dq = useDebouncedValue(q, 200)
  const [tools, setTools] = useState<Tool[] | null>(null)
  const [index, setIndex] = useState(0)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!dq.trim()) {
      setTools(null)
      return
    }
    let alive = true
    fetchTools({ q: dq })
      .then((env) => {
        if (alive) setTools(env.items.slice(0, 8))
      })
      .catch(() => {
        if (alive) setTools([])
      })
    return () => {
      alive = false
    }
  }, [dq])

  const items = useMemo<Item[]>(() => {
    const query = q.trim().toLowerCase()
    const pages: Item[] = NAV
      .filter((n) => !query || n.label.toLowerCase().includes(query))
      .map((n) => ({ type: 'page', key: n.key, label: n.label }))
    const actions: Item[] = ACTIONS.filter(
      (a) => !query || a.label.toLowerCase().includes(query),
    )
    const toolItems: Item[] = query && tools !== null
      ? tools.map((t) => ({ type: 'tool', tool: t }))
      : []
    return [...toolItems, ...pages, ...actions]
  }, [q, tools])

  useEffect(() => {
    setIndex(0)
  }, [items.length])

  const run = async (item: Item | undefined) => {
    if (!item || busy) return
    if (item.type === 'tool') {
      onOpenTool(item.tool)
      onClose()
      return
    }
    if (item.type === 'page') {
      onNavigate(item.key)
      onClose()
      return
    }
    if (item.id === 'export') {
      const a = document.createElement('a')
      a.href = '/api/export'
      a.click()
      onClose()
      return
    }
    // 立即扫描
    setBusy(true)
    setStatus('扫描中…')
    try {
      const report = await triggerScan()
      setStatus(`扫描完成，新增/更新 ${report.total} 条`)
      setBusy(false)
      onNavigate('dashboard')
      onClose()
    } catch (e: unknown) {
      setStatus(`扫描失败：${e instanceof Error ? e.message : String(e)}`)
      setBusy(false)
    }
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setIndex((i) => Math.min(i + 1, items.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setIndex((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      run(items[index])
    } else if (e.key === 'Escape') {
      onClose()
    }
  }

  // 分组标题：工具结果 / 页面 / 动作
  let lastType: Item['type'] | null = null
  const sectionTitle: Record<Item['type'], string> = {
    tool: '工具',
    page: '页面',
    action: '动作',
  }

  return (
    <div className="palette-mask" onClick={onClose}>
      <div
        className="palette"
        role="dialog"
        aria-label="命令面板"
        onClick={(e) => e.stopPropagation()}
      >
        <input
          className="palette-input"
          autoFocus
          placeholder="搜索能力、工具、页面…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <div className="palette-list" ref={listRef}>
          {items.length === 0 && (
            <div className="palette-empty">
              {q ? `没有匹配「${q}」的结果` : '无可用项'}
            </div>
          )}
          {items.map((item, i) => {
            const header = item.type !== lastType
              ? sectionTitle[item.type]
              : null
            lastType = item.type
            return (
              <div key={i}>
                {header && <div className="palette-section">{header}</div>}
                <button
                  type="button"
                  className={`palette-item${i === index ? ' active' : ''}`}
                  onMouseEnter={() => setIndex(i)}
                  onClick={() => run(item)}
                >
                  {item.type === 'tool' && (
                    <>
                      <span className="mono strong">{item.tool.name}</span>
                      <span className="palette-sub">
                        {item.tool.ai_description || item.tool.description || item.tool.kind}
                      </span>
                    </>
                  )}
                  {item.type === 'page' && <span>{item.label}</span>}
                  {item.type === 'action' && (
                    <>
                      <span>{item.label}</span>
                      <span className="palette-sub">{item.hint}</span>
                    </>
                  )}
                </button>
              </div>
            )
          })}
        </div>
        <div className="palette-foot">
          {status ?? (
            <span className="muted">↑↓ 选择 · Enter 执行 · Esc 关闭</span>
          )}
        </div>
      </div>
    </div>
  )
}
