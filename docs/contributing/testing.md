# 测试指南

> 读者：贡献者 ｜ 前置：[开发环境搭建](development.md)已完成。
> 目标：知道怎么跑测试、新代码要配什么测试、CI 会用什么门禁卡你。

## 怎么跑

```bash
.venv/bin/pytest -q                                   # 全量（fake provider，零 API；~12 分钟）
.venv/bin/pytest -q tests/test_xxx.py::test_name      # 窄集
.venv/bin/pytest -q tests/e2e_ui/                     # 浏览器 e2e（需 PLAYWRIGHT_BROWSERS_PATH + HELMOPC_WEBUI_FRONTEND_DIST）
.venv/bin/ruff check . && (cd ui && npx tsc -b && npx oxlint && npx vite build)   # 静态门
```

CI（`.github/workflows/ci.yml`）跑同样内容 + gitleaks + 覆盖率门禁（双包 83% / webui 81%，只升不降）+ 契约快照 + 定时的 evals / 突变门。**本地全绿 ≈ CI 全绿**，但时序类用例在负载下会脆——断言按条件轮询，不用固定 `sleep`。

## 新代码要配什么测试

| 改动 | 必配 |
|---|---|
| 新端点 | `tests/contract/test_api_surface.py` 快照 regen（`.venv/bin/python tests/contract/test_api_surface.py`）+ 属主/认证对赌（匿名 401、他人 404） |
| 新 UI 组件 | `tests/e2e_ui/test_browser_*.py` 一例（三视口零横溢、无 pageerror） |
| 守卫 / 门禁 / fail-closed | **否定路径对赌**（「不该通过」的用例断言拒绝形态；撤修复必须红） |
| 协议（`docs/PROTOCOL.md`） | bump 契约版本 + `tests/contract/` |
| 安全面（W0–W6） | `tests/security/` + 同步 `docs/ATTACK_SURFACE.md` |
| 新模块 | `scripts/mutate.py` 的 `TARGET_TESTS` 加一行（文件→窄测试集） |

## 断言强度（比覆盖率更严）

项目用突变测试验证「断言真能杀死 bug」（累计 47 文件 4055 变异、杀伤 77.9%，`tests/TEST-PLAN.md` §七）。三条纪律：

1. 新守卫必配否定路径对赌（守卫反转 `or→and` 类只有「真值非串」等区分形态能杀死）；
2. 新模块登记突变映射；
3. 功能性改动收尾跑窄集突变（`.venv/bin/python scripts/mutate.py --files <文件>`，杀伤率 <50% 先补断言）。
`in str(e)` 子串断言会被整帧原文骗过——排除回显噪声再断言。

## 测试数据与隔离

- 共享测试库里**唯一名**资源（分类名、用户名）每例用唯一值，别用固定名（全量序里被更早用例先建即 409，且按属主过滤对你不可见）。
- 需要铺数据的用例自清自理（`DELETE` 自己的行 / `kv_del` 自己的键），不要依赖执行顺序。
- 时序：按条件轮询（最多 N 秒），不用固定 `sleep`；假 CLI 的 `.fake/reply`、`.fake/hang` 控制文件在 `tests/fake_claude.py`。
