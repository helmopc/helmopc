"""agent 角色注册表（承袭前身/profile.py 的 registry.yaml + md 两级注入）。

接入一个新角色 = profiles/registry.yaml 一条 + profiles/<name>.md 一份，零代码。
角色正文渲染进会话工作区 CLAUDE.md（rotate 后仍生效），不用
--append-system-prompt 双通道。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import yaml

from .util import get_logger

log = get_logger(__name__)


@dataclass
class Profile:
    name: str
    description: str = ""
    profile_md: str = ""
    match_keywords: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    effort: str = "high"
    model: str | None = None
    timeout_s: int = 3600
    # 双信号判死阈值：stdout 事件行 + transcript mtime 双静默超过该值才杀。
    stall_timeout_s: int = 30 * 60
    # 工具调用轮次上限（None=不限制）→ claude --max-turns，收敛闸。
    max_turns: int | None = None
    # Task 子代理单次超时（秒）→ loadn --task-timeout；None=跟随引擎缺省
    # （常量 3600 / 环境变量 HELMOPC_TASK_TIMEOUT_S）。写死的 300s 把长审稿 /
    # 调研类子代理掐掉、成果不回传（用户多轮反馈「要做成可配」）。
    task_timeout_s: int | None = None
    # 上下文膨胀轮换阈值（input tokens；None=禁用轮换）。
    rotate_input_tokens: int | None = 400_000
    # 内建工具黑名单（WebSearch/WebFetch/Task 等）→ 会话 .claude/settings.json
    # permissions.disallow 注入；管理面 Tools tab 可视化编辑。
    disallowed_tools: list[str] = field(default_factory=list)
    # W1-b 三态工具矩阵（v1.1 §6.2）：
    #   allow → permissions.allow（直通）；deny → disallow（现状管道）；
    #   ask → loadn 引擎 PermissionEngine 原生；claude 侧由 PreToolUse 钩子拦。
    tools: dict = field(default_factory=dict)
    # 执行引擎（engines/ 注册名：claude|loadn|opencode）；None=继承
    # config.yaml engines.default（灰度默认翻一处即全量切换）。
    engine: str | None = None
    # ---- 团队控制面（2026-12-16 复查）----
    # Task 工具 schema 员工表详略：full=带职责（团队类型默认）；compact=只给头衔
    task_type_help: str = ""          # ""=按任务类型自动（team→full，其余 compact）
    # 完工门：team=团队完工门（任务单终态/REPORT 评审结论/评审岗派发，引擎侧确定性）
    completion_gate: str = ""
    # 团队预算熔断：{max_dispatch, max_tokens, max_hours}（0/缺省=不限）
    team_budget: dict = field(default_factory=dict)

    def render_context(self) -> str:
        return self.profile_md


# 团队预算熔断缺省（registry profiles.team.team_budget 的种子；引擎 TeamBudget 读 max_*，0=不限）。
# 2026-12-17 从 40/4M/8h 上调：一轮三路只读审查子代理就吃 9M token，预算熔断把完工门
# 要求的评审派单也拒了（两门互锁）。opencode 的 tokens 含 cache 读写，审查/大仓任务消耗快。
# 2026-12-17 二次：token 20M→60M——用量改为 max_hours 兼任的滚动窗口（此前终身累计），
# 一个重审查会话一天 7 次派单就是 31M，20M/窗仍会卡死；旧缺省（两代）升级时一次性抬到新缺省。
TEAM_BUDGET_DEFAULT: dict = {"max_dispatch": 80, "max_tokens": 60_000_000, "max_hours": 16}
# v0.7.99 写入的旧缺省（40/400 万/8）——升级时仍是它的条目一次性抬到 TEAM_BUDGET_DEFAULT（用户改过的不动）
TEAM_BUDGET_LEGACY_DEFAULT: dict = {"max_dispatch": 40, "max_tokens": 4_000_000, "max_hours": 8}
# 历代缺省（升级迁移识别用）：80/20M/16h 是 v0.7.101 的缺省（终身累计口径下不够用）
TEAM_BUDGET_LEGACY_DEFAULTS: tuple[dict, ...] = (
    TEAM_BUDGET_LEGACY_DEFAULT,
    {"max_dispatch": 80, "max_tokens": 20_000_000, "max_hours": 16},
)


def team_budget_yaml(tb: dict | None = None, indent: str = "    ") -> str:
    """dict → registry.yaml 片段（opc_bootstrap 种子与补丁共用，避免两份手写漂移）。"""
    tb = tb or TEAM_BUDGET_DEFAULT
    return (f"{indent}team_budget:\n{indent}  max_dispatch: {int(tb.get('max_dispatch') or 0)}\n"
            f"{indent}  max_tokens: {int(tb.get('max_tokens') or 0)}\n"
            f"{indent}  max_hours: {tb.get('max_hours', 0)}\n")


_REGISTRY: dict[str, Profile] | None = None

# 收敛四键的 registry 缺省值（单一真源）：条目缺键/被「恢复默认」弹掉后，
# load_registry 按这里回落。设置面 get_settings 原样透出给前端做占位/确认文案。
PROFILE_DEFAULTS = {"timeout_s": 3600, "stall_timeout_s": 1800, "max_turns": None,
                    "task_timeout_s": None}   # None = 跟随引擎缺省（不传旗标）


def load_registry() -> dict[str, Profile]:
    global _REGISTRY
    if _REGISTRY is not None:
        return _REGISTRY
    reg: dict[str, Profile] = {}
    from .config import behavior_file
    path = behavior_file("profiles", "registry.yaml")
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError):
        data = {}
    for name, spec in (data.get("profiles") or {}).items():
        if not isinstance(spec, dict):
            continue
        md_path = behavior_file("profiles", spec.get("profile", f"{name}.md"))
        try:
            md = md_path.read_text()
        except OSError:
            md = ""
            log.warning("profile %s 的正文缺失：%s", name, md_path)
        rotate = spec.get("rotate") or {}
        reg[name] = Profile(
            name=name,
            description=spec.get("description", ""),
            profile_md=md,
            match_keywords=[str(k) for k in spec.get("match_keywords") or []],
            skills=[str(s) for s in spec.get("skills") or []],
            effort=spec.get("effort", "high"),
            model=spec.get("model"),
            timeout_s=int(spec.get("timeout_s", PROFILE_DEFAULTS["timeout_s"])),
            stall_timeout_s=int(spec.get("stall_timeout_s",
                                         PROFILE_DEFAULTS["stall_timeout_s"])),
            max_turns=(int(spec["max_turns"]) if spec.get("max_turns") else None),
            task_timeout_s=(int(spec["task_timeout_s"])
                            if spec.get("task_timeout_s") else None),
            rotate_input_tokens=(int(rotate["input_tokens"])
                                 if isinstance(rotate, dict) and rotate.get("input_tokens")
                                 else 400_000),
            disallowed_tools=[str(t) for t in spec.get("disallowed_tools") or []],
            tools={k: [str(x) for x in v] for k, v in (spec.get("tools") or {}).items()
                   if k in ("allow", "ask", "deny")},
            engine=(str(spec["engine"]) if spec.get("engine") else None),
            task_type_help=str(spec.get("task_type_help") or ""),
            completion_gate=str(spec.get("completion_gate") or ""),
            team_budget={k: v for k, v in (spec.get("team_budget") or {}).items()
                         if k in ("max_dispatch", "max_tokens", "max_hours")},
        )
    if not reg:
        reg["assistant"] = Profile(name="assistant", description="通用助手（内置兜底）")
    _REGISTRY = reg
    return reg


def reset_cache() -> None:
    """registry.yaml 被管理面改写后调用，下轮 load_registry 重读。"""
    global _REGISTRY
    _REGISTRY = None


def get(name: str) -> Profile:
    reg = load_registry()
    if name in reg:
        return reg[name]
    log.warning("未知 profile %s，回落 assistant", name)
    return reg.get("assistant", Profile(name="assistant"))


def auto_match(text: str) -> Profile:
    """关键词命中数选角色，全零落 assistant（承袭前身 auto_match 语义）。"""
    reg = load_registry()
    best, best_hits = None, 0
    for p in reg.values():
        hits = sum(1 for kw in p.match_keywords if kw and kw.lower() in text.lower())
        if hits > best_hits:
            best, best_hits = p, hits
    return best if best else reg.get("assistant", Profile(name="assistant"))
