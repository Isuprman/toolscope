"""Typer CLI：九命令全部接通后端；--json 输出遵循 spec §3 Agent 契约。"""
from __future__ import annotations

import json
from pathlib import Path

import typer

from . import db
from .config import list_providers
from .doctor import render_table, run_checks
from .query import (
    envelope,
    filter_tools,
    find_by_name,
    machine_stats,
    tool_payload,
    usage_stats,
)
from .scanner import run_scan

app = typer.Typer(
    name="toolscope",
    help="扫描 Mac 上的全部工具，供人与 AI Agent 查询。",
    no_args_is_help=True,
)


def _emit(obj: dict, as_json: bool) -> None:
    """按 Agent 契约输出 JSON 或人读文本。"""
    if as_json:
        typer.echo(json.dumps(obj, ensure_ascii=False))
    else:
        if "items" in obj and isinstance(obj["items"], list):
            for item in obj["items"]:
                typer.echo(_tool_line(item))
            typer.echo(f"共 {obj['total']} 条")
        else:
            for line in _render_object(obj):
                typer.echo(line)


def _tool_line(item: dict) -> str:
    usage = f"  used×{item['usage']['count']}" if item.get("usage") else ""
    version = item.get("version") or "-"
    return f"{item['name']:<24} {item['kind']:<8} {version:<12}{usage}"


def _render_object(obj: dict) -> list[str]:
    lines = []
    for key, value in obj.items():
        if isinstance(value, dict):
            lines.append(f"{key}:")
            lines += [f"  {k}: {v}" for k, v in value.items()]
        else:
            lines.append(f"{key}: {value}")
    return lines


@app.command()
def scan() -> None:
    """扫描六来源并入库，输出各来源计数报告。"""
    conn = db.connect()
    try:
        report = run_scan(conn)
    finally:
        conn.close()
    for kind, count in report.counts.items():
        typer.echo(f"{kind}: {count}")
    for source in report.skipped:
        typer.secho(f"skipped: {source}", fg=typer.colors.YELLOW)
    typer.echo(f"total: {report.total}")


@app.command("list")
def list_cmd(
    json_output: bool = typer.Option(
        False, "--json", help="输出 Agent 契约信封 JSON"),
    kind: str | None = typer.Option(
        None, "--kind", help="按类型筛选：app/formula/cask/binary/npm/pipx/uv"),
    sort: str = typer.Option(
        "name", "--sort", help="排序：name（名称）或 recent（最近更新）"),
    unused_days: int = typer.Option(
        None, "--unused-days", min=0,
        help="只看 N 天未用（含从未使用）的条目"),
    limit: int = typer.Option(50, "--limit", min=1, help="返回条数上限"),
) -> None:
    """列出已收录工具（支持类型筛选、未用天数与排序）。"""
    conn = db.connect()
    try:
        stats = usage_stats(conn)
        tools = filter_tools(conn, kind=kind, unused_days=unused_days, sort=sort)
        items = [tool_payload(t, stats.get(t.name)) for t in tools[:limit]]
    finally:
        conn.close()
    _emit(envelope(items), json_output)


@app.command()
def search(
    query: str = typer.Argument(..., help="能力关键词"),
    json_output: bool = typer.Option(False, "--json", help="输出信封 JSON"),
) -> None:
    """能力搜索：跨 name/description/ai_description。"""
    conn = db.connect()
    try:
        stats = usage_stats(conn)
        items = [tool_payload(t, stats.get(t.name))
                 for t in filter_tools(conn, q=query)]
    finally:
        conn.close()
    _emit(envelope(items), json_output)


@app.command()
def info(
    name: str = typer.Argument(..., help="工具名"),
    json_output: bool = typer.Option(False, "--json", help="输出单对象 JSON"),
) -> None:
    """查看单个工具详情；无命中时以非零码退出。"""
    conn = db.connect()
    try:
        tool = find_by_name(conn, name)
        stat = usage_stats(conn).get(tool.name) if tool else None
    finally:
        conn.close()
    if tool is None:
        typer.secho(f"未找到名为「{name}」的工具；可先运行 toolscope scan。",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    _emit(tool_payload(tool, stat), json_output)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="监听地址"),
    port: int = typer.Option(8421, help="监听端口"),
) -> None:
    """启动本地 API 服务与看板。"""
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(), host=host, port=port, log_level="info")


@app.command()
def stats(json_output: bool = typer.Option(
        False, "--json", help="输出统计 JSON")) -> None:
    """机器能力总览：总数、分类计数、从未使用数。"""
    conn = db.connect()
    try:
        body = machine_stats(conn)
    finally:
        conn.close()
    _emit(body, json_output)


@app.command()
def mcp() -> None:
    """启动 stdio MCP server（供 AI Agent 接入）。"""
    try:
        from .mcp import run_server
    except ImportError:
        typer.secho("未安装 mcp SDK；请执行 pip install 'toolscope[mcp]' 后重试。",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    run_server()


@app.command()
def describe() -> None:
    """（可选）用 LLM 为空白条目批量生成一句话中文能力描述。"""
    from . import describe as describe_mod

    conn = db.connect()
    try:
        try:
            summary = describe_mod.generate(conn)
        except describe_mod.MissingApiKeyError:
            typer.secho(describe_mod.config_guidance(),
                        fg=typer.colors.RED, err=True)
            raise typer.Exit(code=describe_mod.EXIT_CONFIG)
    finally:
        conn.close()
    typer.echo(f"已补齐 {summary['updated']} 条描述；"
               f"失败批次 {summary['failed_batches']}。")


@app.command()
def hook() -> None:
    """打印 zsh preexec 使用度钩子片段（可手动粘贴进 rc 文件）。"""
    from .usage import hook_snippet

    typer.echo(hook_snippet())


@app.command("hook-install")
def hook_install() -> None:
    """幂等安装使用度钩子到 ~/.zshrc（已存在则跳过）。"""
    from pathlib import Path

    from .usage import install_hook

    status = install_hook()
    if status == "already-installed":
        typer.secho("钩子已存在，跳过（~/.zshrc 仅保留一块）。",
                    fg=typer.colors.YELLOW)
    else:
        typer.secho(f"钩子已写入 {Path.home() / '.zshrc'}；"
                    "重开终端或 source ~/.zshrc 生效。",
                    fg=typer.colors.GREEN)


@app.command()
def export(
    out: Path = typer.Option(None, "--out", help="写入文件路径；缺省打印到 stdout"),
    json_output: bool = typer.Option(False, "--json", help="输出条目信封 JSON"),
) -> None:
    """导出 Brewfile（casks 段与 formulae 段）。"""
    from .export import collect_brewfile, render_brewfile

    conn = db.connect()
    try:
        entries = collect_brewfile(conn)
    finally:
        conn.close()

    def _items() -> list[dict]:
        return ([{"kind": "cask", "name": n} for n in entries["casks"]]
                + [{"kind": "formula", "name": n} for n in entries["formulae"]])

    if json_output:
        typer.echo(json.dumps(envelope(_items()), ensure_ascii=False))
        return

    content = render_brewfile(entries)
    if out is not None:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
        typer.secho(f"Brewfile 已写入 {out}", fg=typer.colors.GREEN)
    else:
        typer.echo(content, nl=False)


@app.command()
def doctor(
    json_output: bool = typer.Option(False, "--json", help="输出体检结果信封 JSON"),
) -> None:
    """环境体检：来源管理器可用性、前端构建、数据库健康度。"""
    conn = db.connect()
    try:
        checks = run_checks(conn)
    finally:
        conn.close()
    if json_output:
        typer.echo(json.dumps(
            envelope([c.payload() for c in checks]), ensure_ascii=False))
        return
    typer.echo(render_table(checks))


# ---------- config：LLM 配置（与 Web 设置页同源） ----------

config_app = typer.Typer(help="查看/修改 LLM 配置（describe 等功能的模型与 Key）。")
app.add_typer(config_app, name="config")


@config_app.callback(invoke_without_command=True)
def config_callback(ctx: typer.Context) -> None:
    """无子命令时展示当前配置（Key 打码）。"""
    if ctx.invoked_subcommand is None:
        config_show()


@config_app.command("show")
def config_show() -> None:
    """展示当前 LLM 配置；Key 只回打码值。"""
    from . import config as config_mod

    payload = config_mod.settings_payload()
    typer.echo(f"provider: {payload['provider']}")
    typer.echo(f"base_url: {payload['base_url']}")
    typer.echo(f"model:    {payload['model']}")
    if payload["has_key"]:
        source = "环境变量" if payload["from_env"] else "credentials 文件"
        typer.echo(f"api_key:  {payload['api_key_masked']}（来源：{source}）")
    else:
        typer.echo("api_key:  未配置（运行 toolscope config set api-key）")


_CONFIG_ITEMS = ("provider", "base-url", "model", "api-key", "clear-api-key")


@config_app.command("set")
def config_set(
    item: str = typer.Argument(..., help=" | ".join(_CONFIG_ITEMS)),
    value: str = typer.Argument(None, help="api-key 可省略，进入交互式输入"),
) -> None:
    """设置单项配置；切供应商时自动带出默认 base_url 与模型。"""
    from . import config as config_mod

    if item not in _CONFIG_ITEMS:
        typer.secho(f"未知配置项「{item}」；可选：{'、'.join(_CONFIG_ITEMS)}",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    if item == "api-key":
        # 不带值时交互输入：避免 Key 进 shell 历史或被 ps 看到
        key = value or typer.prompt("API Key（输入不回显）", hide_input=True)
        if not key.strip():
            typer.secho("Key 为空，未保存。", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        config_mod.set_api_key(key)
        typer.secho(f"API Key 已保存到 {config_mod.credentials_path()}（0600）",
                    fg=typer.colors.GREEN)
        return

    if item == "clear-api-key":
        config_mod.clear_api_key()
        typer.secho("已删除本机保存的 API Key。", fg=typer.colors.GREEN)
        return

    if not value:
        typer.secho("缺少值；例如 toolscope config set provider deepseek",
                    fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    if item == "provider":
        provider = config_mod.get_provider(value)
        if provider is None:
            ids = "、".join(p["id"] for p in list_providers())
            typer.secho(f"未知供应商「{value}」；可选：{ids}",
                        fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
        config_mod.save_settings({
            "provider": value, "base_url": provider["base_url"],
            "model": provider["default_model"]})
        typer.secho(f"供应商已切到 {provider['name']}；"
                    f"base_url={provider['base_url']}，"
                    f"模型={provider['default_model']}",
                    fg=typer.colors.GREEN)
        return

    key = "base_url" if item == "base-url" else item
    config_mod.save_settings({key: value})
    typer.secho(f"{key} 已更新为 {value}", fg=typer.colors.GREEN)


@config_app.command("test")
def config_test() -> None:
    """用当前配置发一个最小请求验证连通；失败以非零码退出。"""
    from . import describe as describe_mod

    ok, detail = describe_mod.test_connection()
    typer.echo(detail)
    if not ok:
        raise typer.Exit(code=1)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
