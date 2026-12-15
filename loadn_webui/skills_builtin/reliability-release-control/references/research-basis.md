# 调研依据：矩阵 §1 研发部·贺聿岩

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 贺聿岩行 + §8.1 R3 生产变更审批 | 只读默认、变更单范围、回滚预案 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §10.1 发布与可逆性 + §8.2 Diátaxis Runbook | 变更/回滚写成可执行 runbook |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §10.2 运行反馈入规格 | 复盘改进项带责任人 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
