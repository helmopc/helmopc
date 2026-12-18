# 调研依据：product-evidence-analysis（郑明衡）

> 研究笔记：`notes/skill-research/data-analysis.md` §3；快照目录：`notes/skill-research/snapshots/`。只有下表「快照文件」列存在的源才算外部源。
> 外部源 5 个：市面 skill 2 / 领域方法论 2（其中 1 个为书籍二手笔记页）/ 国内 1（社区级，线索级）。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | phuryn/pm-skills · ab-test-analysis（SKILL.md） | https://github.com/phuryn/pm-skills/tree/main/pm-data-analytics/skills/ab-test-analysis | phuryn-ab-test-analysis.md | SOP 3 实验设置六问（假设/变体/主指标+护栏/时长/分流比）；SOP 5 功效 <80% 标记、跑满 1–2 业务周期；SOP 7 统计显著 × 实际显著（MDE）；SOP 8 决策表五格（Ship / Investigate / Extend / Stop / Don't ship）；输出契约「实验复盘」含决策建议 |
| S2 | 市面 skill | AlexOmey/lessons-from-lenny · THE-ULTIMATE-AB-TESTING-GUIDE（Lenny's Podcast 269 期提炼，Kohavi 引语） | https://github.com/AlexOmey/lessons-from-lenny/blob/main/lenny-skills-plugin/guides/THE-ULTIMATE-AB-TESTING-GUIDE.md | lenny-ultimate-ab-testing-guide.md | 使命段「flat = 不上线」；SOP 6 SRM 为第一有效性检查、结果不可信时每个数字标红；SOP 6 Twyman 定律（结果太好先找瑕疵）；SOP 4 OEC/主指标不以短期收入为唯一；输出契约「实验复盘」含可检索的实验史条目 |
| S3 | 领域方法论（书籍二手笔记，原书待核） | Kohavi/Tang/Xu《Trustworthy Online Controlled Experiments》— Adam's book notes | https://booknotes.amedcalf.com/2025/05/trustworthy-online-controlled-experiments | amedcalf-trustworthy-experiments-notes.md | SOP 4 功效 80–90%、OEC 短期可测/敏感/预测长期；SOP 6 合理性检查两类护栏（信任类=样本量符合预期；组织类=延迟等不应变）；SOP 7 2×2 实际显著×统计显著的处置、CI；SOP 7 peeking 偏差 5–10 倍→预定时长/序贯；多指标多分群=多重检验→FDR；SOP 9 分群只用实验前变量、Simpson 悖论（ramp-up 合并）；质量门对应各条 |
| S4 | 领域方法论 | Amplitude Docs · Sample Ratio Mismatch | https://docs.developers.amplitude.com/docs/en/feature-experiment/troubleshooting/sample-ratio-mismatch | amplitude-srm.md | SOP 6 SRM 定义与判定（卡方 α=.01）；排查顺序：曝光事件定义、中途改权重、分析窗口≠流量窗口、变体跳跃、分配→曝光转化率差异；质量门「分析窗口覆盖整个流量窗口」 |
| S5 | 国内（社区级） | 人人都是产品经理 ·「细节决定A/B测试的成败：有底线的样本量」（一颗糯米C，2017，Testin 团队） | http://www.woshipm.com/user-research/819366.html | woshipm-abtest-sample-size.md | SOP 5 样本量三输入（基线转化率、最小提升率、流量比）；样本不足→估计不可信→只做描述性分析；升级条件「样本不足却要结论」 |
| A1 | 用户附件（非外部源） | 《AI原生数字员工组织架构升级与Skill配置调研》§4 | — | — | 口径检查、复现、相关 vs 因果、可证伪假设 |
| A2 | 用户附件（非外部源） | 《Vibecoding必备Skill类型与推荐深度调研》§6.1 | — | — | 有分流才算因果 |

## 决策日志

**采纳（直接照搬）**
1. 复盘前先过有效性检查：SRM + 护栏不变量（S1/S2/S3/S4 四源一致，微软约 8% 实验有 SRM）——SRM 未解决则结果标「不可信」，不出结论。
2. 决策表：显著正+护栏好=上线；显著正+护栏退化=调查；不显著但正=延长；平=停；显著负=回滚（S1）。
3. 统计显著与实际显著分开判（S1 + S3 的 2×2）：CI 过了实际显著阈值才算「可能有用」。
4. 功效 <80% 或未跑满 1–2 个业务周期 → 标「不足以下结论」（S1/S3）。
5. Peek 纪律：默认预定时长、期内不读结论；要早停须事先声明用序贯检验（S3）。
6. 分群只用实验前确定的变量；ramp-up 两段不合并（Simpson）（S3）。
7. 多指标/多分群 = 多重检验，写明是否校正（S3）。
8. Twyman 定律：结果异常好先找实验瑕疵再庆祝（S2/S3）。
9. 样本量三输入（S5）与「样本不足→估计不可信」（S5）。

**改造（源的做法改成平台可执行）**
1. Amplitude 的自动 SRM 检查 → 本平台改为「用卡方检验算实际分流比 vs 设计分流比，α=.01，结果写进复盘表」。
2. Kohavi 的 FDR 校正 → 不要求实现统计校正，要求「列出本次看了几个指标/分群，并说明是否校正；未校正的结论降级为『线索』」。
3. Lenny 指南的「可检索实验史」→ 复盘交付物末尾加一条固定格式条目（实验名/假设/结果/决策/意外点），供高远与林知夏复用。
4. phuryn 的 Python 显著性脚本 → 沿用平台 `evidence/` 留档约定。

**拒绝 / 未采纳**
1. S2 的「200K 用户以下先建习惯」流量门槛、S3 的实验文化成熟度模型：组织级建议，不是单次分析步骤。
2. S2 的 OFAT/反大改版、S3 的 OEC 加权合成：属实验策略，不在本岗分析 SOP；OEC 概念只在设计字段里体现为「主指标 1 个 + 护栏 ≤4」。
3. Amplitude 的具体产品操作（曝光事件配置、User Stream）不进 SOP，只留「曝光事件定义是否一致」这一检查项。

**冲突取舍**
- 停止条件：S1 固定时长 vs S3 序贯检验 → 默认固定时长，序贯作为显式选项。
- 「不显著」处置：S1 分「正趋势→延长」与「平→停」两格；S2 Kohavi 说 flat=不上线 → 两者不冲突（延长≠上线），按 S1 五格表。
- n<30/组 旧版阈值：无源，且与功效计算不一致 → 改为「以功效计算为准；n<30/组 仅作缺省兜底」并标自拟待审。

## 自拟·待审清单
- 触发清单、责任岗位名（林知夏/顾长风/秦拓/高远/唐守拙）、R2/R3 审批点、工具白名单：平台硬约束。
- 可证伪假设句式「若观察到 Z 则不成立」（附件 A1 原则的具体化）。
- 缺省阈值 n<30/组：无源，待审（建议改为按功效计算）。
- 实验史条目的字段格式。
- 「相关 vs 因果」质量门中「混杂因素至少列 2 条」的数量要求。
