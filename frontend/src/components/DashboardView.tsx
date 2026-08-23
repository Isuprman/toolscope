import { useCallback, useEffect, useState } from 'react'
import { fetchDoctor, fetchStats, triggerScan } from '../api'
import { formatTime } from '../format'
import type { DoctorCheck, ScanReport, Stats } from '../types'
import { Skeleton } from './Skeleton'

function ErrorBanner({ message }: { message: string }) {
  return <div className="error-banner">加载失败：{message}</div>
}

/** 总览：Bento 网格。左上是「总数 + 扫描」主卡，右侧两小卡，
 *  下方「类型分布 + 体检/导出」两栏。 */
export function DashboardView({
  onOpenTools,
  onOpenUnused,
}: {
  onOpenTools: () => void
  onOpenUnused: () => void
}) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [scanning, setScanning] = useState(false)
  const [scanResult, setScanResult] = useState<ScanReport | null>(null)
  const [checks, setChecks] = useState<DoctorCheck[] | null>(null)
  const [doctorError, setDoctorError] = useState<string | null>(null)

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

  const reloadDoctor = useCallback(() => {
    fetchDoctor()
      .then((env) => {
        setChecks(env.items)
        setDoctorError(null)
      })
      .catch((e: unknown) =>
        setDoctorError(e instanceof Error ? e.message : String(e)))
  }, [])

  useEffect(() => {
    reloadDoctor()
  }, [reloadDoctor])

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
  if (!stats) return <Skeleton lines={5} />

  const maxKind = Math.max(1, ...Object.values(stats.by_kind))
  const kinds = Object.entries(stats.by_kind).sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  )

  return (
    <section className="dashboard">
      {error && <ErrorBanner message={error} />}
      <div className="bento">
        <div className="card bento-hero">
          <div className="card-label">工具总数</div>
          <div className="bento-hero-row">
            <div className="bento-total">{stats.total}</div>
            <div className="bento-hero-side">
              <button
                type="button"
                className="btn primary"
                onClick={runScan}
                disabled={scanning}
              >
                {scanning ? '扫描中…' : '立即扫描'}
              </button>
              <button type="button" className="btn" onClick={onOpenTools}>
                浏览列表
              </button>
            </div>
          </div>
          {scanResult ? (
            <div className="scan-note" title={scanResult.skipped.join(', ')}>
              新增/更新 {scanResult.total} 条
              {scanResult.skipped.length > 0 &&
                `（跳过：${scanResult.skipped.join('、')}）`}
            </div>
          ) : (
            <div className="scan-note">六个来源一次采集，缺失来源自动跳过</div>
          )}
        </div>

        <button type="button" className="card bento-stat clickable" onClick={onOpenUnused}>
          <div className="card-label">从未使用</div>
          <div className="card-value warn">{stats.never_used}</div>
          <div className="scan-note">清理候选，点击查看</div>
        </button>

        <div className="card bento-stat">
          <div className="card-label">最近扫描</div>
          <div className="card-value small">{formatTime(stats.last_scan_at)}</div>
        </div>

        <div className="card bento-dist">
          <h2 className="panel-title">按类型分布</h2>
          {kinds.length === 0 ? (
            <p className="empty-hint">尚无数据，点击「立即扫描」采集本机工具。</p>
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
        </div>

        <div className="card bento-side">
          <div className="panel-head">
            <h2 className="panel-title">环境体检</h2>
            <button type="button" className="btn ghost" onClick={reloadDoctor}>
              刷新
            </button>
          </div>
          {doctorError && <ErrorBanner message={doctorError} />}
          {!doctorError && checks === null && (
            <div className="loading">体检中…</div>
          )}
          {checks !== null && (
            <ul className="doctor-list">
              {checks.map((c) => (
                <li key={c.name} className="doctor-item">
                  <span className={c.ok ? 'doctor-ok' : 'doctor-bad'}>
                    {c.ok ? '✓' : '✗'}
                  </span>
                  <span className="doctor-name">{c.name}</span>
                  <span className="doctor-detail">{c.detail}</span>
                </li>
              ))}
            </ul>
          )}
          <a className="btn bento-export" href="/api/export">
            导出 Brewfile
          </a>
          <div className="scan-note">迁移新机时配合 brew bundle 还原</div>
        </div>
      </div>
    </section>
  )
}
