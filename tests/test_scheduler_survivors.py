"""调度两文件突变存活对赌（2026-12-13，routes/schedules.py + scheduler.py 窄集重扫）。

分诊（work/mutate_triage_sched.md）：v1 119 条存活里大片是映射漏文件的假存活
（test_dormant_gate / test_routines / test_goal_contract 没进 TARGET_TESTS，已补）；
本文件只盯**真缺口**——用例此前从未观测到的既有正确行为，每条对赌一个或一组
存活变异体，不改产品代码。编号对应分诊表（routes #N / scheduler sN）。
"""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest

from helmopc_webui import db as db_mod
from helmopc_webui.scheduler import Scheduler
from helmopc_webui.util import iso

pytestmark = [pytest.mark.coverage("platform.routes"), pytest.mark.coverage("platform.scheduler")]

_U_A = {"id": 9101, "role": "user", "username": "surv-a"}
_U_B = {"id": 9102, "role": "user", "username": "surv-b"}
_ADMIN = {"id": 9100, "role": "admin", "username": "surv-admin"}


def _as(monkeypatch, user) -> None:
    """切换请求通道（同 test_owner_visibility）：None=token 通道，dict=cookie 用户。"""
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _sid(client, title="存活对赌") -> str:
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


async def _job(client, sid, **body):
    payload = {"kind": "message", "session_id": sid, "prompt": "p", "at": "2030-01-01 08:00"}
    payload.update(body)
    r = await client.post("/api/schedules", json=payload)
    assert r.status_code == 200, r.text
    return r.json()["job"]


def _job_dict(**kw) -> dict:
    base = {"id": 1, "session_id": "s1", "kind": "message", "label": "对赌",
            "prompt": "检查状态", "due_at": iso(), "every_s": None, "cron": None,
            "max_fires": 10, "fires": 0, "status": "active", "last_fired_at": None,
            "title": None, "profile": None, "engine": None,
            "destination": "dashboard", "is_system": 0, "goal": None,
            "exempt_dormant": 0}
    base.update(kw)
    return base


class _BoomEngine:
    async def submit(self, sid, text, mode="foreground", attachments=None,
                     no_plan: bool = False):
        raise OSError("磁盘满（模拟）")


# ================================================================ routes：安全门
async def test_patch_schedule_owner_gate_404(client, monkeypatch):
    """>>> #3/#7：非属主 PATCH → 404（不是 405、不是放行）。无主行只归 admin/token；
    他人行对普通用户 404；admin 通道 200。此前属主门只有列表用例，PATCH 面零对赌。"""
    legacy = await _job(client, await _sid(client, "无主"))
    _as(monkeypatch, _U_A)
    mine = await _job(client, await _sid(client, "u-a 的"))
    try:
        _as(monkeypatch, _U_A)
        r = await client.patch(f"/api/schedules/{legacy['id']}", json={"label": "hack"})
        assert r.status_code == 404, "无主行对普通用户须 404（越权不暴露存在性）"
        _as(monkeypatch, _U_B)
        r = await client.patch(f"/api/schedules/{mine['id']}", json={"label": "hack"})
        assert r.status_code == 404, "他人行对普通用户须 404"
        _as(monkeypatch, _U_A)
        r = await client.patch(f"/api/schedules/{mine['id']}", json={"label": "自己的"})
        assert r.status_code == 200 and r.json()["ok"] is True and r.json()["job"]["label"] == "自己的"
        _as(monkeypatch, _ADMIN)
        r = await client.patch(f"/api/schedules/{legacy['id']}", json={"label": "admin 改"})
        assert r.status_code == 200 and r.json()["job"]["label"] == "admin 改"
    finally:
        _as(monkeypatch, None)
        for j in (legacy, mine):
            await client.delete(f"/api/schedules/{j['id']}")


async def test_delete_system_job_requires_admin(client, monkeypatch):
    """>>> #11/#17：删内置心跳——普通用户 403（不是 404）、admin 200 且 ok 为真；
    admin 删除写永久关闭哨兵。"""
    from helmopc_webui.scheduler import ensure_heartbeat
    with db_mod.conn() as c:
        c.execute("DELETE FROM scheduled_jobs WHERE is_system=1")
        c.execute("DELETE FROM kv WHERE key='heartbeat_disabled'")
    ensure_heartbeat(None)
    with db_mod.conn() as c:
        jid = c.execute("SELECT id FROM scheduled_jobs WHERE is_system=1").fetchone()["id"]
    try:
        _as(monkeypatch, _U_A)
        r = await client.delete(f"/api/schedules/{jid}")
        assert r.status_code == 403, "内置任务删除需要管理员"
        _as(monkeypatch, _ADMIN)
        r = await client.delete(f"/api/schedules/{jid}")
        assert r.status_code == 200 and r.json()["ok"] is True
        with db_mod.conn() as c:
            assert c.execute("SELECT value FROM kv WHERE key='heartbeat_disabled'").fetchone()["value"] == "1"
    finally:
        _as(monkeypatch, None)
        with db_mod.conn() as c:
            c.execute("DELETE FROM kv WHERE key='heartbeat_disabled'")


# ================================================================ routes：语义缺口
async def test_create_same_label_without_replace_keeps_both(client):
    """>>> #1：replace_same_label 缺省时，同 label 的 active 旧行**不得**被顶掉
    （and→or 反转=只要带 label 就删旧行）；带 replace 才删。"""
    sid = await _sid(client, "replace")
    body = {"kind": "message", "session_id": sid, "prompt": "拦停唤醒",
            "label": "存活对赌·同标签", "in": "1h"}

    def _rows():
        with db_mod.conn() as c:
            return c.execute("SELECT id,status FROM scheduled_jobs WHERE session_id=? AND label=?",
                             (sid, body["label"])).fetchall()

    r1 = await client.post("/api/schedules", json=body)
    assert r1.status_code == 200 and r1.json()["ok"] is True and r1.json()["replaced"] == 0
    r2 = await client.post("/api/schedules", json=body)          # 不带 replace
    assert r2.json()["replaced"] == 0, "未要求替换不得删旧行"
    assert len(_rows()) == 2, "两行并存"
    r3 = await client.post("/api/schedules", json={**body, "replace_same_label": True})
    assert r3.json()["replaced"] == 2 and len(_rows()) == 1


async def test_patch_goal_short_value_saved(client):
    """>>> #8：PATCH 短 goal → 200 且落库（and→or 反转=任何非空 goal 都 400）；
    空白 goal → None。"""
    job = await _job(client, await _sid(client, "goal"))
    r = await client.patch(f"/api/schedules/{job['id']}", json={"goal": "日化 1%"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.json()["job"]["goal"] == "日化 1%"
    r = await client.patch(f"/api/schedules/{job['id']}", json={"goal": "   "})
    assert r.status_code == 200 and r.json()["job"]["goal"] is None
    await client.delete(f"/api/schedules/{job['id']}")


async def test_patch_status_noop_keeps_due_at(client):
    """>>> #10：对已 active 的 job 再 PATCH active / 对已 paused 的再 PATCH paused
    都是幂等——不得重算 due_at（and→or 反转会走进改期分支）；只有「恢复过期的
    cron」才重算（对照）。"""
    job = await _job(client, await _sid(client, "幂等"), cron="0 20 * * *")
    past = "2000-01-01T00:00:00+00:00"
    jid = job["id"]
    with db_mod.conn() as c:
        db_mod.update_job(c, jid, due_at=past)
    r = await client.patch(f"/api/schedules/{jid}", json={"status": "active"})
    assert r.status_code == 200 and r.json()["job"]["due_at"] == past, "已 active：幂等不改期"
    with db_mod.conn() as c:
        db_mod.update_job(c, jid, status="paused")
    r = await client.patch(f"/api/schedules/{jid}", json={"status": "paused"})
    assert r.status_code == 200 and r.json()["job"]["due_at"] == past, "已 paused：幂等不改期"
    r = await client.patch(f"/api/schedules/{jid}", json={"status": "active"})
    assert r.json()["job"]["due_at"] > iso(), "恢复过期 cron 才从现在重算（对照）"
    await client.delete(f"/api/schedules/{jid}")


async def test_patch_new_session_profile_and_engine_saved(client):
    """>>> #14/#15/#16：PATCH profile="auto" 放行（mutant 把 auto 当未知 profile 拒）、
    具名 profile 落库、空值清空；engine 同理（or→and 反转=永远存 None）。"""
    r = await client.post("/api/schedules", json={"kind": "new_session", "prompt": "p",
                                                  "cron": "0 5 * * *", "profile": "coder"})
    assert r.status_code == 200, r.text
    jid = r.json()["job"]["id"]
    cases = [({"profile": "auto"}, "auto"), ({"profile": "assistant"}, "assistant"),
             ({"profile": ""}, None), ({"engine": "helmopc"}, "helmopc"), ({"engine": ""}, None)]
    for body, want in cases:
        r = await client.patch(f"/api/schedules/{jid}", json=body)
        assert r.status_code == 200, (body, r.text)
        key = next(iter(body))
        assert r.json()["job"][key] == want, (body, r.json()["job"][key])
    await client.delete(f"/api/schedules/{jid}")


async def test_patch_boundaries_accept_documented_minima(client):
    """>>> #20/#24：max_fires=1（单次任务）与 every_s=60（文档化最小间隔）是合法值，
    下界常数 +1 不得把它们拒掉；#27：坏 at → 400（不是 401）。"""
    job = await _job(client, await _sid(client, "边界"))
    jid = job["id"]
    r = await client.patch(f"/api/schedules/{jid}", json={"max_fires": 1})
    assert r.status_code == 200 and r.json()["job"]["max_fires"] == 1
    r = await client.patch(f"/api/schedules/{jid}", json={"every_s": 60})
    assert r.status_code == 200 and r.json()["job"]["every_s"] == 60
    r = await client.patch(f"/api/schedules/{jid}", json={"at": "not-a-time"})
    assert r.status_code == 400
    await client.delete(f"/api/schedules/{jid}")


async def test_resume_at_job_keeps_overdue_due_at(client):
    """>>> #21：at/in 类任务恢复时 due_at **不动**（保留补投语义——源码注释明示；
    只对 cron 重算）。and→or 反转会拿 cron=None 去重算 → 500。"""
    job = await _job(client, await _sid(client, "补投"))
    past = "2000-01-01T00:00:00+00:00"
    with db_mod.conn() as c:
        db_mod.update_job(c, job["id"], status="paused", due_at=past)
    r = await client.patch(f"/api/schedules/{job['id']}", json={"status": "active"})
    assert r.status_code == 200, r.text
    assert r.json()["job"]["status"] == "active"
    assert r.json()["job"]["due_at"] == past, "at 类恢复保留过期 due_at（到点补投一次）"
    await client.delete(f"/api/schedules/{job['id']}")


# ================================================================ scheduler：fire / claim
@pytest.fixture()
def sched():
    return Scheduler(_BoomEngine())


def _mk_job(**kw) -> int:
    kw.setdefault("prompt", "检查")
    kw.setdefault("max_fires", 10)
    with db_mod.conn() as c:
        return db_mod.create_job(c, **kw)


async def test_cron_job_failure_stays_active(sched):
    """>>> s55：cron job 投递失败**不**置 paused（按 claim 节奏自愈）；只有单次
    job（无 cron 无 every）失败才 paused 可见（test_r6 已证）。and→or 反转会
    把 cron job 也 paused。"""
    jid = _mk_job(kind="new_session", title="cron 失败", cron="*/5 * * * *",
                  due_at=iso())
    with db_mod.conn() as c:
        job = dict(db_mod.get_job(c, jid))
    assert await sched.fire(job) is False
    with db_mod.conn() as c:
        job = db_mod.get_job(c, jid)
    assert job["status"] == "active", "cron job 失败须保持 active"
    assert job["due_at"] > iso()


async def test_fire_cas_loses_to_concurrent_claim(sched):
    """>>> s73：compare-and-set 占位失败（他方 tick 已改 due_at）→ 不投递、不计触发。
    return False→True 反转会把它算成一次触发。"""
    jid = _mk_job(kind="new_session", title="CAS", due_at=iso())
    with db_mod.conn() as c:
        stale = dict(db_mod.get_job(c, jid))
        db_mod.update_job(c, jid, due_at="2999-01-01T00:00:00+00:00")   # 他方已占位
    assert await sched.fire(stale) is False
    with db_mod.conn() as c:
        assert db_mod.get_job(c, jid)["fires"] == 0


async def test_fire_claim_failure_returns_false(sched, monkeypatch):
    """>>> s54：claim 自身失败（UPDATE 抛）→ 原样不计触发、不投递（下轮再试）。"""
    class _BoomConn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a, **k):
            raise OSError("database is locked")

    monkeypatch.setattr(db_mod, "conn", lambda: _BoomConn())
    assert await sched.fire(_job_dict()) is False


async def test_fire_message_deleted_session_returns_false(sched, client):
    """>>> s58：目标会话行已不存在 → job 置 done、fire 返 False（不计触发）。"""
    sid = await _sid(client, "会话已删")
    jid = _mk_job(session_id=sid, due_at=iso())
    with db_mod.conn() as c:
        c.execute("DELETE FROM sessions WHERE id=?", (sid,))
        job = dict(db_mod.get_job(c, jid))
    assert await sched.fire(job) is False
    with db_mod.conn() as c:
        assert db_mod.get_job(c, jid)["status"] == "done"


# ================================================================ scheduler：new_session 投递后三面
async def test_new_session_fire_publishes_and_delivers(client):
    """>>> s19/s40/s60（new_sid or sid → and：事件/通知/产物三面全失效）、s18
    （steered 默认翻 True）、s39（prof_name=="auto" 反转：具名 profile 被 auto_match
    顶替）。到点新建会话后：事件落在新会话、steered=False、new_session=True；
    notify+artifact 的产物目录建在**新会话**工作区；会话 profile 是 job 指定的 coder。"""
    eng = _RealEngine()
    s = Scheduler(eng)
    jid = _mk_job(kind="new_session", title="三面对赌", prompt="跑一遍全平台巡检并出报告",
                  profile="coder", cron="0 20 * * *", due_at=iso(),
                  destination="notify+artifact")
    assert await s.tick() >= 1
    with db_mod.conn() as c:
        job = db_mod.get_job(c, jid)
        new_sid = job["session_id"]
        prof = c.execute("SELECT profile FROM sessions WHERE id=?", (new_sid,)).fetchone()["profile"]
        ev = c.execute("SELECT data_json FROM session_events WHERE session_id=? "
                       "AND type='job_fired' ORDER BY id DESC LIMIT 1", (new_sid,)).fetchone()
    assert job["fires"] == 1
    assert new_sid and prof == "coder", "新建会话的 profile 须是 job 指定的具名 profile"
    assert ev is not None, "job_fired 事件须落在新会话（SSE 面）"
    data = json.loads(ev["data_json"])
    assert data["steered"] is False and data["new_session"] is True
    from helmopc_webui import workspace as ws_mod
    assert (ws_mod.ws_of(new_sid) / "artifacts").is_dir(), "产物目录须建在新会话工作区"
    await _drain(eng)


def _RealEngine():
    from helmopc_webui.engine import Engine
    return Engine()


async def _drain(eng, timeout_s: float = 15):
    """等投递的 turn 全部终态并收掉 worker（fake provider 秒级）。"""
    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.15)
        with db_mod.conn() as c:
            busy = c.execute("SELECT COUNT(*) AS n FROM turns WHERE status IN "
                             "('queued','running')").fetchone()["n"]
        if not busy:
            break
    for t in list(eng._workers.values()):
        t.cancel()
    for at in list(eng.active.values()):
        at.stop.stop()


# ================================================================ scheduler：纯函数 / 包装
def test_wrap_fires_note_only_for_multi_fire():
    """>>> s57：尾注「第 N/M 次触发」只在 max_fires>1 时带；单次任务不带。"""
    now = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)
    w = Scheduler(None)._wrap
    assert "次触发" not in w(_job_dict(max_fires=1), now)
    assert "第 1/10 次触发" in w(_job_dict(max_fires=10), now)
    assert "第 1/2 次触发" in w(_job_dict(max_fires=2), now), "上限 2 也带尾注（边界 1→2 变异体）"


def test_goal_ctx_new_session_ignores_backfilled_session(monkeypatch):
    """>>> s3：new_session 类即使回填了 session_id 也不读那个会话的 state.json
    （目标是任务定义的，不是某一轮实例的）。"""
    from helmopc_webui import scheduler as sch
    monkeypatch.setattr(sch, "read_goal_state", lambda _sid: {"goal": "实例会话的目标"})
    assert sch.goal_ctx_for(_job_dict(kind="new_session", session_id="s-inst")) == {}
    assert sch.goal_ctx_for(_job_dict(kind="message", session_id="s-inst"))["goal"] == "实例会话的目标"


async def test_read_goal_state_ignores_wrong_types_keeps_others(client):
    """>>> s6/s32：goal 非字符串 / falsified_routes 非 list → 只跳过该字段，其他字段
    照常读出（and→or 反转：要么整包丢、要么字符串被拆成单字符列表）。"""
    from helmopc_webui import workspace as ws_mod
    from helmopc_webui.scheduler import read_goal_state
    sid = await _sid(client, "契约容错")
    ws = ws_mod.ws_of(sid)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "state.json").write_text(json.dumps({
        "goal": 123, "success_criteria": "连续 7 天 ≥10", "falsified_routes": "abc"}),
        encoding="utf-8")
    assert read_goal_state(sid) == {"success_criteria": "连续 7 天 ≥10"}


def test_parse_when_seconds_and_days_units():
    """>>> s70/s71：`45s` 与 `1d` 两个乘数此前从未被用到（只用过 m/h）。"""
    from helmopc_webui.scheduler import parse_when
    now = datetime(2026, 9, 15, 8, 0, tzinfo=UTC)
    assert parse_when(in_="45s", base=now) == "2026-09-15T08:00:45+00:00"
    assert parse_when(in_="1d", base=now) == "2026-09-16T08:00:00+00:00"


async def test_scheduler_start_stop_and_loop(monkeypatch):
    """>>> s13/s36（start 幂等门反转=首启炸）、s14（stop 空停炸）、s15（循环体零执行）。"""
    from helmopc_webui import scheduler as sch
    monkeypatch.setattr(sch, "CHECK_INTERVAL", 0.01)
    s = sch.Scheduler(None)
    calls: list[int] = []

    async def _tick():
        calls.append(1)
        return 0
    monkeypatch.setattr(s, "tick", _tick)
    s.start()
    t1 = s._task
    assert t1 is not None
    s.start()
    assert s._task is t1, "重复 start 不重建任务"
    for _ in range(100):
        if calls:
            break
        await asyncio.sleep(0.02)
    assert calls, "扫描循环须至少跑一轮 tick"
    await s.stop()
    assert s._task is None
    await s.stop()                                           # 空停不炸


def test_get_scheduler_singleton(monkeypatch):
    """>>> s5：首调须新建（is None→is not None 反转=首调返回 None）；之后同一实例。"""
    from helmopc_webui import scheduler as sch
    monkeypatch.setattr(sch, "SCHEDULER", None)
    a = sch.get_scheduler(None)
    assert isinstance(a, sch.Scheduler) and sch.get_scheduler(None) is a


# ================================================================ scheduler：await 账 / 心跳哨兵
async def test_resume_await_jobs_skips_non_paused_and_system(client):
    """>>> s35：账上混进非 paused / 系统 job 时须跳过（or→and 反转=全部强制 active，
    系统心跳会被用户回话误恢复、返回数虚高）。"""
    from helmopc_webui.scheduler import resume_await_jobs
    sid = await _sid(client, "恢复账")
    with db_mod.conn() as c:
        jp = db_mod.create_job(c, session_id=sid, label="等裁决", prompt="x", due_at=iso(), status="paused")
        ja = db_mod.create_job(c, session_id=sid, label="本就 active", prompt="x", due_at=iso())
        js = db_mod.create_job(c, session_id=sid, label="系统", prompt="x", due_at=iso(),
                               status="paused", is_system=1)
        db_mod.kv_set(c, f"awaitjobs:{sid}", json.dumps([jp, ja, js]))
    try:
        assert resume_await_jobs(sid) == 1
        with db_mod.conn() as c:
            assert db_mod.get_job(c, jp)["status"] == "active"
            assert db_mod.get_job(c, ja)["status"] == "active"
            assert db_mod.get_job(c, js)["status"] == "paused", "系统 job 不在用户回话恢复范围"
    finally:
        with db_mod.conn() as c:
            c.execute("DELETE FROM scheduled_jobs WHERE session_id=?", (sid,))


def test_ensure_heartbeat_sentinel_zero_still_creates():
    """>>> s31：哨兵只在值=="1" 时阻止重建；"0"/其它值照建（and→or 反转=有行就
    永久不建）。"""
    from helmopc_webui.scheduler import ensure_heartbeat
    with db_mod.conn() as c:
        c.execute("DELETE FROM scheduled_jobs WHERE is_system=1")
        c.execute("DELETE FROM kv WHERE key='heartbeat_disabled'")
        db_mod.kv_set(c, "heartbeat_disabled", "0")
    try:
        ensure_heartbeat(None)
        with db_mod.conn() as c:
            n = c.execute("SELECT COUNT(*) AS n FROM scheduled_jobs WHERE is_system=1").fetchone()["n"]
        assert n == 1
    finally:
        with db_mod.conn() as c:
            c.execute("DELETE FROM kv WHERE key='heartbeat_disabled'")


# ================================================================ 第二轮（v3 复扫后仍活的真缺口）
class _FakeEng:
    """捕获 submit/publish/steer 的引擎替身（heartbeat/投递三面断言用）。"""

    def __init__(self):
        self.submitted: list = []
        self.published: list = []

    async def submit(self, sid, text, mode="foreground", attachments=None,
                     no_plan: bool = False):
        self.submitted.append((sid, text, no_plan))
        return 1

    def steer_if_running(self, sid, text):
        return None

    def publish(self, sid, type_, data, turn_id=None):
        self.published.append((sid, type_, data))


async def test_message_fire_publishes_notifies_and_delivers(client, monkeypatch):
    """>>> s19/s40/s60（v3 仍活）：`new_sid or sid` 的区分路径是 **message 类**
    （new_sid=None）——new_session 类两值相同，变异体在那里等价。投递后三面
    都要落在目标会话：job_fired 事件（steered=False/new_session=False）、运维
    通知带会话 id、notify+artifact 的去向通知附产物目录。

    v4 复打：s40/s60 仍活——本用例原两处断言是空的：①看的是 `sent[-1]`（去向
    通知），而 L627 变异只改**投递**通知的 target；②断言 `artifacts/` 存在，但
    create_session 建会话时就建好了该目录，L633 变异（去向投递拿到 sid=None
    早退）照样过。改为分别盯两次通知。"""
    sid = await _sid(client, "message 三面")
    jid = _mk_job(session_id=sid, due_at=iso(), destination="notify+artifact",
                  prompt="例行巡检")
    with db_mod.conn() as c:
        job = dict(db_mod.get_job(c, jid))
    eng = _FakeEng()
    sent = []
    monkeypatch.setattr("helmopc_webui.integrations.notify.fire",
                        lambda *a, **k: sent.append(a))
    assert await Scheduler(eng).fire(job) is True
    assert eng.submitted and eng.submitted[0][0] == sid
    ev = [e for e in eng.published if e[1] == "job_fired"]
    assert ev and ev[0][0] == sid, "job_fired 事件须落在目标会话（SSE 面）"
    assert ev[0][2]["steered"] is False and ev[0][2]["new_session"] is False
    assert len(sent) >= 2, f"投递通知 + 去向通知各一条（实际 {len(sent)} 条）"
    assert sid in sent[0][1], "投递通知须带目标会话 id（new_sid or sid 的 message 类区分路径）"
    assert sent[1][1].startswith(f"会话 {sid} 已投递"), "去向通知须落在目标会话"
    assert "产物目录" in sent[1][1], "notify+artifact 的去向通知须附产物目录"


async def test_new_session_auto_profile_matches_prompt_keywords(client):
    """>>> s17/s59（低优先，判断：做）：profile=None 走 auto_match——新会话的角色
    由 prompt 关键词决定（命中 coder 的「代码/bug/重构/脚本」），不是回退到
    任意默认；`profile or "auto"` 与 `prompt or title or ...` 两处 or→and
    反转都会让 auto_match 拿到 None。"""
    jid = _mk_job(kind="new_session", title="自动角色", profile=None,
                  prompt="修复代码里的 bug 并重构脚本", due_at=iso())
    with db_mod.conn() as c:
        job = dict(db_mod.get_job(c, jid))
    eng = _FakeEng()
    try:
        assert await Scheduler(eng).fire(job) is True
        with db_mod.conn() as c:
            new_sid = db_mod.get_job(c, jid)["session_id"]
            prof = c.execute("SELECT profile FROM sessions WHERE id=?", (new_sid,)).fetchone()["profile"]
        assert prof == "coder", f"auto_match 按关键词选角色（实际 {prof}）"
    finally:
        with db_mod.conn() as c:
            c.execute("DELETE FROM sessions WHERE title='自动角色'")


async def test_dormant_gate_tid_none_returns_zero(client):
    """>>> s4（映射修复后仍活）：tid=None 必须早退返 0 且不动连击（or→and 反转
    会拿 None 去查 messages 再回落读连击——返回非 0）。"""
    from helmopc_webui.scheduler import check_dormant_gate, dormant_streak
    sid = await _sid(client, "tid 空")
    with db_mod.conn() as c:
        db_mod.kv_set(c, f"dormant:{sid}", "2")
    try:
        assert check_dormant_gate(sid, None, "零交易") == 0
        assert dormant_streak(sid) == 2, "早退不得动连击"
    finally:
        with db_mod.conn() as c:
            db_mod.kv_del(c, f"dormant:{sid}")


def _hb_job(label, past="2000-01-01T00:00:00", **extra):
    kw = dict(kind="new_session", label=label, prompt="x", cron="7,37 * * * *",
              due_at=past, profile="assistant", is_system=1)
    kw.update(extra)
    with db_mod.conn() as c:
        return db_mod.create_job(c, **kw)


def _hb(jid):
    with db_mod.conn() as c:
        return dict(db_mod.get_job(c, jid))


async def test_heartbeat_busy_skip_advances_due_at(client):
    """>>> s49（映射修复后仍活）：忙跳过走 _hb_advance(count=False)——label 不动
    但 due_at 必须推进（is not None→is None 反转=不推进，忙时每 20s 重选）。"""
    with db_mod.conn() as c:
        c.execute("UPDATE turns SET status='done'")             # 清 busy（同 test_routines）
        c.execute("INSERT INTO turns(session_id,status,mode) VALUES('s-busy','running','background')")
    jid = _hb_job("🫀 心跳巡检")          # 在 with 块外建（嵌套连接会撞 sqlite 写锁）
    try:
        assert await Scheduler(_FakeEng()).fire_heartbeat(_hb(jid)) is False
        job = _hb(jid)
        assert job["label"] == "🫀 心跳巡检" and "×" not in job["label"], "忙跳过不计数"
        assert job["due_at"] > "2000-01-01T00:00:00", "忙跳过仍须推进 due_at"
    finally:
        with db_mod.conn() as c:
            c.execute("UPDATE turns SET status='done' WHERE session_id='s-busy'")


async def test_heartbeat_empty_count_label_fallback_advances_due_at(client):
    """>>> s27+s64（映射修复后仍活）：行形态「last_fired_at 已记、session_id 为空」
    （存量 new_session 回填前的行）→ 空转判定回退看 label 的 ×N（or→and 反转会
    拿 None 去查 turns→判有产出→误投递）；空转计数推进时 label ×N+1 **且**
    due_at 同步推进（is not None→is None 反转=只改 label 不改期）。"""
    with db_mod.conn() as c:
        c.execute("UPDATE turns SET status='done'")
    jid = _hb_job("🫀 心跳巡检 ×1", last_fired_at=iso(), session_id=None)
    assert await Scheduler(_FakeEng()).fire_heartbeat(_hb(jid)) is False, "上轮无产出→本轮不投"
    job = _hb(jid)
    assert job["label"].endswith("×2"), job["label"]
    assert job["due_at"] > "2000-01-01T00:00:00", "空转计数推进须同步推进 due_at"
