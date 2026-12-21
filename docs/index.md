# HelmOPC 文档

> 一句话：**一个人，一支 AI 团队**——`helmopc` 引擎跑 agent 回合，`helmopc-web` 平台管多任务 / 定时 / 产物 / 数字员工，桌面版一键装。
> 中文为主；英文版见根目录 [README.md](../README.md)（详细文档暂为中文）。发现问题请用 Issue 模板「文档问题」。

## 从这里开始

- **[安装指南](getting-started/install.md)** — Linux / macOS / Windows / Docker / 桌面版；验证与卸载
- **[快速开始](getting-started/quickstart.md)** — 5–10 分钟跑通第一个任务（引擎 CLI 或完整平台）

## 使用手册（按任务）

| 我想… | 看这篇 |
|---|---|
| 跑好第一个任务（规划卡 / 追问 / 插话 / 停止） | [第一个任务](guides/first-task.md) |
| 接入或更换模型端点、用档位别名 | [接入模型端点](guides/model-endpoints.md) |
| 让任务定时自己跑 | [定时唤醒](guides/scheduled-wakes.md) |
| 按名派活给数字员工 | [数字员工](guides/digital-workers.md) |
| 导出 md / html / docx 并分享 | [产物导出与分享](guides/artifacts-sharing.md) |
| 加人、分权限 | [多用户与权限](guides/multi-user.md) |
| 装桌面版 | [桌面版](guides/desktop.md) |
| 备份 / 验证 / 恢复 | [备份与恢复](guides/backup-restore.md) |

## 参考

- [命令行参考](reference/cli.md)（由 `--help` 生成）· [HTTP API 参考](reference/api.md)（由 OpenAPI 生成）· [配置参考](reference/config.md)（键 / 类型 / 默认值，由代码生成）+ [CONFIG.md](CONFIG.md)（分段语义与示例）
- [FAQ](faq.md) · [故障排查](troubleshooting.md) · [迁移指南](migration.md) · [术语表](glossary.md)
- [PROTOCOL.md](PROTOCOL.md)（事件方言契约）· [compat.md](compat.md)（兼容矩阵）· [KNOWN-ISSUES.md](KNOWN-ISSUES.md)

## 架构与扩展

- [ARCHITECTURE.md](ARCHITECTURE.md) + [adr/](adr/)（架构决策记录）
- [EXTENDING.md](EXTENDING.md) — 加工具 / provider / 引擎 / skill / 端点 / 角色档案

## 贡献与维护

- [CONTRIBUTING.md](../CONTRIBUTING.md) · [开发环境搭建](contributing/development.md) · [测试指南](contributing/testing.md)
- [RELEASE.md](RELEASE.md)（发布流程）· [ATTACK_SURFACE.md](ATTACK_SURFACE.md)（安全面）· [SECURITY.md](../SECURITY.md) · [SUPPORT.md](../SUPPORT.md)
- [CHANGELOG.md](../CHANGELOG.md)（自 0.9.17 起按 Added / Changed / Deprecated / Removed / Fixed / Security 分类）· [ROADMAP.md](../ROADMAP.md)

## 文档维护约定

- 文档与代码同仓、随 PR 评审；功能变更的 PR **必须**同步文档（模板里有勾选项）。
- 生成页（`reference/cli.md`、`api.md`、`config.md`）勿手改：`python scripts/gen_docs_*.py`，CI 校验漂移。
- 每个发布周期巡检一遍时效（截图、示例、死链）；Markdown 过 markdownlint，死链过 lychee。
