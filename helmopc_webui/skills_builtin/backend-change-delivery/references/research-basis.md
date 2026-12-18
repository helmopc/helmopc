# 调研依据：backend-change-delivery（研发部·陈默）

> 组：engineering-a ｜ 研究笔记：`notes/skill-research/engineering-a.md` ｜ 快照目录：`notes/skill-research/snapshots/`（只有快照文件存在的 URL 才进表）。旧版依据（用户附件、skill-creator 写作法、R0–R4 审批矩阵）仍有效，列在表末「沿用」区。

## 来源对照表

| S# | 类别 | 名称 | URL | 快照文件 | 落到 SKILL.md 哪里 |
|---|---|---|---|---|---|
| S1 | 市面 skill | obra/superpowers `test-driven-development`（SKILL.md，main） | https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md | eng-skill-superpowers-tdd.md | SOP 3（先写最小失败用例并看到以预期原因失败 → 最少实现 → 绿后重构）、SOP 7（跑项目全量测试命令；非本次引入的失败按名列出）、质量门 2/3、输出契约·测试证据 |
| S2 | 市面 skill | obra/superpowers `verification-before-completion`（SKILL.md，main） | https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md | eng-skill-superpowers-verification-before-completion.md | 使命、SOP 1（需求满足只认逐条清单）、SOP 3（回归用例：撤回修复必须失败）、SOP 9（本轮命令+输出+退出码才叫证据）、质量门 1 |
| S3 | 市面 skill | postgres-ai `postgres-migrations`（SKILL.md，main；Apache-2.0） | https://github.com/postgres-ai/postgresai/blob/main/skills/postgres-migrations/SKILL.md | eng-skill-postgres-migrations.md | SOP 5（锁超时+重试 / CONCURRENTLY / NOT VALID+VALIDATE / 分批回填 / 加列后 ANALYZE / 删列跨 3 发布禁 CASCADE）、SOP 6（生产规模副本验证）、输入表新增行、质量门 5、升级条件 |
| S4 | 领域方法论 | Martin Fowler bliki「ParallelChange」（Danilo Sato，2014-05-13） | https://martinfowler.com/bliki/ParallelChange.html | eng-dm-fowler-parallel-change.md | SOP 4（expand → migrate → contract，任一阶段可发布）、SOP 8（接口回滚说明所处阶段）、输出契约·接口变更说明、质量门 6 |
| S5 | 领域方法论/规范 | Conventional Commits 1.0.0 | https://www.conventionalcommits.org/en/v1.0.0/ | eng-dm-conventional-commits.md | SOP 4（`BREAKING CHANGE:` footer 或 `!`）、输出契约·PR 与接口变更说明（PATCH/MINOR/MAJOR 口径）、质量门 6 |
| S6 | 国内生态 | 美团点评开源 `Meituan-Dianping/MyFlash` README（DML 回滚工具；master） | https://github.com/Meituan-Dianping/MyFlash/blob/master/README.md | eng-cn-meituan-myflash-readme.md | SOP 8（DML 可用 binlog 反解；DDL 不可逆 → 前滚）、输出契约·回滚方案、质量门 7 |
| S7 | 国内生态（社区级，转述美团技术团队公开实践） | 霍格沃兹测试人子期「美团31万行AI重构复盘里，最值得测试团队抄的不是工具」（CSDN，2026-10-10） | https://blog.csdn.net/hogwarts_ziqi/article/details/167393420 | eng-cn-meituan-ai-refactor-qa.md | SOP 1（需求之外的文件）、SOP 2（影响五项：业务对象/调用链/数据结构/外部副作用/可观测字段）、输出契约·PR 描述、质量门 8 |
| 沿用 | 用户附件 | 《AI原生数字员工组织架构升级与Skill配置调研》§4 陈默行 | — | — | 隔离分支、测试证据、迁移/回滚/影响说明、PR（旧版 research-basis） |
| 沿用 | 用户附件 | 《Vibecoding必备Skill类型与推荐深度调研》§4.1/§4.3/§10.1 | — | — | 绑定 systematic-debugging；完成定义模板；可逆性优先（旧版 research-basis） |

渠道记录：S1–S3 由共享索引 grep 定位后经 api.github.com contents（raw）抓取；S4/S5 由 `r fetch` 抓取；S6 由 S2 搜索（zhipu「美团技术团队 数据库 在线迁移 回滚 实践」）定位；S7 由 S4 搜索（zhipu「美团技术团队 测试 用例 优先级 风险 回归 发布 质量 门禁」）定位。详见研究笔记 §2。

## 决策日志

**采纳（10 条，直接按源落地）**
1. TDD 红绿重构：先写最小失败用例并看到它以预期原因失败，再写最少实现；缺陷修复先写复现用例 [S1]。
2. GREEN 后跑项目全量测试命令而不只是自己的文件；全量里的任何失败（含非本次引入）按名写进报告 [S1]。
3. 回归用例红绿验证：通过 → 撤回修复 → 必须失败 → 恢复 → 通过 [S2]。
4. 证据门：没有本轮命令+输出+退出码不得声称通过；「测试通过」≠「需求满足」，后者只认逐条清单 [S2]。
5. expand / migrate / contract 三阶段，任一阶段可发布，contract 前确认无调用方 [S4]。
6. 破坏性变更显式标记（`BREAKING CHANGE:` 或 `!`），fix→PATCH、feat→MINOR、破坏→MAJOR [S5]。
7. 零停机 DDL 规则：lock_timeout+客户端重试、CONCURRENTLY 事务外、NOT VALID+VALIDATE、分批回填、加列后 ANALYZE、删列跨 3 发布、禁 CASCADE [S3]。
8. 迁移在接近生产规模的隔离副本上验证（锁队列、回填时长、执行计划）[S3]。
9. 数据回滚按 DML（binlog 反解）/ DDL（不可逆 → 前滚）分线 [S6]。
10. PR 影响说明固定五项：业务对象 / 调用链 / 数据结构 / 外部副作用 / 可观测字段 [S7]。

**改造（5 条）**
1. postgres-migrations 的 PostgreSQL 专属规则 → 泛化为「线上库 DDL 四项必填」（锁超时+重试 / 非阻塞或分批 / 副本验证 / 跨发布删除），PG 写法只作示例——陈默不限技术栈。
2. Conventional Commits → 仓库惯例优先（平台宪法 §2.6 也要求遵守项目惯例），只把「破坏性变更必须机器可读地标记」作为底线；不引入全部 type 集。
3. MyFlash 是 MySQL 5.6/5.7 专有工具 → 不要求使用，只取「DML 可反解、DDL 需前滚」的原则写进回滚方案。
4. superpowers「先写了代码就删掉重来」的铁律 → 改为「已先写实现时，必须补出用例会失败的证据（撤回实现 → 用例失败）」——平台任务多为改既有代码，强制删码不现实，但保留「没见过失败就不算测过」的精神 [S1][S2]。
5. 美团文「每个 AI 补丁记录五项」→ 作为所有 PR 的影响说明固定字段，供周砚据此选测 [S7]。

**拒绝（4 条）**
1. superpowers「测试只能用真实代码、非必要不 mock」→ 保留为偏好，不设硬门（平台后端任务常依赖外部服务）。
2. Conventional Commits 全部 type（build/chore/ci/docs/style/refactor/perf/test）→ 不写进 SOP，避免与仓库惯例冲突。
3. 美团文「三类变更 → 测试层次」→ 属验证岗（周砚）口径，本岗只取影响五项。
4. postgres-migrations 的 PG 17–19 版本特性（PG18+ 原生 NOT VALID、DETACH PARTITION CONCURRENTLY）→ 不进正文。

**冲突取舍**
- 测试范围：superpowers 要实现者跑全量 [S1]；ISTQB/美团文说全量回归只在影响判定不了或极高风险时用（见周砚 research-basis S3/S7）。取舍：实现者在自己分支跑全量（成本低、堵「只跑自己文件」盲区），验证者按影响分析选测——两岗两个口径，各有其源。
- 迁移模式：Fowler 三阶段是接口层的通用模式 [S4]，postgres-migrations「删列跨 3 个发布」是它在 schema 层的具体化 [S3]——两者不冲突，SOP 4 管接口、SOP 5 管 schema。

## 自拟·待审清单（无外部源，待审）
1. PR 描述的字段清单整体（验收对照 / 非目标 / 变更说明 / 影响五项 / 测试证据 / 回滚方案）——各字段有源（S2/S7/S1/S6），但「PR 描述应包含 WHAT+WHY + 自审」的权威页（Google eng-practices「CL descriptions」）本机抓取被 SSRF 策略拦截，清单整体标待审。
2. 回滚方案每步带「预期结果」列。
3. 「diff 无调试残留、无密钥」（「无需求之外的文件」有 S7）。
4. 「lint/type 零新增问题」——「新增」相对基线的口径。
5. 输入表新增行「可用的生产规模数据副本 · 来源贺聿岩」——来源岗位是平台分工自拟，验证要求本身有 S3。
6. SOP 5 把 PG 规则泛化为「四项必填」的归纳方式。
