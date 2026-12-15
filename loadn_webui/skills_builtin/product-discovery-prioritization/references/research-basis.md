# 调研依据：product-discovery-prioritization（产品部·林知夏）

> 研究笔记：`notes/skill-research/product.md` ｜ 快照目录：`notes/skill-research/snapshots/` ｜ 旧版依据（用户附件两份调研、MAST 论文 arXiv 2503.13657、skill-creator 写作法、R0–R4 审批矩阵）继续有效，本表只列本次新抓的外部专业源。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | `phuryn/pm-skills` › `prioritization-frameworks`（Paweł Huryn / The Product Compass；voltagent 索引「Product Management Skills by Pawel Huryn」65 skill 之一） | https://github.com/phuryn/pm-skills/tree/main/pm-execution/skills/prioritization-frameworks | `skill-phuryn-prioritization-frameworks.md`（经 cdn.jsdelivr.net 镜像抓取，4.4KB） | 使命「不让客户设计方案」；SOP-5 独立打分再讨论；SOP-6 RICE/ICE 公式与适用场景；决策日志「Kano 不入公式」 |
| S2 | 市面 skill | `deanpeters/Product-Manager-Skills` › `prd-development`（Dean Peters；voltagent 索引「Product Manager Skills by Dean Peters」46 skill 之一） | https://github.com/deanpeters/Product-Manager-Skills/tree/main/skills/prd-development | `skill-deanpeters-prd-development.md`（25KB） | 使命「验收标准+非目标」；SOP-7 需求单字段（问题陈述→护栏指标→开放问题）、When…Then 句式、边界情况、🔶假设/🔵待确认行内标注；SOP-8 范围外必须显式写；SOP-9 自评三行；输出契约三份文件字段；质量门「非目标缺一退回」「假设可见」「护栏指标」 |
| S3 | 方法论 | Intercom《RICE: Simple prioritization for product managers》（Sean McBride，2018-01-05） | https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers | `rice-intercom.md`（8.2KB） | 输入表「缺数据→Reach 估算、Confidence ≤ 50%」；SOP-6 RICE 四因子口径（Reach 实测、Impact 3/2/1/0.5/0.25、Confidence 100/80/50、Effort 人月取整）、排序后复查直觉、RICE 非硬规则/插队写明；质量门「Confidence<50% 不得 P0」；输出契约「RICE 分与依据」 |
| S4 | 方法论 | Teresa Torres《Opportunity Solution Trees: Visualize Your Discovery to Stay Aligned and Drive Outcomes》（producttalk.org 官方长文） | https://www.producttalk.org/2016/08/opportunity-solution-tree/ | `ost-producttalk.md`（35KB） | 使命「方案还原成机会」；SOP-1 「方案伪装成机会」检验；SOP-2 机会挂业务结果、按场景/时刻聚类建父子层级；SOP-4 机会层不评工作量、不过早排除；SOP-6 ≥2 候选方案；输出契约「对应业务结果」「机会层评估不含工作量」；质量门「≥2 种解决路径」；升级条件「客户点名功能找不到场景」 |
| S5 | 方法论 | Atlassian《What is acceptance criteria? Definition, examples, and tips》 | https://www.atlassian.com/work-management/project-management/acceptance-criteria | `acceptance-criteria-atlassian.md`（15.9KB） | SOP-7 验收标准写结果不写做法；质量门「验收标准五性」（同一理解/可执行测试/结果非做法/pass-fail 阈值/可独立测试） |
| S6 | 国内 | 百度开发者中心《产品需求优先级评估：RICE与ICE模型对比解析》（作者 快去debug，2026-10-08） | https://developer.baidu.com/article/detail.html?id=9086102 | `cn-baidu-rice-vs-ice.md`（7.8KB） | SOP-6 ICE 快筛→RICE 细化、缺成本估算先用 ICE、跨岗位统一 RICE |
| S7 | 国内 | 「产品经理」中文 PM Skill（ClawHub 来源，发布者 hwl1413520，元数据作者 AI-PM，v1.0.0；经「源点导航」评测页转载，2026-09-08 收录） | https://hao.jinengtisheng.com/sites/411.html | `cn-pm-skill-jinengtisheng.md`（7.3KB） | 输入表「类型/来源标签」；SOP-3 当前替代方案；SOP-6 硬门槛不参与打分；SOP-9 入评审六项门槛、证据不足标待验证；输出契约「用户场景含替代方案」「类型与来源标签」；质量门「优先级通胀」「硬门槛单独成段」；触发「客户点名功能」 |
| 线索 | 市面 skill（未抓到） | `atdy/maoxuan-product-agent` › `product-decision-agent`（AAS 索引描述：中文优先产品判断，36 测试场景） | https://github.com/atdy/maoxuan-product-agent | 无（jsDelivr 502 / GitHub API 限流 / github.com 超时） | 未落入 SKILL（只作线索） |
| 线索 | 市面 skill（未抓到） | `phuryn/analyze-feature-requests`、`deanpeters/user-story`（Gherkin）、`bin1874/before-you-build-skill` | 见 voltagent / agentic 索引 | 无 | 未落入 SKILL |

索引文件（本地已有快照）：`notes/skill-research/market/voltagent-awesome-agent-skills.md`、`notes/skill-research/market/agentic-awesome-skills.md`。

## 2. 决策日志

**采纳（原样引入，7 条）**
1. 「优先问题（机会）而非功能；不让客户设计解决方案」→ 使命 + SOP-1 [S1]。
2. 「方案伪装成机会」检验：是否不止一种解法 [S4]。
3. 机会评估不含工作量；不因「看起来难」过早排除 [S4]。
4. 群体打分先独立后讨论 [S1]。
5. RICE 四因子刻度与「排序后复查」「非硬规则、插队写明」[S3]。
6. 验收标准五性（清晰/可测试/结果导向/可量化/独立）[S5]。
7. 硬门槛（安全/合规/严重故障/战略承诺）不按普通分数排序 [S7]。

**改造（转成平台可执行动作，8 条）**
1. deanpeters 十节 PRD → 压成轻量《优先级需求单》字段（问题陈述/成功指标主·次·护栏/开放问题/自评三行），保持「每次变更都有轻量契约」的旧版原则 [S2]。
2. Torres 机会树「树顶=业务结果」→ 机会卡必填「对应业务结果」字段 [S4]。
3. Torres「体验地图→时刻→归组→建层级」四步 → SOP-2「按用户场景/时刻聚类并建父子/兄弟层级」[S4]。
4. 中文 Skill 的需求池九字段 → 只保留「类型」「来源」两标签进输入表与机会卡（其余字段平台需求系统已有）[S7]。
5. 中文 Skill 的「入版本门槛六项」→ SOP-9 提交前确认清单 [S7]。
6. 「优先级通胀」陷阱 → 量化为「P0 总量超过本周期容量即退回重排」[S7]。
7. 「评分用于暴露假设，不把口头压力换算成高价值」→ 质量门「Reach 有数据来源或标估算」+ SOP-6「硬门槛单独列出」[S7]。
8. Intercom「Confidence<50% = moonshot」→ 质量门「Confidence<50% 不得排 P0」[S3]。

**冲突取舍（4 条）**
- 机会层是否算工作量：Torres [S4] 否、RICE [S3] 是 → **两层评估**：机会卡不评工作量，需求单用 RICE。理由：平台机会来自反馈聚类，先因「难做」排除会丢掉真需求；需求单已是方案层，成本必须进公式。
- Kano：phuryn [S1]「理解期望而非排序」vs 中文 Skill [S7] 与 RICE 并列交叉检查 → 采 S1，Kano 不入本 Skill（平台无问卷数据，无法算 Kano 系数）。
- RICE vs ICE：Intercom [S3] 原版 RICE vs 百度文 [S6] 条件化选型 → 默认 RICE（跨岗位协作、需可比），ICE 仅作快筛 [S6]。
- 验收标准格式：Atlassian [S5] 规则式无 GWT、deanpeters [S2] When…Then 清单、旧版 GWT → 不强制 GWT，以五性为准；When…Then 或可计算判据皆可。

**拒绝（3 条）**
- deanpeters 各 Phase 时长（30–120 分钟）与 2–4 天流程：平台按任务触发，不绑时长。
- MoSCoW：phuryn 提醒其项目管理出身、非产品发现方法 [S1]。
- Dan Olsen Opportunity Score：需问卷Importance/Satisfaction 数据，平台无此输入，不强求。

## 3. 自拟·待审清单（无外部源，保留自旧版或本次自拟）

| 条目 | 落点 | 说明 |
|---|---|---|
| F/I/U（事实/推断/未知）三维标注法 | SOP-4、输出契约机会卡 | 旧版平台约定；S2 的 🔶/🔵 两分法已并行引入，是否合并待审 |
| 「线索」降级状态 | SOP-1 | 旧版自拟；S4 只区分机会/方案，「线索」是平台状态 |
| 不做清单「复议条件」字段 | SOP-8、输出契约 | 旧版自拟；S2 只支持「范围外必须显式写出」 |
| 自评「三行」格式 | SOP-9 | 改造自 S2 四项自评，删去「最强一节」以减负——待审是否该保留 |
| 验证人默认郑明衡 | SOP-9 | 平台角色分工 |
| 输入表、触发、升级条件、工具与边界、审批点、通用纪律 | 各节 | 平台硬约束，不在本次对象内 |

自拟条目占比：SKILL.md 专业内容（使命/SOP/输出契约/质量门/升级条件）约 38 条陈述，自拟 6 条 ≈ 16%，低于 30% 上限。
