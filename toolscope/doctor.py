"""doctor 体检层：来源管理器可用性 / 前端构建 / 数据库健康度检查。

优雅降级：外部命令缺失、超时、非零退出一律记为 missing，不抛异常；
数据库从未扫描时 ok=False 但照常输出提示。
"""
from __future__ import annotations

import sqlite3
import subprocess
import time
from dataclasses import dataclass
from typing import Callable

from .api import dist_dir

RunFn = Callable[..., subprocess.CompletedProcess]

# 来源名 → 探测命令（--version 顺带取版本号作 detail）
MANAGERS: list[tuple[str, list[str]]] = [
    ("homebrew", ["brew", "--version"]),
    ("npm", ["npm", "--version"]),
    ("pipx", ["pipx", "--version"]),
    ("uv", ["uv", "--version"]),
]


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str

    def payload(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


def check_manager(
    name: str, args: list[str], runner: RunFn = subprocess.run
) -> CheckResult:
    """探测一个外部管理器；缺失/超时/非零退出 → missing。"""
    try:
        proc = runner(args, capture_output=True, text=True, timeout=30)
    except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired):
        return CheckResult(name=name, ok=False, detail="missing")
    if proc.returncode != 0:
        return CheckResult(name=name, ok=False, detail="missing")
    first_line = (proc.stdout or "").strip().splitlines()
    version = first_line[0].strip() if first_line else "available"
    return CheckResult(name=name, ok=True, detail=version)


def check_dist() -> CheckResult:
    """前端产物检查：dist 目录存在即视为已构建。"""
    dist = dist_dir()
    if dist is None:
        return CheckResult(
            name="frontend", ok=False,
            detail="missing（cd frontend && npm install && npm run build）")
    return CheckResult(name="frontend", ok=True, detail=str(dist))


def _fmt_ts(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "-"


def check_database(conn: sqlite3.Connection) -> CheckResult:
    """条数与最近扫描时间；从未扫描 → ok=False 并提示先 scan。"""
    total = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
    row = conn.execute(
        "SELECT MAX(finished_at) FROM scan_runs").fetchone()
    last = row[0] if row else None
    if last is None:
        return CheckResult(
            name="database", ok=False,
            detail=f"{total} 条；从未扫描（运行 toolscope scan）")
    return CheckResult(
        name="database", ok=True,
        detail=f"{total} 条；最近扫描 {_fmt_ts(float(last))}")


def run_checks(
    conn: sqlite3.Connection, runner: RunFn = subprocess.run
) -> list[CheckResult]:
    """六项体检：brew/npm/pipx/uv + frontend + database。"""
    checks = [check_manager(name, args, runner=runner)
              for name, args in MANAGERS]
    checks.append(check_dist())
    checks.append(check_database(conn))
    return checks


def render_table(checks: list[CheckResult]) -> str:
    """人读对齐表格：名称 | 状态 | 详情。"""
    width = max(len(c.name) for c in checks) if checks else 8
    lines = []
    for c in checks:
        status = "ok" if c.ok else "missing"
        marker = "✓" if c.ok else "✗"
        lines.append(f"{marker} {c.name:<{width}}  {status:<8} {c.detail}")
    return "\n".join(lines)
