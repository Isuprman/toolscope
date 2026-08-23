/** 引导页：纯静态说明书。结构：开场、左右分栏的快速上手+核心概念、
 *  Agent 接入、命令速查、FAQ。 */

function Code({ children }: { children: string }) {
  return <code className="mono inline-code">{children}</code>
}

export function GuideView() {
  return (
    <section className="guide-view">
      <div className="guide-hero card">
        <h1 className="guide-title">ToolScope 使用引导</h1>
        <p>
          ToolScope 把你 Mac 上的 GUI 应用与命令行工具（来自
          Homebrew、npm、pipx、uv、/Applications 和{' '}
          <Code>$PATH</Code>）统一收录进本地 SQLite
          数据库，回答三个问题：
        </p>
        <ul className="guide-questions">
          <li>
            <strong>我装过什么？</strong> 列表页可筛选、排序、翻页浏览全部条目。
          </li>
          <li>
            <strong>它能干嘛？</strong>{' '}
            能力搜索按名称与描述匹配，搜「视频」就能找到 ffmpeg；
            顶栏按 <Code>⌘K</Code> 可从任何位置直达。
          </li>
          <li>
            <strong>我用过没？</strong>{' '}
            使用度追踪标记每个工具的使用次数与最近使用时间，未使用视图给出清理候选。
          </li>
        </ul>
        <p className="muted">
          本产品完全只读：只记录与查询，不会卸载或修改任何已安装的工具。
        </p>
      </div>

      <div className="guide-split">
        <div className="guide-split-left">
          <h2 className="panel-title">快速上手三步</h2>
          <ol className="guide-steps">
            <li className="card">
              <div className="step-name">扫描入库</div>
              <p>
                在总览页点「立即扫描」（或按 <Code>⌘K</Code>{' '}
                输入「扫描」），或在终端运行 <Code>toolscope scan</Code>。
                六个来源一次采集完毕，缺失的来源自动跳过、不会报错。
              </p>
            </li>
            <li className="card">
              <div className="step-name">安装使用度钩子（可选但推荐）</div>
              <p>
                终端运行 <Code>toolscope hook-install</Code>{' '}
                并新开一个窗口。此后每条命令都会被记录，「未使用」与「统计」才有数据可看。
              </p>
            </li>
            <li className="card">
              <div className="step-name">查询与整理</div>
              <p>
                用搜索找工具、用「未使用」找清理候选、在总览页「导出
                Brewfile」备份你的 Homebrew 环境。
              </p>
            </li>
          </ol>
        </div>

        <div className="guide-split-right">
          <h2 className="panel-title">核心概念</h2>
          <div className="concept-cards">
            <div className="card concept-card">
              <h3>扫描与六来源</h3>
              <p>
                扫描采集 /Applications 应用、Homebrew formula/cask、
                <Code>$PATH</Code> 可执行文件、npm 全局包、pipx 与 uv
                工具，按「名称+类型+来源」去重后写入本地数据库；重复扫描只更新版本信息，
                条目首次被发现的时间（first_seen）永远保留。
              </p>
            </div>
            <div className="card concept-card">
              <h3>使用度钩子是什么</h3>
              <p>
                钩子是一段写入 <Code>~/.zshrc</Code> 的 zsh
                脚本：每条命令执行前，把「命令名 + 时间戳」追加到本地日志
                <Code>~/.toolscope/usage.log</Code>。它是「未使用」视图与统计数据的唯一来源，
                不装钩子时所有工具都会显示为从未使用。
              </p>
              <p className="muted">
                隐私承诺：日志只落在你自己的数据目录，不上传任何远端。
              </p>
            </div>
            <div className="card concept-card">
              <h3>Brewfile 是干嘛的</h3>
              <p>
                Brewfile 是 Homebrew 官方支持的环境清单文件。总览页「导出
                Brewfile」会把库中全部 formula 与 cask
                生成这份清单；换电脑或重装系统时，一句{' '}
                <Code>brew bundle --file Brewfile</Code>{' '}
                即可把整套工具原样装回来。
              </p>
            </div>
            <div className="card concept-card">
              <h3>能力描述（可选）</h3>
              <p>
                在「设置」页选择供应商、模型并填写 API Key（或终端运行{' '}
                <Code>toolscope config</Code>），再执行{' '}
                <Code>toolscope describe</Code>{' '}
                即可用大模型为没有描述的工具补一句话中文能力说明。补完后能力搜索可按中文关键词命中，
                例如搜「压缩」。Key 以 0600 权限存于本机，无需放进环境变量。
              </p>
            </div>
          </div>
        </div>
      </div>

      <h2 className="panel-title guide-section-title">给 AI Agent 的接入方式</h2>
      <div className="card guide-agent">
        <p>
          本机工具清单同样开放给 AI 编码代理，两条接入路径共用同一套 JSON 契约：
        </p>
        <ul>
          <li>
            <strong>CLI：</strong>所有列表命令支持 <Code>--json</Code>，输出{' '}
            <Code>{'{"items": [...], "total": N}'}</Code>{' '}
            信封，例如 <Code>toolscope search video --json</Code>。
          </li>
          <li>
            <strong>MCP：</strong>安装 <Code>pipx install "toolscope[mcp]"</Code>{' '}
            后，把下面的配置注册给你的 MCP 客户端，即可获得{' '}
            <Code>search_tools</Code> / <Code>get_tool</Code> /{' '}
            <Code>machine_stats</Code> 三个工具：
          </li>
        </ul>
        <pre className="snippet">{`{
  "mcpServers": {
    "toolscope": {
      "command": "toolscope",
      "args": ["mcp"]
    }
  }
}`}</pre>
      </div>

      <h2 className="panel-title guide-section-title">常用命令速查</h2>
      <table className="tool-table guide-cmd-table">
        <thead>
          <tr>
            <th>命令</th>
            <th>作用</th>
            <th>看板对应功能</th>
          </tr>
        </thead>
        <tbody>
          {[
            ['toolscope scan', '扫描六来源并入库', '总览「立即扫描」/ ⌘K 动作'],
            ['toolscope list', '列出全部工具', '列表页'],
            ['toolscope search 关键词', '能力搜索', '列表页搜索框 / ⌘K'],
            ['toolscope info 名称', '单个工具详情', '点击列表行打开的详情抽屉'],
            ['toolscope stats', '总数/分类/从未使用', '总览统计卡'],
            ['toolscope hook-install', '安装使用度钩子', '统计页「使用度钩子」'],
            ['toolscope export', '导出 Brewfile', '总览「导出 Brewfile」/ ⌘K 动作'],
            ['toolscope doctor', '环境体检', '总览「环境体检」面板'],
            ['toolscope config', '配置模型与 API Key', '设置页'],
            ['toolscope describe', 'LLM 补齐能力描述', '暂无（仅终端，依赖设置）'],
            ['toolscope mcp', '启动 MCP 服务', '暂无（供 Agent 使用）'],
          ].map(([cmd, what, ui]) => (
            <tr key={cmd}>
              <td className="mono">{cmd}</td>
              <td>{what}</td>
              <td className="muted">{ui}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2 className="panel-title guide-section-title">常见问题</h2>
      <div className="card guide-faq">
        <dl>
          <dt>为什么扫描报告里某个来源是 0 或显示 skipped？</dt>
          <dd>
            对应管理器未安装（如没装 pipx）时，该来源计 0
            跳过，不影响其余来源。可运行 <Code>toolscope doctor</Code>{' '}
            或在总览页查看体检结果确认。
          </dd>
          <dt>卸载过的工具为什么还在库里？</dt>
          <dd>
            扫描只新增和更新、从不删除条目；消失的条目保留在库中作为历史记录，
            其 first_seen 仍是最初被发现的时间。
          </dd>
          <dt>装了钩子，为什么使用度没有变化？</dt>
          <dd>
            钩子只对新打开的终端生效；请新开窗口或先执行{' '}
            <Code>source ~/.zshrc</Code>。
          </dd>
          <dt>「未使用」列表一定可以卸载吗？</dt>
          <dd>
            不一定。钩子只记录交互执行的命令，被其他程序间接调用的工具（如脚本依赖、编译链组件）
            不会留下记录。清理前请自行确认。
          </dd>
          <dt>数据存在哪里？</dt>
          <dd>
            全部在本机 <Code>~/.toolscope/</Code> 目录：toolscope.db
            数据库、usage.log 使用日志与 LLM 凭证（0600 权限），无任何远端上传。
          </dd>
        </dl>
      </div>
    </section>
  )
}
