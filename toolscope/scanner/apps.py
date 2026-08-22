"""来源：/Applications 与 ~/Applications 下的 .app 应用（plistlib 解析 Info.plist）。"""
from __future__ import annotations

import plistlib
from pathlib import Path

from ..models import ScanOutcome, Tool

APP_ROOTS = [Path("/Applications"), Path.home() / "Applications"]


def parse_app_plist(plist_data: bytes, bundle_path: str, origin: str) -> Tool:
    try:
        info = plistlib.loads(plist_data)
    except Exception:
        info = {}
    name = info.get("CFBundleName") or Path(bundle_path).stem
    version = info.get("CFBundleShortVersionString") or info.get("CFBundleVersion")
    return Tool(
        name=str(name), kind="app",
        version=str(version) if version else None,
        path=bundle_path, origin=origin,
    )


def iter_app_bundles(roots: list[Path] | None = None) -> list[Path]:
    bundles: list[Path] = []
    for root in (roots or APP_ROOTS):
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if child.suffix == ".app" and child.is_dir():
                bundles.append(child)
    return bundles


def scan() -> ScanOutcome:
    tools: list[Tool] = []
    for bundle in iter_app_bundles():
        plist_path = bundle / "Contents" / "Info.plist"
        try:
            raw = plist_path.read_bytes()
        except OSError:
            raw = b""
        tools.append(parse_app_plist(raw, str(bundle), origin=str(bundle.parent)))
    return ScanOutcome(tools=tools)
