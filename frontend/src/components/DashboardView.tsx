import { useCallback, useEffect, useState } from 'react'
import { fetchStats, triggerScan } from '../api'
import { formatTime } from '../format'
import type { ScanReport, Stats } from '../types'

function ErrorBanner({ message }: { message: string }) {
  return <div className="error-banner">加载失败：{message}</div>
}

export function DashboardView({ onOpenTools }: { onOpenTools: () => void }) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [scanning, setScanning] = useState(false)
  const [scanResult, setScanResult] = useState<ScanReport | null>(null)

  const reload = useCallback(() => {
    fetchStats()
      .then((s) => {
        setStats(s)
        setError(null)
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  useEffect(() => {
    reload()
  }, [reload])

  const runScan = async () => {
    setScanning(true)
    setScanResult(null)
    try {
      const report = await triggerScan()
      setScanResult(report)
      reload()
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setScanning(false)
    }
  }

  if (error && !stats) return <ErrorBanner message={error} />
  if (!stats) return <div className="loading">加载中…</div>

  const maxKind = Math.max(1, ...Object.values(stats.by_kind))
  const kinds = Object.entries(stats.by_kind).sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  )

  return (
    <section className="dashboard">
      {error && <ErrorBanner message={error} />}
      <div className="cards">
        <div className="card">
          <div className="card-label">工具总数</div>
          <div className="card-value">{stats.total}</div>
        </div>
        <button type="button" className="card clickable" onClick={onOpenTools}>
          <div className="card-label">从未使用</div>
          <div className="card-value warn">{stats.never_used}</div>
        </button>
        <div className="card">
          <div className="card-label">最近扫描</div>
          <div className="card-value small">{formatTime(stats.last_scan_at)}</div>
        </div>
        <div className="card scan-card">
          <button
            type="button"
            className="btn primary"
            onClick={runScan}
            disabled={scanning}
          >
            {scanning ? '扫描中…' : '立即扫描'}
          </button>
          {scanResult && (
            <div className="scan-note" title={scanResult.skipped.join(', ')}>
              新增/更新 {scanResult.total} 条
              {scanResult.skipped.length > 0 &&
                `（跳过：${scanResult.skipped.join('、')}）`}
            </div>
          )}
        </div>
      </div>

      <h2 className="section-title">按类型分布</h2>
      {kinds.length === 0 ? (
        <p className="empty-hint">
          尚无数据，点击「立即扫描」采集本机工具。
        </p>
      ) : (
        <ul className="kind-bars">
          {kinds.map(([kind, count]) => (
            <li key={kind} className="kind-bar-row">
              <span className="kind-name">{kind}</span>
              <span className="kind-track">
                <span
                  className="kind-fill"
                  style={{ width: `${Math.round((count / maxKind) * 100)}%` }}
                />
              </span>
              <span className="kind-count">{count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
