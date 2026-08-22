"""扫描器聚合入口：六来源采集 → UPSERT 入库 → 写 scan_runs。"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field

from .. import db
from ..models import ScanOutcome
from . import apps, homebrew, nodejs, pathbins, python

KIND_ORDER = ["apps", "formula", "cask", "binary", "npm", "pipx", "uv"]

# 每个来源模块 → 报告中的来源名（python 模块覆盖 pipx+uv 两个 kind）
_SOURCES = [
    ("apps", apps),
    ("homebrew", homebrew),
    ("binary", pathbins),
    ("npm", nodejs),
    ("pipx", python),
]


@dataclass
class ScanReport:
    counts: dict = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    total: int = 0
    started_at: float = 0.0
    finished_at: float = 0.0


def _empty_counts() -> dict:
    return {k: 0 for k in KIND_ORDER}


def run_scan(conn: sqlite3.Connection | None = None) -> ScanReport:
    owned = conn is None
    if owned:
        conn = db.connect()
    try:
        report = ScanReport(counts=_empty_counts(), started_at=time.time())
        all_tools = []
        for source_name, mod in _SOURCES:
            try:
                outcome = mod.scan()
            except Exception:  # 单来源故障降级为 skipped，不阻断整体扫描
                outcome = ScanOutcome(tools=[], skipped=True)
            if outcome.skipped:
                report.skipped.append(source_name)
                if source_name == "pipx":
                    report.skipped.append("uv")
            for tool in outcome.tools:
                if source_name in ("homebrew", "pipx"):
                    kind_key = tool.kind  # formula/cask、pipx/uv 按条目细分
                else:
                    kind_key = source_name
                if kind_key in report.counts:
                    report.counts[kind_key] += 1
                all_tools.append(tool)
        for tool in all_tools:
            db.upsert_tool(conn, tool)
        report.total = len(all_tools)
        report.finished_at = time.time()
        db.record_scan_run(
            conn, report.started_at, report.finished_at,
            {"counts": report.counts, "skipped": report.skipped},
        )
        return report
    finally:
        if owned:
            conn.close()
