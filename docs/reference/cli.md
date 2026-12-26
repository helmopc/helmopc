<!-- 本文件由 scripts/gen_docs_cli.py 从 --help 生成，勿手改；CI 校验漂移 -->
# 命令行参考

> 读者：新用户 / 高级用户 ｜ 前置：已按[安装指南](../getting-started/install.md)装好 `helmopc`。
> 每个命令的参数以本页为准（由 `--help` 原文生成）；退出码：`0` 正常、非 `0` 见各命令说明与[故障排查](../troubleshooting.md)。

## `helmopc`

引擎 CLI：一次性运行 / 无头事件流 / 交互式 REPL（别名 `helm`、`opc`）

<!-- gen:helmopc rc=0 -->
```text
usage: helmopc [-h] [-p] [--output-format {text,stream-json,json}] [--verbose]
               [--model MODEL] [--effort EFFORT] [--variant EFFORT]
               [--max-turns MAX_TURNS] [--session-id SESSION_ID]
               [--resume RESUME_ID] [--fork] [--dangerously-skip-permissions]
               [--yolo]
               [--permission-mode {default,acceptEdits,plan,bypassPermissions}]
               [--disallowedTools DISALLOWED_TOOLS]
               [--append-system-prompt APPEND_SYSTEM_PROMPT] [--no-compact]
               [--grind] [--budget-minutes BUDGET_MINUTES]
               [--task-timeout SECONDS] [--no-plan] [--protocol {v1,v2}]
               [--version]
               [prompt]

positional arguments:
  prompt

options:
  -h, --help            show this help message and exit
  -p, --print           无头单轮模式（非交互）
  --output-format {text,stream-json,json}
  --verbose             stream-json 下逐 delta 外发 stream_event（与 claude CLI 同语义）
  --model MODEL         模型名，或 Claude Code 档位别名（sonnet/opus/haiku/fable…）
  --effort EFFORT
  --variant EFFORT
  --max-turns MAX_TURNS
  --session-id SESSION_ID
                        以指定 id 开新会话（transcript 已存在则报 already in use）
  --resume RESUME_ID    续会话
  --fork                配合 --resume：复制到新会话 id
  --dangerously-skip-permissions
  --yolo                --dangerously-skip-permissions 别名
  --permission-mode {default,acceptEdits,plan,bypassPermissions}
  --disallowedTools DISALLOWED_TOOLS
                        工具黑名单（可重复传多名；claude CLI 同名同义）——内建/MCP
                        工具面不注入、延迟索引不广告、物化即拒，调用时权限 deny 兜底（bypass 不豁免）
  --append-system-prompt APPEND_SYSTEM_PROMPT
  --no-compact          禁用内置上下文压缩
  --grind               死磕模式：纯文本收工前过完工自检（产物核对+预算告知），未过自动续战；配 --budget-minutes
                        告知剩余时间
  --budget-minutes BUDGET_MINUTES
                        任务总预算（分钟），死磕模式用于剩余时间告知
  --task-timeout SECONDS
                        Task 子代理单次超时（秒；0 = 不限，也是缺省——非正常结束自动续跑；环境变量
                        HELMOPC_TASK_TIMEOUT_S 同义，本旗标优先）。单次调用可用 Task 的
                        timeout_s 入参调小；要更长在这里调高
  --no-plan             禁用并行拆分调度（接到任务不评估拆分，直跑）
  --protocol {v1,v2}    事件流协议版本（P2-3：v2=增量事件+双发桥；默认 v1 旧宿主零感知）
  --version             show program's version number and exit
```

## `helmopc-web`

平台 webui：serve / upgrade / release / token / ops 等子命令（别名 `helm-web`、`opc-web`）

<!-- gen:helmopc-web rc=0 -->
```text
usage: cli.py [-h]
              {serve,doctor,engines,scan,backfill-costs,subtask,schedule,sched,r,res,verify,release,upgrade,rollback,backup,seed,init,token,models,kill-all,kill-all-clear,policy-check,vault,audit}
              ...

positional arguments:
  {serve,doctor,engines,scan,backfill-costs,subtask,schedule,sched,r,res,verify,release,upgrade,rollback,backup,seed,init,token,models,kill-all,kill-all-clear,policy-check,vault,audit}
    serve               启动 API 服务
    doctor              环境自检
    engines             引擎清单与状态（bin/version/能力位）
    scan                重扫全部会话产物
    backfill-costs      回填历史 turns.models_json（var/logs/calls）
    subtask             会话内子任务（rev10：turn 自动分类打标）
    schedule (sched)    定时调度：到点向会话自动投递消息（冷却/重考/到期巡检）
    r (res)             外部资源 CLI（ocr/vlm/search/fetch/sms/mail/captcha/ping）
    verify              凭证资产巡检：验证 URL 回访 + 到期预警
    release             发布管理（R7：build/versions/status/gc）
    upgrade             升级到指定版本（含自动回滚）
    rollback            回滚到指定版本
    backup              数据备份（R8：run/list/verify/restore）
    seed                写入示例数据（2 分类 / 1 项目 / 3 示例任务 + 暂停态定时任务；零模型调用）
    init                初始化数据根（新用户第一步）
    token               API token 管理（W0）
    models              模型档位诊断（Claude Code 的 fable/opus/sonnet/haiku 档怎么映射）
    kill-all            全局熔断：停全部活跃 turn+暂停调度（W6.4）
    kill-all-clear      解除全局熔断（删标记+解锁 kill 锁定的会话）
    policy-check        策略钩子执行体：stdin 传 {tool_name,tool_input}，exit 2=block（W1
                        执行点 A 物化用）
    vault               保险库（W3.1：AES-GCM 加密）
    audit               审计账本（W6.1：哈希链+日锚点）

options:
  -h, --help            show this help message and exit
```

## 常用示例

```bash
# 一次性运行（人类可读输出）
helmopc -p "把当前目录的 README 翻译成英文" --output-format text

# 无头事件流（Claude Code stream-json 方言，供 supervisor 消费）
helmopc -p "跑测试并汇总失败" --output-format stream-json --verbose

# 续上一个会话（会话 id 见输出或 ~/.helmopc-data/sessions/）
helmopc -p "继续" --resume <session-id>

# 起平台 webui（默认 http://127.0.0.1:8792）
helmopc-web serve
```

占位符统一用 `<...>` 尖括号：`<session-id>`、`<your-api-key>`；替换后再执行。
