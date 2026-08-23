import { useCallback, useEffect, useState } from 'react'
import {
  fetchProviders,
  fetchSettings,
  saveSettings,
  testConnection,
} from '../api'
import type { ConnectionTest, LlmSettings, Provider } from '../types'
import { Skeleton } from './Skeleton'

/** 设置页：顶部当前配置摘要条 + 居中表单；与 CLI `toolscope config` 同源。 */
export function SettingsView() {
  const [summary, setSummary] = useState<LlmSettings | null>(null)

  useEffect(() => {
    fetchSettings().then(setSummary).catch(() => setSummary(null))
  }, [])

  return (
    <section className="settings-view">
      {summary && (
        <div className="settings-summary">
          <span className="mono">{summary.provider}</span>
          <span className="mono muted">{summary.model}</span>
          <span className={summary.has_key ? 'doctor-ok' : 'doctor-bad'}>
            {summary.has_key
              ? `Key ${summary.api_key_masked ?? '（环境变量）'}`
              : 'Key 未配置'}
          </span>
        </div>
      )}
      <SettingsForm onSaved={setSummary} />
    </section>
  )
}

function SettingsForm({
  onSaved,
}: {
  onSaved: (s: LlmSettings) => void
}) {
  const [providers, setProviders] = useState<Provider[]>([])
  const [settings, setSettings] = useState<LlmSettings | null>(null)
  const [provider, setProvider] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [test, setTest] = useState<ConnectionTest | null>(null)
  const [busy, setBusy] = useState<'save' | 'test' | null>(null)

  const reload = useCallback(() => {
    Promise.all([fetchProviders(), fetchSettings()])
      .then(([env, s]) => {
        setProviders(env.items)
        setSettings(s)
        setProvider(s.provider)
        setBaseUrl(s.base_url)
        setModel(s.model)
        setError(null)
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  useEffect(() => {
    reload()
  }, [reload])

  const currentProvider = providers.find((p) => p.id === provider)

  // 切换供应商：自动带出默认 base_url 与模型
  const onProviderChange = (id: string) => {
    setProvider(id)
    const p = providers.find((x) => x.id === id)
    if (p) {
      setBaseUrl(p.base_url)
      setModel(p.default_model)
    }
  }

  const onSave = async () => {
    setBusy('save')
    setNotice(null)
    setError(null)
    try {
      const updated = await saveSettings({
        provider,
        base_url: baseUrl,
        model,
        api_key: apiKey || undefined,
      })
      setSettings(updated)
      onSaved(updated)
      setApiKey('')
      setNotice('设置已保存；现在可运行 toolscope describe 生成能力描述。')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const onTest = async () => {
    setBusy('test')
    setTest(null)
    setError(null)
    try {
      setTest(await testConnection())
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  if (!settings && !error) return <Skeleton lines={4} />

  return (
    <>
      <p className="view-hint">
        为「能力描述」（toolscope describe）配置模型与 API Key；
        与终端命令 <code className="mono">toolscope config</code>{' '}
        读写同一份本机配置。Key 以 0600 权限存于{' '}
        <code className="mono">~/.toolscope/credentials</code>，
        任何接口只返回打码值。
      </p>
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="ok-banner">{notice}</div>}

      <div className="card settings-form">
        <div className="form-row">
          <label className="form-label" htmlFor="provider">供应商</label>
          <select
            id="provider"
            className="select"
            value={provider}
            onChange={(e) => onProviderChange(e.target.value)}
          >
            {providers.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
            {provider && !currentProvider && (
              <option value={provider}>{provider}（自定义）</option>
            )}
          </select>
        </div>

        <div className="form-row">
          <label className="form-label" htmlFor="base-url">Base URL</label>
          <input
            id="base-url"
            className="search mono"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="https://api.example.com/v1"
          />
        </div>

        <div className="form-row">
          <label className="form-label" htmlFor="model">模型</label>
          <input
            id="model"
            className="search mono"
            list="model-options"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="模型名（可选候选或自行输入）"
          />
          <datalist id="model-options">
            {(currentProvider?.models ?? []).map((m) => (
              <option key={m} value={m} />
            ))}
          </datalist>
        </div>

        <div className="form-row">
          <label className="form-label" htmlFor="api-key">API Key</label>
          <input
            id="api-key"
            className="search mono"
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={
              settings?.has_key
                ? `已保存：${settings.api_key_masked ?? '****'}（留空保持不变）`
                : '填写后点保存'
            }
          />
          {settings?.from_env && (
            <div className="form-hint">
              当前 Key 来自环境变量，保存后将改由本机凭证文件接管。
            </div>
          )}
        </div>

        <div className="settings-actions">
          <button
            type="button"
            className="btn primary"
            onClick={onSave}
            disabled={busy !== null}
          >
            {busy === 'save' ? '保存中…' : '保存设置'}
          </button>
          <button
            type="button"
            className="btn"
            onClick={onTest}
            disabled={busy !== null}
          >
            {busy === 'test' ? '测试中…' : '测试连接'}
          </button>
        </div>
        {test && (
          <div className={test.ok ? 'ok-banner' : 'error-banner'}>
            {test.detail}
          </div>
        )}
      </div>
    </>
  )
}
