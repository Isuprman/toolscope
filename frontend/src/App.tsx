import { useEffect, useState } from 'react'
import type { Tool } from './types'
import { CommandPalette } from './components/CommandPalette'
import { DashboardView } from './components/DashboardView'
import { GuideView } from './components/GuideView'
import { SettingsView } from './components/SettingsView'
import { ToolDrawer } from './components/ToolDrawer'
import { ToolsView } from './components/ToolsView'
import { UnusedView } from './components/UnusedView'
import { UsageStatsView } from './components/UsageStatsView'

export type ViewName =
  | 'dashboard' | 'tools' | 'unused' | 'usage' | 'guide' | 'settings'

export const NAV: ReadonlyArray<{ key: ViewName; label: string }> = [
  { key: 'dashboard', label: '总览' },
  { key: 'tools', label: '列表' },
  { key: 'unused', label: '未使用' },
  { key: 'usage', label: '统计' },
  { key: 'guide', label: '引导' },
  { key: 'settings', label: '设置' },
]

const GUIDE_SEEN_KEY = 'toolscope.guide.seen'

/** 命令台外壳：顶栏搜索提示符 + 极简文字导航；详情抽屉全局挂载，
 *  任何入口（列表、未使用、⌘K 面板）打开的工具都走同一抽屉。 */
export default function App() {
  const [view, setView] = useState<ViewName>(() =>
    localStorage.getItem(GUIDE_SEEN_KEY) ? 'dashboard' : 'guide',
  )
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [drawerTool, setDrawerTool] = useState<Tool | null>(null)

  useEffect(() => {
    if (view === 'guide') localStorage.setItem(GUIDE_SEEN_KEY, '1')
  }, [view])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="app">
      <header className="topbar">
        <button
          type="button"
          className="brand"
          onClick={() => setView('dashboard')}
          title="回到总览"
        >
          <span className="brand-mark">◧</span> toolscope
        </button>
        <button
          type="button"
          className="cmd-trigger"
          onClick={() => setPaletteOpen(true)}
        >
          <span className="cmd-trigger-text">搜索能力、工具、页面…</span>
          <kbd className="kbd">⌘K</kbd>
        </button>
        <span className="topbar-fill" aria-hidden="true" />
      </header>

      <nav className="subnav" aria-label="视图切换">
        {NAV.map((n) => (
          <button
            key={n.key}
            type="button"
            className={`subnav-item${view === n.key ? ' active' : ''}`}
            onClick={() => setView(n.key)}
          >
            {n.label}
          </button>
        ))}
      </nav>

      <main className="main">
        {view === 'dashboard' && (
          <DashboardView
            onOpenTools={() => setView('tools')}
            onOpenUnused={() => setView('unused')}
          />
        )}
        {view === 'tools' && <ToolsView onSelect={setDrawerTool} />}
        {view === 'unused' && <UnusedView onSelect={setDrawerTool} />}
        {view === 'usage' && <UsageStatsView />}
        {view === 'guide' && <GuideView />}
        {view === 'settings' && <SettingsView />}
      </main>

      {paletteOpen && (
        <CommandPalette
          onClose={() => setPaletteOpen(false)}
          onNavigate={setView}
          onOpenTool={setDrawerTool}
        />
      )}
      {drawerTool && (
        <ToolDrawer tool={drawerTool} onClose={() => setDrawerTool(null)} />
      )}
    </div>
  )
}
