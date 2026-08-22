"""T06 describe 测试：无 key exit2+配置指引、mock LLM 批量补齐并跳过已有描述、
超时/单批失败不中断整体、≤15 字截断、CLI 接线。
LLM 一律经 httpx.MockTransport 注入，测试全程不出网。
"""
import json

import httpx
import pytest
from typer.testing import CliRunner

from toolscope.cli import app
from toolscope.db import connect, upsert_tool
from toolscope.describe import MissingApiKeyError, generate, missing_tools
from toolscope.models import Tool

runner = CliRunner()

BLANK_NAMES = [f"tool{i:02d}" for i in range(25)]  # 25 个空白条目 → 20+5 两批


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """数据目录重定向 + 清空 LLM 三环境变量，落临时库种子数据。"""
    monkeypatch.setenv("TOOLSCOPE_HOME", str(tmp_path))
    for var in ("TOOLSCOPE_LLM_API_KEY", "TOOLSCOPE_LLM_BASE_URL",
                "TOOLSCOPE_LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
    c = connect(tmp_path / "toolscope.db")
    for name in BLANK_NAMES:
        upsert_tool(c, Tool(name=name, kind="formula", version="1.0"))
    # 一条只有人工描述、一条只有 AI 描述——均应被跳过
    upsert_tool(c, Tool(name="ffmpeg", kind="formula",
                        description="video converter"))
    upsert_tool(c, Tool(name="rg", kind="binary", ai_description="代码搜索"))
    c.close()
    return tmp_path


def _ok_client(**kw):
    """MockTransport：按请求里的名单回 JSON 映射，可选超长描述/失败注入。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if kw.get("fail_first") and calls["n"] == 1:
            if kw.get("raise_connect_error"):
                raise httpx.ConnectError("boom", request=request)
            return httpx.Response(kw.get("fail_status", 500), json={"e": "x"})
        assert request.headers["Authorization"] == f"Bearer {kw.get('key', 'sk-test')}"
        assert request.url.path.endswith("/chat/completions")
        asked = json.loads(json.loads(request.content)["messages"][-1]["content"])
        long_desc = "这是一个远远超过十五个字上限的能力描述文本用来验证截断"
        return httpx.Response(200, json={"choices": [{
            "message": {"content": json.dumps(
                {it["name"]: long_desc if kw.get("long") else f"{it['name']}处理"
                 for it in asked}, ensure_ascii=False)},
        }]})

    return httpx.Client(transport=httpx.MockTransport(handler),
                        base_url="https://llm.test/v1"), calls


# ---------- 选择逻辑 ----------

def test_missing_tools_selects_only_blank_entries(home):
    c = connect(home / "toolscope.db")
    try:
        names = {t.name for t in missing_tools(c)}
    finally:
        c.close()
    assert names == set(BLANK_NAMES)
    assert "ffmpeg" not in names and "rg" not in names


# ---------- happy path ----------

def test_generate_fills_all_blank_batches_skips_described(home):
    c = connect(home / "toolscope.db")
    try:
        client, calls = _ok_client()
        summary = generate(c, api_key="sk-test", client=client)
        assert summary == {"updated": 25, "failed_batches": 0}
        assert calls["n"] == 2  # 20+5 两批
        rows = {r["name"]: r["ai_description"]
                for r in c.execute(
                    "SELECT name, ai_description FROM tools").fetchall()}
        assert all(rows[n] for n in BLANK_NAMES)
        assert rows["ffmpeg"] == "" and rows["rg"] == "代码搜索"  # 跳过不改写
    finally:
        c.close()


def test_generate_reads_key_from_env(home, monkeypatch):
    monkeypatch.setenv("TOOLSCOPE_LLM_API_KEY", "sk-env")
    c = connect(home / "toolscope.db")
    try:
        client, _ = _ok_client(key="sk-env")
        assert generate(c, client=client)["updated"] == 25
    finally:
        c.close()


def test_generate_without_key_raises_before_any_http(home):
    c = connect(home / "toolscope.db")
    try:
        with pytest.raises(MissingApiKeyError):
            generate(c)  # 无 client 注入也无 key：必须在出网前抛错
    finally:
        c.close()


# ---------- 失败分支：逐批容错 ----------

@pytest.mark.parametrize("raise_connect_error", [False, True],
                         ids=["http-500", "connect-error"])
def test_single_batch_failure_does_not_abort_rest(home, raise_connect_error):
    c = connect(home / "toolscope.db")
    try:
        client, calls = _ok_client(fail_first=True,
                                   raise_connect_error=raise_connect_error)
        summary = generate(c, api_key="sk-test", client=client)
        assert summary["failed_batches"] == 1
        assert summary["updated"] == 5  # 第二批照常完成
        assert calls["n"] == 2
    finally:
        c.close()


def test_unparseable_llm_reply_counts_as_failed_batch(home):
    def bad_then_ok(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [
            {"message": {"content": "抱歉我无法以 JSON 回答"}}]})

    c = connect(home / "toolscope.db")
    try:
        client = httpx.Client(transport=httpx.MockTransport(bad_then_ok),
                              base_url="https://llm.test/v1")
        summary = generate(c, api_key="sk-test", client=client)
        assert summary["updated"] == 0
        assert summary["failed_batches"] == 2
    finally:
        c.close()


# ---------- 边界：≤15 字 ----------

def test_generated_description_capped_at_15_chars(home):
    c = connect(home / "toolscope.db")
    try:
        client, _ = _ok_client(long=True)
        generate(c, api_key="sk-test", client=client)
        row = c.execute("SELECT ai_description FROM tools WHERE name=?",
                        (BLANK_NAMES[0],)).fetchone()
        assert 0 < len(row["ai_description"]) <= 15
    finally:
        c.close()


def test_empty_db_is_noop(home):
    monkey_conn = connect(home / "toolscope.db")
    monkey_conn.execute("DELETE FROM tools")
    monkey_conn.commit()
    try:
        client, calls = _ok_client()
        assert generate(monkey_conn, api_key="sk-test", client=client) == {
            "updated": 0, "failed_batches": 0}
        assert calls["n"] == 0
    finally:
        monkey_conn.close()


# ---------- CLI 接线 ----------

def test_cli_describe_without_key_exit_2_with_env_guidance(home):
    r = runner.invoke(app, ["describe"])
    assert r.exit_code == 2
    for var in ("TOOLSCOPE_LLM_API_KEY", "TOOLSCOPE_LLM_BASE_URL",
                "TOOLSCOPE_LLM_MODEL"):
        assert var in r.stderr


def test_cli_describe_happy_reports_updated_count(home, monkeypatch):
    monkeypatch.setenv("TOOLSCOPE_LLM_API_KEY", "sk-test")

    def fake_generate(conn, **kw):
        return {"updated": 25, "failed_batches": 0}

    monkeypatch.setattr("toolscope.describe.generate", fake_generate)
    r = runner.invoke(app, ["describe"])
    assert r.exit_code == 0
    assert "25" in r.stdout
