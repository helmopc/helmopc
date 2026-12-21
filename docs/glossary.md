# 术语表

> 读者：所有读者 ｜ 同一概念全文只用一种叫法；缩写首次出现给全称。按拼音/字母序。

| 术语 | 含义 | 别名 / 不要这样叫 |
|---|---|---|
| **任务** | 平台里的一个工作单元 = 一个会话（有标题、工作区、消息流）。侧栏「任务列表」按最近动作倒序。 | 会话（API 字段 `session`）、session |
| **回合（turn）** | 任务里你发一条消息 → agent 跑一轮 → 回复，这一轮就是一个回合（有状态 queued / running / done / error / stopped / interrupted）。 | 轮次、run |
| **引擎（engine）** | 真正执行回合的执行体：`helmopc`（自带，OpenAI / Anthropic 兼容端点）、`claude`（Claude Code CLI）、`opencode`。`--version` 里的 `engine: helmopc` 指它。 | 内核（旧叫法） |
| **平台 / webui** | `helmopc-web` 起的 Web 服务：任务管理、SSE 事件流、定时、产物、数字员工、审批、审计。 | 后端、server |
| **桌面版** | `desktop/` 构建的 Tauri 发行版，执行域跑在 macOS / Windows 内的 Linux 虚拟机里（预览版）。 | 桌面应用 |
| **模型端点** | 引擎连的 LLM API：`base_url` + 模型名 + 密钥；形态分 OpenAI 兼容与 Anthropic 形态（`provider`）。 | 网关、API |
| **档位别名** | Claude Code 的 `sonnet` / `opus` / `haiku` / `fable`，HelmOPC 认同一套（单一真源 `helmopc/model_tiers.py`），可在会话属性 / 模型胶囊里直接填。 | tier |
| **规划轮（plan round）** | 复杂任务默认先进的一轮：只读出计划（目标 / 步骤 / 文件 / 风险 / 问题项），你在**计划卡**上批准 / 修订 / 放弃后才执行；卡末固定一问「还有没有其他需要交代的事」。 | plan mode、规划模式 |
| **裁决 / 待确认** | agent 回复末尾需要你拍板的问题：以【等待用户裁决】开头的条目，或没写标记但以提问收尾的条目（v0.9.16 起兜底识别）。它们自动进「待确认」账本（首页 widget / `#/confirmations`）。 | 等待用户裁决、todo |
| **活动心跳** | 回合运行中每 20 秒触碰任务的 `updated_at`，让任务列表真正按「最近动作」排序（v0.9.15）。 | 置顶 |
| **定时唤醒（wake）** | 定时任务到点向某个任务自动投递一条消息（文本以【定时唤醒 开头），算平台投递、不算你的裁决；该回合默认会触碰列表，可开「不置顶」。 | 调度、schedule |
| **等待裁决门（await gate）** | 回复以【等待用户裁决】收尾时，平台自动暂停该任务全部唤醒，直到你回话（防止 15 分钟后又被唤醒拽回循环）。 | — |
| **自动续跑** | 回合结束后由轻量模型读回复判断「是否还需要 agent 自行继续」，判继续才接力（上限 25 次；你发任何消息即接管）。 | autocont |
| **产物（artifact）** | 回合里写出的文件（报告 / 导出 / 代码），任务「产物」区可预览、导出（md / html / docx）、置顶、分享。 | 文件、交付物 |
| **分享（share）** | 产物或对话的只读公开页（`/share/<id>`，旧域 301 到 helmopc.com）；mermaid 由服务端预渲染。 | 链接 |
| **数字员工** | 组织架构页里的实名岗位（周砚 / 林知夏 / 江晓 …），各有职责与岗位主 Skill，可按名派单（子代理）。 | 员工、worker |
| **Skill** | 一份 `SKILL.md` 驱动的能力包（研究 / 导出 / 解析 / 浏览器…）；放在 `<数据根>/skills/<name>/`，会话属性面板挂载。 | 技能 |
| **出口代理 / 出口白名单（egress）** | 引擎访问外网的统一出口：`security.egress_mode: enforce` 下非白名单域名弹审批或拦截。 | 代理 |
| **保险库（vault）** | AES-GCM 加密的凭证存储（邮件 / 短信 / 支付 / 云密钥），写入走审批；agent 运行时现取不落盘。 | vault |
| **审批（approval）** | 不可逆动作（邮件 / 短信 / 支付 / 写凭证）前的确认卡 + 一次性确认码（10 分钟）。 | 确认码 |
| **审计账本（audit）** | 哈希链 + 每日外置锚点的操作账本（策略变更 / 拦截 / 裁决），管理面「安全」页可校验。 | — |
| **属主隔离（owner_id）** | 多用户体系里会话 / 项目 / 产物 / 定时 / Webhook / 记忆 / 待确认都按属主过滤，越权一律 404；admin 与 server-token 全见。 | 多租户（**不是**——无细粒度权限 / 配额） |
| **宽限期（grace）** | 机生 token 之后 14 天内、且尚未建账号时，匿名可访问；建首个管理员账号即结束。 | 免 token |
| **数据根** | 平台 `~/.helmopc-data`（config.yaml / var/helmopc.db / workspace / vault / logs），引擎 `~/.helmopc`（sessions / memory）；老安装 `~/.loadn-data` / `~/.loadn` 自动补软链。 | 安装目录 |
| **release / current** | 生产部署的版本目录 `/opt/helmopc/releases/<tag>` 与 `current` 软链；升级 = 切软链，回滚 = 切回去。 | — |
| **schema_rev** | 平台 DB 的结构版本号（`/api/health` 可见），升级时自动迁移。 | 迁移版本 |
| **SSE** | Server-Sent Events，任务事件流（`/api/sessions/{sid}/events`），支持 Last-Event-ID 续传。 | 事件流 |
| **REPL** | `helmopc` 不带参数进入的交互终端（`/help` `/resume` `/fork` `/compact` `/todos`）；装 `tui` extras 为全屏界面。 | 交互模式 |
| **stall 超时** | 回合多久没有输出就判停（`stall_timeout_s`），防端点挂起拖死任务。 | — |
