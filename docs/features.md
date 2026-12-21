# 功能巡览

> 读者：评估中 / 高级用户 ｜ 本页是 README「核心特性」的完整版；每条只说做什么与为什么，用法见[使用手册](guides/README.md)。

| 截图 | 你看到的是 |
|---|---|
| [![工作台](assets/chat-workspace.png)](assets/chat-workspace.png) | **工作台** —— 实时 agent 流：思考卡、工具调用卡、子代理派发、插话便签；右面板按子任务/代理分组交付物。 |
| [![产物](assets/artifacts-panel.png)](assets/artifacts-panel.png) | **产物面板** —— 会话产出的每一份交付物，可预览 / 下载 / 分享 / 导出 html/docx。 |
| [![预览](assets/artifact-preview.png)](assets/artifact-preview.png) | **产物就地预览** —— 不离开会话直接读交付物。 |
| [![工作区](assets/workspace-panel.png)](assets/workspace-panel.png) | **工作区浏览器** —— 任务完整工作树，按子任务过滤，一键打包 zip。 |
| [![组织](assets/org-page.png)](assets/org-page.png) | **数字员工** —— 部门树+具名员工，每个员工是一个 agent 定义（人设/技能/职责），热注入子代理注册表；点名派发 `Task(subagent_type="xiaoming")`；或在输入框键入 `@` 选员工（候选按你选用的频次与最近选用时间排序）。 |
| [![技能](assets/skills-page.png)](assets/skills-page.png) | **技能库** —— 本地与市场技能（agentskills.io `SKILL.md`），生命周期状态；纠错建议闭环把你的修正变成可审技能。 |
| [![资源](assets/resource-hub.png)](assets/resource-hub.png) | **资源 Hub** —— 每个资源就是一份 `Resource.md`；凭证从加密保险库**按引用**绑定，以 `HELMOPC_SVC_*` 变量注入任务环境。 |
| [![抽屉](assets/resource-drawer.png)](assets/resource-drawer.png) | **资源抽屉** —— 结构化表单 ↔ markdown 源码双向实时同步，并预览 agent 实际将看到什么。 |
| [![安全](assets/security-center.png)](assets/security-center.png) | **安全中心** —— 沙箱、审批、出口、保险库、审计、蜜罐与目标放行策略姿态一屏尽收。 |
| [![成本](assets/cost-panel.png)](assets/cost-panel.png) | **成本核算** —— 三口径成本（CLI 计价 / API 按量 / 套餐积分），7/30/90 天窗口；GLM Coding Plan 用户另有 5 小时 / 周 / 月额度剩余（侧栏底栏每 30 秒与累计 tokens 轮换显示）。 |
| [![定时](assets/schedule-panel.png)](assets/schedule-panel.png) | **定时调度** —— 按会话的定时唤醒与定时任务，带执行历史。 |
| [![团队](assets/team-board.png)](assets/team-board.png) | **团队面板** —— 谁参与了、协作时间线（一行一个人，重叠的条=同时在跑）、与派单联动的任务卡（`Task(team_task=…)`）、按依赖排出的接力顺序。 |
| [![日历](assets/calendar.png)](assets/calendar.png) | **日历** —— 轮次、派单、产物按本地日期归日，可翻月。 |

![管理中心演示：组织架构 → 安全姿态 → 资源 Hub → 成本核算](assets/demo-admin-center.gif)

## Agent 运行时

- agent 循环带权限引擎、hooks 与两级循环守卫：重复的相同工具调用先软提醒
  再硬打断。
- 92% 窗口的上下文压缩，保留工具调用配对；流中断与可重试的 provider 错误
  在循环内重试——一个 turn 永远不会以假成功收场。
- 会话持久化：append-only JSONL 转写 + SQLite 索引；replay 从最近压缩点
  续起。重载的会话与直播流逐字节一致。
- `helmopc daemon` 让 AgentCore 跨断连存活（UDS attach），缓存温度与上下文
  在 UI 重连后仍在。
- 长任务：前台命令超 60s 自动收编进后台任务表；交互式程序（REPL、安装
  向导）由 pty 支撑的 `InteractiveShell` 工具单次调用脚本化多轮
  send/expect。

## 工具与扩展

- 内置工具集：文件编辑（Read / Write / Edit / MultiEdit）、检索（Grep /
  Glob）、shell（Bash、InteractiveShell）、委派（Task）、按需知识
  （Skill）、网络（WebFetch / WebSearch）、任务跟踪（TodoWrite）。
- `.mcp.json` 声明 MCP 服务器（stdio 与带 OAuth 的 streamable HTTP）；
  其工具以 `mcp__<server>__<tool>` 形态出现。
- 技能遵循 agentskills.io `SKILL.md` 标准；第三方安装过供应链锁，任意技能
  可导出为兼容 zip。
- 自定义子代理：markdown 文件 + `name/description/tools/model`
  frontmatter，经 `Task(subagent_type=...)` 使用。

## 模型层无关供应商

任意 Anthropic 形态 SSE 端点（Z.AI GLM、Anthropic 本尊）与任意 OpenAI
兼容端点（DeepSeek、vLLM、LiteLLM 等）。思考/推理内容与工具调用语法在
单一适配层内完成翻译。

## Claude Code `stream-json` 兼容

- argv 契约与事件流刻意与 Claude Code 无头模式同构（`-p --verbose
  --output-format stream-json`、prompt 走 `argv[-1]`、`--session-id` /
  `--resume`、`system/assistant/user/result` 事件）。
- 最终 `result` 事件携带 snake_case `usage` 与 camelCase 按模型
  `modelUsage`，接成本看板即用。
- 长工具运行期间每 30s 输出一行 `system/heartbeat`，父进程的停滞检测器
  不会误杀健康工作。
- 活跃会话锁复刻 `Session ID already in use` 错误（stderr、exit 1），
  supervisor 按字面匹配即可。

## 上下文工程

系统提示由 CLAUDE.md / AGENTS.md 祖先链（git 根为界、就近在后、支持
`@import`）、技能索引、带边界驱动后台抽取的长期记忆、以及仓库地图组装而
成——对齐 Claude Code 的分层记忆。

## 成本纪律

三段提示缓存断点（工具尾 / system / 末条消息）+ 辅助调用走无缓存车道；
先修剪后摘要的 handoff 式压缩器（文件台账与 UPDATE 模式）；grind 模式
完成门（口头交付拦截+产物存在性检查）；末次调用用量核算；上下文溢出经
强制压缩自救。

## 调度、验收与审批

- **验收门** —— 每会话最多 5 条 verify 命令，在属性面板配置（agent 不可
  见），每个完成的 turn 之后在独立进程组里运行；退出码即裁决，以徽章挂在
  该 turn 上。自动续跑（会话内按需开启；v0.7.88 起每轮由轻量模型读回复判断
  是否继续）读取这一裁决：验收门未过，下一次
  续跑就得先说「先修验收」；零写入的 turn 光说一句「做完了」会被标记。
- **唤醒的目标契约** —— 定时任务带目标与成功标准；每次唤醒提示词以目标
  对账开场，而不是重播历史叙述。回复以【等待用户裁决】开头的，该会话的
  定时任务自动暂停，直到你答复。
- **休眠守卫** —— 连续 5 次超短唤醒回复（无事可报）即自动暂停该会话的
  定时任务并通知你；7×24 监控类任务可按任务勾选「豁免休眠」退出该机制。
- **调度卫生** —— 机器 slug 标签不会出现在面向用户的流里（回退为任务
  标题）；已完成的任务 7 天后回收；`helmopc-web schedule add
  --replace-same-label` 会替换带同一标签的活跃任务（已暂停的不动）。
- **审批**（v0.7.84 起）—— 在 Web 上批准后，一次性确认码由平台替你注入
  会话（插进正在运行的 turn，或排队作为下一个 turn）；打开或回到会话时
  会补拉待处理审批。
- **上传** —— 附件最大 2 GB；客户端预检大小，超限文件在发出任何字节之前
  就失败。

## 执行安全

安全被当作四个相乘的项：沙箱、控制点、保险库、审计。执行路径上没有任何
LLM；每一层都是确定性的、fail-closed 的。

```mermaid
flowchart LR
    CALL["agent tool call"] --> L1["L1<br/>credential<br/>vault"] --> L2["L2<br/>bash-AST<br/>policy"] --> L3["L3<br/>egress allowlist<br/>proxy"] --> L4["L4<br/>filesystem<br/>sandbox"] --> L5["L5<br/>irreversible-action<br/>approval gate"] --> L6["L6<br/>canary +<br/>audit chain"] --> L7["L7<br/>supply-chain<br/>trust gate"] --> EXEC["exec"]
    style CALL fill:#F8FAFC,stroke:#94A3B8
    style EXEC fill:#FEF3C7,stroke:#F59E0B
```

| 层 | 项 | 机制 | 源码 |
|---|---|---|---|
| L1 | 保险库 | AES-GCM 加密；明文永不进入 agent 环境 | `helmopc_webui/security/vault.py` |
| L2 | 控制点 | Bash AST 策略：红线+token 覆盖规则，进程外 PreToolUse | `helmopc_webui/security/policy.py` |
| L3 | 控制点 | 出口白名单代理；CONNECT 白名单、DNS-rebinding 与私网拒连 | `helmopc_webui/security/egress_proxy.py` |
| L4 | 沙箱 | bwrap 同路径绑定；网络命名空间以代理 socket 为唯一出口 | `helmopc_webui/security/sandbox.py` |
| L5 | 控制点 | 不可逆动作审批门：一次性审批码绑定参数哈希 | `helmopc_webui/security/approve.py` |
| L6 | 审计 | 蜜罐命中+哈希链账本（每日外置锚点） | `helmopc_webui/security/canary.py` · `audit.py` |
| L7 | 控制点 | 供应链信任门：技能 sha256 锁、八类静态扫描 | `helmopc_webui/security/skill_scan.py` |

## 质量

- 2396 个测试、零 API 调用（fake provider 驱动）、85% 行覆盖率（2026-12-18 实测；CI 门禁双包 83%）。
- 突变测试：47 个核心文件注入 4055 个变异、78% 杀伤率，CI 周度突变门禁。
  详见 [tests/TEST-PLAN.md](../tests/TEST-PLAN.md) §7。
