# 调研依据：digital-workforce-governance（组织与知识运营部·温悦）

> 组：org ｜ 研究笔记：`notes/skill-research/org.md` ｜ 快照目录：`notes/skill-research/snapshots/`
> 基线：用户附件《AI原生数字员工组织架构升级与Skill配置调研》§2.3 运行分层 / §9.3 组织级 KPI（无效唤醒、审批负载）/ §10 临时工池反模式（不计入外部源）；平台边界 R0–R4 审批矩阵与 org.py 工具白名单（硬约束，非本岗可改）。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | provencher/codex-skills `orchestrate`（多 agent 委派 prompt） | https://github.com/provencher/codex-skills/blob/main/orchestrate/SKILL.md | see-skill-provencher-orchestrate.md | SOP3 重叠规则（distinct ownership / prevent overlapping assignments）、交接循环（leaf workers not to delegate）；审批留在用户 |
| S2 | 市面 skill | adewale/skill-eval-harness README（复用 data-ai 组快照） | https://github.com/adewale/skill-eval-harness | aae-skill-adewale-skill-eval-harness.md | SOP4 成本按每次运行归一化记账（token/dollar telemetry per run、cost ledger、lift-per-dollar → 本岗「成本 ÷ 下游引用」） |
| S3 | 方法论 | RACI / Responsibility Assignment Matrix（Institute of Project Management） | https://instituteprojectmanagement.com/blog/what-is-the-responsibility-assignment-matrix | dwg-dm-ipm-raci-matrix.md | SOP3 空白（无 R / 无 A）、SOP6 Golden Rule「每项职责恰好一个 A、≥1 R、用角色名」、R 过载、C 与 I 区分；质量门第 1 条 |
| S4 | 方法论 | ISO 9001:2015 Clause 5.3 Organizational roles, responsibilities and authorities（解读页） | https://preteshbiswas.com/2023/08/25/iso-90012015-clause-5-3-organizational-roles-responsibilities-and-authorities | dwg-dm-iso9001-clause-5-3.md | SOP1 职责矩阵正式成文 + 定期复核；使命「角色台账可被别人复核」；减少重复劳动的依据 |
| S5 | 方法论 | AWS Agent Registry（AWS ML Blog，agent/tool/skill 治理注册表） | https://aws.amazon.com/blogs/machine-learning/manage-agents-tools-and-skills-at-scale-with-aws-agent-registry | dwg-dm-aws-agent-registry.md | SOP1 目录基线（what exists / who owns it / reviewed?）、SOP5 状态枚举 draft/active/paused/deprecated 与不删记录可回滚、de-duplication、故障回溯到版本与 owner；质量门版本一致 |
| S6 | 方法论 | LangSmith Cost tracking（LangChain 官方文档） | https://docs.langchain.com/langsmith/cost-tracking | dwg-dm-langsmith-cost-tracking.md | SOP4 成本三类（input/output/tool）、按 trace 与聚合、子运行须带归属元数据否则不计入 → 「未归属成本」；质量门第 2 条 |
| S7 | 国内 | CCSA TC601《数字员工运营管理指南（1.0）》（2026-07；快照为报告页摘要，三层名称来自 search-log/org-dwg-S6-deepseek-ccsa.txt 转发稿正文，原文待核） | https://www.sgpjbg.com/baogao/1284709.html | dwg-cn-ccsa-digital-employee-ops-guide.md | 使命定位「运营治理层」+ 横向「组织」机制=RACI；输入表「状态/类型」字段；分类→分频率的国内依据 |

未进表（抓取失败/未抓）：PMI《Roles, responsibilities, and resources》（403）；Wikipedia RAM（SSRF 拦截）；Arthur / Kognitos / Trussed 的 agent registry 文章；知乎「数字员工如何组队作战」（线索）。

## 决策日志

**采纳（7）**
1. RACI Golden Rule（恰好一个 A、≥1 R）→ SOP3 + SOP6 + 质量门。[S3]
2. RACI 评审三查（无 R 的行 / R 过载的列 / 被提名不知情的 A）→ SOP3 三条机器可查规则。[S3]
3. 「distinct ownership / leaf workers 不再委派」→ 交接循环定义。[S1]
4. 注册表三问（存在什么 / 谁拥有 / 是否评审过）+ 生命周期状态（draft→approved→deprecated，不删记录）→ SOP1、SOP5。[S5]
5. 成本三类 + 归属元数据 → 「未归属成本」列。[S6]
6. 每次运行成本台账 + lift-per-dollar → 成本 ÷ 下游引用率。[S2]
7. 职责矩阵正式成文并定期复核 → SOP1 + 升级条件（周期复核）。[S4]

**改造（3）**
1. AWS 的审批工作流（curator 批准）改造为：A 列直接取平台 R0–R4 审批矩阵，本岗不设新审批人（平台硬约束优先）。
2. LangSmith 的 environment 聚合改造为「按角色聚合」，thread 元数据改造为「产出登记到角色」。
3. CCSA「三层架构」只用作定位与字段（运营治理层 / 组织横向机制），不套用其分层到本平台运行分层（附件 §2.3）。

**拒绝（2）**
1. RACI 变体 RASCI/DACI/CAIRO：本平台审批人固定，Driver/Approver 二分与 R/A 重复，不引入。
2. AWS 发现面/治理面分离的产品设计：本岗只产出台账与建议，不做目录产品。

**冲突取舍**
- RACI「A 可同时是 R」（小团队 R/A 合一）vs 平台「审批人不由执行者自任」：取平台规则——执行角色可被提名 R，A 一律取审批矩阵。
- CCSA 四类数字员工分类 vs 附件运行分层：两者维度不同（类型 vs 节奏），健康卡同时记「类型」与「频率」，不互相替代。

## 自拟·待审清单

| 条目 | 位置 | 说明 |
|---|---|---|
| 无效唤醒判定口径 | SOP2 / 输出契约 | 「唤醒后无输入或 no-op 且无交付/交接记录」——附件 §9.3 只给指标名，未给定义 |
| 空转候选阈值（连续 ≥2 周期任务数 0 或 100% 无效） | SOP2 / 升级条件 | 无外部源，按周审查节奏自拟 |
| 下游引用率公式 | SOP4 | 引用次数 ÷ 产出数；需调度/交接记录能标「引用」 |
| 降频/扩容判定（有成本无引用→降频；引用高失败多→扩容） | SOP4 | 规则自拟，阈值待首批数据后定 |
| 例外清单字段（原因/期限/批准人/复盘日期） | SOP6 / 输出契约 | 自拟 |
| 健康卡字段顺序 | 输出契约 | 在旧版 7 字段上加 连续空转周期 / 建议状态 / 证据路径 |

自拟占比：SOP 7 步中 2 步含自拟口径（约 29%）；质量门 5 条中 0 条纯自拟。
