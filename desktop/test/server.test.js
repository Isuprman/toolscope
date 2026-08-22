const test = require('node:test')
const assert = require('node:assert')
const path = require('node:path')
const os = require('node:os')

const { buildServeCandidates, spawnServe } = require('../lib/server')

const REPO_ROOT = path.resolve(__dirname, '..', '..')

test('buildServeCandidates defaults include PATH entry and python -m fallback', () => {
  const candidates = buildServeCandidates({})
  assert.ok(
    candidates.some(
      (c) => c[0] === 'toolscope' && c[1] === 'serve',
    ),
    '应包含 PATH 上的 toolscope serve 候选',
  )
  assert.ok(
    candidates.some((c) => c[0].endsWith('python') || c[0].endsWith('python3')),
    '应包含 python -m 兜底候选',
  )
  candidates.flat().forEach((arg) => {
    assert.ok(!arg.includes(' '), '参数以数组传递，不得经 shell 拼接')
  })
})

test('buildServeCandidates honors TOOLSCOPE_PYTHON override first', () => {
  const py = '/custom/bin/python'
  const candidates = buildServeCandidates({ pythonBin: py })
  assert.deepStrictEqual(candidates[0], [py, '-m', 'toolscope.cli', 'serve'])
})

test('buildServeCandidates prefers an existing repo venv entrypoint', () => {
  const fakeVenv = path.join(os.tmpdir(), `ts-test-${Date.now()}`, 'toolscope')
  const candidates = buildServeCandidates(
    { venvToolscope: fakeVenv },
    (p) => (p === fakeVenv ? {} : null), // 注入 stat：仅该路径存在
  )
  assert.deepStrictEqual(candidates[0], [fakeVenv, 'serve'])
})

test('buildServeCandidates drops nonexistent venv entrypoint gracefully', () => {
  const missing = path.join(os.tmpdir(), `ts-missing-${Date.now()}`, 'toolscope')
  const candidates = buildServeCandidates(
    { venvToolscope: missing },
    () => null, // 模拟文件不存在
  )
  assert.ok(
    candidates.every((c) => c[0] !== missing),
    '不存在的入口不应出现在候选中',
  )
})

test('spawnServe resolves null when every candidate binary is missing', async () => {
  const child = await spawnServe([
    ['ts-definitely-not-a-binary-xyz', 'serve'],
    ['ts-another-missing-binary-xyz', 'serve'],
  ])
  assert.strictEqual(child, null, '全部候选失败时优雅返回 null 而非抛错')
})
