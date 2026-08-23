"""T04 CLI 全命令测试：--json Agent 契约 + 无命中失败分支 + serve 起服。"""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from toolscope.cli import app
from toolscope.db import connect, upsert_tool
from toolscope.models import Tool
from toolscope.scanner import ScanReport

runner = CliRunner()


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """TOOLSCOPE_HOME 重定向数据目录，命令全部落临时库。"""
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    c = connect(tmp_path / "toolscope.db")
    upsert_tool(c, Tool(name="ffmpeg", kind="formula", version="6.0",
                        path="/opt/hb/bin/ffmpeg", origin="homebrew",
                        description="video and audio converter"))
    upsert_tool(c, Tool(name="rg", kind="binary", version="14",
                        path="/usr/local/bin/rg", origin="/usr/local/bin",
                        ai_description="代码搜索"))
    c.execute("INSERT INTO usage_events (name, ts) VALUES (?, ?)",
              ("ffmpeg", int(time.time())))
    c.commit()
    c.close()
    return tmp_path


def test_list_kind_filter_json(home):
    """list --kind 只返回该类型条目（Agent 契约回归：spec §3 CLI 选项）。"""
    result = runner.invoke(app, ["list", "--kind", "formula", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["total"] == 1
    assert data["items"][0]["name"] == "ffmpeg"
    assert data["items"][0]["kind"] == "formula"

    result_bin = runner.invoke(app, ["list", "--kind", "binary", "--json"])
    assert json.loads(result_bin.output)["items"][0]["name"] == "rg"


def test_list_sort_recent_json_parses(home):
    """list --sort recent 输出仍为合法信封。"""
    result = runner.invoke(app, ["list", "--sort", "recent", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output)["total"] == 2


def test_list_unused_days_excludes_recently_used(home):
    """list --unused-days 与 Web Unused 视图同参：保留从未使用与过期条目。"""
    result = runner.invoke(app, ["list", "--unused-days", "30", "--json"])
    assert result.exit_code == 0
    names = {i["name"] for i in json.loads(result.output)["items"]}
    assert names == {"rg"}  # ffmpeg 刚用过被排除，rg 从未使用保留


# ---------- --json Agent 契约 ----------

def test_list_json_is_envelope(home):
    r = runner.invoke(app, ["list", "--json"])
    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert set(body.keys()) == {"items", "total"}
    assert body["total"] == len(body["items"]) == 2
    item = next(i for i in body["items"] if i["name"] == "ffmpeg")
    assert item["usage"]["count"] == 1
    assert next(i for i in body["items"] if i["name"] == "rg")["usage"] is None


def test_search_json_is_envelope_with_hits(home):
    r = runner.invoke(app, ["search", "video", "--json"])
    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body["total"] >= 1
    assert any(i["name"] == "ffmpeg" for i in body["items"])


def test_info_json_single_object(home):
    r = runner.invoke(app, ["info", "ffmpeg", "--json"])
    assert r.exit_code == 0
    obj = json.loads(r.stdout)
    assert obj["name"] == "ffmpeg"
    assert obj["kind"] == "formula"


def test_stats_json_shape(home):
    r = runner.invoke(app, ["stats", "--json"])
    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body["total"] == 2
    assert body["by_kind"] == {"binary": 1, "formula": 1}
    assert body["never_used"] == 1


# ---------- 失败分支 ----------

def test_info_no_hit_exits_nonzero_with_stderr_hint(home):
    r = runner.invoke(app, ["info", "no-such-tool"])
    assert r.exit_code != 0
    assert "no-such-tool" in r.stderr


def test_info_no_hit_json_mode_also_fails(home):
    r = runner.invoke(app, ["info", "no-such-tool", "--json"])
    assert r.exit_code != 0


# ---------- 人读输出 ----------

def test_scan_prints_counts_report(home, monkeypatch):
    def fake_scan(conn):
        return ScanReport(counts={"apps": 2, "formula": 5}, skipped=["npm"],
                          total=7, started_at=1.0, finished_at=2.0)

    monkeypatch.setattr("toolscope.cli.run_scan", fake_scan)
    r = runner.invoke(app, ["scan"])
    assert r.exit_code == 0
    assert "7" in r.stdout
    assert "npm" in r.stdout


def test_list_human_output_contains_names(home):
    r = runner.invoke(app, ["list"])
    assert r.exit_code == 0
    assert "ffmpeg" in r.stdout and "rg" in r.stdout


# ---------- export 转正回归（T08：原 STUB 降级分支已被真实实现替换）----------

def test_export_no_longer_stub(home, tmp_path):
    """export 现为真实实现：stdout 输出 Brewfile 全文，exit 0。"""
    r = runner.invoke(app, ["export"])
    assert r.exit_code == 0
    assert "brew bundle" in r.stdout


# ---------- config 命令组（与 Web 设置页同源） ----------

def test_config_no_subcommand_shows_current(home, monkeypatch):
    monkeypatch.delenv("TOOLSCOPE_LLM_API_KEY", raising=False)
    r = runner.invoke(app, ["config"])
    assert r.exit_code == 0
    assert "deepseek" in r.stdout and "未配置" in r.stdout


def test_config_set_provider_applies_defaults(home):
    r = runner.invoke(app, ["config", "set", "provider", "zhipu"])
    assert r.exit_code == 0
    assert "glm-5.3" in r.stdout
    r2 = runner.invoke(app, ["config", "show"])
    assert "zhipu" in r2.stdout


def test_config_set_unknown_provider_fails(home):
    r = runner.invoke(app, ["config", "set", "provider", "no-such"])
    assert r.exit_code == 1
    assert "未知供应商" in r.stderr


def test_config_set_api_key_masks_in_show(home):
    r = runner.invoke(app, ["config", "set", "api-key", "sk-abcdef123456"])
    assert r.exit_code == 0
    assert "sk-abcdef123456" not in r.stdout  # 保存回执不回显全量
    r2 = runner.invoke(app, ["config", "show"])
    assert "sk-abc…3456" in r2.stdout
    assert "sk-abcdef123456" not in r2.stdout


def test_config_set_api_key_interactive_not_in_history(home):
    """不带值时交互输入（CliRunner 以 input 模拟），免进 shell 历史。"""
    r = runner.invoke(app, ["config", "set", "api-key"],
                      input="sk-stdin987654\n")
    assert r.exit_code == 0
    from toolscope import config as config_mod
    assert config_mod.get_api_key() == "sk-stdin987654"


def test_config_clear_api_key(home):
    runner.invoke(app, ["config", "set", "api-key", "sk-abcdef123456"])
    r = runner.invoke(app, ["config", "set", "clear-api-key"])
    assert r.exit_code == 0
    from toolscope import config as config_mod
    assert config_mod.get_api_key() is None


def test_config_test_exit_codes(home, monkeypatch):
    import toolscope.describe as describe_mod
    monkeypatch.setattr(describe_mod, "test_connection", lambda: (True, "ok"))
    assert runner.invoke(app, ["config", "test"]).exit_code == 0
    monkeypatch.setattr(describe_mod, "test_connection",
                        lambda: (False, "bad-detail"))
    r = runner.invoke(app, ["config", "test"])
    assert r.exit_code == 1
    assert "bad-detail" in r.stdout


# ---------- serve ----------

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_serve_boots_and_api_stats_200(home, tmp_path):
    port = _free_port()
    env = {**os.environ, "TOOLSCOPE_HOME": str(home)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "toolscope.cli", "serve",
         "--host", "127.0.0.1", "--port", str(port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 20
        last_err = None
        while time.time() < deadline:
            try:
                resp = httpx.get(f"http://127.0.0.1:{port}/api/stats", timeout=1)
                if resp.status_code == 200:
                    body = resp.json()
                    assert body["total"] == 2  # 读的是同一临时库
                    break
            except Exception as e:  # noqa: BLE001 — 启动轮询
                last_err = e
            time.sleep(0.3)
        else:
            pytest.fail(f"serve 未在期限内就绪: {last_err}")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_help_lists_nine_commands():
    r = runner.invoke(app, ["--help"])
    assert r.exit_code == 0
    for name in ("scan", "list", "search", "info", "serve",
                 "stats", "mcp", "hook", "export"):
        assert name in r.stdout
    assert "doctor" in r.stdout  # T08 新增体检命令


def test_module_serve_help_runs():
    r = subprocess.run(
        [sys.executable, "-m", "toolscope.cli", "serve", "--help"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0
    assert "--port" in r.stdout
