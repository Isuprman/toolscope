"""来源：Homebrew formulae 与 casks（--versions 列表 + brew info --json=v2 描述映射）。"""
from __future__ import annotations

import json
import subprocess
from typing import Callable

from ..models import ScanOutcome, Tool

RunFn = Callable[..., subprocess.CompletedProcess]


def _run(args: list[str], runner: RunFn) -> str | None:
    try:
        proc = runner(args, capture_output=True, text=True, timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return proc.stdout


def parse_brew_versions(stdout: str, kind: str) -> list[Tool]:
    """行格式 `name v1 v2 ...`，多版本取第一个。"""
    tools: list[Tool] = []
    for line in stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        version = parts[1] if len(parts) > 1 else None
        tools.append(Tool(name=name, kind=kind, version=version,
                          path=None, origin="homebrew"))
    return tools


def extract_descriptions(info: dict | str | None) -> dict[str, str]:
    """brew info --json=v2 输出 → {name: desc}（formulae+casks 合并）。"""
    if isinstance(info, str):
        try:
            info = json.loads(info)
        except (json.JSONDecodeError, TypeError):
            info = {}
    descriptions: dict[str, str] = {}
    for section in ("formulae", "casks"):
        for item in (info or {}).get(section, []):
            # 键须与 brew list --versions 输出对齐：token（cask）或主名
            name = item.get("token")
            if not name:
                raw = item.get("name")
                if isinstance(raw, list):
                    name = raw[0] if raw else None
                else:
                    name = raw
            if name:
                descriptions[name] = item.get("desc") or ""
    return descriptions


def scan(runner: RunFn = subprocess.run) -> ScanOutcome:
    versions_out = _run(
        ["brew", "list", "--formula", "--versions"] , runner)
    cask_versions_out = _run(["brew", "list", "--cask", "--versions"], runner)
    if versions_out is None and cask_versions_out is None:
        return ScanOutcome(tools=[], skipped=True)  # brew 缺失/超时：优雅降级

    info_raw = _run(["brew", "info", "--json=v2"], runner)
    descriptions = extract_descriptions(info_raw) if info_raw else {}

    tools: list[Tool] = []
    for stdout, kind in ((versions_out, "formula"), (cask_versions_out, "cask")):
        parsed = parse_brew_versions(stdout or "", kind)
        for t in parsed:
            t.description = descriptions.get(t.name, "")
        tools.extend(parsed)
    return ScanOutcome(tools=tools)
