import { useState } from 'react'
import { DashboardView } from './components/DashboardView'
import { ToolsView } from './components/ToolsView'
import { UnusedView } from './components/UnusedView'

type ViewName = 'dashboard' | 'tools' | 'unused'

const NAV: ReadonlyArray<{ key: ViewName; label: string }> = [
  { key: 'dashboard', label: '总览' },
  { key: 'tools', label: '工具列表' },
  { key: 'unused', label: '未使用' },
]

export default function App() {
  const [view, setView] = useState<ViewName>('dashboard')
  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">ToolScope</span>
        <nav className="tabs" aria-label="视图切换">
          {NAV.map((n) => (
            <button
              key={n.key}
              type="button"
              className={`tab${view === n.key ? ' active' : ''}`}
              onClick={() => setView(n.key)}
            >
              {n.label}
            </button>
          ))}
        </nav>
      </header>
      <main className="main">
        {view === 'dashboard' && (
          <DashboardView onOpenTools={() => setView('tools')} />
        )}
        {view === 'tools' && <ToolsView />}
        {view === 'unused' && <UnusedView />}
      </main>
    </div>
  )
}
