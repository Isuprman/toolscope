"""只读查询层：API / CLI / MCP 共用的能力搜索、筛选与聚合。

信封契约见 spec §3：列表输出统一 {"items": [...], "total": N}；
Tool 对象字段 id,name,kind,version,path,origin,description,ai_description,
usage:{count,last_used}|null。
"""
from __future__ import annotations

import sqlite3
import time

from .db import _row_to_tool
from .models import Tool

DAY_SECONDS = 86400


def usage_stats(conn: sqlite3.Connection) -> dict[str, tuple[int, int]]:
    """name -> (count, last_used_ts)。无事件的工具不出现在结果中。"""
    rows = conn.execute(
        "SELECT name, COUNT(*) AS n, MAX(ts) AS last FROM usage_events GROUP BY name"
    ).fetchall()
    return {r["name"]: (int(r["n"]), int(r["last"])) for r in rows}


def filter_tools(
    conn: sqlite3.Connection,
    *,
    q: str | None = None,
    kind: str | None = None,
    unused_days: int | None = None,
    sort: str = "name",
) -> list[Tool]:
    """能力搜索（跨 name/description/ai_description 的 LIKE）+ 筛选排序。

    unused_days：保留「从未使用」与「last_used 早于 N 天前」的条目。
    sort=name 按名称；sort=recent 按 updated_at 倒序；其余值回退 name。
    """
    where: list[str] = []
    params: list = []
    if kind:
        where.append("kind = ?")
        params.append(kind)
    if q:
        # 多词查询按空格拆分为 AND 语义：每个词都需命中任一文本列
        for token in [t for t in q.split() if t]:
            escaped = (
                token.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            )
            pattern = f"%{escaped}%"
            clause = " OR ".join(
                f"{col} LIKE ? ESCAPE '\\'"
                for col in ("name", "description", "ai_description")
            )
            where.append(f"({clause})")
            params.extend([pattern] * 3)
    sql = "SELECT * FROM tools"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += (
        " ORDER BY updated_at DESC" if sort == "recent"
        else " ORDER BY name COLLATE NOCASE"
    )
    tools = [_row_to_tool(r) for r in conn.execute(sql, params).fetchall()]
    if unused_days is None:
        return tools
    cutoff = time.time() - unused_days * DAY_SECONDS
    stats = usage_stats(conn)
    return [
        t for t in tools
        if t.name not in stats or stats[t.name][1] < cutoff
    ]


def last_scan_at(conn: sqlite3.Connection) -> float | None:
    """最近一次扫描完成时间；从未扫描返回 None（Dashboard 统计卡数据源）。"""
    row = conn.execute(
        "SELECT MAX(finished_at) FROM scan_runs"
    ).fetchone()
    value = row[0]
    return float(value) if value is not None else None


def machine_stats(conn: sqlite3.Connection) -> dict:
    """{total, by_kind, never_used}——MCP machine_stats 同源（契约见 spec §3）。"""
    total = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
    by_kind = {
        r["kind"]: int(r["n"])
        for r in conn.execute(
            "SELECT kind, COUNT(*) AS n FROM tools GROUP BY kind ORDER BY kind"
        )
    }
    never_used = conn.execute(
        """
        SELECT COUNT(*) FROM tools t
        WHERE NOT EXISTS (SELECT 1 FROM usage_events u WHERE u.name = t.name)
        """
    ).fetchone()[0]
    return {"total": int(total), "by_kind": by_kind, "never_used": int(never_used)}


def recent_usage_log(
    conn: sqlite3.Connection, limit: int = 200
) -> list[dict]:
    """最近 limit 条使用事件，最近在前。"""
    rows = conn.execute(
        "SELECT id, name, ts FROM usage_events ORDER BY ts DESC, id DESC LIMIT ?",
        (max(1, limit),),
    ).fetchall()
    return [{"id": int(r["id"]), "name": r["name"], "ts": int(r["ts"])} for r in rows]


TREND_DAYS = 30
TOP_LIMIT = 20


def usage_stats_overview(
    conn: sqlite3.Connection,
    *,
    now: float | None = None,
    top_limit: int = TOP_LIMIT,
    trend_days: int = TREND_DAYS,
) -> dict:
    """使用统计聚合：概览四数 + Top 排行 + 最近 N 天每日趋势。

    本地日界按 time.localtime 划分；now 可注入（测试确定性）。
    """
    now = time.time() if now is None else now
    local = time.localtime(now)
    today_start = time.mktime((local.tm_year, local.tm_mon, local.tm_mday,
                               0, 0, 0, 0, 0, local.tm_isdst))
    week_ago = now - 7 * DAY_SECONDS

    total_events = conn.execute(
        "SELECT COUNT(*) FROM usage_events").fetchone()[0]
    today_events = conn.execute(
        "SELECT COUNT(*) FROM usage_events WHERE ts >= ?",
        (int(today_start),)).fetchone()[0]
    active_7d = conn.execute(
        "SELECT COUNT(DISTINCT name) FROM usage_events WHERE ts >= ?",
        (int(week_ago),)).fetchone()[0]
    never_used = conn.execute(
        """
        SELECT COUNT(*) FROM tools t
        WHERE NOT EXISTS (SELECT 1 FROM usage_events u WHERE u.name = t.name)
        """).fetchone()[0]

    # 每日趋势：本地日界分桶，补齐无事件的日期为 0，最早在前
    day_start = today_start - (trend_days - 1) * DAY_SECONDS
    rows = conn.execute(
        "SELECT ts FROM usage_events WHERE ts >= ?", (int(day_start),)
    ).fetchall()
    counts: dict[int, int] = {}
    for r in rows:
        day_ts = time.mktime((*time.localtime(r[0])[:3],
                              0, 0, 0, 0, 0, -1))
        counts[int(day_ts)] = counts.get(int(day_ts), 0) + 1
    trend = [
        {"day": int(day_start + i * DAY_SECONDS),
         "count": counts.get(int(day_start + i * DAY_SECONDS), 0)}
        for i in range(trend_days)
    ]

    top = [
        {"name": name, "count": int(cnt), "last_used": int(last)}
        for name, (cnt, last) in sorted(
            usage_stats(conn).items(),
            key=lambda kv: (-kv[1][0], -kv[1][1]),
        )[:top_limit]
    ]
    return {
        "total_events": int(total_events),
        "today_events": int(today_events),
        "active_7d": int(active_7d),
        "never_used": int(never_used),
        "top": top,
        "trend": trend,
    }


def find_by_name(conn: sqlite3.Connection, name: str) -> Tool | None:
    """精确名称查找（大小写不敏感），多命中时取最早入库的一条。"""
    from .db import get_tool_by_id

    rows = conn.execute(
        "SELECT id FROM tools WHERE name = ? COLLATE NOCASE ORDER BY id LIMIT 1",
        (name,),
    ).fetchall()
    return get_tool_by_id(conn, int(rows[0][0])) if rows else None


def tool_payload(tool: Tool, stat: tuple[int, int] | None = None) -> dict:
    """Agent 契约的单个 Tool 对象；stat 为 None 时 usage 为 null。"""
    usage = {"count": stat[0], "last_used": stat[1]} if stat else None
    return {
        "id": tool.id,
        "name": tool.name,
        "kind": tool.kind,
        "version": tool.version,
        "path": tool.path,
        "origin": tool.origin,
        "description": tool.description,
        "ai_description": tool.ai_description,
        "usage": usage,
    }


def envelope(items: list) -> dict:
    return {"items": items, "total": len(items)}
