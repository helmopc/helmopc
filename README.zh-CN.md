# HelmOPC

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo.svg" alt="HelmOPC" width="330">
</picture>

[![CI](https://img.shields.io/github/actions/workflow/status/helmopc/helmopc/ci.yml?branch=main&label=CI)](https://github.com/helmopc/helmopc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/helmopc/helmopc)](https://github.com/helmopc/helmopc/releases)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-2396%20%C2%B7%200%20API%20calls-green)](tests/TEST-PLAN.md)

**简体中文** | [English](README.md)

> **一个人，一支团队。**

> **更名说明。** HelmOPC 曾用名 **loadn**（仓库 `loadn-ai/loadn`、域名 `loadn.net` 均已重定向）。自 v0.8.0 起命令为 `helmopc` / `helmopc-web`；自 v0.9.0 起包名 `helmopc` / `helmopc_webui`（导入名）、引擎 id `helmopc`、环境变量 `HELMOPC_*`，新装数据根为 `~/.helmopc` / `~/.helmopc-data`（老安装不搬家，自动补一条指回旧目录的软链）。旧名（`loadn`、`loadn-web`、`import loadn`、`LOADN_*`）保留为 alias 至 v1.0。
> `helmopc` 引擎 / `helmopc-web` 平台 / HelmOPC 桌面版。

**一人公司的 AI 团队平台。** HelmOPC 让一个人拥有过去需要一个团队才能做的事：
一支自托管的数字员工团队——工程师、分析师、设计师、运营——先出计划再动手，
用真实工具执行，自我评审后汇报，而舵柄始终在你手里。底层是纯 Python 实现的
agent 引擎，CLI 原生使用 Claude Code 的 `stream-json` 方言（任何为 `claude -p`
构建的 harness 无需改动即可驱动），再加上多会话工作台、资源 Hub、定时与唤醒、
成本核算和七层执行安全栈。一次 `pip install`，任选 Anthropic 形态或 OpenAI 兼容
端点，不依赖任何外部服务。

![helmopc-web 工作台演示：会话流（思考卡/工具调用/子代理派发）→ 产物面板 → 工作区文件树](docs/assets/demo-workbench.gif)

## 为什么选 HelmOPC

**Helm**——你掌舵：每个任务先出计划再执行，不可逆动作必须经你批准，每一步可审计。
**OPC**——为一人公司而建：不是按席位和角色设计的企业平台，而是一个人带一支数字团队，
成本核算让一个人的预算还是一个人的。

| | |
|---|---|
| 🔌 **无缝替换引擎** | argv 契约与事件流和 Claude Code 无头模式同构。任何 supervisor 里把 `claude -p` 换成 `helmopc -p`——会话、resume、锁、心跳、`usage`/`modelUsage` 计量全部对得上。 |
| 🏠 **自托管平台** | `helmopc-web` 提供会话、项目、调度、定时唤醒、成本看板与审计——模型是你的、机器是你的、数据也是你的。 |
| 📋 **先规划后执行** | 规划模式：新会话默认「自动」——复杂任务先产出结构化计划卡，规划轮只读由平台强制（写文件、跑脚本、派子代理都被拦住），批准后才动手；不满意点「打回修改」——计划 v2、v3… 循环修订。 |
| 🔐 **七层安全** | 保险库（AES-GCM）→ bash-AST 策略 → 出口白名单代理 → 文件系统沙箱 → 不可逆动作审批码 → 蜜罐+哈希链审计 → 供应链信任门。全确定性、fail-closed，执行路径上没有 LLM。 |
| 🧩 **模型层任意形态** | Anthropic 形态 SSE（GLM、Anthropic）或 OpenAI 兼容（DeepSeek、vLLM、LiteLLM…），一个适配层搞定。引擎运行时单依赖：`httpx`。 |
| 🧪 **按基础设施标准测试** | 2396 个测试、零 API 调用、85% 行覆盖率（CI 门禁 83%）；47 个核心文件注入 4055 个变异、78% 杀伤率，CI 周度突变门禁。 |

### 一个仓库，三种产品形态

| 路径 | 内容 | 启动方式 |
|---|---|---|
| `helmopc/` | agent 引擎（本文档的主体） | `pip install helmopc` |
| `helmopc_webui/` | Web 平台：会话 / 组织架构 / 资源 Hub / 安全 / 调度 / 成本核算 | `pip install -e ".[webui]"` → `helmopc-web init` → `helmopc-web serve` |
| `desktop/` | 桌面发行版：Tauri 壳 + Debian rootfs，整个执行域运行在 macOS / Windows 内的 Linux 虚拟机中 | `desktop/image/` 构建流水线 |
| `ui/` | 管理中心 React 前端（安全 / 资源 / 组织面板） | `cd ui && npm run build` |

**状态。** v0.9.x（beta），持续维护中；最新发版 v0.9.6（已在 PyPI；需 Python ≥ 3.11）。本
README 跟随 `main`——[Unreleased](CHANGELOG.md#unreleased) 下的条目尚未
进入 PyPI wheel。CLI argv 契约、`stream-json` 方言与配置键遵循语义化版本；
破坏性变更随每次 minor 发布在 [CHANGELOG.md](CHANGELOG.md) 中预告。

## 规划模式——只读规划，人来裁决

> v0.7.84 起：新会话默认「自动」档、规划轮只读由*平台强制*、计划卡可
> 「打回修改」。v0.7.83 及之前规划模式为可选开启，只读靠提示词自律。

![规划模式：agent 完成只读探索后给出结构化计划卡——目标/步骤/涉及文件/风险/待确认问题——等待批准或放弃](docs/assets/plan-mode.png)

复杂或高风险的任务值得在动手前先对齐。默认「自动」档（v0.7.88 起会话头的
规划按钮已去掉——默认自动规划；档位仍可经 API / 配置 `plan.default_mode` 设置），
任务够复杂即以*规划轮*运行：
agent **只读**探索工作区（不写、不改、不删——由平台强制，不靠自觉），
最终产出结构化计划卡——目标、编号步骤、涉及文件/资源、风险与对策、以及
抛回给你的待确认问题。

- **✓ 批准并开始执行** —— 计划步骤转为会话 todo 清单，随即投出执行轮
  （携带任务原文+计划全文）。todo 在场使执行轮天然不会再被拦进规划轮
  （防环）。
- **打回修改** —— 在计划卡上写下哪里要改，agent 带着这一版计划重新规划
  （计划 v2、v3…）；直接发消息修订同样有效。无头环境里 Claude Code
  plan mode 的「交互确认」在这里变成异步卡片——会话安静等你就是了。
- **放弃** —— 丢弃计划；反正什么都没动过。
- 模型未按结构输出时，回退卡展示规划原文，两个裁决选项照常可用。

## 核心特性

- **规划轮 + 人来裁决**：复杂任务先只读出计划卡（目标 / 步骤 / 风险 / 问题项），你批准 / 修订 / 放弃后才执行。
- **真实工具执行与自我评审**：读写文件、跑命令、派子代理（数字员工按名派单），完工前过自检再汇报。
- **供应商无关的模型层**：Anthropic 形态或任意 OpenAI 兼容端点；Claude Code 的档位别名（sonnet / opus / haiku）原样复用。
- **Claude Code `stream-json` 兼容**：CLI 原生说同一套方言，为 `claude -p` 构建的 harness 无需改动即可驱动。
- **多任务工作台与首页看板**：会话流 / 产物 / 工作区文件树；可自定义首页 widget（待确认、最近任务、定时、成本…）。
- **待确认账本**：各任务需要你拍板的问题自动汇到首页，逐项或统一答复送回任务，无论在哪答复都全局标记。
- **调度、唤醒与自动续跑**：单次 / 间隔 / cron 定时投递；等待裁决门自动暂停唤醒；回合结束后由轻量模型判断是否自行继续。
- **七层执行安全栈**：权限策略、出口白名单、沙箱、保险库、审批确认码、审计哈希链、全局熔断。
- **成本纪律与质量门**：按轮 / 按任务核算 token 与费用；2500+ 测试零 API 调用，突变杀伤率门禁。

完整巡览（Agent 运行时 / 工具与扩展 / 上下文工程 / 调度验收 / 执行安全 / 质量）见 [docs/features.md](docs/features.md)。

## 架构

```mermaid
flowchart TB
    subgraph HOSTS["CLI · library · daemon"]
        HEAD["headless -p<br/>(stream-json NDJSON)"]
        REPL["REPL"]
        DAEMON["daemon (UDS attach)"]
        LIB["python library<br/>build_agent()"]
    end
    subgraph CORE["AgentCore"]
        ASM["ContextAssembler"] --> LOOP["agent loop"]
        LOOP --> PERM["PermissionEngine"]
        LOOP --> HOOKS["Hooks"]
        LOOP --> GUARD["LoopGuard"]
        LOOP --> COMP["Compactor (92% window)"]
        LOOP --> SUB["SubagentManager"]
        LOOP --> EVT["stream-event synth<br/>(--verbose deltas)"]
    end
    subgraph TOOLS["Tools — built-in set + MCP dynamic"]
        BASH["Bash / Read / Write<br/>Edit / MultiEdit / Grep / Glob"]
        SHELL["InteractiveShell (pty) · Task · Skill<br/>WebFetch · WebSearch · TodoWrite"]
        MCP["mcp__server__tool"]
    end
    subgraph PROV["Providers"]
        ANT["Anthropic-form SSE"]
        OAI["OpenAI-compatible"]
    end
    PERSIST[("transcript JSONL (append-only)<br/>+ SQLite index")]

    HOSTS --> CORE
    CORE <-- "tool calls" --> TOOLS
    CORE <-- "chat chunks" --> PROV
    CORE --> PERSIST
```

完整分层、数据布局与测试体系见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 快速开始

**1 · 安装**（Python ≥ 3.11，v0.7.85 起 3.10 退役；Debian 12+/Ubuntu 23.04+ 的系统
Python 请
装进 venv）：

```bash
python3 -m venv ~/.venvs/helmopc
source ~/.venvs/helmopc/bin/activate
pip install helmopc          # 或：pip install git+https://github.com/helmopc/helmopc
```

> Debian/Ubuntu 的系统 Python 不带 `ensurepip`：`python3 -m venv` 会报
> `ensurepip is not available`，先 `sudo apt install python3-venv`（Ubuntu 24.04 的包名是
> `python3.12-venv`）。全新安装已在 Python 3.11 / 3.12 / 3.13 / 3.14 上逐一验证。

**2 · 配置端点** —— 无需配置文件；端点按以下顺序解析：

1. `$HELMOPC_HOME/config.json` —— 用户覆盖（`HELMOPC_HOME` 默认 `~/.helmopc`；改名前的老安装仍是 `~/.loadn`，自动补 `~/.helmopc` 软链）
2. 环境变量：`ANTHROPIC_BASE_URL`、`ANTHROPIC_AUTH_TOKEN`、`HELMOPC_MODEL`、
   `HELMOPC_PROVIDER`（`anthropic` | `openai` | `fake`）
3. `~/.claude/settings.json` 的 `env` 块（若存在）——已有 Claude CLI 网关
   配置原样复用

交互式终端上未配置端点的首次运行会进入引导向导（预设端点菜单、掩码输
key），写入 `$HELMOPC_HOME/config.json`。无头（`-p`）与非 tty stdin 永不进
向导——快速失败（exit 2）并给出提示。

**3 · 首次运行：**

```bash
# 单发，人类可读输出
helmopc -p --dangerously-skip-permissions "读 ./note.txt 并总结"

# 无头事件流（Claude Code stream-json 方言）
helmopc -p --verbose --output-format stream-json \
  --session-id 11111111-2222-3333-4444-555555555555 "修复失败的测试"

# 续会话 / 仅结构化结果 / 交互式 REPL
helmopc -p --resume 11111111-2222-3333-4444-555555555555 "继续"
helmopc -p --output-format json "列出 todos"
helmopc                       # REPL：/help /resume /fork /compact /todos
```

**想要完整平台？**

```bash
pip install "helmopc[webui]"
helmopc-web init            # 数据根 + config.yaml 模板 + 访问 token
helmopc-web seed            # 可选：示例数据（2 个分类 / 1 个项目 / 3 个示例任务，不花 token）
helmopc-web serve           # http://127.0.0.1:8792 —— /docs 有交互式 API 文档
```

`init` 可以一步把端点写进 `config.yaml`（否则按模板注释手填 `engines.helmopc` 段）：

```bash
# OpenAI 兼容端点（GLM /api/paas/v4、DeepSeek /v1、本地 vLLM …）——provider 按端点形态自动猜
helmopc-web init --force --base-url https://open.bigmodel.cn/api/paas/v4 --model glm-4.6 --api-key <KEY>
# Anthropic 形态端点——路径含 /anthropic 自动猜 provider: anthropic（也可显式 --provider）
helmopc-web init --force --base-url https://open.bigmodel.cn/api/anthropic --model glm-5.4 --api-key <KEY>
```

`--force` 会连同 API token（`var/server_token`）一起重新生成——手里拿旧 token 的脚本要换新值；
只想改端点就直接编辑 `config.yaml` 的 `engines.helmopc` 段再重启。端点还没配好时，首条消息会
被当场拒绝并给出修法（界面提示「未配置模型端点…」；`helmopc-web doctor` 的 `endpoint:` 行是同
一句话），不会再让 turn 空转。

**不想碰命令行和配置文件？用 Web 引导。** `helmopc-web init` 后直接 `serve` 并打开界面：端点未配置时
会自动弹出**初始化引导**——内置 GLM 开放平台 / DeepSeek / Z.AI Coding Plan / Anthropic / OpenAI / Kimi /
Ollama 本地 七个预设（地址与模型名预填），选一家 → 粘 API Key →「测试连接」（列模型，零 token；可选
「发一句测试」真验一次）→「保存并启用」。保存即写模型库默认行 + `config.json`，新任务立刻用上；
可选把 Claude Code 引擎也指向 Z.AI Coding Plan。「稍后再说」后可从 管理页 → 设置 → 模型库 →
「初始化引导」或发消息失败提示里的「打开初始化引导」再进来。

**脚本调 API / 交互式文档**：建过账号之后 `/api/*` 都要凭证——请求头带
`Authorization: Bearer $(cat ~/.helmopc-data/var/server_token)`（或 `X-Helmopc-Token` 头）。
`/docs` 的交互式文档有 **Authorize** 按钮填同一个 token；先在首页登录再打开 `/docs`
（或 `/docs?token=<token>`）。

更多（端点解析顺序、档位别名、沙箱 / 出口白名单 / 远程访问、可选 extras）见 [安装指南](docs/getting-started/install.md) · [接入模型端点](docs/guides/model-endpoints.md) · [配置参考](docs/reference/config.md)。

## 使用示例

### 事件流形态

stdout 上的 NDJSON，每行一个 JSON 对象：

```json
{"type":"system","subtype":"init","session_id":"…","model":"…","tools":[…]}
{"type":"stream_event","event":{"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Let me "}},"parent_tool_use_id":null}
{"type":"assistant","message":{"id":"msg_…","role":"assistant","content":[{"type":"tool_use","id":"tu_1","name":"Bash","input":{"command":"ls"}}]}}
{"type":"user","message":{"role":"user","content":[{"type":"tool_result","tool_use_id":"tu_1","content":"…","is_error":false}]}}
{"type":"result","subtype":"success","usage":{"input_tokens":…,"output_tokens":…,"cache_read_input_tokens":…,"cache_creation_input_tokens":…},"modelUsage":{…},"num_turns":2,"duration_ms":…}
```

`stream_event` 行（Anthropic SSE 形态增量，仅 `--verbose` 时有）是直播
渲染的尽力传输；组装完成的 `assistant` 事件才是事实源。退出码：成功
`0`，任何 `error_*` 结果 `1`。

### 作为 Python 库

```python
import asyncio
from pathlib import Path
from helmopc.core.build import build_agent

async def main():
    bundle = await build_agent(Path.cwd())          # provider/工具/会话已接线
    summary = await bundle.core.run_turn("找出 TODO 并写到 notes/")
    print(summary.text, summary.usage, summary.model_usage)

asyncio.run(main())
```

`AgentCore` 也可分件构造（自定义工具注册表、权限模式、hooks、关压缩器
等）——见 `helmopc/core/build.py`。

### 嵌入现有 harness

任何会拉起 `claude -p --output-format stream-json` 的 supervisor 都可以
直接换成 `helmopc`：

- 新会话：`--session-id <uuid>`；续跑：`--resume <uuid>`；`--fork` 把
  resume 的会话复制成新 id
- 活跃会话被并发复用时以同款措辞拒绝（`Session ID already in use`，
  stderr、exit 1）
- 计量：最终 `result` 事件携带 `usage` 与按模型 `modelUsage`，直连成本
  看板
- 每会话转写位于 `$HELMOPC_HOME/sessions/<sid>/`（append-only JSONL；
  replay 从最近压缩点续起）
- 长驻托管：`helmopc daemon` 让 AgentCore 跨断连存活（UDS attach）

## 配置

| 项 | 位置 |
|---|---|
| 引擎阈值、预算与限制 | `helmopc/constants.py` |
| 权限规则 | 项目内 `.loadn/settings.json`（deny/allow、`Bash:git push*` 模式；旧 `.agent/` 路径仍生效）；模式：`default` / `acceptEdits` / `plan` / `bypassPermissions` |
| 规划模式 | 默认自动（v0.7.88 起无按钮；档位经 API / 配置 `plan.default_mode`）——见[规划模式](#规划模式只读规划人来裁决) |
| Hooks（Pre/PostToolUse、Stop、Session*） | `.loadn/settings.json` 的 `hooks` 键——外部命令、stdin JSON、exit 2 阻断 |
| MCP 服务器 | 项目内 `.mcp.json`（stdio 与带 OAuth 的 streamable HTTP） |
| 技能 | `.agents/skills/`（agentskills.io 标准，最高优先）/ `.claude/skills/` / `.loadn/skills/` / `$HELMOPC_HOME/skills`——进系统提示索引，正文经 `Skill` 工具按需加载 |
| 自定义子代理 | `.claude/agents/*.md` / `$HELMOPC_HOME/agents`——frontmatter `name/description/tools/model`；平台员工热注入于此 |
| 宪法链 | 从 git 根到 cwd 的 CLAUDE.md / AGENTS.md，就近在后；`@./file.md` 行内导入；顶层再叠用户级 `$HELMOPC_HOME/AGENT.md` |
| 平台配置（50+ 键） | 数据根 `config.yaml`，`helmopc-web init` 生成（模板：`config.yaml.example`）；每个键见 [docs/CONFIG.md](docs/CONFIG.md) |
| 思考预算 | `HELMOPC_THINKING_BUDGET` 环境变量或 `extra.thinking_budget`（Anthropic 形态 `thinking.budget_tokens`；默认关） |
| 提示缓存 | 默认开（三断点）；`extra.disable_prompt_cache` 关闭 |

## 文档

**入口：[docs/index.md](docs/index.md)**（安装 / 快速开始 / 使用手册 / 参考 / FAQ / 排障 / 迁移 / 术语表 / 架构与扩展 / 贡献）。官网：**[helmopc.com](https://helmopc.com)**（GitHub Pages 镜像 `helmopc.github.io/helmopc`，真源 [`site/`](site/)）。

常用：[安装指南](docs/getting-started/install.md) · [快速开始](docs/getting-started/quickstart.md) · [使用手册](docs/guides/README.md) · [命令行参考](docs/reference/cli.md) · [HTTP API 参考](docs/reference/api.md) · [配置参考](docs/reference/config.md) / [CONFIG.md](docs/CONFIG.md) · [FAQ](docs/faq.md) · [故障排查](docs/troubleshooting.md) · [迁移指南](docs/migration.md) · [架构](docs/ARCHITECTURE.md) · [扩展](docs/EXTENDING.md) · [发布流程](docs/RELEASE.md) · [安全面](docs/ATTACK_SURFACE.md) · [CHANGELOG](CHANGELOG.md) · [ROADMAP](ROADMAP.md) · [测试计划](tests/TEST-PLAN.md)

## FAQ

常见问题（安装失败 / 权限 / 性能 / 兼容 / 概念 / 扩展）见 **[docs/faq.md](docs/faq.md)**；起不来、卡住、被拦等按「现象 → 原因 → 办法」看 [故障排查](docs/troubleshooting.md)。

## 获取帮助 / 支持

问题先查 [故障排查](docs/troubleshooting.md) 与 [FAQ](docs/faq.md)；提 Issue（bug / 功能 / **文档问题** 三类模板）与安全报告渠道见 [SUPPORT.md](SUPPORT.md) 与 [SECURITY.md](SECURITY.md)。致谢所有贡献者与 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) 的采用。

## 许可证

Apache-2.0 —— 见 [LICENSE](LICENSE)。
