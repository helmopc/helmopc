# 调研依据：cashflow-receivables-control（重写版）

研究笔记：`notes/skill-research/finance.md` ｜ 快照：`notes/skill-research/snapshots/fin-*.md`（快照存在的 URL 才进表）。
外部源 7 个：市面 skill 2 ｜ 领域方法论 3 ｜ 国内生态 2。附件不计入外部源。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | EveryInc/charlie-cfo-skill（AI CFO 单文件 skill） | https://github.com/EveryInc/charlie-cfo-skill/blob/main/SKILL.md | snapshots/fin-github-charlie-cfo-skill.md | SOP-5 到期前 7 天预提醒；SOP-4 三情景；SOP-6 集中度告警；输出契约·预算与成本报告（AP 折扣决策口径） |
| S2 | 市面 skill | deanpeters/Product-Manager-Skills · finance-metrics-quickref | https://github.com/deanpeters/Product-Manager-Skills/blob/main/skills/finance-metrics-quickref/SKILL.md | snapshots/fin-github-finance-metrics-quickref.md | 输出契约·日报「指标行=公式/本期值/基准/红旗」范式；SOP-6 Runway 口径；升级条件·现金缺口参考阈值 |
| S3 | 方法论 | Stampli《What is a 13-week cash flow forecast, and why 13 weeks?》 | https://www.stampli.com/resources/13-week-cash-flow-forecast | snapshots/fin-dm-stampli-13wcf.md | SOP-4 全部（直接法、每周一列、按时段取数、周复盘 Top10、滚动、单一负责人、紧张模式）；质量门·预测偏差按段统计 |
| S4 | 方法论 | Rex《DSO vs CEI vs ADD: which AR metric tells the truth》 | https://www.rex.inc/resources/ar-metrics/dso-cei-add | snapshots/fin-dm-rex-dso-cei-add.md | SOP-2 三指标公式与读法；输出契约·日报 DSO/CEI/ADD 行；质量门·三指标同报且当期 |
| S5 | 方法论 | Plooto《Dunning Letters: 5-Step Process, Templates, and Automation》 | https://www.plooto.com/blog/dunning-letters-process-templates-automation | snapshots/fin-dm-plooto-dunning-checklist.md | SOP-3 核销后预催收清单 5 项；SOP-5 五阶段阶梯/分群/语气护栏/底线；质量门·清单未过不进催收 |
| S6 | 国内生态 | 金蝶云产品手册·应收款账龄分析表 | https://help.open.kingdee.com/dokuwiki_std/doku.php?id=应收款账龄分析表 | snapshots/fin-cn-kingdee-ar-aging-report.md | SOP-3 先核销再读账龄；SOP-2 账龄双口径（业务日期/到期日）、分组维度、区间可配置；输出契约·账龄表字段 |
| S7 | 国内生态 | 正保会计网校《应收账款计提坏账准备比例标准是什么》（引《企业会计准则第22号》ECL） | https://www.chinaacc.com/kuaijishiwu/krky/zh20260924205414.shtml | snapshots/fin-cn-chinaacc-ecl-aging.md | SOP-7 材料清单含账龄×ECL 参考表；输出契约·材料清单「计提比例仅为参考、政策一贯」字段 |
| S8 | 用户附件（不计外部源） | 《AI原生数字员工组织架构升级与Skill配置调研》§4、§6.4、§8.1 R4、§9.3 | inputs/ 内 zip | — | 使命（无付款权）；三方核对/到账唯一匹配；R4 审批点；单任务成本归因 |

写作法依据：Anthropic skill-creator（description 含触发语境；解释为什么而非堆 MUST；≤500 行；步骤可独立验收）。

## 决策日志

**采纳（直接照搬口径/步骤）**
1. 13 周预测用直接法、每周一列、收款上/付款下/底部期末现金+可用授信（S3）。
2. 每周记录实际 vs 上周预测，复盘限定最大 10 个偏差，每周滚动，一个总负责人+每行输入负责人（S3）。
3. DSO / CEI / ADD 公式与「ADD 先动、CEI 确认、DSO 滞后」读法，三指标必须当期数据（S4）。
4. 催收前 5 项清单（发票送达、PO/金额正确、联系人、无争议/贷项/短付、支付无摩擦）（S5）。
5. 五阶段催收节律：预提醒→1–3 天提醒→7–10 天要承诺日→14–21 天正式通知（截止日+后果+争议通道）→30+ 天最终催告→45–60+ 天转介/冻结（S5）。
6. 语气护栏：只陈述事实、不羞辱、不模糊威胁、关系归业务/流程归财务（S5）。
7. 先核销再读账龄；账龄分「按业务日期」与「按到期日」两套口径（S6）。
8. 到期前 7 天预提醒、逾期 1/7/14/30 天跟进作为最小节律（S1）；三情景（基准/中度下行/严重下行）（S1）；集中度告警 单一客户 >10% 或前五 >25%（S1）。
9. 账龄×计提比例参考表（1 年内 1–5% … 3 年以上 80–100%），无统一法定比例、须披露且一贯（S7）。

**改造（换成本平台可执行的动词/阈值）**
1. S3 的「weeks 1–2 ±5% / 3–6 ±10–15% / 后段 ±15–25%」→ 质量门改为「按周记录偏差、按三段统计并公布趋势」，阈值标「参考值·待核」，不作硬门（源本身称从业者口径）。
2. S5 的「Stage4/5 后果（停服/改账期/转外部催收）」→ 本平台无自动停服权，改为「由创始人事先批准的『底线清单』决定，Skill 只生成建议」（R3/R4）。
3. S5 的分群调参 → 用本平台已有角色映射：高价值客户由许安禾（客户成功）/秦拓（销售）在 Stage3 前介入。
4. 旧版「收入按概率加权」→ 改为 S3 的按时段取数（第 5 周起用 PO/订单转化与 run-rate，不用主观概率）；保留概率字段仅作标注。
5. S2 的 Runway 阈值（12+/6–12/<6 月，SaaS 口径）→ 仅作「现金缺口」升级的参考刻度，不写死；实际阈值由创始人在底线清单里定。
6. S1 的「2%/net20 ≈ 36.5% 年化」AP 折扣规则 → 收进预算与成本报告的「付款时点建议」字段，决定权仍在创始人（R3）。
7. S7 的账龄桶以年为单位 → 本岗日报以 30/60/90+ 天桶做催收，账龄表按月列示并映射到年限阶梯做减值参考。

**拒绝**
1. S1 的 SaaS 基准（LTV:CAC、Rule of 40、部门费用占比）——与本岗「现金/应收/对账/预算」无关，不进 SOP。
2. S5 的「自动发送」——本平台无外发权限，催收一律草案。
3. S2 的「component/argument-hint」frontmatter——平台测试依赖固定 frontmatter，不采纳。

**冲突取舍**
- 预提醒时点：S1 到期前 7 天 vs S5 到期前 3–5 天 → 取 7 天（更保守，给对账差异留纠正时间）。
- 账龄桶：旧版 0/30/60/90+ vs S7 年限阶梯 → 两套并存各司其职（催收用天桶、减值用年限），在日报里显式标注口径。

## 自拟·待审清单
| 位置 | 内容 | 说明 |
|---|---|---|
| 触发 | 事件清单（工作日 08:20、成交、发票、到账、逾期、预算偏差） | 平台节律，沿用旧版 |
| SOP-1 | 合同↔发票↔到账三方核对、到账唯一匹配 | 来自附件 S8 §6.4，无外部专业源 |
| SOP-3 | 核销按「金额+发票号+客户」三键匹配 | 平台数据结构决定 |
| SOP-4 | 收入侧第 1–2 周按到期应收、第 3–5 周按已成交未开票 | S3 只给了 AP 侧输入次序，收入侧为对称类推 |
| SOP-6 | 成本偏差归因（量/价/一次性） | 通用管理会计常识，未抓到专门源 |
| SOP-7 | 报税材料清单条目 | 国内税种清单未抓源 |
| 升级条件 | 流水缺失/账实不符/疑似欺诈/重复扣款 | 沿用旧版+附件 R4 |
