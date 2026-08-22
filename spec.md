# Spec — ToolScope

> 项目形态：完整版（Full mode）

## 1. Problem & Target Users

开发者的 Mac 上经年累月装了几十个 GUI 应用与上百个 CLI 工具（brew/npm/pipx/uv/散落 PATH），**经常忘记装过什么**。想用某个能力时（如「转视频」）想不起工具名；想清理时不知道哪些从未用过；AI Agent 接任务时无法快速得知「这台机器能做什么」。

- 用户画像：重度使用 Homebrew 与多语言包管理器的开发者 / AI Agent 重度用户；现状靠 `brew list` 文本墙和 Spotlight（只能按名字搜）凑合
- 首个验证场景：作者本人（0 号用户）日常「想不起工具名 → 能力搜索命中」与 Agent 会话中 `search --json` 查询

## 2. Core Value & Scope

用户使用后，能在 **30 秒内**完成一次「我有什么 / 它能干嘛 / 我用过没」的查询；AI Agent 能在**一次工具调用内**获得机器能力的结构化答案。

### 核心模块（module list）

- **scanner（扫描器）** — 六来源采集，统一 Tool 记录。数据模型见 §6。用户旅程：`toolscope scan` 或 Web 点按钮 → 13s 左右完成 → 各来源计数报告
- **catalog（存储层）** — SQLite 三表 + UPSERT；数据目录 `~/.toolscope/`
- **api（服务层）** — FastAPI `/api/*` 五端点 + frontend/dist 静态托管；端口 8421
- **cli（命令行）** — Typer 九命令，全部支持 `--json`（Agent 契约）
- **usage（使用度）** — zsh preexec 钩子 → `~/.toolscope/usage.log` 追加日志 → 聚合 count/last_used
- **describe（能力描述）** — 可选 LLM 批量生成一句话中文能力描述，写回 ai_description
- **mcp（Agent 接口）** — stdio MCP server，三工具
- **dashboard（Web 看板）** — React+TS：Dashboard 统计 / Tools 列表(搜索筛选排序) / Unused 视图 / 详情抽屉
- **desktop（桌面壳）** — Electron 薄壳：启动时拉起本地服务并加载 127.0.0.1:8421
- **export（导出）** — Brewfile 生成（casks+formulae 两段）

### 完整用户旅程

- **J1 人·找工具**：开 Web 看板 → 搜「video」→ 命中 ffmpeg 及关联包 → 点行开抽屉看版本/路径/描述/使用度
- **J2 人·清理**：打开 Unused 视图（90 天未用）→ 结合 export brewfile 备份后决定卸载清单
- **J3 Agent·查能力**：Claude Code 经 MCP 调 `search_tools("转码视频")` → 得结构化结果直接编入执行计划
- **J4 人·装机迁移**：新机器 `pipx install toolscope` → `scan` → `export brewfile > Brewfile` → `brew bundle` 还原

### 明确不做（Out of scope）

- 卸载/删除任何已安装软件（只读目录产品）
- 跨机器同步 / 云账号
- 定时自动扫描、文件系统监听触发
- Linux/Windows 支持（macOS 优先，代码不主动破坏可移植性但不测试）
- GUI 内嵌终端、工具用法教学（那是 tldr/navi 的领域）

## 3. Protocol — Agent 查询契约

- CLI JSON 输出统一信封：`{"items":[...], "total": N}`；单对象命令直接返回对象
- Tool 对象字段：`id, name, kind, version, path, origin, description, ai_description, usage:{count,last_used}|null`
- MCP 工具：`search_tools(query, kind?)` → 同信封；`get_tool(name)` → 单对象或 null；`machine_stats()` → `{total, by_kind, never_used}`
- 错误约定：无 key 调 describe → stderr 提示配置方法 + exit code 2；来源管理器缺失 → 该来源跳过并在 scan 报告计 0

## 4. Acceptance Criteria

- [ ] 在装有 Homebrew 的 Mac 上 `toolscope scan` ≤60s 完成，输出各来源计数，总数>0
- [ ] brew 缺失的机器上 scan 不报错，homebrew 计数为 0 并标注 skipped
- [ ] `toolscope search video --json` 输出可被 `json.loads` 解析且 items 含 ffmpeg 类条目
- [ ] Web 看板三个视图可用：统计卡片数字与 `/api/stats` 一致；列表搜索防抖生效；点击行出详情抽屉
- [ ] `hook-install` 幂等：重复执行 ~/.zshrc 不出现重复块；钩子生效后敲命令产生 usage.log 行
- [ ] 未配 key 时 `describe` 以 exit 2 退出且 stderr 含配置指引
- [ ] MCP stdio server 能完成一次 initialize + tools/list + search_tools 调用往返
- [ ] Electron 壳能拉起服务并展示看板（手工验收项）
- [ ] pytest 全绿；前端 tsc 零错

## 5. Release Plan & Phase Boundaries

- **Phase A 地基**：骨架/DB/模型 → 扫描器（T01–T02）
- **Phase B 服务与接口**：API → CLI → usage/describe/export/doctor（T03–T06, T08）
- **Phase C Agent 与界面**：MCP → 前端（T07, T09）
- **Phase D 收口**：Electron 壳 → OSS 门面（README/LICENSE/CI）→ 发布打标（T10–T12）
- 不可删的核心：六来源扫描器、--json CLI、五端点 API、三视图看板——任一缺失不算完整版

## 6. 数据模型（权威定义）

```
tools(id PK, name TEXT NOT NULL, kind TEXT NOT NULL, version TEXT,
      path TEXT, origin TEXT, description TEXT DEFAULT '',
      ai_description TEXT DEFAULT '',
      first_seen TIMESTAMP, updated_at TIMESTAMP,
      UNIQUE(name, kind, origin))
usage_events(id PK, name TEXT, ts INTEGER)          -- 追加式，来自 usage.log 导入
scan_runs(id PK, started_at, finished_at, counts_json TEXT)
```

重扫语义：`(name, kind, origin)` 命中则 UPDATE version/path/updated_at，否则 INSERT（first_seen=now）。消失的条目不删除。

## 7. Review Protocol（每工单双轴评审）

- Standards 轴：目录/命名符合本 spec 结构、无越界重构、无引入禁用依赖（ORM/UI 库/图表库）、错误处理遵循优雅降级
- Spec 轴：逐条对照工单内嵌验收标准；测试覆盖公共契约（happy+边界+失败分支）；无 Out-of-scope 功能混入
- 输出：两轴并列 ✅/❌ 清单，❌ 必须修复后复审，不得豁免
