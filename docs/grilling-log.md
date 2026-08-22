# Stage 1 质询记录（代跑模式）

> 代跑口径：Hermes 以用户代理身份应答所有 frontier 问题。依据 = 用户长期记忆（技术栈偏好、铁律、历史项目）+ 本次会话分析。
> 用户授权：「一切由你来拍板，无需来让我确定」。

## Round 1 — 产品形态与命名

| # | 问题 | ➡️ 推荐答案（代答） | 决策 |
|---|---|---|---|
| Q1 | 项目形态：MVP 还是完整版？ | 完整版（用户明示「尽可能做完整版」，开源作品向） | ✅ 完整版（Full mode，1–2 月交付节奏） |
| Q2 | 项目名？ | **ToolScope**（机器能力目录；scope out your machine's tools；此前使用无异议） | ✅ toolscope |
| Q3 | 目标用户优先级：自己 first 还是社区 first？ | 自己 first（0 号用户 dogfood），社区 second（开源传播）——与用户「先解决自己痛点」的一贯立场一致 | ✅ 自己 first |

## Round 2 — 技术栈与架构

| # | 问题 | ➡️ 推荐答案（代答） | 决策 |
|---|---|---|---|
| Q4 | 后端栈？ | Python 3.12 + FastAPI + Typer + sqlite3（标准库，无 ORM）——用户主力栈，上轮验证可行 | ✅ 锁定 |
| Q5 | 前端栈？ | React 18 + TS + Vite，手写 CSS（禁组件库/重型图表库）——符合前端铁律 | ✅ 锁定 |
| Q6 | 「桌面软件」的实现深度？ | 本地 daemon + Web 为核心；Electron 仅作薄壳（加载 localhost，自动拉起服务），放最后一个模块——满足「桌面软件」字面需求又不引入重维护 | ✅ Electron 薄壳，末位工单 |
| Q7 | 服务端口 / 数据目录？ | 端口 8421；数据目录 `~/.toolscope/`（db + usage.log） | ✅ |

## Round 3 — 功能边界

| # | 问题 | ➡️ 推荐答案（代答） | 决策 |
|---|---|---|---|
| Q8 | 扫描来源覆盖？ | 六来源：/Applications(+~/Applications) .app、brew formulae/casks、$PATH 可执行、npm -g、pipx、uv；全部优雅降级（命令缺失→跳过标注） | ✅ |
| Q9 | 扫描触发方式？ | 手动为主（CLI `scan` + Web 按钮）；不做定时/文件监听（P2 再议，避免常驻复杂度） | ✅ 手动触发 |
| Q10 | 使用度追踪机制？ | zsh preexec 钩子追加写 `~/.toolscope/usage.log`，聚合成 count/last_used；`hook-install` 幂等安装 | ✅ |
| Q11 | AI 能力描述（describe）依赖策略？ | OpenAI 兼容端点（env 配置 BASE_URL/API_KEY/MODEL），可选功能，无 key 明确报错 exit 2——符合「key 由用户提供」铁律 | ✅ |
| Q12 | MCP 形态？ | stdio server，官方 mcp SDK FastMCP，三工具：search_tools/get_tool/machine_stats | ✅ |
| Q13 | 卸载/删除功能做不做？ | 不做（只读目录产品），规避破坏性操作与权限问题——Out of scope | ✅ |
| Q14 | 跨机器同步？ | 不做——Out of scope | ✅ |
| Q15 | 开源协议 / README 语言？ | MIT；README 英文为主 + 中文说明段 | ✅ |

**Frontier 清空**。无悬而未决分支。
