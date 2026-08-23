"""T11 OSS 门面契约测试。

核心防漂移约束：README 里出现的每一个 `toolscope <cmd>` 都必须是
toolscope.cli.app 实际注册的命令；For AI Agents 段的 MCP 配置必须是
可被 json.loads 解析且含 mcpServers.toolscope 的合法 JSON 块。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 硬性要求：README 必须逐一覆盖这 12 条真实命令
REQUIRED_COMMANDS = [
    "scan", "list", "search", "info", "serve", "stats", "mcp",
    "hook", "hook-install", "export", "doctor", "describe",
]


def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def _actual_cli_commands() -> set[str]:
    from toolscope.cli import app

    names = set()
    for cmd in app.registered_commands:
        names.add(cmd.name or cmd.callback.__name__.replace("_", "-"))
    for group in app.registered_groups:  # 命令组（如 config）也是合法命令名
        if group.name:
            names.add(group.name)
    return names


def test_readme_exists_with_required_sections():
    text = _readme()
    assert text.strip(), "README.md 不能为空"
    for heading in ["Why", "Features", "Quickstart", "For AI Agents",
                    "How it works", "Development", "License"]:
        assert heading in text, f"README 缺少章节：{heading}"
    assert re.search(r"logo", text, re.I), "缺少 Logo 占位"
    assert "docs/screenshots.md" in text, "缺少 Screenshots 占位链接"


def test_readme_quickstart_covers_all_twelve_commands():
    text = _readme()
    missing = [c for c in REQUIRED_COMMANDS
               if not re.search(rf"\btoolscope {re.escape(c)}\b", text)]
    assert missing == [], f"README 未覆盖的命令：{missing}"


def test_readme_references_only_real_cli_commands():
    """README 中每个 `toolscope <token>` 都必须对应真实注册的 CLI 命令。"""
    referenced = set(re.findall(r"\btoolscope ([a-z][a-z-]+)", _readme()))
    unknown = referenced - _actual_cli_commands()
    assert unknown == set(), f"README 引用了不存在的命令：{sorted(unknown)}"


def test_readme_ai_agents_section_has_parseable_mcp_json():
    text = _readme()
    assert "mcpServers" in text, "For AI Agents 段需含 Claude Code mcpServers 写法"
    json_blocks = re.findall(r"```json\n(.*?)```", text, re.S)
    parsed = []
    for block in json_blocks:
        try:
            parsed.append(json.loads(block))
        except json.JSONDecodeError:
            continue
    assert any(
        isinstance(c, dict) and isinstance(c.get("mcpServers"), dict)
        and "toolscope" in c["mcpServers"]
        for c in parsed
    ), "需要一块可直接粘贴进 Claude Code 配置的 mcpServers JSON（command=toolscope, args=[mcp]）"
    # 三工具名须在 README 中向 Agent 说明
    for tool in ["search_tools", "get_tool", "machine_stats"]:
        assert tool in text, f"MCP 工具 {tool} 未在 README 说明"


def test_license_is_standard_mit_text():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge, to any person obtaining a copy" in text
    assert "THE SOFTWARE IS PROVIDED \"AS IS\"" in text
    assert "Isuprman" in text, "版权人应为 Isuprman"


def test_gitignore_covers_python_and_node_artifacts():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in ["__pycache__/", "*.egg-info/", ".venv/", ".pytest_cache/",
                  "node_modules/", "dist/", ".DS_Store"]:
        assert entry in text, f".gitignore 缺少 {entry}"


def test_screenshots_doc_placeholder_lists_three_views():
    path = ROOT / "docs" / "screenshots.md"
    assert path.exists(), "缺 docs/screenshots.md 占位"
    text = path.read_text(encoding="utf-8")
    for view in ["Dashboard", "Tools", "Unused"]:
        assert view in text, f"screenshots 占位未提到 {view} 视图"
