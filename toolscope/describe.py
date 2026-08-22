"""describe 能力描述：可选 LLM 批量生成一句话中文描述写回 ai_description。

对 description 与 ai_description 均空的条目分批（20 个/批）调用
OpenAI 兼容 chat/completions；超时或单批失败只记数不中断整体。
整个产品在无 LLM 环境下必须完整可用——无 key 时仅提示配置方法并退出。

环境变量：
- TOOLSCOPE_LLM_BASE_URL  默认 https://api.deepseek.com/v1
- TOOLSCOPE_LLM_API_KEY   必填才启用本功能
- TOOLSCOPE_LLM_MODEL     默认 deepseek-chat
"""
from __future__ import annotations

import json
import os
import sqlite3
import time

import httpx

from .models import Tool

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
BATCH_SIZE = 20
REQUEST_TIMEOUT = 30.0
MAX_DESC_LEN = 15  # 一句话中文能力描述上限（字）

EXIT_CONFIG = 2  # spec §3：无 key 调 describe 的退出码

_CONFIG_GUIDANCE = (
    "未配置 LLM API Key，describe 功能不可用（不影响其他功能）。\n"
    "配置方法（OpenAI 兼容接口）：\n"
    "  export TOOLSCOPE_LLM_API_KEY=你的Key\n"
    "  export TOOLSCOPE_LLM_BASE_URL=https://api.deepseek.com/v1  # 可选，默认 DeepSeek\n"
    "  export TOOLSCOPE_LLM_MODEL=deepseek-chat  # 可选，默认 deepseek-chat"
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

    client 参数注入 httpx.Client（测试用 MockTransport）；缺省时自建，
    此时才读取环境变量。任何一批失败（网络/HTTP/解析）都计入
    failed_batches 并继续下一批，绝不中断整体。
    """
    resolved_key = api_key or os.environ.get("TOOLSCOPE_LLM_API_KEY") or ""
    if not resolved_key.strip():
        raise MissingApiKeyError(_CONFIG_GUIDANCE)
    base = base_url or os.environ.get("TOOLSCOPE_LLM_BASE_URL") or DEFAULT_BASE_URL
    mdl = model or os.environ.get("TOOLSCOPE_LLM_MODEL") or DEFAULT_MODEL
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
