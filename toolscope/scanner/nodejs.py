"""来源：npm 全局包（npm ls -g --json），过滤 npm/corepack 自身。"""
from __future__ import annotations

import json
import subprocess
from typing import Callable

from ..models import ScanOutcome, Tool

BUILTIN_FILTER = {"npm", "corepack"}
RunFn = Callable[..., subprocess.CompletedProcess]


def parse_npm_ls_json(stdout: str) -> list[Tool]:
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return []
    tools: list[Tool] = []
    for name, meta in (data or {}).get("dependencies", {}).items():
        if name in BUILTIN_FILTER:
            continue
        tools.append(Tool(name=name, kind="npm",
                          version=meta.get("version"), path=None, origin="npm"))
    return sorted(tools, key=lambda t: t.name)


def scan(runner: RunFn = subprocess.run) -> ScanOutcome:
    try:
        proc = runner(["npm", "ls", "-g", "--json", "--depth=0"],
                      capture_output=True, text=True, timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ScanOutcome(tools=[], skipped=True)
    return ScanOutcome(tools=parse_npm_ls_json(proc.stdout))
