"""TeamTask 工具（团队功能复查 C1，2026-12-16）——任务单的结构化真源。

团队 lead 此前只能手写 work/team/TASKS.md（无 schema 校验、无幂等键、重试次数
靠记忆）。本工具把任务单落成 work/team/tasks.json（系统读）并渲染 TASKS.md
（人读，表头契约不变）：
  - create：id 幂等（同 id 已存在 → 拒绝，除非完全相同）；必填 title/owner/contract；
  - update：status 枚举 todo/doing/blocked/review/done/failed；retries 自动计
    （review→doing 退回一次 +1，也可显式 +1），≥3 拒绝再退回并要求升级用户；
  - list：返回当前表（markdown）+ 统计。
宿主看板（GET /api/team/tasks）读同一文件；团队完工门（team_gate）优先读它。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from loadn.tools.base import Tool, ToolContext, ToolError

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
            return f"已登记 {tid}（{owner}｜{title}）→ {st}；TASKS.md 已同步。"
        if action == "update":
            t = next((x for x in tasks if x.get("id") == tid), None)
            if t is None:
                raise ToolError(f"任务 {tid} 不存在（先 create）")
            for k in ("owner", "title", "contract", "acceptance", "reviewer", "depends_on"):
                if args.get(k) is not None:
                    t[k] = _clean(args.get(k), 400 if k in ("contract", "acceptance") else 120)
            st = args.get("status")
            if st is not None:
                st = str(st).strip().lower()
                if st not in STATUSES:
                    raise ToolError(f"status 需为 {STATUSES}")
                prev = str(t.get("status") or "todo")
                # 退回重做计数：评审/验收不过回 doing（或显式 note 含「退回」）
                if st == "doing" and prev in ("review", "done"):
                    t["retries"] = int(t.get("retries") or 0) + 1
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
                    f"（retries={t.get('retries', 0)}）")
        raise ToolError(f"action 需为 create/update/list（收到 {action!r}）")


# ---------------------------------------------------------------- 派单联动（任务分配机制）
# Task(team_task="T1") 派单时自动 todo/blocked→doing；回传后按结果自动落状态：
#   success + 首行「阻塞：」→ blocked（note 记阻塞原因）
#   success + 契约未过        → doing（note 记缺节，等 lead 退回重做）
#   success + 契约过/未校验   → review（待评审）
#   error/timeout/stopped     → 状态不动，note 记「派单失败：<status>」
# lead 仍可用 update 显式改状态；自动转移只前进不后退（review→done 由评审/lead 决定）。
def _ts() -> str:
    import datetime as _dt
    return _dt.datetime.now().strftime("%m-%d %H:%M")


def _find(tasks: list[dict], task_id: str) -> dict | None:
    return next((t for t in tasks if str(t.get("id")) == task_id), None)


def on_dispatch(cwd: Path, task_id: str, agent_name: str) -> str | None:
    """派单即登记：任务存在且未终态 → doing（历史记派单人与时刻）。返回新状态或 None。"""
    tasks = load_tasks(cwd)
    t = _find(tasks, task_id)
    if t is None or t.get("status") in ("done", "failed"):
        return None
    prev = str(t.get("status") or "todo")
    if prev != "doing":
        t["status"] = "doing"
    t.setdefault("history", []).append(f"{_ts()} 派单→{agent_name}（{prev}→doing）")
    t.setdefault("dispatches", []).append({"agent": agent_name, "at": _ts()})
    save_tasks(cwd, tasks)
    return "doing"


def on_result(cwd: Path, task_id: str, status: str, handoff_ok: bool | None,
              blocked: bool, agent_name: str = "") -> str | None:
    """回传后自动落状态（见模块说明）。返回新状态或 None（任务不存在/终态）。"""
    tasks = load_tasks(cwd)
    t = _find(tasks, task_id)
    if t is None or t.get("status") in ("done", "failed"):
        return None
    prev = str(t.get("status") or "todo")
    new, note = prev, ""
    if status == "success":
        if blocked:
            new, note = "blocked", f"{agent_name} 回传阻塞（首行「阻塞：」）"
        elif handoff_ok is False:
            new, note = "doing", f"{agent_name} 交接契约未过，待退回重做"
        else:
            new, note = "review", f"{agent_name} 已交付，待评审"
    else:
        note = f"派单失败：{status}"
    if new != prev:
        t["status"] = new
    if note:
        t["note"] = note[:400]
    t.setdefault("history", []).append(f"{_ts()} 回传 {status}（{prev}→{t.get('status')}）")
    if t.get("dispatches"):
        for d in reversed(t["dispatches"]):
            if not d.get("result"):
                d["result"] = status
                break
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
