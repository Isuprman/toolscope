"""T02 纯函数解析测试（fixture 驱动，无 subprocess 依赖）。"""
import json
import plistlib

from toolscope.models import Tool
from toolscope.scanner.apps import iter_app_bundles, parse_app_plist
from toolscope.scanner.homebrew import extract_descriptions, parse_brew_versions
from toolscope.scanner.nodejs import parse_npm_ls_json
from toolscope.scanner.pathbins import bins_from_dir, dedupe_by_basename
from toolscope.scanner.python import parse_pipx_list_json, parse_uv_tool_list

# ---------- apps ----------

def _make_bundle(tmp_path, name, version):
    bundle = tmp_path / f"{name}.app"
    (bundle / "Contents").mkdir(parents=True)
    plist = {
        "CFBundleName": name,
        "CFBundleShortVersionString": version,
        "CFBundleIdentifier": f"com.example.{name.lower()}",
    }
    (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))
    return bundle


def test_parse_app_plist(tmp_path):
    bundle = _make_bundle(tmp_path, "Pixelmator Pro", "2.1")
    raw = (bundle / "Contents" / "Info.plist").read_bytes()
    tool = parse_app_plist(raw, str(bundle), origin="/Applications")
    assert isinstance(tool, Tool)
    assert tool.name == "Pixelmator Pro"
    assert tool.kind == "app"
    assert tool.version == "2.1"
    assert tool.path == str(bundle)


def test_iter_app_bundles_finds_dot_apps(tmp_path):
    _make_bundle(tmp_path, "Foo", "1.0")
    (tmp_path / "notapp.txt").write_text("x")
    found = iter_app_bundles([tmp_path])
    assert [p.name for p in found] == ["Foo.app"]


def test_parse_app_plist_missing_fields_degrade(tmp_path):
    raw = plistlib.dumps({})  # 空 plist：字段缺省不炸
    tool = parse_app_plist(raw, "/Applications/Weird.app", origin="/Applications")
    assert tool.name == "Weird"  # 回退到 bundle 目录名
    assert tool.version is None


# ---------- homebrew ----------

def test_parse_brew_versions_formula():
    out = "ffmpeg 6.0 6.1\nwget 1.21\n\n"
    tools = parse_brew_versions(out, kind="formula")
    assert [t.name for t in tools] == ["ffmpeg", "wget"]
    assert tools[0].version == "6.0"  # 多版本取第一个
    assert tools[0].kind == "formula"
    assert tools[0].origin == "homebrew"


def test_parse_brew_versions_empty():
    assert parse_brew_versions("", kind="cask") == []


def test_extract_descriptions():
    info = {
        "formulae": [{"name": "ffmpeg", "desc": "Play, record, convert"}],
        "casks": [{"name": "iterm2", "desc": "Terminal emulator"}],
    }
    assert extract_descriptions(info) == {
        "ffmpeg": "Play, record, convert",
        "iterm2": "Terminal emulator",
    }


def test_extract_descriptions_new_brew_name_list():
    """新版 brew --json=v2 的 name 是数组；cask 可能只有 token。"""
    info = {
        "formulae": [{"name": ["ffmpeg"], "desc": "Convert"}],
        "casks": [{"token": "iterm2", "name": ["iTerm2"], "desc": "Terminal"}],
    }
    assert extract_descriptions(info) == {"ffmpeg": "Convert", "iterm2": "Terminal"}


def test_extract_descriptions_malformed_json_string():
    assert extract_descriptions("not json") == {}


# ---------- pathbins ----------

def test_bins_from_dir_caps_at_500(tmp_path):
    names = [f"tool{i}" for i in range(505)]
    tools = bins_from_dir(tmp_path, names)
    assert len(tools) == 500  # 单目录上限 500


def test_dedupe_by_basename_keeps_first():
    t1 = Tool(name="git", kind="binary", version=None, path="/usr/bin/git", origin="/usr/bin")
    t2 = Tool(name="git", kind="binary", version=None, path="/opt/bin/git", origin="/opt/bin")
    out = dedupe_by_basename([t1, t2])
    assert len(out) == 1 and out[0].path == "/usr/bin/git"


# ---------- nodejs ----------

def test_parse_npm_ls_json_filters_builtin():
    payload = {
        "dependencies": {
            "typescript": {"version": "5.4.5"},
            "npm": {"version": "10.0.0"},
            "corepack": {"version": "0.20.0"},
        }
    }
    tools = parse_npm_ls_json(json.dumps(payload))
    assert [t.name for t in tools] == ["typescript"]
    assert tools[0].kind == "npm" and tools[0].origin == "npm"
    assert tools[0].version == "5.4.5"


def test_parse_npm_ls_json_empty():
    assert parse_npm_ls_json(json.dumps({"dependencies": {}})) == []


# ---------- python ----------

def test_parse_pipx_list_json():
    payload = {
        "venvs": {
            "black": {"metadata": {"main_package": {"package": "black", "package_version": "24.4.2"}}},
            "poetry": {"metadata": {"main_package": {"package": "poetry", "package_version": "1.8.2"}}},
        }
    }
    tools = parse_pipx_list_json(json.dumps(payload))
    assert sorted(t.name for t in tools) == ["black", "poetry"]
    assert all(t.kind == "pipx" and t.origin == "pipx" for t in tools)
    assert tools[0].version  # 版本被解析


def test_parse_uv_tool_list():
    text = "black v24.4.2\n- provides: black, blackd\nruff v0.4.4\n"
    tools = parse_uv_tool_list(text)
    assert [(t.name, t.version) for t in tools] == [("black", "24.4.2"), ("ruff", "0.4.4")]
    assert all(t.kind == "uv" and t.origin == "uv" for t in tools)
