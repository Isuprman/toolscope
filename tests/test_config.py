"""config 配置层测试：供应商目录、存取、0600 权限、打码、取值优先级。"""
import os
import stat

import pytest

from toolscope import config


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """数据目录重定向 + 清空 LLM 三环境变量，保证用例互不串味。"""
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    for var in (config.ENV_API_KEY, config.ENV_BASE_URL, config.ENV_MODEL):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


# ---------- 供应商目录 ----------

def test_providers_catalog_contains_deepseek_and_models():
    providers = config.list_providers()
    assert len(providers) >= 6
    ds = config.get_provider("deepseek")
    assert ds is not None
    assert "deepseek-v4-flash" in ds["models"]
    assert "deepseek-v4-pro" in ds["models"]
    assert ds["default_model"] == "deepseek-v4-flash"


def test_get_provider_unknown_returns_none():
    assert config.get_provider("no-such-provider") is None


# ---------- 存取与权限 ----------

def test_save_then_load_settings_roundtrip(home):
    merged = config.save_settings({"provider": "zhipu", "model": "glm-5.3"})
    assert merged["provider"] == "zhipu"
    assert config.load_settings()["model"] == "glm-5.3"
    # settings.json 必须 0600
    mode = stat.S_IMODE(os.stat(config.settings_path()).st_mode)
    assert mode == 0o600


def test_save_settings_ignores_none_values(home):
    config.save_settings({"provider": "openai"})
    config.save_settings({"model": None})
    assert config.load_settings() == {"provider": "openai"}


def test_api_key_store_is_0600_and_gettable(home):
    config.set_api_key("sk-abcdef123456")
    mode = stat.S_IMODE(os.stat(config.credentials_path()).st_mode)
    assert mode == 0o600
    assert config.get_api_key() == "sk-abcdef123456"
    config.clear_api_key()
    assert config.get_api_key() is None
    config.clear_api_key()  # 重复清除不抛错


# ---------- 打码 ----------

def test_mask_key_never_returns_full_value():
    assert config.mask_key("sk-abcdef123456") == "sk-abc…3456"
    assert config.mask_key("short") == "****rt"
    assert config.mask_key(None) is None
    assert "sk-abcdef123456" not in (config.mask_key("sk-abcdef123456") or "")


def test_settings_payload_masks_key(home):
    config.set_api_key("sk-secret998877")
    payload = config.settings_payload()
    assert payload["has_key"] is True
    assert payload["api_key_masked"] == "sk-sec…8877"
    assert "sk-secret998877" not in str(payload)


# ---------- 取值优先级 ----------

def test_resolve_prefers_settings_file_over_env(home, monkeypatch):
    monkeypatch.setenv(config.ENV_API_KEY, "sk-env")
    monkeypatch.setenv(config.ENV_MODEL, "env-model")
    config.save_settings({"provider": "deepseek", "model": "deepseek-v4-pro"})
    config.set_api_key("sk-file")
    resolved = config.resolve_llm()
    assert resolved["model"] == "deepseek-v4-pro"
    assert resolved["api_key"] == "sk-file"


def test_resolve_falls_back_to_env_when_no_file(home, monkeypatch):
    monkeypatch.setenv(config.ENV_API_KEY, "sk-env")
    monkeypatch.setenv(config.ENV_BASE_URL, "https://env.example/v1")
    monkeypatch.setenv(config.ENV_MODEL, "env-model")
    resolved = config.resolve_llm()
    assert resolved["api_key"] == "sk-env"
    assert resolved["base_url"] == "https://env.example/v1"
    assert resolved["model"] == "env-model"


def test_resolve_defaults_to_deepseek_when_nothing_set(home):
    resolved = config.resolve_llm()
    assert resolved["provider"] == "deepseek"
    assert resolved["base_url"] == "https://api.deepseek.com/v1"
    assert resolved["model"] == "deepseek-v4-flash"
    assert resolved["api_key"] is None


def test_payload_reports_env_sourced_key(home, monkeypatch):
    monkeypatch.setenv(config.ENV_API_KEY, "sk-env")
    payload = config.settings_payload()
    assert payload["has_key"] is True
    assert payload["from_env"] is True
    assert payload["api_key_masked"] is None  # 环境变量里的 key 不归文件管，不打码回显
