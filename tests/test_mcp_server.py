"""T07 MCP stdio server 测试：脚本化 JSON-RPC 往返（真实子进程 stdio）+
build_server 单元内省。覆盖 AC：initialize→tools/list 三工具→tools/call
合法文本块；get_tool 未命中返回 null 不崩连。
"""
import asyncio
import json
import os
import select
import subprocess
import sys
import time

import pytest

from toolscope.db import connect, upsert_tool
from toolscope.models import Tool

PROTO = "2025-06-18"
IDLE = 15  # 每次读响应的秒级上限


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    home = tmp_path_factory.mktemp("mcp_home")
    c = connect(home / "toolscope.db")
    upsert_tool(c, Tool(name="ffmpeg", kind="formula", version="6.0",
                        path="/opt/hb/bin/ffmpeg", origin="homebrew",
                        description="video and audio converter"))
    upsert_tool(c, Tool(name="rg", kind="binary", version="14",
                        origin="/usr/local/bin", ai_description="代码搜索"))
    c.execute("INSERT INTO usage_events (name, ts) VALUES ('ffmpeg', ?)",
              (int(time.time()),))
    c.commit()
    c.close()
    return home


class StdioClient:
    """极简换行分隔 JSON-RPC 客户端，仅服务本测试文件。"""

    def __init__(self, proc):
        self.proc = proc
        self._next_id = 0

    def send(self, obj: dict) -> None:
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def recv(self, timeout: float = IDLE) -> dict:
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            pytest.fail(f"MCP server {timeout}s 内无响应")
        line = self.proc.stdout.readline()
        assert line.strip(), "MCP server 提前关闭了 stdout"
        return json.loads(line)

    def request(self, method: str, params: dict | None = None) -> dict:
        self._next_id += 1
        req = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            req["params"] = params
        self.send(req)
        while True:
            resp = self.recv()
            if resp.get("id") == self._next_id:
                return resp
            # 服务端主动通知（如日志）无 id：跳过继续等目标响应
            assert "id" not in resp, f"id 错位: {resp}"

    def call(self, name: str, arguments: dict) -> dict:
        return self.request("tools/call",
                            {"name": name, "arguments": arguments})

    def first_text(self, result: dict) -> str:
        assert "error" not in result, f"意外错误: {result['error']}"
        blocks = result["result"]["content"]
        assert blocks and blocks[0]["type"] == "text"
        return blocks[0]["text"]


@pytest.fixture(scope="module")
def cli(home):
    env = {**os.environ, "TOOLSCOPE_HOME": str(home)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "toolscope.cli", "mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, bufsize=1, env=env,
    )
    client = StdioClient(proc)
    try:
        resp = client.request("initialize", {
            "protocolVersion": PROTO, "capabilities": {},
            "clientInfo": {"name": "toolscope-test", "version": "0"},
        })
        assert "serverInfo" in resp["result"]
        client.send({"jsonrpc": "2.0",
                     "method": "notifications/initialized"})
        yield client
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        proc.wait(timeout=10)


# ---------- AC1：initialize 后 tools/list 出现三工具 ----------

def test_tools_list_exposes_three_documented_tools(cli):
    resp = cli.request("tools/list")
    tools = {t["name"]: t for t in resp["result"]["tools"]}
    assert set(tools) == {"search_tools", "get_tool", "machine_stats"}
    for meta in tools.values():  # docstring 面向 Agent 自解释
        assert meta.get("description"), f"{meta['name']} 缺少描述"


def test_build_server_registers_three_tools_with_schemas():
    from toolscope.mcp.mcp_server import build_server

    tools = asyncio.run(build_server().list_tools())
    by_name = {t.name: t for t in tools}
    assert set(by_name) == {"search_tools", "get_tool", "machine_stats"}
    assert by_name["search_tools"].input_schema["required"] == ["query"]
    assert by_name["get_tool"].input_schema["required"] == ["name"]
    assert not by_name["machine_stats"].input_schema.get("required")


# ---------- search_tools：信封契约 ----------

def test_call_search_tools_returns_valid_text_content_block(cli):
    result = cli.call("search_tools", {"query": "video"})
    body = json.loads(cli.first_text(result))
    assert set(body.keys()) == {"items", "total"}
    assert body["total"] == len(body["items"])
    hit = next(i for i in body["items"] if i["name"] == "ffmpeg")
    assert set(hit) >= {"id", "name", "kind", "version", "path", "origin",
                        "description", "ai_description", "usage"}
    assert hit["usage"]["count"] == 1  # 与种子 usage_events 同库


def test_call_search_tools_kind_filter_and_empty_result(cli):
    only_binary = json.loads(
        cli.first_text(cli.call("search_tools",
                                {"query": "rg", "kind": "binary"})))
    assert [i["name"] for i in only_binary["items"]] == ["rg"]
    none_formula = json.loads(
        cli.first_text(cli.call("search_tools",
                                {"query": "rg", "kind": "formula"})))
    assert none_formula == {"items": [], "total": 0}


# ---------- get_tool：单对象或 null ----------

def test_call_get_tool_existing_returns_single_object(cli):
    obj = json.loads(cli.first_text(cli.call("get_tool", {"name": "rg"})))
    assert obj["name"] == "rg" and obj["kind"] == "binary"
    assert obj["ai_description"] == "代码搜索"
    assert obj["usage"] is None  # rg 无使用事件


def test_call_get_tool_missing_returns_null_not_error(cli):
    result = cli.call("get_tool", {"name": "no-such-tool"})
    assert cli.first_text(result) == "null"  # 合法内容块，非 error、不断连
    follow = cli.request("tools/list")  # 连接仍然存活
    assert follow["result"]["tools"]


# ---------- machine_stats ----------

def test_call_machine_stats_matches_seeded_db(cli):
    stats = json.loads(cli.first_text(cli.call("machine_stats", {})))
    assert stats == {"total": 2, "by_kind": {"binary": 1, "formula": 1},
                     "never_used": 1}
