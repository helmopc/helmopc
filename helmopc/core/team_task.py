"""TeamTask 工具（团队功能复查 C1，2026-12-16）——任务单的结构化真源。

团队 lead 此前只能手写 work/team/TASKS.md（无 schema 校验、无幂等键、重试次数
靠记忆）。本工具把任务单落成 work/team/tasks.json（系统读）并渲染 TASKS.md
（人读，表头契约不变）：
  - create：id 幂等（同 id 已存在 → 拒绝，除非完全相同）；必填 title/owner/contract；
    负责人不在员工清单 → 输出带提示（不拦）；
  - update：status 枚举 todo/doing/blocked/review/done/failed；retries 自动计
    （review/done→doing 退回一次 +1；重派路径的计次在 on_dispatch），≥3 拒绝再退回并要求升级用户；
  - list：返回当前表（markdown）+ 统计。
宿主看板（GET /api/team/tasks）读同一文件；团队完工门（team_gate）优先读它。
派单联动（Task(team_task=) → on_dispatch/on_result）的状态机不变量见文末。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from helmopc.tools.base import Tool, ToolContext, ToolError

STATUSES = ("todo", "doing", "blocked", "review", "done", "failed")
MAX_RETRIES = 3
_DIR = ("work", "team")
_JSON = "tasks.json"
_MD = "TASKS.md"
_HEADER = ("| id | 负责人(岗位) | 目标 | 交付契约（产物/路径/验收判据） | 验收人 | 依赖 | 状态 |")
_SEP = "|---|---|---|---|---|---|---|"


def _paths(cwd: Path) -> tuple[Path, Path]:
    d = cwd.joinpath(*_DIR)
    return d / _JSON, d / _MD


def load_tasks(cwd: Path) -> list[dict]:
    p, _ = _paths(cwd)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = data.get("tasks") if isinstance(data, dict) else data
    return [t for t in (items or []) if isinstance(t, dict)]


def render_md(tasks: list[dict]) -> str:
    rows = [_HEADER, _SEP]
    for t in tasks:
        cells = [str(t.get("id", "")), str(t.get("owner", "")), str(t.get("title", "")),
                 str(t.get("contract", "")), str(t.get("reviewer", "") or "周砚"),
                 str(t.get("depends_on", "") or "—"), str(t.get("status", "todo"))]
        rows.append("| " + " | ".join(c.replace("|", "／").replace("\n", " ") for c in cells) + " |")
    notes = [f"> {t.get('id')}（{t.get('status')}）：{_clean(t.get('note'), 200)}"
             for t in tasks if t.get("note")]
    return "\n".join(rows) + ("\n\n" + "\n".join(notes) if notes else "") + "\n"


def save_tasks(cwd: Path, tasks: list[dict]) -> None:
    p, md = _paths(cwd)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"tasks": tasks}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    os.replace(tmp, p)
    tmp2 = md.with_name(md.name + ".tmp")
    tmp2.write_text(render_md(tasks), encoding="utf-8")
    os.replace(tmp2, md)


def _clean(v, cap: int = 400) -> str:
    return " ".join(str(v or "").split())[:cap]


class TeamTaskTool(Tool):
    name = "TeamTask"
    description = (
        "团队任务单的结构化真源（work/team/tasks.json，自动渲染 TASKS.md）。"
        "create 登记子任务（id 幂等，必填 title/owner/contract）；update 推进状态"
        "（todo/doing/blocked/review/done/failed，退回重做自动计 retries≥3 即升级用户）；"
        "list 查看当前任务单。团队类型会话必须先用它登记再派单。")
    read_only = False
    timeout_s = 20

    def __init__(self, cwd: Path | None = None) -> None:
        self._cwd = cwd
        self.input_schema = {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "update", "list"]},
                "id": {"type": "string", "description": "任务 id（T1/T2…，≤16 字符）"},
                "owner": {"type": "string", "description": "负责人（数字员工名）"},
                "title": {"type": "string", "description": "目标（一句话）"},
                "contract": {"type": "string",
                             "description": "交付契约：产物/路径/验收判据"},
                "acceptance": {"type": "string", "description": "验收标准（给评审看）"},
                "reviewer": {"type": "string", "description": "验收人（评审岗，缺省周砚）"},
                "depends_on": {"type": "string", "description": "依赖的任务 id（无则 —）"},
                "status": {"type": "string", "enum": list(STATUSES)},
                "note": {"type": "string", "description": "备注/失败原因/阻塞说明"},
            },
            "required": ["action"],
        }

    def _cwd_of(self, ctx: ToolContext) -> Path:
        return Path(ctx.cwd) if ctx is not None and ctx.cwd else Path(self._cwd or os.getcwd())

    async def execute(self, args: dict, ctx: ToolContext) -> str:
        cwd = self._cwd_of(ctx)
        action = str(args.get("action") or "").strip()
        tasks = load_tasks(cwd)
        if action == "list":
            counts = {s: sum(1 for t in tasks if t.get("status") == s) for s in STATUSES}
            return (render_md(tasks) + "\n统计: " + json.dumps(counts, ensure_ascii=False)
                    + f"\n（真源 {cwd.joinpath(*_DIR) / _JSON}；派单用 Task(subagent_type=owner)）")
        tid = _clean(args.get("id"), 16)
        if not tid:
            raise ToolError("id 必填（如 T1）")
        if action == "create":
            dup = next((t for t in tasks if t.get("id") == tid), None)
            if dup is not None:
                raise ToolError(f"任务 {tid} 已存在（幂等）：{dup.get('title')}。"
                                "要改用 update；新一轮重做请 update status 并说明")
            title = _clean(args.get("title"), 120)
            owner = _clean(args.get("owner"), 24)
            contract = _clean(args.get("contract"), 400)
            if not (title and owner and contract):
                raise ToolError("create 必填：title / owner（负责人=数字员工名）/ contract（交付契约）")
            st = str(args.get("status") or "todo").strip().lower()
            if st not in STATUSES:
                raise ToolError(f"status 需为 {STATUSES}")
            tasks.append({"id": tid, "owner": owner, "title": title, "contract": contract,
                          "acceptance": _clean(args.get("acceptance"), 400),
                          "reviewer": _clean(args.get("reviewer"), 24) or "周砚",
                          "depends_on": _clean(args.get("depends_on"), 16) or "—",
                          "status": st, "retries": 0, "note": _clean(args.get("note")),
                          "history": [f"create→{st}"]})
            save_tasks(cwd, tasks)
            return (f"已登记 {tid}（{owner}｜{title}）→ {st}；TASKS.md 已同步。"
                    + _owner_hint(cwd, owner))
        if action == "update":
            t = next((x for x in tasks if x.get("id") == tid), None)
            if t is None:
                raise ToolError(f"任务 {tid} 不存在（先 create）")
            hint = ""
            for k in ("owner", "title", "contract", "acceptance", "reviewer", "depends_on"):
                if args.get(k) is not None:
                    t[k] = _clean(args.get(k), 400 if k in ("contract", "acceptance") else 120)
                    if k == "owner":
                        hint = _owner_hint(cwd, str(t[k]))
            st = args.get("status")
            if st is not None:
                st = str(st).strip().lower()
                if st not in STATUSES:
                    raise ToolError(f"status 需为 {STATUSES}")
                prev = str(t.get("status") or "todo")
                # 退回重做计数：评审/验收不过回 doing（lead 显式退回）；重派路径的计次在
                # on_dispatch（两路互斥：这里置 doing 后 on_dispatch 见 prev==doing 不再计）
                if st == "doing" and prev in ("review", "done"):
                    _bump_retries(t)
                if st == "doing" and int(t.get("retries") or 0) >= MAX_RETRIES:
                    raise ToolError(
                        f"任务 {tid} 已退回 {t['retries']} 次——同一员工同一子任务累计 3 次失败"
                        "须升级用户（附三次回传要点），不要再改派重做；可置 failed 并在 note 写原因")
                t["status"] = st
                t.setdefault("history", []).append(f"{prev}→{st}")
            if args.get("note") is not None:
                t["note"] = _clean(args.get("note"), 400)
            save_tasks(cwd, tasks)
            return (f"已更新 {tid}：{t.get('owner')}｜{t.get('title')} → {t.get('status')}"
                    f"（retries={t.get('retries', 0)}）" + hint)
        raise ToolError(f"action 需为 create/update/list（收到 {action!r}）")


# ---------------------------------------------------------------- 派单联动（任务分配机制）
# 状态机不变量（2026-12-16 团队流程修复 A 批）：**doing ⇔ 此刻有派单在跑**。
#   派单（工人）                       → 一律 doing；done/failed 且非评审岗 → ToolError（先 update 重开）
#   派单（评审岗，任务在 review/done/failed）→ 状态不动（评审不是「做这件事」），只记派单（role=review）
#   回传 success + 首行「阻塞：」（工人）  → blocked（等外部输入/用户裁决）
#   回传 success + 首行「阻塞：」（评审）  → todo（评审未通过，回原岗重做）
#   回传 success + 契约未过               → todo（没人在做；note 记缺节，待退回重做）
#   回传 success + 契约过/未校验（工人）   → review（待评审）
#   回传 error/timeout/stopped（工人）     → todo（没人在做）；评审岗失败 → 状态不动只记 note
#   重派计次：首派不计；之后每次「上一轮不是干净通过」或「从 review 退回」的重派 retries+1
#   （工人报阻塞后重派不计）；retries ≥ MAX_RETRIES 再派 → ToolError（升级用户）。
#   lead 显式 update review/done→doing 亦 +1（两路互斥：置 doing 后 on_dispatch 见 prev==doing 不再计）。
# 任务不存在 → ToolError（任务单先行，不再静默脱钩）；依赖未 done → 返回 warn（拼进 Task 结果尾，不硬拦）。
def _ts() -> str:
    import datetime as _dt
    return _dt.datetime.now().strftime("%m-%d %H:%M")


def _find(tasks: list[dict], task_id: str) -> dict | None:
    return next((t for t in tasks if str(t.get("id")) == task_id), None)


def _bump_retries(t: dict) -> int:
    t["retries"] = int(t.get("retries") or 0) + 1
    return t["retries"]


def _last_dispatch(t: dict) -> dict | None:
    ds = t.get("dispatches") or []
    return ds[-1] if ds else None


def _last_clean(t: dict) -> bool:
    """上一轮派单是否「干净通过」：success 且契约未判未过且未报阻塞。"""
    d = _last_dispatch(t) or {}
    return d.get("result") == "success" and d.get("ok") is not False and not d.get("blocked")


def _deps_unmet(tasks: list[dict], t: dict) -> list[str]:
    import re as _re
    dep = str(t.get("depends_on") or "").strip()
    out: list[str] = []
    for did in [x.strip() for x in _re.split(r"[,，;；/ ]+", dep) if x.strip() and x.strip() != "—"]:
        d = _find(tasks, did)
        if d is None or str(d.get("status")) != "done":
            out.append(f"{did}（{'不在任务单' if d is None else d.get('status')}）")
    return out


def _owner_hint(cwd: Path, owner: str) -> str:
    """负责人不在员工清单（拼写错/停用）→ 登记时就提示（此前要到 Task 派单才 ToolError）。"""
    if owner in ("general", "explore", "plan"):
        return ""
    try:
        from helmopc.core.agent_defs import load_agent_defs
        known = set(load_agent_defs(cwd).keys())
    except Exception:                       # noqa: BLE001 提示层失败不伤登记
        return ""
    if owner in known:
        return ""
    return (f"\n提示：负责人「{owner}」不在员工清单——Task 派单会报未知员工；"
            f"可用：{', '.join(sorted(known))[:300] or '（无自定义员工）'}")


def on_dispatch(cwd: Path, task_id: str, agent_name: str, *,
                is_reviewer: bool = False) -> dict:
    """派单即登记。→ {"status": 新状态或 None（评审派单不改状态）, "warn": 依赖未满足提示或 ""}。
    任务不在任务单 / 终态且非评审岗 / 退回达上限 → ToolError（派单不发出）。"""
    tasks = load_tasks(cwd)
    t = _find(tasks, task_id)
    if t is None:
        raise ToolError(
            f"任务 {task_id} 不在任务单——团队派单必须先 TeamTask create 登记（任务单先行），"
            f"再 Task(team_task={task_id})；没有任务单的派单在看板上无法归到任务")
    prev = str(t.get("status") or "todo")
    review_of = is_reviewer and prev in ("review", "done", "failed")
    if prev in ("done", "failed") and not is_reviewer:
        raise ToolError(
            f"任务 {task_id} 已是终态 {prev}，不再接受派单；要重做先 TeamTask update "
            f"status=todo/doing（计退回次数）并在 note 写原因，或新建修复任务")
    warn = ""
    if not review_of:
        last = _last_dispatch(t)
        worker_blocked = bool(last and last.get("blocked") and last.get("role") != "review")
        needs_rework = prev == "review" or (last is not None and not _last_clean(t))
        retries = int(t.get("retries") or 0)
        if prev != "doing" and needs_rework and not worker_blocked:
            retries += 1
        if retries >= MAX_RETRIES:
            raise ToolError(
                f"任务 {task_id} 已退回重做 {retries} 次——同一员工同一子任务累计 {MAX_RETRIES} 次失败"
                f"须升级用户（附历次回传要点），不要再改派重做；可 TeamTask update status=failed 并在 note 写原因")
        t["retries"] = retries
        t["status"] = "doing"
        unmet = _deps_unmet(tasks, t)
        if unmet:
            warn = f"任务单提示：{task_id} 依赖的 {'、'.join(unmet)}尚未 done——并行抢跑请确认上游产物已就位"
    t.setdefault("history", []).append(
        f"{_ts()} {'评审派单' if review_of else '派单'}→{agent_name}（{prev}→{t.get('status')}）")
    t.setdefault("dispatches", []).append(
        {"agent": agent_name, "at": _ts(), "role": "review" if review_of else "work"})
    save_tasks(cwd, tasks)
    return {"status": None if review_of else str(t.get("status")), "warn": warn}


def on_result(cwd: Path, task_id: str, status: str, handoff_ok: bool | None,
              blocked: bool, agent_name: str = "", *,
              is_reviewer: bool = False) -> str | None:
    """回传后自动落状态（见模块说明）。返回新状态或 None（任务不存在/状态未变）。"""
    tasks = load_tasks(cwd)
    t = _find(tasks, task_id)
    if t is None:
        return None
    prev = str(t.get("status") or "todo")
    entry = next((d for d in reversed(t.get("dispatches") or []) if not d.get("result")), None)
    if entry is None:                       # 旧任务单（无派单记录）→ 按调用方角色判定
        entry = {"agent": agent_name, "at": _ts(),
                 "role": "review" if is_reviewer else "work"}
        t.setdefault("dispatches", []).append(entry)
    is_review_run = entry.get("role") == "review"
    # 轮次上限但五节交接合规 = 已交付：看板跟踪的是交付，不是引擎终止形态（完工门/反思
    # 检查点等引擎注入会把子代理推过上限；2026-12-17 会话 20261027_0009 实证 handoff_ok=1
    # 仍按失败记账→重派计次）。只改看板记账，dispatches/history 仍如实记 error_max_turns。
    salvaged = status == "error_max_turns" and handoff_ok is True
    eff = "success" if salvaged else status
    new, note = prev, ""
    if is_review_run:
        if eff == "success" and blocked:
            if prev != "todo":
                new = "todo"          # 评审未通过：回原岗重做（done 也重开；不设 blocked=等外部）
            note = f"评审未通过（{agent_name}）：回原岗修复后重派/复审"
        elif eff == "success" and handoff_ok is False:
            note = f"评审回传（{agent_name}）契约未过——建议重派评审"
        elif eff != "success":
            note = f"评审派单失败：{status}（{agent_name}）——任务状态未动"
        else:
            note = f"评审已回传（{agent_name}）：通过/受限通过见评审文，确认后 update done"
    elif eff == "success":
        if blocked:
            new, note = "blocked", f"{agent_name} 回传阻塞（首行「阻塞：」）——等输入/裁决后重派"
        elif handoff_ok is False:
            new, note = "todo", f"{agent_name} 交接契约未过，待退回重做"
        else:
            new, note = "review", f"{agent_name} 已交付，待评审"
    else:
        new, note = "todo", f"派单失败：{status}（{agent_name}）——重派计退回次数"
    if salvaged:
        note = (note or "") + f"（{status}：轮次上限后五节交接合规，按已交付计，不计退回）"
    if new != prev:
        t["status"] = new
    if note:
        t["note"] = note[:400]
    t.setdefault("history", []).append(f"{_ts()} 回传 {status}{'（评审）' if is_review_run else ''}（{prev}→{t.get('status')}）")
    entry.update({"result": status, "ok": handoff_ok, "blocked": bool(blocked)})
    save_tasks(cwd, tasks)
    return str(t.get("status")) if new != prev else None


def first_line_blocked(text: str) -> bool:
    """引擎回传正文是否以「阻塞：」开头（剥离引擎前置的机器头/部分成果/预算行）。"""
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s or s.startswith(("[handoff ", "【部分成果", "[团队预算]", "（子代理未正常结束")):
            continue
        return s.startswith("阻塞：")
    return False
