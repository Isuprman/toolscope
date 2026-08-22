"""catalog 存储层：SQLite 连接、schema 初始化、UPSERT DAO（sqlite3 标准库）。"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from .models import Tool

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tools (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    version TEXT,
    path TEXT,
    origin TEXT,
    description TEXT DEFAULT '',
    ai_description TEXT DEFAULT '',
    first_seen TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(name, kind, origin)
);
CREATE TABLE IF NOT EXISTS usage_events (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_runs (
    id INTEGER PRIMARY KEY,
    started_at REAL,
    finished_at REAL,
    counts_json TEXT
);
"""


def default_data_dir() -> Path:
    """数据目录 ~/.toolscope/；TOOLSCOPE_HOME 可覆盖（测试与多实例隔离）。"""
    override = os.environ.get("TOOLSCOPE_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".toolscope"


def default_db_path() -> Path:
    return default_data_dir() / "toolscope.db"


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """打开连接；db_path 为 None 时落在默认数据目录并自动创建目录。"""
    if db_path is None:
        db_path = default_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False：FastAPI/uvicorn 线程池跨线程复用同一连接，
    # SQLite 内部串行化保证单写安全。
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_schema(conn)
    return conn


def upsert_tool(conn: sqlite3.Connection, tool: Tool) -> int:
    """(name,kind,origin) 命中则 UPDATE version/path/updated_at（保 first_seen），否则 INSERT。"""
    now = time.time()
    cur = conn.execute(
        """
        INSERT INTO tools (name, kind, version, path, origin, description, ai_description,
                           first_seen, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, kind, origin) DO UPDATE SET
            version = excluded.version,
            path = excluded.path,
            updated_at = excluded.updated_at
        """,
        (tool.name, tool.kind, tool.version, tool.path, tool.origin,
         tool.description, tool.ai_description, now, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM tools WHERE name IS ? AND kind IS ? AND origin IS ?",
        (tool.name, tool.kind, tool.origin),
    ).fetchone()
    return int(row[0])


def _row_to_tool(row: sqlite3.Row) -> Tool:
    return Tool(
        id=row["id"], name=row["name"], kind=row["kind"], version=row["version"],
        path=row["path"], origin=row["origin"], description=row["description"] or "",
        ai_description=row["ai_description"] or "",
        first_seen=row["first_seen"], updated_at=row["updated_at"],
    )


def get_tool_by_id(conn: sqlite3.Connection, tool_id: int) -> Tool | None:
    row = conn.execute("SELECT * FROM tools WHERE id=?", (tool_id,)).fetchone()
    return _row_to_tool(row) if row else None


def list_tools(conn: sqlite3.Connection) -> list[Tool]:
    rows = conn.execute("SELECT * FROM tools ORDER BY name").fetchall()
    return [_row_to_tool(r) for r in rows]


def record_scan_run(
    conn: sqlite3.Connection, started_at: float, finished_at: float, counts: dict
) -> int:
    cur = conn.execute(
        "INSERT INTO scan_runs (started_at, finished_at, counts_json) VALUES (?, ?, ?)",
        (started_at, finished_at, json.dumps(counts)),
    )
    conn.commit()
    return int(cur.lastrowid)
