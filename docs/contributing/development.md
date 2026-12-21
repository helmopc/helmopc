# 开发环境搭建

> 读者：贡献者 ｜ 前置：会用自己的终端；生产安装见[安装指南](../getting-started/install.md)（**两者分开**：开发装可编辑包 + 测试工具链）。
> 目标：在本机把引擎 + 平台 + 前端的测试与构建全部跑起来。

## 一次性准备

```bash
git clone https://github.com/helmopc/helmopc && cd helmopc
python3 -m venv .venv && source .venv/bin/activate     # Python ≥ 3.11；CI 矩阵 3.11 / 3.12
pip install -e ".[webui,dev]"                           # 引擎 + 平台 + 测试工具链（pytest / ruff / playwright）
cd ui && npm ci && npm run build && cd ..               # 前端产物 ui/dist（平台 serve 与 e2e 都读它）
```

**预期结果**：

```bash
.venv/bin/pytest -q -x tests/test_engines.py        # 几秒内全绿（HELMOPC_PROVIDER=fake，零 API 调用）
.venv/bin/ruff check .                              # All checks passed!
.venv/bin/helmopc --version                         # HelmOPC <ver> (engine: helmopc)
```

## 跑一个本地实例（手动验证 UI）

```bash
HELMOPC_WEBUI_HOME=/tmp/helmopc-dev .venv/bin/helmopc-web init
HELMOPC_WEBUI_HOME=/tmp/helmopc-dev .venv/bin/helmopc-web serve
```

浏览器开 `http://127.0.0.1:8792`（提示 token 时 `cat /tmp/helmopc-dev/var/server_token`）。**不要**把开发实例指向你的真实数据根。

## 测试环境的两条铁律

- **干净环境跑全量**：平台会话里注入的 `LOADN_STEALTH=cc` 等变量会让伪装模式生效，产出 CI 上不存在的假红——本地复现用 `env -i PATH=… HOME=/tmp/x HELMOPC_PROVIDER=fake .venv/bin/python -m pytest tests/`。
- **浏览器 e2e 需要**：`PLAYWRIGHT_BROWSERS_PATH=~/.cache/ms-playwright`（缓存里有 chromium）与 `HELMOPC_WEBUI_FRONTEND_DIST=<worktree>/ui/dist`（否则测到的是主仓库的旧产物）。

## 仓库地图

| 目录 | 是什么 |
|---|---|
| `helmopc/` | 引擎：CLI、provider、工具、钩子、会话/转写、权限策略 |
| `helmopc_webui/` | 平台：FastAPI 路由（22 个域文件自动聚合）、调度、引擎执行、安全（W0–W6）、审计、保险库、导出 |
| `ui/` | React + Vite 前端（stores / components / api client） |
| `desktop/` | Tauri 桌面发行版（rootfs / shell-check / windows / macos 资产链） |
| `tests/` | 单测 / 契约 / e2e_ui（playwright）/ 安全 / 突变 |
| `docs/` | 文档（本目录）；`site/` 官网；`scripts/` 生成与运维脚本 |

扩展点速查（加工具 / provider / 引擎 / skill / 端点）见 [EXTENDING.md](../EXTENDING.md) 与 [CONTRIBUTING.md](../../CONTRIBUTING.md)。
