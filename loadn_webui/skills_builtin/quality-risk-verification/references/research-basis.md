# 调研依据：quality-risk-verification（研发部·周砚）

> 组：engineering-a ｜ 研究笔记：`notes/skill-research/engineering-a.md` ｜ 快照目录：`notes/skill-research/snapshots/`（只有快照文件存在的 URL 才进表）。旧版依据（用户附件、MAST 论文、skill-creator 写作法、R0–R4 审批矩阵）仍有效，列在表末「沿用」区。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | Trail of Bits `differential-review` SKILL.md（trailofbits/skills，main；officialskills.sh 收录） | https://github.com/trailofbits/skills/blob/main/plugins/differential-review/skills/differential-review/SKILL.md | eng-skill-trailofbits-differential-review-SKILL.md（摘要页另存 eng-skill-trailofbits-differential-review.md） | SOP 1（HIGH/MEDIUM/LOW 风险触发器；按风险不按大小；重构证明 LOW 前按 HIGH）、SOP 6（git blame 删除行、升级触发、爆炸半径=数调用方）、SOP 7（缺陷引用行号+commit、写文件）、SOP 8（无测试=风险升级；覆盖限制与置信度）、输出契约·报告、质量门 1/2/6、升级条件 |
| S2 | 市面 skill | obra/superpowers `verification-before-completion`（SKILL.md，main） | https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md | eng-skill-superpowers-verification-before-completion.md | 使命（代理自述只是线索，看 diff 独立验证）、SOP 6（已运行=本轮命令+输出+退出码）、质量门 5 |
| S3 | 领域方法论 | ISTQB CTAL-TA「Impact Analysis for Regression Test Selection」（trustedinstitute.com 对 ISTQB Advanced Test Analyst 大纲的概念页） | https://trustedinstitute.com/concept/istqb-ctal-ta/test-analyst-in-risk-based-testing/impact-analysis-for-regression-test-selection | eng-dm-istqb-ta-impact-analysis.md | SOP 1（四问：改了什么/影响什么/多险/哪些用例；可能性×影响因子；涟漪范围清单）、SOP 3（选择策略：全量/修改法/风险排序/覆盖法/冒烟必跑）、SOP 8（未受影响区出失败=影响分析不完整，回灌）、输入表、输出契约·影响分析与选测依据、质量门 2/3 |
| S4 | 领域方法论/工具文档 | PIT（pitest.org）Basic Concepts | https://pitest.org/quickstart/basic_concepts/ | eng-dm-pitest-basic-concepts.md | SOP 5（变异算子：边界/取反/返回值/删调用；KILLED/SURVIVED/NO_COVERAGE；等价变异不追、不设 100%）、输出契约·变异检查结果、质量门 4 |
| S5 | 国内生态（社区级，转述美团技术团队公开实践） | 霍格沃兹测试人子期「美团31万行AI重构复盘里，最值得测试团队抄的不是工具」（CSDN，2026-10-10） | https://blog.csdn.net/hogwarts_ziqi/article/details/167393420 | eng-cn-meituan-ai-refactor-qa.md | 使命（代码与测试一致地错）、输入表（影响五项）、SOP 2（三类变更→测试层次/门禁）、SOP 4（高风险断言独立来源）、SOP 6（七项轨迹核查清单）、SOP 8（报告四问、灰度指标与回滚信号）、输出契约·发布风险清单、质量门 5 |
| 沿用 | 论文 | MAST arXiv 2503.13657（失败三分类：规格 41.8% / 协作失配 36.9% / 验证 21.3%） | — | — | 分层验证：能跑 / 行为对 / 意图对齐（旧版 research-basis） |
| 沿用 | 用户附件 | 《AI原生数字员工组织架构升级与Skill配置调研》§4 周砚行 + §9.1 五层评测 | — | — | 结果+轨迹双验收、通过/受限/阻塞（旧版） |
| 沿用 | 用户附件 | 《Vibecoding必备Skill类型与推荐深度调研》§6.1–6.2 | — | — | flaky 治理、不删测试；绑定 systematic-debugging / test-rigor / mutation-testing（旧版） |

渠道记录：S1 由共享索引（voltagent L574）定位，`r fetch` officialskills.sh 摘要页成功，再经 api.github.com contents 列目录找到 SKILL.md 路径抓取；S2 见陈默表；S3 由 S3 搜索（tavily「risk-based testing ISTQB … impact analysis」）定位后 `r fetch`；S4 直接 `r fetch` pitest.org；S5 见陈默表。详见研究笔记 §2。

## 决策日志

**采纳（15 条，直接按源落地）**
1. 风险触发器：认证/加密/外部调用/资金转移/校验删除=HIGH；业务逻辑/状态变更/新公共 API=MEDIUM；注释/测试/UI/日志=LOW [S1]。
2. 按风险不按 diff 大小（Heartbleed 两行）；「只是重构」在证明 LOW 之前按 HIGH 分析 [S1]。
3. 爆炸半径 = 量化数调用方，不靠直觉 [S1]。
4. 对删除的安全相关代码做 git blame/log，检测是否重现已修 bug [S1]。
5. 缺测试 = 风险升级：报告标注、提升严重度 [S1]。
6. 升级触发（小 PR 也做深分析）：删除来自 security/CVE/fix 提交的代码、访问控制修饰符放宽、校验删除无替代、新增外部调用无检查、高爆炸半径 + HIGH [S1]。
7. 报告必须落文件，发现引用行号 + commit，写明覆盖限制与置信度 [S1]。
8. 影响分析四问与七步（识别变更 → 追踪受影响项 → 依赖与涟漪 → 风险=可能性×影响 → 选测 → 补缺口 → 执行回灌）[S3]。
9. 风险因子：可能性=复杂度/依赖数/缺陷聚集史/开发熟悉度；影响=业务关键度/用户数/资金·法律·安全后果/可见度；高风险→更多测试、更早执行 [S3]。
10. 选测策略五类：全量（影响判定不了或极高风险）、修改法、风险排序、覆盖法、核心冒烟子集必跑 [S3]。
11. 「未受影响」区域出失败 = 影响分析不完整，回灌风险分析与追踪记录 [S3]。
12. 变异检查：边界算子（`>=`→`>`）、取反、改返回值、删调用；结果 KILLED/SURVIVED/NO_COVERAGE；等价变异存在故不设 100% [S4]。
13. 七项轨迹核查清单（需求外文件 / 测试删跳放 / 接口·Schema·配置·日志漂移 / 金额·权限·状态副作用 / 空环境复现 / 失败可定位 / 灰度与回滚条件）[S5]。
14. 三类变更 → 测试层次与门禁（局部纯逻辑定向回归；跨模块接口/Schema 契约+上下游；金额·权限·状态机·数据迁移 → 人工评审 + 灰度门禁）[S5]。
15. 报告四问（识别了哪些风险 / 哪些证据支持发布 / 哪些未知仍在 / 什么信号要回滚）；高风险断言来自业务规则、历史事故、独立数据而非写补丁的同一上下文 [S5]。

**改造（5 条）**
1. trailofbits 的对抗建模 / 可利用性评级 / 子代理分派（安全审计专用）→ 本岗只在 HIGH 风险项保留一句攻击者视角（「这个改动能让谁做什么原本做不到的事」），不展开 exploit 评级与多代理。
2. ISTQB 的双向追踪矩阵（需求→设计→代码→用例）→ 平台无 RTM 工具，改为「Grep 数调用方 + 读需求单验收条目 + 历史缺陷聚集」作替代追踪，并在报告写明追踪依据；依据不完整时与团队复核（源也如此要求）[S3]。
3. PIT 的整库工具化变异 → 限定「关键逻辑（金额/权限/状态机/边界条件）」做手写变异检查，不要求装 PIT；存活变异必须列出并说明（等价或缺口）[S4]。
4. 美团七项之「是否定义灰度指标与回滚条件」→ 本岗不执行发布，改为 R3 变更的《发布风险清单》必含灰度指标与回滚触发信号 [S5]。
5. 旧版「按变更半径决定范围」一句话 → 展开为四问影响分析 + 风险分级 + 五类选测策略（旧版无源，现由 S3/S1/S5 支撑）。

**拒绝（4 条）**
1. trailofbits 的报告模板格式与 issue-writer 集成 → 不引入（报告字段按平台交接契约自定）。
2. ISTQB 的覆盖率工具 / RTM 作为硬要求 → 只作可选依据。
3. PIT 工具链 → 不强制（技术栈不限）。
4. 美团文「把历史缺陷写成 pytest 规则/CI 门禁」→ 属实现岗与 CI 建设，本岗只在发布风险清单中建议。

**冲突取舍**
- 测试范围：实现者（陈默）按 superpowers 跑全量 [陈默 S1]；本岗按 ISTQB/美团文「影响分析选测、冒烟必跑、判定不了才全量」[S3][S5]。两岗口径不同、各有其源；本岗若发现 PR 的测试证据只跑了改动文件，记为轨迹核查缺陷（对照陈默 SOP 7）。
- 按大小 vs 按风险：旧版「微小文案改动局部检查即可」按大小；trailofbits 按风险 [S1]。取舍：先分级（LOW 才允许局部检查），文案改动若触及权限文案/金额展示则不是 LOW。
- 变异目标：旧版绑定 mutation-testing 但无口径；PIT 承认等价变异 [S4] → 不设 100%，改为「存活变异必须列出并说明」。

## 自拟·待审清单（无外部源，待审）
1. 结论三档「通过 / 受限通过 / 阻塞」与「误阻塞率可控」质量门（来自用户附件的口径，无公开源）。
2. 缺陷单字段「期望 vs 实际」「影响」「状态（已确认/疑似）」（位置+复现步骤+证据有 S1；Mozilla/Google 缺陷报告指南未抓）。
3. 「关键路径有正向/反向/边界用例」的三分类口径（变异检查有 S4，三分类本身无源）。
4. 共同约束「测试数据独立、不污染共享环境；不以重试掩盖 flaky」。
5. 输入表「缺验收标准 → 先补可测试判据」。
6. 冒烟子集的具体规模与选取规则（S3 只说 small set）。
7. 输入表把「陈默 PR 的影响五项」列为必需输入——跨岗契约是平台自拟。
