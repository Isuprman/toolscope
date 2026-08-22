'use strict'
// ToolScope Electron 薄壳：探测 8421 → 不在则子进程拉起 toolscope serve
// → BrowserWindow 加载看板；关闭窗口时询问是否同时停服务。
const { app, BrowserWindow, dialog } = require('electron')
const { probeServer } = require('./lib/probe')
const { buildServeCandidates, spawnServe } = require('./lib/server')

const PORT = 8421
const DASHBOARD_URL = `http://127.0.0.1:${PORT}`
const E2E = process.env.TOOLSCOPE_E2E === '1'

let child = null // 本进程拉起的服务；null = 复用已有服务（退出时不杀）

async function ensureServer() {
  if (await probeServer(PORT, 1500)) return true // 服务已在运行，不二次拉起
  child = await spawnServe(buildServeCandidates())
  if (!child) return false
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 500))
    if (await probeServer(PORT, 800)) return true
    if (child.exitCode !== null) return false // 子进程启动即失败
  }
  return false
}

function stopServer() {
  if (child && child.exitCode === null) child.kill()
  child = null
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1180,
    height: 780,
    title: 'ToolScope',
    show: false,
  })
  win.once('ready-to-show', () => win.show())

  win.on('close', async (e) => {
    if (!child || win.__closeConfirmed) return
    e.preventDefault()
    const { response } = await dialog.showMessageBox(win, {
      type: 'question',
      buttons: ['同时停止服务', '仅退出窗口'],
      defaultId: 0,
      cancelId: 1,
      message: `本地服务由 ToolScope 拉起，仍在 ${DASHBOARD_URL} 运行。`,
      detail: '保留运行可继续供 CLI / MCP 查询；停止后下次打开会重新拉起。',
    })
    if (response === 0) stopServer()
    win.__closeConfirmed = true
    win.close()
  })

  if (E2E) {
    // 自检钩子：窗口加载完成后打标退出，供自动化验收
    win.webContents.on('did-finish-load', () => {
      process.stdout.write(`TOOLSCOPE_E2E_OK ${win.webContents.getURL()}\n`)
      setTimeout(() => {
        stopServer()
        app.exit(0)
      }, 500)
    })
  }

  await win.loadURL(DASHBOARD_URL)
  return win
}

app.whenReady().then(async () => {
  const ok = await ensureServer()
  if (!ok) {
    dialog.showErrorBox(
      'ToolScope 服务启动失败',
      `无法连接或在 ${DASHBOARD_URL} 拉起本地服务。\n` +
        '请确认已安装 toolscope（pipx install toolscope）且 toolscope serve 可用。',
    )
    app.exit(1)
    return
  }
  await createWindow()
})

app.on('before-quit', stopServer)
app.on('window-all-closed', () => app.quit())
