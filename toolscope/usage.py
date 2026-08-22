"""usage 使用度追踪：zsh preexec 钩子、usage.log 解析聚合与导入 usage_events。

隐私红线（工单 Notes）：日志只落本机数据目录，不上传任何远端。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from . import db

HOOK_BEGIN = "# >>> toolscope usage hook >>>"
HOOK_END = "# <<< toolscope usage hook <<<"

# __LOG__ 由 hook_snippet 替换为实际日志绝对路径。
# 取命令首词须用数组赋值（local -a w=(${(z)1})）而非 ${${(z)1}[1]}——
# 后者对单词命令会退化成取首字符（实测 zsh 嵌套下标怪癖）。
_TEMPLATE = HOOK_BEGIN + """
# ToolScope 使用度钩子：每条命令执行前记录「命令名 时间戳」到本地日志。
export TOOLSCOPE_USAGE_LOG="__LOG__"
mkdir -p "${TOOLSCOPE_USAGE_LOG:h}" 2>/dev/null
toolscope_preexec() {
  [ -n "$1" ] || return 0
  local -a ts_words
  ts_words=(${(z)1})
  local name="${ts_words[1]}"
  [ -n "$name" ] || return 0
  printf '%s %s\\n' "$name" "$(date +%s)" >> "$TOOLSCOPE_USAGE_LOG" 2>/dev/null || true
}
typeset -ga preexec_functions
(( ${preexec_functions[(I)toolscope_preexec]} )) || preexec_functions+=(toolscope_preexec)
""" + HOOK_END + "\n"


def default_log_path() -> Path:
    """usage.log 家：数据目录 ~/.toolscope/（TOOLSCOPE_HOME 可覆盖）。"""
    return db.default_data_dir() / "usage.log"


def hook_snippet(log_path: str | None = None) -> str:
    """生成 zsh preexec 钩子片段，Guard 注释包裹便于幂等识别。"""
    log = str(log_path) if log_path else str(default_log_path())
    return _TEMPLATE.replace("__LOG__", log)


def install_hook(zshrc: Path | None = None) -> str:
    """幂等追加钩子块到 zshrc（默认 ~/.zshrc）。

    返回 "installed" 或 "already-installed"；已存在 Guard 块时跳过不重复写。
    """
    zshrc = Path(zshrc) if zshrc else Path.home() / ".zshrc"
    existing = ""
    if zshrc.exists():
        existing = zshrc.read_text(encoding="utf-8", errors="replace")
        if HOOK_BEGIN in existing:
            return "already-installed"
    zshrc.parent.mkdir(parents=True, exist_ok=True)
    sep = "" if (not existing or existing.endswith("\n")) else "\n"
    zshrc.write_text(existing + sep + hook_snippet(), encoding="utf-8")
    return "installed"


def parse_log(text: str) -> list[tuple[str, int]]:
    """解析「name ts」行；空行/字段数不对/时间戳非整数的坏行优雅跳过。"""
    events: list[tuple[str, int]] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        try:
            ts = int(parts[1])
        except ValueError:
            continue
        events.append((parts[0], ts))
    return events


def aggregate(events: list[tuple[str, int]]) -> dict[str, tuple[int, int]]:
    """事件流 → {name: (count, last_used)}，last_used 取最大时间戳。"""
    stats: dict[str, tuple[int, int]] = {}
    for name, ts in events:
        count, last = stats.get(name, (0, ts))
        stats[name] = (count + 1, max(last, ts))
    return stats


def import_log(
    conn: sqlite3.Connection, log_path: Path | None = None
) -> int:
    """把既有 usage.log 导入 usage_events 表，返回导入条数。"""
    path = Path(log_path) if log_path else default_log_path()
    if not path.exists():
        return 0
    events = parse_log(path.read_text(encoding="utf-8", errors="replace"))
    conn.executemany(
        "INSERT INTO usage_events (name, ts) VALUES (?, ?)", events)
    conn.commit()
    return len(events)
