# 备份与恢复

> 读者：运维 / 高级用户 ｜ 前置：平台已运行一段时间，知道数据根在哪。
> 目标：定期备份、能验证备份完整、必要时恢复。

## 备份什么

数据根 `~/.helmopc-data`：主库 `var/helmopc.db`（消息 / 回合 / 产物索引 / 用户 / 审批 / 审计）、`config.yaml`、`vault.enc`（保险库）、`profiles/`、`skills/`、`workspace/`（可选，体积大）。引擎数据 `~/.helmopc/sessions/`（transcript）不在平台备份里——需要的话单独打包。

## 命令

```bash
helmopc-web backup run            # 执行备份（落 <数据根>/var/backups/<日期>/）
helmopc-web backup list           # 列出备份
helmopc-web backup verify         # 验证最近备份完整性（关键文件清单 + 哈希）
helmopc-web backup restore <date> # 恢复（危险：会覆盖现有数据根，先停服务）
```

**预期结果**：`verify` 输出 `PASS`；`list` 看到按日期命名的目录；恢复后 `helmopc-web doctor` 正常、任务列表与恢复点一致。

## 建议节奏

- 每日 `backup run` + `verify`（可挂成系统定时器）；保留最近 N 份。
- 升级前必跑一次（流水线会自动备份主库：`db-pre-<tag>.db`，保留 3 份）。
- 保险库密钥（`.vault_key`）与备份分开存放；丢了密钥 `vault.enc` 不可恢复。

## 恢复流程

1. 停服务（`systemctl stop helmopc` 或结束 `serve`）。
2. 把当前数据根挪到一旁（不要删）。
3. `helmopc-web backup restore <date>`；`doctor`；起服务。
4. 校验：任务数、最近回合、产物预览、`/api/health`。
