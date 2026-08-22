"""数据模型（spec §6 权威定义的 Python 侧映射，纯 dataclass，无 ORM）。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Tool:
    name: str
    kind: str  # app|formula|cask|binary|npm|pipx|uv|cargo
    version: str | None = None
    path: str | None = None
    origin: str | None = None
    description: str = ""
    ai_description: str = ""
    id: int | None = None
    first_seen: float | None = None
    updated_at: float | None = None


@dataclass
class ScanRun:
    started_at: float
    finished_at: float
    counts: dict = field(default_factory=dict)
    id: int | None = None


@dataclass
class UsageStat:
    name: str
    count: int = 0
    last_used: float | None = None


@dataclass
class ScanOutcome:
    """单个来源的扫描结果；skipped=True 表示管理器缺失等降级场景。"""
    tools: list[Tool] = field(default_factory=list)
    skipped: bool = False
