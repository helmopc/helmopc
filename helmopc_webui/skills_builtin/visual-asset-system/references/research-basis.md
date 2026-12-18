# 调研依据：visual-asset-system（设计部·沈千绘）

研究笔记：`notes/skill-research/design-a.md`（搜索/抓取记录与要点摘要）。快照目录：`notes/skill-research/snapshots/`。标注「复用」= 同工作区其他组此前抓取的快照，本次直接引用。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | anthropics/skills · canvas-design（官方库） | https://github.com/anthropics/skills/blob/main/skills/canvas-design/SKILL.md（抓取自 jsDelivr 镜像 @main） | des-skill-anthropics-canvas-design-SKILL.md | 使命（创意在哲学层）；SOP2 视觉哲学 4–6 段；SOP5 渲染后查看/第二遍只精修；输入表字体许可；输出契约·视觉哲学 .md；质量门 5 |
| S2 | 市面 skill | anthropics/skills · brand-guidelines（官方库） | https://github.com/anthropics/skills/blob/main/skills/brand-guidelines/SKILL.md（jsDelivr @main） | des-skill-anthropics-brand-guidelines-SKILL.md | SOP6 字体「标题字体 + 正文字体 + 系统回退」结构；输出契约·设计说明字段；质量门 2 |
| S3 | 市面 skill | anthropics/skills · frontend-design（官方库） | https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md | anthropics-frontend-design-SKILL.md（复用） | 使命（令牌方案对照简报）；SOP4 两遍法/4–6 命名色值/默认套路清单/大胆一处；质量门 4 |
| S4 | 方法论 | Figma Learn · Overview of variables, collections, and modes | https://help.figma.com/hc/en-us/articles/14506821864087-Overview-of-variables-collections-and-modes | des-dm-figma-variables-overview.md | 使命（变量别名而非硬编码）；输入表 tokens 行；SOP3 四类变量/别名/集合分组/模式；输出契约·设计说明；质量门 1 |
| S5 | 方法论 | Design Tokens Community Group · Design Tokens Format Module 2025.10（Draft CG Report，2026-09-08） | https://www.designtokens.org/TR/2025.10/format/ | fe-dm-dtcg-design-tokens-format.md（复用） | 使命（$value/$type 落盘）；SOP3 DTCG 字段与别名引用写法；输出契约·令牌文件；质量门 1 |
| S6 | 市面 skill | stas4000/tastegate（经 sickn33/agentic-awesome-skills 适配副本，AAS 索引标 MIT） | https://github.com/stas4000/tastegate ｜ 副本 https://cdn.jsdelivr.net/gh/sickn33/agentic-awesome-skills@main/skills/tastegate/SKILL.md | des-skill-tastegate-SKILL.md | SOP1 一行方向/简报优先；输入表禁假文；SOP3 图标一种描边；SOP5 规格（≥16px、60–75 字符、对比 ≥4.5:1、次要文字取色）与对比度跳过人工复核；质量门 3 |
| S7 | 国内 | Ant Design · 设计价值观（蚂蚁集团，docs/spec/values.zh-CN.md@master） | https://cdn.jsdelivr.net/gh/ant-design/ant-design@master/docs/spec/values.zh-CN.md | des-cn-antd-design-values.md | SOP2 规范类资产直接复用组件（抽象/模块化/有限接口） |
| S8 | 国内 | Ant Design · 色彩（docs/spec/colors.zh-CN.md@master） | https://cdn.jsdelivr.net/gh/ant-design/ant-design@master/docs/spec/colors.zh-CN.md | des-cn-antd-color-spec.md | SOP3 两层色彩定位、功能色认知与一致；质量门 2 |
| S9 | 市面 skill | vercel-labs/agent-skills · web-design-guidelines（规则钉在 commit 434b7f9） | https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines | fe-skill-vercel-web-interface-guidelines-command.md（复用） | SOP6 还原注意（焦点环、reduced-motion 等浏览器部件要求）；输出契约·设计说明 |

写作法依据：Anthropic skill-creator（description 含触发语境与「用本 Skill」；解释为什么而非堆 MUST；<500 行）。边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台硬执行。

## 2. 决策日志

**采纳（直接落地）**：10 条
1. canvas-design 两阶段（先哲学 .md 再画布；4–6 段维度；每点一次；精工感；留解释空间）→ SOP2、输出契约。
2. canvas-design「最后一遍只精修不加图形」→ SOP5。
3. canvas-design「可下载所需字体」+ 旧版「字体许可证匹配渠道」合并为「需下载的字体先确认许可」→ 输入表共同约束。
4. frontend-design 两遍法（令牌方案 → 对照简报审默认套路 → 动手）→ SOP4。
5. frontend-design「大胆只花一处」「不用假文」→ SOP4、输入表。
6. brand-guidelines「标题字体 + 正文字体 + 系统回退、标题字号阈值以上用标题字体」结构 → SOP6、设计说明字段。
7. Figma 变量四类/别名/集合分组/模式 → SOP3、质量门 1。
8. DTCG $value/$type/$description 与 `{group.token}` 别名引用 → SOP3、输出契约·令牌文件。
9. tastegate craft floor 排版与对比度规格 → SOP5、质量门 3。
10. Ant Design 两层色彩体系与功能色认知一致 → SOP3、质量门 2。

**改造**：3 条
1. canvas-design 面向「艺术海报」；本岗资产类型多，按类型分流：海报/banner/艺术图走哲学路线，组件图标/规范类资产跳过哲学直接复用组件（依据 Ant Design 确定性「模块化」）。
2. brand-guidelines 的具体色值与字体名是 Anthropic 自家值：只取结构不抄数值。
3. Vercel WIG 原面向代码审查：本岗不审代码，只把其中「浏览器部件（焦点环/reduced-motion）也要定义」提炼为设计说明的「还原注意」。

**拒绝**：1 条
- tastegate 的门禁脚本（gate.py）与「展示字体不用 Inter/Roboto」：前者属江晓的代码门禁范围，后者与本岗「项目令牌优先」冲突，不采纳。

**冲突取舍**：canvas-design「艺术优先」vs brand-guidelines「严格品牌色表」→ 按资产类型分流（改造 1），且任何类型令牌都引用品牌变量。

## 3. 自拟·待审清单

正文所有 SOP 步骤、质量门与输出契约字段均带 S#；以下为无外部源、沿用旧版或本岗经验的条目：
- 导出包「命名版本」具体命名规范（国内搜索 S6 未找到权威交付规范页）——沿用旧版口径，待审。
- 「渠道尺寸与安全区按渠道」的具体尺寸表——需各渠道官方规格，未抓，待审。
- 升级条件新增「简报钉死的方向与品牌令牌冲突」——本岗经验，待审。
- 触发/审批点/工具边界为平台硬约束，不计。

自拟比例估计：SOP 7 步、质量门 7 条、输出契约 6 项中，无源条目 2 条（命名规范、渠道尺寸表）→ 约 10%。
