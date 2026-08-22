const test = require('node:test')
const assert = require('node:assert')
const http = require('node:http')

const { probeServer } = require('../lib/probe')

test('probeServer returns true when a server listens on the port', async () => {
  const server = http.createServer((_req, res) => res.end('ok'))
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const port = server.address().port
  try {
    assert.strictEqual(await probeServer(port, 1000), true)
  } finally {
    await new Promise((resolve) => server.close(resolve))
  }
})

test('probeServer returns false when nothing listens (closed port)', async () => {
  // 取一个空闲端口然后不监听——探测必须快速返回 false 而非挂起
  const server = http.createServer()
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const freePort = server.address().port
  await new Promise((resolve) => server.close(resolve))
  assert.strictEqual(await probeServer(freePort, 1000), false)
})

test('probeServer returns false instead of throwing on invalid input', async () => {
  assert.strictEqual(await probeServer(-1, 300), false)
})
