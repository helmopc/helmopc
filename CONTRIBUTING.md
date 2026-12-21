# 贡献指南

感谢愿意贡献。HelmOPC 是一个 monorepo（引擎 + 平台 + 前端），新贡献请
守住两条底线：**契约稳定**（引擎方言/安全语义不悄悄变）与**默认值通用**
（个人端点/密钥/内网地址不进代码，写进自己的 config.yaml）。

## 开发环境

```bash
git clone https://github.com/helmopc/helmopc && cd helmopc
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[webui,dev]"                     # 引擎 + 平台 + 测试工具链
cd ui && npm ci && npm run build && cd ..         # 前端产物（改前端必跑；dist 随 release 发布）
pytest -q                                          # fake provider，零 token
```

完整清单（本地实例、干净环境跑全量、浏览器 e2e 的两个环境变量、仓库地图）见 [docs/contributing/development.md](docs/contributing/development.md)。
CI（`.github/workflows/ci.yml`）跑同样内容：ruff + 3.11/3.12 矩阵 + gitleaks + 覆盖率门禁（双包 83% / webui 81%，只升不降）+ 前端构建 + evals / 突变门（定时）+ `docs` job（markdownlint / 死链 / 生成页漂移）。本地全绿 ≈ CI 全绿。

## 仓库结构与扩展点

先读 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)（三个平面/数据布局）
与 [docs/EXTENDING.md](docs/EXTENDING.md)（全部定制缝的地图）。
速查——一文件一扩展点：

| 要加什么 | 动哪里 |
|---|---|
| 新工具 | `helmopc/tools/<name>.py` 实现 `Tool` 基类（自动注册） |
| 新 provider | `helmopc/providers/<name>.py` 实现 `chat()` chunk 流 |
| 新钩子事件 | `helmopc/core/hooks.py`（Pre/PostToolUse/Stop 有触发点；Session* 可声明但尚无触发点） |
| 新引擎 | `helmopc_webui/engines/` EngineSpec（外部包走 entry point，见 EXTENDING §1） |
| 新 skill | SKILL.md 目录，不进仓库：数据根 `skills/` 或 `$HELMOPC_HOME/skills/`（管理中心可安装/上传）；私有整目录走 `$HELMOPC_SKILLS_EXTRA`（EXTENDING §3） |
| 角色档案 | `profiles/registry.yaml` 一条 + `profiles/<name>.md` 一份 |
| 工作区模板 | `prompts/` |
| 新 API 端点 | `helmopc_webui/api/routes/<域>.py`（22 个域文件，__init__ 自动聚合）+ 快照 regen：`.venv/bin/python tests/contract/test_api_surface.py` |

## 代码约定

- Python **3.11+**（v0.7.85 起 3.10 退役；禁 3.12+ 专有语法：PEP 695 `type` 别名/
  泛型方括号、`itertools.batched`、`typing.override`——CI 矩阵含 3.11）
- 文件顶部 `from __future__ import annotations`；模块 docstring 说明职责
- 数值阈值进 `constants.py`；引擎纪律常量不散落业务代码
- 工具错误是特性：抛 `ToolError` 回填让模型自救，绝不炸穿循环
- 平台代码不 import 引擎内部（架构铁律，`tests/test_architecture.py` 有对赌）

## 测试要求

新分支必须有用例；网络相关一律 MockTransport / 控制文件，CI 不碰真端点；改协议 bump 契约版本并过 `tests/contract/`；改安全面过 `tests/security/` 并同步 `docs/ATTACK_SURFACE.md`；动了 sandbox / egress 跑 `tests/e2e/`。**断言强度比覆盖率更严**（新守卫必配否定路径对赌、新模块登记突变映射、功能性改动收尾跑窄集突变）——细则、时序 / 隔离纪律见 [docs/contributing/testing.md](docs/contributing/testing.md)。

## 分支模型、提交信息与版本号

- **分支**：短命分支直进 `main`，命名 `feat/<主题>`、`fix/<主题>`、`docs/<主题>`、`test/<主题>`；发版用 release 提交直接在待发分支上打 tag，由流水线快进 `main`（见 [RELEASE.md](docs/RELEASE.md)）。
- **提交信息**：`type(scope): 摘要`（仓库历史即此风格，与 Conventional Commits 对齐）——`feat(confirm): …`、`fix(activity): ?sid= 过滑…`、`docs(site): 官网 v28…`、`test(list): …`、`release v0.9.17: …`、`chore(ci): …`；正文说 why 不只说 what（样例：`git log --oneline -20`）。
- **版本号**：SemVer；`0.x` 阶段 minor 递增承载功能、patch 承载修复；**修复重发一律切新版本号**（已发布 tag 不重建，release 目录就是运行中的 current）；破坏性变更写 CHANGELOG 的 Changed/Removed 并更新[迁移指南](docs/migration.md)。

## 提交流程

1. fork → 分支（`feat/*` / `fix/*` / `docs/*` / `test/*`）→ 提交（说明 why）
2. `pytest` + `ruff check .` 全绿；改前端加 `cd ui && npm run build`；动了
   `sendMessage`/`mergeServerMsgs`/`applyServerWindow`/`resync` 加 `npm run race-test`；
   动了生成页来源（CLI 参数 / 端点 / 配置键）跑 `python scripts/gen_docs_*.py`
3. PR 按模板自检（影响面 / 验证方式 / 契约与安全声明 / 文档已同步）

## 发布

维护者流程：bump 版本（`pyproject.toml` + `helmopc/__init__.py` + `CITATION.cff`）→ CHANGELOG 节（六分类）→ `pytest` 全绿 → tag `vX.Y.Z` → `helmopc-web release build --tag vX.Y.Z` → `helmopc-web upgrade` → push（详见 [docs/RELEASE.md](docs/RELEASE.md)，含脏树门禁与自动回滚）。**文档同步是发版的一部分**：发版前巡检文档时效、清零 TODO / 占位、重跑快速开始实录。

## 安全漏洞

勿开公开 issue——见 [SECURITY.md](SECURITY.md) 的报告通道。
