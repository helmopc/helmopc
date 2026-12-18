"""团队看板（团队功能复查 C1/E1，2026-12-16）：任务单 + 派单账只读面。

- GET /api/team/tasks?sid= ：读会话工作区 work/team/tasks.json（TeamTask 工具真源），
  缺则解析 TASKS.md 表格；按负责人并入 agent_runs 的在跑数/最近结果。
- GET /api/team/runs?sid= ：派发账（agent_runs）——看板「派单记录」与员工成本。
- GET /api/team/timeline?sid= ：协作时间线（turns × agent_runs，前端画甘特）。
- GET /api/team/calendar?sid= ：日历（按本地日期聚合；库内时间戳口径混合须统一归日）。
属主检查走 _get_session_or_404（他人会话 404，不暴露存在性）。
"""
from __future__ import annotations

from fastapi import APIRouter, Query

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
            # 与 loadn.core.team_task.load_tasks / team_gate 同口径：{"tasks": [...]} 或裸列表
            items = data.get("tasks") if isinstance(data, dict) else data
            tasks = [t for t in (items or []) if isinstance(t, dict)]
            source = "tasks.json"
        except (ValueError, OSError, AttributeError):
            tasks = []
    if not tasks and tm.is_file():
        tasks = _md_rows(tm.read_text(encoding="utf-8", errors="replace"))
        if tasks:
            source = "TASKS.md"
    with db_mod.conn() as c:
        runs = [db_mod.to_dict(r) for r in c.execute(
            "SELECT agent_name, subagent_type, status, duration_ms, handoff_ok,"
            " ended_at, team_task, started_at FROM agent_runs WHERE session_id=?"
            " ORDER BY id DESC LIMIT 200", (sid,))]
    by_owner: dict[str, dict] = {}
    for r in runs:
        nm = r["agent_name"] or r["subagent_type"] or ""
        s = by_owner.setdefault(nm, {"running": 0, "runs": 0, "last": None})
        s["runs"] += 1
        if r["status"] == "running":
            s["running"] += 1
        if r["ended_at"] and (s["last"] is None or r["ended_at"] > s["last"]["ended_at"]):
            s["last"] = r
    linked: dict[str, list] = {}
    for r in runs:
        if r.get("team_task"):
            linked.setdefault(str(r["team_task"]), []).append(r)
    for t in tasks:
        t["agent"] = by_owner.get(t.get("owner") or "", {"running": 0, "runs": 0, "last": None})
        t["linked_runs"] = linked.get(str(t.get("id")), [])[:6]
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
            " started_at, ended_at, team_task FROM agent_runs WHERE session_id=?"
            " ORDER BY id DESC LIMIT ?",
            (sid, max(1, min(500, limit))))]
    return {"sid": sid, "runs": rows}


@router.get("/team/timeline")
def team_timeline(sid: str = "", limit: int = 300):
    """协作时间线数据：turns（id/status/起止）+ agent_runs（含 team_task/子会话 id）。
    前端画甘特条：同一 turn 内重叠的 run 条=真实并发；按 agent_name 分泳道。"""
    _get_session_or_404(sid)
    with db_mod.conn() as c:
        turns = [db_mod.to_dict(r) for r in c.execute(
            "SELECT id, status, started_at, finished_at, duration_s FROM turns"
            " WHERE session_id=? ORDER BY id DESC LIMIT ?", (sid, max(1, min(500, limit))))]
        runs = [db_mod.to_dict(r) for r in c.execute(
            "SELECT id, turn_id, sub_session_id, agent_name, subagent_type, status,"
            " handoff_ok, duration_ms, started_at, ended_at, team_task, usage_json"
            " FROM agent_runs WHERE session_id=? ORDER BY id", (sid,))]
    for r in runs:
        r.pop("usage_json", None)
    return {"sid": sid, "turns": turns[::-1], "runs": runs}


def _local_day(ts) -> str:
    """时间戳 → 本地日期。库里的时间戳有两种口径：webui util.iso()=UTC 带时区（turns/
    messages/artifacts），引擎 _iso_now()=本地时区（agent_runs.started_at）；旧的 naive 串按 UTC。
    此前直接切字符串前 10 位：本地 00:00–08:00 的轮次（UTC 还是前一天）与它的派单落在两天。"""
    import datetime as _dt
    s = str(ts or "")
    if not s:
        return ""
    try:
        d = _dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return s[:10]
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.UTC)
    return d.astimezone().date().isoformat()


@router.get("/team/calendar")
def team_calendar(sid: str = "", frm: str = Query("", alias="from"), to: str = ""):
    """日历（超长任务按天回看）：from/to=YYYY-MM-DD（缺省=会话首条消息日期到今天，上限 370 天）。
    按本地日期聚合 turns / agent runs / artifacts / 消息数 + 当天条目（可跳转：
    turn→对话定位，run→agent 视角，artifact→文件）。"""
    import datetime as _dt

    sess = _get_session_or_404(sid)
    with db_mod.conn() as c:
        row = c.execute("SELECT MIN(created_at) a, MAX(created_at) b FROM messages"
                        " WHERE session_id=?", (sid,)).fetchone()
    lo = frm or (_local_day(row["a"]) if (row and row["a"]) else "") or None
    hi = to or None
    if not lo or not hi:
        end = _dt.date.fromisoformat(hi) if hi else _dt.date.today()
        start = _dt.date.fromisoformat(lo) if lo else end - _dt.timedelta(days=41)
        if (end - start).days > 370:
            start = end - _dt.timedelta(days=370)
        lo, hi = start.isoformat(), end.isoformat()
    d0 = _dt.date.fromisoformat(lo)
    d1 = _dt.date.fromisoformat(hi)
    days: dict[str, dict] = {}
    cur = d0
    while cur <= d1:
        days[cur.isoformat()] = {"turns": 0, "runs": 0, "artifacts": 0, "msgs": 0,
                                 "agents": set(), "titles": []}
        cur += _dt.timedelta(days=1)
    # 库里时间戳口径混合（UTC 带时区 / 本地时区）：SQL 窗口按字符串比较各放宽一天，
    # 精确归日交给 _local_day（否则本地 00:00–08:00 的 UTC 行会被字符串窗口漏掉）
    lo_ts = f"{(d0 - _dt.timedelta(days=1)).isoformat()}T00:00:00"
    hi_ts = f"{(d1 + _dt.timedelta(days=1)).isoformat()}T23:59:59"
    entries: list[dict] = []
    with db_mod.conn() as c:
        for r in c.execute("SELECT id, status, started_at, finished_at, duration_s FROM turns"
                           " WHERE session_id=? AND started_at>=? AND started_at<=? ORDER BY id",
                           (sid, lo_ts, hi_ts)):
            day = _local_day(r["started_at"])
            if day not in days:
                continue
            days[day]["turns"] += 1
            entries.append({"kind": "turn", "day": day, "ts": r["started_at"], "id": r["id"],
                            "status": r["status"], "dur": r["duration_s"],
                            "title": _turn_title(c, sid, r["id"])})
        for r in c.execute("SELECT id, turn_id, agent_name, subagent_type, status, started_at,"
                           " ended_at, duration_ms, team_task, handoff_ok FROM agent_runs"
                           " WHERE session_id=? AND started_at>=? AND started_at<=? ORDER BY id",
                           (sid, lo_ts, hi_ts)):
            day = _local_day(r["started_at"])
            if day not in days:
                continue
            days[day]["runs"] += 1
            if r["agent_name"]:
                days[day]["agents"].add(r["agent_name"])
            entries.append({"kind": "run", "day": day, "ts": r["started_at"], "id": r["id"],
                            "turn_id": r["turn_id"], "agent": r["agent_name"], "type": r["subagent_type"], "status": r["status"],
                            "dur": (r["duration_ms"] or 0) / 1000.0, "task": r["team_task"],
                            "handoff": r["handoff_ok"]})
        for r in c.execute("SELECT id, path, title, agent_name, created_at FROM artifacts"
                           " WHERE session_id=? AND created_at>=? AND created_at<=? ORDER BY id",
                           (sid, lo_ts, hi_ts)):
            day = _local_day(r["created_at"])
            if day not in days:
                continue
            days[day]["artifacts"] += 1
            if r["title"]:
                days[day]["titles"].append(r["title"][:40])
            entries.append({"kind": "artifact", "day": day, "ts": r["created_at"], "id": r["id"],
                            "path": r["path"], "title": r["title"], "agent": r["agent_name"]})
        for r in c.execute("SELECT created_at FROM messages"
                           " WHERE session_id=? AND created_at>=? AND created_at<=?",
                           (sid, lo_ts, hi_ts)):
            day = _local_day(r["created_at"])
            if day in days:
                days[day]["msgs"] += 1
    out_days = []
    for k in sorted(days):
        v = days[k]
        v["agents"] = sorted(v["agents"])
        v["titles"] = v["titles"][:3]
        out_days.append({"day": k, **v, "activity": v["turns"] * 3 + v["runs"] * 2 + v["artifacts"]})
    _ = sess
    return {"sid": sid, "from": lo, "to": hi, "days": out_days, "entries": entries}


def _turn_title(c, sid: str, tid: int) -> str:
    r = c.execute("SELECT content FROM messages WHERE session_id=? AND turn_id=?"
                  " AND role='user' ORDER BY id LIMIT 1", (sid, tid)).fetchone()
    return (r["content"] or "")[:60] if r else ""
