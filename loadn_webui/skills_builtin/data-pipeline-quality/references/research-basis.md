# 调研依据：矩阵 §1 数据部·聂风隽

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 聂风隽行 + §6.4 回填幂等 | 四性验证、影响范围、沙箱修复、血缘 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §6.2 系统化调试（症状→复现→假设→实验→根因→修复→回归） | 绑定 systematic-debugging |
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §8.1 R3 生产修复/回填审批 | 审批点 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
