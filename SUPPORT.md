# 获取帮助 / Support

> 读者：所有使用者 ｜ 这里只说「去哪儿问、怎么问、多久有回音」；怎么装、怎么用请看 [docs/index.md](docs/index.md)。

## 先自查（多数问题 5 分钟内能解决）

- 安装 / 启动报错 → [故障排查](docs/troubleshooting.md)（按「现象 → 可能原因 → 解决办法」组织）
- 概念不清（turn / 引擎 / 平台 / 数字员工 / 规划轮…）→ [术语表](docs/glossary.md)
- 「这个数为什么这样 / 功能怎么用」→ [FAQ](docs/faq.md) 与 [使用手册](docs/guides/)

## 提 Issue（首选渠道）

到 [github.com/helmopc/helmopc/issues](https://github.com/helmopc/helmopc/issues) 新建，选对应模板：

| 模板 | 用于 | 必填信息 |
|---|---|---|
| Bug report | 行为与文档 / 预期不符 | 版本（`helmopc --version`、`/api/health` 的 `release`）、复现步骤、期望 vs 实际、日志（`~/.helmopc-data/logs/`，**先脱敏**） |
| Feature request | 新能力 / 改进 | 使用场景、现状为什么不够、期望形态 |
| 文档问题 | 错别字 / 死链 / 示例跑不通 / 缺页 | 页面路径、原文片段、你按文档实际看到的 |

写得好 = 回得快：一份**最小复现**胜过十段描述；日志里的 token、密钥、个人域名请替换成 `<redacted>`。

## 安全漏洞（不要发公开 Issue）

见 [SECURITY.md](SECURITY.md)：私下报告渠道、支持版本范围、设计边界。

## 讨论与社区

- 设计取舍与路线：[ROADMAP.md](ROADMAP.md)、[docs/architecture/](docs/ARCHITECTURE.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- 官网与演示：[helmopc.com](https://helmopc.com)

## 响应时限（目标，非承诺）

| 类型 | 首次响应 | 说明 |
|---|---|---|
| 安全报告 | 3 天内确认收到 | 修复按严重度排期，披露前协调 |
| Bug（有最小复现） | 7 天内分诊 | 进入下个 patch 版本或给出绕法 |
| 文档问题 | 7 天内 | 通常随下个版本合并 |
| 功能建议 | 不保证 | 先进 ROADMAP 讨论 |

## 贡献

修一个文档错字也算贡献：见 [CONTRIBUTING.md](CONTRIBUTING.md)。
