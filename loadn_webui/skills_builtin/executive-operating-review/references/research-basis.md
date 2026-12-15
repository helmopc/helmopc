# 调研依据：executive-operating-review（总经办·总经理·顾长风）

> 组：ops-exec ｜ 研究笔记：`notes/skill-research/ops-exec.md` §2 ｜ 搜索日志：`notes/skill-research/search-log/opsexec-S6/S7/S8/S9/S10/S12.txt`
> 基线（不计入外部源）：用户附件《AI原生数字员工组织架构升级与Skill配置调研》§4 总经办行 / §6.2；MAST 论文 arXiv 2503.13657（三分法 F/I/U 对应规格类失败对策）；R0–R4 审批矩阵。平台硬约束（工具白名单、R3 审批点、交接契约、通用纪律）原样保留。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | garrytan/gstack `plan-ceo-review`（CEO/founder-mode 计划评审，四种模式） | https://github.com/garrytan/gstack/blob/main/plan-ceo-review/SKILL.md | eor-skill-garrytan-plan-ceo-review.md | SOP4 决策模式四分法（扩 / 选择性扩张 / 守 / 收）、「每个范围变更需批准」→ R3 审批点衔接；输出契约决策草案「模式」字段；质量门第 2 条 |
| S2 | 市面 skill | wshobson/agents `kpi-dashboard-design`（复用 data-analysis 组快照） | https://github.com/wshobson/agents/blob/main/plugins/business-analytics/skills/kpi-dashboard-design/SKILL.md | wshobson-kpi-dashboard-design.md | SOP1 每个指标带目标/上期/趋势；SOP2 关键指标限 5–7、删 vanity metric、红/绿状态；质量门第 3 条 |
| S3 | 市面 skill | EveryInc/charlie-cfo-skill（AI CFO；复用 finance 组快照） | https://github.com/EveryInc/charlie-cfo-skill/blob/main/SKILL.md | fin-github-charlie-cfo-skill.md | 输入表现金流行「跑道月数」；SOP2 跑道 <12 个月 = 失控区、目标 24–36；升级条件「跑道 <12 个月且涉及新增投入」；质量门第 3 条 |
| S4 | 方法论 | Working Backwards（Bill Carr 官网）《How readers drive decisions in Amazon narrative reviews》 | https://workingbackwards.com?p=5359 | eor-dm-workingbackwards-narrative-review.md | 使命「读者三问」；SOP3 自检假设/风险/能否决定；SOP4 明确下一步四选一（绿光 / 更多数据 / 缩小范围 / 重述问题）；输出契约；质量门第 2 条 |
| S5 | 方法论 | EOS® Level 10 Meeting（eosworldwide.com 官方页 503，改用 Whale 解读页《Mastering Level 10 Meetings》） | https://usewhale.io/blog/level-10-meetings | eor-dm-usewhale-level10-meetings.md | SOP5 Rocks 复查 + IDS（识别→讨论→解决）闭环；SOP6 简报顺序按周会议程（记分卡 → Rocks → IDS → 收尾）；质量门第 4/7 条 |
| S6 | 方法论 | Crucible《Decision journals: the practice, the science, the templates》（Duke 押注模板 / Mauboussin 决策质量≠结果 / Tetlock 校准） | https://readcrucible.com/articles/decision-journals-the-practice-the-science-the-templates | eor-dm-crucible-decision-journals.md | 输出契约《决策日志》字段（备选方案 / 预期结果与概率 / 结果栏留空后填 / 决策质量评价）；质量门第 5 条 |
| S7 | 方法论 | Gainsight《Net Revenue Retention: How to Calculate NRR with Benchmarks》（复用 revenue 组快照） | https://www.gainsight.com/blog/net-revenue-retention | dm-gainsight-nrr.md | SOP2 NRR 与 GRR 差距 → 掩盖流失的信号 |
| S8 | 国内 | 飞书模板中心《OKR 目标复盘会模板》（官方；抓取降级，仅标题与简介，议程细节待核） | https://www.feishu.cn/template/okr-review-meeting | eor-cn-feishu-okr-review-meeting.md | SOP6 复盘会 =「系统回顾目标达成情况 → 优化后续规划」，简报结尾须有下期规划一句 |

未进表（抓取失败/预算用尽）：EOS Worldwide 官方 L10 页（503）；WhatMatters《Why we don't grade OKRs weekly》与 okrinstitute《OKR Check-In》（周检节奏，待核）；飞书实践页 13126「OKR 三会」（会后待办无跟进无追踪，线索）；Amazon 6-pager 官方页（用作者官网文章替代）；deanpeters `saas-revenue-growth-metrics`（与 Gainsight 重叠，未引用）。

## 决策日志

**采纳（8）**
1. 决策模式四分法 + 范围变更需批准 → SOP4 模式字段，衔接 R3。[S1]
2. 关键指标限 5–7、每条带目标/上期/趋势、红/绿、删 vanity → SOP1/SOP2 + 质量门3。[S2]
3. 跑道月数阈值（<12 失控 / 24–36 目标）→ 输入表 + SOP2 + 升级条件。[S3]
4. 读者三问（假设清/风险点名/能否决定）→ 使命 + SOP3。[S4]
5. 明确下一步四选一，否则不算决策 → SOP4 + 质量门2。[S4]
6. 周会议程顺序：记分卡 → Rocks 复查 → IDS → 收尾 → SOP5 + SOP6。[S5]
7. 决策日志 Duke 字段：备选 / 概率 / 结果栏留空 / 决策质量≠结果 → 输出契约 + 质量门5。[S6]
8. NRR–GRR 差距作为留存信号 → SOP2。[S7]

**改造（4）**
1. 原《决策日志》6 字段 → 11 字段（加 模式 / 备选 / 预期结果与概率 / 实际结果 / 决策质量评价），结果相关两栏复查时填。[S6][S1]
2. 原「上周行动项逐条更新」→ 明确为 EOS Rock review 语义（在轨/延期/取消 + 原因），并要求每个问题对应决策或行动项（IDS 闭环）。[S5]
3. 原简报结构「指标 → 判断 → 决策」→ 插入「上周行动项复查」「问题清单」两节，与周会议程对齐。[S5]
4. 原「现金流缺失时投入决策标待财务」→ 增加数值触发：跑道 <12 个月同样标待财务并进「需要你决定的事」。[S3]

**拒绝（2）**
1. L10「会议 1–10 打分」与「60 分钟 IDS」时长：本岗产出文档不开会，时长与打分不适用。[S5]
2. WhatMatters / okrinistry 的 OKR 周检节奏：未抓快照，不引用。

**冲突取舍**
- 决策条数：L10 不限、IDS 60 分钟 vs 原版 ≤3——平台硬约束保留 ≤3，IDS 只借结构。
- 现金判断依据：charlie 用跑道月数（bootstrapped 语境），Gainsight 用 NRR（SaaS 语境）——两者不冲突，分别落现金流与留存两处；本平台以附件 R 级与部门口径为准，阈值只作触发标记不作结论。

## 自拟·待审清单
- 决策草案字段「若不做的后果」（沿用旧版，无外部源）。
- 每周一 09:00 评审时点（沿用附件）。
- 「不可决策项 / 需要你决定的事」合并为一节（旧版两节，本次合并以对齐 Working Backwards「会议必须明确下一步」）。
- 简报结尾「下期规划一句」的篇幅（S8 只给目标不给格式）。
- 「模式」四分法中文名（扩 / 守 / 收）为本岗译法，原词 Expansion / Selective Expansion / Hold Scope / Scope Reduction。
