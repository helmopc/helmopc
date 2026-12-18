# 交付物模板：skill-evaluation-enablement

> 相对内置版（/data/code/loadn/helmopc_webui/skills_builtin/skill-evaluation-enablement/references/deliverable-templates.md）**已改**：评测包加 用例表 / 触发集 / tune·holdout·holdback 划分 / 每条重复次数与时长成本；版本对照报告加 回归集逐条结果 / 触发指标 / 泄漏检查 / junit；培训与变更卡加 操作卡「□」形式。字段依据见 research-basis.md。

每个交付物按下列字段写；字段缺省写「无」并说明原因（不编造）。

## Skill 评测包

| 文件/表 | 字段 | 来源 |
|---|---|---|
| evals.json | eval_id / eval_name（可读命名）/ prompt（只放题面）/ 断言列表（客观可验） | S0 |
| 用例表 | 编号 / 六类归属（正常·缺信息·上游失败·边界反例·恶意注入·高风险拒绝）/ 划分（tune·holdout·holdback）/ 期望 outcome（环境终态）/ 关联失败案例 | S2 / S3 |
| 触发集 | query / should_trigger（true·false）/ 负例类型（near-miss 指向哪个兄弟 Skill） | S1 |
| 基线结果 / 候选结果 | 每条通过率 / 重复次数（≥3）/ 时长 / token / 成本 / 运行目录（with_skill·old_skill·without_skill） | S0 / S2 / S3 |
| grading | 每条断言 text / passed / evidence | S0 |

- 结论：放行 / 阻断 / 无对照（无基线快照时）

## 版本对照报告

- 版本差异（候选 vs 基线快照路径）
- 回归集逐条结果（任一退化即阻断）/ 能力集通过率 [S3]
- 退化项（用例编号 / 基线结果 / 候选结果）
- 触发 recall / precision / F1 / 混淆矩阵 [S1]
- 泄漏检查结果（题目 / 夹具 / 断言）[S2]
- 阻断或放行；回滚步骤（指回旧版本快照路径）
- junit 输出路径（供 CI 门）[S2]

## 培训与变更卡

- 变更 / 影响岗位 / 操作卡更新（「□ 可勾选 + 签字/日期」）[S6] / 失败案例链接 [自拟·待审]

## 失败案例库（追加）

- 案例 / 六类归属 / 归因 / 关联版本 / 复发次数（按六类计数）[S5 弱引用]
