"""api 服务层：FastAPI /api/* 端点 + frontend/dist 静态托管（SPA fallback）。

dist 缺失时优雅降级：GET / 返回构建提示 JSON 而非 404。
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel

from .. import config, db, export, query, usage
from ..scanner import run_scan


def dist_dir() -> Path | None:
    """前端产物目录：TOOLSCOPE_FRONTEND_DIST 优先，否则 <仓库根>/frontend/dist。"""
    env = os.environ.get("TOOLSCOPE_FRONTEND_DIST")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates.append(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    for c in candidates:
        if c.is_dir():
            return c
    return None


class SettingsUpdate(BaseModel):
    """PUT /api/settings 请求体；api_key 空/缺省 = 保留既有 Key 不动。"""
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None


def create_app(conn: sqlite3.Connection | None = None,
               scanner=run_scan) -> FastAPI:
    """应用工厂。conn 供测试/嵌入复用；None 时 lifespan 打开默认库并负责关闭。"""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.conn is None:
            app.state.conn = db.connect()
            app.state.own_conn = True
        else:
            app.state.own_conn = False
        yield
        if app.state.own_conn:
            app.state.conn.close()

    app = FastAPI(title="ToolScope", version="0.1.0", lifespan=lifespan)
    app.state.conn = conn

    def _conn() -> sqlite3.Connection:
        return app.state.conn

    @app.get("/api/tools")
    def api_tools(kind: str | None = None, q: str | None = None,
                  unused_days: int | None = None, sort: str = "name"):
        tools = query.filter_tools(
            _conn(), q=q or None, kind=kind or None,
            unused_days=unused_days, sort=sort,
        )
        stats = query.usage_stats(_conn())
        items = [query.tool_payload(t, stats.get(t.name)) for t in tools]
        return query.envelope(items)

    @app.get("/api/search")
    def api_search(q: str):
        if not q.strip():
            return query.envelope([])
        tools = query.filter_tools(_conn(), q=q)
        stats = query.usage_stats(_conn())
        items = [query.tool_payload(t, stats.get(t.name)) for t in tools]
        return query.envelope(items)

    @app.get("/api/tools/{tool_id}")
    def api_tool_detail(tool_id: int):
        tool = db.get_tool_by_id(_conn(), tool_id)
        if tool is None:
            raise HTTPException(status_code=404, detail="tool not found")
        stat = query.usage_stats(_conn()).get(tool.name)
        return query.tool_payload(tool, stat)

    @app.get("/api/stats")
    def api_stats():
        # last_scan_at 仅供看板展示；MCP machine_stats 契约（spec §3）不含此键
        return {**query.machine_stats(_conn()),
                "last_scan_at": query.last_scan_at(_conn())}

    @app.post("/api/scan")
    def api_scan():
        report = scanner(_conn())
        return {
            "counts": report.counts,
            "skipped": report.skipped,
            "total": report.total,
            "started_at": report.started_at,
            "finished_at": report.finished_at,
        }

    @app.get("/api/usage/log")
    def api_usage_log(limit: int = 200):
        return query.envelope(query.recent_usage_log(_conn(), limit=limit))

    @app.get("/api/usage/stats")
    def api_usage_stats():
        """使用统计聚合：概览四数 + Top20 排行 + 30 天每日趋势。"""
        return query.usage_stats_overview(_conn())

    @app.get("/api/export")
    def api_export():
        """Brewfile 下载：与 CLI export 同源（generate_brewfile）。"""
        return PlainTextResponse(
            export.generate_brewfile(_conn()),
            headers={"Content-Disposition": 'attachment; filename="Brewfile"'},
        )

    @app.get("/api/doctor")
    def api_doctor():
        from ..doctor import run_checks  # 延迟导入：doctor 反向依赖本模块的 dist_dir
        return query.envelope([c.payload() for c in run_checks(_conn())])

    @app.get("/api/hook/snippet")
    def api_hook_snippet():
        return {"snippet": usage.hook_snippet()}

    # ---------- LLM 设置（与 CLI toolscope config 同源） ----------

    @app.get("/api/settings")
    def api_settings():
        return config.settings_payload()

    @app.get("/api/settings/providers")
    def api_settings_providers():
        return query.envelope(config.list_providers())

    @app.put("/api/settings")
    def api_settings_put(body: SettingsUpdate):
        patch: dict = {}
        if body.provider is not None:
            provider = config.get_provider(body.provider)
            if provider is None:
                raise HTTPException(status_code=422,
                                    detail=f"未知供应商：{body.provider}")
            patch["provider"] = body.provider
            # 切供应商时自动带出默认值，前端未显式覆盖才生效
            if body.base_url is None:
                patch["base_url"] = provider["base_url"]
            if body.model is None:
                patch["model"] = provider["default_model"]
        if body.base_url is not None:
            patch["base_url"] = body.base_url
        if body.model is not None:
            patch["model"] = body.model
        if patch:
            config.save_settings(patch)
        if body.api_key:
            config.set_api_key(body.api_key)
        return config.settings_payload()

    @app.post("/api/settings/test")
    def api_settings_test():
        from .. import describe as describe_mod  # 延迟导入，便于测试打桩
        ok, detail = describe_mod.test_connection()
        return {"ok": ok, "detail": detail}

    dist = dist_dir()
    if dist is None:
        @app.get("/", include_in_schema=False)
        def root_hint():
            return JSONResponse({
                "message": "ToolScope API 运行中；前端未构建，暂无看板页面。",
                "hint": "cd frontend && npm install && npm run build",
                "docs": "/docs",
            })
    else:

        @app.get("/", include_in_schema=False)
        def root_index():
            return FileResponse(dist / "index.html")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str):
            if not full_path or full_path.startswith("api"):
                raise HTTPException(status_code=404, detail="not found")
            candidate = (dist / full_path).resolve()
            if (candidate.is_file()
                    and str(candidate).startswith(str(dist.resolve()))):
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")  # SPA 客户端路由回退

    return app
