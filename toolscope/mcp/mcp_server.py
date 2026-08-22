"""MCP stdio server：AI Agent 一次工具调用内获得机器能力的结构化答案。

官方 mcp SDK 高层服务端（2.x 中 FastMCP 已更名 MCPServer），仅 stdio 传输。
三工具遵循 spec §3 Agent 查询契约：
- search_tools(query, kind?) → {"items":[Tool...], "total": N} 信封 JSON 文本块
- get_tool(name)             → Tool 单对象 JSON，未命中返回文本 "null" 而非报错
- machine_stats()            → {"total", "by_kind", "never_used"}
docstring 即 Agent 可见的工具描述，须自解释。
"""
from __future__ import annotations

import json
from contextlib import contextmanager

import anyio
from mcp.server.mcpserver import MCPServer

from .. import db, query
from ..query import envelope, filter_tools, find_by_name, tool_payload, usage_stats

_INSTRUCTIONS = (
    "查询当前 Mac 上安装的 GUI 应用与 CLI 工具。"
    "用 search_tools 回答「这台机器能做什么」；"
    "get_tool 查单个工具详情；machine_stats 看总量与使用度概览。"
)


def _json_text(obj) -> str:
    """Agent 契约统一走 JSON 文本内容块。"""
    return json.dumps(obj, ensure_ascii=False)


@contextmanager
def _conn():
    """每工具调用独立短连接：只读查询，进程内无长连接状态。"""
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def build_server() -> MCPServer:
    """构建注册好三工具的 MCP server（不启动传输，测试可直接内省）。"""
    server = MCPServer(
        "toolscope",
        instructions=_INSTRUCTIONS,
    )

    @server.tool()
    def search_tools(query: str, kind: str | None = None) -> str:
        """能力搜索：跨名称/人工描述/AI 能力描述模糊匹配本机已收录工具，
        回答「这台机器能不能做 X」（例：query="转码视频"）。
        返回信封 JSON 文本块 {"items":[Tool...], "total":N}；
        Tool 字段 id,name,kind,version,path,origin,description,
        ai_description,usage:{count,last_used}|null。
        kind 可选过滤：app|formula|cask|binary|npm|pipx|uv|cargo。
        """
        with _conn() as conn:
            stats = usage_stats(conn)
            items = [
                tool_payload(t, stats.get(t.name))
                for t in filter_tools(conn, q=query, kind=kind)
            ]
        return _json_text(envelope(items))

    @server.tool()
    def get_tool(name: str) -> str:
        """按工具名精确查询单个条目（大小写不敏感），
        返回 Tool 单对象 JSON 文本块；名字不存在时返回文本 "null"——
        这是正常结果而非错误，请据此调整计划而不要重试。
        """
        with _conn() as conn:
            tool = find_by_name(conn, name)
            if tool is None:
                return "null"
            stat = usage_stats(conn).get(tool.name)
        return _json_text(tool_payload(tool, stat))

    @server.tool()
    def machine_stats() -> str:
        """本机收录总览：{"total":收录总数,"by_kind":{kind:计数},
        "never_used":从未使用过的条目数}。适合开场摸底或清理决策前的速览。
        """
        with _conn() as conn:
            return _json_text(query.machine_stats(conn))

    return server


def run_server() -> None:
    """以 stdio 传输阻塞运行（由 cli 的 `toolscope mcp` 拉起）。"""
    anyio.run(build_server().run_stdio_async)
