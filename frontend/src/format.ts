/** 时间展示辅助：API 时间戳均为秒。 */

const DAY_SECONDS = 86400

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** 绝对时间：2026-08-22 14:30；空值显示 —。 */
export function formatTime(ts: number | null | undefined): string {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}`
  )
}

/** 相对用法：今天 / 昨天 / N 天前 / 从未使用。 */
export function relativeUsage(ts: number | null | undefined): string {
  if (!ts) return '从未使用'
  const days = Math.floor((Date.now() / 1000 - ts) / DAY_SECONDS)
  if (days <= 0) return '今天'
  if (days === 1) return '昨天'
  return `${days} 天前`
}
