'use strict'
// 以子进程拉起 toolscope serve；候选命令链逐个尝试，外部命令缺失时优雅降级。
const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')

const REPO_ROOT = path.resolve(__dirname, '..', '..')

/**
 * 构建启动服务的候选 argv 列表（依次尝试）：
 * 1. TOOLSCOPE_PYTHON / pythonBin -m 兜底
 * 2. 仓库 .venv/bin/toolscope（开发机开箱即用）
 * 3. PATH 上的 toolscope（pipx 安装场景）
 * statSync 可注入以便测试。
 */
function buildServeCandidates(
  { pythonBin, venvToolscope } = {},
  statSync = (p) => (fs.existsSync(p) ? {} : null),
) {
  const candidates = []
  const py = pythonBin || process.env.TOOLSCOPE_PYTHON
  if (py) candidates.push([py, '-m', 'toolscope.cli', 'serve'])
  const venvEntry =
    venvToolscope || path.join(REPO_ROOT, '.venv', 'bin', 'toolscope')
  if (statSync(venvEntry)) candidates.push([venvEntry, 'serve'])
  candidates.push(['toolscope', 'serve'])
  candidates.push(['python3', '-m', 'toolscope.cli', 'serve'])
  return candidates
}

/** 依次尝试候选：spawn 后短暂观察窗口内无 error 即视为已拉起。 */
function spawnServe(candidates, spawnFn = spawn) {
  return (async function tryNext(i) {
    if (i >= candidates.length) return null
    const child = spawnFn(candidates[i][0], candidates[i].slice(1), {
      stdio: 'ignore',
    })
    const failed = new Promise((resolve) =>
      child.once('error', () => resolve(null)),
    )
    const started = new Promise((resolve) => setTimeout(() => resolve(child), 250))
    const winner = await Promise.race([failed, started])
    if (winner === child) return child
    child.removeAllListeners()
    return tryNext(i + 1)
  })(0)
}

module.exports = { buildServeCandidates, spawnServe, REPO_ROOT }
