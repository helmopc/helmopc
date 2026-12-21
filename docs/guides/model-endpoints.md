# 接入模型端点

> 读者：新用户 / 高级用户 ｜ 前置：有端点的 `base_url`、模型名、`<your-api-key>`。
> 目标：让引擎连上你的模型（平台或 CLI），并能随时切换 / 校验。

## 平台：一步写入

```bash
# OpenAI 兼容端点（GLM /api/paas/v4、DeepSeek /v1、本地 vLLM …）——provider 按端点形态自动猜
helmopc-web init --force --base-url https://open.bigmodel.cn/api/paas/v4 --model glm-4.6 --api-key <your-api-key>
# Anthropic 形态端点（路径含 /anthropic 自动猜 provider: anthropic）
helmopc-web init --force --base-url https://open.bigmodel.cn/api/anthropic --model glm-5.4 --api-key <your-api-key>
```

`--force` 会重生成 API token（`var/server_token`）——旧 token 失效。只想改端点：编辑 `~/.helmopc-data/config.yaml` 的 `engines.helmopc` 段（段内注释给了两种写法），重启 `helmopc-web serve`。

**预期结果**：`helmopc-web doctor` 的 `endpoint:` 行不再是 `FAIL`；发首条消息得到回复。未配置时首条消息会被当场拒绝并给出同一句修法。

## 引擎 CLI：环境变量 / 向导 / Claude Code 网关

解析顺序：`$HELMOPC_HOME/config.json` → 环境变量（`HELMOPC_PROVIDER` / `HELMOPC_BASE_URL` / `HELMOPC_MODEL` / `HELMOPC_API_KEY`，或 Claude Code 的 `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN`）→ `~/.claude/settings.json` 的 `env` 块。交互式终端首次运行进引导向导；无头 `-p` 未配置即 exit 2。

## 档位别名（与 Claude Code 同一套）

Claude Code 用 `ANTHROPIC_DEFAULT_SONNET/OPUS/HAIKU/FABLE_MODEL` 把别名指到网关模型，HelmOPC 认同一套（单一真源 `helmopc/model_tiers.py`）：

```bash
helmopc-web models tiers        # 打印档位表与解析结果
```

会话属性「模型」可填 `sonnet` / `opus` / `haiku`；规划轮默认 `opus` 档（`plan.model_tier`）；轻量通道（自动标题 / 续跑判定）可「跟 Claude Code 的 haiku 档」切到小快档。聊天框底栏的**模型胶囊**列出档位模型 + 端点清单（`GET /v1/models`），选中即会话级覆盖、下一轮生效。

## GLM Coding Plan：额度剩余

端点落在 `open.bigmodel.cn` / `bigmodel.cn`（国内站）或 `api.z.ai`（海外站）时，平台把你识别为 **GLM Coding Plan** 用户：

- 侧栏底栏的「累计 tokens」每 30 秒与**额度剩余**轮换一屏——`5h 83% · 周 95% · 月 99%`（5 小时窗 / 周窗 / 月窗，只显示套餐实际有的窗；剩余 ≤20% 变黄、≤5% 变红；悬停显示各窗重置时刻并暂停轮换；点击进成本分析）。
- 成本分析页顶部有同数据的**额度条**（各窗剩余百分比 + 进度条 + 重置时刻；月窗是联网工具调用配额，按工具分项）。
- 数据来自智谱监控接口 `GET {站点}/api/monitor/usage/quota/limit`（与官方控制台同一接口），密钥只进请求头、不落盘不进响应；成功缓存 60 秒、无套餐 10 分钟、失败 2 分钟。非 Coding Plan 端点不出网，底栏与之前完全一致。

## 常见问题

- 端点返回 404：provider 形态猜错——显式 `--provider openai|anthropic`。
- 回合很慢：看 `doctor` 的端点连通与 `calls/` 日志里的耗时；`stall_timeout_s` 控制无输出多久判停。
- 想按任务用不同模型：属性面板「模型」是会话级；全局默认在 `engines.helmopc.model`。
