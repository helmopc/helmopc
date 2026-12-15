# 调研依据：矩阵 §1 设计部·李白

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 李白行 | 复现与基线、目标路径、静态演示、验证计划 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §5.3 前端完成标准从「页面出现」到「任务可完成」 | 三态/键盘/控制台检查 |
| 《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15） §6.3 探索转版本化资产 | 可用性测试脚本可被他人执行 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
