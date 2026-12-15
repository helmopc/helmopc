# 调研依据：矩阵 §1 安全与 AI 治理部·霍谨言（新增）

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 霍谨言行 + §5.2 第三方 Skill 准入七步 + §7.5 安全事件 | 准入清单、异常检测、冻结与升级 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §12 供应链（纯 Markdown 也会诱导越权；扫描零告警≠安全） | 指令审查步骤 |
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §8.2 最小权限（权限在控制面不在员工） | 不持管理员、只发起请求 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
