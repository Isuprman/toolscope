/** 骨架屏：形状贴合最终布局的加载占位（避免通用转圈）。 */
export function Skeleton({
  className = '',
  lines = 6,
}: {
  className?: string
  lines?: number
}) {
  return (
    <div
      className={`skeleton ${className}`.trim()}
      role="status"
      aria-label="加载中"
    >
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="skeleton-line" />
      ))}
    </div>
  )
}
