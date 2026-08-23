import { relativeUsage } from '../format'
import type { Tool } from '../types'

export const PAGE_SIZE = 50

/** 工具表格：Tools 与 Unused 两视图共用；点击行打开详情抽屉。 */
export function ToolTable({
  tools,
  onSelect,
}: {
  tools: Tool[]
  onSelect: (tool: Tool) => void
}) {
  return (
    <table className="tool-table">
      <thead>
        <tr>
          <th>名称</th>
          <th>类型</th>
          <th>版本</th>
          <th>路径</th>
          <th className="num">调用次数</th>
          <th>最近使用</th>
        </tr>
      </thead>
      <tbody>
        {tools.map((t) => (
          <tr key={t.id} onClick={() => onSelect(t)} tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && onSelect(t)}>
            <td className="mono strong">{t.name}</td>
            <td>
              <span className={`kind-chip kind-${t.kind}`}>{t.kind}</span>
            </td>
            <td>{t.version ?? '-'}</td>
            <td className="mono path" title={t.path ?? ''}>{t.path ?? '-'}</td>
            <td className="num">{t.usage ? String(t.usage.count) : '-'}</td>
            <td>{relativeUsage(t.usage?.last_used)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** 客户端分页控件（API 返回全量匹配行，浏览器分页）。 */
export function Pager({
  page,
  pageCount,
  onChange,
}: {
  page: number
  pageCount: number
  onChange: (page: number) => void
}) {
  if (pageCount <= 1) return null
  return (
    <div className="pager">
      <button
        type="button"
        className="btn ghost"
        disabled={page === 0}
        onClick={() => onChange(page - 1)}
      >
        上一页
      </button>
      <span className="pager-info">
        第 {page + 1} / {pageCount} 页
      </span>
      <button
        type="button"
        className="btn ghost"
        disabled={page >= pageCount - 1}
        onClick={() => onChange(page + 1)}
      >
        下一页
      </button>
    </div>
  )
}
