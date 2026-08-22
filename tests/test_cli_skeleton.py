"""T01 CLI 骨架测试：python -m toolscope.cli --help 与 entry point 不报错。"""
import subprocess
import sys


def test_module_help_runs():
    r = subprocess.run(
        [sys.executable, "-m", "toolscope.cli", "--help"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0
    assert "Usage" in r.stdout


def test_entry_point_installed():
    from pathlib import Path

    exe = Path(sys.executable).parent / "toolscope"
    r = subprocess.run(
        [str(exe), "--help"], capture_output=True, text=True, timeout=30
    )
    assert r.returncode == 0
