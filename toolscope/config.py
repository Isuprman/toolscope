"""LLM 配置层：供应商目录（providers.json）+ 本机设置存储。

CLI（toolscope config）与 Web 设置页（/api/settings）共用本模块，
保证两端看到的配置永远一致。

存储布局（均在数据目录 ~/.toolscope/ 下）：
- settings.json   非敏感项：provider / base_url / model
- credentials     仅存 api_key，0600 权限；任何 API 响应只回打码值

取值优先级：显式传参 > settings 文件 > TOOLSCOPE_LLM_* 环境变量 > 目录默认值。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import db

_PROVIDERS_FILE = Path(__file__).resolve().parent / "providers.json"
DEFAULT_PROVIDER_ID = "deepseek"

# 环境变量兜底（与历史行为兼容）
ENV_API_KEY = "TOOLSCOPE_LLM_API_KEY"
ENV_BASE_URL = "TOOLSCOPE_LLM_BASE_URL"
ENV_MODEL = "TOOLSCOPE_LLM_MODEL"


# ---------- 供应商目录 ----------

def list_providers() -> list[dict]:
    """providers.json 的供应商清单；文件损坏时回退空列表不抛错。"""
    try:
        data = json.loads(_PROVIDERS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    providers = data.get("providers", [])
    return providers if isinstance(providers, list) else []


def get_provider(provider_id: str) -> dict | None:
    return next((p for p in list_providers() if p.get("id") == provider_id),
                None)


def default_provider() -> dict:
    """DeepSeek 作为兜底默认；目录异常时用内置最小定义。"""
    return get_provider(DEFAULT_PROVIDER_ID) or {
        "id": DEFAULT_PROVIDER_ID, "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-v4-flash",
        "models": ["deepseek-v4-flash"],
    }


# ---------- 存储 ----------

def settings_path() -> Path:
    return db.default_data_dir() / "settings.json"


def credentials_path() -> Path:
    return db.default_data_dir() / "credentials"


def load_settings() -> dict:
    """{provider, base_url, model}；文件缺失/损坏返回空 dict。"""
    path = settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(patch: dict) -> dict:
    """合并写入 settings.json（0600），返回合并后的全量设置。"""
    merged = {**load_settings(),
              **{k: v for k, v in patch.items() if v is not None}}
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_private(path, json.dumps(merged, ensure_ascii=False, indent=2))
    return merged


def get_api_key() -> str | None:
    path = credentials_path()
    if not path.exists():
        return None
    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return key or None


def set_api_key(key: str) -> None:
    path = credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_private(path, key.strip() + "\n")


def clear_api_key() -> None:
    try:
        credentials_path().unlink()
    except FileNotFoundError:
        pass


def _write_private(path: Path, content: str) -> None:
    """0600 写入：创建即带权限，已存在则补 chmod（umask 不可信）。"""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)


# ---------- 读取与打码 ----------

def mask_key(key: str | None) -> str | None:
    """sk-abcdef…wxyz；短于 8 位时只留尾 2 位，绝不回显全量。"""
    if not key:
        return None
    if len(key) <= 8:
        return "*" * 4 + key[-2:]
    return f"{key[:6]}…{key[-4:]}"


def resolve_llm() -> dict:
    """最终生效的 LLM 配置：{provider, base_url, model, api_key}。

    settings 文件优先，TOOLSCOPE_LLM_* 环境变量兜底，
    base_url/model 仍缺省时落回默认供应商目录值。
    """
    settings = load_settings()
    provider_id = settings.get("provider") or ""
    provider = get_provider(provider_id) or default_provider()
    base_url = (settings.get("base_url")
                or os.environ.get(ENV_BASE_URL, "")
                or provider["base_url"])
    model = (settings.get("model")
             or os.environ.get(ENV_MODEL, "")
             or provider["default_model"])
    api_key = get_api_key() or os.environ.get(ENV_API_KEY, "") or None
    return {
        "provider": provider.get("id") or provider_id,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
    }


def settings_payload() -> dict:
    """Web/CLI 展示用快照：key 只回打码值与 has_key 布尔。"""
    resolved = resolve_llm()
    key = get_api_key()
    return {
        "provider": resolved["provider"],
        "base_url": resolved["base_url"],
        "model": resolved["model"],
        "has_key": bool(key or os.environ.get(ENV_API_KEY, "")),
        "api_key_masked": mask_key(key),
        "from_env": bool(not key and os.environ.get(ENV_API_KEY, "")),
    }
