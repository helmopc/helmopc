#!/usr/bin/env python3
"""轻量突变测试 runner（自研——mutmut3 与本项目 conftest/asyncio 兼容差）。

用法：
  python scripts/mutate.py --targets security      # 按组跑（见 GROUPS）
  python scripts/mutate.py --files helmopc_webui/policy.py  # 按文件跑
  python scripts/mutate.py --resume reports/mutate-<id>.json

设计：
- **AST 定位变异点，文本级替换**（lineno/col_offset 换源段，ast.unparse
  生成片段）——比 token 级精确，比整树 unparse 保 diff 最小
- 变异算子 5 类（高杀伤价值）：比较符反转 / and·or 互换 / True·False
  互换 / if 守卫恒真恒假 / 常数边界 ±1
- 每变异只跑**窄测试集**（TARGET_TESTS 映射——全量太慢），
  退出码非 0 = 杀死；超时（默认 60s）= 存活（挂死变异）
- 原子恢复：git checkout -- <file>（每变异后）；报告 JSON 落
  reports/mutate-<ts>.json（存活变异带 reproducer）
- 串行执行（共享 worktree 变异互扰——并行需 git worktree，暂缓）
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def resolve_interpreter(repo: Path | None = None) -> str:
    """跑测试用的解释器：HELMOPC_MUT_PY > 仓内 .venv > 当前解释器（sys.executable）。

    CI 没有 .venv（setup-python 直装），而 ci.yml 的突变步骤一直没传
    HELMOPC_MUT_PY——旧缺省硬指向不存在的 .venv/bin/python，首个基线就
    FileNotFoundError，被步骤里的 `|| true` 吞掉后门禁读不到报告：定时突变门
    自 2026-09-26 引入起 11/11 红、从未产出过一份报告（2026-12-17 定因：
    两次定时 run 的 mutation job 都只跑了 16–20 秒）。当前解释器就是装了
    [dev] 依赖、正在跑本脚本的那个——拿它兜底。"""
    env = os.environ.get("HELMOPC_MUT_PY")
    if env:
        return env
    venv_py = (repo or REPO) / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


PY = resolve_interpreter()

# ---------------------------------------------------------------- 目标组
GROUPS: dict[str, list[str]] = {
    "security": [
        "helmopc_webui/security/policy.py",
        "helmopc_webui/security/approve.py",
        "helmopc_webui/security/vault.py",
        "loadn/truststore.py",
        "helmopc_webui/security/canary.py",
        "helmopc_webui/security/net_policy.py",
        "loadn/bash_policy.py",
    ],
    "writetools": [
        "helmopc/tools/edit.py",
        "helmopc/tools/write.py",
        "helmopc/tools/multiedit.py",
        "helmopc/core/turn_diff.py",
        "helmopc/core/autocommit.py",
        "helmopc/core/autolint.py",
    ],
    "sandbox": [
        "helmopc_webui/security/sandbox.py",
        "helmopc_webui/security/egress_proxy.py",
        "helmopc_webui/security/egress_grants.py",
    ],
    "session": [
        "helmopc/core/session.py",
        "helmopc/core/hooks.py",
        "helmopc/transport/daemon.py",
    ],
}

# 文件 → 窄测试集（杀死该文件变异的最小充分集；映射缺失=跑该文件
# 同名 test_* 的启发式——本 runner 只接受显式映射，防全量慢）
TARGET_TESTS: dict[str, list[str]] = {
    "helmopc_webui/security/policy.py": [
        "tests/security/test_a1_blocklist.py",
        "tests/security/test_a5_bash_policy.py",
        "tests/security/test_a6_policy_amend.py",
        "tests/security/test_guard_negatives.py",
        "tests/security/test_policy_hook_gates.py",
        "tests/security/test_a3_cli_wiring.py",
        "tests/test_security_knobs.py",
        "tests/test_egress_align.py",
        "tests/security/test_heredoc_code.py",
    ],
    "helmopc_webui/security/approve.py": [
        "tests/security/test_a3_approvals.py",
        "tests/security/test_a3_cli_wiring.py",
        "tests/security/test_guard_negatives.py",
        "tests/test_w0_security.py",
    ],
    "helmopc_webui/security/vault.py": [
        "tests/test_vault.py",
        "tests/security/test_e2_audit_chain.py",
        "tests/test_settings_admin.py",   # svc: 密钥白名单/清理用例在此
    ],
    "helmopc_webui/cli.py": [
        "tests/security/test_a3_cli_wiring.py",
        "tests/security/test_a3_approvals.py",
        "tests/test_vault.py",
        "tests/test_fresh_install.py",        # doctor 的 endpoint 行
    ],
    "loadn/truststore.py": [
        "tests/security/test_b5_trust_gate.py",
    ],
    "helmopc_webui/security/canary.py": [
        "tests/security/test_c1_canary.py",
    ],
    "helmopc_webui/security/net_policy.py": [
        "tests/security/test_a7_net_policy.py",
        "tests/test_egress_align.py",
    ],
    "loadn/bash_policy.py": [
        "tests/security/test_a5_bash_policy.py",
        "tests/security/test_a6_policy_amend.py",
        "tests/security/test_bashpol_gates.py",
    ],
    "helmopc/tools/edit.py": [
        "tests/security/test_guard_negatives.py",
        "tests/test_file_mutex.py",
        "tests/test_turn_diff.py",
    ],
    "helmopc/tools/write.py": [
        "tests/security/test_guard_negatives.py",
        "tests/test_file_mutex.py",
        "tests/test_turn_diff.py",
    ],
    "helmopc/tools/multiedit.py": [
        "tests/test_file_mutex.py",
        "tests/test_multiedit_units.py",
    ],
    "helmopc/core/turn_diff.py": [
        "tests/test_turn_diff.py",
    ],
    "helmopc/core/autocommit.py": [
        "tests/test_autocommit.py",
    ],
    "helmopc/core/autolint.py": [
        "tests/test_autolint.py",
    ],
    "helmopc_webui/security/sandbox.py": [
        "tests/security/test_d1_sandbox.py",
        "tests/test_sandbox_units.py",
        "tests/test_egress_align.py",
        "tests/test_egress_balance.py",
    ],
    "helmopc_webui/security/egress_proxy.py": [
        "tests/test_egress_units.py",
        "tests/test_egress_ask.py",
        "tests/test_egress_align.py",
        "tests/test_egress_balance.py",
        "tests/test_egress_gates.py",
    ],
    "helmopc_webui/security/egress_grants.py": [
        "tests/test_egress_balance.py",
        "tests/test_egress_ask.py",
        "tests/test_egress_gates.py",
    ],
    "helmopc/core/session.py": [
        "tests/test_t9_units.py",
        "tests/test_session_eng.py",
        "tests/test_m4_units.py",
    ],
    "helmopc/core/hooks.py": [
        "tests/test_hooks_ext_cmds.py",
        "tests/test_ext.py",
        "tests/test_m4_units.py",
    ],
    "helmopc/transport/daemon.py": [
        "tests/test_transport_units.py",
        "tests/test_daemon.py",
        "tests/test_m4_units.py",
    ],
    # ---- M6 功能批（2026-09-27 起：断言强度验证——行覆盖高≠杀伤力）
    "helmopc/core/compactor.py": [
        "tests/test_loop.py",
        "tests/test_p37_approval_timeline.py",
        "tests/test_compactor_units.py",
    ],
    "helmopc/core/memory.py": [
        "tests/test_memory.py",
        "tests/test_m6a_units.py",
    ],
    "loadn/memorystore.py": [
        "tests/test_memory.py",
        "tests/test_memory_ui.py",
    ],
    "helmopc_webui/api/routes/memory.py": [
        "tests/test_memory_ui.py",
    ],
    "helmopc_webui/api/routes/activity.py": [
        "tests/test_activity.py",
    ],
    "helmopc_webui/integrations/channels.py": [
        "tests/test_channels.py",
    ],
    "helmopc_webui/security/target_policy.py": [
        "tests/test_target_policy.py",
    ],
    "helmopc_webui/routines.py": [
        "tests/test_routines.py",
    ],
    "loadn/consolidate.py": [
        "tests/test_consolidate.py",
    ],
    "helmopc/cli/memory_cli.py": [
        "tests/test_memory.py",
    ],
    "helmopc/core/tool_repair.py": [
        "tests/test_tool_repair.py",
        "tests/test_m6a_units.py",
    ],
    "helmopc/core/skills.py": [
        "tests/security/test_b6_skills_lock.py",
        "tests/test_context_sections.py",
    ],
    "loadn/skilllock.py": [
        "tests/security/test_b6_skills_lock.py",
        "tests/test_admin.py",
    ],
    "helmopc/core/context.py": [
        "tests/test_context_sections.py",
        "tests/test_permissions_context.py",
        "tests/test_prompt_variants.py",
        "tests/test_m6a_units.py",
    ],
    "helmopc/providers/anthropic.py": [
        "tests/test_providers_anthropic.py",
        "tests/test_fingerprint.py",
        "tests/test_m6c_units.py",
    ],
    "helmopc/providers/openai_compat.py": [
        "tests/test_providers_openai.py",
        "tests/test_m6c_units.py",
    ],
    "helmopc/providers/cassette.py": [
        "tests/test_cassette.py",
        "tests/test_m6c_units.py",
    ],
    "helmopc/tools/bash.py": [
        "tests/test_tools_bash.py",
        "tests/test_task_registry.py",
        "tests/test_task_timeout.py",
    ],
    "helmopc/tools/grep.py": [
        "tests/test_tools_search.py",
        "tests/test_grep_capability.py",
        "tests/test_m6d_units.py",
    ],
    # 2026-12-15 体检：这两个模块此前无映射（探针：webfetch 11/24、channels_admin 3/19），
    # 补 rigor 套件后 24/24、19/19——映射进真仓，后续变异审计可直接扫到。
    "helmopc/tools/webfetch.py": [
        "tests/test_webfetch_rigor.py",
        "tests/test_tools_search.py",
    ],
    "helmopc_webui/api/routes/channels_admin.py": [
        "tests/test_channels_admin_rigor.py",
        "tests/test_channels.py",
    ],
    "helmopc/tools/read.py": [
        "tests/test_tools_files.py",
        "tests/test_m6d_units.py",
    ],
    "helmopc/tools/interactive.py": [
        "tests/test_tools_interactive.py",
    ],
    "helmopc/core/subagent.py": [
        "tests/test_team_flow_fixes.py",   # team_task 校验/依赖提示/评审角色透传（2026-12-16）
        "tests/test_subagent_custom.py",
        "tests/test_subagent_streamjson.py",
        "tests/test_plan.py",
        "tests/test_task_registry.py",
        "tests/test_task_timeout.py",
        "tests/test_task_timeout_config.py",
    ],
    "helmopc_webui/engine.py": [
        "tests/test_w0_security.py",
        "tests/test_engine_switch.py",
        "tests/test_rotation_anchor.py",
        "tests/test_agent_attrs.py",
        "tests/test_subtask_tag.py",
        "tests/test_exec_domain_gate.py",
        "tests/test_adoption.py",            # _replay_and_finish_async 补记账终态
        "tests/test_task_timeout_config_webui.py",   # 收敛第四键 task_timeout_s → argv
        "tests/test_fresh_install.py",       # 未配端点秒拒 / 报错气泡指路 / _turn_model quiet
    ],
    # ---- PERF-1：sessions 列表热路径（连接短路/批量函数/owner 下推/续期节流）
    "helmopc_webui/db.py": [
        "tests/test_team_flow_fixes.py",   # rev28 agent_runs 重建表迁移（2026-12-16）
        "tests/test_perf_sessions.py",
        "tests/test_session_eng.py",
        "tests/test_target_policy.py",
    ],
    "helmopc_webui/security/userauth.py": [
        "tests/test_perf_sessions.py",
        "tests/test_admin_tasks.py",
        # 多用户收口（2026-12-12）：filter_owned / token_grace_active / has_users /
        # claim_legacy_rows 含分类
        "tests/test_owner_visibility.py",
        "tests/test_w0_security.py",
    ],
    # ---- PERF-2：messages 冷归档（冷判定守卫/事务边界/回源/purge）
    "helmopc_webui/archive.py": [
        "tests/test_perf_archive.py",
    ],
    # ---- PERF-5：audit 冻结月表导出（archive_months 段）
    "helmopc_webui/security/audit.py": [
        "tests/test_perf_audit_arch.py",
        "tests/security/test_e2_audit_chain.py",
    ],
    # ---- PERF-3/4：每日维护（窗口/游标守卫/VACUUM 周度）+文件层 retention
    "helmopc_webui/maintenance.py": [
        "tests/test_perf_maint.py",
        "tests/test_perf_files.py",
    ],
    # ---- 执行域门 argv 直通层（第 4 起实证 2026-10-10）
    "helmopc/cli/main.py": [
        "tests/test_cli_main_units.py",
        "tests/contract/test_contract_loadn.py",
        "tests/test_task_timeout_config.py",
    ],
    "helmopc/core/permissions.py": [
        "tests/test_permissions_context.py",
        "tests/test_exec_domain_gate.py",
        "tests/test_loop.py",
        "tests/security/test_a6_policy_amend.py",
        "tests/test_plan_readonly_parity.py",
    ],
    "helmopc/tools/base.py": [
        "tests/test_loop.py",
        "tests/test_task_timeout_config.py",
        "tests/test_mcp_lazy.py",
        "tests/test_file_mutex.py",
    ],
    "helmopc_webui/engines/loadn.py": [
        "tests/test_engines.py",
        "tests/contract/test_contract_loadn.py",
        "tests/test_exec_domain_gate.py",
        "tests/test_task_timeout_config_webui.py",
    ],
    "helmopc_webui/engines/claude.py": [
        "tests/test_engines.py",
        "tests/contract/test_contract_loadn.py",
        "tests/test_exec_domain_gate.py",
    ],
    "helmopc_webui/integrations/subtask.py": [
        "tests/test_subtask_tag.py",
    ],
    "helmopc_webui/profile.py": [
        "tests/test_task_timeout_config_webui.py",   # 收敛四键读取/缺省（此前映射缺席）
        "tests/test_admin.py",
    ],
    "helmopc_webui/claude_runner.py": [
        "tests/test_w0_security.py",
        "tests/test_runner_units.py",
        "tests/test_task_timeout_config.py",
        "tests/test_adoption.py",            # 收养路径（supervise_adopted / _err_tail）
    ],
    # ---- M7 平台面批（2026-09-28 起）
    "helmopc/mcp/client.py": [
        "tests/test_mcp_stdio_units.py",
        "tests/test_mcp_http.py",
        "tests/test_mcp_oauth.py",
        "tests/test_mcp_lazy.py",
    ],
    "helmopc/tools/tool_search.py": [
        "tests/test_mcp_lazy.py",
    ],
    "helmopc/core/build.py": [
        "tests/test_mcp_lazy.py",
        "tests/test_ext.py",
        "tests/test_task_timeout_config.py",
    ],
    "helmopc_webui/integrations/lsp_host.py": [
        "tests/test_lsp_host.py",
        "tests/test_lsp_session_units.py",
    ],
    "helmopc_webui/integrations/resources.py": [
        "tests/test_resources.py",
    ],
    "helmopc/tui.py": [
        "tests/test_tui_units.py",
    ],
    "helmopc_webui/artifacts.py": [
        "tests/test_artifacts_units.py",
        "tests/test_e2e.py",
    ],
    "helmopc_webui/integrations/codemode_mcp.py": [
        "tests/test_codemode_stdio_units.py",
    ],
    "helmopc_webui/integrations/browser_mcp.py": [
        "tests/test_browser_units.py",
        "tests/security/test_browser_cua.py",
        "tests/test_browser_vision.py",
    ],
    "helmopc_webui/engines/opencode.py": [
        "tests/test_engines.py",
        "tests/test_adoption.py",
    ],
    # api/routes/ 按域拆包（v0.6.12）——各域窄集；_common/__init__ 吃全量旧集
    "helmopc_webui/api/routes/_common.py": [
        "tests/test_w0_security.py",
        "tests/test_owner_visibility.py",      # _category_visible_or_404
        "tests/test_admin.py",
        "tests/test_archive.py",
        "tests/test_attachments.py",
        "tests/test_m7b_units.py",
    ],
    "helmopc_webui/api/routes/__init__.py": [
        "tests/test_w0_security.py",
        "tests/test_m7b_units.py",
    ],
    "helmopc_webui/api/routes/skills.py": ["tests/test_admin.py"],
    "helmopc_webui/hooks.py": [
        "tests/test_webhooks.py",
    ],
    "helmopc_webui/api/routes/hooks.py": [
        "tests/test_webhooks.py",
        "tests/test_owner_visibility.py",     # 列表属主过滤（整行含触发 token）
    ],
    "helmopc_webui/skills.py": [
        "tests/test_admin.py",
        "tests/security/test_b6_skills_lock.py",
        "tests/test_opc_bootstrap.py",        # _writable_root 排除内置目录 + available() 列内置
    ],
    "helmopc_webui/opc_bootstrap.py": ["tests/test_opc_bootstrap.py", "tests/test_team_review.py"],   # OPC 技能同步/角色补齐/duty 回填
    "helmopc_webui/org.py": [                   # 此前无映射（盲区）：种子/绑定/def 同步
        "tests/test_org.py", "tests/test_dw_engine.py", "tests/test_dw_bind.py",
        "tests/test_opc_bootstrap.py", "tests/test_team_review.py",   # 对齐白名单/派发账/执行面三键
        "tests/test_team_flow_fixes.py",   # 派发账幂等键 rev28 / running ended_at / 评审时效 / 孤儿清理
    ],
    "helmopc_webui/api/routes/team.py": ["tests/test_team_review.py", "tests/test_team_flow_fixes.py"],   # 看板/时间线/日历（本地归日、from 别名、列表形态）
    "helmopc/core/team_gate.py": ["tests/test_team_review.py"],        # 团队完工门五形态
    "helmopc/core/handoff.py": ["tests/test_team_review.py", "tests/test_opc_bootstrap.py"],
    "helmopc/core/team_task.py": ["tests/test_team_review.py", "tests/test_team_flow_fixes.py"],   # 任务单工具 + 派单联动状态机
    "helmopc/core/agent_defs.py": ["tests/test_subagent_custom.py", "tests/test_dw_bind.py",
                                 "tests/test_team_review.py"],
    "helmopc_webui/api/routes/tools.py": ["tests/test_admin.py"],
    "helmopc_webui/api/routes/settings.py": ["tests/test_settings.py", "tests/test_settings_admin.py"],
    "helmopc_webui/api/routes/projects.py": ["tests/test_projects.py",
                                           "tests/test_owner_visibility.py"],
    "helmopc_webui/api/routes/sessions.py": [
        "tests/test_w0_security.py",
        "tests/test_params.py",
        "tests/test_session_eng.py",
        "tests/test_perf_sessions.py",
        "tests/test_owner_visibility.py",      # 分类落位可见性守卫
        "tests/test_fresh_install.py",         # first_message 路径的未配端点秒拒
        "tests/test_projects.py",              # v0.9.22 /sessions/{sid}/move 守卫与搬迁
    ],
    "helmopc_webui/api/routes/turns.py": ["tests/test_session_eng.py", "tests/test_steer.py",
                                       "tests/test_fresh_install.py"],
    "helmopc_webui/api/routes/admin.py": [
        "tests/test_admin.py",
        "tests/test_w0_security.py",
        "tests/test_vault.py",
        "tests/test_owner_visibility.py",      # /admin/tasks 属主下推严格等值
    ],
    "helmopc_webui/api/routes/approvals.py": [
        "tests/test_w0_security.py",
        "tests/test_p37_approval_timeline.py",
    ],
    "helmopc_webui/api/routes/schedules.py": ["tests/test_scheduler.py",
                                             "tests/test_owner_visibility.py",
                                             "tests/test_m7b_units.py",
                                             # 2026-12-13 补映射：PATCH goal 校验/落库在
                                             # test_goal_contract、exempt_dormant roundtrip 在
                                             # test_dormant_gate——漏映射=假存活（runner 坑 #4）
                                             "tests/test_goal_contract.py",
                                             "tests/test_dormant_gate.py",
                                             "tests/test_scheduler_survivors.py"],
    # 调度核心（tick/fire/settle/claim/done 保留期/唤醒包装）——此前映射缺席
    "helmopc_webui/scheduler.py": [
        "tests/test_scheduler.py",
        "tests/test_goal_contract.py",
        # 2026-12-13 补映射：dormant 门/值守预警在 test_dormant_gate，heartbeat
        # 三防（_hb_advance/空转计数/降频）与 destination 在 test_routines
        "tests/test_dormant_gate.py",
        "tests/test_routines.py",
        "tests/test_scheduler_survivors.py",
        # 2026-12-21 补映射：_AWAIT_LINE_RE 的 ReDoS 对赌在 test_confirmations
        # （v0.9.16 的 `(?:>*\s*|…)*` 指数回溯把生产事件循环卡死 30 分钟；守卫在
        # scheduler.py、断言在 test_confirmations——不补这条映射，把正则改回可空
        # 分支的变异永远没人跑得到）
        "tests/test_confirmations.py",
    ],
    "helmopc_webui/api/routes/files.py": [
        "tests/test_archive.py",
        "tests/test_attachments.py",
    ],
    "helmopc_webui/api/routes/artifacts.py": ["tests/test_archive.py"],
    "helmopc_webui/api/routes/stats.py": ["tests/test_stats_cost.py", "tests/test_pricing.py"],
    "helmopc_webui/params.py": [
        "tests/test_params.py",
        "tests/test_egress_ask.py",
        "tests/test_model_picker.py",
        "tests/test_task_timeout_config_webui.py",
    ],
    "helmopc_webui/model_picker.py": ["tests/test_model_picker.py", "tests/test_fresh_install.py"],
    # 2026-12-15 净室复验批：init 文案/单元 User/轮换提示、get_logger 单 handler
    "helmopc_webui/init_cmd.py": ["tests/test_init.py", "tests/test_fresh_install.py"],
    "helmopc_webui/util.py": ["tests/test_fresh_install.py"],
    "helmopc/providers/retry.py": ["tests/test_providers_retry.py"],
    "helmopc_webui/settings_admin.py": [
        "tests/test_settings_admin.py",
        "tests/test_m7_units.py",
        "tests/test_task_timeout_config_webui.py",
    ],
    "helmopc_webui/workspace.py": [
        "tests/test_egress_align.py",
        "tests/test_admin.py",
        "tests/test_m7_units.py",
        "tests/test_exec_domain_gate.py",
        "tests/test_projects.py",              # v0.9.22 relocate_session_dir / refresh_task_dir
    ],
    # M8 执行域门批（2026-10-09 起）——ops/config 此前映射缺席（假存活面）
    "helmopc_webui/ops.py": [
        "tests/test_ops.py",
        "tests/test_web_ops.py",
        "tests/test_ops_release_gate.py",
    ],
    "helmopc_webui/config.py": [
        "tests/test_security_knobs.py",
        "tests/test_settings_admin.py",
        "tests/test_whitelabel_seams.py",
    ],
    # 白标缝批（2026-12-12）——app.py 此前映射缺席；frontend_dist 解析/路由 entry point 挂载
    "helmopc_webui/api/app.py": [
        "tests/test_team_flow_fixes.py",   # 启动期派发账孤儿清理接线（2026-12-16）
        "tests/test_whitelabel_seams.py",
        "tests/test_w0_security.py",
        "tests/test_fresh_install.py",        # 401 路标 / OpenAPI securitySchemes
    ],
    "helmopc_webui/backup.py": [
        "tests/test_backup.py",
    ],
    "helmopc_webui/security/skill_scan.py": [
        "tests/security/test_b_supply_chain.py",
        "tests/test_m7_units.py",
    ],
    "helmopc/core/loop.py": [
        "tests/test_loop.py",
        "tests/test_team_review.py",          # Task 组并发/软停/团队门/hook_meta
        "tests/test_memory.py",
        "tests/test_mcp_lazy.py",
        "tests/contract/test_protocol_v2.py",
        "tests/test_ext.py",
        "tests/test_loop_grind.py",
        "tests/test_loop_units.py",
        "tests/test_task_timeout.py",
        "tests/test_task_timeout_config.py",
        "tests/test_cache_warmer.py",
        "tests/test_t8_units.py",
    ],
}

MUT_TIMEOUT_S = 120         # 单变异窄测试集上限（挂死=存活）
BASELINE_TIMEOUT_S = 600    # 基线（未变异）集上限

_CMP_SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
             ast.Lt: ast.GtE, ast.GtE: ast.Lt,
             ast.Gt: ast.LtE, ast.LtE: ast.Gt,
             ast.Is: ast.IsNot, ast.IsNot: ast.Is,
             ast.In: ast.NotIn, ast.NotIn: ast.In}


@dataclass
class Mutant:
    file: str
    line: int
    col: int
    end_col: int
    orig: str
    new: str
    kind: str

    def key(self) -> str:
        return f"{self.file}:{self.line}:{self.col}:{self.kind}"


@dataclass
class Report:
    file: str
    total: int = 0
    killed: int = 0
    survived: list[dict] = field(default_factory=list)
    timeout: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------- 变异生成
def gen_mutants(path: Path) -> list[Mutant]:
    src = path.read_text(encoding="utf-8")
    src.splitlines(keepends=True)
    tree = ast.parse(src)
    out: list[Mutant] = []
    rel = str(path.relative_to(REPO))

    def _emit(node, new_src: str, kind: str) -> None:
        seg = ast.get_source_segment(src, node)
        if seg is None or seg == new_src:
            return
        if "\n" in seg or "\n" in new_src:
            return          # 多行片段：单行替换会损坏文件（假杀根源）
        out.append(Mutant(rel, node.lineno, node.col_offset,
                          getattr(node, "end_col_offset", node.col_offset),
                          seg, new_src, kind))

    for node in ast.walk(tree):
        # 1) 比较符反转
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                swap = _CMP_SWAP.get(type(op))
                if swap is None:
                    continue
                new_ops = list(node.ops)
                new_ops[i] = swap()
                clone = ast.Compare(left=node.left, ops=new_ops,
                                    comparators=node.comparators)
                _emit(node, ast.unparse(clone), f"cmp:{type(op).__name__}")
        # 2) and/or 互换
        elif isinstance(node, ast.BoolOp):
            swap = ast.Or if isinstance(node.op, ast.And) else ast.And
            clone = ast.BoolOp(op=swap(), values=node.values)
            _emit(node, ast.unparse(clone), f"bool:{type(node).__name__}")
        # 3) True/False 互换（常数）
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            clone = ast.Constant(value=not node.value)
            _emit(node, ast.unparse(clone), "const:bool")
        # 4) if 守卫恒真/恒假
        elif isinstance(node, ast.If):
            for val, kind in ((ast.Constant(value=False), "if:force-skip"),
                              (ast.Constant(value=True), "if:force-run")):
                clone = ast.If(test=val, body=node.body,
                              orelse=node.orelse)
                _emit(node, ast.unparse(clone), kind)
        # 5) 数值常数边界 ±1（>0 的 int）
        elif isinstance(node, ast.Constant) and isinstance(node.value, int) \
                and not isinstance(node.value, bool) and node.value > 0:
            clone = ast.Constant(value=node.value + 1)
            _emit(node, ast.unparse(clone), "const:int+1")
    # 去重（同一位置的 force-skip/force-run 等可能撞）
    seen: set[str] = set()
    uniq: list[Mutant] = []
    for m in out:
        if m.key() not in seen and m.orig != m.new:
            seen.add(m.key())
            uniq.append(m)
    return uniq


def apply_mutant(path: Path, m: Mutant) -> None:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    ln = lines[m.line - 1]
    lines[m.line - 1] = ln[:m.col] + m.new + ln[m.col + len(m.orig):]
    path.write_text("".join(lines), encoding="utf-8")


def restore(path: Path) -> None:
    subprocess.run(["git", "checkout", "--", str(path)], cwd=REPO,
                   check=False)
    # 同尺寸变异+同秒 mtime 时 git checkout 不触发 pyc 失效（M1-vault 实证
    # 的基建坑）——restore 连 pyc 一并清。glob 全部 cpython 版本：驱动进程
    # 与测试解释器版本可能错配（CI smoke 0% 假存活的实证），算名字会删错
    for pyc in (path.parent / "__pycache__").glob(
            path.stem + ".cpython-*.pyc"):
        pyc.unlink(missing_ok=True)


# ---------------------------------------------------------------- 执行
_LAST_OUT: dict[str, str] = {"txt": ""}    # 最近一次 pytest 输出尾巴（基线红时打印 FAILED 行定因）


def run_tests(tests: list[str], timeout: float) -> tuple[int, float]:
    t0 = time.time()
    try:
        r = subprocess.run(
            [PY, "-B", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
             *tests],
            cwd=REPO, capture_output=True, timeout=timeout,
            env={**os.environ, "HELMOPC_PROVIDER": "fake",
                 # 同尺寸变异+同秒 mtime 时陈旧 pyc 不失效（M1-vault 实证）
                 "PYTHONDONTWRITEBYTECODE": "1"})
        _LAST_OUT["txt"] = (r.stdout + r.stderr).decode("utf-8", errors="replace")[-20000:]
        return r.returncode, time.time() - t0
    except subprocess.TimeoutExpired:
        _LAST_OUT["txt"] = f"timeout after {timeout}s"
        return -1, time.time() - t0
    except OSError as e:                 # 解释器不存在/不可执行——说清楚，不炸整轮
        _LAST_OUT["txt"] = f"测试解释器启动失败：{PY}（{e}）"
        return -2, time.time() - t0


def scan(files: list[str], report_path: Path, from_idx: int = 0,
         max_n: int = 0) -> dict:
    results: dict[str, Report] = {}
    all_survived: list[dict] = []
    for rel in files:
        path = REPO / rel
        tests = TARGET_TESTS.get(rel)
        if not tests:
            print(f"!! {rel}: 无测试映射，跳过（防全量慢）")
            continue
        # 基线：未变异必须全绿（红基线=测试集本身坏）
        rc, dt = run_tests(tests, BASELINE_TIMEOUT_S)
        if rc == -2:
            print(f"!! {_LAST_OUT['txt']}——中止扫描（设 HELMOPC_MUT_PY 指向装了 "
                  f"测试依赖的解释器，或在仓内建 .venv）")
            break
        if rc != 0:
            print(f"!! 基线红 {rel}（rc={rc}）——跳过该文件（映射测试：{' '.join(tests)}）")
            # 2026-12-17：定时 CI 的突变门连红 11 周只露「无结果」——把 FAILED/ERROR 行打出来定因
            for ln in _LAST_OUT["txt"].splitlines():
                if ln.startswith(("FAILED", "ERROR")):
                    print("   " + ln[:200])
            continue
        mutants = gen_mutants(path)[from_idx:]
        if max_n:
            mutants = mutants[:max_n]
        rep = Report(file=rel, total=len(mutants))
        print(f"== {rel}: {len(mutants)} 变异（from {from_idx}）")
        for i, m in enumerate(mutants):
            apply_mutant(path, m)
            try:
                rc, dt = run_tests(tests, MUT_TIMEOUT_S)
            finally:
                restore(path)
            # col/idx：同一行两个同文常量（`fired=False, count=False`）文本完全相同，
            # 只按行+文本记会让分诊表把「一杀一活」读成两条都活（M8 孪生实证）
            rec = {"file": m.file, "line": m.line, "col": m.col, "idx": from_idx + i,
                   "kind": m.kind, "orig": m.orig[:120], "new": m.new[:120]}
            if rc == -1:
                rep.timeout.append(rec)
                all_survived.append({**rec, "why": "timeout"})
            elif rc == 0:
                # 复验一次（runner 竞态/环境抖动的假阳防护）
                apply_mutant(path, m)
                try:
                    rc2, _ = run_tests(tests, MUT_TIMEOUT_S)
                finally:
                    restore(path)
                if rc2 == 0:
                    rep.survived.append(rec)
                    all_survived.append({**rec, "why": "tests-green"})
                else:
                    rep.killed += 1   # 复验杀死（首次绿是抖动）
            else:
                rep.killed += 1
            if (i + 1) % 20 == 0:
                print(f"   {i + 1}/{len(mutants)} "
                      f"(杀 {rep.killed} 活 {len(rep.survived)} "
                      f"挂 {len(rep.timeout)})")
        results[rel] = rep
        report_path.write_text(json.dumps(
            {"results": {k: vars(v) for k, v in results.items()},
             "survived": all_survived}, ensure_ascii=False, indent=1))
        kill = rep.killed / rep.total * 100 if rep.total else 100
        print(f"== {rel}: 杀伤率 {kill:.0f}% "
              f"({rep.killed}/{rep.total}，活 {len(rep.survived)} "
              f"挂 {len(rep.timeout)})")
    # 总表
    tot = sum(r.total for r in results.values())
    kil = sum(r.killed for r in results.values())
    print(f"\n总杀伤率：{kil / tot * 100 if tot else 100:.1f}% "
          f"({kil}/{tot})；存活 {len(all_survived)} → {report_path}")
    return {"kill_rate": kil / tot if tot else 1.0,
            "survived": all_survived}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", help="组名（security/writetools/sandbox/session）")
    ap.add_argument("--files", nargs="*", help="显式文件列表")
    ap.add_argument("--report", default=None)
    ap.add_argument("--from-idx", type=int, default=0,
                    help="跳过前 N 个变异（分段跑大文件）")
    ap.add_argument("--max", type=int, default=0,
                    help="本段最多 N 个变异（0=不限）")
    args = ap.parse_args()
    files: list[str] = []
    if args.targets:
        files += GROUPS[args.targets]
    if args.files:
        files += args.files
    if not files:
        ap.error("--targets 或 --files 必给其一")
    # 2026-12-17 实证坑：本脚本就地改源码、靠 git checkout 还原——目标文件若有未提交改动，
    # 「还原」会把你的改动抹掉；后台扫描被掐（timeout/kill -9）时变异体会留在工作树里，
    # 随后 git add -A 就把突变的源码提交推走了（13c28ee 事故）。→ ①目标文件必须干净；
    # ②atexit/SIGTERM 兜底还原；③收尾复核零变更。生产纪律仍是在独立 worktree 跑。
    import atexit
    import signal
    import sys

    def _restore_all() -> None:
        for rel in files:
            try:
                restore(REPO / rel)
            except Exception:                        # noqa: BLE001
                pass
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *files],
                           cwd=REPO, capture_output=True, text=True).stdout.strip()
    if dirty:
        print("!! 目标源文件有未提交改动，突变扫描会把它当「原文件」并在还原时抹掉：\n" + dirty)
        print("   先 commit / git checkout -- <file>，或到独立 worktree 跑（生产纪律）。")
        return 2
    atexit.register(_restore_all)
    for _sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(_sig, lambda *_: (atexit._run_exitfuncs(), sys.exit(143)))  # type: ignore[attr-defined]
        except (ValueError, AttributeError, OSError):
            pass
    REPO.mkdir(exist_ok=True)
    rp = REPO / (args.report or
                 f"reports/mutate-{int(time.time())}.json")
    rp.parent.mkdir(exist_ok=True)
    print(f"测试解释器：{PY}")
    out = scan(files, rp, from_idx=args.from_idx, max_n=args.max)
    _restore_all()
    left = subprocess.run(["git", "status", "--porcelain", "--", *files],
                          cwd=REPO, capture_output=True, text=True).stdout.strip()
    if left:
        print("!! 收尾复核：目标文件仍有变更（还原失败？）——务必 git diff 核对后再提交：\n" + left)
    return 0 if out["kill_rate"] >= 0.85 else 1


if __name__ == "__main__":
    raise SystemExit(main())
