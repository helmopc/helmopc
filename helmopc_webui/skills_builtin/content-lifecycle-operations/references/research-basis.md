# 调研依据：content-lifecycle-operations（罗小满·内容运营）

> 研究笔记：`notes/skill-research/growth-content.md` §4；快照目录 `notes/skill-research/snapshots/`（快照文件存在的 URL 才入表）。基线：用户附件《AI原生数字员工组织架构升级与Skill配置调研》§4 罗小满行 / §7.3 / §8.4 与《Vibecoding…》§3.2（平台边界，不计入外部源）。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | coreyhaines31/marketingskills · content-strategy（GitHub，main） | https://github.com/coreyhaines31/marketingskills/blob/main/skills/content-strategy/SKILL.md | mkt-coreyhaines-content-strategy.md | 输入表「客户问题四类」；SOP-1 选题来源六类、「信息增量门」；SOP-2 四因子权重 40/30/20/10、日历配比 60/30/10；SOP-4 创建即复用；质量门 3、4 |
| S2 | 领域方法论 | HubSpot · How to create an editorial calendar | https://blog.hubspot.com/marketing/create-robust-editorial-calendar-ht | dm-hubspot-editorial-calendar.md | 使命（先目标再日期）；输入表「可持续节奏 90 天」；SOP-3 频率问法、日历核心字段（发布日期/主题/负责人/状态/目标人群）；输出契约《内容日历》 |
| S3 | 领域方法论 | Click Laboratory · B2B Content Audit Workflow（five-phase loop） | https://www.clicklaboratory.com/content-analytics/b2b-content-audit-workflow | dm-clicklab-content-audit.md | 使命（盘点→打分→刷新→度量）；触发「季度盘点」；SOP-8 季度盘点五步、ROT 标签、衰减阈值、优先级公式；输出契约《内容复盘》刷新队列；质量门 5 |
| S4 | 国内生态 | CSDN · 用飞书 Wiki 搭内容作战室（yandian666，2026-12-03 发布） | https://blog.csdn.net/yandian666/article/details/165612585 | cn-csdn-feishu-content-room.md | SOP-1 选题池字段（背景/人群/价值）；SOP-3 五态流转与每态负责人；SOP-7 发布链接回填与评审权限；SOP-8 控制台字段；质量门 3 |
| S5 | 国内生态·权威标准 | 国家网信办《人工智能生成合成内容标识办法》（cac.gov.cn，2025-03-14；复用 ip-data-ai-compliance 组快照） | https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm | ipd-cn-cac-ai-content-labeling.md | 使命（按条款核对）；SOP-5 AI 标识核对项（第三–六条）；输出契约《发布包》标识证据；质量门 2；升级条件 |

源数：市面 skill 1 ｜ 领域方法论 2 ｜ 国内生态 2（其中 1 条为监管权威标准）。市面 skill 仅 1 个——索引中 sanity-io/content-experimentation-best-practices、typefully/typefully、anthropics/internal-comms 未抓（预算用尽），见 summary「没查到」。

## 2. 决策日志

**采纳（11）**：选题来源六类 [S1]；信息增量门 [S1]；四因子打分 [S1]；60/30/10 配比 [S1]；先目标再日期、90 天可持续节奏 [S2]；日历核心字段 [S2]；五态流转+每态负责人与动作 [S4]；控制台四字段与最小权限 [S4]；季度五阶段盘点、ROT、衰减阈值、优先级公式 [S3]；AI 标识核对项按第三–六条 [S5]；创建即复用 [S1]。

**改造（4）**：
- HubSpot 日历字段原为 发布日期/主题/负责人/状态/目标人群 → 加「渠道」（平台多渠道发布是硬需求，来源为旧版字段）[S2]。
- Click Laboratory 的盘点以 GSC 导出为入口 → 本岗改「渠道后台按页导出 + 转化辅助 + 内容年龄」，因平台未必接 GSC [S3]。
- coreyhaines 的 60/30/10 原为 可搜索/可分享/实验 三类内容 → 本岗保留原语义但标注「起点比例非规则」[S1]。
- CSDN 的「按流程分阶段建 Wiki 空间」→ 改为内容卡状态字段 + 控制台视图（平台无飞书 Wiki）[S4]。

**拒绝（3）**：coreyhaines 的 hub-and-spoke URL 结构、programmatic-seo、关键词工具清单——SEO 实施非本岗职责（属白青玄/高远）；HubSpot 的 Google Calendar/Apps Script 同步——平台工具不同；CSDN 的 drawio 看板段落——与内容流程无关。

**冲突取舍**：
- 选题是否打分：HubSpot 只谈节奏不打分，coreyhaines 给四因子权重 → 取 coreyhaines 并标注权重可调（来源为作者经验值）。
- 复盘深度：HubSpot 止于「记录表现」，Click Laboratory 给可执行的季度循环 → 单篇表现 + 季度盘点两层并存。
- AI 标识：旧版仅「顾聆检查」，无依据 → 全部按《标识办法》条款改为可核对项；施行日期本次未核，正文不写。

## 3. 自拟·待审清单
- 「内容策略来自增长计划」输入与「缺则按上周表现选题」——旧版平台约定。
- 三关负责人分工（白青玄/沈千绘/顾聆）——来自用户附件组织架构，非外部源。
- 「每篇发布包至少 1 个复用件」的具体数量——自拟（S1 只说「创建时产出复用件」）。
- 四因子权重若调整，需记入复盘——自拟的治理规则。
- 不做清单、可复用素材归档——旧版字段保留。

自拟条目 ≈ 5 / 23 ≈ 22%（≤30% 达标）。
