<!-- 本文件由 scripts/gen_docs_api.py 从 openapi() 生成，勿手改；CI 校验漂移 -->
# HTTP API 参考

> 读者：高级用户 / 集成方 ｜ 前置：平台 webui 已启动（`helmopc-web serve`），默认 `http://127.0.0.1:8792`。
> 本页由 OpenAPI 导出（端点集与 `tests/contract/test_api_surface.py` 快照同源）；参数/返回体细节看各端点的 `GET /docs`（Swagger UI，token 通道）或源码 docstring。

## 认证

- **token 通道**：请求头 `Authorization: Bearer <server-token>`（兼容 `X-Helmopc-Token` / 旧名 `X-Loadn-Token`；SSE 可用 `?token=`）。token 是超级用户通道（绕过属主，CLI / 存量部署语义）。
- **cookie 会话通道**：`POST /api/auth/login` 后的 httpOnly cookie（`/api/auth/*`）；admin / user 两角色，普通用户只见自己拥有的资源（会话 / 项目 / 产物 / 定时 / Webhook / 记忆 / 待确认等），越权一律 404 不暴露存在性。
- **宽限期**：机生 token 后 14 天内匿名可访问（仅当尚未建账号）；建首个 admin 账号即结束。
- **写面的不可逆动作**（邮件 / 短信 / 支付 / 凭证写入等）走审批：`/api/admin/approvals` + 一次性确认码。

## 端点表

| 方法 | 路径 | 面 | 说明 |
|---|---|---|---|
| GET | `/api/activity` | 普通面（登录即可；按属主隔离） | Activity |
| GET | `/api/admin/approvals` | 管理面（admin） | Approvals Overview |
| POST | `/api/admin/approvals/sweep` | 管理面（admin） | Approvals Sweep |
| POST | `/api/admin/archive/cold` | 管理面（admin） | Archive Cold Messages |
| GET | `/api/admin/audit` | 管理面（admin） | Audit Feed |
| POST | `/api/admin/audit/export` | 管理面（admin） | Audit Export |
| POST | `/api/admin/audit/verify` | 管理面（admin） | Audit Verify |
| GET | `/api/admin/channels` | 管理面（admin） | Channels Overview |
| PUT | `/api/admin/channels` | 管理面（admin） | Channels Put |
| PUT | `/api/admin/channels/bindings/{chat_id}` | 管理面（admin） | Set Binding Owner |
| GET | `/api/admin/channels/probe` | 管理面（admin） | Channels Probe |
| PUT | `/api/admin/channels/token` | 管理面（admin） | Channels Token |
| POST | `/api/admin/cleanup/orphans` | 管理面（admin） | Cleanup Orphans |
| POST | `/api/admin/confirmations/backfill` | 管理面（admin） | Admin Backfill |
| GET | `/api/admin/egress` | 管理面（admin） | Egress Recent |
| DELETE | `/api/admin/egress/allow` | 管理面（admin） | Egress Remove Host |
| POST | `/api/admin/egress/allow` | 管理面（admin） | Egress Allow Host |
| POST | `/api/admin/egress/grant/revoke` | 管理面（admin） | Egress Revoke Grant |
| PUT | `/api/admin/egress/policy` | 管理面（admin） | Egress Put Policy |
| POST | `/api/admin/kill-all` | 管理面（admin） | Kill All |
| POST | `/api/admin/kill-all/clear` | 管理面（admin） | Kill All Clear |
| POST | `/api/admin/maintenance` | 管理面（admin） | Run Maintenance Now |
| GET | `/api/admin/resources` | 管理面（admin） | Resources Overview |
| DELETE | `/api/admin/resources/custom` | 管理面（admin） | Resources Delete Custom |
| POST | `/api/admin/resources/custom` | 管理面（admin） | Resources Upsert Custom |
| GET | `/api/admin/resources/history` | 管理面（admin） | Resources History |
| POST | `/api/admin/resources/secret` | 管理面（admin） | Resources Set Secret |
| POST | `/api/admin/resources/service` | 管理面（admin） | Resources Set Service |
| POST | `/api/admin/resources/test` | 管理面（admin） | Resources Test |
| GET | `/api/admin/security` | 管理面（admin） | Security Posture |
| PUT | `/api/admin/security/ops` | 管理面（admin） | Put Security Ops |
| GET | `/api/admin/storage/overview` | 管理面（admin） | Storage Overview |
| GET | `/api/admin/system` | 管理面（admin） | System Overview |
| POST | `/api/admin/system/backup` | 管理面（admin） | System Backup Run |
| POST | `/api/admin/system/backup/verify` | 管理面（admin） | System Backup Verify |
| GET | `/api/admin/target-policy` | 管理面（admin） | List Policies |
| POST | `/api/admin/target-policy` | 管理面（admin） | Add Policy |
| POST | `/api/admin/target-policy/from-approval/{aid}` | 管理面（admin） | From Approval |
| DELETE | `/api/admin/target-policy/{pid}` | 管理面（admin） | Delete Policy |
| PATCH | `/api/admin/target-policy/{pid}` | 管理面（admin） | Patch Policy |
| GET | `/api/admin/tasks` | 管理面（admin） | Tasks Overview |
| POST | `/api/admin/tasks/size-rescan` | 管理面（admin） | Tasks Size Rescan |
| GET | `/api/admin/vault` | 管理面（admin） | Vault Overview |
| POST | `/api/admin/vault/entry` | 管理面（admin） | Vault Put Entry |
| DELETE | `/api/admin/vault/entry/{platform}` | 管理面（admin） | Vault Delete Entry |
| DELETE | `/api/admin/vault/{platform}` | 管理面（admin） | Vault Delete |
| GET | `/api/admin/vault/{platform}` | 管理面（admin） | Vault Entry |
| PUT | `/api/admin/vault/{platform}` | 管理面（admin） | Vault Put |
| POST | `/api/approvals/consume` | 普通面（登录即可；按属主隔离） | Consume Approval |
| GET | `/api/approvals/{aid}` | 普通面（登录即可；按属主隔离） | Approval Status |
| POST | `/api/approvals/{aid}/decide` | 普通面（登录即可；按属主隔离） | Decide Approval |
| PATCH | `/api/artifacts/{aid}` | 普通面（登录即可；按属主隔离） | Patch Artifact |
| GET | `/api/artifacts/{aid}/download` | 普通面（登录即可；按属主隔离） | Download Artifact |
| GET | `/api/artifacts/{aid}/preview` | 普通面（登录即可；按属主隔离） | Preview Artifact |
| POST | `/api/auth/login` | 普通面（登录即可；按属主隔离） | Login |
| POST | `/api/auth/logout` | 普通面（登录即可；按属主隔离） | Logout |
| GET | `/api/auth/me` | 普通面（登录即可；按属主隔离） | Me |
| POST | `/api/auth/password` | 普通面（登录即可；按属主隔离） | Change Password |
| POST | `/api/auth/setup` | 普通面（登录即可；按属主隔离） | Setup |
| GET | `/api/auth/status` | 普通面（登录即可；按属主隔离） | Auth Status |
| GET | `/api/auth/users` | 普通面（登录即可；按属主隔离） | List Users |
| POST | `/api/auth/users` | 普通面（登录即可；按属主隔离） | Admin Create User |
| PATCH | `/api/auth/users/{uid}` | 普通面（登录即可；按属主隔离） | Patch User |
| GET | `/api/categories` | 普通面（登录即可；按属主隔离） | List Categories |
| POST | `/api/categories` | 普通面（登录即可；按属主隔离） | Create Category |
| DELETE | `/api/categories/{cid}` | 普通面（登录即可；按属主隔离） | Delete Category |
| PATCH | `/api/categories/{cid}` | 普通面（登录即可；按属主隔离） | Update Category |
| GET | `/api/confirmations` | 普通面（登录即可；按属主隔离） | List Confirmations |
| POST | `/api/confirmations/send-drafts` | 普通面（登录即可；按属主隔离） | Send Drafts |
| PATCH | `/api/confirmations/{item_id}` | 普通面（登录即可；按属主隔离） | Patch Confirmation |
| POST | `/api/confirmations/{item_id}/dismiss` | 普通面（登录即可；按属主隔离） | Dismiss Confirmation |
| POST | `/api/confirmations/{item_id}/reply` | 普通面（登录即可；按属主隔离） | Reply Confirmation |
| GET | `/api/health` | 普通面（登录即可；按属主隔离） | Health |
| GET | `/api/home/layout` | 普通面（登录即可；按属主隔离） | Get Home Layout |
| PUT | `/api/home/layout` | 普通面（登录即可；按属主隔离） | Put Home Layout |
| GET | `/api/hooks` | 普通面（登录即可；按属主隔离） | List Hooks |
| POST | `/api/hooks` | 普通面（登录即可；按属主隔离） | Create Hook |
| DELETE | `/api/hooks/{hid}` | 普通面（登录即可；按属主隔离） | Delete Hook |
| PATCH | `/api/hooks/{hid}` | 普通面（登录即可；按属主隔离） | Patch Hook |
| GET | `/api/memory/domains` | 管理面（admin） | List Domains |
| GET | `/api/memory/entries` | 管理面（admin） | List Entries |
| DELETE | `/api/memory/entry` | 管理面（admin） | Delete Entry |
| POST | `/api/memory/entry/{domain}/{eid}/confirm` | 管理面（admin） | Confirm Draft |
| GET | `/api/memory/file` | 管理面（admin） | Get File |
| POST | `/api/memory/file` | 管理面（admin） | Create File |
| PUT | `/api/memory/file` | 管理面（admin） | Put File |
| GET | `/api/memory/history` | 管理面（admin） | Get History |
| POST | `/api/memory/restore` | 管理面（admin） | Restore Version |
| GET | `/api/memory/version` | 管理面（admin） | Get Version |
| DELETE | `/api/messages/{mid}` | 普通面（登录即可；按属主隔离） | Delete Message |
| PUT | `/api/messages/{mid}` | 普通面（登录即可；按属主隔离） | Edit Message |
| GET | `/api/models` | 普通面（登录即可；按属主隔离） | List Models |
| POST | `/api/models` | 普通面（登录即可；按属主隔离） | Create Model |
| GET | `/api/models/tiers` | 普通面（登录即可；按属主隔离） | Model Tiers View |
| DELETE | `/api/models/{mid}` | 普通面（登录即可；按属主隔离） | Delete Model |
| PATCH | `/api/models/{mid}` | 普通面（登录即可；按属主隔离） | Patch Model |
| POST | `/api/models/{mid}/apply` | 普通面（登录即可；按属主隔离） | Apply Model |
| GET | `/api/org` | 普通面（登录即可；按属主隔离） | Get Org |
| POST | `/api/org/departments` | 普通面（登录即可；按属主隔离） | Create Department |
| DELETE | `/api/org/departments/{dept_id}` | 普通面（登录即可；按属主隔离） | Delete Department |
| PATCH | `/api/org/departments/{dept_id}` | 普通面（登录即可；按属主隔离） | Update Department |
| POST | `/api/org/employees` | 普通面（登录即可；按属主隔离） | Create Employee |
| DELETE | `/api/org/employees/{emp_id}` | 普通面（登录即可；按属主隔离） | Delete Employee |
| PATCH | `/api/org/employees/{emp_id}` | 普通面（登录即可；按属主隔离） | Update Employee |
| POST | `/api/org/init` | 普通面（登录即可；按属主隔离） | Init Org |
| POST | `/api/org/mention` | 普通面（登录即可；按属主隔离） | Bump Mention |
| GET | `/api/org/mention-list` | 普通面（登录即可；按属主隔离） | Mention List |
| GET | `/api/org/pool` | 普通面（登录即可；按属主隔离） | List Pool |
| DELETE | `/api/org/pool/{tid}` | 普通面（登录即可；按属主隔离） | Retire Temp |
| POST | `/api/org/recruit` | 普通面（登录即可；按属主隔离） | Recruit |
| GET | `/api/org/tasks` | 普通面（登录即可；按属主隔离） | Agent Tasks |
| GET | `/api/org/tools-align` | 普通面（登录即可；按属主隔离） | Tools Align Preview |
| POST | `/api/org/tools-align` | 普通面（登录即可；按属主隔离） | Tools Align Apply |
| GET | `/api/profiles` | 普通面（登录即可；按属主隔离） | List Profiles |
| GET | `/api/projects` | 普通面（登录即可；按属主隔离） | List Projects |
| POST | `/api/projects` | 普通面（登录即可；按属主隔离） | Create Project |
| DELETE | `/api/projects/{pid}` | 普通面（登录即可；按属主隔离） | Delete Project |
| PATCH | `/api/projects/{pid}` | 普通面（登录即可；按属主隔离） | Patch Project |
| PATCH | `/api/projects/{pid}/restore` | 普通面（登录即可；按属主隔离） | Restore Project |
| GET | `/api/quota/coding-plan` | 普通面（登录即可；按属主隔离） | Quota Coding Plan |
| GET | `/api/routines` | 普通面（登录即可；按属主隔离） | List Routines |
| POST | `/api/routines/{key}/install` | 普通面（登录即可；按属主隔离） | Install Routine |
| GET | `/api/schedules` | 普通面（登录即可；按属主隔离） | List Schedules |
| POST | `/api/schedules` | 普通面（登录即可；按属主隔离） | Create Schedule Global |
| DELETE | `/api/schedules/{jid}` | 普通面（登录即可；按属主隔离） | Delete Schedule |
| PATCH | `/api/schedules/{jid}` | 普通面（登录即可；按属主隔离） | Patch Schedule |
| GET | `/api/sessions` | 普通面（登录即可；按属主隔离） | List Sessions |
| POST | `/api/sessions` | 普通面（登录即可；按属主隔离） | Create Session |
| DELETE | `/api/sessions/{sid}` | 普通面（登录即可；按属主隔离） | Delete Session |
| GET | `/api/sessions/{sid}` | 普通面（登录即可；按属主隔离） | Session Detail |
| PATCH | `/api/sessions/{sid}` | 普通面（登录即可；按属主隔离） | Patch Session |
| GET | `/api/sessions/{sid}/approvals` | 普通面（登录即可；按属主隔离） | List Approvals |
| POST | `/api/sessions/{sid}/approvals` | 普通面（登录即可；按属主隔离） | Create Approval |
| GET | `/api/sessions/{sid}/archive` | 普通面（登录即可；按属主隔离） | Download Archive |
| GET | `/api/sessions/{sid}/artifacts` | 普通面（登录即可；按属主隔离） | Get Artifacts |
| GET | `/api/sessions/{sid}/egress` | 普通面（登录即可；按属主隔离） | Session Egress |
| GET | `/api/sessions/{sid}/events` | 普通面（登录即可；按属主隔离） | Sse Events |
| POST | `/api/sessions/{sid}/export` | 普通面（登录即可；按属主隔离） | Post Export |
| DELETE | `/api/sessions/{sid}/file` | 普通面（登录即可；按属主隔离） | Delete Path |
| GET | `/api/sessions/{sid}/file` | 普通面（登录即可；按属主隔离） | Get File |
| PATCH | `/api/sessions/{sid}/file` | 普通面（登录即可；按属主隔离） | Rename Path |
| POST | `/api/sessions/{sid}/file` | 普通面（登录即可；按属主隔离） | Create Path |
| PUT | `/api/sessions/{sid}/file` | 普通面（登录即可；按属主隔离） | Put File |
| POST | `/api/sessions/{sid}/ingest` | 普通面（登录即可；按属主隔离） | Ingest File |
| POST | `/api/sessions/{sid}/kill` | 会话级破坏性端点（token 双头） | Kill Session |
| GET | `/api/sessions/{sid}/live` | 普通面（登录即可；按属主隔离） | Session Live |
| GET | `/api/sessions/{sid}/memory` | 普通面（登录即可；按属主隔离） | Session Memory |
| POST | `/api/sessions/{sid}/messages` | 普通面（登录即可；按属主隔离） | Post Message |
| GET | `/api/sessions/{sid}/messages/archived` | 普通面（登录即可；按属主隔离） | Get Archived Messages |
| GET | `/api/sessions/{sid}/messages/page` | 普通面（登录即可；按属主隔离） | Get Messages Page |
| GET | `/api/sessions/{sid}/messages/{mid}/sources` | 普通面（登录即可；按属主隔离） | Message Sources |
| GET | `/api/sessions/{sid}/models` | 普通面（登录即可；按属主隔离） | Session Models |
| POST | `/api/sessions/{sid}/move` | 普通面（登录即可；按属主隔离） | Move Session |
| GET | `/api/sessions/{sid}/plan` | 普通面（登录即可；按属主隔离） | Get Plan |
| POST | `/api/sessions/{sid}/plan/decide` | 普通面（登录即可；按属主隔离） | Decide Plan |
| POST | `/api/sessions/{sid}/promote` | 普通面（登录即可；按属主隔离） | Promote Session |
| POST | `/api/sessions/{sid}/rollback` | 会话级破坏性端点（token 双头） | Post Rollback |
| POST | `/api/sessions/{sid}/schedules` | 普通面（登录即可；按属主隔离） | Create Schedule |
| POST | `/api/sessions/{sid}/share` | 普通面（登录即可；按属主隔离） | Post Share |
| GET | `/api/sessions/{sid}/skill-suggest` | 普通面（登录即可；按属主隔离） | Get Suggest |
| POST | `/api/sessions/{sid}/skill-suggest/decide` | 普通面（登录即可；按属主隔离） | Decide Suggest |
| GET | `/api/sessions/{sid}/snapshots` | 普通面（登录即可；按属主隔离） | Get Snapshots |
| POST | `/api/sessions/{sid}/steer` | 普通面（登录即可；按属主隔离） | Steer Session |
| POST | `/api/sessions/{sid}/steer/retract` | 普通面（登录即可；按属主隔离） | Retract Steer |
| GET | `/api/sessions/{sid}/timeline` | 普通面（登录即可；按属主隔离） | Session Timeline |
| GET | `/api/sessions/{sid}/tree` | 普通面（登录即可；按属主隔离） | Get Tree |
| POST | `/api/sessions/{sid}/unlock` | 会话级破坏性端点（token 双头） | Unlock Session |
| POST | `/api/sessions/{sid}/upload` | 普通面（登录即可；按属主隔离） | Upload |
| GET | `/api/settings` | 管理面（admin） | Get Settings |
| PUT | `/api/settings/claude` | 管理面（admin） | Put Claude |
| PUT | `/api/settings/convergence` | 管理面（admin） | Put Convergence |
| PUT | `/api/settings/engines` | 管理面（admin） | Put Engines |
| PUT | `/api/settings/notify` | 管理面（admin） | Put Notify |
| POST | `/api/settings/notify/test` | 管理面（admin） | Test Notify |
| PUT | `/api/settings/plan` | 管理面（admin） | Put Plan |
| PUT | `/api/settings/pricing` | 管理面（admin） | Put Pricing |
| PUT | `/api/settings/resources` | 管理面（admin） | Put Resources |
| POST | `/api/settings/resources/test` | 管理面（admin） | Test Resources |
| PUT | `/api/settings/run` | 管理面（admin） | Put Run |
| PUT | `/api/settings/share` | 管理面（admin） | Put Share |
| PUT | `/api/settings/titlegen` | 管理面（admin） | Put Titlegen |
| POST | `/api/settings/titlegen/test` | 管理面（admin） | Test Titlegen |
| POST | `/api/setup/apply` | 普通面（登录即可；按属主隔离） | Setup Apply |
| POST | `/api/setup/apply-claude` | 普通面（登录即可；按属主隔离） | Setup Apply Claude |
| GET | `/api/setup/presets` | 普通面（登录即可；按属主隔离） | Setup Presets |
| GET | `/api/setup/status` | 普通面（登录即可；按属主隔离） | Setup Status |
| POST | `/api/setup/test` | 普通面（登录即可；按属主隔离） | Setup Test |
| GET | `/api/skillhub/catalog` | 管理面（admin） | Skillhub Catalog |
| GET | `/api/skillhub/search` | 管理面（admin） | Skillhub Search |
| GET | `/api/skills` | 管理面（admin） | List Skills |
| POST | `/api/skills` | 管理面（admin） | Create Skill |
| POST | `/api/skills/install` | 管理面（admin） | Install Skill |
| POST | `/api/skills/translate` | 管理面（admin） | Translate Skills |
| POST | `/api/skills/upload` | 管理面（admin） | Upload Skill Zip |
| DELETE | `/api/skills/{name}` | 管理面（admin） | Delete Skill |
| GET | `/api/skills/{name}` | 管理面（admin） | Skill Detail |
| GET | `/api/skills/{name}/export` | 管理面（admin） | Export Skill |
| DELETE | `/api/skills/{name}/file` | 管理面（admin） | Delete Skill File |
| GET | `/api/skills/{name}/file` | 管理面（admin） | Get Skill File |
| POST | `/api/skills/{name}/file` | 管理面（admin） | Post Skill File |
| PUT | `/api/skills/{name}/file` | 管理面（admin） | Put Skill File |
| POST | `/api/skills/{name}/toggle` | 管理面（admin） | Toggle Skill |
| GET | `/api/sse-ticket` | 普通面（登录即可；按属主隔离） | Sse Ticket |
| GET | `/api/stats/cost` | 管理读面（GET 需 admin；写面按路由） | Stats Cost |
| GET | `/api/stats/usage` | 管理读面（GET 需 admin；写面按路由） | Stats Usage |
| GET | `/api/team/calendar` | 普通面（登录即可；按属主隔离） | Team Calendar |
| GET | `/api/team/runs` | 普通面（登录即可；按属主隔离） | Team Runs |
| GET | `/api/team/tasks` | 普通面（登录即可；按属主隔离） | Team Tasks |
| GET | `/api/team/timeline` | 普通面（登录即可；按属主隔离） | Team Timeline |
| GET | `/api/tools` | 管理面（admin） | Get Tools |
| DELETE | `/api/tools/mcp/{name}` | 管理面（admin） | Delete Mcp Server |
| PUT | `/api/tools/mcp/{name}` | 管理面（admin） | Put Mcp Server |
| PUT | `/api/tools/profile/{profile}` | 管理面（admin） | Put Profile Tools |
| DELETE | `/api/turns/{tid}` | 普通面（登录即可；按属主隔离） | Retract Turn |
| POST | `/api/turns/{tid}/stop` | 普通面（登录即可；按属主隔离） | Stop Turn |

## 约定

- 错误体：FastAPI 风格 `{"detail": "..."}`（422 的 detail 为数组）；401 触发前端登录门；403 `admin required` 表示 cookie 用户碰了管理面。
- 时间：ISO-8601 UTC（如 `2026-12-21T01:13:31+00:00`）；列表按 `updated_at` 倒序（任务列表 = 「最近动作」倒序，运行中的 turn 会按活动心跳刷新）。
- 分页：`limit` ≤ 上限（列表类 200–500 不等），`offset`；SSE 事件流用 `GET /api/sessions/{sid}/events`（Last-Event-ID 续传）。
