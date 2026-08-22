"""T03 API 服务层测试：五端点契约 + 静态托管降级。"""
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from toolscope.api import create_app
from toolscope.db import connect, upsert_tool
from toolscope.models import Tool
from toolscope.scanner import ScanReport


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    _seed(c)
    yield c
    c.close()


def _seed(c: sqlite3.Connection) -> None:
    now = time.time()
    upsert_tool(c, Tool(name="ffmpeg", kind="formula", version="6.0",
                        path="/opt/hb/bin/ffmpeg", origin="homebrew",
                        description="multimedia converter for video and audio"))
    upsert_tool(c, Tool(name="VLC", kind="app", version="3.0",
                        path="/Applications/VLC.app", origin="/Applications"))
    upsert_tool(c, Tool(name="rg", kind="binary", version="14",
                        path="/usr/local/bin/rg", origin="/usr/local/bin",
                        ai_description="代码搜索工具"))
    # usage：ffmpeg 刚用过；VLC 90 天前用过；rg 从未用过
    c.execute("INSERT INTO usage_events (name, ts) VALUES (?, ?)", ("ffmpeg", int(now - 60)))
    c.execute("INSERT INTO usage_events (name, ts) VALUES (?, ?)", ("ffmpeg", int(now - 3600)))
    c.execute("INSERT INTO usage_events (name, ts) VALUES (?, ?)",
              ("VLC", int(now - 90 * 86400)))
    c.commit()


@pytest.fixture()
def client(conn):
    return TestClient(create_app(conn=conn))


# ---------- /api/tools ----------

def test_tools_envelope_shape(client):
    r = client.get("/api/tools")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"items", "total"}
    assert isinstance(body["items"], list)
    assert isinstance(body["total"], int)
    assert body["total"] == len(body["items"]) == 3


def test_tool_item_agent_contract_fields(client):
    item = next(i for i in client.get("/api/tools").json()["items"]
                if i["name"] == "ffmpeg")
    assert set(item.keys()) == {
        "id", "name", "kind", "version", "path", "origin",
        "description", "ai_description", "usage",
    }
    assert item["usage"] == {"count": 2, "last_used": item["usage"]["last_used"]}
    assert isinstance(item["usage"]["last_used"], int)


def test_tool_usage_null_when_never_used(client):
    item = next(i for i in client.get("/api/tools").json()["items"]
                if i["name"] == "rg")
    assert item["usage"] is None


def test_tools_kind_filter(client):
    body = client.get("/api/tools", params={"kind": "formula"}).json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "ffmpeg"


def test_tools_q_searches_name_description_ai_description(client):
    by_desc = client.get("/api/tools", params={"q": "converter"}).json()
    assert [i["name"] for i in by_desc["items"]] == ["ffmpeg"]
    by_ai = client.get("/api/tools", params={"q": "搜索"}).json()
    assert [i["name"] for i in by_ai["items"]] == ["rg"]
    by_name_case = client.get("/api/tools", params={"q": "FFM"}).json()
    assert by_name_case["total"] == 1


def test_tools_q_no_hit_empty_envelope(client):
    body = client.get("/api/tools", params={"q": "zzz-no-such"}).json()
    assert body == {"items": [], "total": 0}


def test_tools_unused_days_includes_never_and_stale_excludes_recent(client):
    body = client.get("/api/tools", params={"unused_days": 30}).json()
    names = {i["name"] for i in body["items"]}
    assert names == {"VLC", "rg"}  # ffmpeg 刚用过被排除


def test_tools_sort_recent_orders_by_updated_at_desc(client):
    names = [i["name"] for i in
             client.get("/api/tools", params={"sort": "recent"}).json()["items"]]
    assert names[0] == "rg"  # 最后插入的 updated_at 最大
    default_names = [i["name"] for i in client.get("/api/tools").json()["items"]]
    assert default_names == sorted(default_names, key=str.casefold)


# ---------- /api/tools/{id} ----------

def test_tool_detail_found(client):
    tid = client.get("/api/tools").json()["items"][0]["id"]
    r = client.get(f"/api/tools/{tid}")
    assert r.status_code == 200
    assert r.json()["id"] == tid


def test_tool_detail_missing_is_404(client):
    assert client.get("/api/tools/99999").status_code == 404


# ---------- /api/stats ----------

def test_stats_shape_and_values_match_db(client):
    body = client.get("/api/stats").json()
    assert body["total"] == 3
    assert body["by_kind"] == {"formula": 1, "app": 1, "binary": 1}
    assert body["never_used"] == 1


def test_stats_last_scan_at_null_when_never_scanned(client):
    assert client.get("/api/stats").json()["last_scan_at"] is None


def test_stats_last_scan_at_reflects_latest_scan_run(client, conn):
    from toolscope.db import record_scan_run
    record_scan_run(conn, started_at=100.0, finished_at=200.0, counts={})
    record_scan_run(conn, started_at=300.0, finished_at=450.5, counts={})
    body = client.get("/api/stats").json()
    assert body["last_scan_at"] == pytest.approx(450.5)


# ---------- /api/search ----------

def test_search_endpoint_envelope(client):
    body = client.get("/api/search", params={"q": "video"}).json()
    assert set(body.keys()) == {"items", "total"}
    assert any(i["name"] == "ffmpeg" for i in body["items"])  # description 命中


def test_search_missing_q_rejected(client):
    assert client.get("/api/search").status_code == 422


# ---------- POST /api/scan ----------

def test_scan_runs_injected_scanner_and_reports(conn):
    def fake_scan(c):
        upsert_tool(c, Tool(name="delta", kind="binary", origin="/bin"))
        return ScanReport(counts={"binary": 1}, skipped=["npm"], total=1,
                          started_at=1.0, finished_at=2.0)

    client = TestClient(create_app(conn=conn, scanner=fake_scan))
    r = client.post("/api/scan")
    assert r.status_code == 200
    body = r.json()
    assert body["counts"] == {"binary": 1}
    assert body["skipped"] == ["npm"]
    assert body["total"] == 1
    names = {i["name"] for i in client.get("/api/tools").json()["items"]}
    assert "delta" in names  # 同一连接真实入库


# ---------- /api/usage/log ----------

def test_usage_log_latest_first_envelope(client):
    body = client.get("/api/usage/log").json()
    assert set(body.keys()) == {"items", "total"}
    assert body["total"] == 3
    tss = [i["ts"] for i in body["items"]]
    assert tss == sorted(tss, reverse=True)  # 最近在前
    assert set(body["items"][0].keys()) == {"id", "name", "ts"}


def test_usage_log_respects_limit(client):
    body = client.get("/api/usage/log", params={"limit": 1}).json()
    assert body["total"] == 1


# ---------- 根路径与静态托管 ----------

def test_root_without_dist_returns_hint_json_not_404(monkeypatch):
    # T09 起仓库自带 frontend/dist，直接把 dist_dir 打桩为 None 确定性模拟「未构建」
    import toolscope.api as api_mod
    monkeypatch.setattr(api_mod, "dist_dir", lambda: None)
    client = TestClient(create_app(conn=sqlite3.connect(":memory:")))
    r = client.get("/")
    assert r.status_code == 200
    assert "message" in r.json()


def test_spa_fallback_when_dist_exists(monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>dashboard</html>")
    (dist / "app.js").write_text("console.log(1)")
    monkeypatch.setenv("TOOLSCOPE_FRONTEND_DIST", str(dist))

    client = TestClient(create_app(conn=sqlite3.connect(":memory:")))
    assert client.get("/").text == "<html>dashboard</html>"
    assert client.get("/tools/unused").text == "<html>dashboard</html>"  # SPA 路由回退
    assert client.get("/app.js").text == "console.log(1)"  # 静态资源直出
    assert client.get("/api/no-such-endpoint").status_code == 404  # API 不被吞


def test_built_dist_served_by_api(monkeypatch):
    """T09：frontend/dist 构建产物由 api 层托管（未构建则跳过）。"""
    from toolscope.api import dist_dir
    dist = dist_dir()
    if dist is None:
        pytest.skip("frontend 未构建")
    monkeypatch.delenv("TOOLSCOPE_FRONTEND_DIST", raising=False)
    client = TestClient(create_app(conn=sqlite3.connect(":memory:")))
    html = client.get("/").text
    assert 'id="root"' in html  # Vite React 挂载点
    assert client.get("/").status_code == 200


def test_json_serializable_overall(client):
    """Agent 契约：全部端点响应可 json.loads。"""
    for resp in (
        client.get("/api/tools"), client.get("/api/stats"),
        client.get("/api/search?q=a"), client.get("/api/usage/log"),
    ):
        json.loads(resp.text)
