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

English | **[简体中文](README.zh-CN.md)**

> **One person. A full crew.**

> **Renamed.** HelmOPC was previously called **loadn** (repo `loadn-ai/loadn`, domain `loadn.net` — both redirect). From v0.8.0 the commands are `helmopc` / `helmopc-web`; from v0.9.0 the packages are `helmopc` / `helmopc_webui` (import names), the engine id is `helmopc`, environment variables are `HELMOPC_*`, and a fresh install keeps its data under `~/.helmopc` / `~/.helmopc-data` (an existing install is not moved — a symlink to the old directory is added). The old names (`loadn`, `loadn-web`, `import loadn`, `LOADN_*`) stay as aliases until v1.0.

**The AI workforce platform for one-person companies.** HelmOPC gives a company of one
what used to take a team: a self-hosted crew of digital employees — engineers,
analysts, designers, operators — that plans before it acts, executes with real
tools, reviews its own work and reports back, while you hold the helm. Underneath
sits a pure-Python agent engine whose CLI speaks the Claude Code `stream-json`
dialect (any harness built for `claude -p` drives it unchanged), plus a
multi-session workbench, a resource hub, scheduling and wake-ups, cost accounting,
and a seven-layer execution-security stack. One `pip install`, any Anthropic-form
or OpenAI-compatible endpoint, zero external services.

![helmopc-web workbench tour: session stream with thinking cards, tool calls, subagent dispatch, then the artifacts and workspace panels](docs/assets/demo-workbench.gif)

## Why HelmOPC

**Helm** — you hold the wheel: every task is plan-before-execute, nothing irreversible
happens without your approval, and every action is auditable. **OPC** — built for
one-person companies: not seats and roles for an enterprise, but one operator
commanding a digital crew, with cost accounting that keeps a solo budget solo.

| | |
|---|---|
| 🔌 **Drop-in engine** | argv contract and event stream isomorphic to Claude Code headless mode. Swap `claude -p` for `helmopc -p` in any supervisor — sessions, resume, locks, heartbeats, `usage`/`modelUsage` accounting all match. |
| 🏠 **Self-hosted platform** | `helmopc-web` gives you sessions, projects, scheduling, wake-up timers, cost dashboards and audit — your models, your machine, your data. |
| 📋 **Plan before execute** | Plan Mode: new sessions default to "auto" — complex tasks produce a structured plan card first; the plan turn is read-only by platform enforcement (writes, scripts and subagent dispatch are blocked) until you approve. Send it back with notes — v2, v3… |
| 🔐 **Seven-layer security** | Vault (AES-GCM) → bash-AST policy → egress allowlist proxy → filesystem sandbox → irreversible-action approval codes → canary + hash-chained audit → supply-chain gate. Deterministic, fail-closed, no LLM on the enforcement path. |
| 🧩 **Anything-shaped model layer** | Anthropic-form SSE (GLM, Anthropic) or OpenAI-compatible (DeepSeek, vLLM, LiteLLM…), one adapter. Engine runtime ships a single dependency: `httpx`. |
| 🧪 **Tested like infrastructure** | 2396 tests, zero API calls, 85% line coverage (CI gate 83%); 4055 injected bugs across 47 core files with a 78% mutation-kill rate, gated weekly in CI. |

### Product forms in one repo

| Path | Contents | How to start |
|---|---|---|
| `helmopc/` | The agent engine (main subject of this document) | `pip install helmopc` |
| `helmopc_webui/` | Web platform: sessions, organization, resource hub, security, scheduling, cost accounting | `pip install -e ".[webui]"` → `helmopc-web init` → `helmopc-web serve` |
| `desktop/` | Desktop distribution: Tauri shell with a Debian rootfs; the whole execution domain runs inside a Linux VM on macOS and Windows | `desktop/image/` build pipeline |
| `ui/` | React frontend for the administration center (security, resource, and organization panels) | `cd ui && npm run build` |

**Status.** v0.9.x (beta), actively maintained; latest release v0.9.6 (on
PyPI; needs Python ≥ 3.11). This README tracks `main` — anything listed under
[Unreleased](CHANGELOG.md#unreleased) is not in the PyPI wheel yet. The CLI
argv contract, the `stream-json` dialect, and configuration keys follow
Semantic Versioning; breaking changes are announced in
[CHANGELOG.md](CHANGELOG.md) with every minor release.

## Plan Mode — read-only planning, human adjudication

> Since v0.7.84: new sessions default to "auto", the read-only plan turn is
> *enforced by the platform*, and a plan can be sent back with notes. In
> v0.7.83 and earlier Plan Mode was opt-in and read-only relied on the prompt.

![Plan Mode: the agent finished a read-only exploration and presents a structured plan card — goal, steps, files, risks, open questions — awaiting approve / abort](docs/assets/plan-mode.png)

Complex or risky tasks benefit from an alignment step before any edit. The
default is "auto" (the 📋 plan button in the session header was removed in
v0.7.88 — planning is on by default; the mode is still settable via the API /
`plan.default_mode`); tasks complex enough run as a *plan turn*: the agent
explores the workspace **read-only** (no writes, no edits, no deletions —
enforced by the platform, not by trust) and finishes with a structured plan
card — goal,
numbered steps, files/resources involved, risks and mitigations, and open
questions back to you.

- **✓ Approve** — plan steps become the session todo list and an execution
  turn starts, carrying the task text plus the full approved plan. Todos in
  place keep the execution turn from being re-intercepted into planning.
- **Send back with notes** — say what to change on the plan card and the
  agent re-plans carrying that version (plan v2, v3…); chatting works too.
  In headless environments the interactive confirm of Claude Code's plan
  mode becomes an async card — the session simply waits.
- **Abort** — discard the plan; nothing was touched anyway.
- If a model fails to emit the structured plan, a fallback card shows the
  raw planning text and still offers the same two decisions.

## Features

- **Plan round, human adjudication**: complex tasks start with a read-only plan card (goal / steps / risks / questions); nothing executes until you approve, revise, or abort.
- **Real tools + self-review**: files, shell, subagents (digital workers dispatched by name), a completion self-check before reporting.
- **Vendor-neutral model layer**: Anthropic-shaped or any OpenAI-compatible endpoint; Claude Code tier aliases (sonnet / opus / haiku) work as-is.
- **Claude Code `stream-json` compatible**: the CLI speaks the same dialect, so harnesses built for `claude -p` drive it unchanged.
- **Multi-task workbench + home board**: session stream / artifacts / workspace tree; customizable home widgets (pending decisions, recent tasks, schedules, cost…).
- **Decisions ledger**: every question an agent leaves for you lands on the home page; answer one by one or in batch — answered anywhere, marked everywhere.
- **Scheduling, wakes, auto-continue**: one-shot / interval / cron; an await gate pauses wakes while a decision is pending; a light model decides whether to continue after each turn.
- **Seven-layer execution security**: permission policy, egress allowlist, sandbox, vault, approval codes, hash-chained audit, kill switch.
- **Cost discipline & quality gates**: per-turn / per-task token and cost accounting; 2,500+ tests with zero API calls, mutation-kill gate.

Full tour in [docs/features.md](docs/features.md) (Chinese).

## Architecture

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

Full planes, data layout, and test system: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

**1 · Install** (Python ≥ 3.11 — 3.10 support ended in v0.7.85; on Debian 12+/
Ubuntu 23.04+ system Python,
install into a venv):

```bash
python3 -m venv ~/.venvs/helmopc
source ~/.venvs/helmopc/bin/activate
pip install helmopc          # or: pip install git+https://github.com/helmopc/helmopc
```

> Debian/Ubuntu system Python ships `venv` without `ensurepip`: `python3 -m venv` fails
> with `ensurepip is not available` until you `sudo apt install python3-venv`
> (Ubuntu 24.04 names it `python3.12-venv`). Clean-install verified on Python
> 3.11 / 3.12 / 3.13 / 3.14.

**2 · Configure an endpoint** — no config file required; endpoints resolve
in this order:

1. `$HELMOPC_HOME/config.json` — user overrides (`HELMOPC_HOME` defaults to `~/.helmopc`; an install that predates the rename keeps `~/.loadn` and gets a `~/.helmopc` symlink)
2. Environment variables: `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`,
   `HELMOPC_MODEL`, `HELMOPC_PROVIDER` (`anthropic` | `openai` | `fake`)
3. The `env` block of `~/.claude/settings.json`, if present — existing
   Claude CLI gateway setups are reused as-is

On first run without a configured endpoint, an interactive terminal starts
an onboarding wizard (preset endpoint menu, masked key entry) and writes
`$HELMOPC_HOME/config.json`. Headless (`-p`) and non-tty stdin never enter
the wizard — the CLI fails fast (exit 2) with hints.

**3 · First run:**

```bash
# one-shot, human-readable output
helmopc -p --dangerously-skip-permissions "read ./note.txt and summarize it"

# headless event stream (Claude Code stream-json dialect)
helmopc -p --verbose --output-format stream-json \
  --session-id 11111111-2222-3333-4444-555555555555 "fix the failing test"

# continue a session / structured result only / interactive REPL
helmopc -p --resume 11111111-2222-3333-4444-555555555555 "continue"
helmopc -p --output-format json "list the todos"
helmopc                       # REPL: /help /resume /fork /compact /todos
```

**Want the whole platform?**

```bash
pip install "helmopc[webui]"
helmopc-web init            # data root + config.yaml template + access token
helmopc-web seed            # optional: demo data (2 categories / 1 project / 3 sample tasks, no model calls)
helmopc-web serve           # http://127.0.0.1:8792 — interactive API docs at /docs
```

`init` can write the endpoint into `config.yaml` in one go (otherwise fill `engines.helmopc`
from the commented template):

```bash
# OpenAI-compatible endpoint (GLM /api/paas/v4, DeepSeek /v1, local vLLM …) — provider guessed from the URL shape
helmopc-web init --force --base-url https://open.bigmodel.cn/api/paas/v4 --model glm-4.6 --api-key <KEY>
# Anthropic-shaped endpoint — a path containing /anthropic implies provider: anthropic (or pass --provider)
helmopc-web init --force --base-url https://open.bigmodel.cn/api/anthropic --model glm-5.4 --api-key <KEY>
```

`--force` regenerates the API token (`var/server_token`) as well — scripts holding the
old token need the new one; to change only the endpoint, edit `engines.helmopc` in
`config.yaml` directly and restart. Until an endpoint resolves, the first message is
rejected on the spot with the exact fix (the UI shows *未配置模型端点…*; `helmopc-web doctor`
prints the same line as `endpoint:`) instead of letting the turn spin.

**Prefer not to touch the CLI or config files? Use the web setup wizard.** Run `helmopc-web init`,
then `serve` and open the UI: when no endpoint is configured the **setup wizard** opens by itself —
seven built-in presets (GLM BigModel / DeepSeek / Z.AI Coding Plan / Anthropic / OpenAI / Kimi /
local Ollama) with address and model pre-filled. Pick one, paste the API key, **Test connection**
(lists models, zero tokens; optional *send one probe message*), then **Save & enable**. Saving writes
the default row in the model library plus `config.json`, so new tasks use it immediately; optionally
point the Claude Code engine at Z.AI Coding Plan too. After *Later*, reopen it from Admin → Settings →
Model library → *Setup wizard*, or from the "打开初始化引导" button in the failed-send prompt.

**Calling the API from scripts / interactive docs**: once the first account exists,
`/api/*` requires credentials — send `Authorization: Bearer $(cat ~/.helmopc-data/var/server_token)`
(or the `X-Helmopc-Token` header). The interactive docs at `/docs` have an **Authorize**
button for the same token; open `/docs` after logging in on the home page (or
`/docs?token=<token>`).

More (endpoint resolution order, tier aliases, sandbox / egress allowlist / remote access, optional extras): [Install guide](docs/getting-started/install.md) · [Model endpoints](docs/guides/model-endpoints.md) · [Config reference](docs/reference/config.md) (Chinese).

## Usage examples

### Event stream shape

NDJSON on stdout, one JSON object per line:

```json
{"type":"system","subtype":"init","session_id":"…","model":"…","tools":[…]}
{"type":"stream_event","event":{"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Let me "}},"parent_tool_use_id":null}
{"type":"assistant","message":{"id":"msg_…","role":"assistant","content":[{"type":"tool_use","id":"tu_1","name":"Bash","input":{"command":"ls"}}]}}
{"type":"user","message":{"role":"user","content":[{"type":"tool_result","tool_use_id":"tu_1","content":"…","is_error":false}]}}
{"type":"result","subtype":"success","usage":{"input_tokens":…,"output_tokens":…,"cache_read_input_tokens":…,"cache_creation_input_tokens":…},"modelUsage":{…},"num_turns":2,"duration_ms":…}
```

`stream_event` lines (Anthropic SSE-shaped deltas, only with `--verbose`)
are best-effort transport for live rendering; the assembled `assistant`
event is always the source of truth. Exit codes: `0` for success, `1` for
any `error_*` outcome.

### As a Python library

```python
import asyncio
from pathlib import Path
from helmopc.core.build import build_agent

async def main():
    bundle = await build_agent(Path.cwd())          # provider/tools/session wired
    summary = await bundle.core.run_turn("find TODOs and write them to notes/")
    print(summary.text, summary.usage, summary.model_usage)

asyncio.run(main())
```

`AgentCore` is also constructible piecewise (custom tool registry,
permission mode, hooks, compactor off, …) — see `helmopc/core/build.py`.

### Embedding into an existing harness

Any supervisor that spawns `claude -p --output-format stream-json` can
spawn `helmopc` instead:

- fresh sessions: `--session-id <uuid>`; continuations: `--resume <uuid>`;
  `--fork` copies a resumed session to a new id
- concurrent reuse of a live session is rejected with the same wording
  (`Session ID already in use`, stderr, exit 1)
- accounting: the final `result` event carries `usage` and per-model
  `modelUsage` for cost dashboards
- per-session transcripts live under `$HELMOPC_HOME/sessions/<sid>/`
  (append-only JSONL; replay resumes from the last compaction point)
- long-lived hosting: `helmopc daemon` keeps AgentCore alive across
  disconnects (UDS attach)

## Configuration

| Item | Location |
|---|---|
| Engine thresholds, budgets, and limits | `helmopc/constants.py` |
| Permission rules | `.loadn/settings.json` in the project (deny/allow, `Bash:git push*` patterns; the legacy `.agent/` path is still honored); modes: `default` / `acceptEdits` / `plan` / `bypassPermissions` |
| Plan Mode | On by default ("auto"; the session-header button was removed in v0.7.88 — the mode is settable via the API / `plan.default_mode`) — see [Plan Mode](#plan-mode--read-only-planning-human-adjudication) |
| Hooks (Pre/PostToolUse, Stop, Session*) | `hooks` key of `.loadn/settings.json` — external commands, stdin JSON, exit code 2 blocks |
| MCP servers | `.mcp.json` in the project (stdio and streamable HTTP with OAuth) |
| Skills | `.agents/skills/` (agentskills.io standard, highest priority) / `.claude/skills/` / `.loadn/skills/` / `$HELMOPC_HOME/skills` — indexed in the system prompt, body loaded on demand via the `Skill` tool |
| Custom subagents | `.claude/agents/*.md` / `$HELMOPC_HOME/agents` — frontmatter `name/description/tools/model`; platform employees are hot-injected here |
| Constitution chain | CLAUDE.md / AGENTS.md from the git root down to cwd, nearest last; `@./file.md` line imports; user-level `$HELMOPC_HOME/AGENT.md` on top |
| Platform configuration (50+ keys) | `config.yaml` at the data root, generated by `helmopc-web init` (template: `config.yaml.example`); every key documented in [docs/CONFIG.md](docs/CONFIG.md) |
| Thinking budget | `HELMOPC_THINKING_BUDGET` env or `extra.thinking_budget` (Anthropic-form `thinking.budget_tokens`; off by default) |
| Prompt caching | On by default (three breakpoints); `extra.disable_prompt_cache` disables it |

## Documentation

**Start at [docs/index.md](docs/index.md)** (install / quick start / guides / reference / FAQ / troubleshooting / migration / glossary / architecture & extending / contributing — Chinese). Website: **[helmopc.com](https://helmopc.com)** (GitHub Pages mirror `helmopc.github.io/helmopc`, source [`site/`](site/)).

Common: [Install guide](docs/getting-started/install.md) · [Quick start](docs/getting-started/quickstart.md) · [Guides](docs/guides/README.md) · [CLI reference](docs/reference/cli.md) · [HTTP API reference](docs/reference/api.md) · [Config reference](docs/reference/config.md) / [CONFIG.md](docs/CONFIG.md) · [FAQ](docs/faq.md) · [Troubleshooting](docs/troubleshooting.md) · [Migration](docs/migration.md) · [Architecture](docs/ARCHITECTURE.md) · [Extending](docs/EXTENDING.md) · [Release process](docs/RELEASE.md) · [Attack surface](docs/ATTACK_SURFACE.md) · [CHANGELOG](CHANGELOG.md) · [ROADMAP](ROADMAP.md) · [Test plan](tests/TEST-PLAN.md)

## FAQ

Frequently asked questions (install failures / permissions / performance / compatibility / concepts / extending) live in **[docs/faq.md](docs/faq.md)**; for "it won't start / it's stuck / it got blocked" see [Troubleshooting](docs/troubleshooting.md) (symptom → cause → fix). Both are Chinese.

## Getting help / Support

Start with [Troubleshooting](docs/troubleshooting.md) and the [FAQ](docs/faq.md); issues (bug / feature / **docs** templates) and the security disclosure channel are in [SUPPORT.md](SUPPORT.md) and [SECURITY.md](SECURITY.md). Thanks to every contributor; we follow the [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

Apache-2.0 — see [LICENSE](LICENSE).
