# 迁移指南

> 读者：从旧版本升级的用户 / 运维 ｜ 前置：知道自己的安装方式（pip / 源码 / 桌面 / 生产 release 目录）。
> 只记**破坏性变更与迁移步骤**；逐版细节看 [CHANGELOG](../CHANGELOG.md)。每次大版本升级先读本文再动手，升级前先备份（`helmopc-web backup run`）。

## 总览

| 版本 | 变更 | 你需要做的 |
|---|---|---|
| v0.9.16 | 任务列表按「最近动作」排序；「定时任务」分类自动「唤醒不置顶」；待确认账本标记识别放宽 | 无（周期任务若不想被顶到最上：右键勾「定时唤醒不置顶」） |
| v0.9.15 | `sessions.no_bump_wake` 列（schema_rev 30） | 无（自动迁移） |
| v0.9.13 | 新表 `confirmations`（schema_rev 29）：回复末尾【等待用户裁决】条目自动入账 | 无（升级后首次启动会一次性回填升级前就在等裁决的任务） |
| v0.9.12 | 首页布局 kv `home_layout:<uid>`；`/api/stats` 补入管理读面 | 普通用户若曾脚本化读 `/api/stats/*`，改用 admin/token 通道 |
| v0.9.0–0.9.4 | **深度改名**：包名 `loadn`→`helmopc`、`loadn_webui`→`helmopc_webui`；引擎 id `loadn`→`helmopc`；数据根 `~/.loadn-data`→`~/.helmopc-data`；DB 文件 `loadn.db`→`helmopc.db`；`/opt/loadn`→`/opt/helmopc` | 见下「深度改名」 |
| v0.8.0 | **分发名改 `helmopc`**（曾用名 loadn）：PyPI 包名、CLI `helmopc` / `helmopc-web`、`HELMOPC_*` 环境变量、新装默认目录 `~/.helmopc` / `~/.helmopc-data` | 见下「分发名」 |
| v0.7.85 | **Python 3.10 退役** | 升级到 Python ≥ 3.11 后再 `pip install -U helmopc` |

## 深度改名（v0.9.0，2026-12-18）

原则：**数据不搬家、老路径自动补软链、别名层保留到 v1.0**。

- **数据根**：新装用 `~/.helmopc-data`（平台）与 `~/.helmopc`（引擎）；老安装首启自动补 `~/.helmopc-data → ~/.loadn-data` 软链，会话工作区的绝对路径不迁移（326 个存量工作区写死了旧路径）。
- **DB 文件名**：只在 `serve` 首启时由 `loadn.db` 改名为 `helmopc.db`（v0.9.2 实证：用 `upgrade` CLI 以 root 先开连接会建出一个 0 会话的新库——所以改名只在 serve 路径做）。
- **引擎 id**：`sessions.engine` 的 `loadn` 行在启动时迁为 `helmopc`（`migrate_engine_ids`，改写行数 >0 记日志）；health 的 `engines` 键同名变化。
- **生产部署目录**：`/opt/helmopc/releases/<tag>`，`/opt/loadn → /opt/helmopc` 别名；systemd unit `helmopc.service`（`loadn.service` 不再存在）。
- **导入名**：`import loadn` / `loadn_webui` 仍可用但打 DeprecationWarning（v1.0 移除）——外部脚本请改为 `helmopc` / `helmopc_webui`。

## 分发名（v0.8.0，2026-12-18）

- PyPI 包名 `helmopc`；旧包 `loadn` 不再更新。
- CLI：`helmopc` / `helm` / `opc` 与 `helmopc-web` / `helm-web` / `opc-web`；旧名 `loadn` / `loadn-web` 为 alias，**v1.0 移除**。部分 CLI 提示文案仍写 `loadn-web`，按同义理解。
- 环境变量：`HELMOPC_*` 为正式名；`LOADN_*` 经别名层同步（显式旧名优先），v1.0 移除。
- 项目级权限文件仍为 `.loadn/settings.json`（路径未改名）。

## Python 3.10 退役（v0.7.85，2026-12-02）

`requires-python >= 3.11`。3.10 上的最后可用版本是 v0.7.84。升级步骤：装 3.11+ → 新建 venv → `pip install "helmopc[webui]"` → 用新解释器起服务（数据根不变）。

## 生产升级流水线（自托管）

`release build → CI 绿才推 tag → upgrade --wait-idle 0（优雅停活跃回合，healthcheck 后自动投续跑）→ post`。回滚门禁与应急恢复见 [RELEASE.md](RELEASE.md)。**修复重发一律切新版本号**，不在已发布的 tag 上重建（release 目录就是运行中的 current）。

## 升级前检查清单

- [ ] `helmopc-web backup run` 并 `backup verify`（见[备份与恢复](guides/backup-restore.md)）
- [ ] 读 CHANGELOG 对应版本的 **Changed / Removed / Deprecated** 段
- [ ] 外部脚本若依赖被改名的导入名 / 环境变量 / 端点，先切到新名
- [ ] 升级后 `helmopc-web doctor` + `/api/health` 的 `release` 段确认版本
