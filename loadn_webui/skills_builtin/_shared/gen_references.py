#!/usr/bin/env python3
"""生成 24 个岗位主 Skill 的 references/（交付模板 + 调研依据）并拷贝共享校验脚本。

每岗产出：
  skills_builtin/<name>/references/deliverable-templates.md
  skills_builtin/<name>/references/research-basis.md
  skills_builtin/<name>/scripts/check_handoff.py   （_shared 同源拷贝）
内容来源：artifacts/opc-skill-matrix.md（矩阵）+ artifacts/opc-multi-agent-research.md（调研）。
用法：python3 skills_builtin/_shared/gen_references.py
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # skills_builtin/
SHARED = ROOT / "_shared"
MATRIX = "artifacts/opc-skill-matrix.md"
RESEARCH = "artifacts/opc-multi-agent-research.md"
ATT_ORG = "《AI原生数字员工组织架构升级与Skill配置调研》（用户附件，2026-12-15）"
ATT_VIBE = "《Vibecoding必备Skill类型与推荐深度调研》（用户附件，2026-12-15）"
CREATOR = "Anthropic skill-creator SKILL.md（github.com/anthropics/skills）"
MAST = "MAST 论文 arXiv 2503.13657（失败三分类：规格 41.8% / 协作失配 36.9% / 验证 21.3%）"
TEAMS = "Claude Code Agent Teams 官方文档（code.claude.com/docs/en/agent-teams）"

# name → (矩阵行依据, [(来源, 落点)], {交付物: [字段行]})
R: dict[str, dict] = {}

R["executive-operating-review"] = dict(
    row="矩阵 §1 总经办·顾长风",
    basis=[(ATT_ORG + " §4 总经办行", "使命/触发/输入/SOP 五步/三份交付/边界「不自行批准高风险」"),
           (ATT_ORG + " §6.2", "「上游数据未就绪不冒充当日数据」→ 输入缺失处理与「不可决策项」"),
           ("调研报告 §3 CrewAI 层级代价（管理者每任务两次调用）", "本岗只综合不重做部门分析"),
           (MAST, "三分法 F/I/U 对应「规格类失败」对策：判断只建立在有证据的事实上")],
    templates={"经营决策简报": ["数据时点表：指标 / 时点 / 口径版本 / 来源",
                          "关键指标：目标 / 实际 / 趋势 / F-I-U 标注",
                          "判断（≤3 条，每条引用证据编号）",
                          "决策草案（≤3 项）：决策 / 依据 / 责任人 / 复查时间 / 若不做后果",
                          "数据问题（缺/冲突 → 责任岗位）",
                          "不可决策项（需创始人决定的事）"],
             "决策日志": ["日期 / 决策 / 依据（证据编号）/ 决策人 / 复查日期 / 状态"],
             "行动项清单": ["责任人（岗位名）/ 行动 / 截止 / 状态 / 来源决策"]})

R["work-intake-orchestration"] = dict(
    row="矩阵 §1 总经办·陆知远（新增）",
    basis=[(ATT_ORG + " §4 陆知远行 + §6.3 任务单与状态机", "任务单字段、幂等键、唯一负责人、交接记录"),
           (ATT_ORG + " §10 路由器与编排器反模式", "「多员工自由抢任务、无限互相转交」→ 循环/重复检测"),
           ("调研报告 §2.1 supervisor 失败模式「过度委派」", "子任务粒度下限与迭代上限"),
           (TEAMS, "lead 负责协调/分配/综合——本岗即调度控制面的角色化")],
    templates={"调度队列": ["任务 id / 负责人 / 优先级 / SLA / 状态 / 依赖 / 幂等键"],
             "阻塞清单": ["任务 id / 阻塞类型（等输入/等审批/等依赖/循环）/ 责任解法 / 已催办次数"],
             "交接记录（append-only）": ["时间 / 任务 id / 从 / 到 / 契约摘要 / 验收人"],
             "例会行动项": ["责任人 / 行动 / 截止 / 状态"]})

R["product-discovery-prioritization"] = dict(
    row="矩阵 §1 产品部·林知夏",
    basis=[(ATT_ORG + " §4 林知夏行", "四维评估、机会卡、验收标准、不做清单"),
           (ATT_VIBE + " §4.2 轻量验收契约（用户价值/范围/非目标/边界/可测试验收）", "需求单必含验收标准与非目标"),
           (ATT_VIBE + " §4.2 Spec Kit/OpenSpec 二选一", "本岗只保留「每次变更都有的轻量契约」，完整设计按需"),
           (MAST, "验收标准可测试 = 「验证类失败」的前置对策")],
    templates={"机会卡": ["问题 / 用户场景 / 证据（样本数+来源）/ 四维评估（价值·证据·成本·风险，F-I-U）/ 假设"],
             "优先级需求单": ["需求 / 验收标准（Given-When-When）/ 非目标 / 依赖 / 风险 / 优先级与依据"],
             "不做清单": ["需求 / 不做理由 / 复议条件"]})

R["product-evidence-analysis"] = dict(
    row="矩阵 §1 产品部·郑明衡",
    basis=[(ATT_ORG + " §4 郑明衡行", "口径检查、复现、相关 vs 因果、可证伪假设、最小实验"),
           (ATT_VIBE + " §6.1 测试层各答不同问题", "证据分层：有分流才算因果"),
           (CREATOR + " 评测法（with vs baseline 同轮）", "实验设计同轮对照与停止条件")],
    templates={"产品证据备忘录": ["问题 / 数据与口径（字典条目+时点）/ 方法（脚本路径）/ 结果 / 结论（F-I-U）/ 局限"],
             "漏斗分析": ["步骤 / 转化 / 分群差异 / 异常点"],
             "实验设计或复盘": ["假设 / 分流单位 / 主指标 / 护栏指标 / 样本量 / 停止条件 / 结果（是否达到停止条件）"]})

R["backend-change-delivery"] = dict(
    row="矩阵 §1 研发部·陈默",
    basis=[(ATT_ORG + " §4 陈默行", "隔离分支、测试证据、迁移/回滚/影响说明、PR"),
           (ATT_VIBE + " §4.1 Superpowers 三环节（澄清/完成前验证/系统化调试）", "绑定 systematic-debugging / verification-before-completion"),
           (ATT_VIBE + " §10.1 可逆性优先（expand/contract）", "迁移 SOP 第 6 步"),
           (ATT_VIBE + " §4.3 完成定义模板", "通用纪律的完成定义")],
    templates={"PR 描述": ["验收对照（逐条 实现/未实现）/ 非目标 / 变更说明 / 测试证据（命令+输出）/ 影响与回滚"],
             "接口变更说明": ["端点 / 字段 / 兼容性 / 消费者 / 迁移路径"],
             "回滚方案": ["前置 / 步骤 / 预期 / 失败分支 / 前滚选项"]})

R["frontend-experience-delivery"] = dict(
    row="矩阵 §1 研发部·江晓",
    basis=[(ATT_ORG + " §4 江晓行", "三态、可访问性、E2E、预览"),
           (ATT_VIBE + " §5 三层配合（方向/系统/浏览器证据）+ §5.3 验收包", "真实浏览器证据与三态齐"),
           (ATT_VIBE + " §6.3 浏览器探索必须转化为版本化资产", "探索固化为 Playwright/项目 E2E")],
    templates={"PR 描述": ["变更说明 / 影响页面与组件 / 截图与 trace 路径 / 测试记录"],
             "静态预览": ["预览路径或链接 / 构建命令 / 注意事项"],
             "测试记录": ["用例 / 视口 / 结果 / 控制台 / 网络"]})

R["quality-risk-verification"] = dict(
    row="矩阵 §1 研发部·周砚",
    basis=[(ATT_ORG + " §4 周砚行 + §9.1 五层评测", "结果+轨迹双验收、通过/受限/阻塞"),
           ("调研报告 §2.2 评估者-优化器（独立评审）", "本岗与实现者上下文隔离即独立性来源"),
           (MAST, "分层验证：能跑 / 行为对 / 意图对齐"),
           (ATT_VIBE + " §6.1–6.2（flaky 治理、不删测试）", "轨迹核查：删用例/放宽断言即作弊"),
           (ATT_VIBE + " §6.2 系统化调试", "绑定 systematic-debugging / test-rigor / mutation-testing")],
    templates={"质量门报告": ["验收对照表（通过/失败/未测+原因）/ 测试执行记录 / 轨迹核查 / 结论（通过/受限/阻塞）"],
             "缺陷单": ["位置 / 复现步骤 / 期望 vs 实际 / 影响 / 证据 / 状态（已确认/疑似）"],
             "发布风险清单": ["风险 / 影响 / 缓解 / 回滚"]})

R["applied-ai-evaluation"] = dict(
    row="矩阵 §1 研发部·苏擎",
    basis=[(ATT_ORG + " §4 苏擎行", "泄漏检查、基线 vs 候选、四维评估、失败切片"),
           (CREATOR + "（with-skill vs baseline 同轮并发、记录时长）", "同轮对照纪律"),
           ("调研报告 §3 共性交接哲学", "版本对照卡 = 可校验产物")],
    templates={"模型评测报告": ["设置（集/判据/环境/种子）/ 对照表（基线 vs 候选，含方差）/ 切片结果 / 失败分析 / 建议"],
             "失败案例集": ["样本 / 期望 / 实际 / 归因"],
             "版本对照卡": ["版本 / 指标 / 成本 / 延迟 / 结论"]})

R["reliability-release-control"] = dict(
    row="矩阵 §1 研发部·贺聿岩",
    basis=[(ATT_ORG + " §4 贺聿岩行 + §8.1 R3 生产变更审批", "只读默认、变更单范围、回滚预案"),
           (ATT_VIBE + " §10.1 发布与可逆性 + §8.2 Diátaxis Runbook", "变更/回滚写成可执行 runbook"),
           (ATT_VIBE + " §10.2 运行反馈入规格", "复盘改进项带责任人")],
    templates={"可靠性巡检": ["检查项 / 结果 / 异常 / 建议动作"],
             "发布检查单": ["前置条件逐项 / 回滚步骤 / 观察指标 / 决策（放行/等待/拒绝）"],
             "事件复盘": ["时间线 / 影响 / 根因 / 改进项（责任人+截止）"]})

R["visual-asset-system"] = dict(
    row="矩阵 §1 设计部·沈千绘",
    basis=[(ATT_ORG + " §4 沈千绘行", "品牌组件检索、候选对比、授权检查、导出与版本"),
           (ATT_VIBE + " §5.1 设计方向≠设计系统（项目 tokens 优先）", "不新造风格，复用令牌"),
           (ATT_ORG + " §8.1 R3 新品牌方向/对外发布/素材授权", "审批点")],
    templates={"设计说明": ["意图 / tokens 引用 / 对比度校验 / 尺寸与安全区 / 还原注意 / 授权证据"],
             "导出包清单": ["文件 / 渠道 / 尺寸 / 命名版本"]})

R["brand-copy-editorial"] = dict(
    row="矩阵 §1 设计部·白青玄",
    basis=[(ATT_ORG + " §4 白青玄行 + §8.4 生成内容标识办法（2025-09-01 施行）", "事实核对表、高风险主张标红、AI 标识检查"),
           (ATT_VIBE + " §3.2 最低验收证据", "每条主张有来源 = 可审查性")],
    templates={"文案稿": ["标题候选 ×3（保守/中性/有力）/ 正文 / 渠道"],
             "事实核对表": ["主张 / 来源 / 判定（可说/不可说/需限定）"],
             "修改记录": ["轮次 / 改动 / 原因"]})

R["ux-redesign-prototype"] = dict(
    row="矩阵 §1 设计部·李白",
    basis=[(ATT_ORG + " §4 李白行", "复现与基线、目标路径、静态演示、验证计划"),
           (ATT_VIBE + " §5.3 前端完成标准从「页面出现」到「任务可完成」", "三态/键盘/控制台检查"),
           (ATT_VIBE + " §6.3 探索转版本化资产", "可用性测试脚本可被他人执行")],
    templates={"交互说明": ["路径 / 状态（空错载）/ 变体差异与意图 / 技术约束标注"],
             "前后对照": ["截图路径 / 基线数字（步数/点击/等待）/ 改善点"],
             "可用性测试脚本": ["任务 / 预期 / 判据 / 执行人"]})

R["contract-risk-review"] = dict(
    row="矩阵 §1 法务与合规部·方维正",
    basis=[(ATT_ORG + " §4 方维正行 + §8.1 R3 合同签署审批", "条款清单、风险分级、备选措辞、不代替签署"),
           (ATT_ORG + " §1.1 高质量 Skill 定义「危险动作会停下」", "超出知识范围即停")],
    templates={"合同风险清单": ["条款位置 / 风险描述 / 等级（高中低）/ 可能后果 / 依据（标来源）"],
             "修订建议": ["原文 → 建议 / 优先级（必改/可让/可接受）"],
             "待决问题表": ["问题 / 需谁决定 / 截止"]})

R["ip-data-ai-compliance"] = dict(
    row="矩阵 §1 法务与合规部·顾聆",
    basis=[(ATT_ORG + " §4 顾聆行（与霍谨言分工）+ §8.4（PIPL、生成内容标识办法）", "IP 期限、权利来源、数据合规、AI 标识"),
           (ATT_ORG + " §8.3 记忆与知识治理", "个人信息脱敏与用途登记")],
    templates={"IP 期限表": ["资产 / 登记号 / 权利人 / 到期日 / 续展窗口"],
             "权利来源记录": ["素材 / 许可证 / 证据路径 / 适用范围"],
             "数据/AI 合规检查单": ["检查项 / 结论 / 依据（法规+生效日期）/ 风险等级"],
             "整改建议": ["责任人 / 动作 / 截止"]})

R["digital-workforce-governance"] = dict(
    row="矩阵 §1 组织与知识运营部·温悦",
    basis=[(ATT_ORG + " §4 温悦行 + §2.3 运行分层（核心节奏/按需/临时工）", "有效任务、频率与成本、启停建议"),
           (ATT_ORG + " §9.3 组织级 KPI（无效唤醒、审批负载）", "健康卡字段"),
           (ATT_ORG + " §10 临时工池与路由器反模式", "职责空白/重叠检测")],
    templates={"角色健康卡": ["角色 / 任务数 / 无效唤醒 / 成本 / 下游引用 / 状态 / 建议"],
             "职责矩阵（RACI）": ["职责 / 负责人 / 审批 / 咨询 / 知会"],
             "编制/频率调整建议": ["建议 / 证据 / 影响 / 需审批项"]})

R["skill-evaluation-enablement"] = dict(
    row="矩阵 §1 组织与知识运营部·齐乐天",
    basis=[(ATT_ORG + " §4 齐乐天行 + §9.2 六类岗位测试 + §7.4 Skill 生命周期", "六类测试、版本对照、晋升顺序"),
           (CREATOR + "（evals.json、with/baseline 同轮、description 触发优化）", "评测包结构与对照法")],
    templates={"Skill 评测包": ["evals.json（提示+断言）/ 基线结果 / 候选结果 / 时长 / 结论"],
             "版本对照报告": ["版本差异 / 评测结果 / 退化项 / 回滚步骤"],
             "培训与变更卡": ["变更 / 影响岗位 / 操作卡更新 / 失败案例链接"]})

R["growth-experiment-operations"] = dict(
    row="矩阵 §1 增长与客户部·高远",
    basis=[(ATT_ORG + " §4 高远行", "实验卡五要素、停止条件、不操纵指标"),
           ("调研报告 §2.1「可预测任务用固定 SOP」（Anthropic Building Effective Agents）", "日报/巡检类用固定流程，实验才开放规划"),
           (ATT_ORG + " §8.1 R3 预算/投放/触达审批", "审批点")],
    templates={"增长实验卡": ["假设（可证伪）/ 受众 / 预算 / 主指标与护栏 / 样本与周期 / 停止条件 / 风险"],
             "渠道日报": ["渠道 / 曝光→点击→线索→激活 / 口径与时点 / 异常"],
             "实验复盘": ["假设 / 结果 / 结论（成立/不成立/不确定）/ 下一步"]})

R["content-lifecycle-operations"] = dict(
    row="矩阵 §1 增长与客户部·罗小满",
    basis=[(ATT_ORG + " §4 罗小满行 + §7.3 内容增长与合规闭环", "三关检查、发布预览、批准后排期"),
           (ATT_ORG + " §8.4 生成内容标识", "发布质量门含标识检查"),
           (ATT_VIBE + " §3.2「装了 ≠ 完成」", "发布包三关证据才算可排期")],
    templates={"内容日历": ["日期 / 内容 / 渠道 / 负责人 / 状态"],
             "发布包": ["版本 / 渠道 / 时间 / 三关证据（事实/授权/标识）/ 审批状态"],
             "内容复盘": ["表现 / 可复用素材 / 不做选题"]})

R["pipeline-to-close"] = dict(
    row="矩阵 §1 增长与客户部·秦拓（新增）",
    basis=[(ATT_ORG + " §4 秦拓行 + §7.1 阶段出口 + §8.1 报价审批矩阵", "资格评分、下一步、报价审批、交接包"),
           (ATT_ORG + " §6.4 幂等（业务键而非文案哈希）", "同一客户同日触达只一次"),
           (MAST, "交接包字段化 = 协作失配对策")],
    templates={"商机行动清单": ["商机 / 阶段 / 资格分与依据 / 下一步 / 责任人 / 截止"],
             "跟进/报价草案": ["草案状态 / 模板 / 报价项 / 审批链（财务→可交付→创始人）"],
             "成交交接包": ["合同 / 收款计划 / 承诺清单 / 关键联系人 / 交付任务 / 入职任务"],
             "销售预测": ["阶段 / 金额 / 概率 / 预计关闭"]})

R["customer-success-renewal"] = dict(
    row="矩阵 §1 增长与客户部·许安禾（新增）",
    basis=[(ATT_ORG + " §4 许安禾行 + §8.3 客户记忆隔离", "可解释健康度、跨客户隔离、分流"),
           (ATT_ORG + " §7.1 采用与续约阶段", "价值指标与续约窗口"),
           (ATT_ORG + " §8.4 PIPL 自动化决策透明度", "健康度评分需可解释与退出机制")],
    templates={"客户成功计划": ["承诺 / 价值指标 / 里程碑 / 负责人"],
             "健康度与风险清单": ["客户 / 分数 / 因子+权重+时点 / 解释 / 干预（动作/责任人/截止）"],
             "续约行动包": ["到期日 / 条件草案（待审批）/ 价值复盘 / 升级路径"],
             "价值复盘": ["承诺 vs 实现 / 采用数据 / 客户反馈"]})

R["business-metrics-insight"] = dict(
    row="矩阵 §1 数据部·唐守拙",
    basis=[(ATT_ORG + " §4 唐守拙行 + §6.2 上游未就绪不冒充当日数据", "新鲜度检查、伪日报禁令、三分法"),
           (ATT_VIBE + " §3.2 可复现证据", "脚本/查询留档")],
    templates={"经营指标快报": ["数据时点表 / 核心指标（本期/上期/目标）/ 异常 / 行动建议（责任人/截止）"],
             "异常分析卡": ["现象 / 贡献因素（量/价/结构/时点）/ 置信 / 排查建议"],
             "指标口径变更建议": ["指标 / 旧口径 / 新口径 / 影响 / 需谁确认"]})

R["data-pipeline-quality"] = dict(
    row="矩阵 §1 数据部·聂风隽",
    basis=[(ATT_ORG + " §4 聂风隽行 + §6.4 回填幂等", "四性验证、影响范围、沙箱修复、血缘"),
           (ATT_VIBE + " §6.2 系统化调试（症状→复现→假设→实验→根因→修复→回归）", "绑定 systematic-debugging"),
           (ATT_ORG + " §8.1 R3 生产修复/回填审批", "审批点")],
    templates={"数据质量报告": ["检查项（完整/唯一/及时/Schema）/ 结果 / 影响范围 / 状态"],
             "修复 PR": ["根因 / 修复 / 测试（由红变绿）/ 回滚"],
             "影响清单": ["下游表/报表/岗位 / 起止时间 / 恢复验证"],
             "血缘记录": ["源 → 转换 → 目标 / 负责人 / 更新时间"]})

R["cashflow-receivables-control"] = dict(
    row="矩阵 §1 财务与经营支持部·袁守一（新增）",
    basis=[(ATT_ORG + " §4 袁守一行 + §8.1 R4 禁止自治", "三方核对、账龄、滚动预测、无付款权限"),
           (ATT_ORG + " §9.3 成本核算（模型+工具+基础设施+创始人时间）", "单任务成本归因"),
           (ATT_ORG + " §6.4 到账唯一匹配", "差异不擅自销账")],
    templates={"现金与应收日报": ["余额 / 应收账龄（0/30/60/90+）/ 本周到期 / 差异"],
             "对账差异单": ["合同/发票/到账 / 差异 / 疑因 / 处理建议"],
             "催收草案": ["客户 / 金额 / 逾期天数 / 草稿 / 业务沟通人"],
             "预算与成本报告": ["预算 vs 实际 / 归因 / AI 与工具成本 / 偏差处置"]})

R["agent-security-governance"] = dict(
    row="矩阵 §1 安全与 AI 治理部·霍谨言（新增）",
    basis=[(ATT_ORG + " §4 霍谨言行 + §5.2 第三方 Skill 准入七步 + §7.5 安全事件", "准入清单、异常检测、冻结与升级"),
           (ATT_VIBE + " §12 供应链（纯 Markdown 也会诱导越权；扫描零告警≠安全）", "指令审查步骤"),
           (ATT_ORG + " §8.2 最小权限（权限在控制面不在员工）", "不持管理员、只发起请求")],
    templates={"权限差异报告": ["员工 / 应有权限 / 实际调用 / 差异 / 处置"],
             "Skill 准入单": ["来源与版本（哈希）/ 指令审查 / 脚本依赖 / 工具权限 / 数据流 / 沙箱验证 / 复核日期 / 负责人"],
             "安全告警单": ["现象 / 证据 / 影响 / 处置 / 状态"],
             "事件复盘": ["时间线 / 根因 / 改进项 / 责任人"]})


def tpl_md(name: str, d: dict) -> str:
    out = [f"# 交付物模板：{name}", "",
           "每个交付物按下列字段写；字段缺省写「无」并说明原因（不编造）。", ""]
    for k, fields in d.items():
        out += [f"## {k}", ""] + [f"- {f}" for f in fields] + [""]
    return "\n".join(out)


def basis_md(row: str, items: list) -> str:
    out = [f"# 调研依据：{row}", "",
           f"矩阵：`{MATRIX}` ｜ 调研报告：`{RESEARCH}`（含来源清单）。", "",
           "| 来源 | 落到本 Skill 的哪里 |", "|---|---|"]
    out += [f"| {s} | {a} |" for s, a in items]
    out += ["", "写作法依据：Anthropic skill-creator（description=触发机制略 pushy；正文解释为什么而非堆 MUST；<500 行；评测 with vs baseline 同轮）。",
            "边界依据：R0–R4 风险分级与审批矩阵（附件一 §8.1）；工具白名单由平台 org.py 硬执行，不靠提示词（Vibecoding 六层职责）。"]
    return "\n".join(out) + "\n"


def main() -> int:
    n = 0
    for name, spec in R.items():
        d = ROOT / name
        if not (d / "SKILL.md").exists():
            print("缺 SKILL.md:", name)
            continue
        (d / "references").mkdir(exist_ok=True)
        (d / "scripts").mkdir(exist_ok=True)
        (d / "references" / "deliverable-templates.md").write_text(tpl_md(name, spec["templates"]), encoding="utf-8")
        (d / "references" / "research-basis.md").write_text(basis_md(spec["row"], spec["basis"]), encoding="utf-8")
        shutil.copy2(SHARED / "check_handoff.py", d / "scripts" / "check_handoff.py")
        n += 1
    print(f"generated references+scripts for {n} skills")
    return 0 if n == len(R) else 1


if __name__ == "__main__":
    raise SystemExit(main())
