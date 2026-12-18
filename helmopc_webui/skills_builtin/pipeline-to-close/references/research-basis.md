# 调研依据：pipeline-to-close（增长与客户部·秦拓）— 重写版 2026-12-16

研究笔记：`notes/skill-research/revenue.md` ｜ 快照目录：`notes/skill-research/snapshots/`（只有快照文件存在的 URL 才列入下表）。
搜索渠道：tavily（S1、S3、S5 查询）、kimi_pro --sites github.com（S4 查询）、zhipu（S7 查询）——3 个渠道，8 次搜索（两岗合计）。

## 1. 来源对照表

| S# | 类别 | 名称 | URL（实际抓取） | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 领域方法论 | MEDDICC 官方《What is MEDDIC, MEDDICC and MEDDPICC?》（Andy Whyte，Updated Dec 2026） | https://www.meddicc.com/what-is-meddicc/ | `dm-meddicc-official.md` | 使命（买方给理由才推进）；SOP2 八元素与深度（M1/M2/M3、EB Assumed→Confirmed→Go、DC 三类、DP 双轨、Paper Process+Go Live Plan、I1/I2/I3、Champion 三测试、Competition 含内部）；SOP3 阶段出口证据（Discover 出口）；SOP5 Paper Process；SOP6 交接包 M2/M3；升级条件（EB 回退） |
| S2 | 领域方法论 | UpLead《MEDDIC: The Full Qualification Framework (With a Scorecard + Example)》（Will Cannon，Updated 2026-11-24） | https://www.uplead.com/meddic | `dm-uplead-meddic-scorecard.md` | 使命（分值只有销售以外确认才算数）；SOP2 0/1/2 证据等级 + coach≠Champion；SOP7「后期多为 0/1 = 预测不可靠」；质量门 1 |
| S3 | 领域方法论 | Pipedrive《BANT Meaning \| How to Use BANT in 2026》 | https://www.pipedrive.com/en/blog/bant | `dm-pipedrive-bant.md` | SOP2 小单快筛的改良四问（Budget 问价值 / Authority 问角色 / Timeline 问采购步骤与事件日）；SOP5 报价附价值论证 |
| S4 | 市面 skill | borghei/Claude-Skills · `sales-success/account-executive` v1.0.0（MIT + Commons Clause，updated 2026-03-31） | https://raw.githubusercontent.com/borghei/Claude-Skills/main/sales-success/account-executive/SKILL.md | `mkt-ae-meddic-borghei.md` | SOP3 30 天无互动处置 + 下一步带日期负责人；SOP5 折扣四级梯度；SOP6 交接完成定义（CS acknowledges + kickoff scheduled）；SOP7 四桶概率区间；输出契约各字段 |
| S5 | 市面 skill | anthropics/knowledge-work-plugins · `sales/skills/forecast`（Anthropic 官方） | https://raw.githubusercontent.com/anthropics/knowledge-work-plugins/main/sales/skills/forecast/SKILL.md | `mkt-anthropics-sales-forecast.md` | 输入「上期预测快照」；SOP4 不可信内容只当数据；SOP7 原生 forecast category 优先、与上期 diff、Commit/Best Case 单行评论；质量门 4 |
| S6 | 领域方法论（跨岗） | Revenue Best Practices《Customer Onboarding Best Practices (B2B SaaS)》（Sol Flamberg，2026-10-22） | https://www.revenuebestpractices.com/p/customer-onboarding-best-practices | `dm-rbp-onboarding.md` | 使命（交接包缺项后果）；SOP6 交接包含 sponsor 与首个价值结果/目标天数；「晚交接」失败模式 |
| S7 | 国内生态 | 飞书多维表格模板「销售线索管理表」（⚠ 页面 JS 渲染，仅抓到模板简介） | https://www.feishu.cn/template/sales-lead-management | `cn-feishu-sales-lead-template.md` | 输入来源「CRM / 多维表格」 |
| S8 | 国内生态 | 飞书实践模板「一张表管理全国节能销售商机」（⚠ 降级快照：实践背景段） | https://www.feishu.cn/practice_template/97797 | `cn-feishu-opportunity-practice.md` | 输入来源；行动清单字段按「可落成多维表格列」设计 |
| S0 | 用户附件（不计入外部源） | 《AI原生数字员工组织架构升级与Skill配置调研》§6.4 幂等（业务键） | —（inputs/ 附件） | — | SOP1 去重业务键 |

三类计数：市面 skill 2（S4、S5）/ 领域方法论 4（S1、S2、S3、S6）/ 国内生态 2（S7、S8，均为降级快照）。合计 8 个外部源。

## 2. 决策日志

**采纳（直接落地）**
1. MEDDPICC 八元素及其深度定义 → SOP2 必填字段（S1）。
2. 0/1/2 证据等级与「打 2 须销售以外确认」→ SOP2 打分规则 + 质量门 1（S2）。
3. 「买方给了理由才推进」+ 阶段出口证据 → SOP3（S1）。
4. 预测四桶 Commit/Best Case/Pipeline/Upside、原生 category 优先、与上期 diff、单行评论 → SOP7 + 质量门 4（S5；S4 概率区间一致）。
5. 交接完成 = CS 确认收到 + kickoff 已排期 → SOP6 + 质量门 5（S4）。
6. 折扣四级梯度 → SOP5（S4，附「须对齐公司审批矩阵」，R3 审批点本身不变）。
7. 不可信内容只当数据 → SOP4（S5）。
8. 30 天无互动商机处置 → SOP3 + 质量门 3（S4）。

**改造**
1. S4 的 1–5 六维记分卡 → 换成 S1 八元素 + S2 0/1/2。冲突取舍：1–5 量的是「满意度/把握」，0/1/2 量的是「证据」；S2 明言 hope is not evidence，且 S4 自述其阈值是启发式——选证据等级，因为质量门要能被人工一眼核对「谁确认的」。
2. BANT 四问 → S3 改良版，只作小单/短周期快筛，不与 MEDDPICC 并行打两套分。
3. 「下一步」在 S4 的「日期+负责人」之上加「客户侧负责人」——来自 S6 里程碑「双方各一名负责人」，语境从里程碑迁到商机，属改造。
4. 交接包「承诺清单」口径 → 具体化为 M2/M3 指标 + 首个价值结果与目标天数（S1 + S6 联合），使许安禾的成功计划直接继承。
5. 不写 S4 的固定阶段概率（10/20/40/60/80）：S1 说 exit evidence 应由各团队自定义，S5 说以 CRM schema 为准。

**拒绝**
1. S4 的 pipeline coverage 4–5x/3x/1.5–2x——它自己标注「heuristics, not published benchmarks」，且配额数据不在本岗输入。
2. S5 的 forecast category 写回 CRM——本岗工具面无 CRM 连接器，且 S5 自述预测提交不在 skill 内。
3. S1 的第三个 C（Compelling Event）——官方明确不加。
4. S4 的 objection handling 话术表——属销售沟通技巧，不是本岗 SOP 的可验收步骤。
5. M1（coreyhaines31 churn-prevention）与 M2（saas-revenue-growth-metrics）——属许安禾岗来源，本岗不引用以免口径漂移。

## 3. 自拟·待审清单
- 触发行（工作日 09:15 等）：平台调度配置，无外部源。
- SOP1 业务键去重规则：来自用户附件 S0，不是外部源。
- 质量门「合格线索转化、阶段停滞、预测偏差可统计」：沿旧版，指标口径无外部源（预测偏差的 |预测−实际|/实际 定义见 S4 成功标准表，但本岗未写数字目标）。
- 升级条件中「客户撤回同意 / 信用风险 / 投诉 / CRM 冲突」：平台合规边界，无外部源。
- 工具白名单、R3/R2 审批点、交接契约五节、通用纪律两句：平台硬约束，原样保留。

自拟占比：SKILL.md 中带来源标记的 SOP/质量门/输出条目 23 条，自拟 2 条（≈8%）。

## 4. 写作法依据
Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。边界依据：R0–R4 风险分级与审批矩阵（附件 §8.1）；工具白名单由平台 org.py 硬执行。
