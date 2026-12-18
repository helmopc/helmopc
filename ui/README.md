# HelmOPC webui 前端（ui/）

HelmOPC 平台（`helmopc-web`）的前端：会话工作台 + 管理中心（安全 / 资源 / 组织）。
React + TypeScript + Vite；状态 zustand，Markdown react-markdown + remark-gfm，图表 mermaid；lint 用 Oxlint。
构建产物 `dist/` 由 `helmopc_webui` 作为静态目录挂在 `/`（可用 `server.frontend_dist` /
`HELMOPC_WEBUI_FRONTEND_DIST` 覆盖——白标发行版换 UI，见 [docs/CONFIG.md](../docs/CONFIG.md)、
[docs/EXTENDING.md §1c](../docs/EXTENDING.md)）。

## 开发

```bash
cd ui
npm install
npm run dev        # vite dev :5173，/api 代理到 127.0.0.1:8792（SSE 不缓冲）
```

本机先起平台：`helmopc-web init`（建管理员账号）→ `helmopc-web serve`。登录走账号或 token
（`helmopc-web token show`）。

## 构建与检查

```bash
npm run build      # tsc -b && vite build → dist/
npm run lint       # oxlint
npm run race-test  # 消息流竞态 harness（scripts/race-test/，场景与何时必跑见其 README）
```

`npm run build` 是 CI `webui` job 与 release build 的一步。全量 pytest 跑着时别在原地 build——
`dist/` 会先清空，webui 用例有窗口假红；先 build 完再起测试，或 `--outDir /tmp/…` 构建后换入。

## 结构

| 路径 | 内容 |
|---|---|
| `src/api/` | 后端 REST / SSE 客户端（`client.ts`）、@ 提及、中文文案表 |
| `src/stores/` | zustand 状态（会话流 `sessions.ts`、草稿、子代理、确认框、管理中心脏标记…） |
| `src/components/` | 37 个组件：ChatStream 会话流、Composer 输入、AgentTab 子代理、AdminPanel 管理中心、CalendarTab 日历、ApprovalBanner 审批… |
| `src/index.css` | 设计令牌（`--bg` / `--text` / `--accent`… 暗底、靛蓝主色）与全局样式；侧栏 `.rail-brand` 品牌图标铺满磁贴 |
| `public/` | `favicon.svg`、`icons/`（PWA 图标）、`manifest.json`、`sw.js` |
| `scripts/race-test/` | 消息流竞态 harness（真实跑 zustand store，mock fetch + 假 EventSource） |

## 测试

浏览器级用例在仓库 `tests/e2e_ui/`（pytest + playwright，需先 `npm run build`；见
[tests/TEST-PLAN.md](../tests/TEST-PLAN.md)）。提交前门：`npm run lint` + `npm run build` 过；
动了会话流 / 审批 / 登录门的改动跑对应 `tests/e2e_ui` 用例，动了 `sendMessage` /
`mergeServerMsgs` / `applyServerWindow` 的改动必跑 `npm run race-test`。
