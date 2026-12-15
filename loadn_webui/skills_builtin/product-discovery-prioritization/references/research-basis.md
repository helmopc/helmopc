# 调研依据：矩阵 §1 产品部·林知夏

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 林知夏行 | 四维评估、机会卡、验收标准、不做清单 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §4.2 轻量验收契约（用户价值/范围/非目标/边界/可测试验收） | 需求单必含验收标准与非目标 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §4.2 Spec Kit/OpenSpec 二选一 | 本岗只保留「每次变更都有的轻量契约」，完整设计按需 |
| MAST 论文 arXiv 2503.13657（失败三分类：规格 41.8% / 协作失配 36.9% / 验证 21.3%） | 验收标准可测试 = 「验证类失败」的前置对策 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
