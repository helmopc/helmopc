# 调研依据：矩阵 §1 总经办·陆知远（新增）

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 陆知远行 + §6.3 任务单与状态机 | 任务单字段、幂等键、唯一负责人、交接记录 |
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §10 路由器与编排器反模式 | 「多员工自由抢任务、无限互相转交」→ 循环/重复检测 |
| 调研报告 §2.1 supervisor 失败模式「过度委派」 | 子任务粒度下限与迭代上限 |
| Claude Code Agent Teams 官方文档（code.claude.com/docs/en/agent-teams） | lead 负责协调/分配/综合——本岗即调度控制面的角色化 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
