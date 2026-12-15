# 调研依据：ip-data-ai-compliance（法务部·知识产权与 AI 合规专员 顾聆）

> 组：legal ｜ 重写日期：2026-12-16 ｜ 研究笔记：`notes/skill-research/legal.md` ｜ 快照：`notes/skill-research/snapshots/`
> 平台硬约束（十节顺序、工具白名单、R3 审批点、交接契约五节、通用纪律）保持原样。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | mukul975/Privacy-Data-Protection-Skills README（Apache-2.0；282+ 结构化隐私合规 skill，覆盖 GDPR / EU AI Act / LGPD / PIPL / 跨境传输 / 保留期限 / PII 分类 / DPIA） | https://github.com/mukul975/Privacy-Data-Protection-Skills/blob/main/README.md | ipd-github-mukul975-privacy-skills-readme.md | 使命（三种失败：编造引用/漏法域/时限错）；触发（跨境、新 AI 场景）；输入表（处理活动清单行）；输出契约（依据字段）；质量门 1；升级条件（跨境） |
| S2 | 市面 skill | 同库 `skills/privacy/conducting-gdpr-dpia/SKILL.md`（DPIA：Art.35(3) 触发、EDPB WP248 两项判据、Art.35(7) 四块内容、七步流程） | https://github.com/mukul975/Privacy-Data-Protection-Skills/blob/main/skills/privacy/conducting-gdpr-dpia/SKILL.md | ipd-github-mukul975-dpia-skill.md | 使命（四块）；SOP 3 四块与触发清单；SOP 4 自动化决策按四块写；SOP 5 复查方式；质量门 3 |
| S3 | 领域方法论 | GDPR 第 5 条原则全文（gdpr-info.eu；合法公平透明 / 目的限制 / 数据最小化 / 准确 / 存储限制 / 完整保密 / 问责） | https://gdpr-info.eu/art-5-gdpr/ | ipd-dm-gdpr-art5.md | 输入表（目的不明即整改）；SOP 3 维度对照 |
| S4 | 领域方法论 | choosealicense.com Appendix（GitHub 维护的许可义务维度表：商用/分发/修改/专利/源码/声明/同许可/标注修改/网络分发/责任/商标/担保） | https://choosealicense.com/appendix/ | ipd-dm-choosealicense-appendix.md | 输入表（许可证原文路径）；SOP 2 义务维度与商标/专利排除；输出契约（权利来源字段）；质量门 2 |
| S5 | 国内权威 | 《人工智能生成合成内容标识办法》官方全文（国家网信办等四部门，国信办通字〔2025〕2 号，2025-03-14 发布，2025-09-01 施行） | https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm | ipd-cn-cac-ai-content-labeling.md | 输入表（发布说明行）；SOP 4 标识四项（第四/五/七/十条）；输出契约《标识检查》；质量门 4；升级条件 |
| S6 | 国内权威 | 《生成式人工智能服务管理暂行办法》官方全文（国家网信办等七部门，2023-07-13 公布，2023-08-15 施行） | https://www.cac.gov.cn/2023-07/13/c_1690898327029107.htm | ipd-cn-cac-genai-measures.md | SOP 2 训练数据与基础模型合法来源（第七条）；SOP 3 使用者输入与使用记录（第十一条）；升级条件（数据来源无法证明） |
| — | 写作法 | Anthropic skill-creator | 原版沿用 | — | 全文写法 |

未抓到、不进表的线索（不得引用）：《个人信息保护合规审计管理办法》官方页、PIPL 官方全文（npc.gov.cn 抓到的是导航页）、ICO 数据保护原则指南（超时）、WIPO/国知局商标续展与 PCT 期限页、phuryn/privacy-policy 与 goul4rt/lgpd-skills（仅索引条目）、Sushegaad GRC skills。

## 2. 决策日志

**采纳（12）**：引用必须「名称+条款+生效日期+可指向快照」（S1）；处理活动清单作为输入（S1/S3）；DPIA 四块作为每个处理活动的固定结构（S2）；EDPB 两项判据触发完整评估（S2）；持续复查→整改项复查方式（S2）；GDPR 五原则映射检查维度（S3）；许可义务维度作为权利来源勾选字段（S4）；商标/专利排除项单独确认（S4）；训练数据与基础模型三要求（S6 第七条）；使用者输入与记录三不得（S6 第十一条）；标识四项（显式/隐式/发布端/分发平台）（S5 第四/五/七/十条）；标识已发布且缺失→升级并下架补标（S5 第十条）。

**改造（3）**：① GDPR 术语汉化为平台口径——DPIA 写作「影响评估四块」、data minimisation 写作「最小必要」，与原版 PIPL 用语对齐；② borghei/mukul975 的多法域覆盖（CCPA/LGPD/DPDP）不引入，只保留 GDPR 作为方法论参照、国内法规为依据，跨境传输只识别不决策（平台边界）；③ choosealicense 的 13 个维度合并为 8 个与本岗相关的维度（省略私用/担保/责任限制/专利细项中的重复项）。

**拒绝（3）**：GDPR 72 小时泄露通知、EDPB 各国监管名单（法域不同，事件响应归霍谨言）；EU AI Act 时间表与风险等级（本公司业务不在其范围）；mukul975 的 282-skill 目录结构（只借鉴「每条结论可核」纪律，不复制目录）。

**冲突取舍**：原版 SOP 3 写「自动化决策的透明度与退出机制（《个人信息保护法》相关要求，引用来源）」但无源可引 → 改为「按四块评估」并以 GDPR 原则为对照维度，PIPL 条号标「待核」；原版 SOP 4 写《标识办法》「2025-09-01 施行」经 S5 官方页核实保留。

## 3. 自拟·待审清单

| 位置 | 内容 | 说明 |
|---|---|---|
| SOP 1 | 续展窗口天数「以登记机关规则为准，查不到写待核」 | 原版字段的纪律化改写；WIPO/国知局页未抓到 |
| SOP 3 | 影响评估触发清单五项（敏感个人信息/自动化决策/跨境/新 AI 场景/大规模处理） | 结构借 S2 的 EDPB 判据，国内法对应待核 |
| SOP 3 | PIPL 条号 | 官方全文未抓到，标「待核」，运行时由 deep-research 查 |
| 输出契约 | 《标识检查》独立交付物 | 从原版《数据/AI 合规检查单》拆出，因 S5 四项需附证据位置 |
| 升级条件 | 「训练/微调数据来源无法证明合法→升级」 | 依据 S6 第七条精神，升级动作本身自拟 |
| 与霍谨言分工句 | 原版保留 | 无外部源，平台组织边界 |

自拟占比：SOP 步骤与质量门逐条计，自拟 6 / 总条目约 32 ≈ 19%（≤30% 目标达成）。

## 4. 法规引用纪律

- 已有官方快照、可直接引用：《人工智能生成合成内容标识办法》（第四/五/七/十条）[S5]、《生成式人工智能服务管理暂行办法》（第七/九/十一条）[S6]，引用时带施行日期。
- 待核：PIPL 全部条号、《个人信息保护合规审计管理办法》（2025-05-01 施行）——运行时抓官方页后补入本表 S7/S8，再解除「待核」。
