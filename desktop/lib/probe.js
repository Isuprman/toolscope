'use strict'
// 端口存活探测：任何 HTTP 响应（含非 2xx）即视为服务已就绪。
const http = require('node:http')

function probeServer(port, timeoutMs = 1500) {
  return new Promise((resolve) => {
    if (!Number.isInteger(port) || port <= 0 || port > 65535) {
      resolve(false)
      return
    }
    const req = http.get(
      { host: '127.0.0.1', port, path: '/api/stats', timeout: timeoutMs },
      (res) => {
        res.resume()
        resolve(true)
      },
    )
    req.on('timeout', () => {
      req.destroy()
      resolve(false)
    })
    req.on('error', () => resolve(false))
  })
}

module.exports = { probeServer }
