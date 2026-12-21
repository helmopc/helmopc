<!-- 本文件由 scripts/gen_docs_config.py 从 Config 代码默认值生成，勿手改；CI 校验漂移 -->
# 配置参考（键 / 类型 / 默认值）

> 读者：高级用户 / 运维 ｜ 前置：知道配置文件位置——`$HELMOPC_WEBUI_HOME/config.yaml`（默认 `~/.helmopc-data/config.yaml`），环境变量 `HELMOPC_*` 覆盖见各键说明。

本页由代码默认值生成，保证键名 / 类型 / 默认值零漂移；**每段的语义、可选范围与示例**见 [CONFIG.md](../CONFIG.md) 的分段表。默认值 `None` 表示「跟随自动探测 / 不启用」；含密钥的键一律留空，请通过环境变量或保险库注入，不要写进版本库。

## `claude`

| 键 | 类型 | 默认值 |
|---|---|---|
| `claude.effort` | str | `'high'` |
| `claude.model` | NoneType | `None` |
| `claude.claude_bin` | NoneType | `None` |

## `engines`

| 键 | 类型 | 默认值 |
|---|---|---|
| `engines.default` | str | `'claude'` |
| `engines.opencode_provider` | str | `'zai'` |
| `engines.no_compact` | NoneType | `None` |

## `engines.claude`

| 键 | 类型 | 默认值 |
|---|---|---|
| `engines.claude.bin` | NoneType | `None` |
| `engines.claude.model` | NoneType | `None` |
| `engines.claude.provider` | NoneType | `None` |
| `engines.claude.enabled` | bool | `True` |
| `engines.claude.extra_args` | list | `[]` |
| `engines.claude.base_url` | NoneType | `None` |
| `engines.claude.api_key` | NoneType | `None` |
| `engines.claude.task_timeout_s` | NoneType | `None` |

## `engines.opencode`

| 键 | 类型 | 默认值 |
|---|---|---|
| `engines.opencode.bin` | NoneType | `None` |
| `engines.opencode.model` | NoneType | `None` |
| `engines.opencode.provider` | NoneType | `None` |
| `engines.opencode.enabled` | bool | `True` |
| `engines.opencode.extra_args` | list | `[]` |
| `engines.opencode.base_url` | NoneType | `None` |
| `engines.opencode.api_key` | NoneType | `None` |
| `engines.opencode.task_timeout_s` | NoneType | `None` |

## `engines.helmopc`

| 键 | 类型 | 默认值 |
|---|---|---|
| `engines.helmopc.bin` | NoneType | `None` |
| `engines.helmopc.model` | NoneType | `None` |
| `engines.helmopc.provider` | NoneType | `None` |
| `engines.helmopc.enabled` | bool | `True` |
| `engines.helmopc.extra_args` | list | `[]` |
| `engines.helmopc.base_url` | NoneType | `None` |
| `engines.helmopc.api_key` | NoneType | `None` |
| `engines.helmopc.task_timeout_s` | NoneType | `None` |

## `run`

| 键 | 类型 | 默认值 |
|---|---|---|
| `run.max_concurrent_turns` | int | `3` |
| `run.replay_max_events` | int | `200` |
| `run.events_retain_days` | int | `7` |
| `run.done_job_retain_days` | int | `90` |

## `server`

| 键 | 类型 | 默认值 |
|---|---|---|
| `server.host` | str | `'127.0.0.1'` |
| `server.port` | int | `8792` |
| `server.token` | str | `''` |
| `server.admin_token` | str | `''` |
| `server.extra_hosts` | list | `[]` |
| `server.token_grace_until` | float | `0.0` |
| `server.frontend_dist` | NoneType | `None` |

## `mcp`

| 键 | 类型 | 默认值 |
|---|---|---|
| `mcp.servers` | dict | `{}` |

## `titlegen`

| 键 | 类型 | 默认值 |
|---|---|---|
| `titlegen.enabled` | bool | `True` |
| `titlegen.api_base` | str | `'https://ark.cn-beijing.volces.com/api/v3'` |
| `titlegen.api_key` | str | `''` |
| `titlegen.model` | str | `'doubao-seed-2-0-mini-260428'` |
| `titlegen.protocol` | str | `''` |

## `resources`

| 键 | 类型 | 默认值 |
|---|---|---|
| `resources.ocr_url` | str | `'http://127.0.0.1:8686'` |
| `resources.sandbox_url` | str | `'http://127.0.0.1:21111'` |
| `resources.sandbox_api_key` | str | `''` |
| `resources.cdp_url` | str | `'http://127.0.0.1:21111/cdp'` |
| `resources.proxy` | str | `''` |
| `resources.sms_url` | str | `''` |
| `resources.sms_token` | str | `''` |
| `resources.sms_phone` | str | `''` |
| `resources.mail_imap` | str | `'imap.126.com:993'` |
| `resources.mail_smtp` | str | `'smtp.126.com:465'` |
| `resources.mail_user` | str | `''` |
| `resources.mail_auth_code` | str | `''` |
| `resources.mailboxes` | list | `[]` |
| `resources.vlm_api_base` | str | `''` |
| `resources.vlm_api_key` | str | `''` |
| `resources.vlm_model` | str | `'doubao-seed-2-1-turbo-260628'` |
| `resources.twocaptcha_key` | str | `''` |
| `resources.bocha_key` | str | `''` |
| `resources.zhipu_key` | str | `''` |
| `resources.bocha_base` | str | `'https://api.bochaai.com'` |
| `resources.zhipu_base` | str | `'https://open.bigmodel.cn/api/paas/v4/web_search'` |
| `resources.zhipu_engine` | str | `'search_pro'` |
| `resources.deepseek_search_base` | str | `'https://api.deepseek.com'` |
| `resources.kimi_search_base` | str | `'https://api.moonshot.cn'` |
| `resources.tavily_base` | str | `'https://api.tavily.com'` |
| `resources.scraperapi_base` | str | `'https://api.scraperapi.com'` |
| `resources.adb_addr` | str | `''` |
| `resources.textr_email` | str | `''` |
| `resources.textr_password` | str | `''` |
| `resources.custom_services` | list | `[]` |

## `share`

| 键 | 类型 | 默认值 |
|---|---|---|
| `share.base_url` | str | `''` |

## `notify`

| 键 | 类型 | 默认值 |
|---|---|---|
| `notify.provider` | str | `''` |
| `notify.bark_url` | str | `''` |
| `notify.serverchan_key` | str | `''` |
| `notify.telegram_bot_token` | str | `''` |
| `notify.telegram_chat_id` | str | `''` |
| `notify.events` | dict | `{'on_error': True, 'on_scheduled': True, 'on_turn_done': False}` |

## `channels`

| 键 | 类型 | 默认值 |
|---|---|---|
| `channels.telegram_enabled` | bool | `False` |
| `channels.telegram_allow` | list | `[]` |

## `pricing`

| 键 | 类型 | 默认值 |
|---|---|---|
| `pricing.api` | dict | `{}` |
| `pricing.plan_credits` | dict | `{}` |
| `pricing.usd_cny` | float | `0.0` |

## `security`

| 键 | 类型 | 默认值 |
|---|---|---|
| `security.hard_blocklist_l0` | list | `[]` |
| `security.l0_extra_cmd_names` | list | `[]` |
| `security.net_cmds` | list | `['curl', 'wget']` |
| `security.glob_warn_patterns` | list | `[]` |
| `security.sensitive_path_patterns` | list | `[]` |
| `security.sensitive_abs_paths` | list | `[]` |
| `security.canary_enabled` | bool | `True` |
| `security.irreversible_tools` | list | `['mail', 'sms', 'wechat', 'pay', 'account_write', 'browser_export']` |
| `security.egress_allow` | list | `['api.anthropic.com', 'api.bochaai.com', 'open.bigmodel.cn', 'registry.npmjs.…` |
| `security.egress_mode` | str | `'enforce'` |
| `security.egress_on_deny` | str | `'ask'` |
| `security.egress_ask_wait_s` | int | `120` |
| `security.egress_grant_ttl_s` | int | `7200` |
| `security.ssrf_deny_hosts` | list | `['llm-gw.internal']` |
| `security.approval_ttl_s` | int | `600` |
| `security.approval_enforce` | str | `'enforce'` |
| `security.sandbox` | str | `'off'` |
| `security.egress_proxy_port` | int | `0` |
| `security.codemode_enabled` | bool | `False` |
| `security.lsp_enabled` | bool | `False` |
| `security.shared_readonly` | list | `[]` |
| `security.resource_bridges` | list | `[]` |
| `security.off_tier_mcp_disallow` | list | `['mcp__sandbox__sandbox_execute_*', 'mcp__sandbox__sandbox_file_operations', …` |

## `plan`

| 键 | 类型 | 默认值 |
|---|---|---|
| `plan.default_mode` | int | `2` |
| `plan.model_tier` | str | `'strong'` |

## 改配置的三种方式

1. 配置文件：`$HELMOPC_WEBUI_HOME/config.yaml`（YAML，键路径用点分层级写嵌套），改后重启 webui 生效。
2. 环境变量：`HELMOPC_<SECTION>_<KEY>`（见 [CONFIG.md](../CONFIG.md) 的环境变量表）。
3. 管理面「设置」页（仅 admin）：改的是运行时值，部分键仍需重启。
