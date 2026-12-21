# FAQ（常见问题）

> 读者：新用户 / 高级用户 ｜ 前置：无。按「安装失败 / 权限 / 性能 / 兼容 / 概念 / 扩展」六类组织；更系统的排障见[故障排查](troubleshooting.md)。

## 安装失败

**`pip install helmopc` 装不上 / 找不到发行版？**
Python 需 ≥ 3.11（v0.7.85 起 3.10 退役：3.10 用户装到的 Pillow / soupsieve 有已知漏洞且升不上去）。`python3 --version` 确认后换 3.11+（已验证 3.11 / 3.12 / 3.13 / 3.14）。

**`python3 -m venv` 报 `ensurepip is not available`？**
Debian / Ubuntu 系统 Python 不带 ensurepip：`sudo apt install python3-venv`（Ubuntu 24.04 为 `python3.12-venv`）。

**`helmopc-web init` 之后服务起不来？**
先跑 `helmopc-web doctor`。常见三项：`endpoint: FAIL`（没填 `engines.helmopc` 段——用 `init --force --base-url … --api-key …` 或手填）、端口 8792 被占（改 `server.port`）、同一数据根已有实例（serve.lock）。

**桌面版装了打不开？**
macOS 27.2.1 + vfkit 0.6.4 上虚拟机 guest 内核不执行（已知阻塞）；其它版本若起不来请带 `~/.helmopc-data/var/logs/` 的日志提 Issue。

## 权限

**远程访问一直 403？**
`server.host` 默认只听 `127.0.0.1`；改成 `0.0.0.0` 后**必须**带 token（`cat ~/.helmopc-data/var/server_token`，请求头 `Authorization: Bearer <token>`）。公网请放反向代理 + TLS 之后。

**普通用户看不到别人的任务，是 bug 吗？**
不是。多用户体系按属主隔离：会话 / 项目 / 产物 / 定时 / Webhook / 记忆 / 待确认都只见自己的，越权一律 404。admin 全见；`server-token` 是超级用户通道（CLI / 存量语义）。

**agent 执行 `curl` / 访问外网被拦？**
出口白名单（`security.egress_mode: enforce`）在工作：界面弹审批卡（批准即放行），命令行 `curl` 被钩子拦下并指路 `r fetch`。把模型端点与常用域加进 `egress_allow`，或改 `warn`。

**发邮件 / 短信 / 支付为什么多一步「确认码」？**
不可逆动作走审批：管理面「审批」卡 + 一次性确认码（10 分钟有效），防止 agent 自行外发。

## 性能

**大任务（几千条消息）打开会卡吗？**
会话详情首屏只铺最新 100 条，更早的按「加载更多」分页回源；列表接口 10s 轮询且已批量化。仍卡请带会话规模（消息数 / 产物数）提 Issue。

**回合跑很久没输出，是不是挂了？**
有 stall 超时保护（`stall_timeout_s`）会自动判停；模型端点慢时常见。看 `<数据根>/var/logs/` 与 `doctor` 的端点连通；任务头「停止」可随时停。

**测试 / 开发会花钱吗？**
不会。全部测试跑在 `HELMOPC_PROVIDER=fake` 上，零 API 调用；`dev` extras 装完即可本地跑全量。

## 兼容

**支持哪些模型和供应商？**
模型层与供应商无关：任意 Anthropic 形态 SSE 端点（Z.AI GLM、Anthropic…）与任意 OpenAI 兼容端点（DeepSeek、vLLM、LiteLLM…）。`HELMOPC_PROVIDER` 选形态；Claude Code 网关的 `~/.claude/settings.json` 原样复用（含档位别名 sonnet / opus / haiku）。

**能替换现有 supervisor 里的 `claude -p` 吗？**
能。argv 契约与事件流刻意同构，活跃会话锁复刻 `Session ID already in use`（stderr、exit 1），supervisor 按字面匹配即可。

**从 loadn 升级要注意什么？**
见[迁移指南](migration.md)：v0.8.0 分发名改 `helmopc`（`loadn*` 命令与 `LOADN_*` 变量保留别名到 v1.0），v0.9.0 深度改名（引擎 id、数据根、DB 文件名，老安装首启自动补软链、数据不搬家），v0.7.85 Python 3.10 退役。

**Windows 能用吗？**
桌面版 `.msi`（预览）或 WSL2 里按 Linux 装；原生 Python 下引擎 CLI 可跑但未经系统验证，`bwrap` 沙箱不可用（`security.sandbox: off`）。

## 概念

**引擎、平台、桌面版是什么关系？**
一个 monorepo 三种形态：`helmopc` 引擎（CLI，跑 agent 回合）、`helmopc-web` 平台（Web UI / 多任务 / 定时 / 产物 / 数字员工）、`desktop/` 桌面发行版（Tauri，执行域跑在 macOS / Windows 内的 Linux 虚拟机里，预览版）。术语见[术语表](glossary.md)。

**会话存在哪里？**
引擎：`$HELMOPC_HOME/sessions/<session-id>/`（默认 `~/.helmopc`；老安装 `~/.loadn`），append-only JSONL 转写 + SQLite 索引。平台：`~/.helmopc-data/var/helmopc.db`（消息 / 回合 / 产物索引）+ `workspace/<session-id>/`。

**回合（turn）、任务、规划轮是什么？**
「任务」= 一个会话；你每发一条消息就是一个「回合」；复杂任务默认先进「规划轮」（只读出计划 + 问题项，你在卡上批准 / 修订 / 放弃后才执行）。末尾固定有一问「还有没有其他需要交代的事」供你补充说明。

**退出码什么含义？**
引擎 CLI：成功 `0`；任何 `error_*` 结果 `1`；未配置端点的无头运行 `2`。平台 CLI 各子命令见[命令行参考](reference/cli.md)。

**任务列表按什么排序？**
按「最近动作」倒序：回合运行中每 20 秒按活动刷新，所以正在跑的任务在最上面；周期性唤醒的任务可右键「定时唤醒不置顶」。

**各任务问我的问题怎么统一处理？**
首页「待确认」widget / `#/confirmations` 账本：回复末尾带【等待用户裁决】的条目、以及没写标记但以提问收尾的条目都会自动入账；可逐项「回复并发送」或攒草稿「统一发送」（同任务合并一条），答复作为你的消息送回该任务；你在任务里直接回话同样会标「已回复」。

## 扩展

**怎么加工具、provider 或技能？**
见 [EXTENDING.md](EXTENDING.md) 与 [CONTRIBUTING.md](../CONTRIBUTING.md)；多数扩展就是单个文件。装技能 = 把含 `SKILL.md` 的目录放进 `<数据根>/skills/<name>/`，在任务属性面板补挂。

**有 API 吗？**
有。`/docs` 有交互式 OpenAPI 文档（带 token）；端点表见 [HTTP API 参考](reference/api.md)，事件流走 SSE。
