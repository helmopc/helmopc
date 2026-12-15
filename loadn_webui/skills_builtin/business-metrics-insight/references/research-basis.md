# 调研依据：business-metrics-insight（唐守拙）

> 研究笔记：`notes/skill-research/data-analysis.md` §2；快照目录：`notes/skill-research/snapshots/`。只有下表「快照文件」列存在的源才算外部源。
> 外部源 5 个：市面 skill 2 / 领域方法论 2 / 国内 1（社区级，线索级）。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | wshobson/agents · kpi-dashboard-design（SKILL.md，Troubleshooting 段） | https://github.com/wshobson/agents/blob/main/plugins/business-analytics/skills/kpi-dashboard-design/SKILL.md | wshobson-kpi-dashboard-design.md | SOP 2（看板数与财务对不上 → 查公式差异如年付摊分，对齐单一公式并写在卡片上）；SOP 4（静态阈值→告警疲劳，改滚动均值 ±2σ）；质量门「阈值非静态」；质量门「口径公式随指标展示」（Don't hide methodology） |
| S2 | 市面 skill | phuryn/pm-skills · metrics-dashboard（SKILL.md） | https://github.com/phuryn/pm-skills/tree/main/pm-product-discovery/skills/metrics-dashboard | phuryn-metrics-dashboard.md | SOP 2 每指标定义表六字段（Definition 分子/分母/时间窗、Data Source、Target、Alert Threshold）；输入表「指标字典」字段化；告警三问（阈值/谁收/响应时间）→ SOP 10 行动建议字段 |
| S3 | 领域方法论 | Adobe Analytics · Anomaly detection overview（含 Contribution Analysis） | https://experienceleague.adobe.com/en/docs/analytics/analyze/analysis-workspace/anomaly-detection/anomaly-detection | adobe-anomaly-detection.md | SOP 4（异常=相对训练期历史常态的统计偏离，带季节性感知）；SOP 6（贡献分析=按维度找关联分段，输出 Top 项与贡献占比，措辞为 association 不称因果）；质量门「因果措辞」 |
| S4 | 领域方法论 | NIST/SEMATECH e-Handbook §6.3.1 What are Control Charts? | https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc31.htm | nist-control-chart-rules.md | SOP 4（控制限 ±3σ 的出处与「按分布校正」提醒：偏态分布下 3σ 误报率上升）；SOP 5（出界→先调查找可归因原因，而不是先解释） |
| S5 | 国内（社区级） | 经管之家 ·「数据运营如何分析指标异动：从发现到定位的六步排查法」（cda2019，CDA 学员答疑区） | https://bbs.pinggu.org/thread-16745189-1-1.html | pinggu-metric-anomaly-six-steps.md | SOP 3 监控清单字段；SOP 4 三类预警规则；SOP 5 假异动清单；SOP 6 加法/乘法拆解规则；SOP 7 下钻与集中度；SOP 8 量级校验+独立源交叉验证；输出契约「异常分析卡」改为五块 |
| A1 | 用户附件（非外部源） | 《AI原生数字员工组织架构升级与Skill配置调研》§4/§6.2 | — | — | 伪日报禁令、三分法、行动建议责任人字段 |
| A2 | 用户附件（非外部源） | 《Vibecoding必备Skill类型与推荐深度调研》§3.2 | — | — | 脚本/查询留档 evidence/ |

## 决策日志

**采纳（直接照搬）**
1. 假异动先排除再归因（S5 第二步）：「跳过这步直接拆业务，很容易把数据问题当运营问题解决」——解决旧版「与上期比较→直接贡献分解」跳过数据问题的失败模式。
2. 加法拆解看绝对贡献、乘法拆解看相对变化，不混用（S5 第三步）。
3. 贡献分析只写关联分段不写因果（S3 + S5 第五步两源一致）。
4. 每指标定义表六字段（S2）：比旧版「指标字典」可核对。
5. 异动报告五块骨架（S5 第六步）→ 异常分析卡字段。
6. 量级校验：假设算出的贡献解释不了主体就放弃假设（S5 第五步）。

**改造（源的做法改成平台可执行）**
1. 阈值：S1 的「滚动均值 ±2σ」与 S4 的「±3σ 控制限、偏态要校正」数值不同 → 不硬编码倍数，写成「按指标类型选规则；统计区间法要写明窗口与倍数，并按分布校正」。
2. S2 的告警三问（阈值/谁收/响应时间）→ 并入「行动建议」的责任人/动作/截止，不单开告警配置交付物（平台无告警系统）。
3. S5 的「监控清单」→ 不单独立交付物，作为快报「数据时点表」的同级字段（指标/周期/口径/规则/责任人）。
4. S3 的贡献分析由 Adobe 算法自动出 → 本平台改为「按 1–2 个主维度下钻 + 贡献占比表」手工等价物（S5 第四步）。

**拒绝 / 未采纳**
1. S2 的 North Star/Input/Health/Business 四层框架与 S1 的 Strategic/Tactical/Operational 分层：偏看板设计，与「口径认证人」使命关系弱，不进 SOP（可在口径变更建议里引用，待审）。
2. S1 的 SMART KPI、S2 的 Lean Analytics 四标准：选指标阶段的方法，不是日报阶段，不进 SOP。
3. S5 的「第三种归因验证手段」与「四项假异动」在快照里被截断 → 不写具体项数，只写已见到的几类。

**冲突取舍**
- 关联措辞：Adobe 用 association，pinggu 用「相关线索」——两者一致，旧版「贡献因素」改口径为「贡献（关联）因素」。
- 阈值倍数 2σ vs 3σ：见改造 1。

## 自拟·待审清单
- 触发时间 08:00、责任岗位名（聂风隽/顾长风/林知夏/秦拓）、R2/R3 审批点、工具白名单：平台硬约束，非本次对象。
- SOP 1「质量未过 → 不发布相关指标」的具体处理：附件 A1 原则的具体化。
- SOP 11「上期建议有效性复查」的跟踪表格式。
- 异常「确认率可追踪」质量门的度量方式（旧版遗留，无源）。
- 西方电气/Nelson 判异规则（连续 8 点同侧等）：未抓到原文，未写入 SOP；如需多规则判异，先补抓 NIST §6.3.2。
