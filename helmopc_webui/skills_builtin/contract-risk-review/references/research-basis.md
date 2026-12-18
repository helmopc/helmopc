# 调研依据：contract-risk-review（法务部·法务顾问 方维正）

> 组：legal ｜ 重写日期：2026-12-16 ｜ 研究笔记：`notes/skill-research/legal.md` ｜ 快照：`notes/skill-research/snapshots/`
> 平台硬约束（十节顺序、工具白名单、R3/R4 审批点、交接契约五节、通用纪律）保持原样，不在本次来源对照范围。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | evolsb/claude-legal-skill README（Chris Sheehan，MIT，v3.0.0；基于 CUAD 41 类风险标签，ContractEval F1≈0.62） | https://github.com/evolsb/claude-legal-skill/blob/main/README.md | crr-github-evolsb-legal-readme.md | 使命（第一遍定位）；SOP 0 红旗五类；SOP 1 立场感知与合同类型清单；SOP 2 SaaS/MSA 补充项；SOP 3 市场区间（标经验值）；SOP 4 可谈性；SOP 5 缺失条款与内部一致性；输出契约（可谈性字段）；质量门（区间标注、非法律意见）；升级条件 |
| S2 | 市面 skill | borghei/Claude-Skills `legal/nda-review` SKILL.md（The Glass Room，MIT+Commons Clause，v1.0.0，2026-04-10） | https://github.com/borghei/Claude-Skills/blob/main/legal/nda-review/SKILL.md | crr-github-borghei-nda-review.md | 输入表（立场/不可接受项两行）；SOP 0 NDA 七类红旗；SOP 2 NDA 补充清单；SOP 3 issue 字段与 H/M/L 定义；SOP 4 首选+退让+理由+责任人+截止、H/M/L→必改/可让/可接受映射；SOP 6 责任人/截止；输出契约（引文字段、勾选表）；质量门 2–4；升级条件 |
| S3 | 领域方法论 | Harvey.ai《The Contract Review Process: Step-by-Step Guide, Checklist, and Practical Tips》（法律 AI 厂商公开方法） | https://www.harvey.ai/blog/contract-review-process | crr-dm-harvey-contract-review-process.md | 使命（第一遍分诊、判断留给人）；SOP 0 为何先扫；输入表（playbook 行）；SOP 2 通用项细化（上限按次/累计/除外、因违约 vs 任意终止、自动续约通知、存续条款、IP 三分）；SOP 6 外部律师触发；质量门 7；升级条件 |
| S4 | 国内生态 | CSDN 博客《AI智能体｜扣子（Coze）工作流搭建【法务审查自动化】》（作者 Zhima0522；**线索级，仅借鉴「公司信息查询＝主体核验」节点**） | https://blog.csdn.net/Zhima0522/article/details/152447441 | crr-cn-coze-legal-review-workflow.md | SOP 1 主体核验动作（核验规则本身为 [自拟·待审]） |
| — | 写作法 | Anthropic skill-creator（description 含触发语境；解释为什么而非堆 MUST；<500 行） | 原版沿用 | — | 全文写法 |

未抓到、不进表的线索（不得引用）：bindlegal 企业法务清单、vaquill 企业内部 playbook、By Design Law 8 条清单、eigent-ai contract-review-risk-scoring、律所文章「违约金不超实际损失 30%」经验值、民法典官方全文。

## 2. 决策日志

**采纳（14）**：立场感知/立场三问（S1+S2）；红旗快扫先于细读并决定深度（S3 分诊 + S1/S2 红旗清单）；按合同类型选清单（S1）；issue log 含原文引文（S2）；H/M/L 定义与行动时限（S2）；首选+退让措辞+理由（S2）；责任人+截止（S2）；可谈性高中低（S1）；缺失条款检查（S1）；内部一致性检查（S1）；责任上限三看（大小/按次或累计/除外）（S3）；终止两分法+自动续约+存续条款（S3）；IP 三分（背景/共同/终止后）（S3）；外部律师触发三条件（S3）。

**改造（4）**：① 谈判优先级保留平台字段「必改/可让/可接受」，用 H/M/L 定义其含义（H→必改签署前、M→可让须记录、L→可接受），因为 deliverable-templates 与下游（秦拓）已用该套标签；② 市场基准阈值只取责任上限与自动续约通知两项，且强制标「美国市场经验值、非法律规定」（本公司合同以中国法为主，竞业年限等不可移植）；③ borghei 的「见红旗即停止审查并升级」改为「继续审查但不出结论性意见 + 待决问题表置顶」——部分产出对秦拓仍有价值，升级由平台 R3/R4 审批点承担；④ borghei 的 `nda_clause_reviewer.py` 退出码脚本不引入，统一用平台 `scripts/check_handoff.py`。

**拒绝（3）**：evolsb 的美国法域执行细节（加州等州竞业无效、特拉华 vs 纽约）与 M&A/支付/经纪清单（超出本公司合同类型）；borghei 的 M&A/雇佣/VC 变体提示（同上）；evolsb 配套 legal-redline-tools 生成 docx（平台由 doc-export 承担）。

**冲突取舍**：见改造 ③；另：borghei 要求「非 NDA 文本拒审（exit 2）」，平台无退出码机制 → 改为「触发节：无权利义务条款的文件说明不适用并退回派单方」。

## 3. 自拟·待审清单

| 位置 | 内容 | 说明 |
|---|---|---|
| SOP 1 | 主体核验：国家企业信用信息公示系统查询并附查询日期 | 来源仅为 S4 工作流节点思想与 S3 搜索线索，未抓到权威页；统一信用代码核验规则待审 |
| SOP 0 | 「≤10 分钟」时限 | 自拟（Harvey 的 24–48h 是人类法务节奏） |
| 输出契约 | 《待决问题表》增「不决定的后果」列 | 在 S2 owner+deadline 基础上自拟扩展 |
| 升级条件 | 「主体不明或查无存续」「文本缺页」 | 原版保留项，无外部源 |

自拟占比：按 SOP 步骤与质量门逐条计，自拟 4 / 总条目约 30 ≈ 13%（≤30% 目标达成）。

## 4. 法条引用纪律

本次未抓到民法典官方全文（gov.cn/npc.gov.cn 路径均失败），SKILL.md 中**不写任何条号**；违约金调整、格式条款、法定解除等若需引用，运行时由 deep-research 查官方全文并附生效日期，查不到写「待核」。
