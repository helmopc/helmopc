# 调研依据（v2，外部源版）：security · 安全与 AI 治理官（霍谨言）→ agent-security-governance

> 研究笔记：`notes/skill-research/security.md` ｜ 快照目录：`notes/skill-research/snapshots/` ｜ 旧版依据（仅用户附件）见仓库 `references/research-basis.md` v1。
> 规则：只有快照文件存在的 URL 才进本表；SKILL.md 行尾 `[S#]` 指向本表，`[自拟·待审]` = 无外部源。

## 1. 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | sandbaseai/awesome-workbuddy · `skill-security-audit`（CC0-1.0） | https://github.com/sandbaseai/awesome-workbuddy/blob/main/skills/skill-security-audit/SKILL.md | `sec-skill-sandbaseai-skill-security-audit.md` | SOP-2 准入七步的具体动词（审计身份/读全部被调用文件/能力清单/数据流追踪/依赖与来源/三档裁定）；输出契约《Skill 准入单》字段；质量门「每条发现可引用」「文档缺失≠安全」；工具与边界「审计默认只读」 |
| S2 | 方法论 | OWASP Top 10 for Agentic Applications 2026（官方页，2025-12-09，100+ 专家评审） | https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026 | `sec-dm-owasp-agentic-top10-2026.md` | 使命段「模型层 vs 智能体层」定位；SOP-4 风险评估采用 OWASP Agentic 分类 |
| S3 | 方法论 | OWASP Top 10 for Agentic Applications 2026 — 指南页（beri.net，列 ASI01–ASI10 / ADLC 五控制族 / 事件映射） | https://www.beri.net/learning/owasp-top-10-agentic-applications-2026 | `sec-dm-owasp-agentic-top10-2026-guide.md` | SOP-1 ASI03；SOP-2 ASI04/05/06；SOP-3 ASI01/02/07/08/10；SOP-4 风险登记册每条映射 ASI 编号 + 真实事件（EchoLeak CVE-2025-32711 / Amazon Q / Replit）；SOP-5「冻结作用于控制面」 |
| S4 | 方法论 | OWASP Top 10 for LLM Applications 2025（官方页，2024-11-17） | https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/ | `sec-dm-owasp-llm-top10-2025.md` | SOP-4 说明「模型层风险另按 OWASP LLM Top 10 归类」；本稿不引其条目编号（快照仅 About） |
| S5 | 国内 | TC260-PG-20266A《网络安全标准实践指南——智能体部署使用安全指引》v1.0-202607（网安标委；快照为 CSDN 社区解读，条款编号待核） | https://cailiangfei.blog.csdn.net/article/details/162654080 | `sec-cn-tc260-pg-20266a-guide-csdn.md` | SOP-1 默认最小权限/季度权限复盘/配置双人复核；SOP-2 供应链尽调留证、工具白名单外拦截、高危操作人工审批节点；SOP-3 全链路日志字段、审计单条字段、告警阈值（单日高风险 >10 次；批量导出阈值）、行为基线；SOP-5 整改完成才放行、凭证回收；SOP-6 停用审批/日志归档 ≥1 年/复盘更新评估标准/资产台账；质量门日志 ≥6 个月、季度复盘 |
| S6 | 供应链案例 | ClawHavoc：恶意 OpenClaw/ClawHub skill 供应链攻击（Snyk 研究转述，corelock.net，2026-02） | https://corelock.net/blog/malicious-openclaw-skills-supply-chain-attack | `sec-dm-clawhavoc-malicious-skills-supply-chain.md` | SOP-2 审查信号（隐藏指令/假前置依赖/Base64/`curl\|sh`/持久化/骗凭据/typosquatting/记忆文件改写/装后更新）；升级条件「记忆或配置被 Skill 改写」「目录与准入哈希不一致」；质量门「扫描零告警≠安全」；SOP-2 发布者账号历史核查 |

三类计数：市面 skill 1（S1）/ 方法论 3（S2 S3 S4）/ 国内 1（S5）+ 供应链案例 1（S6，归方法论-案例）。独立外部源合计 6。

写作法依据（不计入来源数）：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；≤150 行）；平台硬约束：R0–R4 审批矩阵、工具白名单由控制面硬执行、交接契约五节、`通用纪律` 两句——原样保留。
用户附件（不计入）：附件一 §5.2 准入七步骨架、§8.2 最小权限；Vibecoding §12「纯 Markdown 也会诱导越权」——本次由 S6 实证补强。

## 2. 决策日志

### 采纳（直接落地，附来源）
1. 准入审计默认只读：不装依赖、不执行 Skill 代码、不给凭据、不接真实账号 [S1]。
2. 准入单先写审计身份（仓库 / revision 哈希 / 许可 / 最近实质更新 / 审阅文件清单），revision 不明即声明限制 [S1]。
3. 读 SKILL.md 时追到它直接调用的每个文件（脚本、hooks、manifest、安装步骤、二进制、远程 URL、环境变量、打包资产）[S1]。
4. 建能力清单 13 项（文件/命令/网络/浏览器/账户/发布/消息/删除/支付/凭据/持久化/自更新）[S1]。
5. 数据流追踪；文档缺失记「未解决问题」而非「数据不出本地」[S1]。
6. 三档裁定：Lower observed risk / Review required / High observed risk（中文：低观察风险 / 需复核 / 高观察风险）[S1]。
7. findings 分「已确认 / 情境风险 / 未答问题」三类，每条引文件路径+行号或配置字段 [S1]。
8. 风险登记册每条映射 OWASP ASI 编号 [S3]。
9. 工具白名单外的接口默认拦截；删除/批量导出/工控类高危操作插人工审批节点 [S5]。
10. 全链路日志字段：原始输入、模型输出、每次工具调用入参、返回摘要；审计单条 10 字段 [S5]。
11. 告警阈值：单日同一员工高风险调用 >10 次自动告警；批量导出超阈值自动拦截+人工审批 [S5]（阈值可由控制面配置）。
12. 配置变更双人复核并独立留痕；每季度权限复盘回收闲置高权限 [S5]。
13. 整改项全部关闭才放行下一阶段；下线走书面审批、回收全部凭证、审计日志归档 ≥1 年、复盘更新评估标准 [S5]。
14. 准入审查信号：隐藏指令、假前置依赖、编码串、`curl|sh`、持久化、骗凭据、typosquatting、记忆/配置文件改写 [S6]。
15. 发布者账号年龄与提交史核查 [S6]。

### 改造（源概念转到本平台）
1. S6 的 macOS LaunchAgent 持久化检查 → 本平台为 Linux 服务端，改为 cron/systemd 单元/启动脚本/启动配置文件改写检查。
2. S6「安装后更新不经复审」→ 平台对应「Skill 目录内容哈希 ≠ 准入单绑定哈希」即视为未审新版本（旧版已有「绑定提交哈希」，本次补上「为什么」）。
3. S1 的「最小权限测试计划用一次性数据/账号」→ 平台对应 generic 沙箱工作区 + 蜜罐凭据（`notes/.canary_tokens.md` 机制已存在）。
4. S5 五阶段（评估/准备/部署/使用/停用）→ 映射到本岗 SOP：准入=评估+准备；检测=使用；复盘=停用后复盘；不另起五阶段以保持十节结构不动。
5. S3 Replit「无视显式 freeze 删库」→ 冻结必须作用于控制面（工具白名单/任务派发开关），不依赖提示词级「请勿执行」。
6. S5 日志留存 ≥6 个月 / 归档 ≥1 年 → 平台审计账本为 append-only + 每日外置锚点，质量门写「可回溯 ≥6 个月」，归档年限由控制面定。

### 拒绝
1. S5 解读文内自绘的 LLM01–LLM10 编号映射（疑与 OWASP 官方不一致，快照无法核对）→ 不采用任何 LLM0x 编号。
2. S6 文末 CoreLock 产品推荐与定价 → 不采用。
3. garrytan/cso、BagelHole 合集 → 与 OWASP 官方源重叠，预算内不抓。
4. 知乎专栏 TC260 解读 → 只作线索，不作权威。

### 冲突取舍
- **旧版七步骨架 vs S1 审计流程**：保留附件一 §5.2 七步顺序（平台既有、测试依赖），把 S1 的具体动作填入对应步（来源固定→审计身份；指令审查→读全部被调用文件+隐藏指令信号；脚本依赖→锁文件/安装脚本/来源；工具权限→能力清单；数据流→数据流追踪；沙箱验证→最小权限测试计划；持续复核→哈希一致性+季度复核）。
- **告警阈值来源单一**（仅 S5）→ 采纳但标「阈值由控制面配置，默认值对标 S5」。

## 3. 自拟·待审清单（无外部源）

| 项 | 位置 | 说明 |
|---|---|---|
| 触发时点（每日 08:30 / 新 Skill / 权限变化 / 异常调用 / 告警 / 发布前） | ## 触发 | 平台既有排程，旧版自拟 |
| 输入表「缺则先建清单 / 缺则审计划不可审计 / 外部来源无锁→拒索引」 | ## 输入 | 旧版自拟（与 S1/S5 方向一致但无逐条源） |
| 「暂停自身扫描」 | 工具与边界 | 平台硬约束，原样 |
| 质量门「权限残留 0 / 异常调用确认率 / 整改关闭可追踪 / 事件恢复时间」 | ## 质量门 | 旧版自拟，无外部源 |
| 升级条件「疑似数据泄露 / 凭据暴露 / 跨员工横向移动 / 审批绕过」 | ## 升级条件 | 旧版自拟（S3 ASI08 横向扩散、ASI10 提供方向但非逐条源） |
| `check_handoff.py` 步骤 | SOP-7 | 平台脚本，旧版自拟 |

自拟占比：按 SKILL.md 行尾标记统计（见 summary）。
