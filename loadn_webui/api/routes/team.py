"""团队看板（团队功能复查 C1/E1，2026-12-16）：任务单 + 派单账只读面。

- GET /api/team/tasks?sid= ：读会话工作区 work/team/tasks.json（TeamTask 工具真源），
  缺则解析 TASKS.md 表格；按负责人并入 agent_runs 的在跑数/最近结果。
- GET /api/team/runs?sid= ：派发账（agent_runs）——看板「派单记录」与员工成本。
属主检查走 _get_session_or_404（他人会话 404，不暴露存在性）。
"""
from __future__ import annotations

from fastapi import APIRouter

from ... import db as db_mod
from ... import workspace as ws_mod
from ._common import _get_session_or_404

router = APIRouter(prefix="/api")


def _md_rows(text: str) -> list[dict]:
    rows: list[dict] = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln.startswith("|") or set(ln) <= set("|-: "):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if not cells or cells[0].lower() == "id":
            continue
        rows.append({"id": cells[0], "owner": cells[1] if len(cells) > 1 else "",
                     "title": cells[2] if len(cells) > 2 else "",
                     "contract": cells[3] if len(cells) > 3 else "",
                     "reviewer": cells[4] if len(cells) > 4 else "",
                     "depends_on": cells[5] if len(cells) > 5 else "—",
                     "status": (cells[6] if len(cells) > 6 else "todo").lower(),
                     "retries": 0})
    return rows


@router.get("/team/tasks")
def team_tasks(sid: str = ""):
    _get_session_or_404(sid)
    ws = ws_mod.ws_of(sid)
    tj = ws / "work" / "team" / "tasks.json"
    tm = ws / "work" / "team" / "TASKS.md"
    tasks: list[dict] = []
    source = "none"
    if tj.is_file():
        try:
            import json
            data = json.loads(tj.read_text(encoding="utf-8"))
            tasks = [t for t in (data.get("tasks") or []) if isinstance(t, dict)]
            source = "tasks.json"
        except (ValueError, OSError):
            tasks = []
    if not tasks and tm.is_file():
        tasks = _md_rows(tm.read_text(encoding="utf-8", errors="replace"))
        if tasks:
            source = "TASKS.md"
    with db_mod.conn() as c:
        runs = [db_mod.to_dict(r) for r in c.execute(
            "SELECT agent_name, subagent_type, status, duration_ms, handoff_ok,"
            " ended_at FROM agent_runs WHERE session_id=? ORDER BY id DESC LIMIT 200",
            (sid,))]
    by_owner: dict[str, dict] = {}
    for r in runs:
        nm = r["agent_name"] or r["subagent_type"] or ""
        s = by_owner.setdefault(nm, {"running": 0, "runs": 0, "last": None})
        s["runs"] += 1
        if r["status"] == "running":
            s["running"] += 1
        if r["ended_at"] and (s["last"] is None or r["ended_at"] > s["last"]["ended_at"]):
            s["last"] = r
    for t in tasks:
        t["agent"] = by_owner.get(t.get("owner") or "", {"running": 0, "runs": 0, "last": None})
    report = ws / "work" / "team" / "REPORT.md"
    return {"sid": sid, "source": source, "tasks": tasks,
            "report_ok": report.is_file() and "评审结论" in report.read_text(
                encoding="utf-8", errors="replace"),
            "by_owner": by_owner}


@router.get("/team/runs")
def team_runs(sid: str = "", limit: int = 100):
    _get_session_or_404(sid)
    with db_mod.conn() as c:
        rows = [db_mod.to_dict(r) for r in c.execute(
            "SELECT id, turn_id, sub_session_id, agent_name, subagent_type, status,"
            " handoff_ok, handoff_missing, duration_ms, num_turns, usage_json, error,"
            " started_at, ended_at FROM agent_runs WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (sid, max(1, min(500, limit))))]
    return {"sid": sid, "runs": rows}
