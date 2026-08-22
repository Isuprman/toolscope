# ToolScope v0.1.0 验证记录（T12 · 2026-08-22）

> 测试人：Hermes（实现后独立测试轮）。发布动作（push/PyPI/GitHub 仓库）按用户指示冻结，待黑盒测试后决定。

## 一、自动化

| 项 | 结果 |
|---|---|
| pytest 全套件 | ✅ 121 passed（T01-T11 累计 118 + 本轮回归 3） |
| 前端 tsc + vite build | ✅ 零错误，152KB bundle |
| 工单完成度 | ✅ T01–T11 共 11 张全部 status: done，评审文件齐 |

## 二、真机功能冒烟（macOS，真实数据）

| 项 | 结果 |
|---|---|
| toolscope scan | ✅ 14s，六来源：app 17 / formula 111 / cask 4 / binary 1351 / npm 3 / pipx 0(skipped) / uv 0，total 1486 |
| serve + GET / | ✅ 200 text/html（dist 同源托管，title ToolScope） |
| /api/stats | ✅ total 1486、by_kind 五类、last_scan 时间正确 |
| /api/tools?kind=formula | ✅ 111 条，信封结构合规 |
| /api/search 单词 | ✅ video → ffmpeg 命中 |
| /api/usage/log | ✅ 合法 JSON（未装钩子时为空聚合） |
| CLI list --json | ✅ 信封可解析 |
| CLI info ffmpeg --json | ✅ ffmpeg 8.1.1 完整字段 |
| CLI search --json 多词 | ✅「convert video」→ ffmpeg（本轮修复后） |
| MCP stdio 往返 | ✅ initialize → tools/list(3 工具) → search_tools 命中 → machine_stats 1486，全程真实子进程 |
| describe 无 key | ✅ exit 2，stderr 含三环境变量配置指引 |
| export | ✅ 115 行 Brewfile（4 casks + 111 formulae），首行含 brew bundle 恢复提示 |
| doctor | ✅ 六项检查：pipx missing 优雅降级、frontend ok、db 1486 条 |

## 三、本轮发现并修复的缺陷

1. **多词搜索失效**（契约级）：query.py 原为整串 LIKE，「convert video」这类自然语言查询恒空。修复：按空格拆词 AND 语义，每词命中任一文本列即可。回归测试 test_search_multi_token_is_and_semantics。
2. **CLI list 缺 --kind/--sort/--limit**：与 spec §3 契约不符（API 层支持但未接线到 CLI）。修复：list_cmd 补三选项透传 filter_tools。回归测试 ×2。
3. （非缺陷）`toolscope export` 不接受「brewfile」位置参数——初测误调用；README 文档与实现一致。

## 四、遗留与黑盒测试建议项

- Electron 桌面壳 GUI：开发侧已用 E2E 打标法验证（窗口加载+防二次拉起），请实机双击验收
- hook-install：会写入真实 ~/.zshrc（幂等有测试保证），建议黑盒阶段亲自安装并敲几条命令看 Unused 视图变化
- describe 真实 LLM 路径：需配 TOOLSCOPE_LLM_API_KEY 后跑一次看中文描述质量
- mcp 在 stdin 立即 EOF 时最后一个响应可能不落盘（T11 报告已知，保持连接时正常）
