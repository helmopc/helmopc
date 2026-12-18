# 调研依据：customer-success-renewal（增长与客户部·许安禾）— 重写版 2026-12-16

研究笔记：`notes/skill-research/revenue.md` ｜ 快照目录：`notes/skill-research/snapshots/`（只有快照文件存在的 URL 才列入下表）。
搜索渠道：tavily（健康分、onboarding 查询）、zhipu（中文健康分查询）——两岗合计 3 渠道 8 次搜索。

## 1. 来源对照表

| S# | 类别 | 名称 | URL（实际抓取） | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | coreyhaines31/marketingskills · `churn-prevention` v2.0.9 | https://raw.githubusercontent.com/coreyhaines31/marketingskills/main/skills/churn-prevention/SKILL.md | `mkt-churn-prevention-skill.md` | 使命（不可用≠0、回测后才可用）；SOP3 同一 0–100 量表 / 新鲜度窗口 / 最低覆盖率 / 部分分公式并报覆盖率 / 全部不可用不出分 / 分层动作（示例阈值）；SOP4 触发式干预（使用降>50% 两周、14 天未登录、贬损者 24h、工单>48h、**年续约前 30 天价值回顾**）；质量门 1、5 |
| S2 | 领域方法论 | Gainsight《Scorecards: Quantifying Customer Health》（Steve Buccola，2013-11-13） | https://www.gainsight.com/blog/scorecards-quantifying-customer-health | `dm-gainsight-scorecards.md` | SOP3 评分制选择、主观+客观指标分组、**validity period（有效期/stale）**、每档 help text；分数显著变化→告警 |
| S3 | 领域方法论 | ChurnZero《The Customer Health Score Handbook Overview》（Heather Philbin，2024-01-01 / upd 2024-08-20） | https://churnzero.com/blog/the-customer-health-score-handbook-overview | `dm-churnzero-health-handbook.md` | SOP3 **按生命周期阶段分模型（一个分数不够）**；七步建分法（细分→健康/不健康行为→标准→量表→加权→分值→可行动）；预测因子 fit/engagement/external risk |
| S4 | 领域方法论 | Revenue Best Practices《Customer Onboarding Best Practices (B2B SaaS)》（Sol Flamberg，2026-10-22） | https://www.revenuebestpractices.com/p/customer-onboarding-best-practices | `dm-rbp-onboarding.md` | 使命（按首个价值天数度量）；输入表「第 5 天前补齐」；SOP1 成功计划字段（first value / sponsor / 目标天数 / 0–5 天录入续约日与 ARR）；SOP2 3–5 里程碑双方负责人、TTV 公式、每周复核、每两周短讯、书面确认、第 90 天对比与 >30 天升级；SOP6 TTV 分段回测续约率；质量门 2、3 |
| S5 | 领域方法论 | Gainsight《Net Revenue Retention: How to Calculate NRR with Benchmarks》 | https://www.gainsight.com/blog/net-revenue-retention | `dm-gainsight-nrr.md` | SOP4 NRR/GRR 公式、同时间窗；SOP6 NRR 与 GRR 同看带成分、NRR 滞后需配健康分；质量门 6；基准仅作参考不写死 |
| S6 | 市面 skill | deanpeters/Product-Manager-Skills · `saas-revenue-growth-metrics` | https://raw.githubusercontent.com/deanpeters/Product-Manager-Skills/main/skills/saas-revenue-growth-metrics/SKILL.md | `mkt-saas-revenue-growth-metrics.md` | SOP6 logo churn ≠ revenue churn、月流失复利公式、Step4 质量检查（NRR 带成分、cohort 趋势）；质量门 6 |
| S7 | 国内生态 | 人人都是产品经理《客户成功：健康度模型搭建》（Eva学习笔记，2024-06-02） | https://www.woshipm.com/pd/6063671.html | `cn-woshipm-health.md` | SOP3 因子四类清单（产品使用/业务结果/满意度/服务）与「全面性·个性化·定期回顾」；SOP4 CSAT<6 召回、CES>3 问困难；SOP5 分流（核心功能未用→培训；健康客群挖增购）；升级条件（关键人变更） |
| S8 | 领域方法论（跨岗） | MEDDICC 官方《What is MEDDIC, MEDDICC and MEDDPICC?》（Andy Whyte，Dec 2026） | https://www.meddicc.com/what-is-meddicc/ | `dm-meddicc-official.md` | SOP1 M2/M3 定义；「M3s tracked after go-live become the proof that drives renewal and expansion」 |
| S0 | 用户附件（不计入外部源） | 《AI原生数字员工组织架构升级与Skill配置调研》§4 许安禾行、§8.3 客户记忆隔离、§8.4 PIPL 自动化决策透明度 | —（inputs/ 附件） | — | 使命跨客户隔离；健康度可解释 |

三类计数：市面 skill 2（S1、S6）/ 领域方法论 5（S2、S3、S4、S5、S8）/ 国内生态 1（S7）。合计 8 个外部源。

## 2. 决策日志

**采纳（直接落地）**
1. 健康分算法：同量表 / 不可用≠0 / 新鲜度窗口 / 最低覆盖率 / 部分分公式并报覆盖率 / 全部不可用不出分 → SOP3（S1）。
2. 分层动作四档（80/60/40）→ SOP3，标「示例，回测后生效」（S1）。
3. 触发式干预表 → SOP4（S1 + S7 的 CSAT/CES 阈值）。
4. 年续约前 30 天价值回顾 → SOP4 窗口 30 天段（S1）。
5. validity period / stale / help text → SOP3（S2）。
6. 按生命周期阶段分模型 → SOP3（S3 与 S7 一致，互相印证）。
7. 入职整段：首个价值天数、TTV 公式、3–5 里程碑双方负责人、0–5 天、每两周短讯、书面确认、第 90 天、>30 天升级 → SOP1/2/6 + 质量门 2/3（S4）。
8. NRR/GRR 公式、同时间窗、同看带成分、logo≠revenue churn → SOP4/6 + 质量门 6（S5 与 S6 一致）。
9. M2/M3 继承 → SOP1（S8），与秦拓岗交接包口径对齐。

**改造**
1. S1 的示例权重（login 0.30 / feature 0.25 …）与 S7 的「坐席开通率/登录率/…」因子树 → 不写死数字，改为「因子四类 + 映射规则成文档 + 权重回测后生效」。冲突取舍：S1 自己说 illustrative not validated；S3/S7 都说权重须按细分定制——三方一致指向「不写死」。
2. S1 的 dunning（催收重试时序）→ 拒绝进 SOP（操作收款属袁守一边界），只在「应收问题 → 袁守一」分流保留。
3. 续约窗口 90/60 天起点：只有 30 天有源（S1），90/60 为自拟待审，SOP 已标。
4. S4 的「VP Customer Success」升级对象 → 映射为本平台「创始人/升级路径」，不照搬职位名。
5. S4 的风险金额公式（ARR × 续约率差）→ 放入《价值复盘》作为可选估算，续约率来源写「自家上期 cohort」，无数据则写「无数据」。

**拒绝**
1. S1 的 cancel flow / save offer 设计——属产品与计费范畴。
2. S3 的「把激励挂到分数」——组织设计，不在本岗 SOP。
3. S5 的 NRR 基准数字（101%/111%/120%）——Gainsight 自己说随 ACV 与细分变化；只在复盘里作参考，不进质量门。
4. S6 的 Quick Ratio / CAC / ARPU——属唐守拙、袁守一口径。
5. 秦拓岗的 MEDDPICC 资格评分、预测四桶——销售侧流程，不在本岗重做（避免两岗口径漂移）。

## 3. 自拟·待审清单
- 触发行与「到期前 90 天进入清单」：平台调度配置；90 天起点无外部源。
- 质量门「续约窗口不遗漏 100%」「承诺偏差可统计」：沿旧版，口径无外部源。
- 升级条件「批量服务中断 / 数据跨客户泄露」：平台边界。
- SOP5 分流对象（秦拓/袁守一/林知夏）：组织架构配置；「核心功能未用→培训/咨询」有源（S7）。
- 工具白名单、R3 审批点、交接契约五节、通用纪律两句：平台硬约束，原样保留。

自拟占比：SKILL.md 中 `[自拟·待审]` 4 处（触发 1、SOP4 窗口 90/60 两处、质量门 2 处中的「续约窗口不遗漏」与「承诺偏差可统计」各 1——其中触发与两处质量门为整条自拟，90/60 为部分自拟），其余 SOP/质量门/输出条目均有来源标记（带源标记 52 处）；整条自拟占比 ≈ 4/30。

## 4. 写作法依据
Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。边界依据：R0–R4 风险分级与审批矩阵（附件 §8.1）；工具白名单由平台 org.py 硬执行。PIPL 自动化决策透明度（附件 §8.4）：健康度作为对客户有影响的评分须可解释，这正是 S1/S2 可解释规则的平台侧理由。
