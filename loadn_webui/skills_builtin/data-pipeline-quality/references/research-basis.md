# 调研依据：data-pipeline-quality（数据部·聂风隽）

> 重写日期 2026-12-16 ｜ 研究笔记：`notes/skill-research/data-ai.md` ｜ 快照目录：`notes/skill-research/snapshots/`
> 上一版依据（用户附件两份调研、skill-creator 写作法、R0–R4 审批矩阵）继续有效，本表只列**新抓取的外部专业源**。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | data-quality-frameworks（sickn33/antigravity-awesome-skills 社区合集，risk: critical，2026-02-27） | https://github.com/sickn33/antigravity-awesome-skills/blob/main/skills/data-quality-frameworks/SKILL.md | dpq-skill-data-quality-frameworks.md | 输入表「质量规则缺则先建最小规则集」；SOP 3 规则可复用到 CI/每日调度；SOP 6「关键管道失败要带回退方案」；SOP 7「补监控缺口/负责人/修复步骤」；输出契约「敏感字段脱敏」；质量门「关键表规则覆盖」 |
| S2 | 市面 skill | mc-agent-toolkit（Monte Carlo 官方，Apache-2.0）README：Asset Health / Incident Response / Automated Triage / Analyze Root Cause / Remediation / Proactive Monitoring / Prevent | https://github.com/monte-carlo-data/mc-agent-toolkit | dpq-skill-mc-agent-toolkit.md | 使命第二段；触发「关键表首次接入」；输入表血缘缺口与告警原文；SOP 1 分诊；SOP 2 根因定位（血缘逐跳 + ETL/查询/剖析）；SOP 3 及时性按表重要性设阈值；SOP 4 影响范围沿血缘向下、缺口标未知；SOP 5「先复用已有方案再自拟」；SOP 6 恢复判据；SOP 7 防复发；输出契约影响清单的首坏/发现时间；质量门 2/5；升级条件前加分诊依据 |
| S3 | 方法论 | dbt Developer Hub《Add data tests to your DAG》（data tests：singular / generic；内置 unique / not_null / accepted_values / relationships；测试=返回失败行的 select） | https://docs.getdbt.com/docs/build/data-tests | dpq-dbt-data-tests.md | SOP 3 四性的可执行形态（唯一/完整/Schema 三条）；输出契约「规则 SQL 或引用 / 失败行数」；质量门 1 |
| S4 | 方法论 | dbt Developer Hub《Model contracts》（enforced 契约、preflight 检查、公开表建议加契约、治理特性让回滚更难） | https://docs.getdbt.com/docs/collaborate/govern/model-contracts | dpq-dbt-model-contracts.md | SOP 3 Schema 条「公开表固定列名类型、构建前预检」；质量门 3；审批点 R3 的方法论解释（破坏性 Schema 变更为什么需审批） |
| S5 | 国内（线索级） | 百度开发者中心《数据质量管控体系构建与实践指南》（引用 ISO/IEC 25012 六维；分层监控；规则三类型；预警双模式） | https://developer.baidu.com/article/detail.html?id=6119514 | dpq-cn-baidu-data-quality-system.md | SOP 3 「规则分三层：静态/动态/跨表」；四性条目里的口径句（主键重复率=0、记录数比对、数据生成到可用的时间间隔）。**ISO/IEC 25012 原文未核，待核** |
| S6 | 市面 skill | postgres-migrations（postgres-ai 官方 skills，PostgreSQL 零停机迁移；engineering 组抓取的快照） | https://github.com/postgres-ai/postgresai/tree/main/skills/postgres-migrations | eng-skill-postgres-migrations.md | SOP 5 回填分批（按主键范围小批、禁单事务全量、结束做不匹配扫描）；质量门 4 |

说明：S1 为社区合集条目（非机构官方），其价值在「步骤拆法」而非权威性，已在决策日志里降权使用。

## 2. 决策日志

**采纳（7 条）**
1. 分诊先行：告警按「表重要性 × 上游是否已故障 × 新鲜度」排序，几十条下游告警合为一件事故 [S2]——解决「告警噪音淹没根因」。
2. 根因定位按血缘逐跳做 ETL/查询/剖析三类检查 [S2]——给 systematic-debugging 一个具体的检查顺序。
3. 四性规则一律写成「返回失败行」的断言，内置四测试 unique/not_null/accepted_values/relationships 直接对应唯一/完整/Schema [S3]。
4. 对下游依赖的公开表用契约固定形状并在构建前预检 [S4]——让「破坏性 Schema 变更需审批」有方法依据。
5. 修复优先复用已有排障结论，没有方案才自拟 [S2]——避免「重新发明一个和上次一样的修复」。
6. 回填按主键范围分小批、结束做不匹配扫描 [S6]——支撑平台「回填幂等」硬约束。
7. 规则三类型（静态/动态/跨表）[S5]——补齐旧版只有静态规则的缺口。

**改造（3 条）**
1. data-quality-frameworks 的四步是建设期视角（识别→定义→自动化→告警），本岗日常是运行期事故响应，所以只取其第 4 步（告警/负责人/修复步骤）与安全项（不无兜底阻断关键管道、敏感数据脱敏）并入 SOP 6–7 与输出契约。
2. Monte Carlo 的「监控即代码 YAML」「调噪」「存储成本分析」与平台边界无关，不采纳；「Asset Health 建表前先跑」改写为触发项「关键表首次接入」。
3. ISO 25012 六维中的「准确性/一致性/有效性」并入四性口径（准确性→跨表/业务规则断言，有效性→accepted_values 枚举），不另起新维度，保持平台「四性」术语不变。

**拒绝（2 条）**
1. Unknown-333/awesome-data-engineering-skills、vaquarkhan/data-engineering-agent-skills：只在搜索摘要里看到，未抓快照，按 BRIEF 不进来源表（列为线索）。
2. CSDN/知乎的「五大核心指标」文章：社区文章且与百度开发者中心内容重叠，只作线索。

**冲突取舍**
- 「及时性」口径：百度文章给「数据生成到可用的时间间隔」，Monte Carlo 按表重要性设新鲜度阈值。取舍：口径用前者（可量化），阈值用后者（按表分级），两者不冲突、合并写入 SOP 3。
- 契约的引入时机：dbt 自己提醒治理特性会让回滚更难、模型频繁变化时不宜早加。取舍：只对「被下游报表/其他岗位依赖的公开表」要求契约，其余表只要求四性规则覆盖。

## 3. 自拟·待审清单（无外部源，沿用旧版或本次新写）
| 条目 | 位置 | 说明 |
|---|---|---|
| 「个人数据最小化；回填必须幂等」共同约束 | 输入表 | 平台硬约束（用户附件 §6.4），非外部源 |
| 《修复 PR》字段（根因/修复/测试由红变绿/回滚） | 输出契约、deliverable-templates | 旧版自拟；与 systematic-debugging/TDD 绑定来自用户附件 |
| 《血缘记录》字段（源→转换→目标/负责人/更新时间） | 输出契约、deliverable-templates | 旧版自拟；OpenLineage 规范页未抓取（预算），待核 |
| 升级条件四条 | 升级条件 | 平台风险分级，旧版自拟 |
| 「重复故障可追踪」口径（事故单编号进报告） | 质量门 5 | 本次新写， Monte Carlo 事故生命周期为间接依据，具体字段自拟 |
| 搜索命中但未抓快照的线索 | 本表 | 见决策日志「拒绝」 |

自拟占比：专业内容条目（SOP 8 步 + 质量门 5 条 + 契约字段 4 组）约 29 条，自拟 5 条 ≈ 17%，低于 30% 上限。

## 4. 写作法与边界依据（沿用）
- 写作法：Anthropic skill-creator（description 含触发语境；解释为什么而非堆 MUST；≤500 行）。
- 边界：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行。
- 调试/测试绑定：systematic-debugging、test-driven-development、verification-before-completion（《Vibecoding 必备 Skill 类型与推荐深度调研》§6.2）。
