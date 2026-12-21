# 快速开始

> 读者：新用户 ｜ 前置：已按[安装指南](install.md)装好 `helmopc`（引擎）或 `helmopc[webui]`（平台），手里有一个模型端点的 `base_url` / 模型名 / `<your-api-key>`。
> 目标：**5–10 分钟**从零跑通一个最小完整示例。细节一律链接到深入章节，本页只留必要步骤。

## 路线 A：只用引擎 CLI（3 分钟）

**1 · 配置端点**（无头模式不进向导，用环境变量最省事）：

```bash
export HELMOPC_PROVIDER=openai
export HELMOPC_BASE_URL=https://open.bigmodel.cn/api/paas/v4    # 换成你的端点
export HELMOPC_MODEL=glm-4.6                                      # 换成端点上的模型名
export HELMOPC_API_KEY=<your-api-key>
```

> 已经在用 Claude Code 网关 / 订阅的话**不用这些**：`~/.claude/settings.json` 的 `env` 块（`ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN`）会被原样复用，装好 `claude` CLI（`npm i -g @anthropic-ai/claude-code`）即可；不想跳过权限确认就去掉 `--dangerously-skip-permissions`（无头模式下会快速失败而不是卡住）。

> GLM **Coding Plan**（按套餐计费，不是按量余额）账号请改用 Anthropic 形态端点：`HELMOPC_PROVIDER=anthropic`、`HELMOPC_BASE_URL=https://open.bigmodel.cn/api/anthropic`、`HELMOPC_MODEL=glm-5.4`。按量端点 `/api/paas/v4` 对这类账号会回 429「余额不足或无可用资源包」——引擎会**立刻**报错不重试（充值或换端点即可，不会干等）。

**2 · 跑第一个任务**（在任意一个你允许它读写的目录里）：

```bash
mkdir -p /tmp/helmopc-quickstart && cd /tmp/helmopc-quickstart
echo "HelmOPC 是一个人的 AI 团队平台。" > note.txt
helmopc -p --dangerously-skip-permissions "读 ./note.txt 并用一句话总结"
```

预期输出（stdout 人类可读文本，最后一行是答复；stderr 可能夹带 `httpx INFO ...` 请求日志，脚本取值请读 stdout 或用 `--output-format json`）：

```text
一句话总结：HelmOPC 是一个面向个人的 AI 团队平台。
```

（本页此例已在 v0.9.21 上按净室实跑验证：全新 `python:3.12-slim` 容器 + PyPI 真包，Anthropic 形态端点约 16 秒出答复；续会话 `--resume` 约 17 秒。）

**3 · 换成事件流给脚本消费**（Claude Code stream-json 方言）：

```bash
helmopc -p --verbose --output-format stream-json "把 note.txt 翻译成英文写到 note.en.txt" | head -5
```

预期输出（每行一个 JSON 事件：`system/init` → `assistant` 文本/工具块 → `result`）：

```text
{"type":"system","subtype":"init","session_id":"…","model":"glm-4.6",...}
{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"Read",...}]}}
{"type":"result","subtype":"success","result":"已写入 note.en.txt。","total_cost_usd":0.0...}
```

退出码 `0` = 正常；`2` = 未配置端点 / 参数错误；其它非零见[故障排查](../troubleshooting.md)。更多用法（续会话 `--resume <session-id>`、`--output-format json`、REPL `/help`）见[命令行参考](../reference/cli.md)。

## 路线 B：完整平台（7 分钟）

**1 · 初始化数据根 + 配置端点 + 起服务**：

```bash
helmopc-web init --force --base-url https://open.bigmodel.cn/api/paas/v4 --model glm-4.6 --api-key <your-api-key>
helmopc-web seed     # 可选：写入示例数据（2 分类 / 1 项目 / 3 示例任务），零模型调用
helmopc-web serve
```

预期：`init` 打印 `✓ 目录结构 / ✓ config.yaml / ✓ API token 已生成` 与「下一步」提示；`serve` 监听 `http://127.0.0.1:8792`（默认前台，日志打到终端）。

![首次打开：创建管理员账号](../assets/quickstart-create-admin.png)

**2 · 打开浏览器** `http://127.0.0.1:8792`：

1. 首次打开先**创建管理员账号**（密码 ≥ 8 位）——多用户体系，之后别人用不了你的任务。
2. 提示输入 token 时：`cat ~/.helmopc-data/var/server_token`（建号前本机回环 14 天内免 token；建号后走账号登录）。
3. 点左上 **新建任务**，输入：「列出当前工作区里的文件，并说明每个文件是做什么的」——全新工作区只有平台生成的宪法文件；跑了 `seed` 的话也可以直接问示例项目：「读示例项目的 artifacts/weekly-report.md，用一句话总结」。
4. 等回复结束（右侧「工作区」面板能看文件；回复里的产物会出现在「产物」区，可预览 / 导出 / 分享）。

![从创建账号到第一条回复（录屏）](../assets/quickstart-first-run.gif)

**3 · 用首页与定时**（可选，30 秒）：

- 左栏「首页」是可自定义的看板：待确认（各任务等你拍板的事）、最近任务、定时任务、成本等 widget 可拖拽排序。

![装了示例数据的首页](../assets/quickstart-home-seeded.png)

- 任务头部的「唤醒」可以给任务定时投递消息（例如每天 9:00 巡检）；到了点它会自己在该任务里发起一轮。

**4 · 验证平台确实在跑**：

```bash
curl -s http://127.0.0.1:8792/api/health | head -c 120
# {"release":{"version":"v0.9.21","source":"pip"},"claude_bin":...
```

## 接下来

- 按任务查用法：[使用手册](../guides/)（接入模型端点、定时唤醒、数字员工、产物导出与分享、多用户、备份恢复…）
- 遇到问题：[故障排查](../troubleshooting.md) · [FAQ](../faq.md)
- 想改它：[开发环境搭建](../contributing/development.md) · [架构](../ARCHITECTURE.md)
