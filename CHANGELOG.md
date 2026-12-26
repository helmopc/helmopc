# Changelog

本项目的全部显著变更记录于此。格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本遵循 [SemVer](https://semver.org/lang/zh-CN/)。

> **分类口径（自 [0.9.17] 起）**：每个版本按 Keep a Changelog 的六类分组——**Added / Changed / Deprecated / Removed / Fixed / Security**；之前的版本是按主题的自由要点，不回填。
> 文档同步是发版的一部分：功能变更的 PR 必须同步 `docs/`（PR 模板有勾选项）；生成页（`docs/reference/*.md`）由脚本产出，CI 校验漂移。

> **更名说明（2026-12-18）**：项目由 **loadn** 更名为 **helmopc**（GitHub 组织与仓库 `loadn-ai/loadn` → `helmopc/helmopc`，官网 `loadn.net` → `helmopc.com`，旧地址重定向）。自 v0.8.0 起分发名 / 命令为新名，旧名保留为 alias 至 v1.0；历史条目保留原名不改写。

## [Unreleased]

## [0.9.27] - 2026-12-26

### Added
- **子代理自愈续跑 + 取消时间上限**（用户 12-26 定时任务：会话 20261226_0052-5592 的子任务 34 次派单 18 次非正常结束——轮次上限 50 ×7、限流 429 ×9、首响超时 ×2——「非常耽误效率，希望有个自愈的机制让这些非正常结束的重新跑完任务；另外不再设置 subagent 的时间上限，以全面完成任务为主」）：① **自愈续跑**——`Task` 子代理非正常结束时不再把错误原样抛回 lead 等人工重派：同一子会话接着跑（transcript 保留、不从头重做，user 消息「【系统·自愈续跑】上一轮因「原因」中断…继续完成原任务」），最多 `HELMOPC_SUBAGENT_HEAL_MAX`（缺省 3，0 = 关）次；可自愈终态 = 轮次上限（立即）/ 限流 429（指数退避 60→120→240s）/ 网关 5xx / 首响超时 / 断流（10s）；**不自愈**：用户 stop、配了预算的超时、计费类 429（没余额续跑只是空转）、上下文溢出（走压缩自救/轮换）、压缩自救失败、internal error；成功回传尾注「（自愈：中断 N 次后续跑完成——原因…）」、耗尽则「（已自动续跑 N 次仍失败——…）」如实回传；派发账 `agent_runs.error` 在成功时记「自愈续跑 N 次后成功（…）」+ `heal_attempts/heal_trail` 字段，主控端实况文字卡「【自愈续跑 i/N】」。② **取消时间上限**——Task 子代理缺省改为**不限**（`TASK_TIMEOUT_S=0`；`--task-timeout` / 档案 / 会话参数 / `HELMOPC_TASK_TIMEOUT_S` 一律 **0 = 不限**，`resolve_task_timeout` 返 None；`TaskTool.timeout_for` 不限时返 `inf`——loop 保险丝对 None 会回落 300s）；配了上限时它是整次派发（含自愈续跑）的总预算，续跑不翻倍；入参 `timeout_s` 在不限预算下是「给本次设上限」（任意正数）。活性兜底不靠总时长：首响超时 240s / **零输出看门狗 1800s**（不限时模式新增：思考/文字/工具结果任一转发即刷新，超时判死并按瞬时故障自愈——provider 首片后 `read=None` 无限等，没有总时长就得有这个）/ 轮次上限 × 自愈次数 / 团队预算。内建轮次上限 50→**100**（撞上限即续跑；员工 def `max_turns: 0` = 不限）。③ 平台侧：管理面「收敛度」第四键与会话参数校验放宽 0（=不限）、占位显示「不限（引擎缺省）」、team 档案模板 `task_timeout_s: 0`；CLI `--task-timeout 0` 合法；docs CONFIG（新增 `HELMOPC_SUBAGENT_HEAL_MAX`）/ EXTENDING / PROTOCOL 同步。对赌 `tests/test_subagent_heal.py` 13 例（判定表 / 429 退避倍率 / 续跑链 / 真跑 429 续跑成功并带尾注与派发账痕迹 / 轮次上限续跑 / 耗尽如实报错 / heal_max=0 关 / 计费 429 不续 / 预算含续跑不翻倍且超时不续 / 不限时到 loop 保险丝 / 零输出看门狗判死流中途挂死并自愈）+ `test_task_timeout_config` 语义更新（0 = 不限、入参任意正数）。

## [0.9.26] - 2026-12-26

### Fixed
- **上下文按字节膨胀把会话卡死**（用户 12-26 定时任务「修复会话 20261213_1032-c254 遇到的问题，系统底层也加约束」）：该会话 transcript 67.7MB，其中 **46 条 `Read` 读 PNG 截图原样 base64 进上下文（单张 2–5.6MB，合计 65.4MB）**，resume 每轮整包重发 → 网关 64MB 请求体上限 **HTTP 413**，用户两次「继续」三连败；而轮换只在 turn **done** 时按 `input_tokens` 判（42 万 < 档案阈值 50 万），token 尺度看不见图片字节膨胀。三层约束：① **Read 图片进上下文上限**——`>1MB` 的图片自动缩放（长边 ≤1568）+ JPEG 重编码到 ≤1MB，说明 text block 先于 image block（Pillow 不可用/损坏时如实说明、不静默塞巨型 block）；② **溢出即轮换**——turn 以 413 / body too large / prompt too long 等溢出文案报错时，不再留给用户重试：换新引擎会话 + 交接 anchor（目标契约 + 旧会话尾部摘要）**立即重跑本轮**，同轮只换一次（防 anchor 本身超限的死循环），SSE `session_rotated{reason: request_too_large}`；先于秒拒判定（413 常在引擎启动数秒后才发生，不满足秒拒条件——c254 三连败即此漏网）；③ **done 时按字节轮换**——transcript 超过 32MB（网关上限一半）同样轮换，不等下一轮 413；引擎错误分类 `classify_error` 补 413/body too large 模式（有压缩器的配置走压缩自救）。对赌：`test_tools_files` +2（大图压缩到目标/损坏图不吞）、`test_rotation_anchor` +2（溢出轮换一次并带 anchor、fresh 再溢出如实报错、撤旋钮后可继续；字节阈值轮换与判定函数正反例）、`test_loop` 分类表 +1；假 claude CLI 加 `toolarge` 旋钮。

## [0.9.25] - 2026-12-25

### Added
- **对话里的工作区文件一键打开**（用户 12-25「出现在对话中的产物……可以加个超链接，点击后自动打开这个文件，不必再去工作区翻来翻去」）：助手消息正文里的裸路径（约定目录 `artifacts/` `work/` `notes/` `logs/` `inputs/` 下的文件与根目录 `PROGRESS.md` / `state.json` / `CLAUDE.md` / `AGENTS.md`）自动渲染为链接；markdown 写法 `[文字](artifacts/…)` 同样生效；行内代码是路径（`` `logs/x.out` ``）也可点。点击 = 主区打开该文件的预览 tab（同文件去重复用、关 × 回聊天），不再把相对路径交给 SPA 路由（此前点相对链接会跳到 404 路由）。不碰围栏代码块、非工作区路径（`package.json`）、已是链接目标的路径不二次包裹；不做存在性探测（不存在的由预览 tab 如实报 not_found）。顺带修 `logs/*.out`、`.err`、`.tsx`、`.ini`、`.service` 等纯文本扩展被当「二进制不支持预览」的死路（`TEXT_EXTS` 补齐）。实现：`ui/src/lib/wsLinks.ts`（linkify，跳过代码段/既有链接）+ `lib/fileOpener.ts`（SessionView 注册 opener；规范化拒 `..`/绝对路径）+ `mdComponents.a`（工作区相对 href → opener）+ 行内代码可点；真浏览器对赌 `tests/e2e_ui/test_browser_ws_links.py`（三类成链与 href / 文字保留 / 不链项 / 点开 md 进 iframe 正文 / `.out` 走 pre / 地址不被带跑）+ `test_artifacts_units` 补 `.out/.err` 按文本。

## [0.9.24] - 2026-12-25

### Added
- **凭据与 MCP「对号入座」**（用户 12-24「会话里调用凭据、资源还是会乱调——现在所有凭据、MCP 是否都有备注和说明？写入凭据时是否要强制更新备注？」→ 裁决 A 三层全做）。现状盘点：生产保险库 77 条里 **24 条无 notes、54 条无 category**，且 `r account --list` 根本不显示 notes/category——模型选凭据只能看名字（`edgeone1`–`5` / `csaw`·`csaw163` 分不清）；MCP server 配置没有 server 级说明字段，工具级只有 docstring 首句截 80 字，「禁用 web_reader / sandbox 不是宿主文件系统」全靠宪法里的自然语言。三层修法：① **写入强制**——`vault.put` 过 `validate_meta`：新条目 `notes`（≥8 字）与 `category` 必填，存量缺 meta 的条目更新时本次必须补齐，校验失败库不变；`require_meta=False` 仅供迁移/恢复绕过且必审计 `write_without_meta`；CLI `--set` 的备注门在审批门**之前**（缺则 exit 2 不让白批一次）；管理面两入口（`PUT /admin/vault/{platform}`、deprecated `POST /admin/vault/entry` 补 category）ValueError→400 人话；两个自动写入点自带用途（引擎登录 token / Telegram bot token）。② **读取可见**——`--list` 改为 `platform [分类] 用户名 [有密码]·状态 备注首 40 字`（缺则 `⚠无分类` / `⚠缺备注`），`--wide` 全文，`--audit` 只列缺口与补写命令（用途不能编，由人补）；`--field` 新增 `--purpose "要做什么"`（进审计 `vault.read`；stderr 回显该条分类/备注供会话自证，stdout 仍单值不污染 `$()`）；**会话宪法新增「3.1 平台保险库」段**（按分类分组列 platform（用户名）+ 备注首句，缺 meta 单独成组标 ⚠「取用前先问用户，不要按名字猜」；>120 条只列分组）。③ **MCP 说明结构化**——`config.mcp.servers.<name>` 新增 `description`（**必填**，管理页增改缺则 400）/ `when_to_use` / `do_not_use`，`mcp_admin` 校验保留，落 `.mcp.json` 时 `strip_mcp_meta` 剥离（标准格式不认）；**会话宪法新增「MCP server 级说明」段**（每个 server 一行：是什么 / 何时用 / 不要用于；平台注入的 browser/lsp/codemode 说明写死在 `PLATFORM_MCP_META`；无说明的标 ⚠ 要求先问）；合并逻辑与 `.mcp.json` 同源 `merged_mcp_servers`（禁用哨兵剔除在注入门之后的老 bug 修法原样保留）；管理页 MCP 表单加三字段 + 列表「说明」列（无说明标 ⚠），凭据编辑器分类/备注带必填标识。对赌：`tests/test_vault.py` +2（备注门四象限/存量必补/绕过审计/清单标记；CLI 门先于审批、`--audit`、`--purpose` 审计与 stderr、`--wide`）、`test_workspace_render.py` +2（宪法两段渲染、`.mcp.json` 剥离）、`test_admin.py` MCP CRUD 改写（缺 description 400 / 三键落 config / `.mcp.json` 无说明键）；存量用例按新门补 meta。
- **升级刷新点名「被遮蔽的行为文件」**：`refresh_default_assets` 此前只认「与任一历史 release 原版逐字节相同」为未定制，旧 release 被 gc 后陈旧拷贝会被当成定制**永久遮蔽新版**——生产实证：数据根 `prompts/workspace.md.tmpl` 停在 11-02 版（与所有现存 release 都不同），11-23 起的规划纪律 / §4 开工盘点从未进过生产宪法。现在与新版不同且判不出未定制的文件在升级日志**逐个点名**（定制保留不动，提示删掉即跟随新版）；该文件里的用户定制（搜索渠道全景段）已并入仓内模板，生产副本随 v0.9.24 重生成为新版。
- **改名残余清扫**（用户 12-25 看 `/opt/helmopc/current/loadn` 问「为什么还有 loadn 的影子」）：那个目录是 v0.9.0 **有意保留**的兼容壳（`import loadn` 返回 `helmopc` 同一对象 + DeprecationWarning；连同 bin 别名 `loadn`/`loadn-web`/`wd`、`LOADN_*` 环境变量别名、`~/.loadn-data` 软链、`release/loadn-ops` 别名包装——契约 v1.0 移除）；本条清的是**不该留**的那类：①平台注入的 MCP server（codemode / browser / lsp）启动命令从写死 `loadn-web` 改为正式名 `helmopc-web`（别名一撤就断），`.mcp-lock.json` 对「别名→正式名」按 legacy 哈希识别为同一程序、不误报 rug pull（376 个存量会话重物化零告警）；②引擎 `helmopc auth` 的 vault 同步找 bin 改为 `helmopc-web` 优先、别名兜底；③用户可见文案：`--engine` 帮助「claude/helmopc/opencode」、`token rotate` 提示 `systemctl restart helmopc`（此前写 loadn，照做报 unit 不存在）、备份 WAL 检测 `stop helmopc`、未配端点指路与 `init` 提示 `helmopc-web init/serve`、model_picker UA；④生产数据根两处 0 字节 `loadn.db` 残留（改名迁移误建的空库）已删（真库 `var/helmopc.db` 1.5GB 不动）。守卫 `tests/test_rename_residuals.py`（5 例：用户可见面无旧 unit 名 / 注入命令正式名 / 帮助与指路文案 / auth bin 优先级 / 锁哈希别名等价且真篡改仍报警）。

## [0.9.23] - 2026-12-24

### Added
- **初始化引导（Web 首跑向导）**（用户 12-23「新环境 LLM endpoint 填写非常不友好，在后台页配置了半天也没成功，希望有初始化引导页面、内置常用端点」）：端点未配置时首次打开界面自动弹出全屏向导——内置 GLM 开放平台 / DeepSeek / Z.AI Coding Plan / Anthropic 官方 / OpenAI 官方 / Kimi / Ollama 本地 七个预设 + 自定义（地址与模型名预填，附密钥获取直链），选一家 → 粘 API Key →「测试连接」（`POST /api/setup/test` 列模型零 token，可选「发一句测试」真发一次最小对话）→「保存并启用」（`POST /api/setup/apply`：模型库 upsert 默认行 + 复用模型库 apply 写 `config.json`，新任务自动走内置引擎）；可选第二步把 Claude Code 引擎也指向 Z.AI Coding Plan（`POST /api/setup/apply-claude`：写 `~/.claude/settings.json` env，原件备份、0600 原子写）。「稍后再说」记 localStorage；模型库页「初始化引导」按钮与发消息撞「未配端点」时的「打开初始化引导」按钮都能唤起（后者此前是死文案 alert）。预设表抽成单一真源 `helmopc/endpoint_presets.py`（CLI `loadn setup` 同表，选单前五项文案不变，新增 OpenAI 官方 / Ollama 两项）；`/api/health` 新增 `endpoint.helmopc.configured`（与 `model_picker.endpoint_missing` 同口径，不含密钥）。安全：密钥只进请求头与落盘，响应/日志无明文；写操作走模型库同一把 admin 门。对赌 `tests/test_setup_wizard.py`（5 例：状态/预设/测试三态人话/apply 落盘 0600 与模型库联动/apply-claude 备份与权限）+ e2e `tests/e2e_ui/test_browser_setup_wizard.py`（向导四步全流程 / 400 指路接向导）；契约快照 +5 路由；ATTACK_SURFACE #12 登记。
- **侧栏关注点标记（待审批 / 待裁决 / 规划待确认）**（用户 12-23「会话多了经常忽略其它会话状态——待审批的没及时看审批码就失效了，待裁决、规划卡待确认也一样，希望左侧任务列表 tag 式标记」）：`/api/sessions` 每行附 `attention{approvals, approvals_expires_in_s, confirmations, plan}`——待审批=独立审批库里**未过期**的 pending（`approve.pending_counts_by_sid`，复用 `_expired` 口径，带最近一张的剩余秒）、待裁决=首页「待确认」记账 pending 数、规划=kv `plan:<sid>` 在场；批量取数（主库 GROUP BY + 前缀各一条、审批库一次），PERF-1 热路径不退化。侧栏 `SessionRow` 渲染三色胶囊（审批红·带「M′」剩余分钟 / 裁决琥珀 / 规划靛，title 写明处置入口），项目组头汇总子任务（折叠也能看到组里有事待办），点胶囊=打开会话；≤600px 只留图标+数。10s 列表轮询即在线巡检，不另起巡检进程。事件 hook（可选推到手机）：审批卡创建 / 待裁决入账（每 turn 一条汇总）/ 规划卡落地 → `notify.fire(event=on_approval|on_confirm|on_plan)`；按用户裁决**三个事件默认全关**（只做侧栏标记），设置页「通知 → 事件」与 `config.yaml notify.events` 可逐项打开。只打标不改排序（遵守 12-21「按最近动作倒序、定时任务不置顶」）。对赌 `tests/test_attention.py`（3 例：三类计数生命周期含过期不计/聚合函数/hook 事件名与默认关门）+ e2e `tests/e2e_ui/test_browser_attention_tags.py`（审批→批准消失 / 裁决→回复消失 / 规划→decide 消失 / 组头汇总 data-n / 390px 折叠零溢出）。

### Fixed
- **带文件名的分享链接在反向代理 `.html` regex 下 404**（用户 12-24 报障 `/share/<id>/<文件名>.html` 打不开）：应用侧 `/share/{token}/{fname:path}` 自 v0.9.0 支持（文件名仅装饰），但官网 nginx 的 `location ~* \.(html)$` 优先于普通前缀 `location /share`，带 `.html` 的分享链接被截走落到静态根（`/share/<id>`、`.txt` 文件名均正常，404 页为 nginx 默认页而非应用响应）。官网已改 `location ^~ /share`（HEAD/GET 均通、不存在的 id 仍 404、首页 `no-cache` 不变）；`docs/guides/artifacts-sharing.md` 补自建反代指引。本条无产品代码变更。
- **CI 夹具钉死环境层**：`test_setup_wizard` 的「未配端点」前提只钉了 settings 层与自有 `config.json`，CI 作业 env 的 `HELMOPC_PROVIDER=fake` 让它失效（`configured` 翻 true，test 3.11/3.12 与 coverage 三作业同红，本地 `env -i` 全量复现不出）→ `_pin_unconfigured` 一并 `delenv HELMOPC_{PROVIDER,BASE_URL,API_KEY,MODEL}`。

### Security
- `es-toolkit` 升 1.54.0（GHSA-mc5p-3gj7-h877，high：`compat` / `template` 把攻击者可控选项编译进可执行源，三处注入点）——`npm audit --audit-level=high` 安全门在发版前一提交抓出，与功能代码无关。

## [0.9.22] - 2026-12-22

### Added
- **任务移动到已有项目**（用户 12-22「任务无法移动到已有项目里」）：行菜单「移动到…」新增「项目」分组——移入已有项目 / 移出为独立任务 / 新建项目并移入。后端新端点 `POST /api/sessions/{sid}/move`（此前 `PATCH` 带 `project_id` 一律 400）：任务目录整体迁到 `<目标项目根|绑定仓>/tasks/<NN>-<slug>/`（或独立 `workspace/<sid>/`），DB 行随后更新、任务级 settings/宪法重渲染（`$HELMOPC_INPUTS` / `HELMOPC_PROJECT_ROOT` 随新归属），任务自带 `inputs/` 并进项目共享输入（同名按 `-N` 改名），claude 转录目录与 loadn 项目域记忆按 cwd 跟迁。守卫：目标项目须存在且 active 且当前用户可见（404）、有 turn 排队/运行 409、项目首任务（目录即项目根）不能移出 400、已在目标 400。对赌 `tests/test_projects.py` +4（移入 / 项目间与移出 / 守卫 / 档案跟迁），突变映射登记。

### Changed
- **行菜单二级子菜单改悬停展开**（用户 12-22「得点一下才能显示子菜单，希望鼠标移上去就显示」）：「移动到…」悬停即展开（110ms 延时防划过误开、离开 240ms 延时收起防斜穿闪关），贴父项右侧、越界左翻、贴底收高；键盘 `→` 展开并聚焦子菜单首项、`←` 收起回父项；触屏点按切换。真实浏览器对赌 `tests/e2e_ui/test_browser_move_to_project.py`（悬停展开 / 移入项目组 / 移出 / 悬停普通项收起 / 键盘 / 控制台零 error）。

### Fixed
- **侧栏「最近」时间线：项目组随子任务最新动作落位，收尾后不再回落**（用户 12-22「项目里的 task 运行时带着项目在列表前置，停止后项目回到原来的排序——整个排序应该是最近运行的在前面」）。根因在前端：项目行排序键只看 `projects.updated_at`，而 projects store 只在侧栏挂载 / 项目 CRUD 时加载（不随 10s 会话轮询与 turn 收尾刷新）——运行中靠 `kidsRunning` 置顶，收尾后置顶解除即回落到页面加载时的陈旧时间戳（刷新页面才正确，后端排队 / 收尾两处触碰链一直完好）。修：项目行排序键 = max(项目自身, 子任务 `updated_at`)，子任务时间戳随 sessions 刷新（排队 / 收尾 / 20s 活动心跳），与刷新后的服务端排序一致；归档列表同尺。真实浏览器对赌 `tests/e2e_ui/test_browser_project_order.py`（子任务收尾后项目组上移 / 独立任务再动后回到项目之上——双向成立，修法不是「项目恒在上」；修前红：项目 idx=1 排在独立任务之下）。
- **定时唤醒轮不再顶起父项目**（与 v0.9.15「定时任务不置顶」同尺）：`no_bump_wake` 会话的唤醒轮此前不触碰会话 `updated_at`，却无条件触碰父项目 `projects.updated_at`（排队 / 收尾两处）——刷新页面后项目组跳到最上。修：两处项目触碰同受 `no_bump` 门控；同会话的用户手动消息照常顶起。对赌 `tests/test_projects.py::test_project_not_touched_on_no_bump_wake_turn`。
- **任务页工具栏折行 CLS 根治**（本版首个 release 提交的 CI webui 作业偶发红：`test_tasks_loading_placeholder_matches_first_data_row` 占位首行与数据态首行 y 差 38px，同一代码前一提交该用例通过——共享大库上的 flaky）。机制（390px 视口，探针实证）：`.admin-toolbar` 是 flex-wrap 容器，①汇总文案「N 个任务 · M 轮 · … · K 个在跑」长度随库规模变 → 占位态短、数据态长 → 工具栏多一行（旧构建 +50px）；②筛选 select 宽度 = 最长选项文案，项目 / 分类列表异步到达时被长标题撑宽 → 移动端首屏 CLS 0.175。修：`.tasks-totals` 桌面 nowrap 可缩省略号、≤600px 独占一行；`.tasks-toolbar select` 固定 140px（下拉列表仍显示全文）。对赌：用例在占位态注入超长汇总文案断言首行位置不变。
- **行菜单两处缺陷**（由 move 用例本地 5/5 确定性红抓出）：①子菜单第二次悬停不重开——`[anchor, onClose]` effect 的 cleanup 调 `cancelTimers()`，父组件任意重渲染换 `onClose` 身份即把刚排的 110ms「待开」计时杀掉（计时序列实证 `SET240→CLEAR240→SET110→CLEAR110`、其间无鼠标事件）→ 改为只在卸载时清计时；②菜单点击沿 React 树冒泡到锚点行——点「改名 / 置顶 / 移动到…」同时触发行 onClick 打开该会话（项目行则切换折叠 / 双击进改名），与 `POST /move` 搬目录并发时 `GET skill-suggest` 读到「DB 旧路径、目录已搬走」404 → 面板根 `onClick` / `onDoubleClick` stopPropagation。

## [0.9.21] - 2026-12-22

### Added
- **`helmopc-web seed`**：一条命令写入示例数据（2 个分类 / 1 个项目 + 子任务 / 3 个示例任务，含置顶产物、收藏、一条**暂停态**的每日巡检），零模型调用、幂等（`--force` 重建、`--dry-run` 只看计划）。全新安装不再是空壳，快速开始里的示例也有东西可读。

### Fixed
- **按文档净室验证（`python:3.12-slim` + PyPI 真包）发现并修复**：
  - 计费 / 额度耗尽类 429（GLM「余额不足或无可用资源包」）此前被当普通 429 退避重试（5 次 × 流重试 2 次 = 80 秒）才报错，文案「重试 2 次后仍失败」与日志不一致 → 立刻失败；
  - 全新安装岗位目录只有 5 人：启动引导只插 5 个 OPC 新岗、`init_org`「仅空库可用」护栏被挡 → 空库直接种 24 岗默认花名册；
  - `doctor` 对未安装的可选引擎打出「路径 + [Errno 2]」像坏了 → 归「未安装（可选引擎，不影响 helmopc 引擎）」；
  - pip 安装 `/api/health` 的 `release` 为空（快速开始的示例对不上）→ 回填包版本 `{"version":"v0.9.x","source":"pip"}`；
  - 「教导提炼」把平台注入的计划批准横幅（含「不要再」）当成用户教导弹卡 → 系统注入头加入判定；
  - 备份 / 恢复依赖 `rsync`：干净环境 traceback 并留下半截备份目录 → 无 rsync 降级纯 Python；
  - 备份根默认值写死维护机路径 `/mnt/sata1/loadn-backup`（用户机器上不存在：非 root PermissionError、root 建到根目录）→ 环境变量优先、老部署异盘目录已存在则沿用、否则 `<数据根>/var/backups`（与文档一致，生产零改动）；
  - `init` 生成的 config 模板没有 `share` 段（点「分享」报 base_url 为空却无从照抄）→ 补段 + 报错给修法；
  - 桌面资产版本号：壳 `tauri.conf.json` 的占位 0.1.0 进了文件名 `HelmOPC_0.1.0_*.dmg` 与 MSI ProductVersion → CI 按 tag 注入 version，产件门校验文件名含版本号；
  - 空状态文案「底层 Claude Code」→「引擎可选（helmopc / Claude Code / opencode）」；恢复提示 `restart loadn` → helmopc。

### Docs
- 按文档逐项验证后的修订：安装指南（`helmopc-web --help` 预期输出、版本示例、桌面版「已知阻塞」已修、可选依赖、seed 一节）、快速开始（Coding Plan 端点写法与 429 行为、示例任务、health 示例、截图 / 录屏）、第一个任务（计划卡按钮名、截图 / 录屏）、定时唤醒（内置心跳巡检）、数字员工（默认 24 岗目录）、多用户（用户卡在「设置」）、产物分享（`share.base_url` 前置）、备份恢复（恢复流程配方、`HELMOPC_BACKUP_ROOT`、不需要 rsync）、桌面版（首启与升级自愈、资产命名）。

## [0.9.20] - 2026-12-22

### Fixed
- **桌面版 mac 在 Apple M4 / macOS 27.2.1 上壳永远拿不到执行域界面**（用户 12-21「Mac guest 问题」；v0.9.7–v0.9.19 的 mac 版在这代机器上都起不来）。真机逐条实证五处：
  ① vfkit `virtio-vsock` 缺省 `listen`（宿主等 guest 来连）与壳需要的「宿主→guest」方向相反——宿主侧 unix socket 从未出现 → 改 `,connect`；
  ② 壳没挂控制台、initramfs 无 virtio_console，`console=hvc0` 零输出 → `virtio-serial,logFilePath` + `--log-level` + `vm/vfkit.log`，镜像 initramfs 加 virtio_console；
  ③ bookworm 6.1 cloud 内核在此 VZ 下不引导（零输出、单核空转），6.12 配同一 rootfs 5 秒到 multi-user → arm64 资产换 bookworm-backports 6.12 内核（用户态不变）；
  ④ 壳退出直接 kill vfkit = 给 guest 拔电（VZ 磁盘写缓存随进程丢失，ext4 回放后 venv 文件变空、平台再也起不来）→ vfkit REST `Stop`（VZ requestStop）优雅关机、超时才强杀；但 VZ 电源键在 arm64 走设备树 gpio-keys，cloud 内核没编且镜像没 dbus → arm64 换通用内核 + 两份 Dockerfile 加 dbus；
  ⑤ 中继不传半关闭：壳的探活 `read_to_end` 永远等不到 EOF →「等待就绪」无限循环（curl/WKWebView 认 Content-Length 所以手工测不出来）→ 两向拷完即 `shutdown(Write)`（macOS 单测）；
  ⑥ **升级自愈**：置备此前只认 `vm/rootfs.ext4` 存在——老用户升级后壳照旧拿 VM 目录里的旧件起飞，资产里的修复（6.12 内核 / virtio_console / dbus）等于没修 → 置备时把随包资产指纹写进 `vm/assets.fingerprint`（取已校验的 SHA256SUMS），启动时比对，内核 / initrd / rootfs 任一变化、或 ≤v0.9.19 的老安装没有指纹，就自动重置备；旧 rootfs 改名 `rootfs.ext4.old-<unix 秒>` 留底一份（确认无误可删）。清老副本是安全的：①⑤ 两条根因与机器无关，≤v0.9.19 的 mac 版从未出过界面，老副本里不可能有用户数据。win 不受影响（WSL 发行版里有用户数据，资产变了也不重装）。资产完整性校验同时改为流式哈希（此前每次启动把 567MB 的 rootfs 整个读进内存）；
  ⑦ **第二次启动必挂**（终轮真机才暴露）：vfkit 的 vsock 代理不 unlink 自己的 unix socket 文件——连它正常退出都把 `http.sock` / `exec.sock` 留在 temp 目录，下一轮 `error exposing vsock port 8792: … bind: address already in use`、两个端口都没暴露，中继连的是上一轮的死 socket → 壳永远「等待就绪」。壳在启动前 / 停机后清掉**连不上**的残留 socket（仍在监听的不动；macOS 单测）。
  另修壳首启把 sed 报错文本当 token 缓存后再不重读（token 形状校验 + 连续 3 次失败重读 + 卡点提示），splash 的 serde 枚举标签与前端不匹配导致显示裸 JSON。真机终态：壳启动 → VM 18s 引导 → 中继 200 → WebView 加载 UI。终轮②（通用内核 6.12 + ⑥⑦）：保留老安装形态的 VM 目录直接装新版启动 → 自动重置备并引导到 login；REST Stop → guest 走完整关机流程（`Powering off.`），vfkit 2 秒退出；二次启动 9–12s 出界面、不再重置备。

## [0.9.19] - 2026-12-21

### Added
- **侧栏底栏「累计 tokens」↔「Coding Plan 额度剩余」30 秒轮换**（用户 12-21 18:3x：「右下角累计 token，如果配置里面用了 coding plan，显示 5 小时 / 周 / 月额度，30s 轮换——一会儿 token 消耗、一会儿额度剩余」）。端点 host 落在 `open.bigmodel.cn` / `bigmodel.cn`（国内站）或 `api.z.ai`（海外站）即识别为 GLM Coding Plan：`GET /api/quota/coding-plan`（新 `integrations/coding_plan.py`）代理智谱监控接口 `GET {站点}/api/monitor/usage/quota/limit`（与官方控制台 / 状态栏插件同一接口；三源交叉 + 生产只读实测）。`limits[]` 按 `unit` 归窗（3=小时 6=周 5=月，z.ai 前端源码语义；`TOKENS_LIMIT` / `TIME_LIMIT` / `CREDIT_LIMIT` 三种套餐形态都收），只渲染套餐实际有的窗（生产 Max 实测：5 小时窗只有已用百分比 + 重置时刻、无周窗、月窗是联网工具调用配额 13/4000）。底栏额度屏 `5h 83% · 周 95% · 月 99%`，剩余 ≤20% 黄 / ≤5% 红，悬停暂停轮换并显示各窗重置时刻；成本分析页顶部同数据**额度条**（进度条 + 剩余/总量 + 重置时刻 + 月窗工具分项）。
  **边界**：端点/密钥复用 `model_picker.engine_endpoint`（与引擎 provider_config 同序，不吃请求参数——无 SSRF 面）；密钥只进请求头、缓存键只存指纹；国内站原始 key / 海外站 `Bearer`，业务码 401/1001 换另一形重试一次；非 Coding Plan 端点 **不出网**（`reason=not_coding_plan`），底栏与之前完全一致；成功缓存 60s、无套餐 10 分钟、失败 2 分钟；前端拉取节奏同拍（`visibilitychange` 回到前台且过期即刷）。
  **测试**：`tests/test_coding_plan_quota.py` 12 例（站点判定 / 解析三形态与坏项 / 鉴权两形与重试 / 无套餐·HTTP·非 JSON 错误 / 快照不出网·无密钥·缓存 TTL·路由）；API 面快照 +1；`docs/reference/api.md` 重生成；用户文档 `docs/guides/model-endpoints.md` 增「GLM Coding Plan：额度剩余」节、`docs/features.md` 成本行补述。

## [0.9.18] - 2026-12-21

> 本版是**事故修复版**：v0.9.16 放宽标记识别时引入的正则灾难回溯（ReDoS）把生产事件循环卡死 30+ 分钟（2026-12-21 10:54–11:26）。基于 v0.9.17 文档体系版，无其他功能变更。

### Security
- **`_AWAIT_LINE_RE` 灾难性回溯（CWE-1333，DoS：平台挂死）**。v0.9.16 写成 `^\s*(?:>*\s*|[-*•]\s+)*(?:\*\*|__)?\s*<标记>`——重复组里两个分支都能匹配**空串**，行首出现长缩进 / 长引用串即指数回溯（实测每 +2 字符 ×4：20 字符 0.32s、22 → 1.27s、24 → 5.1s、48 → 跑不完）。生产实证：某会话回复里有 **48 个空格缩进**的行（全库 assistant 消息中行首 ≥28 字符的行 286 条、最长 72），「待确认回填」扫到它，主线程持 GIL 在 C 层空转——`stat=R`/`wchan=0`、journal 戛然而止、HTTP 不回包但端口仍在听、systemd 仍显示 active；py-spy 定位到 `scheduler._await_hit`。改为 `^[>\s]*(?:[-*•][ \t]+)*(?:\*\*|__)?[ \t]*`：**重复组每次迭代至少消费一个确定字符**，结构上无歧义。语义 12 类逐一等价（裸 / 加粗 / 下划线粗 / 引用 / 嵌套引用 / 列表 / 缩进 / 正文误引 / 空行，含「列表符后必须留空白」「单下划线不算加粗」两个不放宽项）；对抗 12 类（48 / 72 / 1000 空格，200 个 `>` / `-` / `*` / `•` / `_`，引用·列表·星号交替，多行同形）全部 1–21µs。
  **影响面不止管理端点**：该正则跑在**每个 turn 收尾**（`check_await_gate`，`engine._finish`）与回填全量扫描上，输入是 LLM 产出、长度不可控——任何回复含深缩进行的 turn 都能把平台挂死。
  对赌 `tests/test_confirmations.py::test_marker_regex_is_linear_on_deep_indent_and_quote_runs`（断言**耗时**而非布尔：旧实现的失败形态是「不返回」；用例首项是「旧实现慢但有限」的 24 空格哨兵——`re` 在 C 层匹配**不让出 GIL**，守护线程 join / 信号都拦不住，只能靠先撞有限规模，回溯复发时 5 秒内红而不是吊死整套）+ `::test_marker_regex_semantics_unchanged_after_redos_fix`（锁语义不放宽）。`scripts/mutate.py` 的 `scheduler.py` 映射补入 `tests/test_confirmations.py`（此前缺席——守卫在 scheduler、断言在 confirmations，把正则改回可空分支的变异原本无人跑得到）。

## [0.9.17] - 2026-12-21

> 本版是**文档体系版**：按《开源项目帮助文档编写规范》补齐用户文档 / 开发者文档 / 工程化（审计见 `artifacts/docs-gap-audit.md`）。用户裁决：文档站点走「Markdown + 官网入口页」、多语言「中文为主 + 英文 README」。无功能变更；v0.9.15 未单独发布（其 CI 被后继提交的 concurrency 取消，内容已随 v0.9.16 一同发布）。

### Added
- **用户文档**：[安装指南](docs/getting-started/install.md)（Linux / macOS / Windows / Docker / 桌面版 / 验证 / 卸载 / extras）、[快速开始](docs/getting-started/quickstart.md)（引擎 CLI 与完整平台两条路线，带预期输出；路线 A 已实跑验证）、8 篇[使用手册](docs/guides/README.md)（第一个任务 / 接入模型端点 / 定时唤醒 / 数字员工 / 产物导出与分享 / 多用户与权限 / 桌面版 / 备份与恢复）、[FAQ](docs/faq.md)（安装失败 / 权限 / 性能 / 兼容 / 概念 / 扩展）、[故障排查](docs/troubleshooting.md)（现象 → 原因 → 办法 + 日志 / 诊断表）、[迁移指南](docs/migration.md)（v0.7.85 / v0.8.0 / v0.9.x 改名与生产升级）、[术语表](docs/glossary.md)、[功能巡览](docs/features.md)、文档总索引 [docs/index.md](docs/index.md)、根目录 [SUPPORT.md](SUPPORT.md)。
- **开发者文档**：[开发环境搭建](docs/contributing/development.md)、[测试指南](docs/contributing/testing.md)（从 CONTRIBUTING 拆出并补齐隔离 / 时序纪律）。
- **生成式参考（脚本产出 + CI 漂移校验）**：[命令行参考](docs/reference/cli.md)（`scripts/gen_docs_cli.py` 从 `--help`）、[HTTP API 参考](docs/reference/api.md)（`scripts/gen_docs_api.py` 从 OpenAPI，含认证面 / 属主口径注记）、[配置参考](docs/reference/config.md)（`scripts/gen_docs_config.py` 从 CONFIG 默认值：114 个键 / 类型 / 默认值）；`tests/test_docs_generated.py` 在测试矩阵里也跑 `--check`。
- **CI `docs` job**：markdownlint + 死链检查（lychee，失败只警告）+ 生成页漂移门；Issue 模板新增「文档问题」；PR 模板新增「功能变更已同步文档」必选项。
### Changed
- **CHANGELOG 补回 [0.9.12]–[0.9.15] 四个节头**（此前四次 release 准备脚本都把上一版节头当锚点替换掉，条目挤在下一版下）。
- **README 中英瘦身**（498 / 549 行 → 292 / 310 行）：徽章 6 → 5；「功能巡览」下沉为 8 条要点 + [docs/features.md](docs/features.md)；快速开始只留三步与最小平台示例，端点解析顺序 / 档位别名 / 沙箱与出口 / extras 下沉到文档；「文档」段改为索引入口；FAQ 下沉到 [docs/faq.md](docs/faq.md)；新增「获取帮助 / 支持」段（SUPPORT）。
- **CONTRIBUTING** 补「分支模型 / 提交信息 / 版本号」小节；开发环境与测试要求改为指向新页；**RELEASE.md** 增「文档同步」步骤与「弃用清单」（`loadn*` 命令、`LOADN_*` 变量、`X-Loadn-Token` 头、`import loadn`：v1.0 移除）。
- `Dockerfile` 注释与镜像名改为 `helmopc`（`loadn` 旧名）；官网导航加「文档」入口（指向 `docs/index.md`）。

## [0.9.16] - 2026-12-21

- **待确认账本「无论在哪里处理都要全局标记」（用户 12-21 裁决 2）**。生产实测：账上 119 条 / 25 会话，而另有 **19 个会话在向你提问却不在账上**——一类把标记写成加粗 `**【等待用户裁决】**`（解析与唤醒暂停都要求行首严格等于标记，M8/M9/M11 三个会话正是如此，连唤醒都没被暂停），一类根本没写标记（「要不要我…？/需要你…吗？/等你一句话/待你回复：1)…」）。三处修：①**标记识别放宽**——行首允许加粗 / 引用（`>`）/ 列表前缀 / 缩进（`scheduler._await_hit` 与 `parse_await_block` 共用同一正则；正文中间提到标记仍不算）；②**无标记结尾提问兜底** `parse_implicit_block`——取最后一个带「待/裁决/确认/等你/需要你/问题/决定/选项」字样的标题之后的区域（没有则末 6 行），区域里有向你提问的语境时抓编号/要点行里的问句，没有条目行但末行整句是提问则整句一条；解释性问句（为什么/为何/什么是）不算；入账带前言「未写标准标记【等待用户裁决】，按结尾提问识别」；收尾钩子与回填都走 `awaiting_items`（标准块优先）；③**全局标记**——任何非平台入口的用户消息（电报 / CLI / API 与网页同走 `ENGINE.submit`）在 turn 开始时即把该会话待确认条目标已回复（`_run_turn`，幂等；平台投递——定时唤醒 / 平台续跑 / 平台通知 / 首页裁决答复 / 系统——不算用户裁决）。
- **移入「定时任务」分类的会话自动开「定时唤醒不置顶」**（用户裁决 1）：`POST/PATCH /api/sessions` 落位到名为「定时任务」的分类 → `no_bump_wake=1`（移出不改；右键菜单可手动关）。
- **计划卡末尾固定一问「还有没有其他需要交代的事？（没有可留空）」**（用户：「plan 模式下无法追加说明，最后一步可以问一下」）：计划落库时追加该开放问题（agent 已问同类不重复），卡的末项是补充说明框，答复随「批准」一并回传执行轮。
- **测试**：`tests/test_confirmations.py` +5（加粗/引用/列表/缩进标记识别与正文提及不算；无标记结尾提问三类正例三类反例；`ENGINE.submit` 入口全局标记 + 平台投递不标记；移入「定时任务」分类自动不置顶 + 分类内新建 + 移出不改；计划卡末问识别）。

## [0.9.15] - 2026-12-21（未单独发布——CI 被后继提交取消，内容随 v0.9.16 发布）

- **任务列表按「最近动作」倒序（用户 12-21 02:4x）**：侧栏列表一直按 `sessions.updated_at` 倒序，但 `updated_at` 只在排队与收尾时写——一个跑 40 分钟的长任务在列表里停在 40 分钟前的位置，期间收尾的短任务全压在它上面（「正在运行的任务没排在前面」）。改为运行中按活动心跳触碰：`Engine._alive_touch`（纯触碰，只写 `updated_at`，不改任何业务字段）——事件驱动（每个 turn 事件）+ 定时兜底（`_run_turn` 心跳任务，覆盖无事件的静默长调用），按 `ALIVE_TOUCH_S`=20s 节流（定时兜底走 `run_turn` 主等待循环的 `on_alive` 回调，不另起 asyncio 任务——engine 禁裸 `create_task`），turn 结束即停；列表同秒并列时运行中的优先（再按 turn 起跑时刻，`iso()` 是秒级）。
- **定时唤醒不置顶开关**（用户裁决「合理」）：周期性任务每次被唤醒也会被顶上来——会话右键菜单「定时唤醒不置顶」（`sessions.no_bump_wake`，schema_rev 30；`PATCH /api/sessions/{sid} {no_bump_wake}`，纯标记不 touch）：开启后平台唤醒投递（文本以【定时唤醒 开头）的 turn 排队 / 运行心跳 / 收尾都不触碰 `updated_at`；你在该会话里手动发消息照常置顶。
- **修：多列 markdown 表格撑破移动端消息列表**（v0.9.14 上线探针 320 视口实测 `.chat-stream` 横滚 32px——某会话新进的 7 列巡检表格；360/390 刚放得下所以此前为 0）：`.md table` 改 `display:block; max-width:100%; overflow-x:auto`，表格在自身内部横向滚动。
- **测试**：`tests/test_session_alive_order.py` 3 例（长任务运行中排在后收尾的短任务之上且纯触碰不改业务字段；收尾后心跳停止；不置顶开关——关着时唤醒置顶、开着时排队/心跳/收尾都不触碰、手动消息仍置顶、列表行带字段）；移动端横滚 e2e 加 320 视口宽表格段（撤修复红：chatOver 22px）。

## [0.9.14] - 2026-12-20

- **修：待确认账本漏掉升级前就在等裁决的会话**（用户 12-20 00:4x：「待确认项是不是不全？」）。v0.9.13 的入账只挂在 turn 收尾钩子上——升级前就已停在【等待用户裁决】的会话永远进不了账（生产实测：12 个会话在等、账上 0 条）。加一次性回填 `confirmations.backfill()`：非归档会话里「最后一条 user/assistant 消息是带标记的 assistant 回复」= 仍在等裁决 → 条目入账（走同一套解析与 qhash 去重；标记回复之后若有任何用户消息——含平台续跑/唤醒投递——即视为已在处理，不回填）；启动时后台线程跑一次（kv `confirmations_backfill` 幂等，不阻塞启动）+ `POST /api/admin/confirmations/backfill` 手动触发（管理面：普通 cookie 用户 403，token 通道照旧）。生产 v0.9.13 上已用同款代码手动回填：扫 254 会话 / 16 个在等 / 新建 24 条，账本 9 → 33 条。
- **首页「待确认」widget 默认显示条数 8 → 12、四套模板 6 → 12**（20+ 条时只露 6 条也像「不全」；超出仍走「还有 N 项 → 全部记录」）。
- **待确认按分类过滤**（用户 12-20 首页裁决答复：「只看代码分类下的会话，因为只有代码需要优化」）：widget 属性「只看分类」（⚙ 属性 → 下拉，随布局保存）、账本页分类下拉；`GET /api/confirmations?category=<id>` 服务端过滤且 `pending_count` 同口径；`POST /api/confirmations/send-drafts` 接受 `ids`——widget 过滤视图里「统一发送」只发该视图内已写草稿的条目（rail 红点 / 会话头徽标仍按全量）。条目返回新增 `category_id`。
- **修：`/api/activity?sid=` 的 sid 过滤对拦截源不生效**（本版首轮 CI `coverage` job 红的根因）。三源聚合里只有工具源与审批源过滑，审计 `tool_call_blocked` 行不带 sid 条件——其它会话的后台 turn 在两次分页请求之间写入同题拦截行即插到最前，`test_activity_pagination_and_bounds` 两页重叠（KNOWN-ISSUES「activity 分页用例」记的是症状，没定到因）。拦截源补 sid 过滤（按会话看台账也不再混入他人拦截行）；测试加「结果集真闭在本会话」断言。
- **测试**：`tests/test_confirmations.py` +3（回填只进「在等」的会话：已回话 / 无标记不进，幂等，`backfill_once` 标记；管理接口 403 / 200；分类过滤 + 限定 `ids` 统一发送 + 他人分类不可见）；e2e +1（widget 属性选分类 → 过滤生效且随布局保存 → 账本页下拉）；API 面快照 +1。

## [0.9.13] - 2026-12-19

- **首页「待确认」记账（用户 12-19 18:5x）**：各会话回复末尾【等待用户裁决】块里的条目自动汇成一本账，首页逐项确认并把结果发送回各会话；会话内回复与首页回复都记账并标「已回复」；可「回复一个发送一个」，也可「先逐项回复，再统一发送」。实现（规格 `work/confirm-ledger-spec.md`）：新表 `confirmations`（schema_rev 29）——`engine._finish` 在 done 轮紧随既有的 `check_await_gate` 提取**最后一个**行首标记行到下一个标题/分隔线之间的条目（编号行起一条、其余非空行并入、标记行同行文字与首个编号行前的说明=前言、无编号条目则整段一条、≤12 条/轮），`qhash`（问题文本归一化 sha1[:16]）同题重提只更新 `last_seen_at`/`seen_count`/`turn_id`，草稿与状态不动；**刚答复/刚忽略的同题 10 分钟内不复活**（首页回复会触发会话新一轮，agent 常把整块问题原样复述——e2e 首跑实证没有这道闸刚答完的条目立刻回到待回复；文本不同的追问照常新建）。记账规则：用户在会话里回话（`POST /sessions/{sid}/messages`）= 该会话全部待确认的裁决本身 → `replied`（via=session，reply=那条消息，与既有 `resume_await_jobs` 同语义，响应新增 `confirmations_replied`）；首页逐项「回复并发送」（`POST /api/confirmations/{id}/reply`，text 缺省取草稿）先把 `【裁决答复】（来自首页）问：… 答：…` 作为用户消息投回会话（恢复 await 暂停的唤醒 + 引擎 submit，熔断/端点校验照常）**成功后才记账**（via=home，`reply_turn_id`=新 turn），发送失败条目保持待回复、草稿保留；「统一发送」（`POST /api/confirmations/send-drafts`）把本人「待回复且有草稿」的条目**按会话分组各发一条合并消息**（`共 N 项` 编号问答），单会话失败只影响该组；草稿随行落库（`PATCH`，仅待回复，≤8000）；`dismiss` 标已过时（不自动 supersede——agent 是否仍在等这条只有用户知道）。接口 `/api/confirmations`（列表 + `pending_count`，`status=pending|replied|dismissed|all`、`?sid=`；待回复排除已归档会话）走普通面，条目经所属会话 `owner_id` 过滤——他人会话的条目一律 404 不暴露存在性，admin / token 通道全见。
- **界面**：首页第 10 个 widget「待确认」（默认 8×2，按会话分组、草稿防抖 600ms 落服务端刷新不丢、「回复并发送」/「忽略」、顶部「统一发送（N 项草稿）」、空态一行、已回复折叠）；四套模板把它放第一行；**老布局一次性迁移 v1→v2**（`GET /api/home/layout` 见 v1 记录且无该 widget → 头部插入并升 v2，用户之后删掉不会再被加回——`PUT` 保留 v2，首页 store 同步保留）；全量账本页 `#/confirmations[?sid=]`（待回复 / 已回复 / 全部，来源徽标「首页回复」「会话内回复」，待回复行同样可写草稿/发送）；rail 首页按钮有待回复时出红点；会话头「待确认 N」徽标点开账本按会话过滤；条目 15s 轮询（页面可见时）。
- **测试**：`tests/test_confirmations.py` 19 例（解析 / 入账去重 / 宽限期不复活 / 属主隔离·admin·token·归档过滤 / 草稿规则 / 逐项回复真发回会话 / 发送失败不记账 / 统一发送按会话合并 / 部分失败 / 会话内回复记账 / `engine._finish` 真收尾链路 / dismiss / 首页白名单与 v1→v2 迁移）；`tests/e2e_ui/test_browser_confirmations.py`（假引擎回标记块 → 首页分组·红点·会话头徽标 → 草稿刷新仍在 → 逐项发送 → 会话内回复记账 → 统一发送合并一条 → 账本页过滤 → 三视口零横溢）；API 面快照 +4。

## [0.9.12] - 2026-12-19

- **首页 + 可自定义 widget 看板（用户 12-19 15:1x 插话）**：左侧 icon rail 在「最近」之上新增「首页」入口（`#/home`，再点收起回会话页）。主区是 12 栅格看板（`w`=3/4/6/8/12 列跨、`h`=1–4 行 ×132px，≤700px 单列），首版 9 个 widget：快速开始（内置 4 套提示词模板，一键新建任务并把模板提示词放进输入框草稿）/ 最近任务 / 置顶产物 / 定时任务 / 成本概览 / 团队任务单 / 系统状态 / 便签 / 快捷链接——全部用现成接口；加载失败按全站口径「<模块>加载失败：<原因>」+ 重试，空态有文案。4 套模板（默认 / 极简 / 运维 / 个人）一键切换；编辑态支持低代码拖拽排序（HTML5 DnD，按指针落在目标前/后半段算插入位；键盘等价「上移 / 下移」）、右下角把手缩放（吸附允许的列跨、按行高换算并 clamp 到该 widget 的 min/max）、删除（便签/链接有内容时二次确认）、内联属性编辑（条数 / 便签正文 / 链接列表）、「添加组件」面板、「撤销」回上次保存的快照；不引新依赖。**布局持久化** `GET/PUT /api/home/layout`（每用户一份，kv `home_layout:<uid>`，token 通道 `global`；服务端校验 type 白名单 / w∈{3,4,6,8,12} / h∈1..4 / id 唯一 / ≤24 项 / ≤64KB，bool 不混过 int 校验，非法 400 不落库；路径不走 `/api/settings/`——该前缀整体属管理面，普通用户 403）。「保存布局」显式落库；有未保存改动离开首页（rail 再点 / 管理页 / 组织页 / 定时页 / 侧栏点会话）先问一句，取消留在首页。对赌 `tests/test_home_layout.py` 4 例（匿名 401 / 回读与缺省补齐 / 按 uid 隔离与 token 通道 / 非法 400 且不落库）+ e2e `test_browser_home.py` 2 例（rail 顺序与入口 / 缺省模板 ≥5 widget / 添加便签→写字→上移→保存→刷新仍在 / 三视口零横向溢出无 pageerror / 再点收起；未保存改动离开守卫取消留在首页 + 撤销）。
- **修：侧栏搜索框触发浏览器密码自动填充**（用户 12-19 15:1x 报障）。旧注释假设「Chrome 把 `type=search` 排除在用户名候选外」不成立：Chromium 把 search 也算文本类输入，登录后登录门已卸载、页面只剩它一个文本类输入 → 被当成「仅用户名表单」，站点有已存凭据时聚焦就弹账号/密码建议；`autocomplete="off"` 对密码管理器无效是 Chromium 既定策略（iOS Safari 同理）。三层修：①搜索框前放不可见、不可聚焦的诱饵登录表单（一对 `username` / `current-password`，不用 `display:none` / `readonly`——解析器会忽略），凭据绑定进它；②搜索框挂载时 `readOnly`、pointerdown（先于 focus，iOS 上 readOnly 不弹键盘所以要提前翻）摘掉，补 `inputMode="search"` / `autoCapitalize="off"` / `role="searchbox"` 等语义；③第三方密码管理器忽略属性（LastPass / 1Password / Bitwarden）。e2e 断言诱饵表单在位、autocomplete 正确、不可聚焦不可见、搜索框挂载 readOnly 点进可输入；真机效果由用户在桌面 Chrome + iPhone Safari 确认。
- **安全：`/api/stats` 补入管理读面**（首页「成本概览」widget 上线前复核发现）：按属主 / 模型 / Top 会话聚合的平台级成本与用量，普通 cookie 用户此前可直接读（横向信息泄露面，与「属主隔离」承诺相悖；管理页 CostPanel 是唯一既有调用点）。读面分级对 GET 生效、token 双头通道语义不变；对赌 `tests/test_w0_security.py` 读面矩阵 +2 路径（撤修复 403 红 → 修后绿）。

## [0.9.11] - 2026-12-19

> 本版主体是 2026-12-18/19 夜间 QA 批（另一会话按 140/140 页面矩阵 + P2/P3 走查产出，组合预演树上 ruff/tsc/build 与全量 pytest 过）的合入，外加合并时复核出的两处修复。生产现只有一个 admin 账号，下面「越权」各项对现网无实际暴露面，属多用户上线前的收口。

- **安全：裸 id 端点属主门收口（六处 high 级越权，LB-048/049/052/053/054/055）**。产物 / 审批 / 消息 / 回合 / 项目 / 分类的 id 都是自增整数，此前普通用户按 id 枚举即可：下载与预览他人产物、读他人审批的 sid/summary（LB-048/049）；置顶他人产物且响应回传其 sid（LB-052）；停止他人回合、撤回 / 删除 / 编辑他人消息——撤回的 409「运行中」排在存在性检查之前，还能凭状态码分辨他人回合是否存在（LB-053）；恢复他人已归档项目（LB-054）；改名 / 删除他人或无主分类（LB-055）。修：全部过属主门单点，**非属主与「id 不存在」同一句 404**（不泄存在性 / 会话 id）；admin 与 token 通道照旧；认证先于属主门（匿名 401）。对赌 `tests/test_owner_gate_artifacts_approvals.py` 7 例（五通道矩阵 + 越权不落地 + 守卫反转；LB-048/049 撤修复 3 红→绿，LB-052~055 撤修复 4 红→绿），e2e 多用户隔离链路摘掉两个 xfail 钉。
- **修：备份「完整」却不含主库（LB-025）**。库自 v0.9.2 改名 `helmopc.db` 后，备份模块仍写死 `var/loadn.db`：`run` 见源文件不存在即静默跳过且不计 errors，`verify` 报「缺主 DB」，`restore` 不回滚 DB。修：主库路径按 config 规则解析（`helmopc.db` > 旧名 `loadn.db` > 缺省），run / verify / restore / WAL 活库检测四处同源；恢复写回数据根里 config 会选中的那个名字（备份件是旧名而数据根已改名时不致恢复静默失效）。
- **修：全新安装的备份 verify 永远红**（合并时复核 LB-025 后暴露）。全新数据根没有 `config.yaml` / `vault.enc`，`run` 对缺失源文件静默跳过，`verify` 却按关键文件清单逐个要求存在 → 备份本身完整却固定报「缺 config.yaml / 缺 var/vault.enc」。修：`run` 把备份时缺失的关键文件记进 `manifest.absent_files`，`verify` 据此放行；旧 manifest（无此键）按原规则，备份后真丢的文件仍报缺。对赌 `tests/test_backup.py` +2（含否定路径），e2e 备份→验证→恢复链路摘掉两处 xfail 钉。
- **修：加载失败不再伪装成空态或静默**（夜间 QA 逐页实测的十余处）。会话列表接口失败时侧栏显示「暂无任务」且新建任务静默失效、台账页请求未返回即显示空态（LB-027/020）；会话详情 500 后聊天流空白、右栏「还没有产物」、只剩一条未处理拒绝（LB-013）；右栏文件树 / 记忆 / 快照 / 外联 / 资源失败整块空白或落空态（LB-030~033）；安全页主姿态与出口管控 / 审计账本子 tab 失败永驻「加载中…」或伪装空态（LB-019/022/023/029）；模板库 / 记忆 / Webhook 列表错误态（LB-034~036）。统一口径：非 401 失败显示「<模块>加载失败：<原因>」+「重试」，401 交登录门；匿名态首屏不再有未捕获的 401 pageerror（LB-014）。
- **修：上传后文件树最多 5 秒不显示新文件（LB-005）**——上传只发 SSE 不失效树缓存（`/tree` 有 5s TTL），前端收到事件立刻刷新拿回的还是旧树；改为与新建 / 改名 / 删除同一写面（先失效缓存再发事件）。
- **修：亮色主题与可达性**——次级文字 `--text-dim` 压在凹陷底上只有 4.34:1，技能卡时间戳 / 台账状态列等成片不达 AA，降一档到 6.9~7.6:1（LB-002）；登录门 / 首装向导错误红字写死暗色值，亮色下 3.91:1，改走 `--danger` 令牌（LB-015）；属性面板「模型参数」行有覆盖值时 ↺ 恢复键被顶出面板（LB-001）。
- **修：管理页与日历**——`#/admin/routines`、`#/admin/system` 新开 / 刷新落到「技能」tab（LB-006/008）；系统页备份清单时间、上次任务 chip、Webhook「最近触发」把 UTC 串当本地时间显示（差 8 小时），统一走浏览器本地时间（LB-018/026）；日历翻月后无选中格、条目区停在翻月前的日期（LB-028）；任务管理页移动端首屏 CLS 0.14→0.0004（LB-046）；Webhook「探测 getMe」按钮外观、模板卡底部折行、构建时间显示（LB-037/040/041）。
- **修：桌面资产链 `rootfs-arm64` 作业在 CI 上拉 binfmt 镜像失败**（v0.9.10 实证：desktop run 50444469228 的「arm64 资产链」步骤 11 秒即红、docker exit 125 → macos 作业被跳过 → Release v0.9.10 只挂 msi、缺 dmg）。根因：`build-rootfs-arm64.sh` 的 binfmt 镜像缺省写死 daocloud 镜像站（为境内本地构建选的加速址），镜像站在 GitHub runner 上不稳定。修：带超时的候选链——`BINFMT_IMAGE`（本地显式指镜像站）> Docker Hub `tonistiigi/binfmt` > 镜像站，逐个先 pull 再装，失败换下一个并打印该候选的报错末两行；全部不可用才 ABORT。v0.9.10 的 dmg 缺口随本版闭合。
- **测试**：e2e_ui 新增六条集成链路（定时触发导出 / 审批流 / 分享链接；Webhook 触发→会话、归档恢复；备份→验证→恢复；跨 5 模块长链路；多用户隔离端到端）与「重试恢复只由点击触发」的对赌加固；`test_lb038` 的「自动续跑」断言补 `.ar-label` 隐藏检查（此前在窄屏只留 ⟳ 的样式下是空真）。两例「负载下必现」的测试竞态（本版首轮 CI `webui` 红的唯一失败 + 本地全量红）：①右栏 401 用例用坐标点击切 tab，而登录门随每次 401 开又合（`on401 → setOpen(true) → probe 探到已登录 → setOpen(false)`），`force=True` 只跳过命中检查并不穿透遮罩 → 点到正开着的门上、属性 tab 没切、面板不渲染 → 改 DOM 级 `el.click()`（`/api/auth/status` 注 1.5s 延迟的负路径确定性复现：坐标必败、DOM 必过）；②收养监督用例起监督前没等子进程真正 exec——`create_subprocess_exec` 返回时 `/proc/<pid>/environ` 可能仍是父进程的（64 核忙等下 150 次 6 次），`pid_alive_for_turn` 首判误判死、循环零次、结果行没人听 → 改「等到判活为真再起监督」。产品代码不变。

## [0.9.10] - 2026-12-19

- **修：移动端（≤600px）会话页横向溢出**（用户 iPhone 390pt 截图：插话卡正文比卡片宽、整列消息列表出现横向滚动、顶栏「自动续跑 / 工作区」与唤醒徽章折成多行）。根因：`.steer-text` 是 flex 行的子项且无 `min-width:0`，`white-space:pre-wrap` + `overflow-wrap:break-word` 不影响 min-content——正文里 55 字符无断点串（`HELMOPC_WEBUI_HOME/HELMOPC_SKILLS_EXTRA/HELMOPC_STEALTH`）把它撑到 498px。修：`.steer-text` / `.msg.user .bubble` / `.todo` 文本加 `min-width:0` + `overflow-wrap:anywhere`（长串在卡内断开）；`.chat-stream` 加 `overflow-x:hidden` 兜底；窄屏顶栏按钮与徽章 `nowrap` + `flex:none`，自动续跑按钮只留 ⟳ 图标（开关态看配色，加 `aria-label`），标题区自己省略。对赌 `tests/e2e_ui/test_browser.py::test_browser_mobile_long_steer_no_horizontal_overflow`（撤修复红：横滚 172px / 按钮 50px / 徽章 44px）。
- **v0.9.9 收尾事实**（只读核对）：desktop run 50369352502 success——`rootfs-arm64` 首跑 ✓（14 分钟）、macos ✓，Release v0.9.9 **dmg + msi 两资产**（dmg 首次为真 arm64 资产；guest 引导阻塞未解，仍实验性）；官网 v24 同步到 v0.9.9。

## [0.9.9] - 2026-12-19

- **桌面资产链**：修正 `rootfs-arm64` 作业里 `actions/upload-artifact` 的钉版 SHA（v0.9.8 的 desktop run 因此 2 秒红、macos skipped、Release 无 dmg）；其余同 v0.9.8。

## [0.9.8] - 2026-12-19

> **桌面版 macOS 线首次真机验证（Apple Silicon，macOS 27.2.1）暴露三处问题，本版修两处、第三处登记为阻塞项。**
- **修：随包 `vfkit` 没有可执行位**——Tauri 把 resources 打进 .app 时不保留 x 位（`vm-assets/vfkit` 0644），壳 spawn 直接 `Permission denied (os error 13)`、引导页落 Error。现在置备时把 vfkit 复制到数据目录工作副本并加执行位，`start` 前幂等补齐（老安装不必重做 8.6GB ext4），`vfkit_bin` 优先工作副本；报错带实际路径。对赌 `loadn-shell-core` +3（macOS-only 模块，Mac 上 `cargo test` 6 passed）。
- **修：mac 资产是 amd64**——CI 只构建 amd64 rootfs，macos 作业从同一份 `vm-assets` 裁剪，随包 `vmlinuz` 是 `6.1.0-59-cloud-amd64` bzImage，Apple Silicon（VZ 不能跨架构）根本不可引导。新增 `rootfs-arm64` 作业（binfmt → aarch64 payload → buildx → 未压缩 arm64 Image → ext4 → vfkit/SHA256SUMS，脚本 `desktop/image/build-rootfs-arm64.sh`），macos 作业改用 `vm-assets-arm64` 并加「内核必须 ARM64 Image」门；`Dockerfile.rootfs-arm64` 与 amd64 版逐行同步（补 10-14 真机修的 vsock 模块自动加载 + guest HTTP vsock 桥，此前漏同步）。
- **未解（阻塞，KNOWN-ISSUES）**：换成 arm64 资产后 VZ 报 VM Running、vfkit 日志「Exposing vsock port 8792 … (listening)」，但 vsock 的 unix socket 文件不出现、vfkit 20 秒只用 0.04s CPU、串口（`virtio-serial,logFilePath=`）连 `earlycon` 都零输出——guest 内核在这台 macOS 27.2.1 + vfkit 0.6.4（最新，2026-07）上没有执行。复现命令见 KNOWN-ISSUES。
- 官网 v23/v24 同步。
- **v0.9.8 的 desktop run 教训**：新作业 `rootfs-arm64` 的 `actions/upload-artifact` 钉的 SHA 抄错一位（`…cd4` 应为 `…cd9`），作业 2 秒在 Set up job 红、macos 被 skip、Release 只挂了 msi——v0.9.9 修正后重跑。

## [0.9.7] - 2026-12-19

> 随版生效：**左侧列表的分类标签**（用户「所有加入了分组的任务，在左侧列表里，要展示分组标签」）——任务行标题后带一枚分类胶囊（图标 + 名称，与左轨分类空间同源渲染）：「最近」时间线、置顶、收藏、归档与搜索结果里常显，分类自身空间里不重复；点胶囊直接切到该分类空间。分类被删后后端连坐清 `category_id`，行上标签随之消失。对赌 `tests/e2e_ui/test_browser.py::test_browser_session_row_shows_category_chip`（最近空间有标签 → 点切空间 → 自身空间无 → 搜索结果有）。

- **运维：`release gc` 三处修正**（2026-12-19 生产清理实证）：①`--keep` 语义此前反了——`_list_releases` 升序而实现切的是 `deletable[keep:]`，留下的竟是最旧的几个、删掉的是较新的回滚候选（生产 keep=4 会删 v0.9.2–v0.9.4 而留 v0.9.0/v0.9.1）；现在非保护项里保留最新的。②新增 `--include-legacy`：v0.8.0 及更早的旧布局目录（只有 `loadn_webui/ops.py`）对 upgrade/rollback 不可见，默认 gc 也看不见——生产 148 个目录里 140 个清不到；纳入候选后仍受 current/previous/进程引用保护。③新增 `--dry-run`（只列清单与体积）；单目录 `PermissionError`（root 跑过 CLI 留下的 root 属主 `__pycache__`）改为跳过点名并以非零退出，不再整条中断留下半删目录。对赌 `tests/test_ops.py` +4（方向 / dry-run / 旧布局 / 权限跳过；撤修复 3 例全红）。
- **CI：覆盖率作业 `--cov=loadn` → `--cov=helmopc`**——v0.9.0 深度改名后 `loadn/` 只剩兼容壳，门禁一直没把引擎计入；干净环境实测双包 85.36%（28893 行），门禁 83 不动。
- **文档：品牌调性对齐**（27 文件）——展示名一律 HelmOPC、命令/包名代码体 `helmopc`，`loadn` 只留在曾用名/别名/兼容壳说明与真实代码标识；纠正 14 处失实（PROTOCOL/EXTENDING/CONFIG 引用已改名的 `engines/helmopc.py`、`helmopc_home()`、`helmopc.webui.routers` 等）；README 用例数 2396 / 状态 v0.9.x / 覆盖率 85% 实测；SECURITY 支持版本 0.9.x；CITATION 0.9.6 + 平台定位摘要；`ui/README` 从 Vite 样板文重写；desktop/README、ADR、CoC、issue/PR 模板、CODEOWNERS、config.yaml.example 同步。

## [0.9.6] - 2026-12-18

> 随版生效：**左栏品牌图标铺满磁贴**（用户反馈「希望这里能够把图片充满」）——`.rail-brand img` 由 26×26 居中改为 100% 铺满（`object-fit: cover`），容器去掉渐变底色（图标自带海军蓝磁贴，34×34 圆角遮罩保留）。官网六张特性截图同步重拍（`?v=3`）。无 schema 变更（仍 rev28）。

## [0.9.5] - 2026-12-18

> 随版生效：**图标 URL 加 cache-bust**（`/icons/*.png?v=20251218`：轨道品牌区、欢迎页、`<link rel=icon>`、apple-touch-icon）——v0.9.2 换了金色舵轮图标但 URL 没变，静态图无 `Cache-Control` 走浏览器启发式缓存，老客户端一直看到旧字母图标。无 schema 变更（仍 rev28）。

- **官网截图重拍**：六张特性截图（hero-workbench / chat-workspace / org-page / resource-hub / security-center / skills-page）以新图标 UI 重拍（@2x 3840×2160 → webp q80），`docs/assets` PNG/GIF 同步；官网引用加 `?v=2`。重拍链修正：临时实例要显式 unset 平台注入的 `HELMOPC_WEBUI_HOME`/`HELMOPC_SKILLS_EXTRA`（正式名优先级高于链脚本设的旧名 `LOADN_*`，否则读到生产根撞 serve.lock 退出）。

## [0.9.4] - 2026-12-18

> 随版生效：**引擎 id 改名的数据迁移接线**——v0.9.0 宣称「数据库旧行启动幂等迁移」，但 `db.migrate_engine_ids()` 写了、测了，**从未被启动路径调用**（只有 `engines/__init__` 的注释宣称）；v0.9.3 生产实证 248 行 `sessions.engine` 仍为 `loadn`（只有被打开的会话经 `_align_engine` 惰性切换）。本版起 serve 启动（lifespan）调用它：`sessions.engine` / `engine_override` / `turns.engine` / `scheduled_jobs.engine` 的 `loadn → helmopc`、`engine_session_ids` JSON 键重写（`helmopc` 键已在时保其值）；幂等、失败不阻断启动（读取侧本就归一旧名）。无 schema 变更（仍 rev28）。

- **lifespan 接线 + 对赌**：`app.lifespan` 在 `migrate_legacy_db` 之后调用 `migrate_engine_ids()`，改写行数 >0 时记日志。对赌 +1：独立子进程 + 临时数据根先落一行 `engine='loadn'`，经 `TestClient` 触发 lifespan 后断言已改写为 `helmopc` 且 JSON 键同步（去掉接线即红）。
- **运维**：VPS `workdaddy.cc/share/*` 301 → `helmopc.com`——`sites-enabled/workdaddy.cc` 是普通文件副本而非软链，此前脚本只改了 `sites-available` 那份（nginx -t 通过、reload 成功、生效配置不变）；`nginx_share_migrate.py` 改为两份都改并留时间戳备份。

## [0.9.3] - 2026-12-18

> 随版生效：**DB 文件名改名的 serve 判定修复**（v0.9.2 生产升级实证：服务正常、`helmopc.service` 承载，但 `var/loadn.db` 没有改名——`_invoked_as_serve` 只认 `-m pkg` 字面，而真实 `python -m helmopc_webui serve` 的 `sys.argv` 是 `['<pkg>/helmopc_webui/__main__.py', 'serve']`，解释器吃掉 `-m` 与模块名）。升级到本版后服务首启即改名 `var/loadn.db → helmopc.db`（含 -wal/-shm）。无 schema 变更（仍 rev28）。

- **serve 判定认真实 `python -m` 形态（2026-12-18，v0.9.2 生产迁移升级实证）**：`config._invoked_as_serve` 抽成纯函数 `_argv_is_serve`，认三层——console script 基名 / 包内 `__main__.py`（`<…>/helmopc_webui/__main__.py` 或 `loadn_webui`）/ 显式 `-m pkg`（exec -a、runpy 等手造 argv）；`claude_runner._is_serve_cmd` 同口径（它读 `/proc/<pid>/cmdline` 时本就含 `-m`，本条让它对进程内 `sys.argv` 形态也判 True）；`_is_engine_cmd` 的模块名元组里 `helmopc_webui` 写重、补上 `loadn_webui`（仅 environ 不可读时的回落，无行为变化）。对赌 +3：真解释器跑 `python -m helmopc_webui serve`（桩包打印 `sys.argv`）钉住形态再喂判定函数；真实 `-m` 形态下 `ensure_dirs()` 改名后同进程连接走新库、不再冒出 `loadn.db`。

## [0.9.2] - 2026-12-18

> 随版生效：**老安装 v0.8.0 → v0.9.x 迁移升级的两处过渡期缺陷修复**（v0.9.1 生产升级实证，healthcheck 失败自动回滚、数据完好）——兼容壳支持 `python -m loadn` / `python -m loadn_webui`；任何进程都打开既有数据库文件，`var/loadn.db → helmopc.db` 只在服务首启改名。另：新 logo（金色舵轮 · 海军蓝磁贴）全套图标重制；`helmopc --version` 显示 `engine: helmopc`。无 schema 变更（仍 rev28）。

- **兼容壳 `-m` 执行（2026-12-18，v0.9.1 生产首启即崩）**：生产 unit 的 `ExecStart` 仍是 `python -m loadn_webui serve`，runpy 对 `loadn_webui.__main__` 要先 `loader.get_code()`——`_AliasLoader` 没有 get_code/get_filename 直接 AttributeError，服务起不来、升级被 healthcheck 回滚。修：`get_code` / `get_source` / `get_filename` 转发真模块 loader（`loadn` 与 `loadn_webui` 两壳）；`_is_serve_cmd` 认 `-m loadn_webui serve`。
- **DB 文件名只在 serve 首启改名（2026-12-18，同一次升级实证）**：upgrade CLI 以 root 按 `PATHS["db"]`（新名）打开连接，建出带 schema、0 sessions 的 `var/helmopc.db`；首启改名被「已有数据的库」判定挡住（属主 root 也覆盖不了）——若不是上一条先崩，服务会**静默跑在空库上**。修：`PATHS["db"]` 导入时解析到既有文件（`_resolve_db_path`：helmopc.db 存在 > loadn.db 存在 > helmopc.db）；改名只在 serve 启动路径（`_invoked_as_serve`）做；空库判定含「sessions 表 0 行」；覆盖/改名失败不中断启动（保留旧库继续用）；改名后同步 `PATHS["db"]`。对赌 `tests/test_db_filename_transition.py` 9 条（CLI 不改名不建空库 / serve 改名 / 覆盖误建空库 / 有数据的新库不动 / 新装用新名 / 兼容壳 -m 真跑）。
- **新 logo**：用户钦点母本（金色舵轮 · 深海军蓝圆角磁贴）→ `scripts/gen_icons_helm.py` 重制 PWA/favicon/apple-touch/maskable、桌面 png/ico/icns、README 字标 SVG（明/暗）、官网导航/页脚/favicon、nginx 登录页内嵌图标；官网 v17 更新日志同步（v0.9.2 最新）。

## [0.9.1] - 2026-12-18

> 随版生效：**升级预检修复**——用 v0.9+ 的 ops 代码对「DB 仍是 `var/loadn.db`」的老数据根做升级预检（v0.8.0→v0.9.x 迁移升级、回滚到 v0.8.0 后再升级）不再被「数据根缺 helmopc.db」拦住（老装的 DB 要等目标版首启才改名）；运维包装 `helmopc-ops`/`helm-ops`/`opc-ops`/`loadn-ops` 的 python 调用加 `-P`（不把 cwd 塞进 sys.path）。无 schema 变更（仍 rev28）。

- **升级预检认旧库名 + 包装 `-P`（2026-12-18，v0.9.0 生产迁移升级实证）**：在仓库目录下调用 `helmopc-ops` 时，包装里的 `-c "import helmopc_webui"` 与 `-m helmopc_webui` 被工作树影子命中——v0.8.0 的 venv 跑成了 v0.9.0 的 main 代码，预检写死 `var/helmopc.db` 把迁移升级拦在 preflight。修法：预检 DB 项改走 `db_file()` 双认（新旧文件名），包装四处 python 调用加 `-P`。对赌：ops/别名/init 用例 89 passed；修后对生产数据根只读预检 `problems=[]`。另：v0.8.0 的 `_list_releases()` 只认 `loadn_webui/ops.py`，看不到 v0.9.x 目录——**v0.8.0→v0.9.x 的迁移升级必须由目标版（v0.9.1+）的 venv 代码驱动**：`/opt/helmopc/releases/v0.9.1/.venv/bin/python -P -m helmopc_webui upgrade v0.9.1 --wait-idle 0 --yes`（cwd 不在仓库目录）。
- **桌面链 VM 替身验证认新引擎 id（2026-12-18，v0.9.0 Release 资产=0 的根因）**：`desktop/image/verify-local.sh` 断言 `eng["loadn"]["ok"]`——v0.9.0 起 health 的 engines 以引擎 id `helmopc` 作键，KeyError 让 rootfs 作业「本机全链验证」红、mac/win 跳过、产件门红（immutable 墙修复后的首次 tag push 实战）。改为两代都认（`helmopc` 缺则回落 `loadn`），doctor 过滤加 `helmopc:`，health 契约失败时把现场以 `::error::` 抬进 annotations（job 日志需 admin 才能读）。

## [0.9.0] - 2026-12-18

> 随版生效：**深度改名**——包名 `helmopc` / `helmopc_webui`（`import loadn` / `loadn_webui` 为兼容壳，v1.0 移除）、引擎 id `loadn`→`helmopc`（旧配置键加载期搬迁、DB 旧行启动幂等迁移）、环境变量正式名 `HELMOPC_*`（`LOADN_*` 别名至 v1.0）、新装数据根 `~/.helmopc` / `~/.helmopc-data`（老装自动补软链、不搬数据）、DB 文件 `var/loadn.db`→`helmopc.db`（首启改名）、HTTP 头 `X-Helmopc-Token`、部署根 `/opt/helmopc`（旧根兜底）；回滚到 ≤v0.8.0 前须把 DB 改回旧名（docs/RELEASE.md）。无 schema 变更（仍 rev28）。

- **深度改名：内部不再携带 loadn（2026-12-18，用户「引擎还是叫 loadn……能改的都改」）**：①包名 `loadn`→`helmopc`、`loadn_webui`→`helmopc_webui`（613 文件、约 8800 处引用），保留兼容壳 `loadn`/`loadn_webui`（`sys.modules` 同一对象别名 + 子模块别名 finder，导入即 DeprecationWarning，v1.0 移除）；②环境变量正式名 `HELMOPC_*`（1021 处），别名层反转为旧名 `LOADN_*`→新名同步，会话环境注入旧名镜像（老会话宪法/脚本里的 `$LOADN_CLI` 照常可用）；③引擎 id `loadn`→`helmopc`：注册表/`normalize_engine`/配置键 `engines.helmopc`（旧键 `engines.loadn` 加载期搬迁）/DB 列默认值 + 启动幂等迁移 `migrate_engine_ids`（engine/engine_override/scheduled_jobs/JSON 键）/管理面 PUT 旧名归一/UI 引擎键；④数据根与文件：新装 `~/.helmopc`、`~/.helmopc-data`，老装启动时建 新名→旧名 软链（数据不搬家，新旧路径都有效）；DB 文件 `loadn.db`→`helmopc.db`（`ensure_dirs()` 内改名含 wal/shm，刚被误建的空库会被旧库覆盖）；⑤HTTP 头 `X-Helmopc-Token/Admin`（服务端三名双认）、localStorage `helmopc_token`/`helmopc_sid`（链式读旧键）；⑥部署：`DEPLOY_ROOT` 新根 `/opt/helmopc` 优先旧根兜底、`service_unit()`（`helmopc.service` > `loadn.service`）、包装 `helmopc-ops`/`helm-ops`/`opc-ops`、init 向导生成 `helmopc.service` 与 `engines.helmopc` 模板（旧标记双认）、entry point 组 `helmopc.webui.engines|routers`（旧组仍读）；⑦引擎身份：提示词「你是 HelmOPC」、CC 伪装清扫名单 HelmOPC/helmopc/loadn、自动提交 `HelmOPC(<sid> turn N)` + 署名 `HelmOPC <agent@helmopc.local>`、影子 ref `refs/helmopc/turns/`（undo 兼容旧 `loadn(` 提交）、`helmopc daemon`/`helmopc skills lock`/`helmopc[ast]`/`helmopc[repomap]`；⑧残留清理：宪法模板、init 文案、日志、模块路径注释、文档路径。对赌：别名层新方向/软链迁移/DB 文件名（含空库覆盖）/引擎 id 迁移幂等/argv[0] 判定/架构测试新旧包名都拦。

## [0.8.0] - 2026-12-18

> 随版生效：**项目更名 HelmOPC**（曾用名 loadn）——全新品牌与正式名 HelmOPC；PyPI 分发名 `helmopc`（导入名 `loadn`/`loadn_webui` 到 v1.0 不变）；CLI `helmopc`/`helm`/`opc` 与 `helmopc-web`/`helm-web`/`opc-web`（旧名 alias 保留至 v1.0）；`HELMOPC_*` 环境变量别名层（111 个 `LOADN_*` 零逐处改动）；默认目录新装 `~/.helmopc`、老装不动；进程判定改 argv[0] 基名；桌面 `HelmOPC` / `dev.helmopc.desktop`（新应用）；Release 资产 immutable 墙修复（draft→挂资产→publish）；评审员派单「达到轮次上限」根治；回放/实时渲染同构根治；多分辨率走查修复；截图零真实数据重拍；团队预算滚动窗口（缺省 6000 万 token）；RELEASE.json 记 schema_rev；四例「全量才红」根治；定时突变门真因修复；桌面产件链修复。无 schema 变更（仍 rev28）。

- **品牌升级：正式名 HelmOPC + 全新品牌文案 + CLI 三别名（2026-12-18，用户「全新品牌升级、正式名字改成 HelmOPC、命令行支持 helmopc / helm / opc 三种别名、平滑切换」）**：正式展示名 **HelmOPC**（包名/命令/域名/环境变量仍小写 `helmopc`），散文/标题/UI/文档/官网/桌面/manifest/CITATION 共 98 处改为展示名；旧品牌意象（OldMan/LoadN/天行健/厚德载物/自强不息）全部清零，换成全新定位「一人公司的 AI 团队平台」（标语 *One person. A full crew.* /「一个人，一支团队。」，Helm=你掌舵、OPC=为一人公司而建）；官网 title/meta/h1/hero_sub/motto/页脚与中英 i18n 全部换新，README 中英首段与 Why 重写；会话宪法模板改「HelmOPC 会话宪法」；`--version` 输出 `HelmOPC x.y.z (engine: loadn)`。CLI 别名：引擎 `helmopc`/`helm`/`opc`，平台 `helmopc-web`/`helm-web`/`opc-web`（旧名 `loadn*`/`wd` 保留至 v1.0）；进程判定改按 **argv[0] 基名**（子串「helm」会误中 Kubernetes helm 等）；`helm`/`opc` 在 PATH 上可能撞别的工具，引擎解析 PATH 只认 `helmopc`/`loadn`，短别名只认同 venv 兄弟；新增 `release/helm-ops`/`opc-ops`。残留复查：`workdaddy` 仅余旧库迁移逻辑（保留）；分享域迁 `helmopc.com/share`（旧域 301 待重启后）；`design-proposals/`、`PROGRESS-impl.md` 等为未跟踪本地产物。对赌：别名 scripts/argv[0] 判定/短别名 `-p` 旗标/`resolve_bin` 不取 PATH 上的 helm；存量 serve 判定用例改真实 argv。复盘见仓库外 `artifacts/helmopc-rename-review.md`。

- **项目更名 loadn → helmopc（2026-12-18，用户裁决）**：三层迁移——T1 品牌：README 中英 / docs / 官网 / UI 品牌字串 / 登录页 / logo 字标 / manifest 全部改新名，标语换「一人公司的掌舵人」，外链全部指向 `helmopc/helmopc` 与 `helmopc.com`，加「曾用名 loadn」说明；T2 分发名与别名层（本版随 v0.8.0 发布）：PyPI 分发名 `helmopc`（导入名 `loadn` / `loadn_webui` 到 v1.0 不变），CLI `helmopc` / `helmopc-web`（`loadn*` 保留为 alias），环境变量 `HELMOPC_*` 经别名层同步为 `LOADN_*`（纯函数 `map_env_aliases`，显式旧名优先，111 个变量零逐处改动），默认目录新装 `~/.helmopc` / `~/.helmopc-data`、老装仍用旧名（`resolve_home`：存在即用、不搬数据——326 个会话工作区绝对路径写死），引擎二进制 / serve 进程 / cmdline 判活与 console-script 自举全部认新名（漏改即升级窗口在跑 turn 被判死收尸），桌面 `productName` / `identifier` 改 `helmopc` / `dev.helmopc.desktop`（= 新应用，老版需重装），新增运维包装 `release/helmopc-ops`。T3（v1.0.0）：模块改名、去 alias。对赌 `tests/test_rename_aliases.py` 15 例（别名规则 / 导入即生效 / 目录回落顺序 / 不搬旧数据 / 分发名与 scripts / 包发现不变 / serve 与 cmdline 判活认新名 / `resolve_bin` 新名优先旧名兜底 / 自举覆盖全部 alias）。

- **Release 资产「immutable」墙修复（2026-12-18，v0.7.102 发版实证）**：产件门修好（bef9a2e）后桌面链 rootfs / shell-check / windows / macos 四 job 全绿、dmg/msi 已产出，release job 上传却被「Cannot upload asset to an immutable release」拒——GITHUB_TOKEN 建的 Release 一经 published 即 immutable（v0.7.96–v0.7.102 五个 Release 全是 `immutable=true`、资产 0），而 release.yml 在 tag 推送 11 秒内就把它发了出去，桌面链晚 ~12 分钟。修：release.yml 对 tag push 只建 **draft**（dispatch 补建仍直接 published）；desktop.yml release job 改 `always()`——有产件 `gh release upload --clobber` → `gh release edit --draft=false` 发布（release.yml 没建则补建 draft）→ **最后**过产件门（无 dmg/msi 则红，但 Release 不停在 draft）。两文件 YAML 解析 + 全部 run 块 `bash -n` 通过；真实验证在下一次 tag（v0.7.103）。
- **官网 v14**：更新日志加 0.7.102 行（回放同构 / 轮次上限根治 / 预算滚动窗口 / 官网入仓 + 截图重拍 + 运维门禁），「最新版」口径 v0.7.102；loadn.net 已切换（线上 21 PASS · 0 FAIL，index sha 与仓内一致）。

## [0.7.102] - 2026-12-17

> 随版生效：评审员派单「达到轮次上限」根治（团队完工门不再打在子代理身上 + 五节合规即按交付记账）+ 回放/实时渲染同构根治（用户多轮反馈的「回放样式≠实时」三根因修复 + 浏览器对赌）+ 多分辨率走查修复（11 视口 × 13 页零溢出；390px 台账卡/组织卡钮/团队看板竖排）+ README/官网截图零真实数据重拍 + 官网源入仓 `site/` 与 GitHub Pages 工作流 + 团队预算熔断改滚动窗口（缺省 2000 万→6000 万 token）+ 回滚 schema 门禁生效（RELEASE.json 记 `schema_rev`）+ 四例「全量才红」用例根治 + 定时突变门真因修复 + 桌面产件链修复（v0.7.101 Release 资产为 0 的根因）。无 schema 变更（仍 rev28）。

- **评审员派单「达到轮次上限」根治（2026-12-17，用户「会话 20261027_0009 评审派单 8 次、6 位评审员、只有 1 次落盘——协议/包大小/超时都变过，原因没证实」）**：定因不看通道看账——该会话 `agent_runs` 12 行**全部** `status=error「达到轮次上限 N」`，子会话 transcript 逐事件：评审员按要求 Read+Write 后已发出五节终稿，`loop._completion_gate` 对子会话无排除，`team_gate.evaluate(cwd=lead 工作区)` 读任务单看到评审员**自己的**任务 `doing`（派单即置 doing，设计如此）→ 注入「【团队完工门未过】…不要把 doing 留在交付里」续战；子代理工具集里没有 `TeamTask` 根本无法合规 → 空耗剩余轮次（Glob/Grep 找 tasks.json）→ 撞 `max_turns` → grace call 在「去改 tasks.json」语境下吐出垃圾文本（`'{"cmd":"Read",…}'`）当结果；三行 `handoff_ok=1` 却仍按失败记账（任务单「评审派单失败」→重派计次）。修：①`SessionManager.parent_id`（init 首行恢复，resume/fork 一致），`_completion_gate` 对 `parent_id` 非空的子会话跳过团队门——任务单终态由 lead 收口；②兜底 `team_task.on_result`：`error_max_turns` 且五节交接合规 → 看板按已交付计（工人→review / 评审员→「评审已回传」，不计退回），`dispatches`/`history`/`agent_runs` 仍如实记 `error_max_turns`。对赌：`test_team_gate_skips_subagent_session`（lead 照常把关 / 子会话终稿即放行 / resume 恢复 parent）、`test_on_result_max_turns_with_valid_handoff_counts_as_delivered`（修前红）。教训：把 `max_turns` 50→4 一路下调是反向操作（催办至少多吃 1 轮）。
- **回放/实时渲染同构根治（2026-12-17，用户多轮反馈「回放历史消息的样式和实时的不一样」）**：真浏览器同一 turn 双路径抓帧（`work/rp`：live 逐阶段 → turn_done 300ms 后 resync 回放 → 重载）逐项比 rect/计算样式定谳三处结构差异——①`.replay` 容器**零 CSS 规则**：live 过程项是 `.msg.assistant.live`（flex column, gap 10px）的直接子项，回放过程项却包在裸 `div.replay` 里按 block 排布，父级 gap 丢失——同一组 13 项 live 相邻间距 14–18px、回放只剩 4px，整条消息 1419.8→1260.8px，切换瞬间「缩一截」+ 滚动跳位；②相邻主控正文块 live 由 `appendText(delta)` 合并成一张 `.md`，回放按块各起一张——两张正文卡 0px 贴合（引擎 `at.texts` 本就以 `\n\n` 拼成一条 content）；③任务目录浮层宽屏默认展开，208px 面板永久盖住聊天区右上（首条消息/工具卡右半被遮），≡ 钮绝对定位 `top:46px` 又压住第一行。修：`.msg.assistant .replay` 同构 flex+gap；回放 `mergeAdjacentText` 与 live `appendText` 对正文相邻整块同样合并（空行相接）；目录默认收起（用户点开后记忆），≡ 钮收进 tab 行与 tab 底对齐、面板绝对定位挂在钮下。验证：修后双路径差分 12/12 项间距/高度/宽度全等（仅剩设计内的「思考中…」与 `.live` 标识）；新增浏览器对赌 `tests/e2e_ui/test_replay_parity_live.py`（live/回放/重载三态：种类序列一致、相邻正文合并为一张卡、相邻项间距 ≥ 父级 gap、各项高度一致；修前红=live 三张正文卡）。
- **多分辨率视觉走查与修复（2026-12-17，用户「基于各种常见分辨率做视觉走查，消除明显的视觉问题」）**：11 视口（1920×1080 / 1680×1050 / 1536×864 / 1440×900 / 1366×768 / 1280×800 / 1280×720 / 1024×768 / 768×1024 / 390×844 / 360×800）× 13 页（会话/组织/管理中心 11 tab）程序化几何审计（横向溢出 / 同容器兄弟重叠 / 贴边 / <24px 点击目标 / <11px 字号 / 文本截断 / 子元素溢出父容器）共 143 组：**零横向溢出**；真问题三处已修——①台账/记忆列表的 `hub-card.slim` 在 390px 把头/标题/脚三段挤在一行（标题竖排、「查看会话」逐字折行、脚部溢出卡外 41px）→ ≤700px 改为换行、标题与脚部各占整行；②组织架构员工卡的岗位记忆/任务记录钮只有 18×18 → `.icon-btn` 在 org 卡内 24px 下限；③右栏团队看板六列横滚在 320px 里读不出任何一列 → `.team-board` 加 `container-type` + `@container (max-width:520px)` 竖排分组——顺带抓出根因：flex 子项 `min-width:auto` 被六列撑到 760px 溢出右栏、容器查询因此不命中（`min-width:0`），以及 `@container` 规则写在被覆盖规则之前同特异性必输（选择器加 `.team-board` 前缀）；看板两处开发腔 hint 文案改人话。报告 `artifacts/visual-walkthrough-2026-12-17.md`。
- **README/官网截图全部零真实数据重拍（2026-12-17，用户「之前的一些截图表现不好，VLM 看一下对不好的图重新截图」）**：逐张目视定谳——11-06 批 13 张是对**生产实例真实会话**裁掉侧栏拍的：侧栏被裁成半截文字、任务目录浮层盖住正文、登录胶囊叠在产物卡上、内容是用户私人项目（文案/产物名外泄到公开 README）。重拍：临时实例 + 零真实数据铺底（2 项目 / 7 会话含完整过程块·插话·规划卡·子任务 / 8 产物 / 成本 / 18 员工 / 4 定时 / 5 团队任务单），15 张统一 1920×1080 视口 @2x=3840×2160，每张目视复核（合成 Lighthouse 图替掉「截图套截图」、预览用 md 加厚、定时任务挪离主角会话）；新增 `team-board.png`/`calendar.png`，README 双语功能巡览补「团队面板/日历」两行。两张 GIF（`demo-*.gif`）同样来自生产会话，已对 seed 数据连拍重录（760 宽、去重静止帧）。
- **官网 v13 + GitHub Pages 源入仓（2026-12-17）**：官网源收口到仓内 `site/`（单文件 `index.html` + `assets/*.webp` 自新截图重制 + `media/`），loadn.net 与 GitHub Pages 从同一份文件发布；新增 `.github/workflows/pages.yml`（`main` 上 `site/**` 变更或手动触发，三 action 钉 SHA，权限只有 `pages: write` + `id-token: write`）。官网同步 v0.7.101 口径（新增 0.7.99/0.7.100/0.7.101 三行更新日志 + 中英 i18n 10 键）已部署 loadn.net，线上校验 21 项 PASS · 0 FAIL（评审 T17 更正：此前把 RESULT 行也数进去写成 22/22）；v0.7.101 行的预算缺省按 tag 事实写 80 次 / 2000 万 token / 16 小时（评审 T16 更正：6000 万是 main 未发版的 1d93c18，不在 v0.7.101 内）；**Pages 首次启用需仓库 admin 在 Settings → Pages 选 GitHub Actions**（vault 里的 fine-grained token 被 loadn-ai 组织「有效期 >366 天禁用」策略 403）。`docs/RELEASE.md` 补「官网与 GitHub Pages」两条部署路径；README 双语文档表补 `site/` 行与官网链接。
- **回滚 schema 门禁生效（2026-12-17，loadn 自检遗留缺陷核对）**：`release build` 此前从不往 RELEASE.json 写 `schema_rev`，而 `_schema_gate` 只在 DB 与目标**都有**时比对——对每个现行 release 都走「缺省视为同版」分支，门禁形同虚设（KNOWN-ISSUES 挂了很久的「待观察」）。现 build 收尾的 `_release_info` 静态读构建树 `loadn_webui/db.py` 的 `SCHEMA_REV`（AST，不 import）记进 RELEASE.json；读不到不记并在 build 输出提示（不让发版因此失败）。回滚到旧版 build（无 `schema_rev`）的 release 时门禁仍不比对，但 `rollback` 打一行 ℹ️「门禁无法比对」——不再与有记录的版本走同一分支静默放行。对赌：`tree_schema_rev` 只认顶层整数赋值（docstring/注释/函数内同名/注解赋值/语法错各一路）、仓内常量改名即红、`_release_info` 记/不记两路、旧 release 回滚提示。
- **四例「全量才红」用例根治（2026-12-17，KNOWN-ISSUES 待观察条目清账）**：①`test_scheduler` 的 `tick() == N` 精确断言——`Scheduler.tick()` 返回**全共享库**本轮触发数，别的用例留下的到期 job 一并触发（CI webui job 偶发 `assert 2 == 1`）→ `tests/conftest.py` autouse 收尾把遗留的非系统 active job 置 paused（库不存在零开销，系统心跳不动）；②`test_adoption::test_serial_gate_blocks_new_turns` 在 cancel worker 前先 `_wait_adoptable`（running 在 spawn 之前置位，高负载下 cancel 落在 pid=None 窗口 → `adopted=[]`）；③`test_perf_maint` 的 VACUUM 瘦身断言改比 `PRAGMA page_count` 回收量（WAL 模式下主文件要等 checkpoint 完成才缩，有读者占着快照时 CI 偶发红），字节数断言只在 TRUNCATE checkpoint 跑完时执行；④`test_activity` 分页用例带 `sid` 过滤把结果集闭在本会话（不过滤时更早用例的后台 turn 在两次分页请求之间插新行 → offset 漂移、两页重叠）。
- **定时突变门真因修复（2026-12-17，loadn 自检遗留缺陷核对）**：周一 schedule 的 `mutation` job 自 2026-09-26 引入起 **11/11 红、从未产出过一份报告**——`scripts/mutate.py` 缺省解释器硬指向 `.venv/bin/python`，而 CI 没有 .venv（setup-python 直装）、workflow 也没传 `LOADN_MUT_PY`：首个基线就 FileNotFoundError，被步骤里的 `|| true` 吞掉，下限门读不到报告后 exit 1，annotations 只露「Process completed with exit code 1」（定因证据：两次定时 run 的该 job 都只跑了 16–20 秒）。此前两次误诊（「杀伤率不达标」「4 文件基线红→无结果」=本机会话环境假红）作废。修：①`resolve_interpreter()`（LOADN_MUT_PY > 仓内 .venv > `sys.executable`）；②`run_tests` 解释器启动失败回 rc=-2 并中止扫描；③门禁先判「报告缺失」再逐文件，结论走 `::notice`/`::error`（匿名 API 可读，不再靠登录看日志）；④job 超时 30→45 分钟（此前从未真跑过）。对赌 `tests/test_mutate_tool.py` 5 例（无 .venv 真起 pytest 子进程；从 ci.yml 抽出门禁脚本实跑「报告缺失 / 全过 / 低于下限 / 无结果」四种裁决）。**首跑真扫描=12-21 周一定时 run**，结果以 annotations 为准。

- **团队预算熔断口径修复（2026-12-17，用户「别的任务还总是被预算卡」）**：`used_*` 此前按会话**终身**累计 `agent_runs`——`max_hours=16` 名不副实，长寿会话迟早永久熔断（实证：一会话 7 次派单 31.4M token 即卡死，只能改配置解锁）。现改为**滚动窗口，窗长 = `max_hours`**（只累计最近 N 小时内启动的派单；`max_hours=0` 不限时仍终身累计），回传头尾缀「（近 Nh 滚动窗口）」；缺省 token 上限 2000 万→6000 万（一个重审查会话一天就能到 31M）；两代旧缺省（40/4M/8、80/20M/16）升级时一次性抬到新缺省，用户改过的不动。对赌：窗口内/外派单计数、评审态不受窗口影响、v2 旧缺省迁移。

- **桌面产件链修复（2026-12-17 开源项目自检；v0.7.101 Release 资产为 0 的根因）**：`desktop/shell` 是 cargo 工作区根，产物落在 `desktop/shell/target/<triple>/release/bundle/`，此前产件门与上传都盯 `src-tauri/target/`——干净检出里壳编成功产件也永远「不在位」（mac「无 bundle 目录」同因）。产件门改为仓内脚本 `desktop/image/bundle-gate.sh`（显式关 `-e`/pipefail：此前失败分支里 grep 无命中即被杀，诊断从未到达 annotations），产件门红时也把 `build.log` 上传为 artifact；三份 desktop workflow 声明最小 `permissions: contents: read`；全仓 `actions/checkout` v4→v7（Node 20 弃用告警）。
- **文档**：`docs/CONFIG.md` 补 18 个源码读取但未记录的环境变量（用户面 `LOADN_LANG`/`LOADN_SEARCH_*`/`LOADN_VAULT_KEY`/`LOADN_DEPLOY_ROOT`/`LOADN_OPENCODE_BIN`/`LOADN_LSP_SERVERS`/`LOADN_CACHE_WARM*`/`LOADN_BROWSER_SID`/`ANTHROPIC_API_KEY`；开发/测试用 cassette/fake/`LOADN_TEST_NO_SCHEDULER`/evals 旋钮）。
- **测试夹具**：`tests/e2e/cli_e2e.py`、`tui_e2e.py` 去掉作者机器路径——fake 控制目录缺省指向仓内 `tests/fixtures/fake_cli_e2e/`（`LOADN_E2E_FAKE_DIR`/`LOADN_E2E_BIN` 可覆盖），`pexpect` 进 dev extras。

## [0.7.101] - 2026-12-17

> 随版生效：团队多任务流程修复批（评审 P1×6/P2×10）、团队预算熔断可配+缺省上调（schema rev28：agent_runs 幂等键含子会话，升级时自动重建表）、改进清单 P0 批（后台任务持引用 / canary·admit 不再静默 / dependabot 10 PR 合入 + npm audit 门 / 突变脚本加固）。

- **团队多任务流程与逻辑修复（2026-12-16，用户「全面测试多任务的流程和逻辑，看整体和细节设计是否合理」→ 评审 P1×6/P2×10 →「全部修复」）**：
  - **派发账幂等键含子会话（schema rev28，旧库重建 `agent_runs` 表，列不变）**：`UNIQUE(session_id, turn_id, prompt_hash, sub_session_id)`
    ——同一 turn 同 prompt 的不同派单（双评审同 prompt / 失败后同 prompt 重试）此前被合并成一行（参与者「不全」、用量少记、关联派单丢）；
    在跑行 `ended_at=NULL`（甘特在跑条延伸、日历不再显示固定时长）；启动期把重启时仍在跑的行标 `stopped`（组织树「出勤中」不再永久亮）。
  - **任务单状态机不变量「doing ⇔ 此刻有派单在跑」**：超时/失败/契约未过 → `todo`（此前停留 doing，看板显示进行中却无人出勤）；
    评审岗派单（任务在 review/done/failed）不改被评任务状态，评审「阻塞」→ 被评任务回 `todo` 重做（此前打成 blocked=等外部输入，语义错位）；
    `team_task` 不在任务单或任务已终态 → `ToolError` 派单不发出（此前静默脱钩，看板「关联派单」永远空、lead 不知情）。
  - **重做计次封口**：`retries` 此前只在 lead 显式 `update doing` 时 +1——评审后直接重派 / 契约未过重派 / 失败重派都不计，
    「累计 3 次失败升级用户」可被绕过；现重派路径统一计次（工人报阻塞后重派不计；`update` 置 doing 后重派不双计），达上限 `ToolError`。
  - **日历**：按本地日期归日（turns/messages/artifacts=UTC 带时区、agent_runs=引擎本地时区，此前按字符串前 10 位切片，
    本地 00:00–08:00 的轮次与它的派单落在两天）；`from`/`to` 补 `Query(alias="from")`——此前参数名 `frm` 无 alias，
    前端翻月传的 `from` 一直被忽略（历史月份永远空白）；条目时间按本地时区显示并按时刻排序；开着时每 60s 刷新。
  - **看板**：接力顺序改拓扑排序（原比较器非全序：id 非拓扑编号/语义 id 时 202/240 种输入顺序违背依赖）；「全部成功」排除契约未过；
    任务卡派单 chip 对契约未过显式「⚠ 契约未过」；评审态看时效（评审成功派发须不早于最后一个工人派单——评审后又有修复派单须复审，
    此前一旦派过评审永久放行）；`/api/team/tasks` 兼容列表形态 tasks.json（此前 500）；`TeamTask create/update` 负责人不在员工清单即提示；
    依赖未 done 的派单在结果尾附提示（不硬拦）；团队 tab 开着时右栏角标改读看板轮询（不再双请求）；
    窄栏布局（h4 长 hint 改块级、头部 chip/日历标题 nowrap、看板列细滚动条）。
- **改进清单 P0 批（2026-12-17，用户「开工呗」；清单见 `artifacts/loadn-improvement-backlog.md`）**：
  - **P0-1 后台任务持引用**：`engine.py` 6 处 fire-and-forget（titlegen/子任务打标/摘要回填 + 重启恢复 adopt/replay/salvage）
    改走 `Engine._spawn`（持引用集合、异常 warning、完成移出）——不持引用的 task 可能被 GC 中途回收，重启恢复三路径最不能丢。
  - **P0-2 安全面不再静默**：canary 外渗检测不可用（fail-open 是有意的）首次 warning+审计 `canary_error`、之后 debug；
    审批 executed 后 `truststore.admit` 失败记 warning+审计 `approval_admit_failed`。
  - **P0-3 预览 iframe**：核实 HTML/md iframe 本就带 `sandbox`（不给 same-origin）、PDF 为 `application/pdf` blob——
    审查点名不成立，改以对赌锁不变量（新增 iframe 必须带 sandbox 或仍是 PDF blob）。
  - **P0-4 依赖面**：dependabot 10 个 PR（10-11 起全未合）全部合入——fastapi≥0.143/textual≥8.2.8/pillow≥12.3/pytest-asyncio≥1.4/
    python-multipart≥0.0.32 下限 + setup-python@v7/setup-node@v7/upload-artifact@v7/download-artifact@v8/gh-release@v3
    （全仓 workflows 统一）；`npm audit fix` 清 dompurify/source-map-js/vite 3 high；CI 两个 ui job 加 `npm audit --audit-level=high` 门。
  - **P0-5 定时 CI 突变门（周一 audit job 连红 11 周）定因**：门槛把「基线红→跳过文件→无结果」与「杀伤率低于下限」混成同一种红；
    `scripts/mutate.py` 基线红时打印映射测试的 FAILED 行定因；**加固**：目标源文件脏树拒跑、SIGTERM/SIGINT/atexit 兜底还原、
    收尾复核零变更——13c28ee 事故：后台扫描被掐后变异体留在工作树，`git add -A` 把突变的 compactor.py 提交推走（1f27b41 已撤回）。
  - **P0-6 desktop 产件门诊断重排**：build.log 尾行最前、去 ANSI、error 词边界、只抬前 10 行进 annotations（v0.7.100 实证
    只看到 thiserror 噪音，WiX「created file symlink」exit 2 / mac 无 bundle 目录的上下文被截）；根因待下次 tag 的证据。
  - 对赌：`tests/test_p0_backlog_fixes.py` 5 例（持引用/失败日志/caney fail-open 可见/admit 失败分支/iframe 不变量）。
- **团队预算熔断可配 + 缺省上调（2026-12-17，用户：「预算熔断怎么回事，ui 的设置有地方吗？先给我调整」）**：
  一轮三路只读审查子代理吃掉 9M token，`team_budget` 400 万的缺省当场熔断，完工门要求的评审派单被拒——
  两门互锁。①设置面：管理中心 → 设置 → 收敛度卡片 team 行新增派单/token（百万）/小时三个输入（此前 UI
  无此设置，只能手改 registry.yaml），`PUT /api/settings/convergence` 认 `team_budget`、快照透出、reset 写回
  缺省（其他角色弹掉）；②缺省单一真源 `profile.TEAM_BUDGET_DEFAULT`（80 / 2000 万 / 16h），
  `opc_bootstrap` 种子与补丁、仓库 `profiles/registry.yaml` 均由它生成；0=不限。
  对赌：`test_settings_admin::test_put_convergence_team_budget`、`test_opc_bootstrap` 种子一致性、e2e
  `test_settings_budget.py`（修正：首版经 symlink 写穿仓库 registry.yaml，29c5fc0 带入了 48M——本次回到缺省 20M，用例加快照/还原）。
  - 对赌：`tests/test_team_flow_fixes.py` 21 例（幂等键/rev28 迁移/状态机各分支/计次封口/评审时效/日历时区与 from-to/孤儿清理）
    + `tests/e2e_ui/test_team_board.py` 浏览器对赌（名单/甘特/关联派单/拓扑接力/日历本地时间有序/五 tab 单行）；
    `test_team_review.py` 两处断言随契约更新；突变映射补 `team.py/routes/org/db/app/subagent → test_team_flow_fixes`。

## [0.7.100] - 2026-12-16

- **多智能体协作展示与执行机制（2026-12-16，用户：「team 模式对数字员工可视化很差……不能清晰感知谁参与、做了什么；
  Task 调用的 Agent 不全；要日历；产物 tab 折行」）**：
  - **根因两处**：AgentChips 只渲染焦点轮的 agent（跨轮参与者消失）→「不全」；`.tab { flex:1 }` 无 nowrap →「产物 (3/97)」折行。
  - **派单↔任务单联动机制**：`Task` 新增 `team_task` 参数——派单即把任务置 doing，回传按结果自动落 review（成功+契约过）/
    blocked（首行「阻塞：」或阻塞不在首行）/ doing（契约未过，待退回）/ note 记「派单失败：<status>」；`subagent_end` 与
    `agent_runs.team_task`（schema rev27）带任务 id；`profiles/team.md` 改为「TeamTask 登记 + Task 必传 team_task」。
  - **员工身份修正**：点名员工同轮再次派发不再加「·N」后缀（身份唯一键本就是 turn+sub_N；后缀把「周砚·2」拆成另一个人）。
  - **团队 tab 重做为协作总览**：① 参与者（agent_runs 真源 ∪ 任务单负责人：派单数/成败/累计耗时/出勤中/契约未过/最近任务，点→agent 视角）；
    ② 协作时间线（turn×参与者甘特条，重叠=真实并发）；③ 任务单六列 + 每卡关联派单 + 退回次数 + 依赖；④ 接力顺序（按依赖列）。
    新 API：`GET /api/team/timeline`。
  - **日历 tab**：`GET /api/team/calendar?sid=&from=&to=`（按天聚合轮次/派单/产物/消息 + 条目）；月格热力 + 前后翻月；
    点条目跳转：轮次→对话定位（`focusTurnId` 滚动高亮 `data-turn`）、派单→该 agent 视角、产物→文件。
  - **AgentChips**：跨轮参与者收进「往轮参与者 N」入口 + 「协作总览」直达团队 tab。
  - **CSS**：`.tab` nowrap/可横滚/字号降档，五个 tab（属性/产物/工作区/团队/日历）不再折行。
  - 对赌 +2（联动/无后缀/时间线/日历路由），API 面快照 +2 端点；`tsc -b` 零错误。
  - CI(3.11) 红定因：子会话后台 titlegen 会偷吃脚本化 provider 的轮次（timing 相关）→ 子代理跳过 titlegen
    （标题=description）+ 用例按次隔离 provider。

## [0.7.99] - 2026-12-16

- **团队功能复查五批改进（2026-12-16，用户「全部改进」）**：只读复查 `artifacts/team-feature-review.md`（5 P0/11 P1/12 P2-P3，
  生产只读探针实证三硬缺口：18/24 岗 duty 为空、19/24 岗 tools=NULL 回落通用面、五节契约零运行时校验）后全部落地：
  - **数据止血**：`opc_bootstrap.ensure_roles` 回填种子员工空字段（duty/title/mbti/traits/persona，只填空不覆盖）+ def 陈旧检测
    （磁盘 ≠ DB 渲染即重写，`org.agent_def_text` 单一真源、内容一致不动 mtime）；`GET/POST /api/org/tools-align` 预览/应用岗位矩阵
    （tools/bash_mode/risk_tier，用户自建员工不动）；组织页「未设限」「出勤中」「风险级」徽标 + 近 30 天派单统计 + 编辑器执行面三键；
    数字员工仅 loadn 引擎可用的明示。
  - **执行面（引擎）**：主循环**同批多个 Task 并发**（连续 Task 调用 `asyncio.gather`，其余工具串行保序；结果按 tool_use 原序回填）；
    子代理继承父权限模式与 disallow（def 可再收紧不得放宽）、独立 ProcessSupervisor（Bash run_in_background 可用）、workspace/scratch_dir；
    `max_turns`（def/入参只减不增，封顶 400）；软停（预算 85% 注入收束提示）+ 超时/非正常结束回填【部分成果】（最后正文 + 写过的文件）；
    **未知/停用员工名 → ToolError**（此前静默回落 general + 临时工名）；`bash: readonly` 引擎侧只读门；usage/时长/子会话 id 随
    Task 结果事件 `agent_run` 外发；`_type_help` compact 模式（非团队会话只给「名=部门·头衔」，24 人职责表 ≈3k token 不再每轮进 schema）；
    成功回传写入员工记忆域 `e:<名>`（派单记录 + 结论节，同摘要去重）。
  - **交接与门**：`loadn/core/handoff.py` 五节契约确定性校验（缺节/顺序、交付物路径存在、阻塞只在首行、未完成节禁「已完成」、结论非空）
    → 结果首行机器头 `[handoff ok]` / `[handoff 未过｜缺节: …]`（def `handoff: five_section`，绑定主 Skill 的员工默认开启；入参可覆盖 free）；
    回传格式模板随 SUBAGENT_PROMPT 注入；**团队完工门**（profile `completion_gate: team` → `LOADN_TEAM_GATE=1`）：派单无任务单 / 任务单未终态 /
    REPORT 缺评审结论 / 未派评审岗 四形态打回（≤2 次），未派单且无任务单的小事放行；员工 `risk_tier` 进 PreToolUse payload（`hook_meta`），
    `policy-check` 对 R3（发布·推送·外发）block 并要求按契约回「阻塞：需用户批准」、R4（付款）直接拒。
  - **控制面**：schema rev26——`agent_runs`（派发账：幂等键 session+turn+prompt_hash、usage、时长、契约状态、子会话 id；宿主从 Task 结果事件落库）
    + `org_employees.max_turns/bash_mode/risk_tier`；`TeamTask` 工具（团队会话装配：create 幂等 / update 状态机 + 退回计次 ≥3 升级 / list，
    真源 `work/team/tasks.json` 并渲染 TASKS.md）；`GET /api/team/tasks|runs` 看板 API；右面板「团队」tab（TeamBoard：六列状态、出勤中、
    交接契约角标、REPORT 就绪）；团队预算熔断（profile `team_budget` → `LOADN_TEAM_BUDGET`，用尽拒派、80% 结果头提醒）。
  - **审计链根因修复（全量实测顺带）**：`audit()` 链尾此前按 `ts` 取且 `ts` 在锁外取——两进程下插入序与 ts 序不一致，
    `verify()`（按 id）在该行报 `prev_hash 断链`（清空环境全量 5 例同链断在行 145、单跑不复现）。改为链尾按链序
    （表序+id，与 verify 同口径）取、`ts` 锁内取且单调（+1µs），对赌 `test_chain_tail_follows_insertion_order_and_ts_monotonic`。
  - **修 CI 红（508b5dc）**：组织页「对齐岗位白名单」按钮两处 TS 类型错误（`askConfirm` 传字符串 / 未定义 `load`→`reload`）——根因是本地 `tsc --noEmit -p .`
    对解决方案型 tsconfig 是空检查；前端本地验证改为 `npx tsc -b`（与 CI 同命令），记 KNOWN-ISSUES。
  - **收尾**：沈千绘 description 收窄（商用授权法律核查交顾聆）；`_historical_pristine` 哈希缓存；突变映射 +8 处；对赌 `tests/test_team_review.py`
    18 例 + `tests/security/test_f1_risk_tier.py` 4 例；API 面快照重生成（+3 端点）。未做：子任务单条取消（E3）、真实端点「团队」端到端演练
    （待发版后做）；数字员工在 claude 引擎下仍不可见（文档明示）。

## [0.7.98] - 2026-12-16

- **24 岗岗位主 Skill 重写：专业内容逐条留源**（2026-12-16，用户：「绑定的岗位 skill 都太粗糙……是不是还是你编的」——
  是：上一版调研只到架构层（拓扑/MAST/Agent Skills 规范 + 用户附件），逐岗的市面 skill 零调研，SOP/质量门/输出口径为自拟，
  `research-basis.md` 只回链附件与写作法）。本版按统一工作包（14 组研究子任务）重做：每岗 ≥3 个**独立外部源**，分三类——
  市面现成 skill / agent 模板（anthropics 官方 frontend-design·canvas-design·brand-guidelines·knowledge-work-plugins、
  vercel web-interface-guidelines、trailofbits differential-review、superpowers TDD/verification、coreyhaines marketingskills、
  borghei Claude-Skills、sandbaseai skill-security-audit、mukul975 Privacy-Data-Protection-Skills 等）、领域方法论与权威标准
  （MEDDICC 官方、Gainsight/ChurnZero、UpLead 记分卡、dbt tests/contracts、Monte Carlo、OWASP LLM/Agentic Top 10、
  NIST/ISTQB/PIT、Fowler ParallelChange、Conventional Commits、Google SRE 章节、Ewaschuk 告警哲学、Argo Rollouts、
  NN/g 启发式/UT101、DTCG 设计令牌、Core Web Vitals、Reuters 标准、市监总局《广告绝对化用语执法指南》、国信办《AI 生成合成内容标识办法》
  与《生成式人工智能服务管理暂行办法》全文、Stripe 幂等、ITIL 优先级矩阵、EOS L10、Amazon working backwards 等）、
  国内生态（飞书模板、腾讯云开发者社区、金蝶、正保会计网校、百度开发者中心、woshipm 等——多为社区/解读级，已在表中标注）。
  **只有真正抓到的快照才算来源**（145 份落工作区），SOP/质量门/输出契约逐条 `[S#]` 指向 research-basis 对照表，无源条目
  `[自拟·待审]`；每岗 research-basis 含采纳/改造/拒绝决策日志与冲突取舍。合计 147 个唯一 URL、909 处 `[S#]` 引用、
  72 处自拟标记、27 处「待核」（条款编号/文号等原文不可达者不编）。
  专业变化举例：秦拓 BANT→MEDDPICC 八元素 + 0/1/2 证据等级、预测四桶与上期 diff；许安禾健康分先映射同一量表再加权、
  权重须用真实续约回测才上线；袁守一账龄双口径 + DSO/CEI/ADD + 13 周直接法 + 五阶段催收阶梯；郑明衡复盘前 SRM 硬门 +
  五格决策表 + 序贯/多重检验；唐守拙先排假异动再归因、乘法看相对/加法看绝对贡献；周砚文件分级/爆炸半径/变异口径
  KILLED/SURVIVED/NO_COVERAGE；陈默线上库 DDL 四项必填 + expand→migrate→contract；贺聿岩告警五问 + 动作边界七项 +
  「告警消除≠恢复」；霍谨言 13 项能力清单只读审计 + ClawHavoc 供应链信号；方维正立场先行 + 红旗快扫 + 原文引文；
  顾聆 DPIA 四块 + AI 标识四项证据；林知夏机会/方案两层 + Torres 检验 + RICE 硬门槛；江晓页面五态×组件状态矩阵 +
  Core Web Vitals 门；高远实验卡预注册 + SRM/新奇效应；罗小满内容卡五态 + 《标识办法》逐项；温悦 RACI 一个 A 规则 +
  角色状态五枚举；齐乐天触发评测 + tune/holdout 划分；陆知远 Stripe 幂等四规则 + ITIL 影响×紧迫；顾长风四选一决策草案 +
  决策日志 11 字段 + EOS 周会议程。
  **结构不动**：十节顺序、工具白名单、R0–R4 审批点、交接契约五节与通用纪律逐字不变（平台硬约束）。
  验证：`work/check_rewrite.py --strict` 24/24（frontmatter/十节/≤150 行/`[S#]` 可解析/快照存在/三节逐字一致）；
  `test_opc_bootstrap` 8 passed；ruff 净。空白如实：官方原文多不可达（民法典、WCAG、ITIL/AXELOS、PMI、TC260、
  Google eng-practices 等），以权威二手页替代并在表中标「待核」；飞书模板页 JS 渲染只抓到简介。
- **desktop CI：产件门红时把证据抬进 annotations**（2026-12-15，v0.7.97 tag 实证 mac/win 产件门双双真红——
  `tauri build --bundles dmg/msi` 退出 0 却零产件；annotations 只有「exit code 1」，job 日志需 admin 才能看，
  根因无从下手）：`tauri build` 加 `--verbose` 落 `build.log`；产件门失败时把 `ls bundle/`、`find *.dmg/*.msi/*.app`、
  build.log 里 bundle/skip/warn/error 行与尾 15 行逐行发 `::error::`——匿名 check-runs annotations 即可读。
  行为不变（零产件仍红、有产件仍绿），本地干跑两态验证。

## [0.7.97] - 2026-12-15

- **OPC 控制面：24 岗岗位主 Skill + 数字员工组织升级 + 新增「团队」任务类型**（2026-12-15，用户：「将项目打造成一人公司 OPC 控制台，每个任务由数字员工协作交付，各自绑定专业 skill；后续增加团队任务类型」）：
  ①**调研先行**（`artifacts/opc-multi-agent-research.md`，tavily/zhipu/官方文档三方交叉）：五种协作拓扑（fan-out/pipeline/debate/supervisor/swarm）与各自失败模式、MAST 失败三分类（规格 41.8%/协作失配 36.9%/验证 21.3%）、Claude Code Agent Teams 与子代理的分工边界、OpenAI as-tools vs handoffs、Agent Skills 开放规范与 skill-creator 写作法；映射到本平台的缺口=任务单/共享任务清单/结构化交接/独立评审门。
  ②**24 岗岗位主 Skill**（`loadn_webui/skills_builtin/<name>/`，一人一主 Skill，矩阵 `artifacts/opc-skill-matrix.md`）：每岗 `SKILL.md`（使命/触发/输入缺失处理/SOP/输出契约/工具边界/审批点/质量门/升级条件/交接契约）+ `references/deliverable-templates.md`（交付物字段）+ `references/research-basis.md`（调研依据回链）+ `scripts/check_handoff.py`（交接契约确定性校验：五节齐、交付物路径真实存在、「阻塞」只在首行、状态不混写）。全员统一**交接契约**（结论/交付物/证据/未完成与原因/建议下一步）与 R0–R4 风险分级——对应 MAST「协作失配」与「验证太浅」两类失败的根治点。
  ③**组织升级**：种子 10 部门 24 人（运营部→增长与客户部、人力资源部→组织与知识运营部；新增陆知远/秦拓/许安禾/袁守一/霍谨言五个经营闭环缺口岗；李白入种子）；`ROLE_BINDINGS`（一人一主 Skill + 公共技能）与 `TOOLS_BINDINGS`（R0/R1 边界由白名单硬执行）；存量库由 `opc_bootstrap.ensure_roles` 幂等补齐（按名判存、非空 skills 不动、存量 19 岗 tools 不收紧）。
  ④**技能接入**：包内 `skills_builtin` 排 `skills_dirs()` 末位（用户 overlay 同名覆盖）且永不作可写根；`sync_builtin_skills` 把 24 个主 Skill 同步到**引擎可见根** `$LOADN_HOME/skills`（引擎 `discover_skills` 与 webui `available()` 两边可见——此前引擎根与 webui overlay 不重叠是既有缺口）；判定与 `refresh_default_assets` 同口径（缺失拷入/相同不动/等于历史 release 原版则刷新/用户定制保留），随 wheel 以 package-data 发布。
  ⑤**「团队」任务类型**（`profiles/team.md` + registry `team`）：会话即团队 lead（supervisor 模式）——任务单先行（`work/team/TASKS.md` 固定表头、粒度下限=可独立验收）、按职责点名员工（Task 一层深）、交接按契约校验（缺节退回 ≤2 轮）、**独立评审门必过**（周砚默认，涉合规/发布/数据口径加签；只给需求+验收+产物不给过程）、综合交付（`artifacts/` + `REPORT.md`）；迭代上限与 MAST 对策写进纪律；关键词仅「团队/组队/多人协作/分工协作/智能体团队」，普通任务不被劫持；其他任务类型保持现状。数据根 registry 为用户定制层时由 `ensure_team_profile` 加性追加 team 条目（原文不动、先备份），代码根副本永不改。
  测试：`tests/test_opc_bootstrap.py` 9 例（24 Skill 结构 / 校验脚本正反例 / 同步三态+幂等 / 存量库补齐 / 可写根排除 / 团队 profile 登记与定制数据根追加）；既有 18 人断言改 24；突变映射补 `opc_bootstrap.py`/`org.py`（此前无映射盲区）。测试卫生三修：测试树禁 OPC 启动同步（`LOADN_TEST_NO_OPC_SYNC`，防污染共用引擎根）、upgrade 单测改用 tmp 锁（不碰生产 `ops.lock`——并行会话真实 `upgrade --wait-idle` 持锁期间 10 例全红实证）、技能去重用例隔离 `LOADN_HOME`。

## [0.7.96] - 2026-12-15

- **完工自检不再被「写法不同的同名文件」咬住**（2026-12-15 实跑暴露，QuantMan 的 `ma-signal-warmup`）：
  自检按字面从收尾文字里提取路径，在工作区根下逐个核对；研究员按裸文件名提到自己写在子目录里的脚本
  （`review_check.py`，文件实际在 `work/` 下）→ 判「产物不存在」→ 续战提示里列出这个名字 → 它去解释
  原因时又写出同一个名字 → 再判缺失……研报齐全、门禁五道全过的任务被咬到 101 轮撞顶。
  修法：相对路径与裸文件名在工作区**任何位置**有同名文件即视为交付物在（剪掉依赖 / 版本库 / 缓存目录，
  不跟随符号链接，文件数封顶）；续战提示里加一句写法指引（举例或引用不存在文件时别写成文件名，文件在
  子目录就写完整相对路径）。绝对路径的核对口径不变；工作区任何位置都没有同名文件的照常判缺失。
  对赌 `tests/test_loop_grind.py` +5（裸文件名在子目录 / 目录写错 / 全工作区无同名文件仍判缺失 /
  只在 node_modules·.venv·.git 里的同名文件不算 / 清点函数剪目录），修前 3 红。
  另核实一处当时研究员的自诊断不成立：自检语料里的 `user_msg` 是原始指令、不是续战提示（循环来自
  它自己的收尾文字）。

## [0.7.95] - 2026-12-15

- **Task 子代理超时做成可配**（2026-12-15，用户多轮反馈「300 秒超时要做成可配」）：
  v0.7.94 之后把通用保险丝 300s 换成了常量 `TASK_TIMEOUT_S=3600`——仍是写死的：部署不能按
  角色/任务调，调用方也不能给短任务调小；钉着旧提交的产品（QuantMan 研究任务）照样吃 300s，
  两个研究任务的独立复核子代理连派 6 次全被掐、成果不回传。现在一条优先级链（高→低）：
  **Task 入参 `timeout_s`（只能调小；调大直接报错，不悄悄夹到预算）> `loadn --task-timeout SECONDS`
  / 档案 `task_timeout_s` / 会话 `params.task_timeout_s` > 环境变量 `LOADN_TASK_TIMEOUT_S` > 缺省 3600**。
  ①引擎：解析单点 `core.subagent.resolve_task_timeout`（显式值写错抛错、环境变量写坏告警回缺省——
  不让所有会话起不来）；`Tool.timeout_for()` 新增逐次预算入口，loop 只认它——超时仍走同一条路径
  （wait_for 取消 → Bash 收割进程组 → 带改道提示的回填）；Task 工具说明与入参描述写明当前预算。
  ②平台：档案 `task_timeout_s`（留空=跟随引擎）、会话参数第九键、管理面「收敛度」三键变四键
  （写回/重置/取值 30-86400 秒）、设置页第四列 + 属性面板参数行；`TurnCall.task_timeout_s` →
  `--task-timeout`，**仅显式配置才传**（缺省路径零漂移）。
  ③协议：PROTOCOL §1 增量旗标 + 双侧契约对赌。测试：`tests/test_task_timeout_config.py`（解析链 /
  预算落到工具 / 单次入参 / loop 接线含鸭子工具与拒绝不执行 / 真 TaskTool 被掐 / 装配与命令行，57 例
  含新旧）、`tests/test_task_timeout_config_webui.py`（档案·管理面·API·会话参数·引擎 argv·假旧引擎
  缺省路径不受影响）、契约 +1；两份新用例文件登记进 `scripts/mutate.py` 映射（`profile.py` 此前映射
  缺席，一并补上）。
- **净室复验批：PyPI 真包 × 多 Python/Ubuntu 系统 Python 的首跑体验（未配端点、收养吞失败、日志两遍、API 文档鉴权）**（2026-12-15）：
  用 PyPI 0.7.94 在 `python:{3.11,3.12,3.13,3.14}-slim` 与 `ubuntu:24.04`（系统 Python）五个干净容器里严格按
  README 走「安装 → 配置 → 使用」：安装、CLI 首跑（exit 2+提示 / pty 向导）、`init`、`serve`、首启建号全通；
  真对话（Anthropic 形态写法）四版本全通（「收到」7~11s，Bash 工具轮 17~21s 产物可见）。实证出的问题逐项修：
  ①**未配端点时首条消息空转 64~80s 且无指路**（出口代理开启时引擎恒指虚拟网关域 → 网关 503 空体 → 引擎按
  5xx 退避重试 5 次 → 气泡是半行截断的 stderr；同机 `doctor` 判 PASS）。现在 `Engine.submit` 秒拒（路由 400，
  建会话带 `first_message` 的路径同守），文案指到 `config.yaml` 的 `engines.loadn` 段或
  `loadn-web init --force --base-url … --api-key …`；`doctor` 新增 `endpoint:` 行（缺=FAIL）；网关 503 带
  `X-Loadn-Config-Error` 标记与人话 hint，引擎重试层见标记不退避；stderr 尾巴不再以半行开头；报错气泡对这类
  失败前置指路。判定单一真源 `model_picker.endpoint_missing`（provider=fake / 非 loadn 内核不管；密钥可缺——本地
  无鉴权端点合法）。②**收养/补记账吞失败**：重启时在跑的 turn 被新 daemon 收养后以 `result=error_*` 退出，落库
  却是 `done / exit=None / err=None`（无报错气泡）——loadn 内核按 `subtype != success → exit 1` 与在线路径对齐
  （`adopted_result_failed`，接入 `supervise_adopted` 与补记账；claude/opencode 无 rc 可言，维持既有判定）。
  ③**`serve` 日志每行两遍**：`get_logger` 给每个模块 logger 各挂一个 StreamHandler，引擎侧又经 `basicConfig`
  给 root 挂一个——改全进程只装 root 一个 handler（与取 logger 先后无关，子进程对赌）。④会话详情每次 GET 打一条
  「规划轮档位 'strong' 未映射」WARNING（前端 2s 轮询即刷屏）——展示路径（模型胶囊的 `_resolve`）静音，真下发
  照旧告警。⑤建号后匿名打开 `/docs` 只回 `{"error":"unauthorized"}`、OpenAPI 没有 securitySchemes（Swagger 无
  Authorize 按钮，Try it out 全 401）、`info.version` 硬编码 0.1.0——403/401 体带路标、schema 声明
  `BearerAuth`/`LoadnToken` 两条通道、版本用真实包版本。⑥`init` 三小件：无参不再打印半截的「含 init 参数：
  provider=?」；`--force` 轮换 token 时明说旧 token 失效；systemd 单元 `User=` 在 `$USER` 未设时回落登录名。
  ⑦README 中英：Debian/Ubuntu 系统 Python 需先装 `python3-venv`、脚本调 API 的凭证头、`/docs` 的 Authorize。
  对赌：`tests/test_fresh_install.py` +9、`tests/test_adoption.py` +4、`tests/test_init.py` +3、
  `tests/test_model_picker.py` +1、`tests/test_providers_retry.py` +1、`test_egress_units` 503 用例加断言；全部修前红。
  **未能验证**：OpenAI 兼容写法（`/api/paas/v4`）——所用 GLM 账号在该端点回 `429 余额不足或无可用资源包`
  （账号侧；v0.7.89 修复时曾 8.4s 通）。

- **桌面壳 CI：mac/win 壳 job 每 tag 必红的根因与修复（lockfile 从未入库 → `npm ci` 必败）**（2026-12-14）：
  至少自 v0.7.86 起每个 tag 的「壳 + msi/dmg」步都 exit 1，`release` job 被 skip、GitHub Release 一直零桌面包——
  `desktop/shell/package-lock.json` 从未入库，而该步第一条命令 `npm ci` 无 lockfile 必败（本地复现 EUSAGE）。
  现在 lockfile 入库（钉 `@tauri-apps/cli 2.13.1`）；新增可复用 `desktop-shell-check.yml`（npm ci → tauri CLI →
  `cargo test -p loadn-shell-core` → `cargo check -p loadn-desktop`），`desktop.yml` 的 mac/win 前置该门并固定
  Node 22（壳编不过不排 mac/win 队）；`desktop-check.yml` 让 push 到 main 触及 `desktop/**` 就跑 shell-check，
  不等 tag 才发现红。本地复现四步全过；**mac/win 真构建待下个 tag 验证**（KNOWN-ISSUES「待观察」）。

- **TODO 清扫三件：plan 模式 Bash 只读同尺、release build 脏树门禁、OpenAPI 重复 Operation ID**（2026-12-14，盘点余项按用户「全部做了」）：
  ①`--permission-mode plan` 下 Bash 只读此前按首词白名单——`python3 -c` 写文件 / `node -e` / `find -delete` /
  `>` 重定向 / `git push` / `git status && curl … | sh` 全放；改用 hook 层同一把尺 `bash_policy.readonly_verdict`
  （子命令级 fail-closed，拒时带具体原因；无 bashlex 全拒）。生产规划轮本有 hook 层兜底，此为口径合一。
  ②`loadn-web release build` 的脏树门禁只看**已跟踪**文件（`git status --porcelain --untracked-files=no`）——
  build 内容来自 `git archive <tag>`，此前他人留下的未跟踪目录会把发版直接拒掉（v0.7.83 实证绕过=stash -u）。
  ③`/share/*` 三条路由 GET+HEAD 同注册让 FastAPI 给两个 method 生成同一个自动 operation id（全量 5 个 warning 里的
  3 个）：HEAD 改单独注册且不进 schema，HEAD 请求照旧通（链接预览器）；另修一处测试桩协程未 await 的 RuntimeWarning。
  对赌 `tests/test_plan_readonly_parity.py`（35）/ `tests/test_ops_release_gate.py`（3）/ `test_share.py` +1；修前红、修后绿。

- **Task 工具专属超时 + 被掐时回收子进程**（2026-12-14，KNOWN-ISSUES「绕过中」条根治；11-29 一轮派 6 个子代理被掐 2 个）：
  Task 此前未声明超时，吃引擎通用保险丝 300s——子代理单次长思考即可被掐、成果不回传，且取消传播到子代理
  的 Bash 时不收割进程组（`start_new_session` 下成孤儿）。现在 `TASK_TIMEOUT_S=3600` 声明在 TaskTool
  （通用保险丝收成 `TOOL_TIMEOUT_DEFAULT_S` 常量）；Bash 前台执行被取消先杀进程组再抛（Task 超时 /
  TaskCancel / 停 turn 三条路都回收；转后台收养的不杀）；超时回填对 Task 带改道提示（拆小 / 后台脚本 /
  从子代理 transcript 捡回已做部分）。对赌 `tests/test_task_timeout.py`（4）+ `test_tools_bash.py`（2），
  修前红（进程组存活）、修后绿。

- **命令级策略：heredoc 喂解释器的体按代码同权判定**（2026-12-14，TODO 盘点新发现 N2）：
  `policy.check_command`（`policy-check` 钩子 / `r` 网关共用）此前把引号定界 heredoc 的体当数据剥掉再判——
  直接 `curl … | sh` 是 warn，包进 `python3 - <<'PY' … PY` 就是 allow；裸定界的体也只有文本 glob。
  现在体按「喂给谁」分类：喂解释器 stdin（`python3 -`/`bash`/`node`/`awk`…，sudo/env 包装穿透，含
  `cat <<EOF | sh` 管道下游）= 代码——shell 族递归同权（L0/L1 出口域/glob，嵌套封顶 3）、其余解释器体过
  glob；写文件 / 给脚本当 stdin 数据仍是数据（误拦护栏 8 例不变）。对赌 `tests/security/test_heredoc_code.py`
  28 例，修前 14 红。顺带修 `test_a1_block_writes_audit` 的顺序敏感计数（审计表 ≥50 行即假红）。

- **「定时任务」入口图标换成 calendar-clock**（2026-12-13，用户反馈原来的 calendar「一点也不像定时」）：
  rail 入口改用日历 + 表盘的 `CalendarClock`（Lucide，ISC；`ui/src/components/icons.tsx` 新增一枚），
  悬停提示与 e2e 选择器不变（按 title 取元素）。

- **完工自检（grind）两类误判 + 证据清单后放行（2026-12-13，QuantMan 量化研究实跑逼出）**。研报、声明、证据齐全的任务
  收尾时被连续打回 8 次（多花约 30 轮），根因在产物路径核对：
  - `/x/.venv/lib/a.py` 被 alternation 截成 `/x/.v`（永远不存在）→ 扩展名后加边界（`(?!\w)`），`.pyc` 也不再被当成 `.py`；
  - `A / b.md`、`甲 / 乙.md` 里的斜杠被拼成 `/b.md` → 没有目录的「/文件名」只在引号 / 括号 / 冒号等路径起始符之后才算，
    斜杠后带空格的相对名也不算；
  - 第 4 次续战已要求「逐条证据清单」：此后只要没有缺失产物、且两次自检之间真的执行过工具，就放行；
    `GRIND_MAX_NUDGES = 8` 不变，仍留给「产物缺失」与「口头重申」两类真问题。
  对赌用例 3 例：误判不再触发「未通过」；引号里的根目录绝对路径照常拦截；齐全的任务在第 4 次后放行。

## [0.7.94] - 2026-12-13

- **定时任务：入口直达 + 已完成任务可再查看/编辑/启用（2026-12-13，用户反馈「入口太深」「已完成的
  任务无法再次查看、启用、编辑、激活」）**。
  - **入口**：左侧 rail 的「归档」正下方新增「定时任务」，一键直达既有定时页（管理中心 · 定时），
    在定时页时高亮、再点收起——不另做页面。顺带修了管理页切 tab（`history.replaceState`）不通知
    外层的问题：补发 `hashchange`，地址栏、rail 高亮、`?sid=` 过滤同步跟上真实 tab。
  - **done 不再是终态**：已完成的任务此前只剩「删除」一个按钮，后端对改触发/改状态一律 400
    （「删了重建」）。现在：字段与触发照常可改（仍是已完成，等显式启用）；`PATCH status=active`
    即**再次启用**——触发次数从 0 重新计数（上次执行时间等历史保留）、时刻重排（cron：下一个
    周期时刻；间隔任务：立即跑第一次；单次任务：时刻已过则 400「先把时刻改到未来」，不让
    「启用」变成立刻补投）；投递类任务的目标会话已归档/不存在同样 400 并说清。
  - **改目标会话**：编辑表单一直能选目标会话，后端却静默忽略（保存后「没变」）——`PATCH
    session_id` 现已生效（仅投递类，属主门校验）。
  - **保留期 7 天 → 可配置 90 天**（`run.done_job_retain_days`，`0`=不清理）：原 7 天自动清理等于
    把用户还想再启用的任务悄悄删掉；定时页显示「已完成的任务保留 N 天后自动清理」，天数可见可调。
  - 页面：已完成行有「再次启用」「查看 / 编辑」；编辑表单顶部带「已完成 · 已执行 N/M 次 · 上次
    X」，底部「仅保存」/「保存并重新启用」；单次任务点启用被拦时直接带进表单并说明要先改期。
  - 对赌 `tests/test_scheduler.py::test_done_job_reactivate_matrix`（周期/间隔/单次/目标会话
    四象限，含「被拒不留半成品」）+ 保留期用例改写（默认 90、8 天前的保留、0 不清理、列表透出）
    + `test_m7b_units` done 门按新语义重写 + 真浏览器 `tests/e2e_ui/test_schedules.py`
    （入口紧挨归档下方、直达与高亮、切 tab 高亮跟随、单次改期后启用、周期确认启用、API 终态）。

- **修复（多用户隔离）：两处设计缺口收口——无主行列表可见 / 宽限期放匿名（2026-12-12）**。
  - **列表与详情同一把尺**：项目、分类、Webhook、定时、任务管理页（`/api/admin/tasks`）五个
    列表此前各写一套 `owner_id in (None, uid)`——无主行（多用户前的存量 / token 通道新建）
    对普通用户「看得见名字、点不进去」：详情/改删走属主门 404，列表却把标题、定时 prompt
    乃至 **Webhook 触发 token**（整行下发，拿到即可 `POST /hooks/{token}`）一并给了他。现统一
    走 `userauth.filter_owned`（即属主门那把尺）：普通用户只见自己的，无主行只归 admin /
    token 通道（CLI、存量兼容），内置心跳 job 仍全员可见。
  - **看不见的分类不能落位**：会话新建/PATCH、项目新建/PATCH 四处加 `_category_visible_or_404`
    ——否则收口后普通用户仍可把任务移进无主/他人分类，行从侧栏消失；安装向导的存量归并
    清单补上 `categories`（此前漏列，「已有数据自动归并」的承诺才算完整）。
  - **宽限只在未建账号时放行匿名**：机生 token 的 14 天宽限此前只看时间——账号体系建立后的
    14 天内匿名请求照常放行，而匿名通道=无属主=超管语义。`userauth.token_grace_active`
    单一真源（中间件 / `loadn-web token show` / 设置页同读）：时间窗未到**且** users 表为空才
    放行；判定无状态——token 文件重新生成会重开时间窗，「setup 时清零」的记号挡不住。
  - **前端登录门改回全屏**：已建账号且未登录即全屏登录卡、点遮罩不关闭。2026-10-23 的
    「非阻断胶囊」前提是宽限期匿名可只读浏览；现在匿名数据请求 401，页面背后没有可浏览的
    数据，胶囊只剩一个点不开数据的空壳。未建账号的 token 强制期仍走 401 → 弹卡（可关，
    折叠区可改用 API token）。
  - 对赌 `tests/test_owner_visibility.py`（五列表四通道矩阵、触发 token 不外泄、系统 job
    可见、分类落位守卫、`filter_owned` fail-closed、归并含分类）+ `tests/test_w0_security.py`
    宽限四例（真账号真 HTTP：建号即 401、token 通道照常、真值表、`has_users` 读不出=不放）；
    均修前红、修后绿。测试树配套：`no_accounts` 夹具钉住「尚未建账号」前提（全量序里
    e2e_ui 先跑建号，依赖宽限放行的裸 client 用例改带 token 双头）。

- **白标缝两条：前端目录可覆盖 + 第三方路由 entry point（2026-12-12，下游发行版不改源码换 UI / 挂自有 API 的硬前提）**。
  - `server.frontend_dist`（env `LOADN_WEBUI_FRONTEND_DIST` 同义且优先）：显式指定前端构建产物目录
    （须绝对路径，`~` 可；相对路径/非字符串拒绝启动；空串/空白=未覆盖）。**显式指定即不回落上游
    UI**——目录暂缺 `index.html` 时 `GET /` 回 api-only、深链 404，发行版路径配错宁可没界面也不露出
    上游品牌界面（此前解析链只有「源码树 ui/dist → 包内 frontend/dist 回落」一途，表达不了「别用
    你的」）。未覆盖时默认解析链逐环不变；构建产物后到免重启（路由每请求现查 index.html）。
  - entry point 组 `loadn.webui.routers`：外部包声明 `APIRouter`（实例或零参 callable），平台装配期
    `load_entrypoint_routers` include——晚于全部内建路由（同名遮蔽不了内建面，含 `GET /`）、早于
    SPA 通配兜底（晚于它注册永远打不到）；范式同引擎注册表（坏 entry point / 非 APIRouter 只告警
    跳过，一个坏包不挡住别的包）。中间件栈照管：`/api` 下受 token 门与 Host 白名单，`/api` 外
    公开面须自带凭证。
  - 对赌 `tests/test_whitelabel_seams.py`（两缝各含正/反：空白值不得变 cwd、相对路径拒启、覆盖缺
    产物不回落、坏包跳过、遮蔽不了内建、第三方路由无凭证 401；接线级用例走子进程真装配）；
    窄集突变 15/15 杀伤。docs/EXTENDING.md §1b/§1c、docs/CONFIG.md 同步。

- **修复（多用户隔离）：SSE 事件流补属主校验（2026-12-12，盘点多用户能力时双用户实测抓出）**。
  `GET /api/sessions/{sid}/events` 此前只判断「会话存在」——任何已登录的普通用户拿到别人的
  会话 id（形如 `20261211_1338-72e7`，截图/分享链接里就有）即可订阅其实时输出（思考、工具
  参数与结果、正文）。现走详情/消息/live 同一道属主门 `_get_session_or_404`：非属主 404
  （不暴露存在性），admin 与 token 通道语义不变。对赌 `test_sse_events_owner_scoped`
  （他人/无主会话 404；属主/admin/token 200；修前红、修后绿）。
  同批盘点结论（未改代码，记入 docs/ATTACK_SURFACE.md #11 与 known-gap #5）：现网是
  **单实例多用户**而非多租户——仅 admin/user 两角色、无细粒度权限与按用户配额，server token
  为超级用户通道；另有两处设计缺口（无主 legacy 行在项目/分类/Webhook/定时列表对全员
  可见；机生 token 宽限期内匿名可访问）——**同日收口，见本节首条**。

- **聊天框直接选模型（2026-12-11，用户需求「模型切换直接放聊天窗口，可选支持的模型」）**。
  聊天框底栏新增模型胶囊（内核胶囊右侧）：显示下一轮实际会用的模型，展开即选，写会话级覆盖
  `params.model`，下一轮生效（属性面板「模型参数」同一字段，两边同步）。
  - **可选模型 = 档位模型 + 网关模型清单**：档位模型按具体模型归并（多档指向同一模型只出一行，
    备注列出档位别名）；清单来自当前内核会打的模型网关——Anthropic 形态 `GET /v1/models`
    （分页、双鉴权头）、OpenAI 兼容 `GET /models`（base 不带 /v1 时换 `/v1` 重试）；网关的
    同名模型并入档位行（`glm-5.4` ≡ `glm-5.4[1m]`），其余按自然序新版本在前；非对话模型
    （embedding/语音/图像）过滤。清单拿不到（404/鉴权/超时/非 JSON）自动降级为仅档位模型并
    在脚注说明原因——不报错、不影响发消息。
  - **端点与密钥**：`loadn_webui/model_picker.py` 按引擎解析（claude 内核取 Claude Code 的
    `ANTHROPIC_BASE_URL`/`ANTHROPIC_AUTH_TOKEN`；loadn 内核与 `provider_config` 同序：
    `$LOADN_HOME/config.json` > `LOADN_*` 环境变量 > settings env）；**不由请求参数决定**
    （无 SSRF 面），密钥只进请求头——不落盘、不打日志、不进响应。成功缓存 10 分钟、失败 1 分钟。
    平台不 import 引擎内部模块（架构铁律不变）。
  - **界面**：首行「跟随默认」（显示清掉覆盖后会回到的模型与来源）；属性面板填的、不在清单里的
    模型名钉一行让选中态有处安放；脚注透明化「规划轮 X · 子代理 Y · 清单来自 host」。清单展开
    才拉。窄屏（≤600px）：清单锚到输入框全宽展开；模式/内核两枚胶囊只留图标、模型胶囊去图标
    放宽——390/360/320px 空闲与运行中两态底栏零横向溢出（320px 此前即溢出）。
  - 新端点 `GET /api/sessions/{sid}/models`；会话详情带 `model_now`。
  验证：`tests/test_model_picker.py` 10 例（端点优先级/分页与过滤/失败降级与缓存/密钥不出
  响应/归并/生效值链/路由）；mock 断言 62/62（桌面 19 + 390/360/320px 两态）。

## [0.7.93] - 2026-12-11

- **修复：计划卡按钮在会话有 turn 运行时全部不可点（2026-12-11，用户现场会话 20261211_1338-72e7）**。
  根因：批准/放弃/打回三按钮 `disabled={busy}`，`busy`=会话里任何 turn 在跑——晚到的插话在规划轮
  结束时被转发成新 turn（设计行为），因计划未裁决又被判成修订规划轮，一跑 20 分钟，期间按钮
  全灰，用户只能把卡片文字复制发消息（又成一个规划轮）。修法两层：
  - **前端**：`busy`→本地 `deciding` 在途态（只防重复点击）；会话有 turn 在跑时按钮照常可点，
    批准/放弃立即裁决计划、执行轮排队到当前轮之后；提示行改为「agent 正在运行——批准/放弃
    立即生效于计划，执行排在其后」。
  - **后端兜底**（按钮放开后必经之路）：裁决时作废仍在排队的规划轮——`planq` 指向的 queued
    turn 直接 `stop_turn`（标 stopped + `turn_stopped` 事件），否则它开跑时 `planq` 已删会被当
    普通轮执行原始消息（用户贴的卡片文字/修订意见被当任务跑）；running 的规划轮不打断，其收割
    因 `planq` 已删自然作废。
  验证：对赌 +1（queued 规划轮→stopped+SSE；running 不打断且 planq 清）；mock 15/15（live 在场
  三按钮 enabled + 提示 + 批准 POST）；规划面 19 passed。

## [0.7.92] - 2026-12-11

- **规划卡问题项：选项+默认值+全宽输入（2026-12-11，用户反馈「文本框又窄又丑、不知道填啥好」）**。
  三层：
  - **提示词**：规划轮 ```plan schema 的 questions 升级——可枚举的问题给 2-4 个 `options`
    （每项「选项+一句话代价/收益」）并标 `default`（推荐项下标）；确实无法枚举的才退化为
    纯文本问题；questions 最多 5 个。
  - **收割/答复**：`_norm_question` 归一化（str→{q, options:[], default:None}；dict 认
    q/question/text/prompt、options/choices/alternatives、default/默认——下标或选项原文/前缀都认，
    越界/坏类型→None）；`decide` 批准时用户答复优先 → 未答复但标了默认的自动应用默认项
    （答注「应用计划默认项」）→ 都没有才「按计划执行」；旧 kv 纯字符串问题全兼容。
  - **前端**：PlanCard 问题项渲染选项胶囊（点选单选、默认项预选+「默认」徽章、「自定义…」
    按钮弹全宽多行输入、未选提示行）；无选项开放问题=全宽 textarea（此前裸 input 默认
    ~180px 宽）。**根因之一：rev23 加的 10 个交互类（plan-steps-box/plan-q-box/plan-q-input/
    plan-step-edit 等）全部没有 CSS**——本批一次性补齐（步骤框/勾选行对齐/行内编辑框/
    问题框/虚线分隔/焦点态）。
  验证：规划面 30 passed；mock 断言 11/11（胶囊=3/默认预选+徽章/自定义出现/开放题 1196px 全宽/
  批准 POST answers=[自定义文本, '']）。

## [0.7.91] - 2026-12-11

- **修复：loadn 引擎子代理未写 `model` 时接全局子代理档（2026-12-11）**。此前 `SubagentManager` 以
  `model and model_provider_factory` 为门——frontmatter 没写 `model` 的子代理/数字员工一律走主模型
  provider，`CLAUDE_CODE_SUBAGENT_MODEL` 对 loadn 引擎无效（`docs/CONFIG.md` 写的「frontmatter `model:`
  缺省取该变量」一直没接上；真实端点复现：设了该变量，子代理 provider 仍以主模型 glm-5.4 构造）——
  「主线 GLM-5.4 / 子代理 GLM-5.3-Flash」只能逐个 agent 写 `model:`。现在解析序与 Claude Code 同款：
  显式 `model:`（别名/`inherit`/具体名）> `$LOADN_HOME/config.json` 的 `tiers.subagent` >
  `CLAUDE_CODE_SUBAGENT_MODEL`（进程环境 > `~/.claude/settings.json` env；值可为具体名或档位别名）>
  主模型。新增 `model_tiers.subagent_default()` 只认专用来源、不替调用方回落 main（引擎主模型可能来自
  更高优先的自有 config；`resolve("subagent")` 的回落链保留给诊断展示）。显式 `model: inherit` 仍=主模型。
  真实端点实证：主代理 glm-5.4[1m]、未写 model 的 general 子代理以 glm-5.3-flash 构造并回「7」。
- **模型目录补 `glm-5.3-flash`**（官方模型页 `docs.bigmodel.cn/cn/guide/models/vlm/glm-5.3-flash`，2026-12-11
  核对：上下文 1M、最大输出 128K，文本参数与 glm-5.3 一致；定价页 ¥0.8/¥2.8/缓存命中 ¥0.23 每百万 tokens，
  USD 未知不填）。此前不在目录——网关可用但窗口按保守 128k 估算并每进程告警一次。

## [0.7.90] - 2026-12-11

- **新增：模型档位与 Claude Code 同口径（2026-12-11）**。Claude Code 用四个档位别名描述模型
  （`ANTHROPIC_DEFAULT_{SONNET,OPUS,HAIKU,FABLE}_MODEL`，旧名 `ANTHROPIC_SMALL_FAST_MODEL` 同 haiku 档；
  另有 `ANTHROPIC_MODEL` 一刀切兜底、`CLAUDE_CODE_SUBAGENT_MODEL` 子代理——本机这版 CLI 二进制核对）。
  此前 loadn 引擎只读 sonnet 档当主模型、haiku/opus/fable 被忽略，小模型（`small_model`）只认
  `$LOADN_HOME/config.json`——压缩摘要/记忆抽取/压缩后反思/引擎侧标题 4 处都在用主模型；webui 的
  轻量调用（会话命名/自动续跑判定/子任务打标/技能中文简介/经验固化精判/产物摘要）走独立的
  `titlegen` 通道、与 Claude 配置零对应。本批：
  - 新增 `loadn/model_tiers.py`（引擎与 webui 共用件；`tests/test_architecture.py` 对赌它不触碰引擎
    内部模块）：`main/strong/fast/flagship/subagent` ↔ `sonnet/opus/haiku/fable/inherit`，解析序
    `$LOADN_HOME/config.json` 的 `tiers` > 环境变量 > `~/.claude/settings.json` env；未映射别名给 None
    （不臆造内置模型 ID，也不把 `"haiku"` 原样发网关）。**实测口径**（claude CLI）：档位变量 >
    `ANTHROPIC_MODEL` > 内置默认；`--model default` ≡ sonnet 档；settings 顶层 `model` 是未映射别名时
    Claude Code 用内置模型、loadn 引擎不跟随（诊断命令如实提示）。
  - 引擎：`provider_config` 的 `small_model` 未显式配置时取 haiku 档；子代理/数字员工 frontmatter
    `model:` 与 `loadn --model` 认别名（未映射当场报错）；模型目录补 `glm-5.4`（官方：上下文 1M、
    最大输出 128K）。
  - 轻量通道：`titlegen.model` 可填档位别名（模型+端点+密钥都跟该档），新增 `titlegen.protocol`
    （留空自动：`…/api/anthropic` → Anthropic Messages，否则 OpenAI 兼容）；六处消费点统一经
    `titlegen.available()` 判可用。真实端点冒烟：Z.AI Anthropic 形态 + glm-5.4，1.3–3.4s 出标题。
  - 会话/规划轮：会话属性面板「模型」、`profile.model`、`engines.<e>.model`、`claude.model` 认别名，
    解析成具体模型再下发；**规划轮默认用 opus 档**（`plan.model_tier`，会话显式选模优先，未映射自动
    回落；管理面可切，`PUT /api/settings/plan`）。
  - 可见性：`loadn-web models tiers`、`GET /api/models/tiers`（不含密钥）；管理面轻量模型卡内嵌档位表 +
    「跟 Claude Code 的 haiku 档」一键 + 协议选择，引擎卡新增「规划轮模型档」；属性面板模型联想列出
    已映射档位。
  - **默认不改变生产**：升级后轻量通道仍是原具体模型名；切到 haiku 档须在管理面点一次。
  - 测试：新增 `tests/test_model_tiers.py`（20）、`tests/test_titlegen_tiers.py`（13）、
    `tests/test_turn_model.py`（5，含假引擎 argv 端到端：规划轮 `--model` = opus 档模型、批准后的
    执行轮不带、属性面板填 `haiku` → 解析后的具体模型）+ 既有集扩展；API 契约快照 +2 端点；管理面
    真实浏览器端到端 12/12（临时实例：点「跟 haiku 档」→ 回显 `glm-5.4 / anthropic`，会话标题由该档
    生成，console 零 error）。文档：CONFIG 新增「模型档位」节、EXTENDING 环境变量清单、ATTACK_SURFACE。

## [0.7.89] - 2026-12-09

- **修复：全新环境从安装到能用（2026-12-08 python:3.12-slim 容器按 README 实证）**。安装
  （`pip install "loadn[webui]"`，37 包零 error）与 `loadn-web init` 本身顺畅，但
  **按 init 模板注释填 OpenAI 兼容端点（`provider: openai_compat` + `/api/paas/v4`）必败**：
  ① webui 只把 base_url/api_key 注入引擎 env、不注入 `LOADN_PROVIDER`——引擎按默认
  Anthropic 协议打 `/v1/messages` 404；② provider 的 `_status_error` 对
  `{"error":"<str>"}`/非 JSON 体调 `.get()`，`AttributeError` 把 404 真因盖掉。修：
  `LoadnSpec.build_env` 一并注入 provider；anthropic/openai_compat `_status_error` 兼容
  裸字符串/非 JSON 体并在 404/405 附「端点形态与 provider 协议是否匹配」提示。复验：
  同一写法 8.4s 得到回复。
  - **init 模板重写**（`loadn_webui/init_cmd.py`）：`sandbox` 按环境写（有 bwrap 才
    `bwrap`，否则 `off`——此前固定 `bwrap`，最小安装每次启动 WARNING 降级并审计）；
    `engines.loadn` 段给出 OpenAI 兼容 / Anthropic 形态两组写法并说明 provider 必须匹配；
    `egress_allow` 从 `SecurityConfig` 默认渲染（不再让用户去找 pip 用户拿不到的
    `config.yaml.example`——改为在线链接）；新参数 `--provider`（缺省按 base_url 形态猜：
    含 `/anthropic` → anthropic，否则 openai_compat）；输出增加「检测到
    `~/.claude/settings.json` env 块可直接复用」「技能库为空」两类提示、`git`/`chrome`
    检测；systemd unit `WorkingDirectory` 改数据根；`下一步` 文案覆盖远程访问 token。
  - **抓取通道**：`r fetch` 的 CDP 兜底脚本路径此前硬编码 `site-packages/scripts/`，pip
    形态落空——改走 `_fetch_script_path()` 并显式 `sys.executable`（wheel 内文件无执行位）；
    `_egress_hint` 补「不在白名单 + enforce」的另一半（钩子拦截/审批卡/加白名单路标）；
    `bash_policy` 钩子拦截 `curl` 白名单外域名时指路 `"$LOADN_CLI" r fetch`。
  - **噪音/误导**：角色默认引用的 7 个平台技能在技能库为空时由逐条 WARNING 改一条 INFO；
    新会话 `sessions.engine` 写首条消息实际会用的引擎（`engines.resolve(profile.engine)`：
    profile.engine > 配置默认；此前落列默认 `claude`，API/UI 在首条消息前显示假引擎）。
    **随行修正**：会话 id 占位按引擎 id 域写——uuid 域（claude/loadn）写新 uuid（fresh
    `--session-id` 用的就是它），"any" 域（opencode `ses_…` 引擎自建）写空串。此前一律
    写 uuid4，靠首条消息 `_align_engine` 的引擎切换顺手清掉；engine 列写真引擎后 opencode
    不再切换，uuid 占位在 fast-fail 等**无 result 的路径永久留在 sessions/turns 行**
    （CI 四 job 同一例 `test_e2e_opencode::test_fastfail_direct_error_no_rotation` 红）。
  - `config.yaml.example` 补 `engines.loadn` 段与字段说明；README 中英「完整平台」补 init
    一步到位写法与沙箱/出口白名单/远程访问/技能库四件事。
  - 对赌：`tests/test_fresh_install.py` 23 例（provider 注入、三形态错误体、CDP argv、
    sandbox 随 bwrap、模板两写法/白名单同源/无本地 example 引用、`guess_provider`、
    参数渲染为合法 YAML、未知技能单条 INFO、会话 engine 列 + 会话 id 按引擎域 +
    profile.engine 优先、钩子文案路标、egress hint 两半、远程 403 hint）。

- **修复：升级后被优雅停的任务没人续**（用户：「现在更新后，任务就不会继续了，
  比如会话 20261130_1659-9d43」）。`upgrade` 的 3.5 步把活跃 turn 走平台 stop 通道
  优雅停成 `stopped` 之后，就只剩前端一个「继续」按钮——v0.7.88 发版实证：另一会话
  的 turn 停在反思总结的①，要等用户自己发现再点。「可续」从「有个按钮」变成「真的
  会续」：healthcheck 通过后，对每个被优雅停的 turn 投一条平台续跑消息
  （`【平台通知】服务刚升级到 vX…请从中断处继续`，走与自动续跑同一入口
  `POST /api/sessions/{sid}/messages`，mode 随原 turn；前缀属引擎
  `_PLATFORM_USER_PREFIXES`，续跑判定器不会把它当成新的用户任务）。发起升级的
  会话自身不投（环境变量 `LOADN_SESSION_ID`——其执行体在 upgrade 子进程外还活着，
  再投一条会并行；从会话内发起升级时记得显式传给 `sudo env`）。`--no-resume` 关闭
  并点名被停 turn 让用户手动续；未能优雅停的（lingering）不在名单；投递失败只提示
  不回滚。对赌 5 例（投递 + 排除发起会话 / mode 随原 turn + lingering 不在名单 /
  `--no-resume` / 等 idle 等到了不投 / HTTP 500 可见不致命）。
  - **发版前复核补修**：续跑请求的会话 id 必须百分号编码——`http.client` 把请求行按
    ASCII 编码，裸拼含中文的会话 id（生产 318/318 都是「日期-中文标题」形态）抛
    `UnicodeEncodeError`，被「投递失败不致命」吞成「请手动继续」，升级续跑对全部生产
    会话静默失效（对赌夹具原先只用 ASCII 的 `"s-a"`，且不经 http.client）。对赌 +1
    （中文 sid：旧代码以生产同款症状败；新代码投出、URL 全 ASCII 且解回一致）。

## [0.7.88] - 2026-12-08

- **修复：数字员工（组织架构/临时工池/技能绑定）审计三批**（2026-12-08 只读审计
定谳 2 个 P0、5 个 P1、7 个 P2）。
  - **P0 ①** `_gc_pool` 死循环：池里只要有一条已退役行，第一轮永远取到它、UPDATE
    是空操作、永不退出；`recruit` 路由在事件循环里同步调用它 → **整个 webui 冻结**
    （隔离复现 5s 保险丝触发）。修：只按最久未出勤淘汰 idle；recruit 的 DB 段落改
    `asyncio.to_thread`。
  - **P0 ②** 子代理会话 id `<sid>-sub<N>` 跨轮碰撞：manager 每轮重建、N 每轮从 1 起，
    `SessionManager.create` 对同一 transcript 追加 init、`replay_messages` 不以 init
    为界 → 新子代理**继承同父会话此前所有 sub_N 的对话**（生产 686 个子会话目录
    223 个被重复 init，最多 17 个不同任务交错）。修：id 加 8 位唯一后缀；展示归属
    的 `sub_N`/「子N·」不变。
  - **P1**：员工改名不删旧 def（幽灵员工仍可点名、人格分裂）→ 改名摘旧 def 并迁移
    @ 提及统计；重名员工/部门、非法 status 命中 UNIQUE/CHECK 直接 500 → 入口校验
    （name/status/mbti/dept_id/保留名 general·explore·plan/def 文件名碰撞/tools 须为
    子代理可用内建工具）+ IntegrityError→409；临时工人设从不注入、busy/used_at/
    turn_id 永不写、随机取样非设计说的 FIFO → 池文件带 profiles + 按最久未出勤重排、
    引擎 FIFO 取名并注入 mbti/traits/brief 人设、宿主在 Task 结果卡处回写
    used_at/turn_id（UI 卡显示「最近出勤」）；**技能绑定此前不可执行**（子代理按设计
    无 Skill 工具、绑定块只给名字不给路径——「李白」39 次派单都被要求加载它拿不到
    的技能）→ 绑定员工开放**仅含绑定集**的 Skill 工具、技能面块带 SKILL.md 路径与
    `command=`、绑定但当前环境缺失的技能 fail-closed 列为「不可用」。
  - **P2**：tools 白名单无效名静默丢弃（可能零工具）；API 直传逗号串不解析；duty
    截断 80→160（与 `_type_help` 160 对齐）；frontmatter 值单行化 + 原子写（换行/
    `---` 不再写坏 def）；`temp_pool` 同名守卫（recruit 跳过活跃池已有名）；临时工
    「·N」二次出勤的任务记录归一到基名；def/池文件落点统一 `loadn.loadn_home()`，
    **备份/恢复纳入** `engine-home/{agents,temp_pool.json}`（此前不在
    LOADN_WEBUI_HOME 内、备份不含）；UI 标注技能/资源绑定是软边界。
  - 对赌：`tests/test_dw_audit_fixes.py` 13 例（GC 有 retired 行/全 busy、FIFO+档案、
    LRU 重排+回写、受限 Skill 工具、改名摘 def、10 类校验、API 错误码、frontmatter
    转义+160、·N 归一）+ `test_backup.py` 1 例；`test_subagent_custom.py` 改按前缀定位
    子会话目录。
  - 不做：`state=busy` 并发排班（设计稿 v1 即出范围）；生产 223 份已交错的子会话
    transcript 不清理（不影响新派单）。

- **变更：自动续跑的判定主体换成轻量模型**（用户：「现在自动续跑的形式太 der 了，
  应该有一个轻量模型，根据每次回复后的文本，自动判断是否需要继续，而不是写一个
  循环」）。旧形式是清单规则循环：todos 未完成项 >0 就续、否则看用户连催「继续」
  ≥2 次才接管——模型把清单全标 completed 后任务没完也断；清单挂着未完成项时哪怕
  回复在等用户确认/批准也照续，每轮一句「继续执行任务清单」直到 25 次上限。
  - **新形式**（`integrations/autocont.py`）：turn done 后由轻量模型读「用户任务 +
    本轮回复尾部 + 上一轮续跑后的回复 + 清单未完成项 + 平台验收结果 + 已续次数」
    输出 `{continue, reason, next}`，判继续才投续跑消息（带判定理由与 next 指令）。
    模型通道复用 `titlegen`（火山方舟 OpenAI 兼容小模型），**真实模型冒烟 8/8**
    （部分完成→继续 / 等用户确认→停 / 最终交付→停 / 验收失败→继续且指令指向失败
    命令 / 问答答完→停 / 外部受阻→停 / 只给计划未执行→继续 / 重复上一轮→停），
    延迟 1.4–4.8s/轮（doubao-seed mini，2026-12-07）。
  - **硬护栏只有否决权**：开关关（会话级，默认关，不变）、连续上限 25、空回复不判、
    **判定期间用户发消息即接管不续**（新护栏——否则用户说「停，先改需求」后还会被
    一句「继续…」顶上来）、模型未配置/超时/输出不合规即停（宁可让用户说「继续」）。
  - 续跑提示改写（告诉 agent 判定依据：等确认要写明、完成要有最终交付）；验收失败
    前缀与手动消息清零计数保留；v0.7.59 的「继续」类短催促计数 `contlike` 退役。
  - 对赌：`tests/test_auto_continue.py` 9 例（链式/默认关/判定停/清零/判定中接管/
    空回复/跨 turn 证据）+ `tests/test_autocont.py` 7 例（解析宽松与保守边界、不可用
    即停、提示词拼装）；fake 引擎测试树不访问网络（判定器打桩）。
- **变更：规划按钮去掉，默认自动规划**（用户：「规划按钮去掉，默认就应该是自动规划」）。
  会话头部的 📋 三态按钮删除；档位仍可经 `PATCH /api/sessions/{sid} {plan_mode}`、
  建会话 `body.plan_mode`（修了显式 `0` 被吞成默认档的旧写法）与配置 `plan.default_mode`
  设置。**DB rev25**：存量 `plan_mode=0`（关）一次性归 2（自动；生产当日 305 个会话），
  kv `plan_mode_rev25` 保证只跑一次；新库列默认 2；`workspace.create_session` 汇聚点
  显式写默认档（Web/调度/webhook/渠道入口统一）。README 中英 / CONFIG 同步。
- **修复：分享/预览/导出 html 的 mermaid 图不渲染**（用户报障「分享导出的 md 和
  html，对 mermaid 没有渲染」）。此前分享页出图靠客户端：`mmd-boot.js` 动态加载
  mermaid（npmmirror CDN 优先/站内回退），前提是浏览器肯在 `CSP: sandbox` 里跑
  脚本、`'self'` 命中、CDN/站内脚本可达——任一环节因内核/网络/策略而异就只剩
  代码块（html 产物分享页 CSP 禁脚本更是永远不渲染）。桌面 headless Chromium 下
  三条路径都能出图、复现不出用户现场，故不再赌客户端：
  - **服务端预渲染**（`exporter/mermaid_svg.py`）：系统 Chrome/Chromium headless
    一次性把全部 ```mermaid 块渲染成 SVG（`--dump-dom` + 虚拟时间预算），经 SVG
    白名单重建（标签/属性白名单、事件属性全剥、href 仅 #片段、CSS 去 @import 与
    非 # 的 url()）后内嵌——分享页/预览/`convert_file` 导出的 html **零脚本、零
    外链、任何内核直接出图**（禁用 JavaScript 的浏览器实测 7/7 可见）。实测 7 图
    文档首开 1.4–2.2s、进程内 LRU 命中 0.14–0.4s；同时最多 2 个渲染子进程，抢不到
    不排队直接回退。加固：chrome 自带沙箱保持开启、`--host-resolver-rules` 整页
    断网、独立进程组超时整组回收、单文档 ≤60 块/单块 ≤2 万字符。
  - **CSP 收紧**：零脚本的分享页响应头从 `sandbox allow-scripts; script-src …`
    改为纯 `sandbox`；仅渲染器不可用（未装 Chrome/Chromium 的安装）回退 boot
    脚本路线时沿用旧 CSP。语法错块保留代码块（脚本路线同义）。
  - 回退路线 `mmd-boot.js` 加固：CDN 失败立即回退站内、2.5s 未到并发补站内，
    先到先用（弱网下不再长时间停在代码块）。
  - 顺手修 `_sanitize_html` 两处「解封」缺陷：`convert_charrefs` 还原后的文本原样
    写回，`&lt;script&gt;` 字面量会被还原成真标签（分享页靠 CSP 二层兜住、预览
    iframe 无 CSP 会执行）；属性值未转义，单引号包裹的 `"` 可提前闭合属性——现
    均转义输出。
  - 配置：`LOADN_MERMAID_CHROME` 指定浏览器可执行文件；`LOADN_MERMAID_PRERENDER=0`
    关闭预渲染（测试树默认关）。验证：单测 20 passed（含真渲染集成）+ 临时实例
    真实浏览器端到端 7/7（CSP/零脚本/零外链/零残留代码块/LRU 命中/预览同款）。
  - **子进程加固**（首推 72e2cb7 的 CI `webui` job 被拖到 30 分钟超时杀、exit 143
    ——runner 上有 node_modules+Chromium，真渲染集成用例真起了 Chrome）：①真渲染
    集成用例改 `LOADN_MERMAID_REAL_RENDER=1` 显式 opt-in，CI 永不跑；②`_run_chrome`
    只等 chrome 主进程退出、stdout 落临时文件（走管道要等所有持有写端的进程才见
    EOF）；③Linux 渲染进程带 `PR_SET_PDEATHSIG`（服务进程死亡即被内核回收），经
    极小 python 包装 execv 而非 `preexec_fn`（多线程进程 fork 后跑 ctypes 有死锁
    风险）；④超时整组回收有对赌单测（假 chrome 赖着不退+派生同组子进程）；⑤连续
    失败 3 次熔断 10 分钟，期间直接回退脚本路线（坏掉的渲染器不能拖垮分享路由）；
    ⑥`--disable-dev-shm-usage`/`--disable-crash-reporter`/`--timeout` 兜底。

## [0.7.87] - 2026-12-07

- **新增：产物置顶**（用户需求「很多中间产物并不需要，希望把某个产物置顶」）：
  产物卡新增图钉按钮，置顶的产物单独出现在面板顶部的「置顶」区（不再混在
  子任务/agent 分组里），多个置顶按最近置顶在前；重扫文件不丢置顶。
  DB rev24（`artifacts.pinned / pinned_at`，升级自动补列）+ `PATCH /api/artifacts/{aid}`
  `{pinned}`（契约快照已更新）；前端乐观更新、失败回滚提示。验证：单测+API 对赌
  （排序/重扫保持/取消/400/404）+ 临时实例真实浏览器端到端 10/10。

## [0.7.86] - 2026-12-04

- **修复：前端「重复回显」两根因**（用户报障「前端回显还是偶发重复」）：
  - **用户气泡持久双条**——`applyServerWindow`（v0.7.50 历史分页）用
    `id < 快照首条` 取「更早的本地历史」，而乐观消息 id 是负数、恒满足：任何
    服务端快照落地（turn 终态回填 / resync / 重进会话）都把乐观消息当历史拼进
    head，`mergeServerMsgs` 又按登记在尾部追加一份；快照含服务端副本时登记
    被清、head 那份却永远留下——直到重进会话。真实浏览器 + v0.7.85 bundle
    复现（页面自发一条→详情快照回填：1 条→2 条），修后 1 条。修：head 只收
    服务端消息（`id > 0`），乐观消息只归 `mergeServerMsgs` 管。真实 store 竞态
    harness 12 场景全绿（新增 D1 普通回填 / D2 长会话；10-26 验证过的 S1/S2 在
    回归期间实际已变双条——旧断言只查「恰好 1 条」，被 head 拼接绕过）。
  - **插话卡 + 转发气泡同文两现**——插话落在最后一轮 LLM 调用之后来不及注入
    时，`_finish` 把原话转发为排队消息「（运行中插话，转发处理）…」，但本轮
    blocks 里的插话卡没摘（09-23 起 34 次，近期样本大多卡片与气泡并存）。修：
    转发前从 blocks 剔除未消费插话块并广播 `steer_retracted`（live 即时摘卡，
    回放只剩排队消息一份）；中断路径同款；error/stopped 不转发、卡片保留。
- **测试：消息流竞态 harness 进仓**——`cd ui && npm run race-test` 一键跑 12 场景
  （S1-S10 吞消息 + D1/D2 重复回显；真实 zustand store，rolldown 打包，逐场景
  独立进程）。改 `sendMessage`/`mergeServerMsgs`/`applyServerWindow`/`resync`
  必跑（CONTRIBUTING 已写）。

## [0.7.85] - 2026-12-02

- **Breaking：Python 3.10 退役**——`requires-python` 提到 `>=3.11`，CI 矩阵改
  3.11/3.12，README/CONTRIBUTING/ATTACK_SURFACE 对齐。动因：3.10 用户装到的
  Pillow / soupsieve 有已知漏洞且升不上去（上游修复版均要求 ≥3.11，见
  KNOWN-ISSUES）。PyPI 上 3.10 用户将停在 0.7.84（pip 自动解析旧版）。
  顺带清掉 3.10 兼容残留 122 处（ruff `target-version` 改 py311 后的
  UP041 `asyncio.TimeoutError`→`TimeoutError`、UP017 `timezone.utc`→`UTC`，
  3.11+ 都是同义别名，零行为变化）；`asyncio.wait_for` 首响超时处保留
  `asyncio.wait`+手动清理的写法（对两代语义都安全，注释改为如实说明）。
- **变更：`release build` 选 ≥3.11 的基础解释器建 venv**（ops.py）——此前硬编码
  `/usr/bin/python3`，而生产机是 Ubuntu 22.04（3.10），包一提版本就装不上：
  - 解释器按序取 `$LOADN_BUILD_PYTHON` → `/usr/bin/python3` →
    `/usr/local/bin/python3.12|3.11` → `/opt/py312|py311/bin/python3.1x` 中首个
    版本达标的；找不到 exit 2 并打印指引。解释器树必须在沙箱可见路径
    （`/usr`、`/opt`）——uv 家目录树沙箱不挂载，引擎子进程会 exit 126。
  - wheelhouse 按 `lock 哈希-py312` 分键，预热也用同一个目标解释器
    `pip download`（轮子带 cpXY 标签不跨版本）；无后缀旧目录是 3.10 时代产物。
  - RELEASE.json 记录 `python`/`python_version`（`loadn-ops versions` 新列
    可见），`repair-venv` 复用；无此键的老 release（≤v0.7.84）仍走 3.10 旧路径，
    回滚与 L4 自救不受影响。
  - 生产 venv 随本版迁到 3.12.14（`/opt/py312`）；本地开发 venv 同步重建。
- **修复：文件编辑器宽度**——`.fe-root` 在 `align-items: center` 的 `.fp-body`
  下缺少横向拉伸，缩成工具栏内容那么窄（1440 视口下仅 140px）；补
  `align-self: stretch`，与预览态 `.fp-pre` 同宽（1408px）。

## [0.7.84] - 2026-12-01

- **修复：CI 转绿**（main 自 10-30 起每一次 push 都红——不是代码回归，是
  5 例测试隔离缺陷加三个 job 的命令/路径过期；排查方法见 docs/RELEASE.md
  「发版前的 CI 核对」）：
  - `test_a3_cli_wiring` 的 roundtrip e2e 经运行中的测试服务端往 **session
    共享**的保险库写入 `e2e-a3w`，而 `tests/security/` 按名称排在顶层用例
    之前收集——下游 `test_vault`（`rows[0]`）、`test_w0_security`（「不含
    password 子串」撞上 `has_password` 标记键）、`test_scheduler`
    （`tick()==1` 撞上残留的到期 job）全量必红、单跑必绿，此前被记成
    「时序类 flake」。修：e2e 用例结束即删自己写入的条目；三个用例改为
    只断言自己创建的那条。
  - `test_dw_bind` 硬编码宿主技能库里的 `web-hands-on`（干净环境没有）→
    在隔离的 `LOADN_HOME` 下自建技能。
  - `test_attachments::test_settings_env_injection` 只改扁平字段
    `resources.proxy`，而资源条目（custom_services）才是 SoT，同名 env 的
    空值把它盖成 `LOADN_PROXY=""`→ 两处同步。
  - secrets job：gitleaks 命中测试里的假 key（v0.7.34 引入、未入白名单）→
    `.gitleaksignore` 补指纹。
  - audit job：`pip-audit -e` 已被 pip-audit ≥2.9 移除，job 自那时起必红，
    与有无漏洞无关 → 改为装 extras → 冻结 → 逐包审计，并接受手动触发。
  - mutation job：`canary.py` / `net_policy.py` 早已迁入
    `loadn_webui/security/`，CI 仍传旧路径 → 脚本报「无结果」→ 下限门必红
    → 改路径（杀伤率本身不降门禁）。
  - 纠正误诊：本地所谓「6 例提示词断言欠账」是 loadn 会话环境里的
    `LOADN_STEALTH=cc` 让伪装模式生效所致（去掉后全绿），CI 上从不红。
- **修复：Grep 工具 rg 后端带目录前缀的 glob 落空**——`_via_rg` 启动 rg 时
  未指定工作目录，而 rg 的 `-g` glob 相对其进程 cwd 匹配：搜索根 ≠ 引擎
  进程 cwd 时，`glob: "sub/*"` 这类带目录的过滤全部「无命中」（rg 13 实证；
  无 rg 的环境走纯 Python 兜底不受影响，故 CI 长期不现，只有装有 rg 的
  开发机会红 `test_grep_include_matches_subdir`）。修：以搜索根为 rg 工作目录
  （单文件不切）；相对 `path` 改以工具上下文 cwd 为基准，不再依赖引擎进程 cwd。
- **已知未决（待拍板）**：Python 3.10 下 `Pillow` 停在 12.3.0（42 个已知
  漏洞）、`soupsieve` 停在 2.10（3 个）——上游修复版均要求 Python ≥ 3.11；
  CI（3.12）解析到 13.0.0 / 4.1.3，审计 0 漏洞。是否把 `requires-python`
  提到 3.11 待定。
- **修复：审批「批准即注码」+ 进会话补拉审批**（综合复盘实证：后端 SSE
  推送 ≤1s 无延迟，病在两端——①批准后一次性确认码只显示在浏览器卡片，
  要用户手工抄码打字发给 agent，批准→执行 p50=64s/p90=209s，agent 等不到
  码就重新发起：同动作最多 6 次、11 月 52 条里 19 条批准从未执行、全量
  75% 过期；②切会话/回前台不补拉审批且上一会话列表残留，pending 卡片
  该出现时没出现）。
  - Web 批准后平台立即把码注回会话（与 Telegram 渠道同款：运行中插话、
    否则排队新 turn），卡片改为「已自动发给 agent」留底提示；注入失败
    不回滚批准，退回手工转述兜底；
  - 进会话/回前台补拉审批并清空旧列表；
  - 投递入口新增 `no_plan`：平台通知（审批码注回/定时唤醒）不参与规划
    判定——为默认「自动」规划档铺路（否则带对账包装的唤醒消息必进
    规划轮）；
  - 顺带修存量笔误：出网类审批未带 `ttl_s` 时批准引用了不存在的
    `egress_grants.DEFAULT_TTL_S` → 500、审批卡待审到过期（唯一生产
    创建方恒带 ttl_s 故潜伏），改交 `grant()` 取模块默认。
  - 命令行侧批准后提示同步：告知 agent 确认码将由平台自动送达、不要
    重复发起审批，并留手工兜底句；README 规划相关描述同步（新会话默认
    自动、规划轮只读由平台强制、打回修改）。
  新增 5 用例（注码入会话且码仍一次性/否决与无码动作不注入/注入失败
  不回滚/no_plan 严格对照）。
- **改进：新会话默认开启「自动」规划档**（综合复盘：生产 289 个会话里
  287 个规划从未开启，规划能力等于不存在——反转 rev22「默认关」的取舍；
  「沦为批准机器」的顾虑交由判定精度与卡上放弃/打回化解）。
  - 新配置 `plan.default_mode`（0/1/2，默认 2；非这三值拒绝启动），只
    作用于新建会话，存量不动；`POST /api/sessions` 可带 `plan_mode`
    显式指定；
  - 定时唤醒、审批码注回等平台通知投递带 `no_plan`，不参与规划判定——
    否则带对账包装的唤醒消息（远超字数阈值）每次都会把值守/巡检会话
    拖进规划轮。
  新增 4 用例（默认档来源与显式覆盖、坏值不留半成品会话、首条消息按
  形态分流、唤醒不被劫持）。
  - **判定器修正**：强任务动词（调研/对比/审计/重构/实现…）出现在句子
    主干（前 18 字）时优先于「≤16 字=轻指令」的字数门；追问形态（做完
    了吗/用什么）排除；补英文动词与领域名词（代码/仓库/项目）。生产
    回归：近 30 天 69 条首任务通过率 57% → 76%，新增触发逐条为重任务
    （含此前被漏判、用户重复发起 5 次的背调调研），无明显误伤。
  - **计划卡「打回修改」+ 修订轮修复**：卡上写意见即重新规划，平台把
    未批准的上一版计划带进修订轮、要求逐条回应后输出完整新版（版本号
    递增）；修复 rev23 自动档遗漏——未裁决计划在场时，短修订意见被判
    「轻量」当普通消息直接执行，绕过重新规划。
  - **宪法补规划纪律**：§2.2 由一句「建任务清单」扩为完整纪律——该规划/
    直接做两类情形、平台规划轮怎么走（含「没被拦进规划轮≠不用规划」）、
    计划粒度「做什么+改哪里+怎么验证」、正反例。新会话生效；存量会话在
    改角色/技能时重渲染，此前由平台自动档兜底。
  - **规划轮只读强制**（此前仅提示词自律，而计划卡向用户声明「未动任何
    文件」）：两道闸——①引擎层：规划轮启动参数禁用 Write/Edit/NotebookEdit
    与子代理派发 Task；②策略钩子层：按工作区标记对 Bash 过只读白名单门
    （重定向/命令替换/跑脚本/写文件的 git 子命令一律拒，拒绝理由提示
    「写进计划的验证步骤，批准后再跑」）。规划提示同步说明强制范围，并
    要求每步「做什么+改哪里+怎么验证」。**未覆盖**：MCP 写类工具（浏览器
    点击/发信等）与重启收养中的规划轮后半段（引擎层禁用仍有效，钩子门
    缺席）。
- **测试：契约面快照补 @提及两端点**（v0.7.83 DW-12 提交欠账，非本批功能
  变更）；引擎桩 `FakeEngine.submit` 签名跟随 `no_plan` 接口——全量回归
  暴露 6 处缺参（单跑即 TypeError），修后归零。
- **文档：全仓文档对账（基准 v0.7.83 / main，零代码改动）**——CHANGELOG
  13 处节日期对齐标签日期、补 0.7.56–0.7.59 四节（「跨 turn 断链修复」由
  0.7.59 归位到 0.7.56）；README 中英补「调度、验收与审批」小节，未发版
  能力逐处标注；RELEASE / EXTENDING / PROTOCOL / ARCHITECTURE 对齐实现
  （版本单一真源门与脏树门禁、hooks 载荷与超时语义、argv `--` 终结符、
  默认沙箱档为 off）；KNOWN-ISSUES 补 8 条；CONTRIBUTING / SECURITY /
  CITATION 事实修正；测试数统一为 1884。

## [0.7.83] - 2026-11-20

- **修复：调度 label 机器 slug 防御 + done job GC + replace 防重**（生产
  实证 storainbow 单步门控：label=pipeline-halt 的 kebab-case 机器标识直出
  会话流「【定时唤醒 1/1】pipeline-halt」不雅；31 步管线堆 70+ done 尸体
  行；上游重跑整批时旧 job 成对重复投递）。三件：
  - `display_label()`：纯 kebab-case label 视为机器 slug 不直出用户面——
    回退取 prompt【标题】短语，都无则「定时任务」；`_wrap` 消息头与
    `_settle` 的 SSE/notify/destination 三面统一；
  - tick 顺手 GC：done job 保留 7 天后清理（审计另有链，本表非审计真源）；
  - `schedule add --replace-same-label`（CLI+双 API 端点）：同 label 且
    active 的旧 job 先删（paused 不动——用户手动暂停的意图优先）。
  新增 4 用例：slug 三态/投递集成（slug 不现于消息）/GC 保留窗/replace
  防重与 paused 豁免。生产存量 71 行 pipeline-halt 尸体已清。storainbow
  侧 label 人话化（「管线拦停·项目N步骤M」）已同车落地。
- **新功能：@ 提及数字员工**（DW-12）：Composer 输入 @ 弹选择器，按
  「选择次数 × 时间衰减」加权排序（score = min(cnt,50)+8·e^(-age/14d)，
  频次主导、两周半衰近期加成、无记录者部门序殿后）；org_mentions 表
  SCHEMA 自愈；浮层键鼠双通道（↑↓/Enter/Tab/Esc/hover）；选中替换并
  上报（5 分钟 TTL 缓存 fire-and-forget，失败静默降级）。
- **修复：数字员工名单热更新**（DW-11 复盘：可派名单原在装配时快照，
  存量会话看不到 org CRUD 新增员工，只能新开会话）：agent defs 目录
  指纹脏检查（路径+mtime_ns，未变零开销）+ TaskTool schema enum 热刷新
  + task() 入口点名兜底（enum 尚旧但点名新员工时再脏检查，命中即派）。

## [0.7.82] - 2026-11-17

- **修复：记忆抽取通道跨会话 boundary 死锁**（生产实证：会话轮换恢复
  协议注入的【定时唤醒】头/handover 段被记忆抽取锚定后，锚在后续会话
  永远失效——抽取通道每轮空转，记忆功能静默死锁）。修复四件：
  锚失效回落全量+推进并留 `memory_boundary_reset` 审计痕；直写/忘掉
  分流前置（不再依赖抽取通道）；引擎注入段/【定时唤醒】头/handover 段
  过滤（平台协议文本不再进入候选）；空段 `memory_extract_noop` 观测。
  +5 跨会话回归用例。
- **修复：审批接线单一真源+fail-fast**（11-04 生产实证：`r account`
  子命令审批 flag 手工双写漏声明——enforce 下死锁、warn 下静默绕过，
  审批门被架空）。落地：`R_GATED_COMMANDS` 注册表单一真源 +
  `_add_approval_args()` 统一注入；门函数 hasattr fail-fast（接线错误
  即刻拒 + wiring_error 审计，区别于用户态拒绝）；`--del` 补
  `account_delete` 门（此前删除比写入还松）+分支前移防意图吞掉；
  网关死代码复活（G5）；`wd r` 品牌残留清理。新增
  test_a3_cli_wiring 9 用例（注册表遍历/双部署 fail-fast/`--del` 门/
  roundtrip e2e）。
- **修复：webhook 触发文案对齐 GC-4 对账口径**——「无损续作」改为
  目标对账（对账基准优先）+证伪路线不重走。
- **测试：契约面快照补 v0.7.74 Plan Mode 两端点**（发版欠账 regen，
  stash 对照证实为基线漂移，非功能变更）。

## [0.7.81] - 2026-11-12

- **新功能：定时任务值守豁免（exempt_dormant）**（生产实证 c5cb 虚拟币
  盯盘任务：15 分钟/次连跑 790+ 轮，无行情时短值守回复是**正常形态**，
  v0.7.72 的 dormant 值守门「连续 5 轮短回复自动暂停」对它每 75 分钟
  复发一次误伤——自动暂停后任务停摆直到用户发现手动恢复，恢复后又
  必然再停）。三件：
  - db rev23：`scheduled_jobs.exempt_dormant` 列（用户显式声明预期值守）；
  - dormant 门达限时过滤豁免 job——全部豁免则静默（不暂停不推送）；
  - 任务编辑表单新增「值守豁免」勾选（适合 7×24 监控/盯盘类任务）。
  存量盯盘任务已在生产库直接打上豁免。

## [0.7.80] - 2026-11-10

- **修复：上传前端预检**（生产实证：2GB 改限后 snowball zip 上传失败，
  前端零预检——超限文件白传一路才被 413，公网链路上传一半断连只见
  「上传失败」分不清原因，服务端日志连失败记录都没有）。修复：
  client.ts 导出 MAX_UPLOAD_BYTES（与后端对齐）+fmtBytes；聊天附件
  （Composer）与文件管理（RightPanel）双入口预检——超限直接标错/弹
  提示不发请求；附件 chip 错误态可见面显示原因（此前只有 hover 提示）。

## [0.7.79] - 2026-11-10

- **优化：上传上限提升至 2GB**（用户拍板「至少允许 1G」）——页面上传
  通道 50MB→2GB、沙箱/直通道（ingest）200MB→2GB 对齐。实现本就分块
  流式写盘（1MB chunk）无内存压力；前端 fetch 无超时（大文件慢传不
  被掐断）；超限仍 413+清理半成品。

## [0.7.78] - 2026-11-06

- **优化：技能建议卡价值门（VA）**（用户反馈「很多教导完全没有价值，既
  不能复用于现在的任务也不能复用于全局」）。定谳：LLM 精判（v0.7.70 批）
  只判「是不是教导」（teach/correct/reject），无「值不值得存」维度——
  会话内意图澄清（「我是想让你做 X 不是 Y」）判 correct 无误，但歧义
  一次性、新会话不会再遇同样场景，存成技能=零复用价值的噪音卡。修复：
  判定 JSON 增第三键 `reusable`（few-shot 正反两例+必须输出三键），
  `reusable=false`（意图澄清/任务专属细节/一次性场景）或模型漏键均
  fail-closed 视同 reject 不出卡。真机四样本全过：生产样本（「我是想
  让你排查名字问题不是召唤子代理」）→ reject；venv 通用纪律 → correct；
  「改完先跑测试」→ teach；「这个任务别动 config.yaml」→ reject。

## [0.7.77] - 2026-11-06

- **修复：数字员工点名派发「人卡合一」**（生产实证 9b71 会话：Task
  subagent_type=郑明衡/林知夏/周砚——员工 persona/职责/技能绑定全部
  生效（子代理思考里以员工身份自述），但 agent_name 恒从临时工池取名
  （陈沐阳）——UI 派发卡/思考归属/文字归属全显示池工名，点名与出勤
  「人格分裂」）。修复：SubagentManager 保存自定义类型键集
  （custom_types，org 员工 def），task() 派发时 subagent_type 命中
  自定义类型即以员工名为 agent_name（同回合同名并发防撞追加 ·N）；
  池取名只服务内建类型/未点名 general 派发。修后点名郑明衡→全链
  显示郑明衡。

## [0.7.76] - 2026-11-06

- **修复：自动续跑断链三层根治**（生产实证 6bfa「分析webui缺失功能并补齐」
  会话：auto_continue=1 但 agent 三个 turn 零 TodoWrite，续跑主判据
  （清单未完成项）恒空，用户被迫逐轮手动催「继续啊，自动续跑」）。
  - **AC-1 信号源建立**：开启自动续跑的会话，每 turn prompt 尾部轻量
    注入清单纪律——先用 TodoWrite 建清单、每完成一项立即更新状态、
    平台以清单为接力依据。此前信号源完全靠模型自觉，不建清单则
    续跑机制形同虚设。
  - **AC-2 催促判定放宽**：contlike 从「全匹配光杆动词」（^(继续|接着…)
    [。！]?$）放宽为「继续/接着类开头或含『续跑』字样+≤24 字」——带
    语气的真实催促（「继续啊，自动续跑」）此前不计入，v0.7.59 兜底
    （≥2 接管）恒 0 够不着。
  - **AC-3 降阈接管**：新增 `todos_ever` 永久标记区分「从未建清单」
    （agent 零 TodoWrite）与「建过但已全完成」（快照全完成即清，二者
    在 todos: 键上不可区分）——前者用户催 1 次即投「建清单引导」续跑
    轮；后者维持 ≥2 阈值防误续（0253 场景语义不变）。

## [0.7.75] - 2026-11-06

- **新功能：预览内联编辑（FileEditor）**——文件预览工具条新增「✎ 编辑」：
  零依赖语法高亮编辑器（自研 tokenizer，9 语言族：js/py/css/html/sh/
  yaml/md/sql/纯文本），Ctrl+S 保存+未保存标记，保存即回预览——临时
  微调不再只能靠 agent 改文件。

- **优化：规划模式三态化（plan_mode rev23）+ 弹出时机与卡片交互重做**
  （用户反馈：要自动判断/弹出不及时/卡片简陋/提问只能手动回）。
  - `plan_mode=2` 自动档（新增，启发式判定）：编号列表结构/多动作动词/
    超长输入触发规划轮，轻量指令直答不打扰；沿用 0=关/1=一律。
  - **弹出不及时根因修复**：client.ts SSE `plan` 事件漏订阅——计划收割
    只发 SSE 无轮询兜底，前端只能等重进会话补拉才见卡；已补订阅。
  - **计划卡交互重写**：步骤勾选/行内编辑/全选；风险折叠；计划
    Markdown 一键复制；**待确认问题逐条输入框答复**（answers 随批准
    注入执行 turn——提问不再只能手动发消息回复）。

- **样式：mtab（消息类型 tab）上圆下直+下沉 1px 融入内容区**——浏览器
  tab 惯例，消除选中态下半圆角+accent 软底的浮起怪异感。

- **优化：产物卡元信息**——新增原始文件名+三档相对时间行（今天 HH:MM/
  昨天/MM-DD，tooltip 绝对时间）——哪轮对话生成的产物扫一眼即对上。

- **修复：release build 冒烟端口动态化**——固定 8799 被占即 bind 失败
  假超时（生产实证：decting 会话 probe_server 长占 8799 致 v0.7.74
  build 冒烟假超时）；改为空闲端口探测。

- **文档：README 双语重写**——2 张 GIF 实拍演示（工作台/admin 中心）+
  11 张截图巡览+亮点矩阵+规划模式章节；14 项素材全部 playwright 实拍
  入 docs/assets。

## [0.7.74] - 2026-11-05

- **修复：CLI 保险库写入死锁（转派 14ad 会话实证）**——双层根因：①`r
  account --set` 走审批门（account_write enforce）但子命令 argparse 未
  定义 `--request-approval/--confirm`——门要求参数、参数 unrecognized，
  写入路径完全堵死；②CLI 冷路径 `CONFIG.server.token` 恒空
  （resolve_runtime_token 只在 serve 进程跑）→ 审批 HTTP 401。修复：
  补参数定义（email 子命令同款）+新增 `_runtime_token()` 回落直读
  var/server_token（审批门/file 通道/kill-all×2 四处统一）。roundtrip
  实证：request-approval 建审批 → approve 得码 → confirm 写入 → 读回
  全链 PASS。

- **新功能：规划模式（Plan Mode）——复杂任务先出计划待批准，Claude Code
  plan mode 的平台化**（用户需求：补齐执行前规划+交互式确认能力）。调研
  3+ 来源交叉后落地：plan=只读探索+结构化方案+用户裁决后才执行；反面
  教训（人类沦为「批准机器」）→ 默认关，会话头「📋 规划」开关显式开启。
  - **触发**（rev22 sessions.plan_mode）：新任务判定——todos 在场（任务
    进行中）或 30 分钟内有活动（连续对话）不触发；未裁决计划在场时新
    消息=修订意见，自动再进规划轮（计划 v2/v3…循环修订）。
  - **规划轮**：平台 wrap prompt（只读盘点+禁止写改删+计划以 ```plan
    JSON 块结尾）；turn done 收割解析（容错）→ kv plan:{sid} + SSE。
  - **计划卡**（消息流顶部）：目标/步骤/涉及文件/风险/待确认问题+
    「批准并开始执行 / 放弃」；修订不走按钮——直接发消息（卡片文案指明）。
  - **批准执行**：计划步骤转 todos（与自动续跑同源）+ 投执行 turn（任务
    原文+计划全文+「用户已批准」）；todos 在场天然防再进规划轮（防环）。
    模型未守约（无 plan 块）→ fallback 卡（原文摘要可见，可放弃/重规划）。
  - 对赌 test_plan_mode 7 例（解析容错/触发矩阵/开关 roundtrip/approve
    注入+防环/abort/收割与 fallback）；playwright mock 8 断言 ALL-PASS
    （卡片渲染/三行段/批准 POST/裁决后消失）。

## [0.7.73] - 2026-11-03

- **修复：会话文件树截断致 work 文件整批不可见**（生产实证 a302 会话：
  用户当日产出的 maoni_*/storainbow_*/zhuque_* 系列在文件树里全部消失）。
  根因=tree() 收集 4000 条止损后排序截断 2000，而实验安装的虚拟环境
  （work/lora-verify/venv 38884 文件、vllm-venv 82255 文件的 site-packages）
  吃光配额——字母序排在 venv 之后的用户文件全部被挤出树。修复=跳过清单
  扩 venv/-venv/_venv 形态与 __pycache__（环境产物零浏览价值，连目录壳
  不进树）；a302 真实工作区验证：用户文件全量回归可见、venv 零泄漏。
  对赌 test_tree_skips_venv_and_pycache（各形态 venv+排序最尾文件仍可见）。

## [0.7.72] - 2026-11-03

- **新功能：值守轮平台兜底（DORMANT）——软指令管不住的，平台确定性兜底**
  （生产实证 2026-11-03 c5cb 虚拟币会话：GC-2 偏执自检注入完整生效，agent
  仍输出「## 唤醒 405 · 值守轮 / 零交易」共 25 字 + `python3 -c` 更新
  state.json round 字段式假动作——400 轮行为先例压倒 2KB 指令；agent 早年
  列的 A/B/C 裁定菜单沉在值守海洋里用户从未被通知，任务按 15 分钟一轮
  空转烧钱）：
  - **检测器**：定时唤醒轮 turn 收尾判回复长度——< 240 字（说不出做了
    什么=值守形态）→ kv 连击 +1；实质回复 → 清零；非唤醒轮不参与。检测
    主轴是回复长度而非工具调用数：值守轮常带自我记账假动作（工具轴可被
    `python3 -c` 绕过），与 GC-2「对账拿不出具体事实=失败」同源判据。
  - **达限动作**（连续 5 轮）：自动暂停本会话全部 active 非系统 job +
    推送通知（「多半是在等一个你没看到的问题或市场事件」）+ 审计
    （action=dormant_auto_pause）——复用 await 暂停/恢复通道，用户回会话
    一句话即自动恢复。
  - **值守预警注入**：连击 >0 起每次唤醒注入「已连续 N 轮 + 再值守 M 轮
    将自动暂停 + 出路（裁决标记/实质动作）」——给 agent 自救窗口。
  - 对赌 test_dormant_gate 3 例（累积/清零/非唤醒轮不动；达限暂停+记账+
    推送+恢复；_wrap 预警注入与零开销）。

## [0.7.71] - 2026-11-02

- **新功能：平台验收 gate（AV）——「Done = 验收绿，不是 agent 停止」**
  （来源：本平台 20261102_1751 会话《防止 AI Agent 虚假汇报完成的系统
  架构调研》的 P0 建议。调研实证：生产案例 agent 自报完成率 95% 而
  外部验证仅 60%、静默失败 35%；业界共识=确定性 gate 优先于模型判断、
  验收 channel 放 agent 权限边界外）：
  - **AV-1 验收命令**：会话属性面板配置 ≤5 条命令（DB 真源，agent
    不可见不可改），每轮 turn 完成后平台在工作区以独立进程组执行，
    退出码即裁决（单条 120s/总 300s 超时杀整组）；结果随 turn 终态
    原子落库（`turns.verify_json`）+ SSE 下发，失败推送通知+审计
    （type=verify）。
  - **AV-2 完成声明预检**（G1 式零 LLM）：未配置验收的轮次，自述
    「任务完成/全部交付」但本轮零写工具/零产物变更 → claim_noop 标记
    （T1 幻觉自报/T2 静默失败的廉价信号；宁可漏检不误标）。
  - **AV-3 续跑联动**：自动续跑判定前检查上轮验收——失败 → 续跑指令
    先带「先修复验收再推进」；claim_noop → 「先核实交付物真实存在」
    （防「验收失败但续跑照旧推进」的虚假完成循环）。
  - 前端：属性面板「平台验收」配置区 + 消息流验收徽标三态（通过绿/
    失败红可展开命令输出/空转黄）。对赌 test_acceptance_gate 8 例
    （执行器退出码/cwd=工作区/超时杀组/零开销/审计/claim_noop 三态/
    续跑联动/API 闸）。
- **修复：egress 会话通道端口泄漏（EG-R1）**（生产实证 2026-11-02：进程
  存活半天积累 5-7 个会话级回环端口，监控面板逐个 HTTP 探测飘 502——
  会话归档/长期不用后端口常驻到进程重启）：三路回收——①会话归档/删除
  即关（sessions 路由钩子 close_session）；②空闲 2h 惰性回收（每次
  ensure 新通道时顺带扫，活动时间在每次连接到达时刷新）；③close_session
  幂等可重开（活跃隧道连接不受影响自然收尾）。对赌
  test_egress_session_reap 4 例+egress 面 60 passed。
- **工具：dev server 泄漏治理**（同一事件里扫出 22 个存活达 7 天的
  泄漏 vite dev——playwright verify/截图脚本起 `--strictPort` dev
  server 异常退出后无人收尸）：①`scripts/reap_dev_servers.py` 按
  cwd+dev 特征指纹扫描清理（默认干跑，--kill 执行；本次实战 22/22 全清
  复验归零）；②`scripts/verify_lib.py` 一次性 dev server 骨架（空闲
  端口自动分配+进程组管理+finally 必杀，esbuild 子进程不漏），后续
  verify 脚本统一改用。
- **新功能：目标契约（Goal Contract）——对抗定时唤醒 agent 的路径循环与
  目标漂移**（生产实证两例：虚拟币对冲会话 483 轮盯盘叙事每 15 分钟自我
  强化、worldquant 修完配置从不回头验证顶层指标。根因=几百轮历史叙事
  压倒 1KB 唤醒词，PROGRESS.md 过程叙事被当作行为指令，反问只是会被
  下一次唤醒冲掉的聊天气泡）。四件：
  - **GC-1 目标结构化载体**：`scheduled_jobs.goal` 列（db rev20，任务
    目标+成功判据，创建/编辑定时任务可填）+ 会话 `state.json` 三字段
    （`goal`/`success_criteria`/`falsified_routes`，agent 按宪法自维护）；
    job.goal 优先，回落 state.json。
  - **GC-2 对账式唤醒**：`_wrap` 重写——目标契约置顶注入（先于唤醒词），
    要求本轮第一段输出目标对账（现状拿数字说话/上轮真实贡献/本轮增量，
    空话复读=失败）；目标未记录时引导首轮立标；第 5 次唤醒起注入偏执自检
    （换本质不同的路线或请求裁决，禁止重复同质动作）；心跳巡检跳过目标块。
  - **GC-3 反问闭环（【等待用户裁决】）**：agent 回复行首带该标记 →
    平台自动暂停本会话全部 active 定时任务+审计+推送通知；用户答复
    （post_message）自动恢复（过期 cron 重算 due_at，手动暂停的不误恢复）。
    反问第一次有了平台级后果，不再是 15 分钟后就被冲掉的气泡。
  - **GC-4 轮换 anchor 目标置顶**：上下文轮换的交接 anchor 把目标契约
    三字段注入在一切过程叙事之前（「我是谁/为什么在这」先于「我刚才在做
    什么」），尾部叙事降级为背景；尾句从「无损续作」改为「续作先对账，
    过程与目标脱节以目标为准」。
  - 宪法模板 §2.1 补 state.json 契约字段约定 + §2.8「目标优先」四条硬
    纪律（立标/对账/证伪记账/反问优于硬干）；API 与定时任务表单支持 goal
    （≤2000 字）；答复到达时前端 toast 告知恢复数。

## [0.7.70] - 2026-11-02

- **新功能：技能学习卡 LLM 精判**（用户定调：字符串判定多不靠谱，像短
  标题一样用低成本模型）：正则降级粗筛（不命中的轮零 LLM 调用），出卡前
  用火山方舟 doubao-seed-2-0-mini（titlegen 同通道）精判——判
  reject/调用失败卡不出现（fail-closed「不准就别出」）；判真则 kind 修正
  +LLM 提炼规则替换规则节（告别原话复读）。真机实证 4/4（巡检续作样本/
  报错求助均 reject，真纠正/教导正确）。配套：纠错检测三重收窄（系统
  标签头/否定前缀「不要重做」≠「你错了重做」/纠正词限前 200 字）。
- **修复：首响限时兜底**（生产实证 GLM 网关偶发挂死 500-1231s，用户
  「等待首响应好几百秒」）：定谳引擎侧无罪（spawn→就绪 ≤1s），根因=
  httpx read=None 无限等+retry 不覆盖挂死。首 chunk 前 >240s 判挂死
  断开重试走既有退避；首 chunk 后不限时（思考型流中段长静默不误杀）。
  途中修两个 3.10 深坑：asyncio.TimeoutError≠内建 TimeoutError（重试
  白名单误判）、wait_for 取消 async generator 时 CancelledError 穿透。
- **修复：审批批准后一次性确认码不显示**（生产实证 #133/#134，靠明示
  授权兜底）：根因=卡片只渲染 pending 状态，批准即从过滤器消失，明文码
  无处渲染。改为批准且本地持码→降级「已批准+确认码」卡（绿徽标+大号
  码+手动关闭，SSE 刷新不丢）。
- **修复：子代理文字卡正文排版**（用户反馈「边距都没有特别丑」）：
  .sub-text-body 补 60 行 .md 同款排版（悬挂缩进列表/mono 序号徽标/代码
  胶囊/引用色条）；顺手修 mdCode 透传 react-markdown node 对象成
  `node="[object Object]"` DOM 脏属性（全 md 面受益）。

## [0.7.69] - 2026-10-30

- **新功能：分类图标选择器全量化**（用户反馈：cat-editor-grid 图标太少且
  混杂 emoji）：icons.tsx 新增 53 枚 feather 同源线性图标（几何契约 24
  viewBox / stroke 1.9 / round cap），选择器从 19+16emoji 扩到 **101 枚分
  10 组**（工作事务/研发技术/AI 智能/研究分析/文档写作/媒体影音/通信社交/
  商业金融/环境出行/标识其他），彻底去 emoji（存量 emoji 值渲染兼容保留，
  手输不炸）；组标签跨全列+网格限高 272px 滚动+全量中文悬停标签；
  NAME_HINTS 空间名智能兜底增补 9 类关键词（日程/媒体/财务/安全/邮件/购物/
  天气/音乐/奖项）。验证：tsc/oxlint/build 三绿+playwright mock 9 断言
  ALL-PASS（101 按钮/零 emoji/10 组标题/SVG 几何全在场/选中取消/
  POST icon=coffee/存量 🚀 兼容/限高滚动）。

## [0.7.68] - 2026-10-28

- mermaid 按需引用+npmmirror CDN 优先/站内回退——无图文档零 JS。

## [0.7.67] - 2026-10-28

- 分享域 mermaid 资产预压缩 gzip——5.5MB→1.2MB 零运行时 CPU（路由层惰性
  预压缩 .gz，FileResponse 直挂 Content-Encoding）。

## [0.7.66] - 2026-10-28

- 分享域 mermaid 资产可达——/share/assets 路由前置（动态段吞静态前缀修复）
  + 分享专域外层 nginx 仅转发 /share 适配。

## [0.7.65] - 2026-10-28

- 分享页 mermaid 渲染统一——mmd-boot.js 外置化+CSP sandbox allow-scripts /
  script-src 'self' 三层加固。

## [0.7.64] - 2026-10-28

- 预览与分享统一静态渲染——静态 TOC 零 JS+宽度自适应（860→1180/1480 两栏）
  + 预览 iframe 化（file?render=html 同 convert）+ mermaid 预览变体。

## [0.7.63] - 2026-10-28

- md 预览 TOC 左侧悬浮侧栏化——sticky 跟随+scrollspy+窄屏圆钮收起。

## [0.7.62] - 2026-10-28

- md 预览目录导航 TOC——可折叠目录卡+点击跳转+scrollspy 高亮。

## [0.7.61] - 2026-10-28

- mermaid 中文节点文字下半截被裁修复——foreignObject overflow visible+
  渲染后测量。

## [0.7.60] - 2026-10-28

- **新功能：文档/消息中的 mermaid 流程图自动渲染**（用户需求：536e 会话
  生成文档里的 flowchart 自动识别解析）：md 渲染面（FilePreview 文档预览/
  ChatStream 消息/SubtaskTab/MemoryTab/SkillEditor）统一挂 code renderer——
  ```mermaid 代码块 → <Mermaid/> 组件渲成 SVG 流程图。mermaid 12 懒加载
  （动态 import，首个图表块出现才拉，~100 独立 chunk 不进主包）；语法错误
  优雅降级（原文+错误行，不白屏）；主题跟随（dark/base）；securityLevel=
  strict。playwright 实测 536e 真实 report.md：subgraph/中文/<br/> 全渲
  （3/3 PASS：真实块 SVG/坏块降级/普通代码块无扰）。

## [0.7.59] - 2026-10-28

- **修复：自动续跑「继续」意图接管**——todo 信号断供时（清单未建，或被
  全部标 completed 后模型不再汇报），此前续跑判定恒「无未完成」不投递；
  现无清单证据但用户连发 ≥2 次裸「继续」（contlike 计数），平台即接管
  续跑并引导重建清单恢复信号。test_auto_continue 补接管路径用例。

## [0.7.58] - 2026-10-27

- **修复：系统提示「工具使用要点」漏列 Skill**（实证 2026-10-27：Skill
  工具已注册，但要点表未登记，模型以系统提示为权威自判「无 Skill 工具」，
  连续 3 个会话绕道 sandbox MCP / Read 仓库裸干）：补登记 Skill 要点；
  Task 条目同步注明子代理无 Skill 工具面、skill 评估责任在主 agent。
  对赌：工具面含 Skill→要点必列；不含→不得出现（防硬编码）。

## [0.7.57] - 2026-10-27

- **新功能：工作区宪法暴露库内未挂载 skill 名单**——模板渲染新增
  `{{SKILLS_UNMOUNTED}}`（禁用不计，全挂载=无），agent 可据此主动提示
  用户补挂（生产实证：deep-person-recon 在库未挂载，agent 如实说没有）。
  仓库真源模板回灌数据根定制版，开工纪律四条进产品防漂移。

## [0.7.56] - 2026-10-27

- **修复：自动续跑跨 turn 断链——todos 快照持久化**（生产实证 20261026_0253
  finhack 会话：开了自动续跑首续即断，kv autocont 零痕迹）：根因=清单往往
  是早前 turn 建的，续跑 turn 里模型不重发 TodoWrite——宿主侧 at.todos
  为空，_maybe_auto_continue 误判「无未完成」不投递（todos 状态此前只在
  turn 内存，不跨 turn）。修复：①_todos_persist 同步写 kv todos:{sid}
  持久快照（清单全 completed/cancelled 即清，防陈旧快照未来误触发）；
  ②_maybe_auto_continue 本 turn 未动清单时回落持久快照判定。对赌 +2
  （kv 回落续/无快照绝不续）+生命周期 2 例；引擎面全家桶 97 passed。

## [0.7.55] - 2026-10-27

- **新功能：Kimi 联网搜索双档 + Tavily 搜索 + ScraperAPI 抓取（三资源同批）**
  （用户需求：接入 Kimi 开放平台联网搜索 Basic/Pro、Tavily Search、
  ScraperAPI 抓取代理）：①**Kimi 双档**——种子卡 kimi_search（vault
  svc:kimi_search，端点锚字段 kimi_search_base）：Basic（/v1/tools/search，
  标题/链接/摘要+可选整页正文）与 **Pro 推荐**（/v1/tools/search_pro——
  模型先读正文再挑与查询最相关的内容片段 chunks 按相关性排序，附带
  authority 来源权威性；sites ≤5 站点限定+time_window 时间过滤；问答/
  RAG/报告场景 token 降一个量级）+kimi_fetch（单页→Markdown）；CLI
  `r search --via kimi`（Basic）与 `--via kimi_pro --sites a.com,b.com
  --tw 2025-10,2025-12`（Pro）；②**Tavily**——种子卡 tavily（svc:tavily）：
  英文/技术调研友好，search_depth advanced（默认）/basic，score 相关性分
  复用展示位；CLI `--via tavily`；③**ScraperAPI**——种子卡 scraperapi
  （svc:scraperapi）：硬反爬站点兜底抓取（住宅 IP 池+渲染→HTML 原文，
  r fetch 主链拿不到时的最后一路），平台函数 scraperapi_fetch。三卡
  全带 ping 专支。对赌 12 例（kimi 8+tavily 2+scraperapi 2）。
- **优化：heredoc 拦截根治——引号定界 heredoc 剥体放行**（用户反馈
  「总这样太浪费时间」；根因=bashlex 解析器不支持 <<'EOF' 形态，fail-closed
  兜住而非有意禁）：policy 新增 _strip_heredoc_bodies——解析失败先剥
  heredoc 体（到首个整行==定界符止，与 bash 语义一致）再重解析，成功则
  继续常规 L0/L1 全量分析（与裸 <<EOF 可解析放行**对齐同权，无新增
  绕过面**：L0 文本层仍查原串、未闭合/怪嵌套仍 fail-closed block）。
  台账追加场景（cat >> file <<'EOF'）实测从 6 次弹射改道归零。安全面
  254 passed+对赌升级（闭合放行/未闭合拦/体内 rm-rf 仍拦）。

## [0.7.54] - 2026-10-27

- **新功能：DeepSeek Search/Fetch 搜索资源通道**（用户需求：接入 DeepSeek
  网页搜索/抓取 API 作为平台搜索资源）：①资源 Hub 预置种子卡「DeepSeek
  搜索」（搜索分类，密钥走 vault svc:deepseek_search 统一托管，端点
  deepseek_search_base 锚字段可改免重启）；②通道实现 resources.
  deepseek_search——与博查/智谱同构归一化 [{name,url,snippet,siteName,
  date}]，附带 DeepSeek 特色键 summary（600-800 字模型阅读向长摘要）与
  rerank_score（0-3 相关性分）；count 自动收敛 ≤50；失败/无结果不计费
  （错误如实抛）；deepseek_fetch（单页→Markdown 正文）一并就位；③CLI
  `r search --via deepseek "查询词"`（--content 附网页正文）；auto 兜底
  链扩为智谱→博查→DeepSeek；④ping 专支（真调一单探测）。对赌 9 例
  （归一化/鉴权面/count 上限/错误抛/无 key 指引/种子卡锚键/ping 两态/
  CLI 参数面）。
- **修复：upgrade 无版本参数误选旧版**（生产实证 2026-10-27 v0.7.53
  发版：裸 `upgrade --wait-idle 0 --yes` 按**字典序**选「最新」——
  "v0.7.9" > "v0.7.53" 误切 0.7.9）：_list_releases 排序改语义版本键
  （X.Y.Z 数值 tuple），回归对赌锁定。

## [0.7.53] - 2026-10-27

- **新功能：自动续跑（auto-continue）——复杂任务清单式推进不再手动「继续」**
  （用户需求：构建了 todo 的复杂任务一步步完成后总要手动继续，期望持续
  自动推进直到完成）：①会话级开关（默认关）——会话头「⟳ 自动续跑」按钮
  或 PATCH /api/sessions/{sid} {auto_continue:1}；②引擎 turn 完成时若
  任务清单有未完成项（status 不在 completed/cancelled）自动投递
  「【自动续跑 N/25】继续执行任务清单——剩余 N 项：…」开新 turn 接力，
  消息里点名剩余项帮模型聚焦；③安全阀：连续续跑上限 25 次（每次都是
  真实 LLM 调用，防失控烧钱），用户手动发消息即接管+计数清零，随时
  stop/关开关；④上下文轮换（context_inflation）天然兼容——rotate 在
  收尾前已换引擎 session+暂存 anchor 摘要，续跑消息无缝落新 session；
  熔断态静默停。db rev18（sessions.auto_continue 列）。对赌 4 例
  （fake todos 集成：开关 roundtrip/链式续跑到上限停+消息标记/
  默认关不续/手动接管计数重开）。

- **品牌统一：引擎旧名 hahaness 彻底退役**（改名遗留的「一版兼容」alias
  全量清除，loadn 与 hahaness 本为同一 spec，纯改名零行为差异）：
  ①**db rev19 数据迁移**——sessions.engine / sessions.engine_override /
  turns.engine / scheduled_jobs.engine 四处 `hahaness→loadn` +
  engine_session_ids JSON 键重写（loadn 键已存在时保 loadn 值不覆盖），
  幂等，非 JSON 坏数据容错跳过；存量会话（含 35 个 hahaness 会话、566
  个 turn）升级重启即自动迁移，续跑/回放/统计无缝；②**代码面归零**——
  引擎注册表删 hahaness alias 条目与 ALIASES 集合，CONFIG
  engines.hahaness 旧键字段删除（yaml 残段静默忽略不炸启动），设置页
  引擎表/写面枚举收窄，sandbox/engine/claude_runner/org 等 6 处
  `("loadn","hahaness")` 双认判断收窄为单认；③**env fallback 退役**——
  HAHANESS_HOME/HAHANESS_STEER_FILE/HAHANESS_PROVIDER/HAHANESS_STEALTH
  四个旧名环境变量不再被读取（引擎包+webui+沙箱 bind 路径同步），引擎
  spawn env 白名单移除 HAHANESS_ 前缀；④测试基建全面改名
  （hahaness_engine/HAHANESS_HOME/test_e2e_hahaness → loadn 同名），
  契约 §5 改退役对赌（仅设旧名 env 时插话不被消费，防回潮）。
  迁移对赌 3 例 + 全家桶 123+55+8 passed。

## [0.7.52] - 2026-10-26

- **优化：侧栏「最近」改跨分类时间线+分页 40 条**（用户定调「点最近不区分
  分类把最近的全部列出，默认 40 条，点更多每次展开 40 条」）：「最近」空间
  此前只显示无任何标记（未置顶/未收藏/无分类）的会话——带标记的都被抽进
  各自分区，「最近」名不副实。现在「最近」= 时间线视图：全部独立会话
  （含置顶/收藏/带分类的）+活跃项目组按最近排序统一列出（项目子任务仍
  收组内不重复平铺，归档不进）；默认显示 40 条，「更多（还有 N 个）」每次
  展开 40 条（保留视口自适应下限与「收起」）。置顶/收藏/分类空间维持
  单桶视图不变。playwright mock 10 断言 ALL-PASS。
- **修复：升级不再假完成——restart 前对活跃 turn 走 stop 优雅停**（生产
  实证 2026-10-26 v0.7.51：`--wait-idle 0 --yes` 强切后裸 restart，直跑档
  引擎收 SIGTERM 把半程 turn 收尾成 done——用户以为任务正常结束，实际
  断在半路）：①upgrade 新增 3.5 步 `_graceful_stop_active`——restart 前
  对全部活跃 turn 走平台 stop 通道（POST /api/turns/{tid}/stop，Bearer
  凭证复用 healthcheck token），引擎正常停轮→turn 标 **stopped**（前端
  明示、可手动「继续」）；200 受理轮询等收尾（30s）、404=已结束视为成功、
  超时/失败如实上报（restart 兜底强制中断+点名清单）。无活跃 turn 零成本。
  ②**强切可见性不随 --yes 丢失**：`--wait-idle 0` 跳过等待时无论是否
  --yes 都打印「N 个活跃 turn」清单与处置语义（历史 18 例静默强切同源）。
  对赌测试 +4（--yes 也警告/stop 先于换指针/200+404 双态/超时+5xx 上报）。

## [0.7.51] - 2026-10-26

- **重构：凭证库统一管理面（分类+备注+跨页收敛）**（用户反馈「安全里面的
  凭证库和资源里面的凭证库定到一个页面，太隔离；要有分类不然多了太乱；
  要有备注不然都不知道啥是啥」）：①**安全中心凭证保险库=唯一完整管理面**——
  条目新增 category 分类字段（列表分类徽章列+动态分类筛选 chips+编辑器
  分类输入带 datalist 建议），notes 备注列上表（此前编辑器有但列表不显示，
  「不知道啥是啥」）；新增「资源密钥」只读区——svc:/锚键平台集成密钥
  （来源资源卡标题/分类/设置状态/源卡已删标记，元数据从资源卡单一真源推导，
  值不出 HTTP），管理动作跳资源 Hub。②**资源 Hub 凭证子视图收敛只读**：
  存入新密钥/行内轮换写面退役（回归 AC-1.3 收敛方向），改为绑定视角概览
  （分类徽章+备注展示）+「新增/编辑凭证」深链跳转；资源卡抽屉内联创建并
  加密绑定 svc: 密钥的能力保留。③**深链**：#/admin/security/&lt;sub&gt;
  直达安全子 tab（与 AdminPanel 第一段 hash 解析互不干扰）。后端：vault
  FIELDS/SAFE_FIELDS 加 category；GET /api/admin/vault 增 resource_secrets。
  测试：test_vault 新增 2 例（category roundtrip+资源密钥区推导）；
  playwright mock 17 断言 ALL-PASS。
- **优化：资源 Hub「Agent 调用指南与上下文」编辑框加高**（用户反馈
  「默认的高度再高一点吧，因为要写的东西挺多的」）：资源编辑抽屉里
  Markdown Prompt 输入区默认高度 110px → 240px（约 12 行），与同抽屉
  Resource.md 源码编辑器（320px）形成合理的编辑层级；仍可手动拖拽
  调整（resize: vertical）。

## [0.7.50] - 2026-10-26

- **修复：前端偶发「吞消息」根治**（用户报障「刚发完消息有时会被前端
  吞掉」）：根因是 sendMessage 乐观更新链的 8 处全量覆盖点（SSE resync/
  终态回填/详情刷新等）无条件用服务端快照覆盖本地——POST 在途的消息
  不在快照里即被吞。修复：inflightSends 在途登记 + mergeServerMsgs/
  mergeServerTurns 统一合并接入全部覆盖点（未落定无条件合回；落定后按
  turn_id 对账、服务端副本接管；快照含更新 turn 却缺它=已撤回不复活；
  10 分钟老化清除）+ currentSid 守卫 + 同文本双发去重 + 插话乐观回显。
  竞态 harness 10 场景全过，旧代码阴性对照复现 7 类吞消息 bug。
- **优化：历史会话分页加载**（用户反馈「打开历史任务多的会话加载太慢，
  不能先缓存 100 条、需要时再点更多加载吗」）：会话详情此前全量下发
  消息——历史多的会话响应动辄数 MB、打开卡数秒。现在首屏只下发最新
  100 条尾窗+更早计数（messages_earlier），更早历史由「⋯ 加载更早的
  N 条历史」按钮按需分页回源（before_id 游标，id 升序严格衔接、无
  重复无跳号；0=到底收按钮）；SSE resync 快照同口径窗口化。刷新路径
  统一走窗口合并（applyServerWindow）——已加载的更早历史不被尾窗快照
  截断。验证：后端 8 新测试+sse/stream 面 77 passed；playwright mock
  9 断言 ALL-PASS（尾窗 100/分页前插/计数/无重复/到底/重载语义）。

## [0.7.49] - 2026-10-26

- **修复：任务升级为项目后项目组显示空**（用户报障「finhack-dev 升级
  成了项目，然后无法创建子项目」）：创建子任务功能本身正常（API/UI
  全链实测通过），真 bug 是 promote 升级时原任务的分类/置顶/收藏标记
  没清——带分类标记的首任务被侧栏分桶「抽出」到分类空间，项目组
  显示 0 子任务+「还没有任务」空态，项目看着是空的像坏了。修复：
  升级即归组，三标记归零，首任务落进项目组。

## [0.7.48] - 2026-10-26

- **重构：搜索资源按供应商拆分——一供应商一独立资源**（用户产品定调
  「博查和智谱应该是 2 个独立资源，同归搜索分类，各有独立 API url、
  apikey、使用文档；后面加必应/Google/Tavily 同样办法接入」）：旧
  「网页搜索」聚合卡（一卡塞两供应商 key）拆为「博查搜索」「智谱搜索」
  两张独立卡（新分类「搜索」），各带独立 API 地址（新锚字段
  bocha_base/zhipu_base，平台 r search 消费侧同步改读——资源卡改地址
  免重启）、API Key、使用文档（端点/计费档位/适用场景/平台通道）。
  后续接任意新搜索供应商=纯自助新建资源卡，零代码。存量旧卡自动
  迁移：ensure 启动时拆分、锚值（引擎档位等）无损继承并落盘保全。

## [0.7.47] - 2026-10-26

- **修复：巨消息回放冻结根治**（用户二报「仍然无法展开过程细节」）：根因
  定谳到第三层——研究会话单条消息最多 2216 个过程块，新格式穿插回放
  无折叠机制全量渲染（打开会话 1498ms、单次交互 1106ms 冻结；iPhone
  放大数倍=「点啥都没响应」），且消息组件非 memo——SSE 每帧重渲染反复
  parse 3MB JSON。三刀：REPLAY_BLK_CAP=120 分批渲染（「展开更多」每次
  +120 块）+消息组件 memo 化+展开动作增量渲染秒开。长任务打开耗时
  -85% 重渲染（剩余为多 MB JSON.parse 硬成本）。
- **新增：研究模式全通道搜索矩阵**（用户指令「启用所有搜索服务+尽可能
  翻墙+尽量多搜集」）：researcher 角色扇出搜索节重写——每个子问题至少
  2-3 条通道：中文 r search 多引擎轮换（智谱 pro/sogou 腾讯系/quark
  垂直，无 URL 时博查补）/墙外英文=真浏览器+代理直开 Google·Bing·
  DuckDuckGo/arXiv 白名单直连+Scholar 浏览器/被拦=2captcha 打码+出口
  拉黑切节点重试。单通道命中≠搜全。deep-research skill 同步。
- **修复：SSRF×代理冲突（出海链路断点）**：_ssrf_check 用本地 DNS 解析
  目标做 IP 段检查——墙外域常被污染解析成保留段 IPv6（实测 google.com
  →2001::1 Teredo），proxy fetch 对墙外站全断。proxied=True 时解析发生在
  代理远端，本地结果不代表目标：跳过 IP 段检查（协议与敏感域黑名单仍
  全查），出海抓取恢复。
- **重构：统一资源模型 v3——原生/自定义双轨合一**（用户拍板「不要区分
  原生资源和自定义资源，除主 LLM 外一切资源自由组合」）：预置平台集成
  （OCR/沙箱/搜索/短信/邮箱/VLM/打码/ADB/代理/Textr 十卡）从代码写死
  的前端常量降级为 custom_services 种子条目——与自定义服务完全同构，
  可编辑结构（图标/分类/字段/密钥/prompt）、可改 ID、可删除、可重建。
  平台集成零改动续命靠两层锚：① 锚字段投影——条目 config[].key 命中
  14 个平台键（zhipu_engine/ocr_url 等）时值同步进 ResourcesConfig
  （r search/OCR/短信等消费点免重启）；② 密钥锚——vault_ref 直接引用
  8 个原生 vault 键，条目怎么改名不影响消费。rename 改 ID 时条目与
  vault svc: 密钥随行迁移（旧名是预置名则 retire 记名，防重启复活）；
  删除预置卡=真删（retire 名单落盘，锚值/密钥留 settings/vault，平台
  集成继续可用，重建同名卡即恢复管理面）；启动幂等补种（yaml 不动，
  已有同名条目天然跳过），老部署存量扁平值无损上抬进条目（SoT 转移）；
  纯凭证条目（仅 secrets，如 captcha）合法化；ping 探测目标可编辑
  （默认 svc:自身）；title 显示名（预置卡中文名「网页搜索/AIO 沙箱…」
  回归，同时修复 v2 遗留「资源名称填了从不持久化」）。前端 ResourcesPanel
  删 GROUPS/native 双轨，抽屉全开放（ID 可改+rename 确认、自由分类
  input+datalist、密钥轮换输入全卡统一、vault 下拉全卡可换绑）；注入
  预览统一语义（锚字段也按 env 注入，参数对 agent 可见；无「原生资源」
  特殊注释）；分类分组与筛选改动态集合（自由输入分类不再丢卡）。新增
  tests/test_resources_unify 12 例+playwright mock 25 断言全过。

## [0.7.46] - 2026-10-23

- **修复：iOS 移动端灵动岛/凹口遮挡侧边栏**（用户报障：左右侧边栏被
  灵动岛挡住，按钮能看不能点）：已有顶部/底部安全区，但左右
  env(safe-area-inset-left/right) 完全未处理（横屏灵动岛在侧缘），且
  侧栏/右面板是 fixed 定位不受主容器 padding 保护（灵动岛区域 iOS
  拦截触摸）。修复：主容器全端左右 inset + ≤900px 侧栏抽屉/右面板
  三向安全区 padding；容器仍全屏贴边、内容避开系统保留区。playwright
  横屏注入 59px 模拟验证全过（避开/无溢出/hit-test 可点/默认态零回归）。
- **改进：live 运行视图「前面 N 条过程已折叠」从纯提示文本改为可点击
  按钮**（用户插话「想看」）——每次 +200 逐步展开（显式要求优先于
  性能保守，仍防一次全量渲染卡死）。

## [0.7.45] - 2026-10-23

- **新增：「聊天」纯对话角色**（用户反馈没有纯聊天选项）：effort=low、
  零技能、禁 Bash/Task/Write/Edit 等七工具（不落盘不执行不开任务）、
  不参与 auto 路由（显式选择）；前端角色选择器「聊天」项。角色接入
  仍是零代码：profiles/registry.yaml 一条 + profiles/<name>.md 一份。
- **修复：默认资产跟随只刷 prompts/ 不刷 profiles/**——数据根旧
  registry.yaml 遮蔽代码根且从不随版本更新，仓内新增角色永远进不了
  老部署（chat 上线即被遮蔽实证）。刷新范围扩为 prompts+profiles，
  并支持数据根缺失的新默认文件直接落地；用户定制（与任一历史版本
  逐字节不同）仍保留不动。
- **修复：未登录全屏登录门遮罩挡住聊天区**（用户报障「历史聊天很多
  详情无法展开 + UI 和实时不一样」根因）：cookie 过期/新环境打开时
  auth_required 主动弹全屏 rgba+blur 遮罩——内容可见但全部不可点。
  改非阻断：右下角「🔐 登录」胶囊提示，点开才弹登录卡且点遮罩可关
  （宽限期 GET 本就放行只读浏览）；needs_setup 安装向导保留全屏阻断；
  401 写操作弹门同样可关。e2e 四段对赌（无全屏遮罩/胶囊点开/错密码
  真错误/遮罩关闭恢复浏览）。

## [0.7.44] - 2026-10-22

- **品牌清理：产品面 `WORKDADDY_*` 标记全切 `LOADN_*`（用户指令：WORKDADDY
  是老名字，不应再带任何标记）**。范围 19 文件：①会话 env 注入去双轨
  （workspace.py 9 组变量 + claude_runner TURN_ID 只注 `LOADN_TURN_ID`）；
  ②读取端全部只认 `LOADN_*`（cli/config/engines×3/fetch_page×2：SESSION_ID/
  PROJECT_ID/API_TOKEN/HOME/CLAUDE_BIN/OPENCODE_BIN/ENGINE_BIN/CDP_URL/
  CDP_TOKEN）；③宪法模板真源 4 处教法改 `"$LOADN_CLI" r …`（顺带发现并修复
  包内构建副本落后真源的漂移——以真源覆盖对齐）；④resources.py CDP 子进程
  env 去双设。**有意保留的升级安全垫（注释标注，下个大版本移除）**：收养
  判活对老 spawn 进程双认 `WORKDADDY_TURN_ID`（否则发版窗口正在跑的 turn
  全部判死被误收尸）+ env 透传白名单保留 `WORKDADDY_` 前缀（老部署链不断供）
  + 对应过渡测试。**Breaking（已评估可接受）**：存量会话宪法仍教
  `$WORKDADDY_CLI`，新 spawn 不再注入该变量——agent 发现变量为空会回落
  `loadn-ops`（a060 实证自愈路径），且 v0.7.43 起 console script 自举使
  任意调用形态可用；新会话模板教法已归正。

## [0.7.43] - 2026-10-22

- **修复：任务 agent 调 CLI 报 `No module named loadn_webui`（多任务连环报障）**：
  根因=工作区宪法模板历史教法 ``python3 "$WORKDADDY_CLI" r search …``
  ——系统 python3 显式执行 venv console script 绕过 shebang，目标包
  在系统解释器不可达必炸（v0.7.30 时段同坑当时仅 agent 侧绝对路径
  绕过，未根治；模板 4 处持续教错误写法）。双层修复：①release
  build venv 构建后 `_patch_entry_scripts` 给 loadn / loadn-web
  console script 插入自举段——探测目标包不可达时 re-exec 同目录
  venv python（与 shebang 同源），任意解释器调用形态统一收敛，直接
  执行零影响，防死循环走哨兵环境变量（argv[0] 判据不可用：CPython
  启动把 sys.argv[0] 重写为脚本路径；realpath(executable) 亦不可用：
  venv 与系统 python3 常解析到同一二进制 symlink 链——均实测）；
  ②模板 4 处改为直接执行写法（新会话教法归正；fetch_page 纯标准
  库保留 python3 前缀）。对赌 4 例：改写插入位置+幂等 / 真实
  re-exec 行为（对照组=生产报障精确复现，实验组=同命令成功出
  usage）/ 防死循环哨兵 / ops+ws 回归 22 passed。

## [0.7.42] - 2026-10-22

- **功能：主聊天流 Markdown 排版系统升级**（设计稿 `.loadn-prose` 现代
  开发者级排版）：标题层级呼吸感（h1 底部分隔线/h2 左侧靛蓝→紫渐变
  竖条/h3 层级字号）；**行内代码胶囊**——mono 字体+浅底+细边框+5px
  圆角+`box-decoration-break: clone`（路径/命令与中文混排不再粘连，
  长命令换行每段自带边框）+hover 高亮；列表悬挂缩进+自定义靛蓝圆点
  （替代默认 disc）；有序列表 mono 计数徽标（方块数字，替代默认
  decimal）；代码块升级深色终端风（#0f172a 底，编辑器语义亮暗主题
  一致）；引用块左缘靛蓝条+浅底+右侧圆角。全部走双主题令牌，聊天
  流气泡（.md）与文件预览（.md-preview）同步生效。computedStyle 断言
  9 项全过（竖条渐变/胶囊边框圆角 mono/圆点色/计数徽标 20px 盒/深色
  pre/引用条/表格回归/溢出 0/深色主题令牌自动适配实证）。

## [0.7.41] - 2026-10-22

- **修复：资源面板输入框裸 UA 样式（方正黑框）**：`admin-input` 类自
  资源 Hub 首版起在 CSS 中**零定义**——全部 20 处输入框（搜索/抽屉
  表单/行式参数编辑/内联密钥面板/凭证库存入与轮换）渲染浏览器默认
  样式（黑色边框、无圆角）。补完整控件基类（语言对齐管理中心
  `.setting-row input` 统一面）：浅色令牌边框+8px 圆角+focus 光环
  （`--accent-ring`）+hover 边框加深+disabled 态+mono 变体；
  select/textarea 同一适用。computedStyle 断言：全部输入框
  border=令牌渲染色、radius=8、focus 光环 3px 在位（修复前=UA 黑框）。

## [0.7.40] - 2026-10-22

- **功能：工作区文件管理写面**（用户需求：临时调整内容不再只能靠
  prompt）：`files.py` 四写端点——PUT 编辑保存（UTF-8 文本 2MB 上限）/
  POST 新建 file|dir（409 重复）/DELETE（仅空目录可删，防误删整区）/
  PATCH 重命名移动（父目录自建），统一 `_write_target` 防穿越（resolve+
  relative_to+绝对路径显式拒+工作区根保护），写后树缓存即时失效；上传
  复用既有 /upload。前端工作区 tab 文件子页：工具条（上传/新建）+
  hover 行操作（编辑抽屉等宽 textarea+dirty 态/改名/删除二次确认）。
  对赌 5 例（中文写回读/路径穿越 403/2MB 413/重复 409/非空目录 400）+
  契约快照 147 项 + mock 11 断言全过。
- **功能：专业领域任务强制点名员工**：`_type_help` 员工清单尾加派单
  规则（专业领域必须 subagent_type=职责匹配员工；不点名将随机指派
  临时工）+ Task 工具参数描述强化（含法律风险审查→法务顾问示例）。
  引擎面 92 passed。
- **功能：资源 Hub 设计稿 v2 重构**（管理中心「资源」tab）：SVG 图标
  库 15 键彻底取代 emoji（存量 emoji 数据自动回退渲染，零迁移）；
  图标选择器（5 列弹出网格+外点关闭）；名称→ID 智能联动（手改保护）；
  字段 label→注入环境变量名自动推导（端点/账号/超时等中文标签→
  `LOADN_<ID>_<SUFFIX>`，手改 env 优先）；快捷参数胶囊；架构蓝图
  5 卡（HTTP 微服务/邮箱收发/AI 模型网关/物理真机/空白自定义，套用
  即回填）；抽屉内联新建加密密钥（`svc:<资源id>` 绑定，保存落库，
  明文只写不读）；vault 引用下拉带已加密/未设状态；凭证库写面——
  存入新密钥+行内轮换（复用 `PUT /admin/vault/{platform}` 唯一编辑
  面端点，merge 语义与审计不变）。后端零改动。mock 41 断言全过 +
  资源面回归 25 passed。

## [0.7.39] - 2026-10-21

- **修复：pip 安装形态创建会话 500（运行时资产三处遗漏）**：仓库根
  `prompts/`（会话宪法模板 workspace.md.tmpl）、`profiles/`（档位人设
  coder/researcher 等 + registry.yaml）、`scripts/fetch_page.py`（宪法
  与 env 注入引用的抓取脚本）**不属于任何 Python 包**——setuptools
  从不打它们，源码树/release 树 CODE_ROOT 命中掩盖，wheel 形态
  CODE_ROOT=site-packages 父级必然落空：`POST /api/sessions` 在
  `render_claude_md` 处 `FileNotFoundError` 500（用户新装实测现场）。
  修复：`behavior_dirs` 增加包内搜索位（数据根覆盖 > 源码树 > 包内
  兜底，语义不变）；fetch 脚本同构回落；打包链扩 prompts/profiles/
  scripts（CI 构建时拷贝进 `loadn_webui/` + package-data）。
  验证：wheel 解包 5/5 在包；宿主 Python 3.10 与 3.12 双 throwaway
  venv：创建会话 200、CLAUDE.md 宪法生成（含包内 fetch 路径）、
  profiles 正常读取；**docker 干净环境（ubuntu:24.04）全流程终验
  通过**：UI HTML / 创建会话 200 / 宪法文件 OK；ruff 绿 + 82 passed
  （admin/init/projects/settings/w0）。

## [0.7.38] - 2026-10-21

- **功能：PyPI 包内嵌完整 Web UI**（此前 `pip install "loadn[webui]"`
  起服务为 api-only，`/` 仅返回提示 JSON）：前端 dist（约 1MB）打进
  wheel——package-data 收 `loadn_webui/frontend/dist`，release CI 的
  PyPI 发布 job 增加 npm build + 拷贝步骤；运行时 `_DIST` 双路解析：
  源码树 `CODE_ROOT/ui/dist` 优先（开发者与生产 release 树同此命中，
  行为零变化），包内 `loadn_webui/frontend/dist` 回落。干净 venv 装
  wheel 实测：`/` 返回完整 SPA HTML、静态资产 200（修复前 api-only）。
  w0 安全面 49 passed。

## [0.7.37] - 2026-10-21

- **修复：wheel 打包遗漏数据文件**：`[tool.setuptools.package-data]` 仅
  收 `py.typed`——`models.json`（模型目录：窗口/价格/cache economics，
  缺失则全降级保守 128k）、`skills.lock.json`（技能内容锁基线）、
  `protocol/manifest.json`（协议自描述）、`prompts/`（标题生成模板
  title.txt + 模型人设 models/*.md）**从未进过 wheel**——本地 editable
  安装直读源码完美掩盖，PyPI 用户全部受影响，且 **TUI 首屏整屏空白**
  （根因同此）。修复：package-data 补全 4 类路径。验证：本地
  `pip wheel` 解包 5/5 在包；docker 干净容器（ubuntu:24.04 + PyPI）
  force-reinstall 后文件级告警消失、TUI 首屏原生渲染恢复。
  （发现方法：v0.7.36 干净环境 CLI/TUI/webui 全流程复测）
- **文档（README 双语）**：extras 表加 TUI 注记——全屏 TUI 已在
  Python 3.10/3.11 验证；Python 3.12 伪终端环境（pexpect、`script(1)`、
  部分 CI runner）中 textual 8.x 输入框可能收不到键事件，基础 REPL
  （`LOADN_NO_TUI=1`）不受影响（外部依赖组合问题，经 textual 最小
  Input 世界复现 + 3.10 对照 + 8.x 全系版本排查定性，非本项目代码）。

## [0.7.36] - 2026-10-21

- **修复：新装实例 `/api/health` 500（config 裸键打穿默认实例）**：
  `loadn-web init` 模板的 `engines.loadn:` 为裸键（子项全注释、等用户
  填 key），YAML 解析为显式 null，`_apply_section` 直接 setattr 把
  dataclass `default_factory` 实例覆盖为 None → `resolve_bin` 取
  `CONFIG.engines.loadn.bin` 即 `AttributeError`——干净环境（docker/
  新服务器）按文档从 PyPI 安装后 health 必 500（生产配置完整故从未
  暴露；Ubuntu 24.04 容器全链实测发现）。修复：裸键（null）作用于
  嵌套 dataclass 字段时视为"未配置"，保留默认实例；标量字段 None
  语义不变。对赌 `tests/test_config_barekey.py` 4 例。
- **修复：`loadn setup` 非 tty stdin EOF 死循环**：docker exec/CI/
  管道场景下（`loadn setup < /dev/null`），端点选择循环把 EOFError
  当"无效选择"无限重问。修复：EOF/Ctrl-C 且无默认值可接受时优雅
  中止——exit 2 + 免交互指引（环境变量 / `$LOADN_HOME/config.json` /
  交互终端重试）；有默认值的问询保持"EOF=接受默认"（管道喂答案不受
  影响）。对赌 `test_onboard_stdin_eof_aborts_not_loops`。
- **文档（README 双语）**：安装节两坑扩三坑——裸 Ubuntu 服务器/容器
  24.04+ 不带 Python，补 `apt-get install python3 python3-venv`；部署
  平台节改双路径（PyPI 包 api-only——wheel 不含前端 dist、`loadn-web
  token show`、交互 API 文档 `/docs`；源码部署 `npm ci && npm run
  build` 后完整 Web UI）；onboarding 触发条件写准（仅交互终端；
  headless `-p`/非 tty 快速失败 exit 2）。
  （测试方法：ubuntu:24.04 干净容器 + PyPI 真源七场景实测）

## [0.7.35] - 2026-10-21

- **修复：组织架构页矮窗口下员工卡与召集面板重叠**：`.org-page` 复用
  `admin-body`（overflow-y:auto 的 flex 纵向容器），子项默认
  `flex-shrink:1`——窗口矮、内容总高超容器时 flex 按比例压缩子块，
  员工卡所在的 `.org-main`（带 min-height:0）被压塌，卡片溢出盒外，
  视觉上穿进下方「临时工召集」面板/池卡区域；窗口够高则不触发。修复：
  滚动容器子项禁收缩（`.admin-body > * { flex-shrink: 0 }`），正确
  语义=超出出滚动条而非压缩重叠；管理中心 12 个 tab 同用 admin-body，
  同构隐患一并修复，正常窗口布局零变化。验证：五档视口（1610×940/
  760/640、905×700、805×700）卡片×面板相交 14→0，矮窗口可滚动到底、
  召集面板完整可达。
- **文档与官网资产**：README 双语重写（正式专业语体、恢复品牌格言、
  安装节补 Python>=3.10 前提与 PEP 668 venv 指引、首屏图换虚拟项目
  实拍）；社交预览图 v2（格言版）；官网展示七图按 1920×1080 主流桌面
  视口 3840×2160@2x 重拍（loadn.net 官网独立部署，不随本包）。

## [0.7.34] - 2026-10-20

- **修复：TUI 通道自 textual 8.x 升级起全断**：`App.run()` 内部
  `asyncio.run()` 与 CLI 主事件循环嵌套即炸 RuntimeError——改
  `run_async()`+await 修复（CLI 真机 e2e 首跑暴露）。
- **修复：init 生成的 config.yaml 从未生效**：模板首行藏一个反斜杠
  转义字符，YAML 解析直接炸且被 `except YAMLError` 静默吞掉——新
  用户填什么配置都是默认值。模板修正。
- **修复：config.yaml 端点/密钥无生效路径**：`engines.loadn` 段的
  base_url/api_key 没人读。补全链路：`PerEngineConfig` 加字段 →
  spawn 注入 `LOADN_BASE_URL/LOADN_API_KEY` → 引擎 provider_config
  环境层消费。`loadn-web init --model/--base-url/--api-key` 三值
  落 config.yaml 全链实证（init → yaml → CONFIG → 引擎进程）。
- **CLI/TUI 真机 e2e 套件**：CLI 14 例（三格式/--model 进 init 事件/
  stdin 管道/session 锁/--resume/tools 全链/子命令）+TUI/REPL 6 例
  （pexpect 伪终端），归档 `tests/e2e/`。
- **CLI/TUI 首跑引导（onboarding）**：裸 `loadn` 交互模式此前零引导——
  未配置模型端点的新用户面对空输入框，发消息才在 build_agent 深处裸
  Traceback。新增 `loadn/cli/onboard.py`（对标 Claude Code 首跑体验）：
  - 首跑（无 marker 且端点/密钥有缺口）在 TUI/REPL 之前自动进终端
    问答：预设端点选单（GLM 开放平台/DeepSeek/Z.AI/Anthropic/Kimi/
    自定义 OpenAI 兼容），base_url/model 预填默认回车接受，api_key 走
    getpass 不回显；合并写 `$LOADN_HOME/config.json`（0600 原子写，
    既有键不碰）即刻生效于本次会话。fake provider（测试/回放通道）
    不触发。
  - `loadn setup` 子命令随时重进引导（已配置也重问）；`.onsite_done`
    marker 幂等——已引导过/已配置零打扰；headless `-p` 与非 tty 不
    触发（fail-closed 哲学与信任门一致）。
  - **零配置快速失败**：端点全空时启动即给「运行 loadn setup」指引并
    exit 2（原为 provider 构造处裸 Traceback；fake/扩展 provider 不受
    影响）。
  - TUI/REPL 欢迎行与 `/help` 带 `loadn setup` 指引。
  - 测试：单测 12 例（判定矩阵含 fake 豁免/合并写/交互全流程）+
    pexpect 真机 e2e 10 断言（归档 `tests/e2e/onboard_e2e.py`）；
    顺手清上一批 e2e 遗留 ruff 9 错（CI `ruff check .` 守卫）。

## [0.7.33] - 2026-10-20

- **数字员工能力三件套：工作职责召唤闭环 + 技能/资源绑定 + 员工记忆域**
  （用户需求「数字员工缺少工作职责、技能/资源绑定、记忆管理」）：
  - **召唤闭环**：Task 工具枚举描述此前只列员工名——模型不知什么活找
    谁；现带职责渲染（`方维正=法务部·法务顾问｜职责：合规审查…`，
    def description 截断放宽 80→160 字），按活找人一步到位。
  - **技能/资源绑定**：员工 def 新增 `skills`/`resources` frontmatter 键
    （DB rev16 同步两列；空=随会话全量）。派发该员工的子代理时注入
    「你的技能面/你的资源面」声明块（技能清单实时发现过滤；资源按
    svc→env 静态映射，secrets 不列）。软边界诚实设计：subagent 与主会话
    同 cwd 同进程，硬边界（独立 workspace）留 backlog。管理面：员工
    编辑抽屉 chip 多选（技能源=技能库、资源源=custom_services，未知名
    保存即拒），员工卡绑定徽章。
  - **员工记忆域**：memorystore 第三域 `e:<员工名>`（`memory/_emp/<slug>/`，
    git 版本化/护栏/LRU 与两域同协议）；员工 def 恒绑 `memory` 键，派发
    注入「岗位长期记忆」块（跨会话沉淀岗位惯例）；管理面：记忆页域列表
    自动出现（label=员工·名（头衔）），组织页员工卡新增「岗位记忆」抽屉
    （列表/新增/编辑/删除）。

## [0.7.32] - 2026-10-20

- **修复：聊天记录重载与实时渲染不一致**（用户报障「重载的样式/结构和
  实时不一样」）：重载回放此前缺三样（任务清单/插话卡/思考累计行从未
  落库，blocks_json 只存 text/thinking/tool 三类块）。修复：todos 快照
  块（TaskCreate/TaskUpdate/TodoWrite 每次变更落全量快照进时间线，回放
  取最后一块顶部渲染与 live 同位）；steer 块落库原位+撤回同步摘块；
  subagent_thinking 带 cum（回放收起行「已 Nk 字」）；思考卡默认态
  live/回放同构（主代理展开、重载不再一律收起）。
- **资源 Hub 设计稿重构 + custom_services v2**：资源 tab 全量重写
  （三子视图计数徽章/分类筛选+搜索/展示态卡片墙四态探测徽章/抽屉编辑
  器：结构化表单 ↔ Resource.md 深色编辑器双向实时同步/四模板预设/
  Harness 注入预览/导入 .md）；后端自定义资源结构化模型（多 config 字段
  env 名自定义注入、secrets vault_ref 绑定、prompt/分类/图标/开关），
  老条目完全向后兼容，纯凭证驱动（无端点）资源合法。
- **README 全面专业化**：植入 slogan「天行健，oldman，地势坤，loadn」；
  新增三大原创理念主段（Agent=Model+Harness+Resource / Digital
  Employee=Agent+Skills+Memory / Security=Sandbox+Control Points+Vault+
  Audit，每公式配生产级截图）；新构 4 张模拟数据演示截图（工作台/
  资源 Hub/抽屉/技能页）；移除论文关联段落（专注项目介绍）。

## [0.7.31] - 2026-10-19

- **修复：搜索框被自动填入账号密码**（Chrome autofill）：搜索框语义化
  `type=search`+`name=search`——对已保存登录凭据 `autocomplete=off`
  无效（Chromium 既定策略）；TokenGate 登录字段包真 `<form>`（密码
  管理器以表单聚类，凭据配对锁进表单不再溢出），顺带修用户名框
  Enter 不提交。
- **修复：切页回来插话/输出重复**（三根因）：SSE 断点游标提升为模块级
  跨连接持久（resync 重建连接游标归零→fresh 回放活跃 turn 尾窗叠进
  保留流水=主根因）；同 sid 双 EventSource 连接泄漏补「上岗关前任」；
  steer/tool_use 按 id 去重+Composer 同文本 400ms 去抖。
- **修复：超长消息 turn 直接报错**（E2BIG `spawn_failed [Errno 7]
  Argument list too long`）：三引擎 `['--', prompt]` 契约下用户消息
  全文是单个 argv 参数，超 Linux 128KB 上限 spawn 必炸；超 100KB 时
  摘出命令行改走 stdin 管道注入（三引擎 `-p` 原生支持）。
- **技能学习卡：交互重构 v4**（用户设计稿「智能技能学习」五改造点）：
  核心规则置顶可直接改（原来埋在预览正文里）+关键约束自动切分 ✓ 胶囊
  2 秒扫读可判提炼对错；学习来源（教导原话+上轮行为）折叠进抽屉双栏
  对比不再重复占屏+落盘路径一键复制；说明书小字收敛进 ? 悬浮气泡；
  「SKILL.md 源码」tab 直接编辑最终落盘文件且与可视化视图双向联动；
  按钮自解释（保存为工作区技能/仅本次生效不保存/误判）+决策后原地
  结果条；技能名前端同款校验非法即禁存；修 20s 轮询覆盖编辑中草稿。

## [0.7.30] - 2026-10-17

- **安全中心：设计语言全量重构**（用户设计稿对齐）：`.sh-*` 命名空间
  ——8 子 tab 白底容器+渐变 active+真实数据计数徽章 / hero 三态横幅
  （左缘色条+图标+语义徽章+warn-tip）/ 总览态势卡+7 大卡 hover 直达 /
  SaaS 表格 / 行式安全运维面（seg 分段策略组+纯 CSS 开关）/ 白名单
  胶囊池 / 凭证行内 8 字段抽屉 / 蜜罐空态大卡；全走双主题令牌。
- **技能建议卡：设计稿重构 + markdown 渲染**：hero 左缘渐变色条+kind
  语义徽章（教导=靛/纠错=琥珀）；SKILL.md 正文 react-markdown+GFM 渲染
  （标题/引用/列表/表格/行内码成真格式），「源码」模式逐字保真；
  frontmatter 拆行式网格；长文折叠改段落感知（不撕裂语法块）；修复
  决策成功反馈随卡片卸载永不可见→改全局 toast。
- **安全页：补全设计稿三交互件 + 修复待审清单真缺陷**：审批「一键
  清理已超时」（新端点 POST /api/admin/approvals/sweep，幂等+审计）；
  修 `GET /api/admin/approvals` 不过滤 status——已批准/已驳回/已执行
  的历史记录混入「待审清单」且 tab 徽章计数虚高，现读前惰性清扫+
  只回真正在等的；出口白名单池尾部手动添加框（热生效）；凭证
  「+ 新增凭证」（平台名输入+临时行+8 字段编辑，首存即建）。

## [0.7.29] - 2026-10-15

- **修复：发版后前端无感知**（用户反馈「前端没收到更新」）：
  「平台已更新 · 点击刷新」提示条自前身迁移以来只有 UI 没有触发逻辑
  （死 UI）——补 60s 轮询 `/api/health` 的 release.version 与首查基线
  比对，变化即亮提示；走认证封装（强制认证部署下裸请求会 401）。
  另：本部署面向的服务端此前已是新版（v0.7.28 的 no-store + 新资产
  hash 已核实），刷新页面即可拿到新前端。

## [0.7.28] - 2026-10-15

- **性能：每日维护任务框架**（数据增长无人值守治理）：凌晨低峰窗口
  （本地 03:00-06:00）+ kv 日游标自动执行一轮——messages 冷归档、WAL
  checkpoint、周度 VACUUM（删除行后的死空间真正回收磁盘；独立连接执行，
  独占拿不到自动留待下轮）；游标崩溃安全（全部完成后才推进，中途崩溃
  下轮幂等重跑）；管理面手动触发端点（dry_run / force_vacuum）。
- **性能：文件层滚动清理**：turn 调用日志 30 天滚动（backfill 对缺失
  文件已容错）、pages_cache 90 天、备份目录散文件 30 天——只删文件永不
  删目录；旧名库残留一次性清理端点（workdaddy 家族 395MB，默认 dry_run
  手动确认）；存储概览端点（var/ 各子树占用 + workspace top10）。
- **安全：audit 月表导出归档**：冻结月份账本导出 gzip 归档文件（全字段
  含哈希链 prev_hash/hash，离线可自行验链）；**只导不删**——账本 DROP
  断链风险留给链验证改造卡；每日维护自动执行 + 管理面手动端点。

## [0.7.27] - 2026-10-14

- **性能：会话列表热路径**（用户反馈「sessions 接口慢、随使用时间增长
  越来越卡」）：N+1 消灭——列表接口从每会话 2 次连接（2N+2 连接/请求）
  改单连接批量聚合；启用引擎已维护的 usage 物化字段（弃运行时重算）；
  连接初始化短路（每连接重跑 DDL/迁移改哨兵表集自愈）+ 关键索引补建
  （rev17：sessions.updated_at / jobs.session_id）；认证续期 TTL 半衰节流
  （高频轮询不再每请求写库）；前端轮询 5s→10s + 失焦暂停 + 回焦即刷。
- **性能：历史消息冷归档**（长会话消息表瘦身）：冷判定三重守卫（超期+
  无活跃 turn+无唤醒任务全过才动）；gzip 分片原子落盘（tmp+rename，
  mtime=0 可重现）+ kv 增量游标；**文件先落盘后删行的事务铁律**——归档
  文件是原文唯一新载体；回源端点（owner 门+坏分片可恢复报错）+ 前端
  折叠展开；管理端 dry_run 预检 + 审计留痕（行数/字节/sha256）。
- **技能页设计语言重构**（参考设计稿）：kicker 层次页头（技能库 ·
  SKILLS）+ 技能语义说明 banner + 四档筛选胶囊（全部/本地/市场/已禁用，
  带计数）+ 搜索框（按名/描述/译文过滤）+ 分层卡片（来源徽章语义色：
  本地绿/市场靛/锁校验失败警示，hover 上浮光晕，操作按钮化）+ 空态
  引导卡；功能逻辑全保留。

## [0.7.26] - 2026-10-14

- **12 条产品反馈全量落地**：
  - 下载文件不再全叫 "file"——根因=下载接口未带文件名头，后端补
    `Content-Disposition`（RFC5987 中文兼容）+ 前端显式传名双保险；
  - 任务列表首屏条数按视口高度自适应（1500px 高屏实测 20→42 条；
    病根=固定 20 条而非 CSS）；
  - 预览页加最大化按钮（Esc/再点退出，切文件自动退出）；
  - 基本信息长值（ID/skills/工作区）单行省略+展开按钮，可复制全文；
  - 分类未选图标时按名字智能匹配（代码→Code、数据→数据库…15 类）；
  - 工具表加说明列（Task=派子代理独立上下文执行子任务，只回传结果）；
  - 定时任务页：模板库独立 tab+搜索+状态筛选+列头排序+「上次执行」列，
    默认按最近执行时间倒序；
  - 零输入建任务不再叫「新任务」——标题取当前时间（如「10月14日
    12:00」）、目录用纯时间戳+随机后缀；显式命名不受影响；
  - 安全页子 tab 化——页内 pill tab：总览+七个功能区各一页（介绍头+
    具体内容），事件流归审计页，熔断条全 tab 常驻；
  - **模型库**（设置→引擎与模型）：多模型登记（端点/密钥/模型ID）、
    设默认（新会话自动联动）、一键应用（即刻切换引擎默认模型）；
    密钥只写不读；
  - 插话可撤回——发出后、注入前可点撤回；已注入诚实提示不可撤；
    （排队消息撤回与执行停止此前已备：排队区撤回钮/输入框停止钮）。
- **前后台风格统一**（用户反馈「后台管理页面和前台页面风格差异很大」）：
  量化审计定谳——前台设计语言（氛围光+渐变+kicker 标题+卡片阴影+
  primary 锚点）后台全无。管理页拉进同一语言：背景氛围光、kicker
  层次标题+随 tab 动态 h2、卡片底色+阴影 hover 升级、三个 tab 主
  CTA 升 primary 靛蓝。
- **desktop 真机联调四缺陷修复**（arm64/MAC 端到端实证发现）：
  vz.rs kernel-args→kernel-cmdline（vfkit≥0.6 flag 更名）；rootfs 预置
  vsock transport 自动加载（修 exec.service 鸡生蛋）；guest 侧 HTTP
  vsock 桥服务（socat VSOCK:8792→TCP）；CI vfkit 下载直链修复。

## [0.7.25] - 2026-10-14

- **修复：Chrome 把登录用户名自动填进筛选/搜索框**（用户实证「点后台
  tab 后任务列表被筛选 woldy」）：根因=全站输入框零 autocomplete 标注，
  Chrome 将登录框输过的用户名启发式 autofill 进切 tab 后新挂载的输入框
  （受控组件 onChange 被 autofill 触发=搜索框被填即成「筛选」）。修复：
  登录框语义标注（username / current-password / new-password——教浏览器
  该填的地方）+ 全站 119 处 input/select/textarea 补
  `autocomplete="off"`。
- **安全页全面类化**（用户反馈「交互乱没章法 / 布局不一致 / 文本框没
  美化」）：①态势导语行——卡片上方一句总览（「N 面全部正常」/「⚠ N 面
  告警需处理」），先总后分的章法；②详情面板统一一种容器（此前裸 div /
  setting-card / 再套 card 三种混用）；③操作区分组（校验账本与紧急
  停止视觉分离）+ 熔断激活横幅独立成条；④全部控件（TTL/端口/等待秒/
  多行列表/搜索）吃全局统一观感——与任务/技能等 tab 同底色/边框/
  圆角/聚焦态；⑤卡片 hover/选中/危险态全 CSS 化（退役 JS 副作用写法）；
  ⑥凭证编辑器网格与白名单 chip 行类化。验证：七卡逐张点开，布局重叠 0、
  控件全达标（≥24px 高+带样式）、类化断言全过。

## [0.7.24] - 2026-10-14

- **修复：任务列表按真实活动序**（用户实证「执行中的子任务应把项目组
  置顶，完成后回原位」）：项目组此前按 `projects.updated_at` 排序，但
  子任务排队/完成从不触碰该字段（实证项目 updated_at 停在三天前）——
  排队与完成两处联动 bump 父项目，纯标记 starred 不扰动排序；对赌
  测试三例（排队 bump / 完成再 bump / starred 不扰动）。
- **子代理文字卡渲染层收编**：上版 `subagent_text` 引擎链的前端精化
  ——聊天流「子N·人名」文字卡 live/回放两态、Agent 视角页文字时间线
  与工具卡穿插、归属色条；引擎静默空收尾兜底补 2 例测试；记忆页
  文案贴用户原话（「兄弟子代理」四行说明）。
- **图标风格统一**：五维审计（线条/填充/配色/圆角/透视）19 候选——
  Box/Layers 等距立体透视违规重绘为平面正视，圆角统一 rx 契约并固化
  注释（后续 picker 复用自动一致）；几何断言 20/20。
- **后台 UI 巡检五件**（生产实测 23 张截图+DOM 几何审计 29 项发现）：
  ①组织架构页贴边（根因=复用无 padding 的 admin-body 且未套外层）补
  边距，贴边 2→0；②「新建记忆/Webhook/技能」表单 flex 塌陷（webhook
  输入框被压到 13px 高）控件全宽+最小高度，实证 1018px 满宽/30px 高；
  ③安全页圆角令牌化（radius 8/6 混用→`var(--radius)`+公共类）；④两
  抽屉补 Esc 关闭（此前仅鼠标点遮罩/×）；⑤TokenGate 一次 401 弹全屏
  登录框后永不自动关（probe 只开不关、z999 遮挡全页）——认证恢复自动
  关框。

## [0.7.23] - 2026-10-13

- **修复：egress 隧道 CLOSE_WAIT 泄漏打满 fd**（生产事故实证）：任务侧
  断开后隧道挂在「双向 EOF 才收尾」上（上游 keepalive 不发 FIN），挂死
  的转发协程被回收销毁时，上游 socket 的关闭义务随之丢失——长时间运行
  积累上千个 CLOSE_WAIT 打满进程 fd 上限，表现为服务无响应+数据库
  打不开（两者均为 fd 耗尽症状）。三层收敛：单方向 EOF 即对上游
  半关（在途下行数据照常泵完）；空闲看门狗（300s 双向静默判死隧道）；
  try/finally 兜底——任何异常/取消路径必关两侧连接。
- **记忆分区**（用户反馈「管理中的记忆全是 p:hex 天书」延续）：管理页
  记忆只管**用户级（跨项目）**，顶部横幅指路——项目记忆去任务右侧边栏、
  数字员工记忆去组织架构页；任务右侧边栏·工作区拆**三子 tab**：
  文件 / 记忆（本工作区项目记忆域：列表/新建/删除/看正文）/ 历史
  （文件快照清单+一键回滚）；新端点 `GET /api/sessions/{sid}/memory`
  （会话属主收口），空项目域首建不再 404。
- **子代理文字输出**（用户反馈「subagent 只有思考和工具调用，没有文字
  输出」——病根：引擎侧 TextBlock 按「噪声不转发」整体吞掉）：
  `subagent_text` 即时转发（8k 单块截断）→ stream_json 透传 → 宿主
  归属派生（blocks+SSE 带「子N·人名」扩展、**不进主控正文**——不会
  变成主控说过的话）→ 前端按归属合并渲染；引擎零正文兜底扩到
  end_turn 静默空收尾（模型只想不写时注入收敛续轮逼出正文）。
- **数字员工职责与任务记录**（DW-6）：`duty` 职责说明字段（DB rev15，
  18 人种子全员有职责）——员工卡两行截断展示+编辑抽屉可改+注入 agent
  提示「职责：」节+进 def description（**模型选人时能看到谁负责什么**）；
  `GET /api/org/tasks` 双归属任务回查（`subagent_type=名` 点名派发 /
  `agent_name=名` 临时工出勤），员工卡/临时工卡新增「任务记录」入口
  （任务描述/所属会话/时间）。

## [0.7.22] - 2026-10-12

- **数字员工（Digital Workers）**：把子代理从「每次随机起名」升级为
  「有组织架构的拟人团队」——法务的事直接点名法务部员工：
  - **组织架构数据面**：DB rev14 三表（org_departments / org_employees /
    temp_pool）+ `/api/org` 10 端点（部门树/员工 CRUD/init/recruit/池）+
    审计 org 类型；空态一键初始化默认组织——**8 部门 18 人**（总经办/
    产品/研发/设计/法务/HR/运营/数据），每人 MBTI+技能标签+人设口头禅
    （顾长风 ENTJ「先说结论再说路径」、方维正 ESTJ「先把丑话说在前面」、
    陈默 INTJ「最好的代码是没有的代码」……名字全原创），init 幂等护栏；
  - **员工即 agent 定义**：员工 CRUD 热注入 SubagentManager——保存即落
    `$LOADN_HOME/agents/<名>.md`，引擎天然加载：`Task(subagent_type="方维正")`
    即点名派发，persona/MBTI/性格注入其 system 提示；编辑抽屉全字段
    （工具白名单/独立模型/人设/MBTI），停用开关=不注入，删除同步摘除；
  - **临时工池（召集）**：召集面板（1-8 人+要求一句话）→ LLM 按要求生成
    名字/MBTI/性格（失败自动本地姓名库兜底）→ 入池卡展示（空闲/出勤中/
    已退役，池 32 LRU）；未点名子代理**优先从池中取名**（FIFO），池空才
    回落旧固定人名库；
  - **前端**：`#/org` 组织架构页（IconRail 底部 Users 图标入口）——
    部门树+员工卡网格+编辑抽屉+召集面板。

## [0.7.21] - 2026-10-12

- **子代理思考可见性**（此前按设计不转发——多 agent 场景下子代理全程黑箱）：
  - **主控端低频转发**：subagent fwd_emit 聚合思考（20s/4k 字双阈值节流、
    单块 8k 截断、cum 全量累计、收尾冲刷）外发 `subagent_thinking` 事件，
    stream_json 透传（旧宿主静默跳过零影响）；引擎宿主派生归属
    （agent_id=子N）落 blocks_json + SSE thinking 事件；前端 ThinkingCard
    「子1 思考中… 已 12k 字」折叠卡（live 默认收起）+子N 徽标+归属色条；
  - **Agent 视角思考时间线**：AgentTab 视角页派发组插思考时间线（历史
    blocks + live 按归属过滤、与工具卡穿插）；
  - 顺手修产品缺陷：单发 TaskTool emit=None 全程黑箱——loop.run_turn 注入
    ctx.extras["emit"]，非 plan 并行路径同样转发。
- **技能建议卡透明化**（用户二连反馈：不知道要干啥/把什么改成什么/为什么
  改/有什么用/生效范围/存哪里/怎么编辑取消——一个都不敢保留）：
  四段式重写——①触发原因（引擎侧落盘被识别的原话 `trigger` 字段，卡片直接
  引用）；②将写入什么（最终 SKILL.md **全文预览**=与确认后落盘内容逐字一致；
  完整绝对路径+技能库副本+安全扫描说明+「确认前不落盘」）；③确认后会怎样
  （仅本工作区新会话自动加载/设置→技能可编辑禁用删除/删目录即失效）；
  ④按钮后果随行（确认写入/跳过=7 天抑制/这不是教导=仅清卡不记录/编辑内容，
  底部一行三按钮后果速览，成功提示带路径+管理入口）。人话描述优先，
  slug 机器命名只在路径中出现。

## [0.7.20] - 2026-10-11

- **技能建议卡三处交互缺陷修复**（用户实证：轮换会话发「升级」弹出
  纠错建议卡，但看不懂要固化成什么、什么场景会用——只能拒绝）：
  - **误判**：会话轮换恢复协议段（含「不要重做」）被纠错词表命中，
    协议文本被当成用户纠正——检测/指纹/正文一律先剥离协议段
    （固定头尾锚点）；
  - **零信息**：description「用户纠正的规则」占位 → 首句提炼；正文
    原话复读两遍 → 单次引用 ≤600 字+空上下文省小节+提炼句无增量省
    规则节；技能名连续 `--`/尾 `-` 合法化；
  - **拒绝语义**：误判无通道（拒绝=全文指纹 7 天抑制，同文再现
    概率≈0 无效且误导）——decide 增 misjudge 分支（清槽+审计，不记
    负样本），前端加「这不是教导」按钮+生效说明行（确认后写
    `.agents/skills/` 此后新会话自动加载）+超长正文折叠展开。
  - 文档：EXTENDING §3 补「用户教学自动建议（P12）」闭环小节，
    docs/assets/ 卡片截图。

## [0.7.19] - 2026-10-10

- **升级非空闲守卫**：`upgrade --require-idle` 严格模式——有活跃 turn 在
  preflight 后、DB 备份/资产重刷之前直接拒绝（零副作用退出，防误切）；
  `--wait-idle 0` 跳过等待且非 `--yes` 时 stderr 强警告（活跃 turn 清单+
  两档中断语义：直跑档收养续跑/沙箱档 die-with-parent 必断），不再静默
  强切。背景：DB 实证历史 18 个 turn 因 server_restart 中断，均为非空闲
  窗口静默跳过等待所致。

## [0.7.18] - 2026-10-10

- **四项交互批**：
  - **停止按钮防重复**：在途状态机（双击即拦/四通道恢复/SSE 终态回执
    确认后才解锁，30s 超时兜底）——引擎未停前可反复点击的问题消除；
  - **属性面板折叠**：七分区统一折叠件，低频分区（沙箱/外联/skills/
    MCP/历史）默认收起，开合态持久化（只记显式 toggle，升级改默认不被
    旧值钉死）；
  - **切换到主控**：Agent 筛选挂上时 AgentChips 常驻一键回主控退路；
  - **交付物/产出物联动筛选**：产物清单与工作区树同条件过滤（全部/
    主控/按子任务），tab 计数 n/total，切会话重置。

## [0.7.17] - 2026-10-10

- **属性面板专项重设计**（右侧栏 320px 窄容器布局与交互）：
  - 模型参数行单行化（label 窄列+输入弹性+↺ 条件渲染，原四件套必换行
    错落）+ 脏状态（● 未保存 / dirty 才可保存 / 成功 toast）；
  - 出口记录五列表 → 行卡（域名+操作首行 / 统计+判定+时刻次行）；
  - 长标识一键复制（会话 ID/引擎会话/工作区点 code 复制全文）；
  - 放行/授权收回失败补 toast（原吞错）；turns 明细补表头；
    details 折叠箭头样式化；沙箱节 h3→h4 统一。

## [0.7.16] - 2026-10-10

- **字号体感校准**：五档字号令牌基准整体上调一档（10-14 → 11-15px，
  +10%）——用户反馈浏览器 110% 缩放才舒适，折回令牌基准后缩放可回 100%。
  正文 12→13、主内容 13→14、辅助 11→12、微标 10→11、强调 14→15；
  body 基础字号与 .md 相对单位自动跟随；15px+ 标题结构字保持（层级
  对比不变）。

## [0.7.15] - 2026-10-10

- **管理中心全量优化**（三份走查报告 42 条 → 6 批收官 + backlog/留长专项，
  共 51 commit；0.7.9-0.7.14 为内部迭代未留条目）：
  - **权限与安全**：管理面读分级（九敏感面普通用户 403）+ role 裁剪
    （普通用户仅任务/定时/Webhook 三可见面）；vault 收敛唯一编辑面（八字段
    merge 编辑器，entry 端 deprecated 补审计）；审批驳回（admin 一键否决
    +TTL 剩余）；裁决端 sqlite3.Row 兼容修复（e2e 抓出 500）。
  - **导航与去重**：tab↔hash 双向同步 + 五组重排（能力·自动化·观测·治理·
    平台）；流量 tab 并入安全出口卡（12→11）；设置页资源卡/资源页 MCP 收敛
    只读跳转；台账双源审计视图（ops·audit·both + CSV 导出）。
  - **补缺**：系统 tab（版本/uptime/磁盘/调度器/备份触发+校验，409 防重入）；
    任务页服务端分页（过滤/排序下推 SQL）；成本时间窗 7/30/90 + by_owner
    按属主聚合（「(无主)」桶不丢数）。
  - **流程与视觉打磨**：cron 编辑回填+触发 diff 确认；脏状态保护（切 tab/
    返回拦截）；Webhook 补编辑（token 不再随改吊销）；全局 Toast；命令面板
    Ctrl+K + tab 栏 ARIA/方向键漫游；设计令牌收敛（双红归一/硬编码色清零/
    圆角四档/字号五档 CSS+TSX 284 处/等宽栈单源）；emoji→feather 线性图标
    统一；触屏热区；单滚轴列表容器；时间戳统一 MM-DD HH:MM。
  - **交互升级**：原生 confirm/alert 全量退役（35+25 处）——全局确认对话框
    （danger 红键/Esc/回车肌肉记忆）+ toast 反馈。
  - **可观测**：资源探测历史入库（ping_history，最近结果+24h 失败数常驻）；
    workspace 占用落库（sessions.size_bytes，sort=size SQL 下推修分页页内
    重排旧缺陷）+ 后台全量重算端点。
  - **schema**：SCHEMA_REV 13（rev12 ping_history 表；rev13 sessions 占用
    缓存双列）；API 契约快照 +4 端点。
  - **测试**：1593 passed（新增 17 例对赌：读面分级/分页翻页/ping 聚合/
    by_owner 全覆盖/size 排序全局序等）；ruff/build/lint 全绿。

## [0.7.7] - 2026-10-09

- **多 Agent 工作台**：子代理自动人名 + Task 卡 agent_name 归属、子任务
  标签页、派发卡、agent chips、产物按 agent 归属分组、分类图标
  （SCHEMA_REV=9）；webui 多 Agent 工作台前端（icon rail 空间侧栏）。

## [0.7.8] - 2026-10-09

- **循环熔断双修：同名连败守卫 + 死工具不上面**（第四起生产实证）：
  venv 缺 playwright 使 9 个 browser 工具调用必死，模型陷入
  browser_click 逐像素递增 50 连败的搅动循环（两 turn 手动停）。根因：
  ①LoopGuard 指纹=name+参数，参数搅动即指纹变化，计数永远重置守卫全程
  沉默；②browser_mcp tools/list 无能力探测，死工具照常广告=纯诱饵。
  修复：LoopGuard 新增同名连败维度（`LOOP_NAME_FAIL_LIMIT=8`——同名工具
  无论参数怎么换连续失败即硬打断，文案带最近错误与环境缺失指引；本名
  成功才清零、交错免疫）；browser_mcp 能力缺失时 tools/list 空表不广告
  （tools/call 兜底错误保留）。

## [0.7.6] - 2026-10-09

- **直跑档位 MCP 执行域门**（三起生产实证的结构性收口）：冷启动模型反复
  被 sandbox 容器 bash 的「在场感」吸进外置容器，把「容器里看不到宿主
  路径」误诊成「工具未注入/执行域降级」——第三起（2026-10-09）thinking
  引用宪法路标原文仍进容器，宣告 prompt 层防线（宪法 §2.5/轮换 anchor/
  平台更正）到顶。结构性门：`security.off_tier_mcp_disallow`（默认
  `["mcp__sandbox__sandbox_execute_bash"]`，fail-closed 校验）在 sandbox=off
  档写进会话 settings 的 deny——引擎 PermissionEngine 执行时回填
  「权限规则拒绝」把模型推回内建 Bash（与 claude CLI deny 语义同构，
  WebSearch/WebFetch 禁用的同机制先例）；隔离档不受影响。升级流程新增
  存量会话 settings 重刷扫描（单会话失败跳过不阻断）。三落点同步：
  .claude disallow / .loadn / .agent。

## [0.7.5] - 2026-10-08

- **修 upgrade healthcheck 无凭证必 401**（发版被卡实证）：token 生效的
  生产面裸 urllib 探测必 unauthorized（机生 var/server_token 14 天宽限期
  一过），曾致 v0.7.0/v0.7.3 升级误判失败连滚两级（新版本实际已在跑，
  只能手动切指针）。healthcheck 现带 Bearer 凭证：人配 server.token
  优先，回落机生 var/server_token。
- **轮换 anchor 补执行域路标**（生产实证续修）：v0.7.2 的宪法路标对轮换
  冷启动无效——context_inflation 轮换后模型无「内建 Bash 曾成功」的历史
  惯性，anchor 只说「去读盘」不说「在哪个域读」，任务第一步物化
  `mcp__sandbox__` 的 bash 在外置容器打转三轮、误诊「内建工具未注入」
  报无法自救（内建工具一直在工具面）。现轮换 anchor 复用宪法 §2.5 同源
  真源按档位分形渲染路标（直跑=宿主全机/隔离=平台沙箱，均点名 sandbox
  MCP 是另一个域），渲染失败降级纯台账指引不阻断。二道防线（ToolSearch
  物化域警告/跨域混淆探测）记 backlog。

## [0.7.4] - 2026-10-08

- 修 refresh_default_assets 的 PATHS 取值形态（dict 键索引——首版
  属性访问在生产炸 AttributeError 且被不阻断捕获掩盖）。

## [0.7.3] - 2026-10-08

- **数据根模板遮蔽根治**（生产实证续：v0.7.2 的执行环境节修复被数据根
  v0.6.x 旧模板拷贝遮蔽——behavior_dirs 数据根优先覆盖代码根，而部署
  期复制的默认拷贝从不跟随版本更新）：①升级流程新增
  refresh_default_assets——数据根 prompts 里与**任一历史 release 原版**
  逐字节相同的未定制拷贝自动跟随新版刷新，用户定制版（与全部历史版
  不同）原样保留②生产数据根旧模板已手动刷新（备份 .bak-v072）。

## [0.7.2] - 2026-10-08

- **会话宪法新增「执行环境与 Bash 路标」节**（生产实证修复）：直跑
  档位下模型曾选 `mcp__sandbox__*` 的 bash 进了**外置资源容器**
  （独立文件系统 /home/gem），找不到宿主代码仓——内建 Bash（宿主）与
  sandbox MCP（容器）是两个执行域，模型无从分辨。现按档位动态渲染：
  直跑=「内建 Bash 就在宿主全机；sandbox MCP 仅资源桥接，读本机代码
  绝不用它」；隔离=「内建 Bash 在沙箱内按挂载表可见；两个容器不同域，
  需宿主资源时声明需求停下」。存量会话不回填（宪法是脚手架期文件）。

## [0.7.1] - 2026-10-08

- **用户徽标归位**（UI 反馈）：登录后的用户身份/登出从右下角悬浮块
  移到**侧栏底部**（sidebar-foot，管理中心按钮上方）——悬浮形态反馈
  突兀；TokenGate 回归纯登录门职能。浏览器对赌：徽标在侧栏容器内+
  悬浮形态不存在。

## [0.7.0] - 2026-10-08

- **生产实证修复：非 ASCII token 头 500**（生产隧道链路
  ERR_HTTP2_PROTOCOL_ERROR 排查定位）：客户端存了含非 ASCII 的坏
  token（latin-1 高位字节经 h11 放行进 str）→ hmac.compare_digest 抛
  TypeError → 500，经 HTTP/2 隧道层（花生壳云端）表现为流 RST=浏览器
  报 ERR_HTTP2_PROTOCOL_ERROR 200 (OK)。修：三通道比较统一 utf-8/
  replace 编码 bytes（恒定耗时保持）；对赌：单元级坏 token 双通道
  （头/query）安全拒。排查结论：服务端三端点毫秒级完整 200、gzip/
  长度正确——隧道 RST 的直接诱因是 500 响应被云端转成协议错。
- **多用户批3：记忆域收口+渠道认领归属**：①记忆管理面属主收口
  （隔离缺口修复：domain key 直读无复核——user 域=全局知识库改 admin
  维护（普通用户 403）；p: 项目域经 hex→projects 反查（git 根探测
  结果缓存）属主判定，他人/无主域 404 不暴露；读写同门单点收口）
  ②渠道归属设计落地（渠道线程无 cookie——由认领表决定归属）：admin
  在渠道卡绑定表把 chat 认领给用户（PUT bindings/{chat_id}，审计
  入账）；认领后该 chat 经渠道 /new 建的会话自动落属主、换绑保留
  认领③share 铸链复核确认已收口（经会话属主门）；vault 维持 admin
  全管（按用户分级记 backlog）。对赌：user 域 403/404 语义区分、
  他人项目域 404、认领前后渠道会话归属断言；测试卫生（白名单还原/
  binding 清理/查询精确化）。
- **多用户批2：用户管理面+隔离收口**：①用户管理（admin）：
  /api/auth/users 列表（带活跃会话数）/建号/改角色/启停/重置密码——
  禁用即时踢下线（删全部会话）、不能禁用/降级自己（防锁死管理面）、
  全操作入审计；前端 SettingsTab「用户与账号」卡（非 admin 显示权限
  提示）②属主接线补齐：webhooks/projects/schedules/categories 四面
  （建号落主+列表过滤+patch/delete 属主 404——categories 补 owner_id
  列）③hooks/schedules 写面从 admin 双头降为普通面（多用户语义：
  普通用户自管自己的自动化；owner 复核在路由内；W0 钉版与 hooks
  认证测试同步更新）④审批 decide 属主复核（cookie 普通用户裁决他人
  会话的审批=404；Telegram 渠道线程 user=None 放行不变）⑤内置心跳
  job：普通用户可见可暂停（全员有意义）但删除需 admin。对赌：批2
  e2e（四资源过滤/越权裁决 404/禁用踢下线/防自禁）+W0 钉版 regen。
- **多用户账号密码登录与空间隔离（批1：认证内核+核心面）**：用户
  反馈「让用户记 token 不合理」——按方向评审定完整多用户+隔离。本批：
  ①users/auth_sessions 表（pbkdf2-sha256 260k 轮标准库哈希——依赖红线
  内）+sessions/projects/scheduled_jobs/webhooks/channel_bindings 加
  owner_id 列（migration）②登录/登出/安装向导/改密/me/status 端点：
  httpOnly SameSite cookie 会话（30 天滑动续期、UA 留痕、登录失败恒定
  耗时、审计 auth 全入账）③中间件双通道：cookie 会话优先（管理面要求
  admin 角色），token/宽限通道原语义不变（CLI/存量部署与全部既有测试
  零破坏——通道 user=None 时属主检查放行）④属主隔离核心面：
  _get_session_or_404 单点收口（五路由文件共用——越权=404 不暴露存在
  性）+会话列表按属主过滤+建会话落 owner；contextvars 贯穿 sync 路由
  线程池⑤setup 安装向导：首账号=admin 且存量数据自动归并（legacy
  owner NULL 行 claim）；账号体系建立后未登录访客主动弹登录门
  （auth_required——不靠等第一个 401）⑥前端 TokenGate 重写：安装向导/
  登录表单/已登录用户徽标（登出）+token 输入降级为「高级」折叠。
  e2e：内核全链（setup 归并/登录/列表过滤/越权 404/B 非管理面 403/
  登出失效）+浏览器登录门渲染与错误反馈。
- **浏览器级 e2e 补面 + 设定↔UI 全量审计补齐（9 项 UI 能力）**：
  ①新增 tests/e2e_ui/（playwright chromium headless 连真 uvicorn+fake
  引擎，零 token）三条旅程：SSE 流渲染+resync 快照消费不清空（六轮修
  A1 的运行时对赌）、审批卡实时出现不刷新（A2 对赌）、「始终允许·确切
  →策略落库（P10 新 UI 对赌）——前端从此有运行时验证面（此前仅 tsc
  +build，resync 清空这类纯运行时 bug 无测试可抓）②**P10 per-target
  三档补全 UI**（设定审计最大缺口：审批卡加「始终允许·确切/域名+动作/
  目标全放行」三键 + 安全中心「目标放行策略」管理卡——list/改档/删/
  手工建/skill targets 只读建议；此前全链零 UI）③**P12 技能建议卡**
  （SkillSuggestCard：引擎检测教学/纠错 → 会话内可编辑卡片 → 确认固化
  （过八类扫描）/拒绝（7 天抑制）——闭环此前断在决策端）④Telegram
  启停**热起轮询线程**（原勾选启用后实际收不到消息直到重启）⑤skills
  供应链锁状态露出（pinned/lock_ok 字段+徽标——「挂着但 agent 说没有」
  的不可见故障可见化）⑥记忆 draft「待确认」角标⑦渠道卡会话绑定表
  （chat↔会话+游标）⑧heartbeat 降频「降频中」徽标⑨routines 安装
  existing 幂等文案区分。审计确认已良好覆盖：egress 三态/白名单/授权、
  KILL_ALL、webhook、审计链、MCP、引擎切换、vault/成本/notify 等。
- **六轮复查批（前后端契约 diff+修复对抗复审，12 项）**：换三新方法论
  ——前端 ui/src 从未系统审查过 + 近六 commit 的修复本身是最大新 bug 面。
  ①**resync 空载荷清空会话**（Critical：删/改消息发 {}，前端当全量快照
  消费——另一 tab/断线回放路径把 messages/turns/artifacts 全清成空）→
  改带整包快照 ②**purge 实例会话级联删掉整个递归 job/内置心跳**（回填
  session_id 与 delete_session 级联的组合炸弹——清一个旧会话=日更任务/
  心跳静默消失）→ 级联前摘 new_session 类指针 ③**approval 事件从未被
  SSE 订阅**（agent 请求审批时卡片永不实时出现，冻结等裁决须刷新页面）
  ④**egress '*' 广播永不投递**（_subs.get('*') 恒空=数据流面板「SSE
  驱动不轮询」的设计从未生效）→ publish('*') fan-out 全订阅+前端放行
  广播 ⑤job_fired/interrupted_salvaged 补订阅（定时触发/重启补记账的
  即时反馈）⑥decideApproval 吞 ok:false（host 非法/并发窗口/非 pending
  时点击无反应零反馈）→ alert 真因 ⑦调度 claim 改 **compare-and-set**
  （due_jobs 读与 claim 写无锁——服务端循环与手动 tick 并发双 fire，
  fires 翻倍+双投递）⑧单次 job 投递失败置 paused+审计（原 claim 推
  +24h 后无告警面——「明天才补」且面板无异常）⑨upsert ON CONFLICT 真
  兜底（索引建置失败的库回落旧路径——注释宣称的 fallback 此前不存在）
  ⑩surrogate 漏网两处（add_message/scan_session——API JSON 体转义与
  rglob 文件名）⑪advance_boundary 锁结果检查（fail-closed 漏网实例）
  ⑫Telegram 投递拒绝回执（熔断期间消息静默消失）+前端 new_session
  回填实例链接放行。对赌新增 6 条（purge 保 job/广播 fan-out/resync
  快照/单次失败 paused/add_message 清洗）。
- **三轮 backlog 中优清偿批（9 项）**：①lone surrogate 三通道清洗
  （sanitize_text：transcript 两处写+session_events+外部命令钩子——原
  surrogateescape 非常规文件名经工具结果进入事件流即 UnicodeEncodeError：
  整 turn error/上下文丢失/PreToolUse 安全钩子 fail-open）②skills.create
  的 description 单行化（多行值注入 source:=供应链锁 fail-closed=skill
  被引擎拒索引自毁）③webui/引擎两套 frontmatter 解析器统一（原首键胜
  vs 后键覆盖——重复键时管理页与引擎注册名错位）④artifacts (session,
  path) 唯一索引+upsert 原子化 ON CONFLICT（原 SELECT→INSERT 竞态双行，
  mtime 更新丢失+摘要双计费；migration 先清存量重复行）⑤DELETE 单条
  消息级联置空 turns.message_id（生产 4 行悬挂）⑥_finish 启动即置
  closing：收尾窗口内到达的 steer 拒收回落排队（原落在 missed 快照与
  active.pop 之间=永久丢失）⑦收养闸挪到全局信号量外（原 gate 等待者
  空占 max_concurrent 槽=收养期间全引擎新 turn 冻结）+loop/done 防御
  （单例状态跨 loop 残留闸不再挂死）⑧submit 的事件发布失败不再让 turn
  卡死 queued（SSE 丢一条可接受，turn 永久排队不可）⑨记忆域锁超时
  fail-closed 补齐 edit/promote（remember/forget 之外的最后两处无锁
  RMW）+session_events 启动全局清扫（原只在该会话下一 turn 收尾时触发，
  长期不活跃会话存量永不收缩——生产 63% 超期）。**过程教训**：_migrate
  热路径加的每连接 DELETE+CREATE INDEX 写事务与高频事件写并发=写锁排队
  风暴（export 30s 超时实证）——索引建置加 sqlite_master 门禁后过。
  对赌新增 7 条（surrogate 两面/skills 单行+解析统一/upsert 原子/steer
  closing 拒收/消息级联/域锁 fail-closed）。
- **三轮 backlog 高优清偿批（5 项）**：①Telegram offset 持久化（kv
  落盘，重启从确认位续拉——原归零重放 24h 内全部 updates：消息双投、
  /new 重建会话重绑、旧会话孤儿化）②重启丢插话修复：salvage 现在读
  steer 文件——输出日志重放时按 steer 回执摘除已注入的，未送达的回队
  为新消息（原插话彻底丢失无提示）；turn 终态/salvage 后清 steer 文件
  （原跨 turn 无限累积）③KILL_ALL 全局熔断 fail-closed 到 submit 面
  （原只拦调度+已 lock 会话：应急制动期间聊天/API 对空闲会话照常驱动
  agent——端点宣称的「拒绝新任务」半开）④backup restore 三守卫：源
  须完成品（有 manifest）、主库 WAL 非空拒恢复（活库覆盖二次损坏）、
  预备份失败中止+rsync 返回码必查（原半恢复=新 DB 配旧工作区）⑤广播
  事件行（session_id='*'，egress 逐请求双写不挂 turn）按保留窗清理+
  hard_keep 兜底挂调度 tick（生产 2.5 万行无界增长，275MB 库主因）。
  对赌新增 5 条（offset 续拉/salvage 摘除+回队+清文件/熔断拒新+解除
  恢复/restore 三守卫/广播清窗口+兜底）。
- **三轮多方法论复查修复批（并发红线 6+高/中 5 项）**：故障注入/
  并发时序矩阵/序列化边界/重启幂等/生产数据逆向五路侦查——①**审批并发
  双写**（decide/consume 的 SELECT→UPDATE 无写事务无守卫：Telegram 轮询
  线程×webui 线程池双开时否决可盲写覆盖批准、同码可双消费=不可逆动作
  双执行）→ BEGIN IMMEDIATE 串行化 + UPDATE 带 status 守卫 + changes()
  核对②**审计哈希链并发分叉**（生产库实证 3 处两行 prev_hash 相同——
  SELECT 链尾与 INSERT 之间无锁）→ 进程内 threading.Lock + BEGIN
  IMMEDIATE 双保险③**heartbeat 空转计数是死代码**（_heartbeat_last_empty
  返回值被丢弃且 _hb_advance 无 count=True 调用点——三防②③从未生效，
  旧测试手工改 label 才绿）→ 真路径接线 + 实投回填 session_id + 低频档
  2h 探针自愈（防 ×3 后永久停投）+ 产出恢复高频④**调度 fire 半途失败
  20s 重投风暴**（settle 在副作用后：submit 抛/记账写失败时 due_at 留在
  过去，new_session 类每 20s 造一个孤儿会话）→ fire 入口先 claim 预推
  due_at⑤**记忆域锁超时后无锁 RMW**（与持锁方整文件互覆盖=丢条目/复活）
  → remember/forget fail-closed 放弃本次变更⑥**skill 供应链锁裸 RMW+
  非原子写**（并发丢条目=skill 被 fail-closed 拒索引；写一半截断=全部
  外部 skill 失索引）→ flock+进程锁+tmp/rename 原子写⑦edit_entry 单行化
  （#15 漏的编辑通道：多行 summary 使 frontmatter 提前闭合）+reason 同款
  ⑧prune_events 失败不再把 done 覆写成 error⑨审批过期清扫挂调度 tick
  （生产 23 行 pending 全超 TTL 僵尸；顺带补 decided_at）⑩用户消息 argv
  加 -- 终结符（单词消息 --version/-h 被 flag 劫持）⑪routine 安装幂等
  （双击/重发=每天双份推送）。对赌新增 12 条（并发三面：审批裁决/同码
  消费/审计链 8 线程；真路径空转计数 ×1→×2→×3 降频；claim 防风暴；
  8 线程锁不丢条目；sweep 幂等+decided_at；flag 不劫持；install 幂等）。
- **二轮全面分析修复批（高/中 13 项）**：致命批之后的高/中清剿——
  ⑥常规压缩点补反思调用（原只挂 overflow 自救路径，正常压缩的摘要
  从不进反思=P12 特性半残）⑦heartbeat cron 归正 7,37 双分钟点（"7,30"
  在本仓 cron 解析=单值每小时一次≠30min 档）⑧记忆注入单读共享
  （select_injected 调一次，hits_of+render_block 共用 picked——两读盘
  间隙后台抽取落盘会造成 memory_hits≠实际注入的 TOCTOU）⑨CLI _Patched
  属性委托（非下划线属性透传内层——诊断器探属性 AttributeError）⑩
  Telegram 回调**绑定校验**（审批须属于绑定到本 chat 的会话：原任一
  白名单 chat 可枚举小整数 aid 裁决他人审批；码路由到审批所属 sid 非
  当前绑定）⑪send_reply Markdown 失败降级纯文本重发（原走断线退避=
  游标不推进→同一失败行无限重试+队列头阻塞）⑫引擎注入 user 事件带
  engine:true（consolidate 不把截断 nudge/自检 gate 当用户教导触发
  建议卡）⑬内置心跳 job：PATCH 403 禁改（三防档位参数不可绕）+ 删除
  =kv 哨兵永久关闭（原删即重启复活）+ 去重键改恒定形态（is_system
  AND kind，原 label LIKE 用户可骗）⑭remember dup 原位更新返回自身
  条目（原 [-1] 挪尾后返回别的条目）⑮⑯summary/origin_session 写入
  前单行化（换行=frontmatter 串键/伪造溯源键）+ advance_boundary 入
  域锁（RMW 与写入并发丢 entries）⑰decide 并发窗口如实回执（重读
  真态 approved-race，不谎报失败）⑱executed 态不算否决⑲浏览器预算
  随 open 重置（新任务不吃上一任务剩额度）+ 冻结拒步不烧预算⑳回调
  answer 面 try 包裹+审计带 by ㉑notify_approval fetchall 多绑定全送
  ㉒MCP discover 降级分支 stop 再抛不炸㉓webhook 未知 token 恒定耗时
  比对+审计带来源 ip。对赌新增 11 条（system job 守卫三段/单读一致/
  dup 返回/frontmatter 单行/engine 标记/常规压缩反思/预算重置/ip
  留痕/绑定校验/Markdown 降级）。backlog：decide 端 admin 面授权、
  promote 跨域原子性、update_lock_entry 无锁、_fm_upsert 换行防御。
- **二轮全面分析修复批（致命 5 项）**：三路侦察 + 逐条实证后修——
  ①调度器 Row/dict 双态统一在 fire() **入口**（to_dict 原插在 KILL_ALL
  检查之后：:155 job.get("id") 对 Row 炸穿被 pass 吞掉→**kill 开关
  fail-open**；_heartbeat_last_empty 同款→heartbeat 20s 热循环永不投递；
  接线级对赌再抓回一次——Row 直传+KILL_ALL 双形态）②heartbeat ×N 语义
  归正：实投成功清零（原 _hb_advance(fired=True) 死代码，3 次忙跳过后
  **永久停投**）、忙跳过/降频不计数（忙≠无产出）、label 解析带 try、
  降频后 cron 同步进本地 dict ③**后台任务排空**（fire-and-forget 三连
  在 -p 模式 asyncio.run 收尾被取消——平台 webui 主路径上记忆抽取/P12
  检测从未写完过）：_spawn_bg 登记防 GC + drain_bg（30s 超时兜底）挂
  _shutdown_bundle ④P12 库副本**先扫后写**（原顺序红线内容留在平台
  技能库任意后续会话可挂载执行）+ 同名落位用指纹后缀循环（-taught 二次
  冲突静默覆盖）+ description/origin 单行化（frontmatter 换行注入）⑤
  ws_of 统一 DB 感知（P7 sources/P12 suggest/P13 票三处原用
  workspace/<sid> 拼接——**项目子任务会话全错位**：sources 恒 deleted、
  固化 404、票永不生效）；.mcp.json SID 注入改 DB 反查；票写失败留痕。
  测试侧：decide 类测试隔离平台技能库根到 tmp（原直写真实 skills/——
  污染+跨 run 409）；新增 Row 生产路径/KILL_ALL 翻转/库红线零残留/
  drain 排空四条接线级对赌。
- **P1-P13 全面复查修复批**：修复生产路径三严重 bug——①heartbeat 三防
  是死代码（fire() 不路由 is_system job，生产从未执行忙跳过/降频；修路由
  + 经 fire() 的接线级对赌）②P12 教学检测在带工具的 turn 恒漏检（users[-1]
  恒为 tool_result；过滤非人话块）③P7/P8 项目域记忆 hits 在 sources/chips
  恒误报「已删除」（域枚举名≠目录键；按会话项目域目录解析）。设计缺口
  四项——④P13 敏感冻结补全「单步放行」三层（.mcp.json 注 SID env→审批
  批准落一次性票文件→冻结处验票消费；此前审批从不建、文案对模型说谎）
  ⑤P12 技能确认改双写（会话工作区立即生效 + 平台技能库跨会话持久——
  原只写工作区，「下次自动启用」跨会话不成立）⑥P5 promote() manifest
  读改写入域锁（并发丢更新残留点）⑦P12 pending 建议卡单槽保护（未决策
  不被覆盖）。过程又抓一 bug：sqlite3.Row 无 .get()——fire() 新增路由
  对全部调度 job 抛 AttributeError（7 测试红出）；测试隔离修复（busy
  检查全局语义下跨文件残留 running turn 串扰）。中项留 backlog（P13
  预算进程级语义/敏感正则过宽可配、P9 回信 25s 延迟、P3 token 入 URL
  日志面、P6 frontmatter 换行值、P12 双通道同捕）。
- **视觉 GUI 工具层（P13，CUA 兜底）**：browser_mcp 扩四纯视觉工具——
  browser_screenshot（viewport png→base64 vision block，**不注 DOM 信息**）、
  browser_click(x,y)/browser_type(text)/browser_scroll(dy)（坐标/键盘，
  无 CSS 选择器）。**敏感冻结**（确定性、模型之外）：动作前 URL 命中
  支付/登录/验证码等模式（SENSITIVE_URL_RE 可配正则族）→ 拒本步 +
  approve.create 审批请求 + 通过后仅放行该单步（下一步重新冻结——
  连续两步敏感操作永不自动放行）；screenshot 只读不冻结（能看不能动）。
  **预算**：screenshot≤20/click≤30（超限 RuntimeError 终止汇报）；步间隔
  ≥800ms 节流。**自纠**：click 后自动补 screenshot 回图供模型验证。
  审计 browser_cua（坐标/域名/动作）全入账本；截图不留存。四工具经既有
  stdio MCP server tools/list 面注册（引擎 .mcp.json 即得）。fake
  playwright 页面测试四件全绿；真机静态页「截图→点→验证」与支付页冻结
  手测未做（无 CDP 沙箱环境）。
- **经验→技能固化闭环（P12，本批主战场）**：纠正/教学一次→沉淀可复用
  技能。**纠错信号检测**（确定性词表挂 turn 收尾，禁模型猜常开）：显式
  教学（以后都/记住要/always/never…）与否定纠错（不对/错了/重做…）两类
  才触发；防自激每会话 ≤2 次。**建议卡**：命中写会话工作区
  .loadn/skill-suggest.json（预填名/描述/正文=用户原话+上轮摘要，不改写
  语义），webui 卡片可编辑；确认→写项目 .agents/skills/（**过 W4 八类
  供应链扫描**，红线拒写；origin: user-taught 戳——自备内容不进 P0-3
  锁，实测 source 字段会撞锁拒索引）；拒绝→负样本（同类指纹 7 天抑制，
  引擎侧同文件）。**压缩后反思**（默认 off，env
  LOADN_REFLECT_AFTER_COMPACT）：cheap 通道读压缩摘要 → ≤3 条操作教训 →
  项目记忆域 **draft 条目**（带角标待确认——P6 记忆页编辑保存即转正，
  绝不自动落盘）；反思不触发纠错检测（防自激）。全链路审计 type=
  consolidate（accepted/rejected/scan_rejected/lesson_confirmed）。
  架构：顶层 loadn/consolidate.py（memorystore 先例，引擎 loop 与 webui
  决策面共用，进程边界安全）。手测真实纠正→存技能→新会话命中未做
  （loop 级触发/接受/索引可见/拒绝抑制/反思 draft 全链 API+引擎对赌）。
- **Heartbeat 巡检 + Routine 模板包（P11）**：schedule 加 destination
  三档（dashboard 默认零改 / notify 推送 / notify+artifact 推送+确保
  会话 artifacts 目录并附路径）。系统级内置 heartbeat（🫀 is_system=1，
  30min cron、assistant 档、可删即关）：三防——主队列忙跳过本轮、
  连续空轮计数编 label 尾标（实投清零）、连续 3 轮无产出自动降频 30min→2h
  （🫀·low 前缀+审计，面板可查）。routine 模板包 5 例（晨报/资讯论文
  巡检/凭证预算体检/日程提醒/仓库日报），调度页「模板库」：Ready 一键
  启用 / Needs setup 显示缺什么+去配置链接；**安装=复制为用户 schedule**
  （is_system=0，与平台升级解耦）。SCHEMA_REV 8（destination/is_system
  两列 additive）。手测空转心跳未做（三防+安装 API 全对赌）。
- **按目标系统的权限三档（P10，allow/ask/never）**：外部副作用动作的
  目标级持久策略——target_policies 表（match=域名精确/*.suffix 通配或
  动作类名；kind host|action）。决策序在审批门之前：never→建审批+自动
  否决（全链路留痕）；always→建审批+自动批准（一次性码随 create 响应
  给 agent 即用即 consume——用户对该目标的常设决定语义，与逐次审批同一
  条 consume 链）；ask/无记录/**表损坏**→原审批门（fail-closed）；多规则
  命中最严优先（never>always>ask）。host 维度与 action 维度叠加取严。
  挂两点：POST /sessions/{sid}/approvals（bash_allow 本地动作不进此表）
  与 egress 出口 ask 门（never 直接拒 / always 落临时授权同审批批准
  回收语义）。审批卡「Always allow」三档窄化（exact=动作类+参数指纹 /
  domain-action / target，created_from=approval:id）；SKILL.md frontmatter
  targets: 仅建议展示绝不自动生效。管理面 /api/admin/target-policy CRUD
  （改动入审计 policy_change）。手测某域名 never 后浏览器动作被拒——
  UI 手测未走真浏览器（API 层 never/always/ask 全对赌，如实记录）。
- **Telegram 双向对话渠道（P9/P9b）**：ChannelProvider 抽象（WhatsApp/
  Signal 注册位预留）+ Telegram 首实现——长轮询 getUpdates（指数退避
  1s→60s，成功复位）；白名单 chat_id（fail-closed：非白名单忽略+审计
  channel）；bot 消息丢弃（防 loop）；每 chat 限速 10/min；命令
  /new /bind /status /unbind；文本=绑定会话用户消息（ENGINE.submit 经主
  loop 线程安全投递）；turn 终态增量回信（Markdown，>4096 按段分段）。
  管理面 /api/admin/channels（token 只入 vault password 位、白名单/启停
  热生效、getMe 健康探测）+ 资源控制台「渠道」卡。**P9b**：审批请求推
  内联键盘（Approve/Deny），回调走既有 decide 语义、一次性确认码经
  steer 注回会话。SCHEMA_REV 6（channel_bindings）。手测真机问答/审批
  未做（无 bot token 环境；fake API 五件验收全绿）。
- **来源 chips + 动作台账页（P8）**：消息流里带 memory_hits 的 assistant
  消息下方渲染来源 chips（🧠用户域/📁项目域 + id8），点击弹层看记忆全文/
  当前状态（存在/已修改/已删除）/reason/来源会话，「去记忆页编辑」直达
  管理中心记忆 tab。新增 `GET /api/activity` 三源聚合（工具动作
  bash/文件/网络 + 审批全态 + 审计拦截）——过滤（会话/类型/状态）+ 分页
  （limit≤200，工具源 400 行有界窗口，禁大表扫）；卡片三态完成/失败/
  被拦截待审批（带「去审批」直达会话）+ 已否决态；管理中心「台账」tab。
- **记忆来源标注 Sources 数据层（P7）**：记忆条目改**稳定 id**（域|溯源|
  摘要|内容 的 sha1[:8]——同内容重抽幂等原位更新，不再换 id）；注入行首带
  `[memory:<id8>|溯源]`（人类可读）。每 turn 实际注入清单写入 assistant 消息
  JSONL 扩展字段 `memory_hits: [{id,domain,reason,hash}]`（选择器与渲染
  共用单一真相——节关/被预算裁=空清单；旧记录无字段读取不报错）。reason
  枚举 explicit/inferred/user_pref/project_fact（直写=explicit、自动抽取按
  域=user_pref/project_fact，存条目 frontmatter 与 manifest，注入透传）。
  新增 `GET /api/sessions/{sid}/messages/{mid}/sources`：命中记忆全文+
  来源会话 id+当前状态（present/modified/deleted——已删除经 git 史回溯
  内容）。messages 表加 memory_hits_json 列（SCHEMA_REV 5，additive）。
- **webui 记忆管理页（P6，Lindy「不是黑盒」语义）**：管理中心「记忆」tab
  ——域 tab（用户级/项目级）、左条目列表右编辑器（源码/预览双模式，
  react-markdown 复用）、历史侧栏（版本查看+恢复）、删除二次确认。API
  `/api/memory/*`（7 端点，写操作 admin 双头）：新建/编辑**保存即 commit**
  （`memory: manual:webui …`）、编辑与删除**重跑蜜罐/凭证护栏**（命中 400
  返回原因，不落被拒内容）、删除留史、已删条目按原 id 重建恢复（溯源从
  版本 frontmatter 读回）、禁整仓 reset。新建/编辑/删除/恢复入审计账本
  （type=memory；查看不记）。**架构**：存储层抽顶层 `loadn/memorystore.py`
  （进程边界禁 webui 入 loadn.core，而域锁/manifest 协议必须单实现——
  skilllock 同款先例），引擎侧转消费者+再导出（调用方导入路径不变）。
- **记忆 git 版本化（P5，MemFS 语义）**：一次 commit=一次「记住」——域目录
  首写 git init（本地仓，永不触网络，GPG 关），写入=add -A+commit
  （`memory: <摘要> [session:<id>]`，LRU 淘汰的删除同 commit 入史可找回）、
  忘掉/提升各有独立提交、护栏拒绝留 `--allow-empty` reject 提交（被拒内容
  不入树）。**并发安全**：manifest 读改写+淘汰+提交全段入跨进程 flock 域锁
  （用户域全局目录多会话并发是常态——20 并发实测曾互抢 tmp 丢更新，已修）；
  锁超时=文件照写、commit 让下趟补。CLI 扩展 `loadn memory log
  [--domain]` 与 `restore <commit>`（恢复单条重新入库，禁整仓 reset）。
  git 缺席静默降级为无版本记忆（读写不受影响）。
- **用户级跨项目记忆域（P4）**：域键抽象 project/user——新增
  `$LOADN_HOME/memory/_user/` 全局域（换项目不再失忆）。归属判定为确定性
  启发式（禁模型猜）：第一人称偏好词表 ∧ 无路径/文件/包管理指称 → user，
  拿不准 → project 宁保守；词表经 `memory/user-domain-words.txt` 可扩充。
  注入两段：`[user-memory|溯源]` 置于 `[memory|溯源]` 之上（身份先于项目）；
  两域同守蜜罐/凭证护栏与 LRU 上限。"忘掉 X"跨两域生效；新增 CLI
  `loadn memory promote <id>` 手动提升。开关 `LOADN_USER_MEMORY=off`
  （默认 on）= 显式面拒绝+目录零创建+注入面零读，行为与单域现状逐字节
  一致。不迁移存量记忆；boundary 锚点仍只存 project 域 manifest。
- **Webhook 事件触发入口（P3）**：外部事件（PR/支付/表单）→ agent 会话。
  实体 {token(20hex)/name/profile/prompt 模板/enabled/allowed_ips/限流}，
  CRUD 管理面（`/api/hooks`，admin 双头）+ Webhooks 管理页 + 调度页并列卡。
  公开触发 `POST /hooks/{token}`（挂 `/api` 外——W0 只护 /api，token 即凭证，
  share 同构；host_guard 照守）：校验→限流→渲染→建 session 后台执行，
  `202+{session_id, run_id}`；`GET /hooks/{token}/runs/{run_id}` 轮询。
  安全：命中/拒绝全入审计账本（TYPES 扩 `webhook`）；payload 仅 `{{payload}}`
  字面替换（禁求值）、≤64KB 截断标注、整体作用户消息（不可信，不解析为
  指令）；限流 6/min 默认；IP 白名单不信任 X-Forwarded-For（fail-closed）；
  SCHEMA_REV 3→4（webhooks/webhook_runs 两表，additive）。卡面「/api/hooks/
  {token}」路径按 W0 现实修正为 /hooks/{token}。签名校验留 TODO。
- **MCP 工具懒加载 ToolSearch（P2）**：单 server 工具数超阈值（默认 15，
  env `LOADN_MCP_LAZY_TOOL_THRESHOLD` 覆盖，0=关）时不全量注入工具面
  （大 server 单家可吃 12.6 万 token）——只注册 `ToolSearch`：参数 enum 即
  索引（name+description 首句+来源 server），点名即物化并返回完整
  inputSchema（一轮完成，禁止两跳猜参数）；复查补强：直接调用索引内工具
  由 loop 当场物化执行（不吃「未知工具」错误）、disallow 的延迟名在 build
  侧预过滤出索引（enum 不可见，fail-closed）。暗礁处理：引擎内部直用的
  `mcp__lsp__diagnostics` 永不延迟（防 LSP 诊断回注静默失效）、
  tool-call-repair 已知工具集含延迟名、延迟连接与会话同寿命（会话内
  schema 缓存）。验收：50 工具 fake server 载荷降 >60%、≤15 逐字节回归
  一致、loop 级一轮两调用链路绿。result 事件加可选 `mcp_deferred`
  观测字段（transcript 侧，同 diffs 语义）；`init.tools` 保持 spawn 快照
  语义（PROTOCOL.md 注记，无契约变更）。
- **技能目录兼容 agentskills.io（P1）**：发现根新增项目级 `.agents/skills/`
  （开放标准目录、`npx skills add` 落点），同名优先级最高、照过 P0-2 信任门
  ——负路径对赌实测抓出信任门资源枚举不认 `.agents` 的真缺口（只带该目录的
  clone 仓库会被判「无资源」直接放行），已补。frontmatter 解析容错兼容
  agentskills.io 形状（缺 name/description 回落默认值，`allowed-tools`/
  `metadata` 等字段忽略不炸）。安装三来源：GitHub repo/tree URL、
  `owner/repo/path` 简写、任意 https `.zip`/`.tar.gz` 归档 URL（明文与非
  归档扩展名 fail-closed 拒绝）。**安装↔供应链锁打通**：远程来源装完即
  盖 `source` 戳 + 写 `$LOADN_HOME/skills.lock.json`，out-of-band 篡改 →
  引擎拒索引；经管理面编辑/重装自动刷新锁（zip 上传视作用户自备不 pin）。
  新增导出：任一 skill 导出为 agentskills.io 兼容 zip（frontmatter 规范化
  补必填字段、剥 `source` 戳与 `.loadn-*` 内部元数据，可原样装回）。
- **测试质量战役（T + M0-M6）**：行覆盖 78.8%→**83.1%**（CI 门同步收紧）；
  自研突变测试 runner（`scripts/mutate.py`，AST 定位 5 算子+窄测试集映射）
  对 41 个安全与核心文件注入 **2589 个变异**，杀伤率 **76.1%**
  （安全批 483/731=66%、功能批 1488/1858=80%）；补 ~110 例否定路径
  对赌测试（全部注入复验）；挖出并修复产品真 bug 11 个（含 Write 工具
  mtime 守卫缺失、repomap 类方法盲区、backup 同秒重入污染恢复源）。
  逐文件终值与等价变异白名单见 `tests/TEST-PLAN.md` §七。
- **CI 突变回归门**：mutation job 周跑 8 文件子集逐文件下限
  （`tests/TEST-PLAN.md` §七）；pip-audit 供应链周扫。
- **测试同步纪律入宪法**（`CLAUDE.md`）：新文件必进 TARGET_TESTS 映射/
  守卫必配否定路径对赌/合入前跑该文件突变窄集/覆盖率门只升不降。
- evals 场景 5→10；契约 v1/v2 对赌补全（tool_use_failure 终态事件、
  平台 durable 事件转发两个真缺口修复）。

- **内置心跳 job 的面板适配**：PATCH 对 system job 放行 status-only
  请求（「停用走暂停」兑现——暂停心跳与永久关闭是两档能力，夹带其他
  字段仍 403 fail-closed）；前端排程面板对内置 job 隐藏编辑入口、删除
  确认提示「永久关闭，重启不重建」。

## [0.6.25] - 2026-10-03

- **产物摘要回填可靠性**：单 turn 会话收尾那次若模型输出格式漂移会静默
  失败且无重试时机（实测病例：ebbe 会话 6 产物停留英文文件名）。三层修复：
  - 静默路径全部留痕（格式不中/0 命中告警入日志，不再无声 return 0）
  - **会话打开兜底触发**：GET 会话详情发现缺摘要行即经主循环线程安全
    投递一次回填（幂等；app.state.loop 于 lifespan 登记）
  - 前端产物 tab 激活即拉新，缺摘要时 8s 后补拉一次（回填落地即可见）

## [0.6.24] - 2026-10-02

- **产物中文标题 + 一行摘要（titlegen 回填）**：产物列表此前是英文文件名
  改写、无摘要——多了认不出。现在每个 turn 收尾后台批量回填：简体中文短
  标题（≤12字，概括内容）+ 一行摘要（≤40字），一次 LLM 调用出全批
  （doubao mini 级成本）；扫描重跑不覆盖已回填标题；titlegen 未启用/失败
  静默降级回文件名兜底。
- 前端产物卡：中文标题 + 两行摘要 + 来源徽标（任务生成 / 界面导出）。
- artifacts 表加 `summary` 列（additive 迁移）；测试 4 例含扫描保题对赌，
  突变窄集 55.6%。

## [0.6.23] - 2026-10-02

- **SSE 断点续传（重复输出 4-5 次的根治）**：手动重建的 EventSource 不带
  浏览器内建 Last-Event-ID 状态——每次断线重连（网页后台化/网络抖动/服务
  重启）服务端都精准回放活跃 turn 尾部，叠进已积累流水=重连几次重复几份。
  修复：connectSse 维护已见事件 id 游标，重连 URL 带 `last_event_id=`
  （服务端通道现成，事件 id 全局自增落库、跨重启稳定）；处理层双保险丢弃
  续传窗内重复帧；resync 不再清空已积累 items（续传只补未见事件，清了丢内容）。

## [0.6.22] - 2026-10-02

- **最新活跃置顶（排序修复）**：两个根因——
  - `db.update_session` 无字段调用 `if not fields: return` 提前返回，引擎排队
    路径的置顶触碰（`update_session(c, sid)`）一直是**死代码**：发消息/调度
    启动的任务不跳顶。修为「无字段+touch=纯触碰 updated_at」；
  - 长跑任务期间 updated_at 不动，会被后来完成的旧任务压下去——侧栏排序改
    「在跑任务恒置顶」（含跑着子任务的项目组拉起），其余按 updated_at。
  - 语义钉死测试：无字段+touch=False=完全 no-op（守卫反转可杀）。

## [0.6.21] - 2026-10-02

- **审批策略控件补缺**：后端 `approval_enforce`（enforce|warn）自 v0.6.5 即可
  写，但安全运维面编辑器没有该控件——审批卡提示「在下方明细切换」指向一个
  不存在的开关。补「审批策略」chip 行（强制=确认码拦截 / 仅告警=放行+逐条
  留痕，热生效），读写走既有 PUT /api/admin/security/ops。

## [0.6.20] - 2026-10-01

- **token 门体验**：「稍后再说」本浏览器会话记忆（sessionStorage）——同会话
  不再重复弹；右下角常驻 🔑 浮标可手动重开；弹窗内加「token 置空=完全免认证」
  的指引。无认证模式语义以回归测试钉死（`server.token` 空 → 整站含管理面
  放行，外层防护自负——仅本机/反代 basic auth 部署适用），CONFIG.md 同步。

## [0.6.19] - 2026-09-30

- **全屏 TUI（Claude Code 风格，textual）**：裸 `loadn` 自动进入——滚动流水
  （assistant 文本 / `⏺ Tool(...)` 调用行 / `⠿`·`✗` 结果摘录 / todos 勾选）+
  状态条（模型·会话·本轮 in/out/cache·累计 tokens）+ 单行输入 + Footer 快捷键；
  Ctrl-C 中断当前轮（StopHandle，工具步完成后停）、Ctrl-L 清屏、Ctrl-D 退出；
  斜杠指令集与 REPL 同源（/resume /fork /compact /todos /undo /clear）。
- 依赖红线：textual 走可选 extra `loadn[tui]`；缺席回落基础 REPL（带安装
  提示），`LOADN_NO_TUI=1` 强制 REPL。引擎零改动（复用 run_turn emit/stop）。
- 测试：渲染助手纯函数 3 组 + textual pilot 全链 2 例（fake provider 零 token：
  mount→提交→run_turn→emit 路由→累计；忙时拒新轮守卫对赌）。

## [0.6.18] - 2026-09-30

- **resync 重复返回修复**：v0.6.17 的前台恢复在「live 已有同 turn 流水」时
  保留了旧 items，而 SSE 重连会精准回放同一 turn 尾部——两路叠加流水翻倍
  （违反「回放是 items 单一来源」不变量）。修复：断线重连路径一律空 items
  重播种（回放重铺）；连接健康且 turn 未变才保留已积累流水。另加 5s 冷却
  去重（focus 与 visibilitychange 成对触发导致双拉/双连的抖动源）。

## [0.6.17] - 2026-09-29

- **PWA 前台恢复拉新（「一直运行中」假象修复）**：服务端 SSE/代理链实测健康
  （ping/回放/公网穿透全验证）；病灶在前端——iOS PWA 后台冻结定时器与 SSE
  重连 setTimeout，回前台后界面停在后台前最后一帧，须手动刷新。修复：
  `visibilitychange`/`focus` 唤醒 → `store.resync()`（立即拉会话列表+当前
  会话全量、live 按活跃 turn 重播种/清陈旧、SSE 断线即刻重建不等退避）。
- **刷新恢复上次会话修复**：`openSession` 中 `loadn_sid` 先 setItem 又被
  误删（迁移遗留的 removeItem 多删）——刷新/重开直达功能失效，恢复。

## [0.6.16] - 2026-09-29

- **资源页自定义服务（服务 CRUD 补全）**：原服务卡为前端写死的 13 张固定卡，
  现支持「＋ 新增服务」——`resources.custom_services: [{name, url, note}]`：
  - 新增/编辑端点/删除（删服务连 vault 密钥一并清）；密钥走 vault
    `svc:<name>` 键（AES-GCM，**白名单=仅已配置服务可写**，fail-closed）
  - 消费：任务环境注入 `LOADN_SVC_<NAME>_URL`（`-`→`_`）——密钥不注入，
    凭证不进沙箱的既定边界不变
  - 连通探测 `svc:<name>` 目标（GET 根路径，≥500 判不可达）；独立测试按钮
  - config.yaml 启动 fail-closed 校验（slug/http(s)/重名）；API 面钉子登记
    POST/DELETE `/api/admin/resources/custom`

## [0.6.15] - 2026-09-28

- **设置页三卡 CRUD 化**（增量增强，沿用 setting-card/行内编辑模式）：
  - **成本价目**：裸 JSON textarea → 结构化双表（api $/M 与 plan 积分/M），
    模型行增删改 +「从内置复制」（只调一两个模型的推荐路径）+「恢复内置」
    +「复制 JSON」备份；行级校验（空名/重名/负值）红底行+文案，校验不过禁发。
    后端 additive：`pricing.builtin` 内置表透出。
  - **引擎与模型**：每引擎「清除覆盖」（yaml 段整删 + CONFIG 重置回自动探测，
    `per[name]=null` 语义；区别于逐字段清空）；`override` 标记以 yaml 原始节
    为真源，无覆盖时按钮置灰。
  - **收敛度**：每角色「恢复默认」（registry 条目弹收敛三键回 PROFILE_DEFAULTS，
    条目本体保留——数据根 registry 遮蔽仓库层，删条目=删角色是红线）；
    `reset` 与 `profiles` 可同请求并存。
  - `profile.PROFILE_DEFAULTS` 单一真源导出；否定路径对赌用例 6 则
    （null 不绕白名单/reset 未知角色拒/角色保留回归锁）。

## [0.6.14] - 2026-09-28

- **安全中心可读性修正**：隔离记录/审计事件流/待审清单/蜜罐列表的会话列
  由原始 sid（slug 冻结在创建瞬间的「新任务xxxx」）改为解析当前会话标题
  （悬停见 sid，未命中回落原样）——titlegen 事后命名不再被 sid 遮蔽。
- **沙箱档位文案纠偏**：「重启生效」为过时语义（v0.6.5 设置面出现前仅能
  手改 yaml）。实际链路：设置面写入带 `setattr(CONFIG)` 即热，spawn 期
  惰性读——**下一任务起生效**，在跑任务沙箱已定型不受影响，手改 yaml
  才需重启。UI 五处 + 后端 docstring/log/缓存注释同步改正。

## [0.6.13] - 2026-09-28

- **webui 子包化**：40+ 顶层扁平模块收拢为两个域包——`security/`（sandbox/
  egress_proxy/policy/vault/audit/approve/canary/net_policy/egress_grants/
  skill_scan）与 `integrations/`（resources/notify/pricing/share/titlegen/
  skillhub/skill_zh/mcp_admin/browser_mcp/codemode_mcp/lsp_host）；核心
  运行面（api/engine/engines/db/config…）保持顶层。全仓 ~90 处引用脚本化
  重写（绝对/相对/容器形态、函数内缩进 import、monkeypatch 字符串）。
- **版本单一真源**：仓库版本 0.3.0↔发布 v0.6.x 长期漂移终结——版本随功能
  提交进 git；release build 的「盖章」改为**校验门**（tag≠仓库版本即拒发）。

## [0.6.12] - 2026-09-28

- **routes.py 按域拆包**（架构治理第一刀）：2147 行/108 端点单文件 →
  `api/routes/` 十二域子包（skills/tools/settings/projects/sessions/turns/
  admin/approvals/schedules/files/artifacts/stats + `_common` 横切件），
  `__init__` 聚合 router——app.py 零改动；路由表前后 OpenAPI 快照逐字节
  一致。**API 面契约钉子**：`tests/contract/test_api_surface.py` 钉死全量
  (path, methods)，端点增删显形（文件间挪动不再有天然护栏的补位）。
- **AdminPanel.tsx 拆分**：1105 行 → 47 行页壳 + `components/admin/`
  五文件（Skills/Tools/Settings/Egress/shared）。
- **OSS 标准化**：pyproject 补 `[project.urls]`；CHANGELOG 追记 0.6.6-0.6.11
  并修 placeholder 链接；CONTRIBUTING 补「新 API 端点动哪里」速查行；
  ARCHITECTURE.md 布局同步。突变映射 TARGET_TESTS 同步新包路径（纪律 1）。
- 已知：`test_opencode_adopt` 在干净 HEAD 亦间歇失败（worktree 复现实证），
  与本次重构无关——待办根治。

## [0.6.6] ~ [0.6.11] - 2026-09-27/28

- **[0.6.11] 会话级沙箱档位**：`params.sandbox` 第八键（属性面板 chips）——
  单任务放开隔离（off 直跑宿主，运维/宿主接管场景）或收紧（bwrap），
  全局档位不动；`docs/CONFIG.md` 宿主接管三件套配方
  （params.sandbox off / resource_bridges rw 精确桥 / params.egress off）。
- **[0.6.10] 品牌迁移收口**：WORKDADDY_* 118 处审计 → LOADN_* 主名制；
  localStorage 键活体迁移（读侧双取+迁移删旧）；兼容层（双名认证头/
  spawn env 双注/db 迁移）保留至 v0.8.0 删除。
- **[0.6.9] SPA 缓存投毒断根**：`/assets/` 缺文件一律 404+no-store（原
  SPA fallback 回 index.html 会被代理当 css/js 缓存 → 浏览器 MIME 拒载
  = 全站裸样式）；存在文件 immutable 一年（内容哈希名）。
- **[0.6.8] 管理中心布局治理**：设置页分组导航（基础/引擎与模型/通知与
  分享/外部资源）+ 安全运维面卡片化。
- **[0.6.7] 安全运维面编辑器**：七键（沙箱档位/codemode/LSP/审批 TTL/
  放行 TTL/代理端口/授权面）WebUI 控件——局部键 PUT + 全键校验拒。
- **[0.6.6] 配置面深度核查**：六处硬编码真缺口收敛进 CONFIG（egress
  临时放行 TTL/MCP 超时等）；刻意保持项逐条记录理由。

## [0.6.5] - 2026-09-25

- **安全机制显式配置化**：新增 10+ security 配置键（L0 命令名/网络命令/
  敏感路径/蜜罐开关/资源桥接），内置表 ∪ 配置追加语义，非法值拒启
  fail-closed；宪法红线（审计链/确认码门/信任门/SSRF）保持不可配。
- **宿主机资源桥接**：`resource_bridges`（ro|rw|dev）+ `shared_readonly`
  同路径 bind 进沙箱（v0.6.5 通用面）。
- WebUI 配置入口补全（引擎/运维/分享/价目五卡+凭证库可视化编辑）；
  放行策略对齐（hook 门与 proxy 门统一三态语义、跨项目只读共享）。

## [0.6.3] / [0.6.4] - 2026-09-24

- **egress 交互管控**：三态档位 off/warn/enforce + 拦截弹卡确认（默认
  ask，403 带 agent 可读指引）+ 会话级 `params.egress` 任务放开 + 全引擎
  sid 归属（direct 引擎 per-session 回环 TCP）；安全中心出口策略编辑器
  （热生效）+ 属性面板任务外联档位。
- 凭证库可视化编辑（merge 语义：密钥留空不改·空串清除，明文只进不出）。
- v0.6.1/0.6.2：出厂白名单补 github/arxiv；hook 审计侧车退跟踪。

## [0.6.0] - 2026-09-23

- **断线回放与任务隔离**：项目子任务独立任务目录（`tasks/<NN>-<slug>/`
  私有进度/宪法祖先链继承；沙箱项目根 ro+inputs rw bind）。
- 轮换 anchor（SCHEMA_REV 2：token 轮换暂存+下 turn 注入即清；尾部摘要
  双信封注入）；中断补记账（pid 死 turn 从输出日志抢救半程入档）。
- provider thinking 续传（anthropic signature 透传/openai reasoning 回放）；
  修 kill-all 从未 await 的全局熔断失效。

## [0.4.0] ~ [0.4.3] - 2026-09-23

- **开源就绪**：去个人基础设施默认值（sms/proxy/邮箱/adb/个人域名→
  通用默认）；引擎插件机制（entry point `loadn.webui.engines` 第三方
  零侵入挂载）；社区文件（issue/PR 模板+ARCHITECTURE+EXTENDING+
  CONTRIBUTING monorepo 版）；lint 债清偿（ruff 215→0）；nvm 硬编码→
  bin 派生（可移植）。
- 0.4.1 修沙箱 node 树符号链 bind；0.4.2 资源中心+密钥入 vault AES-GCM
  （一次性自动迁移）；0.4.3 管理面视觉整备。

## [0.3.0] - 2026-09-23（预发布：功能完备，对外仍 0.x 待稳）

> 版本线勘误：原标 1.0.0 过早——开源发布未做、API 未承诺稳定，
> 降回 0.x 语义（平台线 0.1.0→0.2.0→0.3.0 续）。

### 最终形态（P1-P5 收尾，known-gap 六项关闭）
- **P1** approval_enforce=enforce（skill 文档审批化后切终态——不可逆动作
  全走确认码门）
- **P2** 沙箱全引擎覆盖（claude：nvm 树+projects+净化配置；opencode：
  +config 目录）——三引擎真机 done
- **P3** unshare-net 物理断网：unix socket（var/run/egress.sock）挂载进
  沙箱+沙箱内 lo up+socat TCP 桥（引擎零改动）；**绕代理直连全断**
  （agent 实测 example.com→000）——硬指标 1 完整达成
- **P4** 审计月分表 audit_events_YYYYMM（tail/verify/export 跨表链序）
- **P5** LLM 凭证网关注入：虚拟域 llm-gw.internal——引擎只持 dummy token，
  真凭证由代理控制域注入转发上游；沙箱不再挂 ~/.claude/settings.json，
  **挂载面全扫真 token 零命中**——硬指标 2 完整达成
- 对抗用例 101 条（tests/security/）+契约 8+架构 2，全量 663 passed
- R7 发布系统：release/upgrade/rollback（/opt/loadn 自包含实例+原子指针
  +自动回滚）；实修两坑——venv 须在最终位置创建（shebang 嵌绝对路径）、
  release venv 必须用系统 python 创建（venv-from-venv 链式符号链在
  bwrap 沙箱内断链，exit 126）
- R9 开源前置：loadn init 安装向导+品牌残留清零+默认路径通用化

## [0.2.0] - 2026-09-22

### Added（loadn webui 安全栈——W0-W6 全量，详见 docs/ATTACK_SURFACE.md）
- **W0** Web 加固：token 强制/Host 白名单/SSE ticket/管理面 admin 头/CSRF
  免疫/预览 CSP（对抗用例 T1a/T1b）
- **W1** 确定性权限平面：policy.py（L0 红线/L1 bashlex AST 出口域/glob
  兜底 warn/fail-closed）三消费点（PreToolUse hooks 双引擎物化=执行点 A、
  `loadn-web r` 网关=执行点 B、policy-check --hook）；approvals 确认码门
  （summary 平台渲染防伪造+params_hash+TTL fail-closed+ApprovalBanner）；
  三态工具矩阵（allow/ask/deny）
- **W2** 执行沙箱：bwrap 文件系统隔离（同路径 bind/档案单会话/敏感路径
  物理不挂/clearenv 白名单）——生产 loadn 引擎默认运行
- **W3** 凭证治理：vault AES-256-GCM（LDV1）+spawn env 白名单
- **W4** 供应链：八类静态扫描（红线拒装）+tar data filter 强制+能力声明
  默认禁+MCP 哈希锁（rug pull 检测）
- **W5** 数据流：出口白名单代理（enforce，生产 LLM 流量已收编）+md 导出
  白名单消毒+外链占位+canary 蜜罐（命中熔断）+数据流向面板（流量 tab）
- **W6** 审计与回滚：哈希链账本+链头日锚点（整库重算可暴露）+verify/
  export+文件快照回滚（rollback-pre 双向）+kill switch（会话级+全局）+
  谎报抽查
- 对抗用例 tests/security/ 10 文件 100+ 条（A1-E4 全编号）；全量 662 passed
- docs/PROTOCOL.md v1（引擎↔webui 唯一接口）+tests/contract/ 双面对赌；
  架构铁律测试（进程边界 CI 红牌）

## [0.1.0] - 2026-09-22

### Changed
- **品牌重绑：hahaness → loadn**（loadn-ai monorepo 首版）。包名/CLI/import 根
  `loadn`；env `HAHANESS_*` → `LOADN_*`（HOME/STEER_FILE/PROVIDER/STEALTH 四件
  保留旧名 fallback 一版，其余直改）；数据根 `~/.agent` → `~/.loadn`
  （首启自动搬迁，搬不动回退旧根）；workspace 配置目录 `.agent/settings.json`
  → `.loadn/settings.json`（hooks/permissions/agents/skills 读旧路径兜底一版）。
- 版本线重起 v0.1.0（此前历史见 0.7.1 及更早条目；功能面 = 0.7.1 全量）。

### 迁移注意
- 生产共存期（R2.5 切换前）`~/.agent` 与 `~/.loadn` 双根并存：旧引擎用前者，
  本包用后者；切换时终同步。

---

## 历史版本线（引擎包 0.1→0.7.1，2026-09-22 并入平台线；仅存档）

## [0.7.1] - 2026-09-22

### Added
- **--grind 死磕模式**：纯文本收工前过完工自检关卡（产物核对 + 预算告知），
  未过自动续战；`--budget-minutes` 告知剩余时间。参数与关卡常量：
  GRIND_MAX_NUDGES=8（完工自检最多续战次数——TB 实测 3 次太早放行，
  coq 15 分钟假交付）、GRIND_MIN_TURNS=6（前 N 轮纯文本直接放行，
  聊天/简单问答不受关卡影响）；build_agent / LoopSettings 透传 grind
  与 budget_minutes。
- **反思检查点**：REFLECT_EVERY_TURNS=25，每 N 轮注入进展/死角总结。

### 记录
- 本条目为基线定锚补记（0.7.x 代码先落盘后补 CHANGELOG）。

## [0.6.0] - 2026-09-17

### Added
- **CC-Fingerprint 伪装层**（GLM Coding Plan 通道把请求出口对齐 Claude Code
  客户端形态）：`LOADN_STEALTH=cc`（或 config.json `extra.stealth`）开启，
  仅对 GLM 主机自动生效（`cc-all` 全通道，测试用）。五层：
  ① headers 全家——`claude-cli/{VER} (external, cli)` UA + x-stainless 家族
  （lang=js/os/arch/runtime/runtime-version/retry-count 随重试递增）+ beta 位
  + 只发 Bearer 不发 x-api-key；② 请求体——metadata.user_id 实例级稳定
  （stealth_identity.json 落盘复用）+ 会话后缀 sha8 稳定派生、stream 恒真
  （辅助请求强制流式）、max_tokens CC 档位值、去 temperature；③ system 前置
  CC 官方身份句 + 剥 loadn 自报身份句、全量清扫身份字样（provider 层统一
  出口，摘要/planner 辅助请求同过伪装层）；④ 工具面整形——隐藏
  InteractiveShell、注册 CC 名单 stub（AskUserQuestion/EnterPlanMode/
  ExitPlanMode 无害回执；BashOutput/KillShell 映射真实后台任务治理）；
  ⑤ 校准流程与版本跟追见 docs/compat.md（线格式兼容层）。
  **CC_PROFILE 当前为占位值，上线前须按 docs/compat.md 真机抓包校准。**

## [0.5.0] - 2026-09-17

七大 Harness（pi/dsh/codex-rs/hermes/openclaw/opencode/openhands）深读清单
的 P0 六项集成：成本、截断、压缩、防循环、错误恢复、编辑匹配。

### Added
- **prompt caching 三断点**（pi 布局）：tools 末项 / system 块数组 /
  末消息末块打 `cache_control:ephemeral`（只加在 to_dict 顶层 dict——嵌套
  是共享引用，不污染 session/transcript）；摘要/planner/grace 走
  `use_cache=False` no-cache 通道；`extra.disable_prompt_cache` 总闸 +
  网关 400 点名 system/cache_control 时自动降级重发双保险。修两个现存
  bug：**usage 累计口径导致实际上下文 20-40% 即过度压缩**（改 last-call
  口径）与 **resume 后 compact 摘要丢失**（replay 回注摘要头）
- **截断即行动**（pi+codex）：clip_middle 加 Warning 头（原尺寸可见）；
  Read 截断 footer 给续读 offset、超长单行给 `sed -n 'Xp'` 命令；Bash
  超限全文落 session scratch 目录（不落 cwd——保 system 缓存断点）
- **压缩四件套**（dsh/codex/pi）：渲染层 prune（旧 tool_result 骨架化，
  不 mutate Message）；交接文档五段模板 + 文件账本（readFiles/
  modifiedFiles 自动提取）+ 有旧摘要时 UPDATE 增量模式；token 预算切点
  （COMPACT_KEEP_TOKENS=20k，至少 2 轮）；摘要 clip 随窗口缩放 + 失败
  重试一次再降级
- **grace call**（hermes）：轮次耗尽给一次无工具收尾调用写结论（usage
  并入、num_turns 不增、自包异常防 subtype 改写、stop 时跳过）
- **两段式防循环**（dsh）：同指纹同结果第 2 次轻提醒、第 3 次才硬打断
- **残缺 toolCall 拒绝**（pi）：max_tokens 截断产出的半截 JSON 参数不
  执行，回填 is_error 让模型重发（非截断坏 JSON 仍走 `_raw` 自救老路）
- **FailoverReason 溢出自救**（hermes）：`classify_error` 错误→恢复动作
  查表；context_overflow → 强制压缩后重发（每 turn 至多一次、不计流重试
  额度）；无 compactor/no_compact 如实报错
- **Edit 归一化 fuzzy**（pi）：精确 0 命中后 NFKC+智能引号+行尾空白归一
  的行序列匹配（未动行保留原始字节、CRLF 跟随、空窗守卫、多命中拒绝、
  .ipynb 排除）
- **Claude 资源共享**（双引擎对等）：用户宪法回退链 `~/.agent/AGENT.md` →
  `~/.claude/CLAUDE.md`；skill 发现根加 `~/.claude/skills`（用户全局 skill，
  项目级同名覆盖全局）；agent 发现根加 `~/.claude/agents`；长期记忆块读
  Claude Code 的 per-project 自动记忆 `~/.claude/projects/<slug>/memory/
  MEMORY.md`（slug = cwd 路径 `/`→`-`，与 claude 目录名规则一致——记忆跨
  引擎共享演化）+ 全局 `~/.agent/MEMORY.md` 兜底

## [0.4.0] - 2026-09-17

Terminal-Bench 超时死法画像驱动的四项引擎加固（31/32 临终任务死在 Bash
等待里：单条长命令同步等死 / 交互轮次爆炸 / 物理编译墙）。

### Added
- **Bash 前台 60s 自动转后台**（死法①根治）：前台命令跑满
  `BASH_AUTO_BG_S`（60s）仍未结束 → `ProcessSupervisor.adopt` 收养进程
  （已捕获输出作为 prelude 落盘、reader 续读、shutdown 收割梯子同构），
  立即返回 task_id/pid/pgid/输出文件 + tail 轮询示例；显式
  `timeout_s ≤ 60` 保持快速失败语义；无 supervisor（子代理）降级原行为；
  阈值线上恰好退出走 `_drain_and_finish` 排空收尾
- **InteractiveShell 工具**（死法②）：纯 pty 会话（零依赖，tmux 不保证
  在容器里）——一次调用携带 steps 脚本化多轮 send/expect，transcript 一次
  带回（play-zork 类任务 LLM 轮次砍 5-10x）。master O_NONBLOCK +
  TIOCSWINSZ + TERM=xterm；父进程关 slave 保 EIO；轮询读（取消安全，
  不用 add_reader）；expect 超时非错误（会话保留）；EOF 三路判定；
  会话上限 4、steps ≤40、单调用预算 900s（先于 loop 层超时返回）
- **编译并行死规矩**（死法③）：CORE_PROMPT 加"make/编译/大安装必带
  `-j$(nproc)`"；auto-bg 语义与"转后台后先干别的"同步进提示
- **thinking 预算旋钮**（P2）：`LOADN_THINKING_BUDGET` env 或
  config.json `extra.thinking_budget` → Anthropic 形请求体
  `thinking.budget_tokens`（clamp ≥1024 且 < max_tokens-1024，默认关）

### Changed
- `ProcessSupervisor` 新增 `adopt`（收养在跑进程）/ `track`（只登记不启
  reader，`_SyncProcAdapter` 包同步 Popen 防 shutdown 阻塞事件循环）/
  `mark_exited`（track 无 reader 的落态出口）
- Bash 输出格式化抽 `_format_output`（前台/排空收尾共用）

## [0.3.0] - 2026-09-17

吸收 Claude Code CLI 的能力补齐：流式契约、工具面、上下文工程三线升级。

### Added
- **stream_event 逐 delta**：`--verbose` 下 stream-json 逐事件外发
  `{"type":"stream_event","event":{Anthropic SSE 形事件}}`（对位 claude CLI
  同位语义；宿主可用于打字机渲染）。`StreamEventSynthesizer` provider 无关
  合成（message_start/content_block_*/message_delta/message_stop，块 index
  连续、delta 拼接与整块 assistant 守恒）；ChunkAssembler 改按块到达序输出
  （修真实流交错轮的块序失真）
- **MultiEdit**：单文件多处原子编辑（按序应用——后一编辑匹配前一编辑作用后
  的文本；任一步失败零写入并报 1-based 序号；守卫复用 Edit 内核并新增写前
  mtime 复查）
- **Bash cwd/env 每调用参数**：cwd 相对解析限工作区子树内（符号链解开后
  判）、env 三层合并（os.environ < env_extra < 调用级）；前台/后台两路径均生效
- **NotebookEdit**：.ipynb cell 级编辑（replace/insert/delete，cell_id 定位，
  insert=插到目标 cell 前或缺省尾部追加）
- **Skill 工具**：按需加载 SKILL.md 正文（剥 frontmatter、$ARGUMENTS 替换、
  16k clip）；发现逻辑抽 `core/skills.py` 单一真相（索引与工具共用、同名
  .claude > .agent > home 先到先得）；发现非空才注册（AUTO_REGISTER=False）
- **自定义 subagent**：`.claude/agents/*.md`（frontmatter name/description/
  tools/model + 正文为 system_add）；项目级覆盖 home 与同名内建；TaskTool
  enum 动态化；frontmatter 的 model 经 model_provider_factory 生效
- **宪法祖先链 + @import**：CLAUDE.md/AGENTS.md 从边界根（git 根；repo 外
  home 下到 home；再外只读 cwd）到 cwd 远→近收集，每层 CLAUDE.md 优先；
  `@path` 行级 import（相对所在文件、深度 3、seen 防环、缺失留注释）；
  用户级 `$LOADN_HOME/AGENT.md` 置顶；总量 120k 截最远端
- **small_model 接线**：provider `chat(model=...)` per-call 覆盖（过
  api_model_name 剥变体后缀），Compactor 摘要优先用小模型
- loop 外发 todos 事件（TodoWrite 成功后）与 plan 事件透传

### Fixed
- **StreamInterrupted 假 success**：断流原穿透 run_turn（finally 落
  subtype=success 的 result 事件 + traceback 崩溃 + `_kill_my_children` 被跳
  过、子进程泄漏）→ 现在 loop 层退避重试（STREAM_RETRY_MAX=2；半成品
  assistant 从未入 messages，整轮重放语义安全），耗尽转 error_during_execution
- **retriable error chunk 从未重试**：provider 声称"交给 loop 决策"而 loop
  无决策分支 → 现与 StreamInterrupted 同一重试循环
- **意外异常落假 success**：run_turn 加 catch-all → error_during_execution
  落盘收尾（`_kill_my_children` 恢复可达）
- StreamJsonEmitter 静默丢弃 loop 的 plan 事件（现透传）

## [0.2.1] - 2026-09-16

### Fixed
- plan 事件 emit 未 await（coroutine 泄漏）；planner 判定可观测：拆与不拆
  都落 transcript（system/plan 事件）+ 对外事件

## [0.2.0] - 2026-09-16

### Added
- **并行拆分调度（TaskPlanner）**：任务前置评估——可拆（2-3 个独立子任务）
  → SubagentManager.gather 并行扇出，子结果注入主循环收敛（主 agent 保留
  整合/验证/补做）；`--no-plan` 直跑
- **长命令后台纪律**：Bash run_in_background 经 ProcessSupervisor 托管
  （输出 tee、双信号判死、CLI 退出扫 /proc 兜底清杀）

## [0.1.1] - 2026-09-16

### Fixed
- **max_tokens 截断空转**（Terminal-Bench aimo 归因）：16k 输出上限被长
  thinking 吃满、text 零产出空转——MODEL_MAX_OUTPUT_TOKENS 提到 32768，loop
  识别「stop_reason=max_tokens 且零文本零工具」注入一次收敛续轮
- 工具错误文案与 LoopGuard 细节修复（批 1 深度归因产物）

## [0.1.0] - 2026-09-16

首个公开版本。

### Added
- **核心循环**：AgentCore/LoopController（工具批执行、LoopGuard 同指纹打断、
  max-turns 收敛闸、错误分类——工具错误回填自救/provider 错误 turn error/
  stop 优雅收尾）
- **Provider 层**：Anthropic 原生 SSE（含 `glm-5.3[1m]` 变体剥壳）、OpenAI
  兼容三向转换（tool_calls id 对齐、reasoning_content↔thinking）、429/529/5xx
  指数退避重试（流中断不重试）、usage 双波记账
- **工具层**：Bash（进程组/30k 截断保首尾/后台任务表）、Read（cat -n/图片
  base64/25MB 拒读）、Write/Edit（唯一匹配/mtime 读后写守卫/fuzzy 提示）、
  Grep/Glob（命中上限）、WebFetch/WebSearch、TodoWrite 全量覆盖
- **进程治理**：登记式 ProcessSupervisor（双信号判死：stdout 静默+产物 mtime；
  SIGTERM→SIGKILL 收割；绝不扫全局进程表）
- **上下文工程**：ContextAssembler 六段注入（核心提示/工具要点/环境块/宪法
  CLAUDE.md+AGENTS.md/skills 索引/长期记忆）、Compactor（92% 窗口触发、K=20
  轮保留、tool_use/result 配对完整、摘要模型降级硬摘要）
- **权限与钩子**：四模式 PermissionEngine（deny 最严优先，bypass 也拦）；
  HookRunner 5 事件（exit 2 = block，stdout 可改写输入/输出）
- **子代理**：Task 工具（general/explore/plan 用途型，独立 transcript，信号量
  并发 4，默认禁递归，final text 30k 截断）
- **MCP**：stdio JSON-RPC 客户端（`mcp__<server>__<tool>` 注册，失败降级警告）
- **持久化**：transcript append-only JSONL（compact 点截断重放、半行容忍）、
  session.db SQLite 索引
- **CLI**：与 Claude Code headless 契约同构（`-p --verbose --output-format
  stream-json`、PROMPT=argv[-1]、--session-id/--resume/--fork、`Session ID
  already in use` 同文案、30s heartbeat）；REPL（/resume /fork /compact /todos）
- **测试**：150+ 用例零 token 全分支（fake provider 控制文件协议 + 内联脚本
  provider + CLI 子进程 e2e）

[0.1.0]: https://github.com/loadn-ai/loadn/releases/tag/v0.1.0
