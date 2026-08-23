import { useEffect, useState } from 'react'
import { fetchHookSnippet, fetchUsageLog, fetchUsageStats } from '../api'
import { formatTime, relativeUsage } from '../format'
import type { UsageEvent, UsageStats } from '../types'
import { Skeleton } from './Skeleton'

/** 短日期：M月D日（趋势条 tooltip 用）。 */
function dayLabel(ts: number): string {
  const d = new Date(ts * 1000)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

/** 使用统计：概览卡一行，下方左右分栏（排行 | 趋势+最近事件），钩子指引收尾。 */
export function UsageStatsView() {
  const [stats, setStats] = useState<UsageStats | null>(null)
  const [events, setEvents] = useState<UsageEvent[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [snippet, setSnippet] = useState<string | null>(null)
  const [snippetOpen, setSnippetOpen] = useState(false)
  const [snippetError, setSnippetError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let alive = true
    Promise.all([fetchUsageStats(), fetchUsageLog()])
      .then(([s, env]) => {
        if (!alive) return
        setStats(s)
        setEvents(env.items)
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

  const toggleSnippet = async () => {
    const next = !snippetOpen
    setSnippetOpen(next)
    if (next && snippet === null && !snippetError) {
      try {
        setSnippet(await fetchHookSnippet())
      } catch (e: unknown) {
        setSnippetError(e instanceof Error ? e.message : String(e))
      }
    }
    setCopied(false)
  }

  const copySnippet = async () => {
    if (!snippet) return
    await navigator.clipboard.writeText(snippet)
    setCopied(true)
  }

  if (error) return <div className="error-banner">加载失败：{error}</div>
  if (!stats) return <Skeleton lines={6} />

  const maxTrend = Math.max(1, ...stats.trend.map((t) => t.count))

  return (
    <section className="usage-stats-view">
      {stats.total_events === 0 ? (
        <div className="card usage-empty-card">
          <h2 className="panel-title">还没有使用数据</h2>
          <p className="view-hint">
            使用统计基于 zsh 钩子记录的命令事件。安装钩子后，
            新终端里的每条命令都会汇入这里。
          </p>
        </div>
      ) : (
        <>
          <div className="stat-strip">
            <div className="card stat-cell">
              <div className="card-label">事件总数</div>
              <div className="card-value">{stats.total_events}</div>
            </div>
            <div className="card stat-cell">
              <div className="card-label">今日执行</div>
              <div className="card-value">{stats.today_events}</div>
            </div>
            <div className="card stat-cell">
              <div className="card-label">7 天活跃工具</div>
              <div className="card-value">{stats.active_7d}</div>
            </div>
            <div className="card stat-cell">
              <div className="card-label">从未使用</div>
              <div className="card-value warn">{stats.never_used}</div>
            </div>
          </div>

          <div className="usage-split">
            <div className="card usage-rank">
              <h2 className="panel-title">使用排行 Top {stats.top.length}</h2>
              <table className="tool-table usage-rank-table">
                <thead>
                  <tr>
                    <th className="num">#</th>
                    <th>命令</th>
                    <th className="num">次数</th>
                    <th className="num">最近使用</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.top.map((t, i) => (
                    <tr key={t.name}>
                      <td className="num muted">{i + 1}</td>
                      <td className="mono">{t.name}</td>
                      <td className="num strong">{t.count}</td>
                      <td className="num">{relativeUsage(t.last_used)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="usage-side">
              <div className="card">
                <h2 className="panel-title">最近 30 天</h2>
                <div className="trend-chart">
                  {stats.trend.map((t) => (
                    <span
                      key={t.day}
                      className={`trend-bar${t.count === 0 ? ' zero' : ''}`}
                      style={{ height: `${Math.round((t.count / maxTrend) * 100)}%` }}
                      title={`${dayLabel(t.day)}：${t.count} 次`}
                    />
                  ))}
                </div>
                <div className="trend-labels">
                  <span>{dayLabel(stats.trend[0]?.day ?? 0)}</span>
                  <span>今天</span>
                </div>
              </div>

              <div className="card usage-recent">
                <h2 className="panel-title">最近事件</h2>
                {events !== null && events.length > 0 ? (
                  <div className="recent-scroll">
                    <table className="tool-table usage-table">
                      <tbody>
                        {events.map((ev) => (
                          <tr key={ev.id}>
                            <td className="mono">{ev.name}</td>
                            <td className="num">{formatTime(ev.ts)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="empty-hint">暂无事件。</p>
                )}
              </div>
            </div>
          </div>
        </>
      )}

      <div className="card usage-hook">
        <h2 className="panel-title">使用度钩子</h2>
        <p className="view-hint">
          推荐直接在终端运行{' '}
          <code className="mono">toolscope hook-install</code>
          （幂等）；也可以复制下方片段手动粘贴进 ~/.zshrc。
        </p>
        <button type="button" className="btn" onClick={toggleSnippet}>
          {snippetOpen ? '收起钩子片段' : '查看钩子片段'}
        </button>
        {snippetOpen && (
          <div className="snippet-box">
            {snippetError && (
              <div className="error-banner">加载失败：{snippetError}</div>
            )}
            {snippet !== null && (
              <>
                <button type="button" className="btn ghost" onClick={copySnippet}>
                  {copied ? '已复制' : '复制'}
                </button>
                <pre className="snippet">{snippet}</pre>
              </>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
