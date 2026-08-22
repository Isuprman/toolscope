"""来源：pipx（pipx list --json）与 uv（uv tool list）安装的 Python CLI 工具。"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Callable

from ..models import ScanOutcome, Tool

RunFn = Callable[..., subprocess.CompletedProcess]

_UV_LINE = re.compile(r"^(?P<name>\S+?) v(?P<version>\S+)$")


def parse_pipx_list_json(stdout: str) -> list[Tool]:
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return []
    tools: list[Tool] = []
    for _venv, info in (data or {}).get("venvs", {}).items():
        main = (info.get("metadata") or {}).get("main_package") or {}
        name = main.get("package")
        if not name:
            continue
        tools.append(Tool(name=name, kind="pipx",
                          version=main.get("package_version"),
                          path=None, origin="pipx"))
    return sorted(tools, key=lambda t: t.name)


def parse_uv_tool_list(stdout: str) -> list[Tool]:
    tools: list[Tool] = []
    for line in stdout.splitlines():
        m = _UV_LINE.match(line.strip())
        if m:
            tools.append(Tool(name=m.group("name"), kind="uv",
                              version=m.group("version"), path=None, origin="uv"))
    return tools


def scan(runner: RunFn = subprocess.run) -> ScanOutcome:
    tools: list[Tool] = []
    skipped = {"pipx": False, "uv": False}
    try:
        proc = runner(["pipx", "list", "--json"],
                      capture_output=True, text=True, timeout=30)
        tools.extend(parse_pipx_list_json(proc.stdout))
    except (FileNotFoundError, subprocess.TimeoutExpired):
        skipped["pipx"] = True
    try:
        proc = runner(["uv", "tool", "list"],
                      capture_output=True, text=True, timeout=30)
        tools.extend(parse_uv_tool_list(proc.stdout))
    except (FileNotFoundError, subprocess.TimeoutExpired):
        skipped["uv"] = True
    return ScanOutcome(tools=tools, skipped=all(skipped.values()))
