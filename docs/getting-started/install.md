# 安装指南

> 读者：新用户 ｜ 前置：会用终端、知道自己的操作系统与 Python 版本。
> 目标：10 分钟内把 HelmOPC 装好并验证；想直接跑第一个任务看完本文就去[快速开始](quickstart.md)。

HelmOPC 有三种装法，按需要选：

| 你想要 | 装什么 | 命令一句话 |
|---|---|---|
| 只用引擎（命令行里跑 agent 任务、接进脚本 / supervisor） | `helmopc`（PyPI 包） | `pip install helmopc` |
| 完整平台（Web UI、多任务、定时唤醒、产物、数字员工） | `helmopc[webui]` | `pip install "helmopc[webui]"` → `helmopc-web init && helmopc-web serve` |
| 桌面应用（不想碰命令行） | GitHub Release 的安装包 | macOS（Apple Silicon）`.dmg` / Windows `.msi`——**预览版**，见「桌面版」一节 |

## 环境要求

- **Python ≥ 3.11**（3.10 自 v0.7.85 退役；3.11 / 3.12 / 3.13 / 3.14 已逐一验证）。
- **Node.js ≥ 18**：`claude` 引擎需要 Claude Code CLI（`npm i -g @anthropic-ai/claude-code`）；`opencode` 引擎同理可选。默认 `helmopc` 引擎（OpenAI / Anthropic 兼容端点）**不需要** Node。
- **模型端点**：任意 OpenAI 兼容端点（GLM `/api/paas/v4`、DeepSeek `/v1`、本地 vLLM…）或 Anthropic 形态端点；你需要它的 `base_url`、模型名与 `<your-api-key>`。
- 可选：`bwrap`（文件系统沙箱）、`chromium|chrome`（分享页 mermaid 预渲染）、`ripgrep`（Grep 工具更快；缺失自动走纯 Python 扫描）、`git`、`socat`（网络隔离桥）——缺了不影响启动，`helmopc-web doctor` 会告诉你哪项没生效。备份/恢复不需要 `rsync`（有则用，没有走内置拷贝）。

## Linux / macOS：pip 安装（推荐）

Debian 12+ / Ubuntu 23.04+ 的系统 Python 不带 `ensurepip`，先装 venv 包再建虚拟环境：

```bash
# Debian/Ubuntu 一次性（Ubuntu 24.04 的包名是 python3.12-venv）
sudo apt install python3-venv
# 建虚拟环境并安装
python3 -m venv ~/.venvs/helmopc
source ~/.venvs/helmopc/bin/activate
pip install "helmopc[webui]"        # 只要引擎就 pip install helmopc
```

验证（预期输出见右侧注释）：

```bash
helmopc --version                   # HelmOPC 0.9.21 (engine: helmopc)
helmopc-web --help | head -3        # usage: helmopc-web [-h] {serve,doctor,init,seed,schedule,backup,upgrade,...}
```

## 源码安装（想改代码 / 跟 main）

```bash
git clone https://github.com/helmopc/helmopc && cd helmopc
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[webui,dev]"
(cd ui && npm ci && npm run build)   # 前端产物：平台 serve 时读 ui/dist
helmopc-web --version
```

开发环境的完整清单（测试、lint、临时实例）见[开发环境搭建](../contributing/development.md)。

### 可选 extras

| Extra | 提供 |
|---|---|
| `ast` | 权限策略用的 Bash AST 解析（`bashlex`） |
| `repomap` | 仓库地图的符号提取（tree-sitter） |
| `tui` | 全屏终端 UI（textual）；不装则用基础 REPL |
| `dev` | 测试与 lint 工具链（pytest、ruff、playwright） |
| `webui` | `helmopc-web` 平台依赖（FastAPI、cryptography 等） |

> TUI 注：在 Python 3.11 上验证过。Python 3.12 下伪终端环境
> （pexpect、`script(1)`、部分 CI runner）中 textual 8.x 可能不向输入框
> 投递按键事件——基础 REPL（`HELMOPC_NO_TUI=1`）不受影响。

## Docker（引擎，无头跑任务）

仓库自带 `Dockerfile`（`python:3.12-slim` + ripgrep/git）。密钥经环境变量注入，**不要**写进镜像：

```bash
docker build -t helmopc .
docker run --rm -v "$PWD:/ws" -w /ws \
  -e HELMOPC_PROVIDER=openai -e HELMOPC_BASE_URL=<your-endpoint> -e HELMOPC_API_KEY=<your-api-key> \
  helmopc -p --dangerously-skip-permissions "读 README.md 并总结"
```

容器本身就是边界，所以镜像内默认 `--dangerously-skip-permissions`；平台 webui 目前不提供官方镜像，需要容器化请按源码安装自行打包。

## Windows

- **推荐**：桌面版（`.msi`，见下）或 WSL2 里按 Linux 步骤装。
- 原生 Python 下引擎 CLI 可运行但未经系统验证；`bwrap` 沙箱不可用（`security.sandbox: off`）。

## 桌面版（预览）

到 [Releases](https://github.com/helmopc/helmopc/releases) 下载最新版：

| 平台 | 文件 | 说明 |
|---|---|---|
| macOS（Apple Silicon） | `HelmOPC_<ver>_aarch64.dmg` | 内置 Linux 虚拟机承载平台。v0.9.20 起修复了 macOS 27.2.1 / Apple M4 上起不来的问题（v0.9.7–v0.9.19 的 mac 版在该环境不可用）；Apple Silicon 全系可用 |
| Windows x64 | `HelmOPC_<ver>_x64_en-US.msi` | 安装后从开始菜单启动 |

桌面版首次启动会从随包资产置备虚拟机（约 1 分钟，含首启 venv 装配），之后 10–20 秒出界面；升级后随包资产变了会**自动重置备**执行域（旧 rootfs 留底一份）。它和 pip 安装共享同一套数据根布局（`~/.helmopc-data`），**不要同时跑两份**指向同一数据根。

## 配置端点

平台：`helmopc-web init` 可以一步把端点写进 `config.yaml`（否则按模板注释手填 `engines.helmopc` 段）：

```bash
# OpenAI 兼容端点（provider 按端点形态自动猜）
helmopc-web init --force --base-url https://open.bigmodel.cn/api/paas/v4 --model glm-4.6 --api-key <your-api-key>
# Anthropic 形态端点（路径含 /anthropic 自动猜 provider: anthropic）
helmopc-web init --force --base-url https://open.bigmodel.cn/api/anthropic --model glm-5.4 --api-key <your-api-key>
```

`--force` 会连同 API token 一起重新生成——手里拿旧 token 的脚本要换新值；只想改端点就直接编辑 `config.yaml` 再重启。
引擎 CLI 不用配置文件：按 `$HELMOPC_HOME/config.json` → 环境变量（`HELMOPC_PROVIDER` / `HELMOPC_BASE_URL` / `HELMOPC_API_KEY`…）→ `~/.claude/settings.json` 的 `env` 块顺序解析；交互式终端首次运行会进引导向导，无头 `-p` 模式未配置即快速失败（exit 2）。

## 装点示例数据（可选）

全新安装一切为空。想先看看「任务 / 计划卡 / 产物 / 定时任务 / 项目」长什么样，一条命令写入示例数据（零模型调用，不花 token）：

```bash
helmopc-web seed            # 2 个分类、1 个项目、3 个示例任务（含置顶产物、收藏、一条暂停态的每日巡检）
helmopc-web seed --dry-run  # 只看计划；--force 删旧示例重建
```

示例任务可以随意改、删；它们没有引擎会话记录，续聊等于新开一轮。

## 安装验证

```bash
helmopc-web doctor                 # 逐项自检：root/db/bwrap/引擎/endpoint/exporter/外部资源
curl -s http://127.0.0.1:8792/api/health | head -c 200   # serve 起来后：{"release":{"version":"v0.9.21","source":"pip"},...
```

`doctor` 的 `endpoint:` 行若为 `FAIL 未配置模型端点`，按提示填 `engines.helmopc` 段即可；未安装的可选引擎（claude / opencode）标「未安装」，不影响判定；其余 `FAIL` 多为可选外部资源（ocr/sms/mail…），不用就不用配。

## 卸载

```bash
pip uninstall helmopc                         # pip 安装
rm -rf ~/.venvs/helmopc                       # 可选：虚拟环境
# 数据根（会话、DB、产物、保险库、日志）——卸载前先备份！
#   平台：~/.helmopc-data     引擎：~/.helmopc     改名前老安装：~/.loadn-data / ~/.loadn（首启会补软链）
rm -rf ~/.helmopc-data ~/.helmopc
```

桌面版：用系统的卸载（macOS 删 `/Applications/HelmOPC.app`；Windows「应用」里卸载），数据根同上。

## 下一步

- [快速开始](quickstart.md)：5–10 分钟跑通第一个任务。
- [故障排查](../troubleshooting.md)：装不上 / 起不来先看这里。
- [迁移指南](../migration.md)：从 loadn 时代升级、3.10 退役、数据根改名。
