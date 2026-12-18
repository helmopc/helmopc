# 调研依据：growth-experiment-operations（高远·增长运营）

> 研究笔记：`notes/skill-research/growth-content.md` §3；快照目录 `notes/skill-research/snapshots/`（快照文件存在的 URL 才入表）。基线：用户附件《AI原生数字员工组织架构升级与Skill配置调研》§4 高远行 / §8.1 R3 审批（平台边界，不计入外部源）。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | coreyhaines31/marketingskills · ab-testing（GitHub，main） | https://github.com/coreyhaines31/marketingskills/blob/main/skills/ab-testing/SKILL.md | mkt-coreyhaines-ab-testing.md | 使命（假设先行）；SOP-3 假设结构「因为/我们相信/将…」、主/辅/护栏指标三分类；SOP-4 上线前清单 6 项、上线中禁改变体/禁加流量/记混淆项、不偷看；SOP-5 分析清单 6 问与结果解读表；质量门 1、3 |
| S2 | 市面 skill | phuryn/pm-skills · ab-test-analysis（GitHub，main；复用 data-analysis 组快照） | https://github.com/phuryn/pm-skills/tree/main/pm-data-analytics/skills/ab-test-analysis | phuryn-ab-test-analysis.md | SOP-5 结论三选一（上线/延长/停止）；输出契约《实验复盘》状态栏 |
| S3 | 市面 skill | realkimbarrett/advertising-skills · performance-diagnosis（GitHub，master；537B 极简） | https://github.com/realkimbarrett/advertising-skills/blob/master/skills/operator-os/performance-diagnosis/SKILL.md | mkt-realkimbarrett-performance-diagnosis.md | SOP-2 投放类按 Offer→受众→素材→漏斗→销售 找瓶颈、先诊断再改 |
| S4 | 领域方法论 | Rework · Growth Experiment Design: Hypothesis to MDE to Readout | https://resources.rework.com/guides/growth-marketer-playbooks/growth-experiment-design-mde | dm-rework-growth-experiment-design.md | 使命（交付物是 readout）；SOP-3 实验卡预注册字段（主指标带基线/护栏阈值/MDE/样本与周期/Kill 条件 48h/决策日/回滚负责人）、餐巾纸公式 n≈16·p(1−p)/MDE²、ICE/RICE 排序与并行上限；SOP-5 readout 一页格式与五种失败模式；审批点补充「预注册后不可改」；质量门 1、3；升级条件 |
| S5 | 领域方法论 | Evan Miller · How Not To Run An A/B Test | https://www.evanmiller.org/how-not-to-run-an-ab-test.html | dm-evanmiller-ab-test.md | SOP-3 样本量事先定；SOP-4 不偷看不早停；质量门 3 |
| S6 | 领域方法论 | Brian Balfour · Don't Let Your North Star Metric Deceive You | https://brianbalfour.com/essays/north-star-metric-growth | dm-balfour-north-star.md | SOP-1 渠道日报区分输出指标（记分牌）与输入指标（可操作）；输入表「基线值」 |
| S7 | 领域方法论 | The Ultimate Guide to A/B Testing（Lenny's Podcast 269 期 Kohavi 方法论提炼；载体为 GitHub 指南文件 AlexOmey/lessons-from-lenny；复用 data-analysis 组快照） | https://github.com/AlexOmey/lessons-from-lenny/blob/main/lenny-skills-plugin/guides/THE-ULTIMATE-AB-TESTING-GUIDE.md | lenny-ultimate-ab-testing-guide.md | SOP-1 SRM 先查；SOP-3 护栏指标「不许变差」与反向指标定价；SOP-5 p<0.01 上线建议/不显著不上/大改拆小步；质量门 2、4；升级条件 |
| S8 | 领域方法论 | Amplitude Docs · Sample Ratio Mismatch（复用 data-analysis 组快照） | https://amplitude.com/docs/feature-experiment/troubleshooting/sample-ratio-mismatch | amplitude-srm.md | SOP-1 SRM 判定「分组流量比与设定不符即结果作废」；质量门 2；升级条件 |
| S9 | 国内生态 | 鸟哥笔记 · 如何复盘增长策略的落地实验（杨三季，2020-06-24） | https://www.niaogebiji.com/article-27409-1.html | cn-niaogebiji-growth-experiment-review.md | SOP-5 复盘先评可信性（时长太短/新奇效应/高频用户偏差/分流不均/并行干扰/中途改设置）；三类指标核心/辅助/反向；结果三种→下一步；升级条件「实验相互污染」 |
| S10 | 国内生态（线索） | 人人都是产品经理 · 有底线的样本量（一颗糯米C，2017-10-18；复用 data-analysis 组快照，URL 取自该组日志，待核） | http://www.woshipm.com/user-research/819366.html | woshipm-abtest-sample-size.md | SOP-3 样本量由显著性水平与功效决定（佐证 S5，不作权威） |

源数：市面 skill 3 ｜ 领域方法论 4 ｜ 国内生态 2（含 1 条线索）。

## 2. 决策日志

**采纳（14）**：假设结构 Because/Believe/Will [S1]；主/辅/护栏三分类 [S1][S4]；MDE 与餐巾纸样本量公式 [S4][S5]；决策日固定 [S4]；护栏恶化 48h 即杀 [S4]；上线前清单 6 项 [S1]；上线中禁改变体/禁加流量/记混淆项 [S1]；不偷看不早停 [S1][S5]；SRM 作第一有效性检查 [S7][S8]；复盘状态三选一 [S2][S4]；结果解读四格 [S1]；复盘先评可信性的六类坑 [S9]；投放瓶颈五段诊断 [S3]；输出/输入指标区分 [S6]。

**改造（5）**：
- 并行实验：Rework 说受流量与注意力约束（无数字）→ 改为「同时在跑的实验数写进实验卡，同一人群同一路径不并行」[S4][S9]。
- 序贯检验：Rework 承认 msPRT 可合法早停，本平台无实验平台 → 不采用，改固定决策日 [S4][S5]。
- 显著阈值：Kohavi 的 p<0.01 偏严 → 质量门用 α=0.05 + 必报置信区间，「上线建议」栏引用 p<0.01 作参考 [S7]。
- 反向指标定价（Amazon spam 成本）：本岗无定价数据 → 改为「护栏指标必须写阈值与触发动作」[S7][S4]。
- 旧版「有效实验占比可统计」保留，补「季度汇总学习」[S7]。

**拒绝（3）**：coreyhaines 的客户端/服务端实现与工具清单（PostHog/Optimizely 等）——平台无实验工具，不写；Rework 的 CUPED/序贯方案——同上；GrowingIO/知乎流程图五步——与现有 SOP 同构，不新增步骤。

**冲突取舍**：
- 停止规则三派（固定样本量 vs 序贯 vs 护栏即杀）：取「固定决策日 + 不偷看」为主，护栏 48h 即杀为唯一例外——安全优先于统计纯度。
- 指标三套同构说法：实验卡用主/辅/护栏（英文社区通用，便于外部对照），渠道日报用输出/输入（Balfour）。

## 3. 自拟·待审清单
- 「工作日 09:30」触发时点、渠道日报字段——平台原有，无外部源。
- 实验卡「预算」字段与《预算使用表》——来自用户附件 R3 审批矩阵，非外部源。
- 实验库三态（成立/不成立/不确定）与 readout 三态（Shipped/Killed/Inconclusive）的映射措辞——自拟。
- 「大改拆小步」写进升级条件而非 SOP——自拟位置。

自拟条目 ≈ 4 / 23 ≈ 17%（≤30% 达标）。
