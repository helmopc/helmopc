# 调研依据：work-intake-orchestration（总经办·经营调度官·陆知远）

> 组：ops-exec ｜ 研究笔记：`notes/skill-research/ops-exec.md` §1 ｜ 搜索日志：`notes/skill-research/search-log/opsexec-S1/S2/S3/S4/S5/S11.txt`
> 基线（不计入外部源）：用户附件《AI原生数字员工组织架构升级与Skill配置调研》§4 陆知远行 / §6.3 任务单与状态机 / §10 路由器反模式；Claude Code Agent Teams 文档；R0–R4 审批矩阵。平台硬约束（工具白名单、审批点、交接契约、通用纪律）原样保留。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | provencher/codex-skills `orchestrate`（多 agent 委派 prompt；复用 org/see 组快照） | https://github.com/provencher/codex-skills/blob/main/orchestrate/SKILL.md | see-skill-provencher-orchestrate.md | SOP4「叶子执行者不再向下委派、由本岗收口」；SOP5 循环交接定义（distinct ownership / prevent overlapping assignments） |
| S2 | 市面 skill | phuryn/pm-skills `prioritization-frameworks`（复用 product 组快照） | https://github.com/phuryn/pm-skills/tree/main/pm-execution/skills/prioritization-frameworks | skill-phuryn-prioritization-frameworks.md | SOP2「优先级方法要按语境选型」的总体依据；Eisenhower 仅限个人任务故不采用 |
| S3 | 方法论 | AWS Well-Architected Framework · Agentic AI Lens · AGENTOPS01-BP02「Design multi-agent handoff procedures with human-in-the-loop escalation」 | https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentops01-bp02.html | wie-dm-aws-agentops01-bp02-handoff.md | SOP3 结构化上下文包；SOP5 交接延迟/上下文完整度作为监测项；SOP6 升级路径成文、高风险走人；SOP7 交接记录字段；质量门第 3 条 |
| S4 | 方法论 | Stripe API Reference「Idempotent requests」 | https://docs.stripe.com/api/idempotent_requests | wie-dm-stripe-idempotency.md | 输入表共同约束；SOP1 幂等四条规则（键生成/同键同参/同键异参/过期）；SOP5 重复任务；阻塞类型「键冲突」；质量门第 1 条；升级条件「键冲突两次」 |
| S5 | 方法论 | InvGate「ITIL Priority Matrix: Impact x Urgency Table, P1 to P5 SLAs and Examples」 | https://blog.invgate.com/itil-priority-matrix | wie-dm-invgate-itil-priority-matrix.md | 输入表缺优先级处理；SOP2 影响×紧迫 3×3 → P1–P5、影响量化；SOP5 优先级冲突定义；阻塞类型；质量门第 4 条 |
| S6 | 方法论 | RACI / Responsibility Assignment Matrix（Institute of Project Management；复用 org 组快照） | https://instituteprojectmanagement.com/blog/what-is-the-responsibility-assignment-matrix | dwg-dm-ipm-raci-matrix.md | SOP3「恰好一个 A、A 不可委派问责」；SOP5 无人负责；输出契约负责人列；质量门第 2 条 |
| S7 | 方法论 | Project Strategizer「What Is Weighted Shortest Job First (WSJF)? How to Prioritize Work in SAFe」 | https://www.projectstrategizer.com/blog/weighted-shortest-job-first-wsjf | wie-dm-projectstrategizer-wsjf.md | SOP2 同 P 级冲突时 CoD（UBV+TC+RR/OE，相对分 1/2/3/5/8）÷ 规模；SOP7 优先级依据；质量门第 4 条；升级条件 |
| S8 | 方法论 | Anthropic Engineering「How we built our multi-agent research system」 | https://www.anthropic.com/engineering/multi-agent-research-system | wie-dm-anthropic-multi-agent-research-system.md | SOP4 子任务四要素（目标/输出格式/工具与来源/边界）、简单任务不拆、15× 成本只拆高价值；质量门第 5 条 |

国内生态：未进表。S4（zhipu）命中 Coze 第三方教程（有乐有/CSDN/腾讯云社区），S11（deepseek --content）命中面试题站与腾讯云社区 RabbitMQ 文章；均非官方/权威页，按要求如实写「未找到」。

## 决策日志

**采纳（9）**
1. 幂等四规则（键按业务唯一键生成 / 同键同参返回原结果 / 同键异参报错 / 键过期）→ SOP1 + 质量门1。[S4]
2. 影响×紧迫 3×3 → P1–P5，影响必须量化 → SOP2 + 输入表 + 质量门4。[S5]
3. WSJF = CoD ÷ 规模，CoD 三分量相对打分，用于同 P 级争抢 → SOP2 + 升级条件。[S7]
4. 结构化上下文包（目标/输入引用/交付契约/验收人/风险等级/截止/已尝试路径/升级路径）→ SOP3 + SOP7 + 质量门3。[S3]
5. 升级路径成文 + 高风险/低置信走人 → SOP6 + 阻塞清单字段。[S3]
6. 恰好一个 A、A 不可委派问责 → SOP3 + 质量门2。[S6]
7. 子任务四要素、缺一项即重复/漏做 → SOP4 + 质量门5。[S8]
8. 叶子执行者不再委派 → SOP4 + 循环定义。[S1]
9. 交接延迟 / 上下文完整度 / 成功率三项监测 → SOP7 交接记录字段。[S3]

**改造（4）**
1. 原「缺优先级按 R 等级排」→ 改为「按 SOP2 现算（矩阵），不默认沿用旧值」：R 等级是风险不是优先级。[S5]
2. 原阻塞类型 4 类 → 8 类（加 重复/键冲突/优先级冲突/无人负责），每类对应一条可核规则。[S4][S5][S6][S7]
3. 原「子任务粒度 = 交付契约 + 验收人」→ 合并 Anthropic 四要素，输出格式/工具边界并入契约。[S8]
4. 原「两轮催办→例外」保留，但要求例外清单附完整交接链 + 上下文包 + 升级路径。[S3]

**拒绝（2）**
1. Eisenhower 矩阵：phuryn 表明只适合个人任务管理，不适合岗位队列。[S2]
2. Coze「主工作流调用子工作流」模式：是平台编排机制而非调度方法论，且源为第三方教程——不进表。

**冲突取舍**
- 优先级：ITIL 矩阵 vs WSJF——前者定单任务 P 级（事件/工单语境），后者做同级排序（积压语境），并用而非二选一。
- 幂等键过期窗口：Stripe 为 24h（API 语义），本平台任务周期以巡检计——改为「任务关闭后 2 个巡检周期」，数值自拟待审。
- 「级联等待」检测算法：搜索命中 wait-for graph 死锁检测（production-ai-systems ch27）但未抓快照，不引用，阈值「1 个巡检周期」保留原版自拟。

## 自拟·待审清单
- 幂等键过期窗口「2 个巡检周期」（SOP1）。
- 级联等待阈值「1 个巡检周期」（SOP5 / 升级条件）。
- 两轮催办后提交例外（SOP6，沿用附件）。
- 定时巡检时点 08:45 / 15:00（触发节，沿用附件）。
- 示例路由映射（报价→秦拓 / 条款→方维正 / 回款→袁守一，沿用附件 §4）。
