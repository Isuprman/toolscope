"""mcp 子包：stdio MCP server（实现见 mcp_server.py）。"""
from .mcp_server import build_server, run_server

__all__ = ["build_server", "run_server"]
