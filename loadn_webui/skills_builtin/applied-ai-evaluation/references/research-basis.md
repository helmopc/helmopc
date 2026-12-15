# 调研依据：矩阵 §1 研发部·苏擎

矩阵：`artifacts/opc-skill-matrix.md` ｜ 调研报告：`artifacts/opc-multi-agent-research.md`（含来源清单）。

| 来源 | 落到本 Skill 的哪里 |
|---|---|
| 《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15） §4 苏擎行 | 泄漏检查、基线 vs 候选、四维评估、失败切片 |
| Anthropic skill-creator SKILL.md（github.com/anthropics/skills）（with-skill vs baseline 同轮并发、记录时长） | 同轮对照纪律 |
| 调研报告 §3 共性交接哲学 | 版本对照卡 = 可校验产物 |

写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。
边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。
