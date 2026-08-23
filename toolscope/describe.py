"""describe 能力描述：可选 LLM 批量生成一句话中文描述写回 ai_description。

对 description 与 ai_description 均空的条目分批（20 个/批）调用
OpenAI 兼容 chat/completions；超时或单批失败只记数不中断整体。
整个产品在无 LLM 环境下必须完整可用——无 key 时仅提示配置方法并退出。

配置来源（优先级从高到低，见 config.py）：
1. generate 显式传参（测试注入）
2. `toolscope config` / Web 设置页写入的本机配置（推荐，避免 key 进环境变量）
3. TOOLSCOPE_LLM_API_KEY / TOOLSCOPE_LLM_BASE_URL / TOOLSCOPE_LLM_MODEL
"""
from __future__ import annotations

import json
import sqlite3
import time

import httpx

from . import config
from .models import Tool

BATCH_SIZE = 20
REQUEST_TIMEOUT = 30.0
MAX_DESC_LEN = 15  # 一句话中文能力描述上限（字）

EXIT_CONFIG = 2  # spec §3：无 key 调 describe 的退出码

_CONFIG_GUIDANCE = (
    "未配置 LLM API Key，describe 功能不可用（不影响其他功能）。\n"
    "配置方法（任选其一，均支持 OpenAI 兼容接口）：\n"
    "  1）Web 设置页：打开看板「设置」页签，选供应商、模型并填写 Key；\n"
    "  2）终端：toolscope config set provider deepseek && "
    "toolscope config set api-key（交互式，不进 shell 历史）；\n"
    "  3）环境变量（兼容旧用法）：\n"
    "     export TOOLSCOPE_LLM_API_KEY=你的Key\n"
    "     export TOOLSCOPE_LLM_BASE_URL=https://api.deepseek.com/v1  # 可选\n"
    "     export TOOLSCOPE_LLM_MODEL=deepseek-v4-flash  # 可选"
)


class MissingApiKeyError(RuntimeError):
    """TOOLSCOPE_LLM_API_KEY 未配置时由 generate 抛出。"""


def config_guidance() -> str:
    return _CONFIG_GUIDANCE


def missing_tools(conn: sqlite3.Connection) -> list[Tool]:
    """description 与 ai_description 均为空的条目，按入库顺序稳定分批。"""
    from .db import _row_to_tool

    rows = conn.execute(
        """
        SELECT * FROM tools
        WHERE (description IS NULL OR description = '')
          AND (ai_description IS NULL OR ai_description = '')
        ORDER BY id
        """
    ).fetchall()
    return [_row_to_tool(r) for r in rows]


def _chat(client: httpx.Client, url: str, api_key: str, model: str,
          batch: list[Tool]) -> dict[str, str]:
    """单次 chat/completions 调用 → {工具名: 描述} 映射；解析失败抛 ValueError。"""
    payload = {
        "model": model,
        "messages": [
            {"role": "system",
             "content": (
                 "你为开发者机器上的工具写一句话中文能力描述。"
                 f"每个描述不超过{MAX_DESC_LEN}个字，不加句号，不用敬语。"
                 '只输出一个 JSON 对象，键为工具名、值为描述，'
                 "必须覆盖输入名单里的每一个名字。")},
            {"role": "user",
             "content": json.dumps(
                 [{"name": t.name, "kind": t.kind} for t in batch],
                 ensure_ascii=False)},
        ],
        "temperature": 0.2,
    }
    resp = client.post(
        url, json=payload,
        headers={"Authorization": f"Bearer {api_key}"},
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = content.strip("`").lstrip("json").strip()
    mapping = json.loads(content)
    if not isinstance(mapping, dict):
        raise ValueError("LLM 未返回 JSON 对象")
    return mapping


def generate(
    conn: sqlite3.Connection,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    batch_size: int = BATCH_SIZE,
    timeout: float = REQUEST_TIMEOUT,
    client: httpx.Client | None = None,
) -> dict:
    """批量补齐空白条目的 ai_description，返回 {"updated", "failed_batches"}。

    client 参数注入 httpx.Client（测试用 MockTransport）；缺省时自建。
    未显式传入的配置项经 config.resolve_llm 解析（本机设置 > 环境变量）。
    任何一批失败（网络/HTTP/解析）都计入 failed_batches 并继续，绝不中断。
    """
    resolved = config.resolve_llm()
    resolved_key = api_key or resolved["api_key"] or ""
    if not resolved_key.strip():
        raise MissingApiKeyError(_CONFIG_GUIDANCE)
    base = base_url or resolved["base_url"]
    mdl = model or resolved["model"]
    url = base.rstrip("/") + "/chat/completions"

    tools = missing_tools(conn)
    updated = failed = 0
    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=timeout)
    try:
        for start in range(0, len(tools), batch_size):
            batch = tools[start:start + batch_size]
            try:
                mapping = _chat(client, url, resolved_key, mdl, batch)
            except Exception:  # noqa: BLE001 — 单批失败容错，不中断整体
                failed += 1
                continue
            now = time.time()
            for tool in batch:
                desc = str(mapping.get(tool.name, "")).strip()[:MAX_DESC_LEN]
                if not desc:
                    continue
                conn.execute(
                    "UPDATE tools SET ai_description = ?, updated_at = ? "
                    "WHERE id = ?",
                    (desc, now, tool.id),
                )
                updated += 1
            conn.commit()
    finally:
        if own_client:
            client.close()
    return {"updated": updated, "failed_batches": failed}


def test_connection(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = 15.0,
    client: httpx.Client | None = None,
) -> tuple[bool, str]:
    """用当前配置发一个最小请求验证连通，返回 (ok, 详情)。

    供 `toolscope config test` 与设置页「测试连接」共用；
    HTTP 2xx 即视为成功，不解析内容（各家回复格式可能有差异）。
    """
    resolved = config.resolve_llm()
    key = (api_key or resolved["api_key"] or "").strip()
    if not key:
        return False, "未配置 API Key，无法测试"
    base = base_url or resolved["base_url"]
    mdl = model or resolved["model"]
    url = base.rstrip("/") + "/chat/completions"
    payload = {
        "model": mdl,
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 1,
    }
    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=timeout)
    try:
        resp = client.post(
            url, json=payload,
            headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        return False, f"网络错误：{e.__class__.__name__}: {e}"
    finally:
        if own_client:
            client.close()
    if resp.status_code < 400:
        return True, f"HTTP {resp.status_code}，模型 {mdl} 连通正常"
    detail = resp.text[:200]
    if resp.status_code in (401, 403):
        return False, f"HTTP {resp.status_code}：Key 无效或无权限（{detail}）"
    return False, f"HTTP {resp.status_code}：{detail}"
