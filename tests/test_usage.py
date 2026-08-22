"""T05 使用度追踪测试：hook 片段/幂等安装/解析聚合/导入/未装钩子语义。"""
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from toolscope.cli import app
from toolscope.db import connect, upsert_tool
from toolscope.models import Tool
from toolscope.usage import (
    HOOK_BEGIN,
    HOOK_END,
    aggregate,
    default_log_path,
    hook_snippet,
    import_log,
    install_hook,
    parse_log,
)

runner = CliRunner()


# ---------- 片段与幂等安装 ----------

def test_hook_snippet_contains_guard_markers_and_preexec():
    text = hook_snippet()
    assert HOOK_BEGIN in text and HOOK_END in text
    assert "preexec" in text
    # 日志路径以「name ts」格式落盘
    assert "date +%s" in text


def test_hook_snippet_accepts_custom_log_path():
    text = hook_snippet("/tmp/x/usage.log")
    assert "/tmp/x/usage.log" in text


def test_install_hook_creates_zshrc_and_appends_block(tmp_path):
    zshrc = tmp_path / ".zshrc"
    status = install_hook(zshrc)
    assert status == "installed"
    body = zshrc.read_text()
    assert HOOK_BEGIN in body and HOOK_END in body


def test_install_hook_idempotent_two_runs_one_block(tmp_path):
    zshrc = tmp_path / ".zshrc"
    assert install_hook(zshrc) == "installed"
    assert install_hook(zshrc) == "already-installed"
    body = zshrc.read_text()
    assert body.count(HOOK_BEGIN) == 1
    assert body.count(HOOK_END) == 1


def test_install_hook_preserves_existing_content(tmp_path):
    zshrc = tmp_path / ".zshrc"
    zshrc.write_text("# my own config\nexport EDITOR=vim\n")
    install_hook(zshrc)
    body = zshrc.read_text()
    assert body.startswith("# my own config\n")


# ---------- 解析与聚合 ----------

def test_parse_log_valid_and_malformed_lines():
    text = "ffmpeg 1700000000\nrg 1700000100\ngarbage-line\nffmpeg abc\n\n"
    events = parse_log(text)
    assert ("ffmpeg", 1700000000) in events
    assert ("rg", 1700000100) in events
    assert len(events) == 2  # 坏行优雅跳过


def test_aggregate_three_events_count_and_latest_last_used():
    events = [("ffmpeg", 1700000000), ("ffmpeg", 1700000500), ("ffmpeg", 1700000300)]
    stats = aggregate(events)
    assert stats["ffmpeg"] == (3, 1700000500)


def test_aggregate_empty_events():
    assert aggregate([]) == {}


# ---------- 导入 usage_events ----------

@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    yield c
    c.close()


def test_import_log_inserts_rows_and_returns_count(tmp_path, conn):
    log = tmp_path / "usage.log"
    log.write_text("ffmpeg 1700000000\nrg 1700000100\nbad line\n")
    n = import_log(conn, log)
    assert n == 2
    rows = conn.execute(
        "SELECT name, ts FROM usage_events ORDER BY id").fetchall()
    assert [(r["name"], r["ts"]) for r in rows] == [
        ("ffmpeg", 1700000000), ("rg", 1700000100)]


def test_import_log_missing_file_returns_zero(conn, tmp_path):
    assert import_log(conn, tmp_path / "nope.log") == 0


# ---------- 未装钩子语义（AC3）----------

def test_no_usage_events_all_tools_null_usage_and_unused_view_is_all(conn):
    upsert_tool(conn, Tool(name="ffmpeg", kind="formula"))
    upsert_tool(conn, Tool(name="rg", kind="binary"))
    from toolscope.query import filter_tools, tool_payload
    tools = filter_tools(conn)
    payloads = [tool_payload(t, None) for t in tools]
    assert len(payloads) == 2
    assert all(p["usage"] is None for p in payloads)
    unused = filter_tools(conn, unused_days=90)
    assert {t.name for t in unused} == {"ffmpeg", "rg"}  # Unused 视图=全部条目


# ---------- 真实 zsh 钩子生效（AC：钩子生效后敲命令产生 usage.log 行）----------

@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh 不存在时优雅跳过")
def test_zsh_preexec_writes_log_line(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    zshrc = home / ".zshrc"
    log_path = home / ".toolscope" / "usage.log"
    zshrc.write_text(hook_snippet(str(log_path)))
    env = {"HOME": str(home), "ZDOTDIR": str(home), "PATH": "/usr/bin:/bin"}
    # preexec 仅对交互式 shell 的命令行触发（-c 串不触发），故经 stdin 喂命令
    subprocess.run(
        ["zsh", "-i"], env=env, capture_output=True, timeout=20,
        input=b"true --help\nexit\n",
    )
    assert log_path.exists(), "钩子未产生 usage.log"
    lines = log_path.read_text().strip().splitlines()
    assert len(lines) >= 1
    name, ts = lines[0].split()
    assert name == "true" and ts.isdigit()


# ---------- CLI 接线 ----------

def test_cli_hook_prints_snippet(monkeypatch, tmp_path):
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    r = runner.invoke(app, ["hook"])
    assert r.exit_code == 0
    assert HOOK_BEGIN in r.stdout and "preexec" in r.stdout


def test_cli_hook_install_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    r1 = runner.invoke(app, ["hook-install"])
    assert r1.exit_code == 0
    r2 = runner.invoke(app, ["hook-install"])
    assert r2.exit_code == 0
    zshrc = tmp_path / ".zshrc"
    assert zshrc.exists()
    assert zshrc.read_text().count(HOOK_BEGIN) == 1


def test_default_log_path_follows_toolscope_home(monkeypatch, tmp_path):
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    assert default_log_path() == tmp_path / "usage.log"


def test_default_log_path_default_home(monkeypatch):
    monkeypatch.delenv("TOOLSCOPE_HOME", raising=False)
    assert default_log_path() == Path.home() / ".toolscope" / "usage.log"
