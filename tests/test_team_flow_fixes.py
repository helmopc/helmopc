"""团队多任务流程与逻辑修复（2026-12-16 用户：「全部修复」）——对赌：修前红修后绿。

来源：全面测试评审 artifacts/multi-agent-task-flow-review.md（13 条期望契约探针 12 红）。
覆盖（P1）：①agent_runs 幂等键含 sub_session_id（rev28 重建表）②失败/超时回 todo 且计次
③重做路径计次 ④评审派单不改被评任务状态、评审阻塞→todo ⑤未知/终态 team_task → ToolError
⑥日历按本地日期归日（UTC/本地混合口径）；（P2）：⑦依赖未 done 提示 ⑧running 行 ended_at=NULL
⑨评审态看时效 ⑩/tasks 路由兼容列表形态 ⑪create 校验负责人 ⑫工人阻塞后重派不计次/显式退回与重派不双计。
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

import pytest

import tests.helpers as H
from helmopc.tools.base import ToolError
from tests.test_team_review import GOOD_HANDOFF, SlowProvider, _def_md, _Registry


def _defs(tmp_path: Path, *names: str) -> None:
    for n in names:
        _def_md(tmp_path / ".claude" / "agents" / f"{n}.md", "干活。", name=n, handoff="five_section")
    (tmp_path / "artifacts").mkdir(exist_ok=True)
    (tmp_path / "artifacts" / "r.md").write_text("x", encoding="utf-8")


def _mgr(tmp_path: Path, rounds, delay: float = 0.0):
    from helmopc.core.agent_defs import load_agent_defs
    from helmopc.core.subagent import SubagentManager
    extra = load_agent_defs(tmp_path, home=tmp_path / "n")
    prov = SlowProvider(rounds, delay) if delay else H.ScriptedProvider(rounds)
    return SubagentManager(registry=_Registry({}), provider_factory=lambda: prov,
                           cwd=tmp_path, session_id="sess", home=tmp_path, extra_types=extra)


def _good(tmp_path: Path, n: int = 3) -> list:
    return [H.text_round(GOOD_HANDOFF.format(root=tmp_path)) for _ in range(n)]


def _task(tmp_path: Path, tid: str) -> dict:
    from helmopc.core.team_task import load_tasks
    return next(t for t in load_tasks(tmp_path) if t["id"] == tid)


async def _create(tmp_path: Path, tid: str, owner: str, **kw) -> str:
    from helmopc.core.team_task import TeamTaskTool
    args = {"action": "create", "id": tid, "owner": owner, "title": f"{tid} 标题", "contract": "artifacts/x.md"}
    args.update(kw)
    return await TeamTaskTool(tmp_path).execute(args, None)


# ---------------------------------------------------------------- ⑤ 未知 / 终态 team_task → ToolError
async def test_dispatch_with_unknown_team_task_is_toolerror(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    with pytest.raises(ToolError, match="T9"):
        await _mgr(tmp_path, _good(tmp_path)).task("写 PRD", subagent_type="林知夏", team_task="T9")


async def test_dispatch_on_terminal_task_is_toolerror(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    from helmopc.core.team_task import TeamTaskTool
    await TeamTaskTool(tmp_path).execute({"action": "update", "id": "T1", "status": "done"}, None)
    with pytest.raises(ToolError, match="终态"):
        await _mgr(tmp_path, _good(tmp_path)).task("再派", subagent_type="林知夏", team_task="T1")
    assert _task(tmp_path, "T1")["status"] == "done", "拒绝的派单不得留下派单记录/状态变化"
    assert not _task(tmp_path, "T1").get("dispatches")


# ---------------------------------------------------------------- ② 失败/超时回 todo + 计次
async def test_timeout_returns_task_to_todo_and_counts(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    await _mgr(tmp_path, _good(tmp_path), delay=5.0).task(
        "写 PRD", subagent_type="林知夏", team_task="T1", timeout_s=0.5)
    t = _task(tmp_path, "T1")
    assert t["status"] == "todo", f"超时后没人在做，不能留 doing：{t}"
    assert "timeout" in (t.get("note") or "")
    assert t["dispatches"][0]["result"] == "timeout"
    await _mgr(tmp_path, _good(tmp_path)).task("重派", subagent_type="林知夏", team_task="T1")
    t = _task(tmp_path, "T1")
    assert t["status"] == "review" and t["retries"] == 1, f"失败后的重派计退回次数：{t}"


async def test_redispatch_after_review_counts_retry(tmp_path: Path):
    """评审不过 → lead 直接重派（不经 update）→ 计 retries；退回 2 轮后第三次拒绝（升级用户）。"""
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    from helmopc.core.team_task import TeamTaskTool
    tool = TeamTaskTool(tmp_path)
    for i in range(2):
        await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
        await _mgr(tmp_path, _good(tmp_path)).task("重做", subagent_type="林知夏", team_task="T1")
        assert _task(tmp_path, "T1")["retries"] == i + 1
    await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
    with pytest.raises(ToolError, match="升级用户"):
        await _mgr(tmp_path, _good(tmp_path)).task("第三次重做", subagent_type="林知夏", team_task="T1")
    assert _task(tmp_path, "T1")["status"] == "review", "被拒绝的重派不改状态、不留派单记录"
    assert len(_task(tmp_path, "T1")["dispatches"]) == 2


async def test_handoff_failure_redo_counts_retry(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    bad = H.text_round("## 结论\n只写了一节")
    await _mgr(tmp_path, [bad] * 3).task("写 PRD", subagent_type="林知夏", team_task="T1")
    t = _task(tmp_path, "T1")
    assert t["status"] == "todo" and "契约未过" in (t.get("note") or "")
    await _mgr(tmp_path, _good(tmp_path)).task("重做", subagent_type="林知夏", team_task="T1")
    t = _task(tmp_path, "T1")
    assert t["status"] == "review" and t["retries"] == 1


async def test_worker_blocked_redispatch_does_not_count(tmp_path: Path):
    """工人报「阻塞：」= 等外部输入，不是员工的失败——解决后重派不计次。"""
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    blocked_doc = "阻塞：缺数据\n## 结论\n未完成\n## 建议下一步\n给数据"
    await _mgr(tmp_path, [H.text_round(blocked_doc)] * 3).task("写 PRD", subagent_type="林知夏", team_task="T1")
    assert _task(tmp_path, "T1")["status"] == "blocked"
    await _mgr(tmp_path, _good(tmp_path)).task("重派", subagent_type="林知夏", team_task="T1")
    t = _task(tmp_path, "T1")
    assert t["status"] == "review" and t["retries"] == 0


async def test_explicit_update_then_dispatch_no_double_count(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    from helmopc.core.team_task import TeamTaskTool
    tool = TeamTaskTool(tmp_path)
    await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
    await tool.execute({"action": "update", "id": "T1", "status": "doing"}, None)   # +1
    await _mgr(tmp_path, _good(tmp_path)).task("重做", subagent_type="林知夏", team_task="T1")
    assert _task(tmp_path, "T1")["retries"] == 1, "update 置 doing 后重派不得再计一次"


# ---------------------------------------------------------------- ④ 评审派单
async def test_review_dispatch_keeps_status_and_blocking_review_reopens(tmp_path: Path):
    _defs(tmp_path, "周砚", "林知夏")
    await _create(tmp_path, "T1", "林知夏")
    from helmopc.core.team_task import TeamTaskTool
    await TeamTaskTool(tmp_path).execute({"action": "update", "id": "T1", "status": "review"}, None)
    good = _good(tmp_path)
    await _mgr(tmp_path, good).task("评审 T1", subagent_type="周砚", team_task="T1")      # 通过
    t = _task(tmp_path, "T1")
    assert t["status"] == "review", f"评审派单/通过不改被评任务状态：{t}"
    assert t["dispatches"][-1]["role"] == "review" and "评审已回传" in t["note"]
    blocked_doc = "阻塞：P0 缺陷两处\n## 结论\n不通过\n## 建议下一步\n修后复审"
    await _mgr(tmp_path, [H.text_round(blocked_doc)] * 3).task("复审", subagent_type="周砚", team_task="T1")
    t = _task(tmp_path, "T1")
    assert t["status"] == "todo" and "评审未通过" in t["note"], f"评审阻塞=回原岗重做，不是 blocked：{t}"
    assert t["retries"] == 0, "评审本身不计退回；回原岗重派时计"


async def test_review_dispatch_on_review_task_goes_doing(tmp_path: Path):
    """评审本身是任务单里的一条任务（T3 owner=周砚，todo）时走普通派单语义。"""
    _defs(tmp_path, "周砚")
    await _create(tmp_path, "T3", "周砚", title="独立评审")
    await _mgr(tmp_path, _good(tmp_path)).task("做评审任务", subagent_type="周砚", team_task="T3")
    t = _task(tmp_path, "T3")
    assert t["status"] == "review" and t["dispatches"][0]["role"] == "work"


# ---------------------------------------------------------------- ⑦ 依赖提示 / ⑪ 负责人校验
async def test_dispatch_with_unmet_dependency_warns_at_tail(tmp_path: Path):
    _defs(tmp_path, "陈默")
    await _create(tmp_path, "T1", "陈默")
    await _create(tmp_path, "T2", "陈默", depends_on="T1")
    out = await _mgr(tmp_path, _good(tmp_path)).task("做 T2", subagent_type="陈默", team_task="T2")
    assert out.startswith("[handoff ok]"), "依赖提示不得扰动机器头/首行"
    assert "[任务单提示：T2 依赖的 T1（todo）尚未 done" in out
    await _create(tmp_path, "T3", "陈默", depends_on="T1")
    out2 = await _mgr(tmp_path, _good(tmp_path)).task("做 T3", subagent_type="陈默", team_task="T3")
    assert "T1（todo）" in out2, "上游仍是 todo（未 done）→ 仍提示"
    from helmopc.core.team_task import TeamTaskTool
    await TeamTaskTool(tmp_path).execute({"action": "update", "id": "T1", "status": "done"}, None)
    await _create(tmp_path, "T4", "陈默", depends_on="T1")
    out3 = await _mgr(tmp_path, _good(tmp_path)).task("做 T4", subagent_type="陈默", team_task="T4")
    assert "任务单提示" not in out3, "上游 done 后不再打扰"


async def test_create_with_unknown_owner_warns(tmp_path: Path):
    _defs(tmp_path, "林知夏")
    out = await _create(tmp_path, "T1", "周研")
    assert "已登记 T1" in out and "周研" in out and "不在员工清单" in out
    out2 = await _create(tmp_path, "T2", "林知夏")
    assert "不在员工清单" not in out2


def test_first_line_blocked_tolerates_machine_prefixes():
    from helmopc.core.team_task import first_line_blocked as f
    assert f("[handoff ok]\n[团队预算] 已用 派单 3/40（已达 80%，请收束）\n阻塞：缺数据") is True
    assert f("[handoff ok]\n## 结论\n做成了\n阻塞：不是首行") is False


# ---------------------------------------------------------------- ① 派发账幂等键（rev28）
def _open_db(path: Path) -> sqlite3.Connection:
    from helmopc_webui.db import SCHEMA
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def test_agent_runs_key_distinguishes_dispatches(tmp_path: Path):
    from helmopc_webui import org as org_mod
    c = _open_db(tmp_path / "t.db")
    base = {"session_id": "s", "turn_id": 1, "prompt_hash": "h", "status": "success"}
    org_mod.record_agent_run(c, {**base, "agent_name": "周砚", "subagent_type": "周砚", "sub_session_id": "sub-a"})
    org_mod.record_agent_run(c, {**base, "agent_name": "顾聆", "subagent_type": "顾聆", "sub_session_id": "sub-b"})
    org_mod.record_agent_run(c, {**base, "agent_name": "周砚", "subagent_type": "周砚", "sub_session_id": "sub-c"})
    rows = c.execute("SELECT agent_name, sub_session_id FROM agent_runs ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("周砚", "sub-a"), ("顾聆", "sub-b"), ("周砚", "sub-c")]
    # 同一子会话重复到达（quiet 重放）仍是更新而非新增
    org_mod.record_agent_run(c, {**base, "agent_name": "周砚", "subagent_type": "周砚",
                                 "sub_session_id": "sub-c", "duration_ms": 99})
    assert c.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0] == 3
    assert c.execute("SELECT duration_ms FROM agent_runs WHERE sub_session_id='sub-c'").fetchone()[0] == 99
    # 缺 sub_session_id 的旧宿主事件：空串键仍幂等
    org_mod.record_agent_run(c, {**base, "prompt_hash": "h2", "agent_name": "x"})
    org_mod.record_agent_run(c, {**base, "prompt_hash": "h2", "agent_name": "x"})
    assert c.execute("SELECT COUNT(*) FROM agent_runs WHERE prompt_hash='h2'").fetchone()[0] == 1


def test_rev28_migrates_old_unique_key(tmp_path: Path):
    """旧库（rev27：UNIQUE(session,turn,prompt_hash)）→ _migrate 重建表：数据照搬、新键生效。"""
    from helmopc_webui import db as db_mod
    from helmopc_webui import org as org_mod
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE agent_runs (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      session_id TEXT NOT NULL, turn_id INTEGER, sub_session_id TEXT, agent_name TEXT,
      subagent_type TEXT, status TEXT NOT NULL DEFAULT 'success', prompt_hash TEXT NOT NULL,
      handoff_ok INTEGER, handoff_missing TEXT, duration_ms INTEGER, num_turns INTEGER,
      usage_json TEXT, error TEXT, started_at TEXT, ended_at TEXT, team_task TEXT,
      UNIQUE(session_id, turn_id, prompt_hash));
    CREATE INDEX idx_agent_runs_session ON agent_runs(session_id, id);
    INSERT INTO kv(key, value) VALUES ('schema_rev', '27');
    INSERT INTO agent_runs(session_id, turn_id, prompt_hash, agent_name, subagent_type, status, started_at, ended_at, team_task)
      VALUES ('s', 1, 'h', '陈默', '陈默', 'success', '2026-12-16T09:00:00+08:00', '2026-12-16T09:01:00+08:00', 'T1');
    """)
    c.commit()
    c.executescript(db_mod.SCHEMA)             # 与 conn() 同序：IF NOT EXISTS 不动旧表
    db_mod._migrate(c)
    sql = c.execute("SELECT sql FROM sqlite_master WHERE name='agent_runs'").fetchone()[0]
    assert "UNIQUE(session_id, turn_id, prompt_hash, sub_session_id)" in sql, sql
    assert c.execute("SELECT agent_name, team_task FROM agent_runs").fetchone()[0] == "陈默"
    org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": "h",
                                 "agent_name": "顾聆", "subagent_type": "顾聆", "sub_session_id": "sub-x"})
    assert c.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0] == 2, "旧键下会冲突的同 prompt 派单现在各自一行"
    idx = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='agent_runs'")]
    assert "idx_agent_runs_session" in idx, idx
    db_mod._migrate(c)                          # 幂等：第二次不再重建
    assert c.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0] == 2
    c.close()


def test_running_run_has_null_ended_at(tmp_path: Path):
    from helmopc_webui import org as org_mod
    c = _open_db(tmp_path / "t.db")
    org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": "h", "agent_name": "江晓",
                                 "subagent_type": "江晓", "status": "running", "sub_session_id": "sub-r",
                                 "started_at": "2026-12-16T20:00:00+08:00"})
    assert c.execute("SELECT ended_at FROM agent_runs").fetchone()[0] is None
    org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": "h", "agent_name": "江晓",
                                 "subagent_type": "江晓", "status": "success", "sub_session_id": "sub-r",
                                 "started_at": "2026-12-16T20:00:00+08:00", "duration_ms": 5000})
    assert c.execute("SELECT ended_at FROM agent_runs").fetchone()[0]


# ---------------------------------------------------------------- ⑨ 评审态看时效
def test_review_done_requires_review_after_last_work(tmp_path: Path):
    from helmopc_webui import org as org_mod
    c = _open_db(tmp_path / "t.db")

    def run(name, at, status="success"):
        org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": f"h-{name}-{at}",
                                     "agent_name": name, "subagent_type": name, "status": status,
                                     "started_at": at, "sub_session_id": f"sub-{name}-{at}"})

    run("陈默", "2026-12-16T09:00:00+08:00")
    run("周砚", "2026-12-16T10:00:00+08:00")
    assert org_mod.session_team_usage(c, "s")[1] is True, "评审在最后一个工人派单之后"
    run("陈默", "2026-12-16T11:00:00+08:00")          # 评审后又有修复派单
    assert org_mod.session_team_usage(c, "s")[1] is False, "评审之后又有派单 → 必须复审"
    run("周砚", "2026-12-16T12:00:00+08:00")
    assert org_mod.session_team_usage(c, "s")[1] is True
    run("周砚", "2026-12-16T13:00:00+08:00", status="timeout")
    assert org_mod.session_team_usage(c, "s")[1] is True, "评审超时不抹掉此前的有效评审态"


# ---------------------------------------------------------------- ⑩ 预算用量看滚动窗口（2026-12-17）
def test_team_usage_window_counts_only_recent_runs(tmp_path: Path):
    """window_hours>0 只累计窗口内启动的派单（此前终身累计——长寿会话迟早永久熔断：
    7 次派单 31.4M token 即卡死，只能改配置解锁）；不传窗口/窗口=0 仍终身累计；
    评审态看全史不受窗口影响。"""
    from datetime import datetime, timedelta

    from helmopc_webui import org as org_mod
    c = _open_db(tmp_path / "t.db")
    old = (datetime.now(dt.UTC) - timedelta(hours=30)).isoformat(timespec="seconds")
    new = (datetime.now(dt.UTC) - timedelta(hours=1)).isoformat(timespec="seconds")

    def run(name, at, tokens):
        org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": f"h-{name}-{at}",
                                     "agent_name": name, "subagent_type": name, "status": "success",
                                     "started_at": at, "duration_ms": 3_600_000,
                                     "sub_session_id": f"sub-{name}-{at}",
                                     "usage": {"input_tokens": tokens}})

    run("陈默", old, 5_000_000)
    run("周砚", new, 1_000_000)
    used_all, reviewed_all = org_mod.session_team_usage(c, "s")
    assert used_all["used_dispatch"] == 2 and used_all["used_tokens"] == 6_000_000, "不传窗口=终身累计"
    used_16, reviewed_16 = org_mod.session_team_usage(c, "s", window_hours=16)
    assert used_16["used_dispatch"] == 1 and used_16["used_tokens"] == 1_000_000, "窗口外的派单不计"
    assert used_16["used_hours"] == 1.0
    assert reviewed_16 is True and reviewed_all is True, "评审态看全史，不受窗口影响"
    used_0, _ = org_mod.session_team_usage(c, "s", window_hours=0)
    assert used_0["used_dispatch"] == 2, "max_hours=0（不限小时）时仍终身累计"


# ---------------------------------------------------------------- ⑥⑩ 看板 / 日历路由
async def _team_session(client, title: str) -> str:
    r = await client.post("/api/sessions", json={"title": title, "profile": "team"})
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


async def test_calendar_buckets_turn_and_its_run_on_same_local_day(client):
    """同一时刻的轮次（UTC 口径）与它的派单（本地时区口径）必须落在同一天（本地日期）。
    时刻取「本地 02:30」而非写死字符串：CI runner 是 UTC，写死 +08:00 的期望在 UTC 机器上必红
    （首跑实证）；在 UTC runner 上两种口径同日，退化为一致性检查，在 UTC+8 本机上是真分日场景。"""
    from helmopc_webui import db as db_mod
    from helmopc_webui import org as org_mod
    sid = await _team_session(client, "时区对赌")
    local = dt.datetime.now().astimezone().replace(hour=2, minute=30, second=0, microsecond=0)
    utc_s = local.astimezone(dt.UTC).isoformat(timespec="seconds")
    local_s = local.isoformat(timespec="seconds")
    day = dt.datetime.fromisoformat(utc_s).astimezone().date().isoformat()
    assert day == local.date().isoformat()
    with db_mod.conn() as c:
        cur = c.execute("INSERT INTO turns(session_id, status, started_at, finished_at, duration_s)"
                        " VALUES (?,?,?,?,?)",
                        (sid, "done", utc_s, utc_s, 60))
        tid = cur.lastrowid
        org_mod.record_agent_run(c, {
            "session_id": sid, "turn_id": tid, "prompt_hash": "h", "agent_name": "陈默",
            "subagent_type": "陈默", "status": "success", "duration_ms": 60000,
            "started_at": local_s, "ended_at": local_s, "team_task": "T1"})
    d0 = (local.date() - dt.timedelta(days=1)).isoformat()
    d1 = (local.date() + dt.timedelta(days=1)).isoformat()
    cal = (await client.get(f"/api/team/calendar?sid={sid}&from={d0}&to={d1}")).json()
    turn_days = {e["day"] for e in cal["entries"] if e["kind"] == "turn"}
    run_days = {e["day"] for e in cal["entries"] if e["kind"] == "run"}
    assert turn_days == run_days == {day}, (turn_days, run_days)
    # 只查该本地日：UTC 口径的轮次（字符串日期可能是前一天）也要进来——字符串窗口放宽一天后按本地日期精确归日
    only = (await client.get(f"/api/team/calendar?sid={sid}&from={day}&to={day}")).json()
    kinds = sorted(e["kind"] for e in only["entries"])
    assert kinds == ["run", "turn"], kinds
    assert only["days"][0]["turns"] == 1 and only["days"][0]["runs"] == 1


async def test_team_tasks_route_tolerates_list_json(client):
    from helmopc_webui import workspace as ws_mod
    sid = await _team_session(client, "列表形态")
    d = ws_mod.ws_of(sid) / "work" / "team"
    d.mkdir(parents=True, exist_ok=True)
    (d / "tasks.json").write_text(json.dumps(
        [{"id": "T1", "owner": "陈默", "title": "x", "contract": "y", "status": "todo"}]), encoding="utf-8")
    r = await client.get(f"/api/team/tasks?sid={sid}")
    assert r.status_code == 200 and r.json()["tasks"][0]["id"] == "T1", f"{r.status_code} {r.text[:120]}"


async def test_timeline_running_run_has_no_end(client):
    from helmopc_webui import db as db_mod
    from helmopc_webui import org as org_mod
    sid = await _team_session(client, "时间线在跑")
    name = "在跑探针员"                      # 共享测试库里不与别人的 running 行撞名（org 树按名全局计数）
    with db_mod.conn() as c:
        org_mod.record_agent_run(c, {"session_id": sid, "turn_id": 1, "prompt_hash": "h",
                                     "agent_name": name, "subagent_type": name, "status": "running",
                                     "started_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
    tl = (await client.get(f"/api/team/timeline?sid={sid}")).json()
    run = next(r for r in tl["runs"] if r["status"] == "running")
    assert run["ended_at"] is None and run["started_at"]
    board = (await client.get(f"/api/team/tasks?sid={sid}")).json()
    assert board["by_owner"][name] == {"running": 1, "runs": 1, "last": None}


async def test_calendar_from_to_params_take_effect(client):
    """翻月靠 from/to（前端一直这么传）；此前 FastAPI 参数名是 frm 且无 alias → from 被忽略，
    永远返回缺省窗口，历史月份全空。"""
    from helmopc_webui import db as db_mod
    from helmopc_webui import org as org_mod
    sid = await _team_session(client, "日历范围")
    with db_mod.conn() as c:
        org_mod.record_agent_run(c, {"session_id": sid, "turn_id": 1, "prompt_hash": "h", "agent_name": "顾聆",
                                     "subagent_type": "顾聆", "status": "success", "duration_ms": 1000,
                                     "started_at": "2026-01-15T10:00:00+08:00", "ended_at": "2026-01-15T10:00:01+08:00"})
    cal = (await client.get(f"/api/team/calendar?sid={sid}&from=2026-01-01&to=2026-01-31")).json()
    assert cal["from"] == "2026-01-01" and cal["to"] == "2026-01-31" and len(cal["days"]) == 31
    day = next(d for d in cal["days"] if d["day"] == "2026-01-15")
    assert day["runs"] == 1 and day["agents"] == ["顾聆"], day
    assert [e["kind"] for e in cal["entries"]] == ["run"]
    # 今天的默认窗口不含 1 月那条
    default = (await client.get(f"/api/team/calendar?sid={sid}")).json()
    assert all(e["day"] != "2026-01-15" for e in default["entries"])


def test_close_orphan_runs_marks_stale_running(tmp_path: Path):
    """webui 重启时仍在跑的派单行→stopped（否则组织树「出勤中」永久亮着）；收养回传的幂等
    upsert 仍能把它改回真实结果。"""
    from helmopc_webui import org as org_mod
    c = _open_db(tmp_path / "t.db")
    org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": "h1", "agent_name": "江晓",
                                 "subagent_type": "江晓", "status": "running", "sub_session_id": "sub-1",
                                 "started_at": "2026-12-16T20:00:00+08:00"})
    assert org_mod.running_by_name(c) == {"江晓": 1}
    assert org_mod.close_orphan_runs(c) == 1
    assert org_mod.running_by_name(c) == {}
    row = c.execute("SELECT status, ended_at, error FROM agent_runs").fetchone()
    assert row["status"] == "stopped" and row["ended_at"] and "孤儿" in row["error"]
    assert org_mod.close_orphan_runs(c) == 0, "幂等"
    org_mod.record_agent_run(c, {"session_id": "s", "turn_id": 1, "prompt_hash": "h1", "agent_name": "江晓",
                                 "subagent_type": "江晓", "status": "success", "sub_session_id": "sub-1",
                                 "duration_ms": 1200})
    assert c.execute("SELECT status FROM agent_runs").fetchone()[0] == "success"
