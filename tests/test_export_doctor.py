"""T08 导出与体检测试：Brewfile 生成契约 + doctor 优雅降级。

公共接缝：
- toolscope.export: collect_brewfile / render_brewfile / generate_brewfile
- toolscope.doctor: CheckResult / check_manager / check_dist / check_database / run_checks
- CLI: export [--out PATH] [--json]、doctor [--json]
"""
import json
import subprocess
import time

import pytest
from typer.testing import CliRunner

from toolscope.cli import app
from toolscope.db import connect, record_scan_run, upsert_tool
from toolscope.models import Tool

runner = CliRunner()


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """TOOLSCOPE_HOME 重定向数据目录，命令全部落临时库。"""
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    c = connect(tmp_path / "toolscope.db")
    upsert_tool(c, Tool(name="ffmpeg", kind="formula", version="6.0",
                        origin="homebrew"))
    upsert_tool(c, Tool(name="wget", kind="formula", version="1.21",
                        origin="homebrew"))
    upsert_tool(c, Tool(name="iterm2", kind="cask", version="3.5",
                        origin="homebrew"))
    upsert_tool(c, Tool(name="rg", kind="binary", version="14",
                        origin="/usr/local/bin"))  # 非 brew 条目不得进 Brewfile
    yield c
    c.close()


# ---------- export 模块 ----------

def test_generate_brewfile_guide_line_and_sections(home):
    from toolscope.export import generate_brewfile

    content = generate_brewfile(home)
    lines = content.splitlines()
    assert lines[0].startswith("#")  # 引导行为注释首行
    assert "brew bundle" in lines[0] or "brew bundle" in content
    assert "# Casks" in lines and "# Formulae" in lines


def test_render_brewfile_cask_and_formula_syntax(home):
    from toolscope.export import collect_brewfile, render_brewfile

    entries = collect_brewfile(home)
    assert entries["casks"] == ["iterm2"]
    assert entries["formulae"] == ["ffmpeg", "wget"]  # 排序、不含 binary

    content = render_brewfile(entries)
    assert 'cask "iterm2"' in content
    assert 'brew "ffmpeg"' in content and 'brew "wget"' in content
    # 两段各自只含本类语法，且 casks 段在前
    cask_idx = content.index("# Casks")
    formula_idx = content.index("# Formulae")
    assert 'brew "' not in content[cask_idx:formula_idx]
    assert 'cask "' not in content[formula_idx:]
    assert cask_idx < formula_idx


def test_collect_brewfile_sorted_and_excludes_non_brew(home):
    upsert_tool(home, Tool(name="abc", kind="formula", version="1",
                           origin="homebrew"))
    from toolscope.export import collect_brewfile

    entries = collect_brewfile(home)
    assert entries["formulae"] == ["abc", "ffmpeg", "wget"]
    assert entries["casks"] == ["iterm2"]


def test_generate_empty_db_still_valid(tmp_path, monkeypatch):
    """空库也输出合法骨架：引导行 + 两段标题，零条目。"""
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    c = connect(tmp_path / "toolscope.db")
    try:
        from toolscope.export import generate_brewfile

        content = generate_brewfile(c)
    finally:
        c.close()
    assert "brew bundle" in content
    assert "# Casks" in content and "# Formulae" in content
    assert 'brew "' not in content and 'cask "' not in content


# ---------- export CLI ----------

def test_cli_export_stdout(home):
    r = runner.invoke(app, ["export"])
    assert r.exit_code == 0
    assert 'cask "iterm2"' in r.stdout
    assert 'brew "ffmpeg"' in r.stdout
    assert "brew bundle" in r.stdout


def test_cli_export_out_writes_file(home, tmp_path):
    out = tmp_path / "Brewfile"
    r = runner.invoke(app, ["export", "--out", str(out)])
    assert r.exit_code == 0
    assert out.exists()
    assert 'cask "iterm2"' in out.read_text()
    assert str(out) in r.stdout  # 回显写入路径


def test_cli_export_json_envelope(home):
    r = runner.invoke(app, ["export", "--json"])
    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert set(body.keys()) == {"items", "total"}
    kinds = {i["kind"] for i in body["items"]}
    assert kinds <= {"cask", "formula"}
    assert body["total"] == 3
    assert {"kind": "cask", "name": "iterm2"} in body["items"]


# ---------- doctor 模块 ----------

def _fake_runner(stdout="", rc=0, raise_exc=None):
    def run(args, **kwargs):
        if raise_exc is not None:
            raise raise_exc
        return subprocess.CompletedProcess(args, rc, stdout=stdout, stderr="")
    return run


def test_check_manager_ok_reports_version():
    from toolscope.doctor import check_manager

    result = check_manager("brew", ["brew", "--version"],
                           runner=_fake_runner("Homebrew 4.6.2\n"))
    assert result.ok is True
    assert "4.6.2" in result.detail


def test_check_manager_missing_degrades():
    """AC：来源缺失（不存在/超时/非零退出）显示 missing 而非崩溃。"""
    from toolscope.doctor import check_manager

    cases = (
        {"raise_exc": FileNotFoundError()},
        {"raise_exc": subprocess.TimeoutExpired(cmd="brew", timeout=30)},
        {"rc": 127},
    )
    for kwargs in cases:
        result = check_manager("npm", ["npm", "--version"],
                               runner=_fake_runner(**kwargs))
        assert result.ok is False
        assert "missing" in result.detail.lower()


def test_check_dist_missing_and_built(tmp_path, monkeypatch):
    import toolscope.doctor as doctor_mod
    from toolscope.doctor import check_dist

    # T09 起仓库自带 frontend/dist，打桩 dist_dir 确定性模拟「未构建」
    # （doctor 顶部 `from .api import dist_dir`，需补丁 doctor 命名空间内的引用）
    with monkeypatch.context() as m:
        m.setattr(doctor_mod, "dist_dir", lambda: None)
        assert check_dist().ok is False

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    monkeypatch.setenv("TOOLSCOPE_FRONTEND_DIST", str(dist))
    built = check_dist()
    assert built.ok is True
    assert "dist" in built.detail


def test_check_database_counts_and_last_scan(home):
    from toolscope.doctor import check_database

    never = check_database(home)
    assert never.ok is False  # 从未扫描 → ok=False 提示而非崩溃
    assert "4" in never.detail  # 四条种子数据

    record_scan_run(home, started_at=time.time() - 60,
                    finished_at=time.time(), counts={"apps": 4})
    after = check_database(home)
    assert after.ok is True


def test_run_checks_covers_all_sources(tmp_path, monkeypatch):
    from toolscope.doctor import run_checks

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    monkeypatch.setenv("TOOLSCOPE_FRONTEND_DIST", str(dist))

    conn = connect(tmp_path / "t.db")
    record_scan_run(conn, started_at=time.time() - 10,
                    finished_at=time.time(), counts={})
    checks = run_checks(conn, runner=_fake_runner("v1.0\n"))
    conn.close()
    names = [c.name for c in checks]
    assert set(names) >= {"homebrew", "npm", "pipx", "uv",
                          "frontend", "database"}
    assert all(c.ok for c in checks)  # 全部就绪的 happy path


def test_check_result_payload_shape():
    from toolscope.doctor import CheckResult

    payload = CheckResult(name="npm", ok=True, detail="10.9").payload()
    assert payload == {"name": "npm", "ok": True, "detail": "10.9"}


# ---------- doctor CLI ----------

def _doctor_checks(ok: bool):
    from toolscope.doctor import CheckResult

    detail = ("Homebrew 4.6.2" if ok else "missing")
    return [CheckResult(name=name, ok=ok, detail=detail)
            for name in ("homebrew", "npm", "pipx", "uv",
                         "frontend", "database")]


def test_cli_doctor_human_output(home, monkeypatch):
    monkeypatch.setattr(
        "toolscope.cli.run_checks",
        lambda conn, runner=None: _doctor_checks(ok=True),
    )
    r = runner.invoke(app, ["doctor"])
    assert r.exit_code == 0
    assert "homebrew" in r.stdout and "database" in r.stdout


def test_cli_doctor_shows_missing_without_crash(home, monkeypatch):
    """AC：来源缺失时显示 missing 而非崩溃，exit 0。"""
    monkeypatch.setattr(
        "toolscope.cli.run_checks",
        lambda conn, runner=None: _doctor_checks(ok=False),
    )
    r = runner.invoke(app, ["doctor"])
    assert r.exit_code == 0
    assert "missing" in r.stdout.lower()


def test_cli_doctor_json_envelope(home, monkeypatch):
    monkeypatch.setattr(
        "toolscope.cli.run_checks",
        lambda conn, runner=None: _doctor_checks(ok=False),
    )
    r = runner.invoke(app, ["doctor", "--json"])
    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert set(body.keys()) == {"items", "total"}
    assert body["total"] == len(body["items"]) == 6
    assert set(body["items"][0].keys()) == {"name", "ok", "detail"}
