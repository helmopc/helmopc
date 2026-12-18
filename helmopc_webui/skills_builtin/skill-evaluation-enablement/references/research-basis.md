# 调研依据：skill-evaluation-enablement（组织与知识运营部·齐乐天）

> 组：org ｜ 研究笔记：`notes/skill-research/org.md` ｜ 快照目录：`notes/skill-research/snapshots/`
> 基线：用户附件 §9.2 六类岗位测试 + §7.4 Skill 生命周期（不计入外部源）；平台边界 R0–R4 审批矩阵（生产发布走 R3）。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S0 | 写作法源（不计入三类） | anthropics/skills `skill-creator` SKILL.md | https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md | see-skill-anthropics-skill-creator.md | SOP3 每条跑 3 次取触发率；SOP4 改进型基线=旧版本快照、同轮起跑、iteration 目录；SOP5 分析 pass 三查（无区分度断言 / flaky / 时长 token）；输出契约 evals.json 只放 prompt、grading 字段 text/passed/evidence |
| S1 | 市面 skill | UiPath/coder_eval `check-skill`（Skill 触发评测） | https://github.com/UiPath/coder_eval/blob/main/plugins/coder-eval/skills/check-skill/SKILL.md | see-skill-uipath-check-skill.md | SOP2 每类最少 3 条 / 目标 8–12（3 行跳 33 点）；SOP3 触发集正负例各 8–12、负例 near-miss、无负例拒绝、recall/precision/F1/混淆矩阵、低 recall 先查截断、低 precision 改 description 写「不做什么」、兄弟 Skill 边界纠纷；质量门第 1 条 |
| S2 | 市面 skill | adewale/skill-eval-harness README（复用 data-ai 组快照） | https://github.com/adewale/skill-eval-harness | aae-skill-adewale-skill-eval-harness.md | SOP4 tune/holdout/holdback 划分、leakage lint；SOP6 junit 输出供 CI 门；输出契约每条重复次数 / 时长 / token / 成本 |
| S3 | 方法论 | Anthropic《Demystifying evals for AI agents》 | https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents | see-dm-anthropic-demystifying-evals.md | SOP1 期望写 outcome（环境终态）；SOP4 多 trial；SOP5 回归集 vs 能力集、回归集逐条不退化、能力用例毕业进回归集；输出契约含 latency/token/cost per task |
| S4 | 方法论 | NIST AI Risk Management Framework 1.0（官方概览页；MEASURE 细则未抓到） | https://www.nist.gov/itl/ai-risk-management-framework | see-dm-nist-ai-rmf.md | 使命「评测是风险管理一环，可信性要做进评估」；升级条件「评测数据污染即升级」——只引框架定位，不引子类编号 |
| S5 | 方法论（复用） | openai/evals README | https://github.com/openai/evals | aae-skill-openai-evals-readme.md | 私有 eval 代表工作流常见模式 → 失败案例库按岗位常见模式聚类（弱引用） |
| S6 | 国内 | TC260-PG-20266A《网络安全标准实践指南——智能体部署使用安全指引》（v1.0-202607；快照为 CSDN 社区解读，条款编号待核） | https://cailiangfei.blog.csdn.net/article/details/162654080 | sec-cn-tc260-pg-20266a-guide-csdn.md（复用 sec 组） | 使命「先评估后上线=准入门槛」；SOP2 注入用例三类载荷（提示注入/记忆投毒/权限绕过）、底座三项测试；SOP7 操作卡「□ 可勾选 + 签字/日期」形式；升级条件「上线前未评估不准入」 |

未进表：edonadei/evaluate-skill、hedralab/eskill、yaojingang/yao-meta-skill（索引有，预算内未抓）；ATD《Design Considerations for Job Aids》PDF（搜索命中，未抓）；CSDN「SkillsBench」「Skill 投毒」两篇（zhipu 命中，未抓）；OWASP LLM Top10 2025 快照正文为空。

## 决策日志

**采纳（8）**
1. 触发评测单列 + 正负例各 8–12 + near-miss 负例 + 无负例拒绝 → SOP3 / 质量门 1。[S1]
2. 每条跑 3 次取触发率 → SOP3。[S0]
3. 同轮起跑、改进型基线=旧版本快照 → SOP4。[S0]
4. tune / holdout / holdback 三分 → SOP4。[S2]
5. 泄漏检查（题目/夹具/断言不含答案）→ SOP4 / 质量门 3。[S2]
6. outcome（环境终态）作为期望写法 → SOP1。[S3]
7. 回归集 vs 能力集、逐条不退化、毕业机制 → SOP5。[S3]
8. 注入用例三类载荷 + 先评估后上线 + 清单「□」形式 → SOP2 / 使命 / SOP7 / 升级条件。[S6]

**改造（3）**
1. check-skill 的 3 正 3 负下限套用到六类测试每类 ≥3 条（原文只针对触发集）。
2. skill-creator 的 20 条触发集 / 60-40 train-test 改为 check-skill 的 8+8 与 adewale 的三分法（多一个 holdback 做合并前盲测）。
3. TC260 的月度红蓝对抗节奏改造为「每次版本变更必跑注入类用例 + 周期复盘再跑全集」（平台按版本而非按月发布）。

**拒绝（3）**
1. openai/evals 的 rubric 单输出打分：回答不了「变更是变好还是变坏」，只取其「私有 eval 代表常见模式」做案例库聚类。
2. skill-creator 的 browser viewer / generate_review.py：平台无浏览器，改为 check_handoff.py + markdown 表。
3. NIST MEASURE 子类编号：快照无细则，不编造编号。

**冲突取舍**
- 触发集规模：skill-creator 20 条 vs check-skill 各 8–12 → 取后者（有量化理由）。
- 计分方式：Anthropic weighted/binary/hybrid vs 旧版「高危不能用平均分抵消」→ 取 binary 逐条 + 高危一票阻断，与旧版一致并扩展到回归集。
- 发布节奏：TC260 月度红蓝对抗 vs 平台按版本发布 → 改造为按版本触发（见改造 3）。

## 自拟·待审清单

| 条目 | 位置 | 说明 |
|---|---|---|
| 每条重复 ≥3 次（回归/对照） | SOP4 | skill-creator 只对触发评测说 3 次，对照用例的重复次数外推 |
| 操作卡字段「□ + 签字/日期 + 失败案例链接」 | SOP7 | 形式借 TC260，字段自拟；ATD job aid 未抓 |
| 「能力用例毕业进回归集」的通过率阈值 | SOP5 | Anthropic 只说「稳定」，阈值待首批数据定 |
| 评测包「用例表」字段（编号/类别/六类归属/划分/期望 outcome） | 输出契约 | 自拟 |
| 复发率口径（失败案例库按类别计数） | 质量门 | 自拟 |

自拟占比：SOP 8 步中 1.5 步含自拟口径（约 19%）；质量门 5 条中 1 条含自拟。
