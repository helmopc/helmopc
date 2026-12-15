# 调研依据：frontend-experience-delivery（江晓）—— 2026-12-16 重写版

> 研究笔记：`notes/skill-research/engineering-b.md` ｜ 快照目录：`notes/skill-research/snapshots/`
> 规则：只有快照文件存在的 URL 才进本表；SKILL.md 行尾 `[S#]` 指向本表；无源的写 `[自拟·待审]`。

## 一、来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | anthropics/skills · frontend-design（官方，Google/Anthropic 设计方向 skill） | https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md | `anthropics-frontend-design-SKILL.md` | 使命（空态=行动邀请、错误不模糊）；SOP-1「先令牌方案再写代码」；SOP-3 文案规则（按钮说明动作、同名全流程）；SOP-4 质量地板（响应式到移动端、焦点可见、reduced-motion） |
| S2 | 市面 skill | vercel-labs/agent-skills · web-design-guidelines SKILL.md（审查器骨架） | https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md | `fe-skill-vercel-web-design-guidelines.md` | 质量门写法：逐条规则 + `file:line` 证据；SOP-7「对照规则逐条核对」 |
| S3 | 市面 skill（规则本体） | vercel-labs/web-interface-guidelines · command.md（固定 commit 434b7f9） | https://github.com/vercel-labs/web-interface-guidelines/blob/434b7f91364665f2f733b310ec54809bf8f37937/command.md | `fe-skill-vercel-web-interface-guidelines-command.md` | SOP-2 语义 HTML/aria-label/aria-hidden/aria-live；SOP-3 表单规则（提交前可用、错误贴字段、聚焦首错、未保存提醒）；SOP-4 焦点/reduced-motion/transform-opacity/图片宽高/tabular-nums；SOP-6 性能（虚拟化、priority、字体 swap）；质量门 可访问性/内容基线 |
| S4 | 市面 skill | anthropics/skills · webapp-testing（官方，Playwright 本地测试） | https://github.com/anthropics/skills/blob/main/skills/webapp-testing/SKILL.md | `fe-skill-anthropics-webapp-testing.md` | SOP-5「先 networkidle 再查 DOM、role=/text= 选择器、显式等待」；升级条件「浏览器环境不可用」 |
| S5 | 领域方法论/标准 | W3C Design Tokens Community Group · Design Tokens Format Module 2025.10（草案） | https://design-tokens.github.io/community-group/format/ | `fe-dm-dtcg-design-tokens-format.md` | 输入「设计令牌文件」；SOP-2「名称+$value+$type、语义层别名引用调色板层，不写裸值」 |
| S6 | 领域方法论 | Nielsen Norman Group · Error-Message Guidelines | https://www.nngroup.com/articles/error-message-guidelines/ | `fe-dm-nng-error-message-guidelines.md` | 使命（错误可恢复）；SOP-3 错误文案四条（显眼靠近、必须有文案、白话+下一步、不指责）；质量门「系统级错误有重试入口」 |
| S7 | 领域方法论 | web.dev · Core Web Vitals（中文页，Google 官方） | https://web.dev/articles/vitals | `fe-dm-webdev-core-web-vitals.md` | SOP-6 性能门（LCP ≤2.5s、INP ≤200ms、CLS ≤0.1，p75，移动/桌面分开）；输出契约「性能记录」；质量门 性能 |
| S8 | 领域方法论 | Playwright 官方文档 · Visual comparisons | https://playwright.dev/docs/test-snapshots | `fe-dm-playwright-visual-comparisons.md` | 输入「基线截图」；SOP-5 toHaveScreenshot/基线同环境/threshold 默认 0.2/maxDiffPixels；输出契约「基线与 diff 路径」；质量门 视觉回归 |
| S9 | 国内 | 墨刀 modao.cc ·《组件状态怎么设计？默认、悬停、禁用、加载与错误态清单》 | https://modao.cc/ad/blog/component-state-and-variant-guide.html | `fe-cn-modao-component-states.md` | 使命（页面状态 vs 组件状态）；SOP-1 状态矩阵 + 异步三问；SOP-3 错误三层（字段/表单/系统）；输出契约「状态矩阵核对表」；质量门 状态矩阵逐格有证据 |
| S10 | 国内 | Ant Design · README-zh_CN（蚂蚁集团开源组件库） | https://github.com/ant-design/ant-design/blob/master/README-zh_CN.md | `fe-cn-antd-readme-zh.md` | 输入「浏览器范围缺省按 browserslist defaults / last 2 versions 并标注」；SOP-2 令牌→主题变量（CSS-in-JS 定制）参照 |

写作法依据（不计入三类源）：Agent Skills 开放规范 / skill-creator（description 含触发语境与「都用本 Skill」；正文解释为什么；≤150 行）。
边界依据（平台硬约束，非本次对象）：R0–R4 审批矩阵；工具白名单由平台硬执行。

## 二、决策日志

| # | 决策 | 类型 | 依据 | 说明 |
|---|---|---|---|---|
| D1 | 「空/错/载三态」升级为「页面五态（加载/空/错误/成功/无权限）× 组件状态（默认/悬停/聚焦/禁用/加载/失败）」矩阵，并要求写明异步三问 | 采纳 | S9 | 旧版三态只在页面级，组件级缺失；墨刀区分两者后责任才清楚 |
| D2 | 错误处理按 字段级/表单级/系统级 三层写，字段级贴字段+保留输入+聚焦首错，系统级有重试入口 | 采纳+合并 | S9 + S3 + S6 | 三个源在「错误靠近出错处、必须有文案、保留用户工作」上一致；S3 补「提交时聚焦首错」 |
| D3 | 样式值只引用设计令牌，语义层别名引用调色板层 | 采纳 | S5 + S10 | DTCG 的 alias 机制；Ant Design 的 CSS-in-JS 主题定制是国内参照 |
| D4 | 可访问性条款不写 WCAG SC 编号，改用 Vercel 规则的可操作条目（aria-label/aria-hidden/aria-live/focus-visible/reduced-motion） | 改造 | S3（W3C 403 未抓到） | 避免凭记忆写条款号；条款号列入「没查到」 |
| D5 | 视觉回归质量门写为「toHaveScreenshot 全绿，或差异已在 PR 中逐条解释；基线与运行同环境」 | 改造 | S8 | 平台浏览器环境可能变化，Playwright 明示渲染受环境影响，硬性全绿会制造假失败 |
| D6 | 新增性能门（LCP/INP/CLS p75），只对「本次改动涉及的页面」测，不要求整站 | 采纳+裁剪 | S7 + S3 | 全站性能不是单次 PR 的责任范围 |
| D7 | 表单规则采纳 S3 的子集（提交前按钮可用、请求中 spinner、不拦粘贴、未保存提醒、placeholder 以 … 结尾），其余（autocomplete 细项、spellcheck）不进 SKILL 正文 | 采纳+裁剪 | S3 | 保持 ≤150 行；细项留给检查表 |
| D8 | 拒绝 S1 的「设计工作室/大胆视觉」定位——本岗实现已批准设计，不自行定义视觉方向；只取其质量地板与文案规则 | 拒绝（部分） | S1 vs 平台边界（李白/沈千绘出设计） | 避免越权重设计 |
| D9 | 拒绝 S4 的 Python 脚本模板细节，只取「networkidle 先于 DOM 检查、role=/text= 选择器、显式等待」 | 拒绝（部分） | S4 | 平台绑定 browser-stack/web-hands-on，脚本形态由平台决定 |
| D10 | 旧版「axe 类检查无严重问题」保留为质量门，但证据改为「键盘走通 + 焦点可见 + 规则清单」三类可人工核对项 | 改造 | S3 | axe 未抓到官方页，不把工具名写成来源 |

统计：采纳 5（D1/D3/D6-采纳部分/D7/D9-采纳部分）、改造 4（D2 合并、D4、D5、D10）、拒绝 2（D8、D9-拒绝部分）。

## 三、自拟·待审清单

| 位置 | 条目 | 说明 |
|---|---|---|
| 使命 | 「验收从页面出现扩展到任务可完成」 | 平台既有口径，无外部源 |
| 输入 | 接口契约缺则先对齐、不做假数据上线 | 平台边界（陈默交接），非外部源 |
| SOP-1 | 关键路径 = 用户任务链 + 退出条件 | 概念自拟，S9 只覆盖状态不覆盖路径 |
| SOP-5 | 多视口（桌面/移动）截图、零横向溢出 | S1 有「响应式到移动端」原则，但「零横向溢出」的判定口径自拟 |
| SOP-5 | 控制台零未解释错误、关键请求无失败 | 旧版自拟；S4 只讲 console_logging 示例，未讲阈值 |
| SOP-7 | check_handoff.py 流程 | 平台脚本 |
| 升级条件 | 设计不完整/接口冲突/严重交互退化 | 旧版自拟 |
| 质量门 | 「不适用」须写原因 | 自拟的可核对口径 |

自拟条目占比：约 8/28 ≈ 29%（≤30%）。
