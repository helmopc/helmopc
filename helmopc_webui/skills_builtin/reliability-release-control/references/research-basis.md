# 调研依据：reliability-release-control（研发部·贺聿岩）

> 组：sre ｜ 研究笔记：`notes/skill-research/sre.md` ｜ 快照目录：`notes/skill-research/snapshots/`（只有快照文件存在的 URL 才进表）。旧版依据（用户附件、R0–R4 审批矩阵、skill-creator 写作法）仍有效，列在表末「沿用」区。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | magnus919/agent-skills `site-reliability-engineering` SKILL.md（MIT；metadata 注明吸收 Seeking SRE + SRE Workbook；热度待核）「Operational closure gate」与「Incident learning gate」 | https://github.com/magnus919/agent-skills/blob/main/site-reliability-engineering/SKILL.md（经 cdn.jsdelivr.net 抓取） | sre-skill-magnus919-site-reliability-engineering.md | 使命（第一问是「怎么退、谁叫停」）；输入表（发布单含放量步骤、批准记录指向具体动作与范围）；SOP B1（动作边界七项：目标/影响人群/最大爆炸半径/成功判据/中止回滚条件/回滚目标与步骤/谁可叫停；最小可逆范围分阶段扩大）；SOP D2（用户边界验证恢复：用户侧 SLO/关键路径、依赖健康、数据正确性、稳定窗、次生影响）；SOP D3（告警消除≠恢复，保持缓解中/观察中并升级）；SOP D4（记录动作/范围/阈值/恢复证据/剩余不确定性/回滚触发器）；输出契约《复盘》「未验证边界」；质量门 1/3；升级条件 |
| S2 | 市面 skill | Rootly `rootlyhq/agent-skills` skills/incident-response SKILL.md（v3.0.0，Apache-2.0，作者 Rootly） | https://github.com/rootlyhq/agent-skills/blob/main/skills/incident-response/SKILL.md（jsDelivr 000 → api.github.com contents raw） | sre-skill-rootly-incident-response.md | 输入表（近期变更记录：发布标记/配置/特性开关/依赖）；SOP A3（发病前 48 小时窗口、按证据与时间戳排序、时间相近≠因果）；SOP C（没读过的 runbook 不算有预案）；SOP D1（动作状态四态：提议/已批准/执行中/结果已验证；批准≠执行；未报告的执行是未知）；SOP E1（先给缓解选项不等根因）；SOP E3（影响未知写未知）；输出契约《事件时间线》动作状态 |
| S3 | 领域方法论 | Google SRE 书 第 6 章「Monitoring Distributed Systems」 | https://sre.google/sre-book/monitoring-distributed-systems/ | sre-dm-google-monitoring-distributed-systems.md | 使命（告警价值在每响一次都值得行动）；输入表（四黄金信号：延迟/流量/错误/饱和度）；SOP A1（审查规则五问）；质量门 2（每条呼叫过五问）；输出契约《可靠性巡检》（四类信号/症状归档） |
| S4 | 领域方法论 | Rob Ewaschuk《My Philosophy on Alerting》（Google SRE 时期所作；快照为 msgodf 的 gist 转载，原文为 Google Doc） | https://gist.github.com/msgodf/86a3fc7fcd3ce663ff37（经 api.github.com/gists） | sre-dm-ewaschuk-philosophy-on-alerting.md | SOP A1（紧急/可行动/用户可见；宁可删噪音告警）；SOP A2（症状四分类：可用性与功能/延迟/正确性/功能专项；原因只作附带；悬崖类例外）；SOP A4（次关键告警→工单/日报；降噪清单）；SOP C（playbook 短注记不写长流程图）；质量门 2（准确率 <50% 的规则降级或删除） |
| S5 | 领域方法论 | Google SRE 书 第 14 章「Managing Incidents」 | https://sre.google/sre-book/managing-incidents/ | sre-dm-google-managing-incidents.md | SOP E1（角色三分：指挥/操作/沟通；指挥交接；止血、恢复服务、保留根因证据） |
| S6 | 领域方法论 | Google SRE 书 第 15 章「Postmortem Culture: Learning from Failure」 | https://sre.google/sre-book/postmortem-culture/ | sre-dm-google-postmortem-culture.md | SOP E2（复盘触发条件五项）；SOP E4（无责：假设善意、只谈促成因素）；SOP E5（修复按优先级入跟踪）；SOP E6（评审五问）；质量门 4 |
| S7 | 领域方法论 | Argo Rollouts 文档「Canary Deployment Strategy」 | https://argo-rollouts.readthedocs.io/en/stable/features/canary/ | sre-dm-argo-rollouts-canary.md | 输入表（放量步骤）；SOP B3（每级比例/观察窗/判定后再提升，旧版本全部通过后才缩容）；输出契约《发布检查单》放量步骤表；质量门 1 |
| S8 | 领域方法论（二手） | ITIL 4 变更启用（SmartSuite 解释页；AXELOS/PeopleCert 官方页未抓到，itsm.tools 与 changeriskintel 403） | https://www.smartsuite.com/what-is/what-is-change-enablement | sre-dm-itil4-smartsuite-change-enablement.md | SOP B2（标准/正常/紧急三类变更定审查强度，映射 R0–R2/R3/紧急预授权）；SOP B5（门禁核对含变更日历无冲突）；输出契约《发布检查单》「变更类型与审批路径」 |
| S9 | 国内生态 | 腾讯云开发者社区《故障复盘方法论：时间线还原、根因分类与改进项跟踪》（作者文，非腾讯官方规范） | https://developer.cloud.tencent.com/article/2773668 | sre-cn-tencent-postmortem-method.md | 触发（恢复后 48 小时内）；SOP E3（分钟粒度、每条带证据、统一服务器时间、标恢复用时与有效/绕路动作）；SOP E4（5 Why 收敛三类根因；问到粗心就停）；SOP E5（owner/截止/优先级 P0–P2；反面清单）；SOP E6（48 小时、90 分钟封顶）；质量门 4/5（同根因再发=复盘机制故障） |
| S10 | 国内生态 | 腾讯云开发者社区《灰度发布成熟度模型：从手动脚本到全自动智能渐进式发布》（公众号「数智化运维探索」，SRE 容量与变更专项 4/5） | https://developer.cloud.tencent.com/article/2709376 | sre-cn-tencent-canary-maturity.md | 使命（变更是故障首要诱因）；SOP B3（可灰度/可观测/可回滚底线；核心系统与高风险变更强制灰度并设熔断）；SOP B4（观察窗 ≥30 分钟、回滚 ≤10 分钟的示例口径）；质量门 1 |
| S11 | 领域方法论 | Google SRE 书 第 10 章「Practical Alerting」（Borgmon 内部为主） | https://sre.google/sre-book/practical-alerting/ | sre-dm-google-practical-alerting.md | SOP A2 末句（单机故障告警噪音大于价值，聚合到服务层再告警） |
| 沿用 | 用户附件 | 《Vibecoding必备Skill类型与推荐深度调研》§10.1 发布与可逆性 + §8.2 Diátaxis Runbook | — | — | runbook 六字段格式（前置/命令/预期输出/失败分支/回滚触发/回滚后验证）；字段内涵现由 S1/S2/S4 支撑 |
| 沿用 | 用户附件 | 《AI原生数字员工组织架构升级与Skill配置调研》§4 贺聿岩行 + §8.1 R3 生产变更审批 | — | — | 只读默认、变更单范围、R3 审批点、工具白名单 |
| 沿用 | 写作法 | Anthropic skill-creator（description=触发机制略 pushy；解释为什么而非堆 MUST） | — | — | 全文写法 |

渠道记录：S3/S5/S6/S7/S9/S10 直接 `r fetch` 已知 URL；S4 由 Q1（tavily）定位 gist 后经 api.github.com/gists 抓取；S8 由 Q3（tavily）定位，两处 403 后换 SmartSuite；S1/S2 由 Q6（tavily site:github.com）定位，S1 经 jsDelivr、S2 经 api.github.com contents 抓取；S9/S10 由 Q4/Q5（zhipu）定位。详见研究笔记 §1。

## 决策日志

**采纳（19 条，直接按源落地）**
1. 动手前界定动作边界七项（目标/影响人群/最大爆炸半径/成功判据/中止回滚条件/回滚目标与步骤/谁可叫停），取最小可逆范围、分阶段扩大 [S1]。
2. 恢复必须在用户边界验证：用户侧 SLO 或关键路径、依赖健康、数据正确性，观察稳定窗并查次生影响（积压恢复）[S1]。
3. 告警消除 ≠ 恢复：证据不足保持「缓解中/观察中」，写明未验证边界并升级，不宣布已恢复 [S1]。
4. 批准记录必须指向具体动作与范围；诊断请求、既有 runbook、自述角色都不构成授权 [S1]。
5. 审查每条告警规则过五问（紧急可行动用户可见 / 可否忽略 / 是否真伤用户 / 能否行动是否非得现在 / 是否已有人被呼叫）[S3]。
6. 输入与巡检以四黄金信号（延迟/流量/错误/饱和度）为最小监控集 [S3]。
7. 告警按症状四分类归档（可用性与功能/延迟/正确性/功能专项）；原因类信息只作附带，仅「走向悬崖」型原因可直接告警 [S4]。
8. 次关键告警降级为工单或日报并有人分诊；「看了没事」计入降噪清单；准确率 <50% 的规则必须降级或删除 [S4]。
9. 每个告警族配短注记式 playbook（含义 + 当前值得注意的点），不写长流程图 [S4]。
10. 事件分析先确立影响并按置信度排序附证据时间戳；变更相关性看发病前 48 小时窗口；时间相近不构成因果 [S2]。
11. 每个动作锚定记录状态：提议/已批准/执行中/结果已验证；批准是许可不是执行，未报告的执行是未知；影响未知写未知不写零 [S2]。
12. 没读过的 runbook 不证明其内容——发布前置只认演练过的回滚 [S2]。
13. 事件角色三分（指挥/操作/沟通），操作是唯一改系统的角色，指挥交接正式完成；第一优先级止血、恢复服务、保留根因证据 [S5]。
14. 复盘触发条件五项：用户可见宕机或降级超阈值 / 任何数据丢失 / 值班介入 / 解决时长超阈值 / 监控失效 [S6]。
15. 无责复盘（假设善意、只谈促成因素）；复盘评审五问；修复项按优先级进入跟踪 [S6]。
16. 放量步骤表：每级比例、暂停观察、评估通过后才提升为稳定版，旧版本此时才缩容 [S7]。
17. 变更分标准/正常/紧急三类定审查强度；流程为提交→评估→授权→排期实施→评审；变更日历避免冲突 [S8]。
18. 复盘时间线纪律（分钟粒度、每条带证据、统一服务器时间、标恢复用时与有效/绕路动作）；5 Why 收敛三类根因（防护缺失/设计缺陷/未知盲区）；改进项有 owner/截止/优先级 + 反面清单；48 小时内开、90 分钟封顶；同根因再发 = 复盘机制故障 [S9]。
19. 变更风控底线「可灰度、可观测、可回滚」，核心系统与高风险变更强制灰度并设熔断；观察窗与回滚时长写成可核对数字 [S10]。

**改造（6 条）**
1. Rootly「只读、不回滚生产、不改状态」→ 本岗在 R3 批准范围内可执行限定回滚；批准之外的写动作仍禁止（平台 R3 高于源）。
2. magnus919 的 ai-governance 外部控制面授权模型 → 本平台由 R3 审批 + 创始人紧急预授权替代，只保留「授权要指向具体动作与范围、可归属到人」一句。
3. ITIL 的 CAB / CMDB → 本平台不设 CAB，变更权威 = 创始人（R3）；依赖评估改读依赖清单。
4. 腾讯 L1–L5 灰度成熟度模型 → 只取「底线三原则 + 观察窗/回滚时长数字」，不建成熟度评级。
5. Argo 的 setWeight/pause K8s 语义 → 抽象为「比例·观察窗·判定·未达标动作」，不绑定编排工具。
6. SRE 书第 10 章 Borgmon 规则语法 → 不采用，只取「单机故障告警噪音大于价值、聚合到服务层」一句并入 A2 [S11]。

**拒绝（5 条）**
1. Rootly 的供应商宕机假设、并发故障合并判断、3–5 条历史匹配 → 本岗事件分析只保留「变更相关性」一项（行数与职责所限）。
2. Ewaschuk「从浏览器端采集作为呼叫源」→ 不采用（噪音大，作者自己也说不宜呼叫）。
3. magnus919 的 STAMP/STPA、Valkey/Redis、AI workload 段落 → 与本岗无关。
4. 腾讯灰度 L4–L5 自动化/智能化放量 → 本岗不做发布平台建设。
5. ITIL「失败回流问题管理」的正式流程 → 本岗只写「同根因再发标复盘机制故障」。

**冲突取舍**
- 告警源：S3（黑白盒互补，即将发生的问题靠白盒）vs S4（尽量只抓症状）→ 取 S4 为主、S3 的悬崖类例外为辅（A2）。
- 复盘时限：S6 未给时限、S9 给 48 小时/90 分钟 → 采用 S9 的可执行参数，S6 的触发条件与评审五问照用。
- 回滚权限：S1/S2 都要求人类批准且 S2 完全只读 → 平台 R3 允许批准后执行，按平台；但吸收「批准≠执行」的状态记录。

## 自拟·待审清单（SKILL.md 中标 [自拟·待审]，共 7 条，≈15%）
1. 输入表「缺失处理」列的处置（缺监控→标不可观测项；缺依赖→标依赖未核；质量门未过→不排发布）——沿用旧版，无外部源。
2. SOP B4 末句「没写观察窗与回滚目标时长就视为回滚未演练」——推定规则自拟（数字口径来自 S10）。
3. SOP B6 决策三选一（放行/等待/拒绝）——沿用旧版输出格式。
4. SOP D1 首句「只执行批准单写明的动作与范围」——平台 R3 约束的复述（S1 只支持「授权指向具体动作」）。
5. 升级条件基础句（数据丢失、入侵、大面积不可用、回滚失败）——沿用旧版，平台约束。
6. 工具与边界 / 审批点 / 通用纪律——平台硬约束，逐字保留，不计入本条。
7. 质量门 2 的「统计看了没事占比」口径——S4 给了 50% 阈值，统计方式（按周、按规则）自拟。
