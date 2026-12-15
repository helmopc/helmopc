# 调研依据：矩阵 §1 研发部·周砚

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 周砚行 + §9.1 五层评测 | 结果+轨迹双验收、通过/受限/阻塞 |
| 调研报告 §2.2 评估者-优化器（独立评审） | 本岗与实现者上下文隔离即独立性来源 |
| MAST 论文 arXiv 2503.13657（失败三分类：规格 41.8% / 协作失配 36.9% / 验证 21.3%） | 分层验证：能跑 / 行为对 / 意图对齐 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §6.1–6.2（flaky 治理、不删测试） | 轨迹核查：删用例/放宽断言即作弊 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §6.2 系统化调试 | 绑定 systematic-debugging / test-rigor / mutation-testing |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
