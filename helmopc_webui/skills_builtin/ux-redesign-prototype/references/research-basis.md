# 调研依据：ux-redesign-prototype（设计部·李白）

研究笔记：`notes/skill-research/design-a.md`（搜索/抓取记录与要点摘要）。快照目录：`notes/skill-research/snapshots/`。标注「复用」= 同工作区其他组此前抓取的快照，本次直接引用。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | anthropics/skills · frontend-design（GitHub 官方库，许可 Complete terms in LICENSE.txt） | https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md | anthropics-frontend-design-SKILL.md（复用） | 使命（多变体一句意图、令牌约束）；SOP1 主题不明先确认；SOP5 令牌方案对照需求审、大胆一处、真实文案；SOP7 自审；输出契约·方向说明/变体清单；质量门 1 |
| S2 | 市面 skill | vercel-labs/agent-skills · web-design-guidelines（规则钉在 commit 434b7f9，SHA256 校验） | https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines | fe-skill-vercel-web-design-guidelines.md + fe-skill-vercel-web-interface-guidelines-command.md（复用） | SOP5 reduced-motion；SOP6 键盘可达/焦点可见/label 可点/错误内联聚焦首个错误/空态；质量门 5 |
| S3 | 市面 skill | stas4000/tastegate（经 sickn33/agentic-awesome-skills 适配副本，AAS 索引标 MIT） | https://github.com/stas4000/tastegate ｜ 副本 https://cdn.jsdelivr.net/gh/sickn33/agentic-awesome-skills@main/skills/tastegate/SKILL.md | des-skill-tastegate-SKILL.md | 使命（浏览器能看见模型看不见的问题）；SOP1 一行读题/受众/记忆点/简报优先；SOP2 两视口 390×844/1440×900；SOP5 craft floor 规格；SOP6 门禁规则与误报处理；SOP7 亲眼看截图；输出契约·门禁报告；质量门 2/3/4/5/9 |
| S4 | 方法论 | Nielsen Norman Group · 10 Usability Heuristics for User Interface Design（1994，2024-01 复审） | https://www.nngroup.com/articles/ten-usability-heuristics/ | des-dm-nng-ten-heuristics.md | SOP3 用启发式清单预检现有路径 |
| S5 | 方法论 | Nielsen Norman Group · Usability Testing 101（2026-11-27 版） | https://www.nngroup.com/articles/usability-testing-101/ | des-dm-nng-usability-testing-101.md | SOP2 基线指标（任务成功/耗时/错误、同任务可比）；SOP8 测试脚本字段（任务措辞/判据/记录项/执行人/形态）；输出契约·前后对照/测试脚本；质量门 7/8 |
| S6 | 方法论 | Nielsen Norman Group · Information Architecture: Study Guide | https://www.nngroup.com/articles/ia-study-guide/ | des-dm-nng-ia-study-guide.md | 输入表（证据缺失→待验证项）；SOP4 结构→导航→标签、卡片分类/树测试 |
| S7 | 方法论 | Nielsen Norman Group · Error-Message Guidelines | https://www.nngroup.com/articles/error-message-guidelines/ | fe-dm-nng-error-message-guidelines.md（复用） | SOP6 错误文案四条 |
| S8 | 方法论 | Figma Learn · Overview of variables, collections, and modes | https://help.figma.com/hc/en-us/articles/14506821864087-Overview-of-variables-collections-and-modes | des-dm-figma-variables-overview.md | 使命（变量别名而非硬编码）；输入表 tokens 行；质量门 6 |
| S9 | 国内 | Ant Design · 设计价值观（蚂蚁集团，仓内 docs/spec/values.zh-CN.md@master） | https://cdn.jsdelivr.net/gh/ant-design/ant-design@master/docs/spec/values.zh-CN.md | des-cn-antd-design-values.md | 使命（确定性：抽象/模块化降低合作熵）；SOP4 按场景组织功能 |
| S10 | 国内 | 墨刀 · 组件状态怎么设计？默认、悬停、禁用、加载、错误与变体清单（2026-10-08 更新） | https://modao.cc/ad/blog/component-state-and-variant-guide.html | fe-cn-modao-component-states.md（复用） | SOP3 页面状态 vs 组件状态；SOP6 失败必须有出口；输出契约·交互说明；质量门 4 |

写作法依据：Anthropic skill-creator（description 含触发语境与「用本 Skill」；解释为什么而非堆 MUST；<500 行）。边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台硬执行。

## 2. 决策日志

**采纳（直接落地）**：10 条
1. tastegate「Read the room」一行读题 + 三个档位 + 一个记忆点 → SOP1。
2. tastegate 门禁两视口 390×844 / 1440×900 + 每条问题带规则/视口/元素 + 误报需对照真实渲染 → SOP2、SOP6、输出契约·门禁报告。
3. tastegate「门禁后必须亲眼看两张截图」→ SOP7 与质量门 9。
4. NN/g UT101 的 task success / time on task / errors 作为基线与前后对照唯一口径，且新旧必须同一组任务 → SOP2、质量门 7。
5. NN/g UT101 任务措辞风险 → 测试脚本增加「场景措辞」「记录项」「执行形态」字段 → SOP8、输出契约。
6. NN/g IA 指南「结构→导航→标签」与卡片分类/树测试 → SOP4。
7. 墨刀「页面状态 vs 组件状态」区分与「失败必须可恢复」→ SOP3、SOP6。
8. Figma 变量别名/模式 → 令牌引用硬约束（质量门 6）。
9. Vercel WIG 键盘/焦点/label/错误内联/空态规则 → SOP6、质量门 5。
10. NN/g 十启发式作为现有路径预检清单 → SOP3。

**改造（换成本平台可执行动词或修正口径）**：3 条
1. frontend-design「两遍法（令牌方案 → 对照 brief 审 → 动手）」原面向从零建站；本岗受「基于现有 tokens 精修、不新造风格」约束，改为「令牌方案只列引用的现有变量 + 缺项标注」，并保留「默认套路自审」。
2. frontend-design「选有个性字体、不用默认字族」与本岗令牌约束冲突：改为字体按项目令牌，令牌缺展示字阶时才按其建议补一档。
3. tastegate「行宽 60–75 字符」vs frontend-design「<80 字符」：取更窄且可门禁测的 60–75。

**拒绝（有源但不用）**：2 条
1. anthropics/canvas-design 的「视觉哲学先行、文字极少」：适合海报艺术图，不适合页面重设计；仅其「第二遍只精修不加图形」思想并入沈千绘岗。
2. JTBD（搜索命中均为第三方转述，未抓到 Intercom 官方页）：不引用，目标路径以 NN/g IA/任务口径为准。

**冲突取舍**：见改造 2/3；另 HEART 框架（派单建议）因 research.google 502 未抓到，基线指标不冒充 HEART，记入没查到。

## 3. 自拟·待审清单

本次 SKILL.md 正文未标 `[自拟·待审]` 的条目均有 S#；以下为沿用旧版、无外部源的平台约束（非本次对象，不计入自拟比例）：
- 触发条件、输入表「共同约束：不读取生产用户数据；演示脱敏」（平台安全纪律）。
- 审批点 R3、工具与边界（平台硬约束）。
- 升级条件三条：均为旧版条目的具体化（新增「需求钉死方向与品牌令牌冲突」一条，属本岗经验，待审）。

自拟比例估计：SOP 9 步、质量门 9 条、输出契约 6 项中，无源条目 0 条；升级条件 1 条经验项待审 → 约 3%。
