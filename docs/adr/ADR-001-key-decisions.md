# ADR-001 — ToolScope 关键架构决策（合并记录）

状态：已接受 ｜ 日期：2026-08-22 ｜ 模式：完整版（Full）

## 背景

ToolScope 是 macOS 的「机器能力目录」：扫描本机应用与 CLI 工具，人通过本地 Web 看板浏览与能力搜索，AI Agent 通过 CLI(--json)/MCP 程序化查询。由 project-incubator 流水线代跑孵化。

## 决策记录

### D1 单进程本地架构：FastAPI daemon 同时服务 API 与静态前端
- 备选：(a) daemon + 独立前端 dev server；(b) 纯 CLI 无 Web
- 决策：(a) 变体——单 uvicorn 进程挂 `/api/*` 与 `frontend/dist` 静态托管，一条 `toolscope serve` 命令全起
- 理由：部署面最小（pipx 装完即用）、Agent 只需记一个端口；开发期 Vite proxy 到 8421

### D2 SQLite 标准库直用，不引 ORM
- 理由：三张表（tools/usage_events/scan_runs）+ UPSERT 语义简单；ORM 徒增依赖与魔法；符合项目「轻、可审计」定位

### D3 扫描器插件化：每个来源独立模块，统一返回 Tool 列表，失败静默降级
- 理由：brew/npm/pipx/uv 版本演进快，单一来源失效不能拖垮整体；解析逻辑抽纯函数便于 fixture 测试

### D4 重扫采用 UPSERT 保留 first_seen，不物理删除消失条目而是标记
- 理由：卸载时间线本身有价值（未来清理建议的数据基础）；避免扫描抖动丢历史

### D5 CLI 是一等公民：所有查询命令带 --json
- 理由：AI Agent（Claude Code/Codex/Hermes）是头号程序化消费者；人读表格只是 JSON 的渲染层

### D6 「桌面软件」= Electron 薄壳而非重客户端
- 理由：核心价值在目录数据与服务，不在壳；Electron 只做「加载 8421 + 自动拉起服务」两件事，置于最后工单，允许朴素

### D7 使用度追踪走 shell 钩子 + 追加式日志，不做守护进程监听
- 理由：preexec 钩子零常驻成本；日志行 `name ts` 极简可审计；隐私上数据不出本机

### D8 describe（LLM 能力描述）严格可选
- 理由：开源项目的 AI 功能必须「无 key 可用」；env 三变量配置，缺 key 明确报错退出码 2

## 后果

- 正面：依赖极简（fastapi/uvicorn/typer/mcp/httpx），单机可跑，测试面清晰
- 负面：PATH 扫描在工具多的机器上条目大（实测 1400+），前端必须默认分页 + 惰性详情
