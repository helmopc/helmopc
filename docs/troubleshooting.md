# 故障排查（Troubleshooting）

> 读者：新用户 / 高级用户 / 运维 ｜ 前置：已按[安装指南](getting-started/install.md)安装；知道数据根在哪（`~/.helmopc-data`）。
> 格式：**现象 → 可能原因 → 解决办法**。日志位置与诊断命令见文末。

## 安装 / 启动

**`python3 -m venv` 报 `ensurepip is not available`**
→ Debian/Ubuntu 系统 Python 不带 ensurepip。
→ `sudo apt install python3-venv`（Ubuntu 24.04 包名 `python3.12-venv`），再建 venv。

**`pip install helmopc` 报 `No matching distribution`**
→ Python 版本低于 3.11（v0.7.85 起 requires-python ≥3.11）。
→ `python3 --version` 确认；用 3.11+（已验证 3.11/3.12/3.13/3.14）。

**`helmopc-web serve` 立刻退出，提示 serve.lock / 已有实例**
→ 同一数据根只允许一个 serve 进程（防双写）。
→ `ss -ltnp | grep 8792` 找到旧进程停掉；若确认没有实例却残留锁，删 `<数据根>/var/run/serve.lock`（先 `ps` 确认无 `helmopc-web serve`）。

**端口 8792 被占用**
→ 其它程序占用。
→ 改 `config.yaml` 的 `server.port`，或 `ss -ltnp | grep 8792` 找到占用者。

**`doctor` 的 `endpoint: FAIL 未配置模型端点`**
→ `engines.helmopc` 段没填 provider/model/base_url/api_key。
→ `helmopc-web init --force --base-url <端点> --model <模型> --api-key <your-api-key>`（会重生成 token）或手填 `config.yaml` 后重启。首条消息也会被当场拒绝并给同一句提示（提示里的 `loadn-web` 即 `helmopc-web`，旧名别名保留到 v1.0）。

**浏览器打开是空白 / 旧版本页面**
→ 前端产物未构建（源码安装）或浏览器缓存。
→ 源码安装需 `(cd ui && npm ci && npm run build)`；页面顶部出现「平台已更新 · 点击刷新」时点它。

## 访问与登录

**远程访问返回 403**
→ `server.host` 仍是 `127.0.0.1`（只听回环），或请求没带 token。
→ 改 `server.host: 0.0.0.0` 重启；请求带 `Authorization: Bearer $(cat ~/.helmopc-data/var/server_token)`。公网暴露请放到反向代理（TLS）后面。

**打开页面先要「创建管理员账号」**
→ 这是多用户体系的首装门（机生 token 14 天宽限期后强制；建号即刻结束宽限）。
→ 创建（密码 ≥ 8 位）；已有任务数据自动归并到该账号。

**token 输了还提示要 token**
→ `helmopc-web init --force` 会重生成 token，旧值失效。
→ `cat <数据根>/var/server_token` 取新值；`helmopc-web token show | rotate` 管理。

**任务列表里某个任务「一直不跑」**
→ 它的定时唤醒被 **等待裁决门** 暂停了：agent 回复以【等待用户裁决】收尾时，平台自动暂停该任务的唤醒，直到你回话。
→ 在该任务里回一句，或在首页「待确认」逐项答复（答复会作为消息送回任务并恢复唤醒）；也可到定时任务页手动恢复。

## 运行中的任务

**回合（turn）卡住很久没输出**
→ 模型端点慢 / 子进程挂起 / 工具等待输入。
→ 默认有 stall 超时（`stall_timeout_s`）会自动判停；任务头「停止」可手动停；`helmopc-web doctor` 看端点连通；日志 `<数据根>/var/logs/`。

**平台重启 / 升级后任务停了**
→ 升级用 `--wait-idle 0` 会优雅停活跃回合；平台在 healthcheck 后自动给被停的回合投「续跑」（发起升级的会话除外）。
→ 任务里会看到一条「平台续跑」消息接着跑；没续上的点「继续」即可。排障口径见 [RELEASE.md](RELEASE.md#应急恢复l3current-venv-坏了)。

**agent 说访问不了某个网站 / `curl` 被拦**
→ 出口白名单 `security.egress_mode: enforce` 在工作。
→ 界面会弹审批卡（批准即放行）；把常用域加进 `security.egress_allow`，或改 `warn`（只记录）。

**密码管理器把 token / 密码填进搜索框**
→ v0.9.12 已修（诱饵登录表单 + 只读直到点进）。仍出现请清掉该站点的自动填充条目并刷新。

**手机上消息列表能左右滑（横向溢出）**
→ v0.9.10（长路径）与 v0.9.15（宽表格）已修。仍出现请截图 + 机型 / 浏览器提 Issue（模板：Bug report）。

## 平台行为

**回复末尾没有【等待用户裁决】的问题没进「待确认」**
→ v0.9.16 起两类都会入账：标准标记（允许加粗 / 引用 / 列表前缀）与无标记的结尾提问（兜底识别，条目注明来源）。
→ 仍漏的提 Issue 附该回复末段原文；可随时在账本「忽略」误识别项。

**定时任务每天把我顶到列表最上**
→ 唤醒回合也是「最近动作」。
→ 给该任务右键 → 勾「定时唤醒不置顶」；或把它放进「定时任务」分类（移入即自动开）。

**分享页 mermaid 图不渲染**
→ 服务端预渲染需要本机 `chromium|chrome`；缺失时回退客户端脚本，客户端再被拦就只剩代码块。
→ 装 chromium 并重启；或接受代码块形态。

**产物 / 文件树上传后不显示**
→ v0.9.11 起上传即失效树缓存。仍不显示点「刷新」。

## 桌面版

**Release 页没有 dmg / msi**
→ 桌面资产链（rootfs / windows / macos 三 job）偶发失败；v0.9.11 起连续版本首跑即过。
→ 看该 tag 的 GitHub Actions `desktop` run；下一版本会补齐（已发布版本不回补）。

**macOS 上应用起不来（虚拟机不执行）**
→ macOS 27.2.1 + vfkit 0.6.4 上 guest 内核不执行（已知阻塞，另开一轮处理）。
→ 暂用 pip 安装 + 浏览器访问；关注 KNOWN-ISSUES。

## 日志与诊断命令

| 要看什么 | 在哪 |
|---|---|
| 平台运行日志 | `<数据根>/var/logs/`（含 `calls/` 模型调用日志）；systemd 部署：`journalctl -u helmopc -n 200` |
| 引擎回合日志 | `~/.helmopc/sessions/<session-id>/`（transcript、stdout/stderr） |
| 自检 | `helmopc-web doctor` |
| 运行态 | `curl -s http://127.0.0.1:8792/api/health -H "Authorization: Bearer <token>"`（版本 / sha / 引擎 / 磁盘） |
| 升级与回滚 | `helmopc-ops release status`、`helmopc-web upgrade --help`、`helmopc-web rollback --help` |
| 审计 | 管理面「安全」页（哈希链校验）或 `helmopc-web audit --help` |

提交 Issue 时附：`helmopc --version`、`/api/health` 的 `release` 段、复现步骤、**脱敏后**的相关日志片段。
