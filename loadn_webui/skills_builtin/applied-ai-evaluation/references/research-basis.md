# 调研依据：applied-ai-evaluation（研发部·苏擎）

> 重写日期 2026-12-16 ｜ 研究笔记：`notes/skill-research/data-ai.md` ｜ 快照目录：`notes/skill-research/snapshots/`
> 上一版依据（用户附件、skill-creator 写作法、R0–R4 审批矩阵）继续有效，本表只列**新抓取的外部专业源**。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | skill-eval-harness（adewale，MIT）：配对 with/without 因果提升、tune/holdout/holdback、泄漏 lint、case_flags、sign-flip 区间（<6 对无界）、noise_check、断言 severity、裁判对齐、成本遥测 | https://github.com/adewale/skill-eval-harness | aae-skill-adewale-skill-eval-harness.md | 使命第二段；输入表评估集划分/裁判项/共同约束「参考答案不进提示」；SOP 1(c)(d) 切片与 tune/holdout；SOP 1(b) 提示泄漏 lint；SOP 2 配对单位与重复；SOP 3 鲁棒/安全/成本三维 + 裁判规则；SOP 4 置信区间、<6 对不下结论、饱和/地板、拒答分开统计；SOP 5 critical 断言；输出契约「裁判模型 / 置信区间 / 泄漏检查结果」；质量门 1/2/3/5/6 |
| S2 | 方法论 | openai/evals README：eval 注册表 + 私有 eval（用工作流常见模式、不公开数据）、basic 与 model-graded 模板 | https://github.com/openai/evals | aae-skill-openai-evals-readme.md | 触发「周期性评测」；输入表「评估集缺则先建集，用工作流里常见模式造私有集」；SOP 3 质量「任务指标来自注册表或自建，两者写明」 |
| S3 | 方法论 | RAGAS Faithfulness（仓库 docs 源）：faithfulness = 可由检索上下文支撑的断言数 / 总断言数；三步算法 | https://github.com/explodinggradients/ragas/blob/main/docs/concepts/metrics/available_metrics/faithfulness.md | aae-dm-ragas-faithfulness.md | SOP 3 质量条「检索/生成类变更用有定义的指标（示例 faithfulness 定义式）」 |
| S4 | 国内（线索级） | 百度开发者中心《大模型评测：训练集与测试集数据隔离的必要性》：双阶段隔离、自动化重叠检测（MinHash/布隆/嵌入余弦阈值）、时间窗口划分、检出即终止并出泄漏报告 | https://developer.baidu.com/article/detail.html?id=7710090 | aae-cn-baidu-train-test-isolation.md | SOP 1(a) 污染检查做法；输入表共同约束「评估集不得被候选见过」的可执行化；质量门 2；升级条件「评估集污染」的处理动作 |
| — | 未抓到 | huggingface/skills 评测 skill（hugging-face-evaluation / huggingface-community-evals） | 官方 skills 索引列出 | 无（jsDelivr 404、api.github.com 404） | 不进 SKILL.md |

说明：S4 为社区文章（作者「问题终结者」，浏览量 2），只作线索与做法参考，不作权威引用；其中引用的「准确率虚高 30%+」「医院 ID 元数据」案例为作者转述，**待核**。

## 2. 决策日志

**采纳（8 条）**
1. 配对对照的单位是 (样本, 模型, 重复序号)，基线与候选必须一一配对，而不是各跑一遍比均值 [S1]。
2. 评估集分 tune（迭代可见）/ holdout（轮末或合并时才评）；评估集本身按切片组织并写明每片样本数 [S1]。
3. 泄漏检查拆成两项：数据污染（评估集 vs 训练/微调/调参数据的重叠检测）[S4] 与提示泄漏（参考答案/评分细则不得出现在被测系统输入里）[S1]。
4. 配对差异给置信区间；配对少于 6 对时区间无界，只能写「无法判定」[S1]。
5. 样本打标：饱和（两版都过→样本无区分力）、地板（两版都挂→能力缺口）、flaky（重复运行结果不稳）[S1]——失败切片分析要先排除这三类。
6. 断言分 severity：critical（一次失败即否决本轮）/ gate / soft [S1]——对应本岗「安全维度一票否决」。
7. 裁判纪律：确定性断言优先；模型裁判要记录裁判模型；裁判不能是被测模型本身；与人工标注抽检一致性 [S1]。
8. 恢复/成本：按运行记录 token/费用/时长，算「每单位提升的成本」；拒答与中断同「答错」分开统计 [S1]。

**改造（3 条）**
1. skill-eval-harness 的 holdback（评分前不暴露的样本，检测记忆）与本岗「评估集污染」场景相关，但平台没有隐藏集存储机制，改写为「holdout 集的参考答案以文件引用而非明文放进评估配置」。
2. openai/evals 的「注册表」概念在平台内没有对应物，改写为「任务指标来自既有评测包（齐乐天）或自建，两者都要写明定义」。
3. RAGAS 的 faithfulness 只适用于 RAG 类变更，作为「指标必须有定义」的样板写入，不要求所有任务都用 RAGAS。

**拒绝（3 条）**
1. skill-eval-harness 的触发矩阵（skill 是否自动加载）、ablation（消融）、lift-per-dollar 命令行细节：与本岗「模型/Prompt/检索变更评测」范围无关，不采纳。
2. affaan-m/ECC eval-harness、strands-agents/evals、OpenAI Developers 博客《Testing Agent Skills Systematically with Evals》：只在搜索摘要看到，未抓快照，按 BRIEF 不进来源表（列为线索）。
3. 知乎/CSDN 的数据污染文章：与百度开发者中心内容重叠且为转述，只作线索。

**冲突取舍**
- 「比什么」：openai/evals 以单输出对 rubric 打分为主，skill-eval-harness 以配对差异为主。本岗要回答的是「变更是变好还是变坏」，所以主干用配对差异；rubric/模型裁判降为断言类型之一。
- 「泄漏」定义：旧版只查数据重叠；两个源合并后拆成数据污染 + 提示泄漏两项，彼此不冲突。
- 「多少样本才够」：只有 skill-eval-harness 给了明确下限（6 对），百度文章没有；采用 6 对作为「能下方向性结论」的门槛，并在报告里写明来源。

## 3. 自拟·待审清单（无外部源，沿用旧版或本次新写）
| 条目 | 位置 | 说明 |
|---|---|---|
| 共同约束「脱敏数据；失败样本不可删」 | 输入表 | 平台硬约束，旧版自拟 |
| SOP 5「任一业务关键切片退化即拒，不看平均分」 | SOP、质量门 4 | 旧版自拟；S1 的 critical severity 是对单条断言而非切片，故不冒充有源 |
| 质量门「成本与延迟在预算内」 | 质量门 | S1 有成本遥测但「预算」是平台任务单口径，自拟 |
| 《失败案例集》《版本对照卡》字段 | 输出契约、deliverable-templates | 旧版自拟（版本对照卡来自调研报告 §3） |
| 升级条件四条 | 升级条件 | 平台风险分级，旧版自拟；S4 只支撑「污染→终止并出报告」的动作 |
| R3 审批点写法 | 审批点 | 平台硬约束 |

自拟占比：专业内容条目（SOP 5 步含子项 + 质量门 6 条 + 契约字段 3 组）约 30 条，自拟 6 条 = 20%，低于 30% 上限。

## 4. 写作法与边界依据（沿用）
- 写作法：Anthropic skill-creator（with-skill vs baseline 同轮、记录时长；description 含触发语境；解释为什么）。
- 边界：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行。
