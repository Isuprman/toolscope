"""T02 run_scan 聚合测试：降级 skipped、写 scan_runs、counts 正确。"""
import json

import pytest

from toolscope.models import ScanOutcome, Tool
from toolscope.scanner import run_scan
from toolscope.scanner import apps, homebrew, nodejs, pathbins, python


def _outcome(n, prefix="t"):
    return ScanOutcome(
        tools=[Tool(name=f"{prefix}{i}", kind="x") for i in range(n)], skipped=False
    )


@pytest.fixture()
def conn(tmp_path):
    from toolscope.db import connect

    c = connect(tmp_path / "db.sqlite")
    yield c
    c.close()


def test_run_scan_aggregates_counts_and_upserts(conn, monkeypatch):
    monkeypatch.setattr(apps, "scan", lambda: _outcome(2, "app"))
    monkeypatch.setattr(
        homebrew, "scan",
        lambda: ScanOutcome(
            tools=[Tool(name="ffmpeg", kind="formula", origin="homebrew"),
                   Tool(name="iterm2", kind="cask", origin="homebrew")],
            skipped=False),
    )
    monkeypatch.setattr(pathbins, "scan", lambda: _outcome(3, "bin"))
    monkeypatch.setattr(nodejs, "scan", lambda: _outcome(1, "npm"))
    monkeypatch.setattr(python, "scan",
                        lambda: ScanOutcome(tools=[], skipped=False))

    report = run_scan(conn)
    assert report.counts == {
        "apps": 2, "formula": 1, "cask": 1, "binary": 3, "npm": 1, "pipx": 0, "uv": 0,
    }
    assert report.skipped == []
    assert report.total == 8
    from toolscope.db import list_tools
    assert len(list_tools(conn)) == 8

    row = conn.execute(
        "SELECT counts_json FROM scan_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    data = json.loads(row[0])
    assert data["counts"] == report.counts
    assert data["skipped"] == []


def test_run_scan_brew_missing_skipped_not_raised(conn, monkeypatch):
    """brew 缺失：homebrew 计数 0 且标注 skipped，不抛异常。"""
    def boom():
        raise FileNotFoundError("brew")

    monkeypatch.setattr(apps, "scan", lambda: ScanOutcome(tools=[], skipped=False))
    monkeypatch.setattr(homebrew, "scan", boom)
    monkeypatch.setattr(pathbins, "scan", lambda: ScanOutcome(tools=[], skipped=False))
    monkeypatch.setattr(nodejs, "scan", lambda: ScanOutcome(tools=[], skipped=False))
    monkeypatch.setattr(python, "scan", lambda: ScanOutcome(tools=[], skipped=False))

    report = run_scan(conn)  # 不抛异常
    assert report.counts["formula"] == 0 and report.counts["cask"] == 0
    assert report.skipped == ["homebrew"]


def test_run_scan_rescan_preserves_first_seen(conn, monkeypatch):
    tool = Tool(name="ffmpeg", kind="formula", version="6.0", origin="homebrew")
    monkeypatch.setattr(apps, "scan", lambda: ScanOutcome([], False))
    monkeypatch.setattr(homebrew, "scan",
                        lambda: ScanOutcome([tool], False))
    monkeypatch.setattr(pathbins, "scan", lambda: ScanOutcome([], False))
    monkeypatch.setattr(nodejs, "scan", lambda: ScanOutcome([], False))
    monkeypatch.setattr(python, "scan", lambda: ScanOutcome([], False))

    run_scan(conn)
    first_seen = conn.execute(
        "SELECT first_seen FROM tools WHERE name='ffmpeg'"
    ).fetchone()[0]

    tool.version = "7.0"
    run_scan(conn)
    row = conn.execute(
        "SELECT version, first_seen FROM tools WHERE name='ffmpeg'"
    ).fetchone()
    assert row[0] == "7.0" and row[1] == first_seen
