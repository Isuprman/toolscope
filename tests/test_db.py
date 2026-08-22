"""T01 catalog 数据层测试：建库→插入→UPSERT 保 first_seen→重复键不炸。"""
import sqlite3

import pytest

from toolscope.db import (
    connect,
    default_data_dir,
    init_schema,
    list_tools,
    record_scan_run,
    upsert_tool,
)
from toolscope.models import Tool
from toolscope.query import filter_tools


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "toolscope.db")
    yield c
    c.close()


def _tool(**kw) -> Tool:
    base = dict(
        id=None,
        name="ffmpeg",
        kind="formula",
        version="6.0",
        path="/opt/homebrew/bin/ffmpeg",
        origin="homebrew",
    )
    base.update(kw)
    return Tool(**base)


# ---------- schema 初始化 ----------

def test_default_data_dir_is_home_toolscope():
    assert default_data_dir() == __import__("pathlib").Path.home() / ".toolscope"


def test_connect_creates_db_and_three_tables(tmp_path):
    db = tmp_path / "toolscope.db"
    c = connect(db)
    names = {
        r[0]
        for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"tools", "usage_events", "scan_runs"} <= names
    c.close()


def test_connect_without_path_uses_default_dir(monkeypatch, tmp_path):
    """connect(None) 应落在默认数据目录（此处重定向到 tmp 验证自动创建目录）。"""
    fake_dir = tmp_path / "datadir"
    import toolscope.db as dbmod

    monkeypatch.setattr(dbmod, "default_data_dir", lambda: fake_dir)
    c = connect(None)
    try:
        assert (fake_dir / "toolscope.db").exists()
        tables = {
            r[0]
            for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"tools", "usage_events", "scan_runs"} <= tables
    finally:
        c.close()


# ---------- 插入与 UPSERT ----------

def test_upsert_insert_then_update_keeps_first_seen(conn):
    tid = upsert_tool(conn, _tool())
    row = conn.execute(
        "SELECT version, first_seen, updated_at FROM tools WHERE id=?", (tid,)
    ).fetchone()
    first_seen = row[1]

    updated = upsert_tool(conn, _tool(version="7.1", path="/new/path"))
    assert updated == tid  # 同一 (name,kind,origin) 命中同一行

    row2 = conn.execute(
        "SELECT version, path, first_seen, updated_at FROM tools WHERE id=?", (tid,)
    ).fetchone()
    assert row2[0] == "7.1"
    assert row2[1] == "/new/path"
    assert row2[2] == first_seen  # 硬约束：first_seen 不变


def test_upsert_duplicate_key_no_crash_single_row(conn):
    upsert_tool(conn, _tool())
    upsert_tool(conn, _tool(version="6.0"))
    count = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
    assert count == 1


def test_upsert_different_origin_are_distinct_rows(conn):
    upsert_tool(conn, _tool(origin="/usr/local/bin"))
    upsert_tool(conn, _tool(origin="/opt/homebrew/bin"))
    assert conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0] == 2


def test_list_tools_roundtrip(conn):
    upsert_tool(conn, _tool())
    tools = list_tools(conn)
    assert len(tools) == 1
    t = tools[0]
    assert isinstance(t, Tool)
    assert t.name == "ffmpeg"
    assert t.kind == "formula"
    assert t.description == "" and t.ai_description == ""  # DEFAULT '' 生效


def test_search_multi_token_is_and_semantics(conn):
    """多词查询按空格拆分为 AND：每词命中任一文本列即视为该词命中。"""
    upsert_tool(conn, _tool(description="video and audio converter"))
    upsert_tool(conn, _tool(name="rg", kind="binary", origin="/usr/bin",
                            ai_description="代码搜索"))
    hits = filter_tools(conn, q="convert video")
    assert [t.name for t in hits] == ["ffmpeg"]
    # 词序无关
    assert [t.name for t in filter_tools(conn, q="video convert")] == ["ffmpeg"]
    # 单词行为不回归
    assert len(filter_tools(conn, q="video")) == 1
    assert len(filter_tools(conn, q="搜索")) == 1  # 命中 rg 的 ai_description


# ---------- scan_runs ----------

def test_record_scan_run_writes_counts_json(conn):
    rid = record_scan_run(
        conn, started_at=100.0, finished_at=113.0,
        counts={"apps": 3, "homebrew": 0},
    )
    row = conn.execute(
        "SELECT started_at, finished_at, counts_json FROM scan_runs WHERE id=?", (rid,)
    ).fetchone()
    assert row[0] == 100.0 and row[1] == 113.0
    import json

    assert json.loads(row[2]) == {"apps": 3, "homebrew": 0}
