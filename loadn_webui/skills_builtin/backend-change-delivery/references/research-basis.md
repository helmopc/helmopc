# 调研依据：矩阵 §1 研发部·陈默

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 陈默行 | 隔离分支、测试证据、迁移/回滚/影响说明、PR |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §4.1 Superpowers 三环节（澄清/完成前验证/系统化调试） | 绑定 systematic-debugging / verification-before-completion |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §10.1 可逆性优先（expand/contract） | 迁移 SOP 第 6 步 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §4.3 完成定义模板 | 通用纪律的完成定义 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
