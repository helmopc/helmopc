# 调研依据：矩阵 §1 产品部·郑明衡

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 郑明衡行 | 口径检查、复现、相关 vs 因果、可证伪假设、最小实验 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §6.1 测试层各答不同问题 | 证据分层：有分流才算因果 |
| Anthropic skill-creator SKILL.md（github.com/anthropics/skills） 评测法（with vs baseline 同轮） | 实验设计同轮对照与停止条件 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
