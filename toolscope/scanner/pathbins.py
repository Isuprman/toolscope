"""来源：$PATH 上的可执行文件（basename 去重，单目录上限 500）。"""
from __future__ import annotations

import os
from pathlib import Path

from ..models import ScanOutcome, Tool

PER_DIR_LIMIT = 500


def bins_from_dir(dir_path: Path | str, names: list[str],
                  limit: int = PER_DIR_LIMIT) -> list[Tool]:
    origin = str(dir_path)
    tools: list[Tool] = []
    for name in sorted(names)[:limit]:
        tools.append(Tool(name=name, kind="binary", version=None,
                          path=str(Path(dir_path) / name), origin=origin))
    return tools


def dedupe_by_basename(tools: list[Tool]) -> list[Tool]:
    """同名可执行按 $PATH 先序保留第一个。"""
    seen: set[str] = set()
    out: list[Tool] = []
    for t in tools:
        if t.name in seen:
            continue
        seen.add(t.name)
        out.append(t)
    return out


def _path_dirs(path_str: str | None = None) -> list[Path]:
    path_str = path_str or os.environ.get("PATH", "")
    dirs: list[Path] = []
    for part in path_str.split(":"):
        if part and Path(part).is_dir() and Path(part) not in dirs:
            dirs.append(Path(part))
    return dirs


def scan(path_str: str | None = None) -> ScanOutcome:
    collected: list[Tool] = []
    for d in _path_dirs(path_str):
        try:
            names = [n for n in os.listdir(d)
                     if os.access(d / n, os.X_OK) and not (d / n).is_dir()]
        except OSError:
            continue
        collected.extend(bins_from_dir(d, names))
    return ScanOutcome(tools=dedupe_by_basename(collected))
