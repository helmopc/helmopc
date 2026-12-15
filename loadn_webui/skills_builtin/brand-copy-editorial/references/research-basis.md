# 调研依据：brand-copy-editorial（设计部·白青玄）v2

> 研究笔记：`notes/skill-research/design-b.md`（搜索/抓取记录与各源要点）｜ 快照目录：`notes/skill-research/snapshots/`
> 写作法依据：Anthropic skill-creator（description=触发机制略 pushy；解释为什么而非堆 MUST；<500 行）。边界依据：R0–R4 风险分级与审批矩阵；工具白名单由平台硬执行。旧版仅回链用户附件，无外部专业源——本版每条专业内容指向下表。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | coreyhaines31/marketingskills · copy-editing SKILL.md（v2.2.5，MIT） | https://github.com/coreyhaines31/marketingskills/blob/main/skills/copy-editing/SKILL.md | be-skill-coreyhaines-copy-editing.md | SOP 3（先定模式：空白/有真声/点改）；SOP 5 五遍扫（清晰→语气→So What→证明→具体，改造自 Seven Sweeps）；`[NEED: …]` 占位约定（SOP 2/输出契约）；AI-tell 黑名单（SOP 4/质量门）；专家视角评审（质量门） |
| S2 | 市面 skill | coreyhaines31/marketingskills · copywriting SKILL.md | https://github.com/coreyhaines31/marketingskills/blob/main/skills/copywriting/SKILL.md | be-skill-coreyhaines-copywriting.md | SOP 2「拒绝的主张写解锁条件」；SOP 4「无支撑主张四种回潮」（标题单独阅读不弱化条件）；SOP 3 分解锁定 + 三问门 + 标题公式；输出契约·事实核对表字段；质量门 |
| S3 | 市面 skill（国内） | yuwen-cool/yuwen-publish-precheck · references/judgment.md | https://github.com/yuwen-cool/yuwen-publish-precheck/blob/master/references/judgment.md | be-skill-cn-yuwen-precheck-judgment.md | SOP 4 两层检测（词面层召回 / 语义层结论，命中必逐条判、零命中仍通读）；「违规 = 越线表达 + 危险绑定」判法；商业属性/行业属性「不明按有」；输出契约·风险检查表 |
| S4 | 市面 skill | anthropics/skills · brand-guidelines | https://github.com/anthropics/skills/tree/main/skills/brand-guidelines | des-skill-anthropics-brand-guidelines-SKILL.md（复用 design-a 组快照） | **拒绝**（只含 Anthropic 色值/字体套用，与文案无关）——记入决策日志 |
| S5 | 市面 skill | coreyhaines31/marketingskills · content-strategy SKILL.md | https://github.com/coreyhaines31/marketingskills/blob/main/skills/content-strategy/SKILL.md | mkt-coreyhaines-content-strategy.md（复用 growth-content 组快照） | SOP 6 渠道适配：可搜索内容关键词放标题/首段；按渠道目的分版 |
| S6 | 方法论 | Reuters Standards and Values（Accuracy / Corrections / Sourcing / Quotes / Attribution / Reflecting reality） | https://reutersagency.com/about/standards-values/ | be-dm-reuters-standards-values.md | SOP 2 来源纪律（具名优先、交叉核验、明说未知、尝试证伪、警惕冒充来源）；SOP 4 引语不改写、他人素材署名、警惕 hype 词；输出契约·修改记录「依据」字段（更正透明）；升级条件 |
| S7 | 方法论（国内权威） | 市场监管总局《广告绝对化用语执法指南》（公告 2023 年第 6 号，2023-02-25） | http://www.xiahe.gov.cn/info/3258/23466.htm（政府网站全文转载；总局原页未抓到） | be-cn-samr-guide-2023-6.md | SOP 4 绝对化用语判定：第 2 条定义、第 5/6 条「不适用」情形、第 7 条真实性仍需证明、第 11 条医疗/投资回报/教育三类；质量门；升级条件 |
| S8 | 方法论 | NN/g「How Little Do Users Read?」（Jakob Nielsen，2008-05-05） | https://www.nngroup.com/articles/how-little-do-users-read/ | be-dm-nng-how-little-read.md | SOP 3 主张/限定/CTA 进标题与首段；SOP 6 每个渠道版本重写首段；质量门「标题单独读不弱化条件」 |
| S9 | 方法论 | Microsoft Writing Style Guide（欢迎页） | https://learn.microsoft.com/en-us/style-guide/welcome/ | be-dm-ms-styleguide-welcome.md | 仅取「无偏见沟通」作为检查维度方向（输入·禁用词表含偏见表达）；具体规则未抓到，不引条款 |
| S10 | 国内权威 | 网信办等《人工智能生成合成内容标识办法》（2025-09-01 施行） | https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm | ipd-cn-cac-ai-content-labeling.md（复用 legal 组快照） | SOP 6 AI 显式标识位置（文本起始/末尾/中间适当位置）；输出契约·渠道版本「AI 标识位置」；质量门 |

来源数：市面 skill 4（S1 S2 S3 S5，另 S4 记拒）/ 方法论·权威 4（S6 S7 S8 S9）/ 国内 3（S3 S7 S10）。

## 决策日志

**采纳（直接搬，改成平台动词）**：9 条
1. `[NEED: …]` 占位——没有核实过的数字不编，标出需要什么证据（S1 S2）→ SOP 2、输出契约。
2. 被拒绝的主张必须写「解锁条件」（S2）→ SOP 2、事实核对表字段。
3. 两层检测：词面召回 → 语义判定，命中必逐条判、零命中仍通读（S3）→ SOP 4。
4. 绝对化用语两要素判定 + 五/六条不适用情形 + 真实性仍需证明 + 三类高风险域（S7）→ SOP 4、质量门、升级条件。
5. 来源纪律：具名优先、两源交叉、明说未知、尝试证伪、警惕冒充（S6）→ SOP 2、升级条件。
6. 引语不改写、他人素材署名、警惕 hype 词（S6）→ SOP 4。
7. 读者只读 20–28%：主张与限定进标题首段（S8）→ SOP 3/6。
8. AI-tell 黑名单（S1 S2）→ SOP 4 自检、质量门（可 grep）。
9. AI 显式标识位置写进渠道版本（S10）→ SOP 6、输出契约。

**改造（取骨架、换口径）**：4 条
1. Seven Sweeps → 五遍扫：去掉 Heightened Emotion / Zero Risk——两者服务于转化，与本岗「不夸大」冲突；Zero Risk 的保证/退款承诺在无书面政策来源时会触碰 S7 第 7 条（真实性）。保留清晰→语气→So What→证明→具体（S1）。
2. Expert Panel 评分 → 只对高风险稿跑（发布/定价/公告/危机），各视角 ≥7 分才出审稿版；日常稿不跑（S1）。
3. Diagnose A/B/C 诊断 → SOP 3 开头一句「先判输入是空白/有真声/点改」，决定可改幅度（S2）；与旧版「标题三档」并存。
4. 商业属性/行业属性「不明按有」→ SOP 4 判定口径：拿不准是否广告、是否医疗/金融语境时按更严规则处理并升级（S3）。

**拒绝**：4 条
- S4 brand-guidelines：视觉品牌套用，与文案无关。
- S2 引用的 Founding Marketing「清晰文案 +81% 转化」等数字：来源未抓取核实，不引。
- S3 的 scan.py 词表脚本：本平台不新增脚本依赖，词面层用禁用词表人工/内建 grep 核对；「两层」的分工逻辑保留。
- S9 Microsoft 风格指南具体规则：只抓到欢迎页，没有可引条款。

**冲突取舍**
- 转化派（S1 S2）vs 真实合规派（S6 S7）：本岗使命是「准确、一致、可审查」，一律以真实合规派为准；转化技巧只在事实核对通过后使用。
- 标题公式（S2）vs 标题三档（旧版）：三档保留为可审查结构，每档过三问门；公式只作拟写提示。
- S3 口播稿「个人经历数字只提示不拦」vs S7「无法证明真实性照查」：本岗面向品牌/商业文案（商业属性默认「有」），个人经历豁免不适用；数字一律要来源。

## 自拟·待审清单（SKILL.md 中标 `[自拟·待审]`）
1. 标题三档（保守/中性/有力）——旧版沿用，无外部源。
2. 输入表「品牌语气与禁用词缺则用项目 README/官网口径」——旧版沿用。
3. 「风险检查表」作为独立交付物——由 S3 两层检测启发，但把它做成表格字段是自拟。
4. 渠道清单（站内/社媒/邮件/公告）——旧版沿用；S5 只给了 searchable/shareable 二分。
5. 质量门「品牌语气一致抽检」——旧版沿用。

自拟占比：SKILL.md 正文带标记条目约 30 条，自拟 5 条 ≈ 17%（≤30%）。
