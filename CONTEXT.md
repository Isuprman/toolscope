# CONTEXT.md — 领域词汇表

| 术语 | 含义 |
|---|---|
| **Tool（工具条目）** | 被扫描收录的一个应用或命令行工具，含 name/kind/version/path/origin |
| **kind** | 条目类型：`app`（.app 应用）、`formula`/`cask`（Homebrew）、`binary`（$PATH 可执行）、`npm`、`pipx`、`uv` |
| **origin** | 条目来源：管理器名（homebrew/npm）或所在目录绝对路径（PATH 扫描） |
| **Scan（扫描）** | 手动触发的全量采集动作，UPSERT 更新 tools 表，保留 first_seen，写 scan_runs |
| **能力描述（ai_description）** | LLM 生成的一句话「这个工具能干什么」，可选功能，存于条目上 |
| **使用度（usage）** | shell preexec 钩子记录的命令调用事件聚合：count + last_used；未装钩子时全部视为 never_used |
| **never_used** | 无任何使用事件的条目；Unused 视图的数据源 |
| **能力搜索** | 跨 name/description/ai_description 的 LIKE 查询——回答「这台机器能做 X 吗」 |
| **数据目录** | `~/.toolscope/`：toolscope.db 与 usage.log 的家 |
| **Agent 消费者** | 通过 `--json` 输出或 MCP server 程序化查询本机的 AI 编码代理 |
