"""SubagentManager（工程详设 §4.7）：Task 工具 → 独立 AgentCore 实例池。

上下文隔离是它存在的全部意义：子代理独立 transcript/独立压缩，主上下文
只进 final text（≤TASK_OUTPUT_MAX_CHARS）。默认工具集不含 Task（禁递归）；
信号量并发 SUBAGENT_CONCURRENCY。用途型 subagent_type：
  general（默认子集）| explore（只读扇出搜索）| plan（架构设计）
+ 自定义类型（.claude/agents/*.md 经 agent_defs.load_agent_defs 注入
extra_types，项目级同名覆盖内建；frontmatter 可带 tools/model）。
planner（core/plan.py）仍只产内建三类型——自定义类型不经并行拆分调度。
"""
from __future__ import annotations

import asyncio
import math
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from helmopc import loadn_home
from helmopc.constants import (
    AGENT_NAME_POOL,
    SUBAGENT_CONCURRENCY,
    SUBAGENT_HEAL_429_BACKOFF_S,
    SUBAGENT_HEAL_BACKOFF_S,
    SUBAGENT_HEAL_MAX,
    SUBAGENT_HEAL_MAX_ENV,
    SUBAGENT_IDLE_GUARD_S,
    SUBAGENT_IDLE_POLL_S,
    SUBAGENT_MAX_TURNS_CAP,
    TASK_OUTPUT_MAX_CHARS,
    TASK_TIMEOUT_ENV,
    TASK_TIMEOUT_MAX_S,
    TASK_TIMEOUT_S,
)
from helmopc.core.loop import AgentCore, LoopSettings
from helmopc.tools.base import Tool, ToolContext, ToolError
from helmopc.util import get_logger

log = get_logger(__name__)

# 子代理思考低频转发（2026-10-12）：thinking 不再全吞——聚合成块、
# 时间/字数双阈值节流外发，收尾兜底冲刷。主控端看到的是「子N 思考中…
# 已 N 字」折叠卡（每块 ≤SUB_THINK_BLOCK_CAP 字，cum 为该子代理累计），
# 完整思考在 Agent 视角（agentFilter）下按归属展开——既保留过程感，
# 又不重蹈「多子代理交错糊成一团」的覆辙。
SUB_THINK_FLUSH_S = 20.0        # 距上次冲刷 ≥20s
SUB_THINK_FLUSH_CHARS = 4000    # 或缓冲累计 ≥4000 字
SUB_THINK_BLOCK_CAP = 8000      # 单块截断上限（cum 仍按全量计）

# 子代理文字转发（2026-10-13）：text 不再整体吞掉。实况归因：子代理全程
# 只有 thinking+tool_use 转发、TextBlock 按「噪声」丢弃（final text 只靠
# 收尾 Task 结果卡回传），长任务运行期主控端零文字反馈，用户看到的就是
# 「子代理没有文字输出」。修复：assistant 轮里的 TextBlock 即时外发
# subagent_text 事件（无节流——文字是交付物本体，不同于思考的噪声面），
# 单块截断 SUB_TEXT_BLOCK_CAP；宿主渲染成带「子N」归属的文字卡，收尾
# Task 结果卡照旧（官方回传，双通道不冲突）。
SUB_TEXT_BLOCK_CAP = 8000       # 单块截断上限

# ---- 执行面（2026-12-16 团队功能复查 A2–A5/B1–B3/C4）----
DEFAULT_MAX_TURNS = 100          # 内建类型缺省轮次上限（员工 def max_turns 可覆盖，0=不限）；
                                 # 12-26 调研会话 7 次派单死在 50 轮——配合自愈续跑（撞上限即接着跑）
TASK_TYPE_HELP_ENV = "HELMOPC_TASK_TYPE_HELP"   # full|compact（宿主按任务类型下发；非 team 会话精简）
TEAM_BUDGET_ENV = "HELMOPC_TEAM_BUDGET"         # JSON：团队预算熔断（宿主按 agent_runs 汇总下发）
SOFT_BUDGET_RATIO = 0.85         # 软停：预算用到此比例即注入「收束并交付」提示
PARTIAL_TEXT_CAP = 4000         # 超时/非正常结束时回填的最后正文上限

# 五节交接契约模板（def/入参要求 five_section 时追加在 SUBAGENT_PROMPT 之后；
# 引擎侧 helmopc.core.handoff 对最终文本做确定性校验并在结果前置机器头）
HANDOFF_TEMPLATE = """
## 回传格式（五节交接契约，必须全部包含、按此顺序、标题原样）
## 结论
一两句话：做成了什么 / 没做成什么。
## 交付物
每行 `- <路径或名称>：<说明>`；写了文件就给真实路径（相对工作区）。
## 证据
可复查的依据：命令输出摘要、行号、数字、来源链接。
## 未完成与原因
未完成项逐条 + 原因；全部完成则写「无」。
## 建议下一步
给派发方的下一步建议（可写「无」）。
规则：「阻塞：」只能是全文第一行；「未完成」节不得写「已完成/已测试」。"""

SUBAGENT_PROMPT = """你是被派来独立完成一项子任务的 agent。纪律：
- 你的最终回复就是给派发方的全部交付物——只返回最终结果原文（结论/清单/
  路径/数据），不寒暄、不解释过程、不附工作日志。
- 结果要自包含：派发方看不到你的中间过程，需要的证据（文件路径、行号、
  数字）必须写进最终回复。
- 完成即收束；无法完成时返回「阻塞：<原因>」一行。
- 工具面里没有 Skill 工具时不要尝试加载技能（上下文里的技能索引仅供
  参考）；需要其方法论就用 Read 读对应 SKILL.md，或在阻塞说明里写明。
"""

# 各用途的工具面（全部无 Task——禁递归）
GENERAL_TOOLS = ["Bash", "Read", "Write", "Edit", "Grep", "Glob",
                 "WebFetch", "WebSearch", "TodoWrite"]
EXPLORE_TOOLS = ["Read", "Grep", "Glob", "Bash", "WebFetch"]   # Bash 只读用法靠提示约束
PLAN_TOOLS = ["Read", "Grep", "Glob", "WebFetch"]

SUBAGENT_TYPES = {
    "general": {"tools": GENERAL_TOOLS,
                "system_add": "你是通用子代理，动手完成子任务并返回结果。"},
    "explore": {"tools": EXPLORE_TOOLS,
                "system_add": "你是只读探索子代理：扇出搜索、快速定位，只返回"
                              "结论与出处（文件:行号），不修改任何文件。"},
    "plan": {"tools": PLAN_TOOLS,
             "system_add": "你是架构设计子代理：产出实施计划（步骤/文件/风险），"
                           "只读调研，不修改任何文件。"},
}


def check_task_timeout(value, src: str) -> float | None:
    """取值校验：**0 = 不限（返回 None）**；其余正数且 ≤ TASK_TIMEOUT_MAX_S；坏值抛 ValueError（带来源名）。"""
    if isinstance(value, bool):
        raise ValueError(f"{src} 需为数字（收到 {value!r}）")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{src} 需为数字（收到 {value!r}）") from None
    if v == 0:
        return None
    if not 0 < v <= TASK_TIMEOUT_MAX_S:
        raise ValueError(f"{src} 需在 0-{TASK_TIMEOUT_MAX_S} 秒（0=不限；收到 {value!r}）")
    return v


def resolve_task_timeout(explicit: float | None = None) -> float | None:
    """Task 子代理单次超时（秒）的生效值——全部配置面的单一解析点；**None = 不限**。

    优先级高→低：explicit（`--task-timeout` / 档案 task_timeout_s——调用方
    写错该当场知道，抛 ValueError）> 环境变量 HELMOPC_TASK_TIMEOUT_S（进程级
    缺省；坏值告警后回常量——环境变量写错不该让所有会话起不来）>
    常量 TASK_TIMEOUT_S。返回值既是缺省预算也是单次调用（Task 入参
    timeout_s）的封顶；0 在任何一层都表示不限（2026-12-26：子任务以全面完成
    为主，活性由首响超时 / STALL 判死 / 轮次上限×自愈次数 / 团队预算兜底）。
    """
    if explicit is not None:
        return check_task_timeout(explicit, "task_timeout_s")
    raw = os.environ.get(TASK_TIMEOUT_ENV)
    if raw not in (None, ""):
        try:
            return check_task_timeout(raw.strip(), TASK_TIMEOUT_ENV)
        except ValueError as e:
            log.warning("%s 忽略（%s）——回缺省 %ss", TASK_TIMEOUT_ENV, e, TASK_TIMEOUT_S)
    return check_task_timeout(TASK_TIMEOUT_S, "TASK_TIMEOUT_S")


def resolve_heal_max(explicit: int | None = None) -> int:
    """自愈续跑次数上限：explicit > 环境变量 SUBAGENT_HEAL_MAX_ENV > 常量 SUBAGENT_HEAL_MAX。
    取整后夹到 0–10（0 = 关闭自愈；坏值告警回缺省）。"""
    if explicit is not None:
        return max(0, min(int(explicit), 10))
    raw = os.environ.get(SUBAGENT_HEAL_MAX_ENV)
    if raw not in (None, ""):
        try:
            return max(0, min(int(str(raw).strip()), 10))
        except ValueError:
            log.warning("%s 忽略（%r）——回缺省 %d", SUBAGENT_HEAL_MAX_ENV, raw, SUBAGENT_HEAL_MAX)
    return SUBAGENT_HEAL_MAX


# ---- 自愈续跑（2026-12-26）：子代理非正常结束不再把错误原样抛回 lead 等人工重派——
# 同一子会话接着跑（transcript 保留，不从头重做），最多 heal_max 次。可自愈的只有
# 「再来一次可能就好了」的终态：轮次上限、限流 429、网关 5xx、首响超时、断流；
# 用户 stop / 配置了预算的超时 / 计费类 429 / 上下文溢出（走压缩自救）/ internal
# error 一律不自愈（再来也是同样结果，或会违背用户明确意图）。
@dataclass
class HealVerdict:
    reason: str
    delay_s: float


_BILLING_MARKS = ("余额不足", "无可用资源包", "充值", "欠费", "insufficient_quota",
                  "insufficient quota", "exceeded your current quota", "billing")
_TRANSIENT_MARKS = ("timeouterror", "首响超时", "timed out", "connection",
                    "connectionreset", "remotedisconnected", "readtimeout", "挂死判死")


class _IdleKill(Exception):
    """不限时模式的看门狗：子代理零输出超过 SUBAGENT_IDLE_GUARD_S。"""


async def _await_alive(run, last_ev: list[float], idle_s: float,
                       poll_s: float | None = None):
    """await run，期间每 poll_s 看一眼 last_ev[0]：零输出超过 idle_s → 取消 run 并抛 _IdleKill。
    外部取消（用户 stop）原样传播并连带取消 run。poll_s 缺省在调用时取常量（可被测试改写）。"""
    if poll_s is None:
        poll_s = SUBAGENT_IDLE_POLL_S
    task = asyncio.ensure_future(run)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=poll_s)
            if task in done:
                return task.result()
            if idle_s and time.monotonic() - last_ev[0] > idle_s:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):   # noqa: BLE001 — 清理取消痕迹
                    pass
                raise _IdleKill(f"网关挂死判死（子代理零输出 >{idle_s:.0f}s）") from None
    except asyncio.CancelledError:
        task.cancel()
        raise


def heal_verdict(summary, heal_max: int, attempt: int):
    """非正常结束 → HealVerdict（续跑）或 None（不续）。

    12-26 竞品调研会话 34 次派单 18 次非正常结束：轮次上限 7 / 429 限流 9 /
    首响超时 2——全部是「再跑一次就能继续」的终态，此前却只能由 lead 手工重派。"""
    if summary.subtype == "success" or getattr(summary, "stopped", False):
        return None
    if attempt >= heal_max:
        return None
    err = str(summary.error or "")
    if summary.subtype == "error_max_turns":
        return HealVerdict("轮次上限", 0.0)
    if summary.subtype != "error_during_execution":
        return None
    if err.startswith("stream interrupted"):
        return HealVerdict("断流", SUBAGENT_HEAL_BACKOFF_S)
    if not err.startswith("provider error") or "压缩自救失败" in err:
        return None
    body = err.split("provider error:", 1)[1]
    low = body.lower()
    if any(m in low for m in _BILLING_MARKS):
        return None                      # 没余额：续跑只是空转
    from helmopc.providers.retry import classify_error
    if classify_error(body).get("reason") == "context_overflow":
        return None                      # 溢出走压缩自救/轮换，不是自愈的事
    if re.search(r"http 429\b", low):
        return HealVerdict("限流 429", SUBAGENT_HEAL_429_BACKOFF_S * (2 ** attempt))
    if re.search(r"http 5\d\d\b", low) or "overloaded" in low:
        return HealVerdict("网关 5xx", SUBAGENT_HEAL_BACKOFF_S)
    if any(m in low for m in _TRANSIENT_MARKS):
        return HealVerdict("网关超时/断连", SUBAGENT_HEAL_BACKOFF_S)
    return None


def heal_prompt(reason: str, hmode: str) -> str:
    tail = ("完成后严格按五节交接契约回传完整最终结果"
            if hmode == "five_section" else "完成后回传完整最终结果")
    return (f"【系统·自愈续跑】上一轮因「{reason}」中断（非你之过）。请基于本会话已有的"
            f"进展继续完成原任务：不要从头重做，已取到的材料与已写的内容直接沿用；{tail}。"
            "若原任务确已完成，直接回传完整最终结果即可。")


def _merge_usage(dst: dict, src: dict) -> None:
    for k, v in (src or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            dst[k] = dst.get(k, 0) + v


def _type_help_mode() -> str:
    """Task 工具 schema 里员工表的详略：full=带职责（≤160 字/人）；compact=只给
    「名=部门·头衔」。24 人 × 160 字 ≈ 3k token 每轮进所有带 Task 会话的请求
    （2026-12-16 复查 B3）——宿主对非团队任务类型下发 compact。"""
    m = (os.environ.get(TASK_TYPE_HELP_ENV) or "full").strip().lower()
    return m if m in ("full", "compact") else "full"


def prompt_hash(prompt: str) -> str:
    """幂等键：sha256(prompt)[:16]（宿主 agent_runs UNIQUE(session,turn,hash)）。"""
    import hashlib
    return hashlib.sha256((prompt or "").encode("utf-8", "replace")).hexdigest()[:16]


def _int_or_none(v) -> int | None:
    try:
        if v is None or v == "":
            return None
        return int(v)
    except (TypeError, ValueError):
        return None


class TeamBudget:
    """团队预算熔断（C4）：宿主按 agent_runs 汇总下发基线（used_*），本 manager
    记本轮增量；max_* 为 0 = 不限。exhausted → TaskTool 拒绝新派发；
    warning（≥80%）→ 结果头附一行提醒。"""

    def __init__(self, data: dict | None) -> None:
        d = data or {}
        self.max_dispatch = _int_or_none(d.get("max_dispatch")) or 0
        self.max_tokens = _int_or_none(d.get("max_tokens")) or 0
        self.max_hours = float(d.get("max_hours") or 0) or 0.0
        self.used_dispatch = _int_or_none(d.get("used_dispatch")) or 0
        self.used_tokens = _int_or_none(d.get("used_tokens")) or 0
        self.used_hours = float(d.get("used_hours") or 0) or 0.0
        self.window_hours = float(d.get("window_hours") or 0) or 0.0   # 宿主用量窗口（0=终身累计）

    @classmethod
    def from_env(cls) -> TeamBudget:
        import json as _json
        raw = os.environ.get(TEAM_BUDGET_ENV, "").strip()
        if not raw:
            return cls(None)
        try:
            return cls(_json.loads(raw))
        except ValueError:
            return cls(None)

    def _ratio(self) -> float:
        rs = []
        if self.max_dispatch:
            rs.append(self.used_dispatch / self.max_dispatch)
        if self.max_tokens:
            rs.append(self.used_tokens / self.max_tokens)
        if self.max_hours:
            rs.append(self.used_hours / self.max_hours)
        return max(rs) if rs else 0.0

    def exhausted(self) -> bool:
        return self._ratio() >= 1.0

    def warning(self) -> bool:
        return 0.8 <= self._ratio() < 1.0

    def note(self) -> str:
        win = f"（近 {self.window_hours:g}h 滚动窗口）" if self.window_hours else ""
        return (f"[团队预算] 已用 派单 {self.used_dispatch}/{self.max_dispatch or '∞'}、"
                f"token {self.used_tokens}/{self.max_tokens or '∞'}、"
                f"小时 {self.used_hours:.2f}/{self.max_hours or '∞'}{win}")

    def record(self, duration_s: float, usage: dict) -> None:
        self.used_dispatch += 1
        self.used_hours += max(0.0, duration_s) / 3600.0
        if usage:
            self.used_tokens += int(sum((usage.get(k) or 0) for k in (
                "input_tokens", "cache_read_input_tokens",
                "cache_creation_input_tokens", "output_tokens")))


class SubagentManager:
    def __init__(self, *, registry, provider_factory, cwd: Path,
                 session_id: str, home: Path | None = None,
                 extra_types: dict | None = None,
                 model_provider_factory=None,
                 task_timeout_s: float | None = None,
                 heal_max: int | None = None,
                 parent_permission_mode: str = "bypassPermissions",
                 parent_deny: list | None = None,
                 hooks=None) -> None:
        # registry：helmopc.tools.ToolRegistry（拿工具实例）
        # provider_factory：() -> Provider（子代理独立 provider 连接）
        # extra_types：自定义类型（.claude/agents/*.md，项目级覆盖同名内建）
        # model_provider_factory：(model: str) -> Provider（frontmatter 带
        #   model 的自定义类型用；None = 回落 provider_factory）
        # task_timeout_s：Task 单次超时（秒）；None = 按环境变量 / 常量解析；0 = 不限
        # heal_max：子代理非正常结束自动续跑次数上限；None = 按环境变量 / 常量
        # parent_permission_mode / parent_deny：父会话权限模式与 disallow
        #   （子代理继承——此前子代理固定 bypass 且不吃 profile disallow）
        # hooks：父 HookRunner（共享扩展 handler；None = 子代理自建）
        self.registry = registry
        self.provider_factory = provider_factory
        self.cwd = Path(cwd)
        self.session_id = session_id
        self.home = home
        self.task_timeout_s: float | None = resolve_task_timeout(task_timeout_s)
        self.heal_max = resolve_heal_max(heal_max)
        self.types = {**SUBAGENT_TYPES, **(extra_types or {})}
        # 自定义类型键集（org 数字员工 def 等）：点名派发时人卡合一的判据
        self.custom_types = set(extra_types or {})
        self.model_provider_factory = model_provider_factory
        self.parent_permission_mode = parent_permission_mode or "bypassPermissions"
        self.parent_deny = sorted(set(parent_deny or []))
        self.hooks = hooks
        self.dispatch_log: list[dict] = []        # 本轮派发记录（团队完工门读）
        self.budget = TeamBudget.from_env()
        self._sem = asyncio.Semaphore(SUBAGENT_CONCURRENCY)
        self._n = 0
        self._used_names: set[str] = set()
        # DW-11：agent defs 目录指纹（脏检查基准；extra_types 即装配时快照，
        # 首次构造只记指纹不重载，之后仅目录真变化才 refresh_types）
        self._defs_sig: tuple | None = self._defs_signature()

    # ---------------- DW-11：员工名单热更新 ----------------
    def _defs_signature(self) -> tuple:
        """agent def 目录指纹（文件路径+mtime）：未变零重载。"""
        from helmopc import loadn_home
        from helmopc.core import trust
        bases = [(self.home or loadn_home()) / "agents",
                 Path.home() / ".claude" / "agents"]
        try:
            if trust.gate(self.cwd)[0]:
                bases += [self.cwd / ".loadn" / "agents",
                          self.cwd / ".agent" / "agents",
                          self.cwd / ".claude" / "agents"]
        except Exception:                       # noqa: BLE001 指纹失败=每次重载（安全侧）
            pass
        sig: list[tuple[str, int]] = []
        for b in bases:
            try:
                for f in sorted(b.glob("*.md")):
                    sig.append((str(f), f.stat().st_mtime_ns))
            except OSError:
                continue
        return tuple(sig)

    def refresh_types(self, *, force: bool = False) -> bool:
        """数字员工热更新：agent defs 目录变化时重载类型表。

        存量会话的可派名单原先在装配时快照（__init__ 的 extra_types），
        之后新增的 org 员工对旧会话不可见（DW-11 复盘：@新员工 派不动，
        只能新开会话）。本方法由 TaskTool.input_schema 访问与 task()
        入口按指纹脏检查调用——员工 def 落盘后，下一轮工具面枚举/下一次
        点名派发即可见，无需重启会话。"""
        sig = self._defs_signature()
        if not force and sig == self._defs_sig:
            return False
        from helmopc import loadn_home
        from helmopc.core.agent_defs import load_agent_defs
        defs = load_agent_defs(self.cwd, (self.home or loadn_home()) / "agents")
        self.types = {**SUBAGENT_TYPES, **defs}
        self.custom_types = set(defs)
        self._defs_sig = sig
        return True

    def _child_permission_mode(self, conf: dict) -> str:
        """子代理权限模式：def `permission_mode` > 父模式；子不得比父宽（父非
        bypass 时子 def 写 bypass 夹回父模式）。"""
        want = str(conf.get("permission_mode") or "").strip()
        parent = self.parent_permission_mode or "bypassPermissions"
        if not want or want == parent:
            return parent
        if parent != "bypassPermissions" and want == "bypassPermissions":
            return parent
        return want

    def _effective_max_turns(self, conf: dict, explicit: int | None) -> int | None:
        """轮次上限：入参（只能调小）< def max_turns < DEFAULT_MAX_TURNS；封顶 CAP；
        def max_turns=0 → 不限（None，入参给了就按入参）。"""
        raw = _int_or_none(conf.get("max_turns"))
        mt = DEFAULT_MAX_TURNS if raw is None else raw
        if explicit is not None:
            mt = min(mt, max(1, explicit)) if mt else max(1, explicit)
        if not mt:
            return None
        return max(1, min(mt, SUBAGENT_MAX_TURNS_CAP))

    def _pick_name(self, forced: str | None = None) -> str:
        """子代理取名：forced（点名员工名）优先直用；否则临时工池优先
        （temp_pool.json 按文件序 FIFO——webui 单写者按最久未出勤重排），
        池空回落 AGENT_NAME_POOL 确定性轮转；同回合撞名追加「·N」。

        池文件由 webui recruit/retire/出勤回写全量重写（单写者），引擎侧
        只读零竞态。此前是 random.sample 随机取样（设计稿写的是 FIFO，
        且 used_at 从未被写——两头都不成立）。"""
        if forced:
            # 点名员工（自定义类型）不加「·N」后缀：身份唯一键是 (turn, sub_N)，
            # 同一员工一轮内多次派发仍是同一个人——后缀会让宿主/Agent 视图把
            # 「周砚·2」当成另一个人（2026-12-16 协作展示批）；池名仍按原规则防撞
            if forced in self.custom_types:
                return forced
            name = forced if forced not in self._used_names \
                else f"{forced}·{self._n}"
            self._used_names.add(name)
            return name
        base = None
        pool, _profiles = self._temp_pool()
        for cand in pool:                   # FIFO：文件序=最久未出勤优先
            if cand not in self._used_names:
                base = cand
                break
        if base is None:
            base = AGENT_NAME_POOL[(self._n - 1) % len(AGENT_NAME_POOL)]
        name = base if base not in self._used_names else f"{base}·{self._n}"
        self._used_names.add(name)
        return name

    def _temp_pool(self) -> tuple[list[str], dict[str, dict]]:
        """读 $HELMOPC_HOME/temp_pool.json → (names, profiles)。

        profiles={name: {mbti, traits, brief}}（旧格式无 profiles → 空）；
        缺文件/坏 JSON=空池，静默回落。"""
        import json as _json
        try:
            raw = (self.home or loadn_home()).joinpath(
                "temp_pool.json").read_text(encoding="utf-8")
            data = _json.loads(raw)
            names = data.get("names")
            names = [str(n)[:32] for n in names if str(n).strip()] \
                if isinstance(names, list) else []
            prof = data.get("profiles")
            profiles = ({str(k): v for k, v in prof.items() if isinstance(v, dict)}
                        if isinstance(prof, dict) else {})
            return names, profiles
        except (OSError, ValueError, AttributeError):
            return [], {}

    def _temp_pool_names(self) -> list[str]:
        return self._temp_pool()[0]

    def _temp_persona(self, name: str) -> str:
        """临时工人设块：池档案（mbti/traits/brief）→ system_add 前置。

        此前池工只有名字进 Task 卡、档案从不进提示——「召集要求：懂数据
        合规的法务助理」对子代理行为零影响（2026-12-08 审计 #5）。"""
        base = name
        if "·" in name and name.rsplit("·", 1)[1].isdigit():
            base = name.rsplit("·", 1)[0]
        p = self._temp_pool()[1].get(base)
        if not p:
            return ""
        head = f"你是{name}，本次任务的临时工。"
        if p.get("mbti"):
            head += f"性格：{p['mbti']}"
            head += f"（{p['traits']}）。" if p.get("traits") else "。"
        parts = [head]
        if p.get("brief"):
            parts.append(f"召集时的人物要求：{str(p['brief'])[:200]}")
        parts.append("工作要求：按上述性格与要求行事；结论要专业、可执行。")
        return "\n\n".join(parts)

    def _discover(self) -> dict:
        try:
            from helmopc.core.skills import discover_skills
            return discover_skills(self.cwd)
        except Exception:                       # noqa: BLE001 发现失败=无绑定面
            return {}

    def _bound_skills(self, conf: dict) -> dict:
        """绑定技能 ∩ 当前 cwd 可发现技能 → {name: SkillInfo}（受限 Skill
        工具的开放集）。"""
        sk = conf.get("skills") or []
        if not sk:
            return {}
        found = self._discover()
        return {n: found[n] for n in sk if n in found}

    def _bind_blocks(self, conf: dict) -> str:
        """DW-7 能力绑定块（skills/resources/memory → system_add 前置）。

        软边界声明：subagent 与主会话同 cwd 同进程——技能目录与资源 env
        物理上仍全量可见，本块以职责面声明约束模型行为（硬边界=独立
        workspace，backlog）。任一块为空即整块不注入（零开销）。
        技能面 fail-closed：绑定了但在当前环境找不到的技能也列出（标明
        不可用）——此前找不到就整块消失，限制静默失效（审计 #9）。"""
        blocks: list[str] = []
        sk = conf.get("skills")
        if sk:
            found = self._discover()
            rows = [f"- {found[n].name}：{str(found[n].description)[:120]}"
                    f"（SKILL.md：{found[n].path}；调 Skill 工具 command={n}"
                    f" 加载正文）"
                    for n in sk if n in found]
            missing = [str(n) for n in sk if n not in found]
            if rows or missing:
                lines: list[str] = []
                if rows:
                    lines.append("## 你的技能面（只可用下列技能）")
                    lines += rows
                    lines.append("未列出的技能不属于你的职责范围，请勿调用。")
                if missing:
                    lines.append("以下绑定技能在当前环境未安装、不可用："
                                 + "、".join(missing)
                                 + "——需要它们的任务请返回「阻塞：技能未安装」，"
                                   "不要用其他方式绕过。")
                blocks.append("\n".join(lines))
        rs = conf.get("resources")
        if rs:
            rows = []
            for item in rs:
                name, _, envs = str(item).partition(":")
                env_list = [e for e in envs.split("+") if e.strip()]
                if name.strip() and env_list:
                    rows.append(f"- {name}：环境变量 " + "、".join(env_list))
            if rows:
                blocks.append("## 你的资源面（职责内服务，值在环境变量中自取）\n"
                              + "\n".join(rows)
                              + "\n未列出的服务不属于你的职责范围。")
        mem = conf.get("memory")
        if mem:
            try:
                from helmopc import memorystore as _ms
                d = _ms.domain_dir_by_key(f"e:{mem}")
                es = _ms.entries_of(d) if d else []
            except Exception:                       # noqa: BLE001 存储缺失=无记忆
                es = []
            rows = [f"- {str(e.get('summary') or '')[:120]}" for e in es[-12:]]
            rows = [r for r in rows if r.strip() != "-"]
            if rows:
                blocks.append("## 岗位长期记忆（历次工作沉淀，延续既定惯例）\n"
                              + "\n".join(rows))
        return "\n\n".join(blocks)


    async def task(self, prompt: str, subagent_type: str = "general",
                   description: str = "", emit=None, *,
                   timeout_s: float | None = None,
                   max_turns: int | None = None,
                   handoff: str | None = None,
                   team_task: str | None = None) -> str:
        """跑一个子代理。emit 非空时外发 claude 形 Task 卡片事件（开始/结束）
        ——宿主 UI 渲染成工具卡，并行扇出期不再黑屏（2026-09-18：调研任务拆
        3 子代理跑 7 分钟零反馈的实况归因）。

        2026-12-16 团队功能复查：
        - 未知/停用员工名 → ToolError（此前静默回落 general + 临时工名，派给
          停用员工等于派出随机临时工，lead 毫不知情）；
        - 子代理继承父权限模式与 disallow（def permission_mode/disallowedTools
          可再收紧，不得放宽）；独立 ProcessSupervisor（Bash run_in_background
          可用）+ workspace + scratch_dir；def max_turns / 入参 max_turns；
        - 软停（预算 85% 注入收束提示）+ 超时/非正常结束回填【部分成果】；
        - 五节交接契约确定性校验（handoff=five_section：def handoff 或入参）
          → 结果前置机器头 `[handoff ok]` / `[handoff 未过｜…]`；
        - 结果事件附 `agent_run`（幂等键/usage/时长/契约状态）供宿主落
          agent_runs；dispatch_log 供团队完工门判定。
        - team_task：派单前任务单校验（不存在/终态/退回达上限 → ToolError，派单不发出）；
          回传后按结果自动落状态（状态机不变量见 team_task 模块末尾）；依赖未 done 提示拼在结果尾。
        """
        stype = str(subagent_type or "general").strip() or "general"
        if stype not in self.types:
            self.refresh_types()
        if stype not in self.types:
            raise ToolError(
                f"未知子代理类型/数字员工: {stype}（可用：{', '.join(sorted(self.types))}）"
                "——点名前确认员工在职（组织架构页可查），不要用相近名字代替；"
                "通用人力请显式 subagent_type=general")
        conf = self.types[stype]
        from helmopc.core.session import SessionManager

        # 预算（秒）：None = 不限（缺省，2026-12-26）。入参 timeout_s 只能调小；
        # 配了上限时它是整次派发（含自愈续跑）的总预算——续跑不翻倍。
        budget = self.task_timeout_s
        if timeout_s is not None:
            budget = float(timeout_s) if budget is None else min(float(timeout_s), budget)
        hmode = str(handoff or conf.get("handoff") or "free").strip()
        if hmode not in ("five_section", "free"):
            hmode = "free"
        mt = self._effective_max_turns(conf, max_turns)
        phash = prompt_hash(prompt)

        async with self._sem:
            self._n += 1
            t0 = time.time()
            started_iso = _iso_now()
            # 子会话 id 必须每次派发唯一：manager 每轮重建、_n 每轮从 1 起，
            # 此前 <sid>-sub<N> 跨轮碰撞——SessionManager.create 对同一
            # transcript 追加 init 并复用文件，replay_messages 又不以 init
            # 为界，新子代理继承同父会话此前所有 sub_N 的对话（审计 #2）。
            import uuid as _uuid
            sub_sid = f"{self.session_id}-sub{self._n}-{_uuid.uuid4().hex[:8]}"
            card_id = f"sub_{self._n}"
            # 人卡合一：subagent_type 命中自定义类型时 agent_name 用员工名
            agent_name = self._pick_name(
                forced=stype if stype in self.custom_types else None)
            dep_warn = ""
            if team_task:
                try:                                   # 任务单联动：派单即 doing（评审派单不改状态）
                    from helmopc.constants import TEAM_REVIEWER_TYPES
                    from helmopc.core import team_task as _tt
                    res = _tt.on_dispatch(self.cwd, str(team_task)[:16], agent_name,
                                          is_reviewer=stype in TEAM_REVIEWER_TYPES)
                    dep_warn = str(res.get("warn") or "")
                except ToolError:                    # 任务单不存在/终态/退回达上限 → 派单不发出
                    raise
                except Exception as e:                 # noqa: BLE001 联动失败不伤派单
                    log.warning("team_task on_dispatch 失败：%s", e)
            if emit is not None:
                from helmopc.types import Message as _Msg
                from helmopc.types import ToolUseBlock as _TUB
                await _fire_event(emit, {"type": "assistant", "message": _Msg(
                    role="assistant",
                    content=[_TUB(id=card_id, name="Task",
                                   input={"prompt": prompt[:300],
                                          "subagent_type": stype,
                                          "description": description,
                                          "agent_name": agent_name})])})
            session = SessionManager.create(
                self.cwd, title=description or sub_sid, home=self.home,
                parent_id=self.session_id, session_id=sub_sid)
            tool_names = conf.get("tools") or GENERAL_TOOLS
            tools = {name: self.registry.get(name) for name in tool_names
                     if self.registry.get(name) is not None}
            # DW-7 技能绑定可执行化：带绑定的员工开放受限 Skill 工具
            bound_skills = self._bound_skills(conf)
            if bound_skills:
                from helmopc.tools.skill import SkillTool
                tools["Skill"] = SkillTool(bound_skills)
            model = conf.get("model")
            provider = (self.model_provider_factory(model)
                        if self.model_provider_factory is not None
                        else self.provider_factory())
            # ---- 执行面装配（A2）：权限继承 / supervisor / workspace / 轮次
            from helmopc.core.permissions import PermissionEngine
            from helmopc.supervisor.process import ProcessSupervisor
            mode = self._child_permission_mode(conf)
            deny = sorted(set(self.parent_deny)
                          | {str(x) for x in (conf.get("disallowedTools") or [])})
            permissions = PermissionEngine.load(self.cwd, mode=mode,
                                                extra_deny=deny)
            sup = ProcessSupervisor()
            ctx = ToolContext(cwd=self.cwd, workspace=self.cwd, supervisor=sup)
            ctx.extras["scratch_dir"] = str(session.transcript.dir)
            meta: dict = {"agent_name": agent_name, "subagent_type": stype}
            if str(conf.get("bash") or "").strip() == "readonly":
                ctx.extras["bash_readonly"] = True      # 引擎侧只读门（A6）
                meta["bash_readonly"] = True
            rt = str(conf.get("risk_tier") or "").strip().upper()
            if rt in ("R0", "R1", "R2", "R3", "R4"):
                ctx.extras["risk_tier"] = rt            # policy-check R3/R4 门（C3）
                meta["risk_tier"] = rt
            ctx.extras["hook_meta"] = meta              # PreToolUse payload 附加字段
            core = AgentCore(
                provider=provider, tools=tools, session=session,
                cwd=self.cwd, permissions=permissions, hooks=self.hooks,
                settings=LoopSettings(
                    max_turns=mt, no_compact=False, permission_mode=mode,
                    soft_budget_s=(budget * SOFT_BUDGET_RATIO if budget else None)),
                ctx=ctx)
            # 用途 system 附加（ContextAssembler 的宪法之上）；DW-7
            # 能力绑定块（技能面/资源面/岗位记忆）置于用途之前；临时工
            # （非点名员工）再前置池档案人设（mbti/traits/brief）
            extra = conf["system_add"]
            if hmode == "five_section":
                extra = extra + "\n" + HANDOFF_TEMPLATE
            persona = ("" if stype in self.custom_types
                       else self._temp_persona(agent_name))
            for block in (self._bind_blocks(conf), persona):
                if block:
                    extra = block + "\n\n" + extra
            core.assembler = _PatchedAssembler(core.assembler, extra)
            core._skip_titlegen = True       # 子会话标题=description；后台 titlegen 会偷吃 provider 轮次

            # 归属转发（子N· 工具/thinking/text → 主 emit）
            fwd_emit = None
            if emit is not None:
                from helmopc.types import Message as _Msg
                from helmopc.types import TextBlock as _TXB
                from helmopc.types import ThinkingBlock as _TB
                from helmopc.types import ToolUseBlock as _TUB
                tag = f"子{self._n}"
                sub_n = self._n
                think_buf: list[str] = []
                think_len = 0
                think_total = 0
                last_flush = time.monotonic()

                async def _flush_think() -> None:
                    nonlocal last_flush, think_len
                    buf = "".join(think_buf)
                    think_buf.clear()
                    think_len = 0
                    if not buf:
                        return
                    last_flush = time.monotonic()
                    await _fire_event(emit, {
                        "type": "subagent_thinking", "n": sub_n,
                        "text": buf[:SUB_THINK_BLOCK_CAP],
                        "cum": think_total})

                async def fwd_emit(ev: dict) -> None:
                    nonlocal think_total, think_len
                    t = ev.get("type")
                    if t == "assistant":
                        for b in ev["message"].content:
                            if isinstance(b, _TUB):
                                await _fire_event(emit, {
                                    "type": "assistant",
                                    "message": _Msg(
                                        role="assistant",
                                        content=[_TUB(id=b.id,
                                                      name=f"{tag}·{b.name}",
                                                      input=b.input)])})
                            elif isinstance(b, _TB):
                                think_buf.append(b.thinking)
                                think_len += len(b.thinking)
                                think_total += len(b.thinking)
                                if (think_len >= SUB_THINK_FLUSH_CHARS
                                        or time.monotonic() - last_flush
                                        >= SUB_THINK_FLUSH_S):
                                    await _flush_think()
                            elif isinstance(b, _TXB) and (b.text or "").strip():
                                await _fire_event(emit, {
                                    "type": "subagent_text", "n": sub_n,
                                    "text": b.text[:SUB_TEXT_BLOCK_CAP]})
                    elif t == "tool_result":
                        await _fire_event(emit, {
                            "type": "tool_result",
                            "block": ev["block"],
                            "name": f"{tag}·{ev.get('name') or '?'}"})

            timed_out = False
            heal_attempt = 0             # 已续跑次数
            heal_trail: list[str] = []   # 每次续跑的原因（回传/派发账可见）
            total_turns = 0
            total_dur = 0.0
            total_usage: dict = {}
            deadline = (t0 + budget) if budget else None   # 配了上限：含续跑的总预算
            prompt_now = prompt
            from helmopc.core.loop import TurnSummary
            while True:
                if deadline is not None and time.time() >= deadline:
                    timed_out = True
                    summary = TurnSummary(
                        subtype="timeout", text="",
                        error=f"子代理超时（>{budget:g}s）",
                        duration_s=total_dur, num_turns=total_turns)
                    break
                last_ev = [time.monotonic()]      # 活动探针：任何转发事件都刷新

                async def _watch_emit(ev, _fwd=fwd_emit, _last=last_ev):
                    _last[0] = time.monotonic()
                    if _fwd is not None:
                        await _fwd(ev)
                run = core.run_turn(prompt_now, emit=_watch_emit, stream_events=False)
                try:
                    if deadline is None:        # 不限时：只有零输出看门狗能掐
                        summary = await _await_alive(run, last_ev, SUBAGENT_IDLE_GUARD_S)
                    else:
                        summary = await asyncio.wait_for(run, timeout=max(0.001, deadline - time.time()))
                except _IdleKill as e:           # 零输出判死 → 瞬时故障，进自愈判定
                    summary = TurnSummary(
                        subtype="error_during_execution", text="",
                        error=f"provider error: {e}", duration_s=0.0, num_turns=0)
                except TimeoutError:
                    timed_out = True
                    summary = TurnSummary(
                        subtype="timeout", text="",
                        error=f"子代理超时（>{budget:g}s）",
                        duration_s=time.time() - t0, num_turns=summary_n(core))
                total_turns += int(summary.num_turns or 0)
                total_dur += float(summary.duration_s or 0.0)
                _merge_usage(total_usage, summary.usage)
                if timed_out:
                    break
                verdict = heal_verdict(summary, self.heal_max, heal_attempt)
                if verdict is None:
                    break
                # ---- 自愈续跑：同一子会话接着跑（transcript 保留，不从头重做）
                heal_attempt += 1
                heal_trail.append(verdict.reason)
                log.warning("子代理 %s 非正常结束（%s）→ 第 %d/%d 次续跑（等待 %.0fs）",
                            agent_name, summary.error, heal_attempt, self.heal_max,
                            verdict.delay_s)
                if fwd_emit is not None:
                    await _flush_think()   # 中断轮的思考尾巴先冲掉，再挂自愈提示
                if emit is not None:
                    await _fire_event(emit, {
                        "type": "subagent_text", "n": self._n,
                        "text": (f"【自愈续跑 {heal_attempt}/{self.heal_max}】上一轮因"
                                 f"「{verdict.reason}」中断，"
                                 + (f"等待 {verdict.delay_s:.0f}s 后" if verdict.delay_s else "")
                                 + "基于已有进展继续…")})
                if verdict.delay_s > 0:
                    await asyncio.sleep(verdict.delay_s)
                prompt_now = heal_prompt(verdict.reason, hmode)
            if fwd_emit is not None:
                await _flush_think()   # 收尾冲刷：残留尾巴不丢
            try:
                await sup.shutdown()   # 子代理收养的后台进程随子代理结束回收
            except Exception:                       # noqa: BLE001
                pass
        text = summary.text or ""
        if timed_out or summary.subtype != "success":
            partial = _partial_from_core(core, session)
            if timed_out:
                text = f"【部分成果｜超时 {budget:g}s，子代理已停】\n{partial}"
            else:
                err = f"｜{summary.error}" if summary.error else ""
                text = (f"（子代理未正常结束：{summary.subtype}{err}）\n"
                        + (text or partial))
        self.budget.record(total_dur or (time.time() - t0), total_usage)
        self.dispatch_log.append({
            "type": stype, "name": agent_name, "t": started_iso,
            "status": "timeout" if timed_out else summary.subtype,
            "heal": heal_attempt,
            "duration_ms": int((time.time() - t0) * 1000)})
        run_status = "timeout" if timed_out else summary.subtype
        # ---- 五节交接契约确定性校验（B1）
        hres = None
        if hmode == "five_section":
            try:
                from helmopc.core.handoff import check as _hcheck
                hres = _hcheck(text, root=self.cwd)
                text = hres.header + "\n" + text
            except Exception as e:                   # noqa: BLE001 校验器故障不伤回传
                log.warning("handoff 校验失败（放行原文）：%s", e)
        # 员工长期记忆写入（复查 D5）：此前 e:<名> 域只读注入、无任何写入路径，
        # 员工每次从零开始——成功回传后把「结论」节（或正文头部）落一条派单记录
        if summary.subtype == "success" and not timed_out:
            _remember_employee(conf, description, text, core.ctx.files_touched)
        if self.budget.warning():
            text = self.budget.note() + "（已达 80%，请收束）\n" + text
        if len(text) > TASK_OUTPUT_MAX_CHARS:
            text = text[:TASK_OUTPUT_MAX_CHARS] + "…[截断]"
        if heal_attempt:
            trail = "；".join(heal_trail)
            text += (f"\n\n（自愈：中断 {heal_attempt} 次后续跑完成——{trail}）"
                     if summary.subtype == "success" and not timed_out
                     else f"\n\n（已自动续跑 {heal_attempt} 次仍失败——{trail}）")
        if team_task:
            try:                                   # 任务单联动：按结果自动落状态
                from helmopc.constants import TEAM_REVIEWER_TYPES
                from helmopc.core import team_task as _tt
                _tt.on_result(self.cwd, str(team_task)[:16], run_status,
                              None if hres is None else bool(hres.ok),
                              _tt.first_line_blocked(text)
                              or bool(hres is not None and hres.blocked_not_first),
                              agent_name, is_reviewer=stype in TEAM_REVIEWER_TYPES)
            except Exception as e:                 # noqa: BLE001
                log.warning("team_task on_result 失败：%s", e)
        if dep_warn:                               # 依赖未 done：提示在结果尾（不扰机器头/首行判定）
            text = text + "\n\n[" + dep_warn + "]"
        run_info = {
            "prompt_hash": phash, "sub_session_id": sub_sid,
            "agent_name": agent_name, "subagent_type": stype,
            "team_task": (str(team_task)[:16] if team_task else None),
            "status": run_status,
            "usage": summary.usage or {}, "num_turns": summary.num_turns,
            "duration_ms": int((time.time() - t0) * 1000),
            "error": summary.error or (
                f"自愈续跑 {heal_attempt} 次后成功（{'；'.join(heal_trail)}）"
                if (heal_attempt and summary.subtype == "success" and not timed_out) else None),
            "heal_attempts": heal_attempt, "heal_trail": list(heal_trail),
            "handoff_ok": (None if hres is None else bool(hres.ok)),
            "handoff_missing": (hres.missing_text if (hres is not None
                                                      and not hres.ok) else None),
            "started_at": started_iso,
        }
        if emit is not None:
            from helmopc.types import ToolResultBlock as _TRB
            # 派发账原生事件（先于结束卡；宿主 _consume 落 agent_runs；旧宿主不识即跳过）
            await _fire_event(emit, {"type": "subagent_end", "card_id": card_id,
                                     **run_info})
            await _fire_event(emit, {
                "type": "tool_result",
                "block": _TRB(tool_use_id=card_id, content=text[:2000],
                              is_error=summary.subtype != "success"),
                "name": "Task"})
        return text

    async def gather(self, subtasks: list, emit=None) -> list[str]:
        """并行扇出一组子任务（TaskPlanner 调度入口；信号量内部限流）。

        subtasks 是 core.plan.SubTask 列表。单个子代理失败不拖垮整批
        （task() 内部已把失败转成带标注的文本返回）。emit 透传给各子任务
        外发 Task 卡片事件。
        """
        import asyncio as _aio

        # P2-4：扇出统一登记注册表（取消传播=cancel asyncio task）
        reg = getattr(self, "task_registry", None)
        if reg is None:
            return list(await _aio.gather(
                *(self.task(st.prompt, subagent_type=st.subagent_type,
                            description=st.prompt[:60], emit=emit)
                  for st in subtasks)))
        tasks = [_aio.create_task(self.task(
            st.prompt, subagent_type=st.subagent_type,
            description=st.prompt[:60], emit=emit)) for st in subtasks]
        ids = [reg.register("subagent", st.prompt[:60], cancel_handle=t)
               for t, st in zip(tasks, subtasks)]
        try:
            return list(await _aio.gather(*tasks))
        finally:
            for i in ids:
                reg.unregister(i)


async def _fire_event(emit, ev: dict) -> None:
    """emit 兼容同步/异步回调（与 loop._fire 同语义，避免循环导入）。"""
    if emit is None:
        return
    r = emit(ev)
    if hasattr(r, "__await__"):
        await r


class _PatchedAssembler:
    """用途 system 附加的薄包装（explore/plan 的只读纪律）。"""

    def __init__(self, inner, extra: str) -> None:
        self._inner = inner
        self._extra = extra

    def build(self, **kw) -> str:
        return SUBAGENT_PROMPT.strip() + "\n\n" + self._extra + "\n\n---\n" \
            + self._inner.build(**kw)


class TaskTool(Tool):
    """Task 工具本体（由 AgentCore 装配时注册；tools/task.py 的占位不进注册表）。"""

    name = "Task"

    def __init__(self, manager: SubagentManager) -> None:
        self.manager = manager
        # 预算（秒）= 配置的子代理单次上限（未配置时 = TASK_TIMEOUT_S）。
        # 两层都用它：loop 层保险丝（类级 timeout_s 语义）+ 单次入参的封顶。
        # 此前是写死的类属性常量——先吃 loop 通用保险丝 300s（单次长思考即被
        # 掐、成果不回传），改成 3600 后仍是常量：部署没法按角色/任务调。
        budget = manager.task_timeout_s          # None = 不限（缺省）
        self.timeout_s = budget
        self.description = (
            "派子代理独立完成子任务（独立上下文，只回传最终结果）。"
            "搜索/调研/方案设计优先用它，避免污染主上下文。"
            + (f"单个子代理最多跑 {budget:g}s（超时即被掐、成果不回传）；"
               "预计更久的子任务要拆小，或让子代理把长步骤落成后台脚本再轮询。"
               if budget is not None else
               "单个子代理不设时间上限（以全面完成任务为主；撞轮次上限/限流/网关故障"
               "会自动续跑，不从头重做）；可用 timeout_s 入参按需给本次设上限。"))
        # DW-11：schema 动态化——enum 不再装配时快照，每次访问按指纹
        # 脏检查热刷新（新增 org 员工对存量会话下一轮即枚举可见）。

    def timeout_for(self, args: dict) -> float:
        """本次调用的上限：入参 timeout_s 只能调小（封顶 = 配置预算）；预算不限
        （None）时返回 math.inf——loop 层保险丝对 None 会回落 300s 通用值，
        「不限」必须是显式的 inf。入参在不限预算下可以是任意正数（给本次设上限）。

        调大直接拒（ToolError 回填）而不是悄悄夹到预算——模型以为还有
        7200s 实际 3600s 就被掐，比当场被告知上限更糟。
        """
        budget = self.manager.task_timeout_s
        raw = (args or {}).get("timeout_s")
        if raw is None or raw == "":
            return math.inf if budget is None else budget
        if isinstance(raw, bool):
            raise ToolError(f"timeout_s 需为数字（收到 {raw!r}）")
        try:
            per = float(raw)
        except (TypeError, ValueError):
            raise ToolError(f"timeout_s 需为数字（收到 {raw!r}）") from None
        if per <= 0:
            raise ToolError(f"timeout_s 需为正数秒（收到 {raw!r}）")
        if budget is not None and per > budget:
            raise ToolError(
                f"timeout_s 需在 0-{budget:g} 秒（收到 {raw!r}）。{budget:g}s 是本次"
                "部署给单个子代理的上限，入参只能调小——要更长请把子任务拆小，"
                "或由运维调高（helmopc --task-timeout / 档案 task_timeout_s / "
                f"{TASK_TIMEOUT_ENV}；0 = 不限）")
        return per

    @property
    def input_schema(self) -> dict:
        self.manager.refresh_types()
        types = self.manager.types
        return {
            "type": "object",
            "properties": {
                "prompt": {"type": "string",
                           "description": "子任务完整描述（自包含：目标/边界/交付物）"},
                "subagent_type": {
                    "type": "string", "enum": sorted(types),
                    "description": self._type_help(types)},
                "description": {"type": "string", "description": "3-5 词用途标签"},
                "timeout_s": {
                    "type": "number",
                    "description": (
                        ("本次子代理的超时秒数，只能比上限小（缺省用满"
                         f"上限 {self.manager.task_timeout_s:g}s）；"
                         if self.manager.task_timeout_s is not None else
                         "本次子代理的超时秒数（缺省不限时；写了就按写的小时数掐）；")
                        + "短任务显式写小可早点拿到超时回填去改道")},
                "max_turns": {
                    "type": "integer",
                    "description": ("本次子代理的工具轮次上限，只能比该类型缺省小"
                                    "（员工可在组织架构页设 max_turns；撞上限引擎会自动续跑）")},
                "team_task": {
                    "type": "string",
                    "description": ("关联的团队任务单 id（TeamTask 登记的 T1/T2…）：派单即把该任务置 doing，"
                                    "回传后按结果自动落 review/blocked；看板据此把派单与任务对上")},
                "handoff": {
                    "type": "string", "enum": ["five_section", "free"],
                    "description": ("回传契约：five_section=要求五节交接并对结果做"
                                    "确定性校验（结果首行 [handoff ok]/[handoff 缺节: …]，"
                                    "缺节即退回重做）；free=原文回传。缺省按员工 def"
                                    "（绑定岗位主 Skill 的员工默认 five_section）")},
            },
            "required": ["prompt"],
        }

    @staticmethod
    def _type_help(types: dict) -> str:
        base = ("general=通用 | explore=只读搜索 | plan=架构设计")
        custom = sorted(n for n in types if n not in SUBAGENT_TYPES)
        if custom:
            # DW-7 召唤闭环：带职责描述（def description 含「部门·头衔｜
            # 职责：…」）——模型按活找人，而非只给一串人名猜盲盒。
            # compact 模式（宿主对非团队任务类型下发）只给「名=部门·头衔」：
            # 24 人 × 160 字 ≈ 3k token 不该每轮进所有会话的 schema（B3）。
            mode = _type_help_mode()
            lines = []
            for n in custom:
                desc = " ".join(str((types.get(n) or {}).get("description")
                                     or "").split())
                if mode == "compact":
                    desc = desc.split("｜职责：")[0].split("——数字员工")[0]
                if len(desc) > 160:                 # 与 org.sync_agent_def 的 duty[:160] 对齐
                    desc = desc[:157] + "..."
                lines.append(f"{n}={desc}" if desc else n)
            base += (" | 数字员工/自定义（按职责选人）：" + "；".join(lines)
                     + "。派单规则：任务涉及专业领域（法务/设计/数据/运营…）时"
                     "必须优先点名职责匹配的员工（subagent_type=该员工名）；"
                     "临时工仅作通用人力兜底——不点名时按「最久未出勤」顺序取池中临时工。")
            if mode == "compact":
                base += ("（职责详情已省略，按头衔选人；需要职责原文时 Read "
                         "$HELMOPC_HOME/agents/<名>.md）")
        return base

    async def execute(self, args: dict, ctx: ToolContext) -> str:
        prompt = (args.get("prompt") or "").strip()
        if not prompt:
            raise ToolError("prompt 不能为空")
        # 单发 Task 也走归属转发：loop.run_turn 每轮把 emit 塞进 ctx.extras
        # （此前只有 plan 并行 gather 路径传 emit，单发 Task 子代理全程黑箱）
        budget = self.manager.budget
        if budget.exhausted():
            raise ToolError("团队预算已用尽，拒绝新派发——" + budget.note()
                            + "。把剩余工作收束成交接（未完成项如实列出），"
                            "或请用户调高预算。")
        raw_mt = args.get("max_turns")
        mt = None
        if raw_mt not in (None, ""):
            try:
                mt = int(raw_mt)
            except (TypeError, ValueError):
                raise ToolError(f"max_turns 需为整数（收到 {raw_mt!r}）") from None
            if mt < 1:
                raise ToolError(f"max_turns 需 ≥1（收到 {raw_mt!r}）")
        hmode = args.get("handoff")
        if hmode not in (None, "", "five_section", "free"):
            raise ToolError(f"handoff 需为 five_section 或 free（收到 {hmode!r}）")
        return await self.manager.task(
            prompt, subagent_type=str(args.get("subagent_type") or "general"),
            description=str(args.get("description") or ""),
            emit=(ctx.extras.get("emit") if ctx is not None else None),
            timeout_s=self.timeout_for(args), max_turns=mt, handoff=hmode or None,
            team_task=(str(args["team_task"]).strip()[:16]
                       if args.get("team_task") not in (None, "") else None))


def _iso_now() -> str:
    import datetime as _dt
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def summary_n(core) -> int:
    try:
        return int(getattr(core, "_tool_execs", 0) or 0)
    except Exception:                                   # noqa: BLE001
        return 0


def _partial_from_core(core, session) -> str:
    """超时/非正常结束时的部分成果：子会话 transcript 最后一段非空 assistant
    正文（≤PARTIAL_TEXT_CAP）+ 本子代理写过的文件（Edit/Write 轨迹）。"""
    last = ""
    try:
        import json as _json
        for ln in reversed(session.transcript.path.read_text(
                encoding="utf-8", errors="replace").splitlines()):
            try:
                ev = _json.loads(ln)
            except ValueError:
                continue
            if ev.get("type") != "assistant":
                continue
            for b in (ev.get("payload") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "text" \
                        and (b.get("text") or "").strip():
                    last = b["text"].strip()
                    break
            if last:
                break
    except Exception:                                   # noqa: BLE001
        last = ""
    files = sorted(getattr(core.ctx, "files_touched", {}) or [])
    parts = []
    if last:
        parts.append("最后正文：\n" + last[:PARTIAL_TEXT_CAP])
    if files:
        parts.append("写过/改过的文件：\n" + "\n".join(f"- {f}" for f in files[:40]))
    return "\n".join(parts) if parts else "（无正文、无文件写入）"


def _remember_employee(conf: dict, description: str, text: str,
                       files_touched: dict) -> None:
    """员工记忆域（e:<名>）写入一条派单记录（summary=派单 <描述>；正文=结论节或
    正文头部 ≤800 字 + 写过的文件）。同 summary 已存在=跳过；任何失败静默。"""
    mem = str(conf.get("memory") or "").strip()
    if not mem or not text:
        return
    try:
        from helmopc import memorystore as _ms
        d = _ms.domain_dir_by_key(f"e:{mem}", create=True)
        if d is None:
            return
        summary = " ".join(("派单 " + (description or text[:24])).split())[:80]
        for e in _ms.entries_of(d):
            if str(e.get("summary") or "") == summary:
                return                                   # 同一派单不重复沉淀
        m = re.search(r"## 结论\s*\n(.+?)(?:\n## |\Z)", text, re.S)
        body = (m.group(1).strip() if m else text[:600]).strip()[:800]
        files = sorted(files_touched or {})
        if files:
            body += "\n\n写过的文件：\n" + "\n".join(f"- {f}" for f in files[:20])
        _ms.create_entry(d, summary, body, actor=f"subagent:{mem}")
    except Exception as e:                               # noqa: BLE001 记忆是旁挂能力
        log.debug("员工记忆写入跳过：%s", e)
