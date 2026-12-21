"""任务列表「最近动作倒序」（v0.9.15，用户 12-21）：运行中的 turn 按活动心跳触碰 sessions.updated_at。

契约：
- 列表 ORDER BY updated_at DESC 不变；语义改为「最近动作」——turn 运行中每个事件 + 每 ALIVE_TOUCH_S
  定时兜底都（节流地）纯触碰 updated_at（此前只在排队与收尾时写：跑 40 分钟的长任务在列表里停在
  40 分钟前的位置，期间收尾的短任务压在它上面）
- 纯触碰只写 updated_at，不改任何业务字段；turn 结束心跳即停
撤掉心跳 → 「长任务运行中仍排在后收尾的短任务之上」红。
"""
from __future__ import annotations

import asyncio

UA = {"id": 9151, "role": "user", "username": "alive-user"}


def _as(monkeypatch, user) -> None:
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _updated_at(client, sid: str) -> str:
    d = (await client.get(f"/api/sessions/{sid}")).json()
    return d.get("updated_at") or ""


async def _mk(client, title: str) -> str:
    r = await client.post("/api/sessions", json={"title": f"alive-{title}"})
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


async def _wait_done(client, sid: str, tid: int, timeout_s: float = 40) -> None:
    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.1)
        turns = (await client.get(f"/api/sessions/{sid}")).json()["turns"]
        t = next((x for x in turns if x["id"] == tid), None)
        if t and t["status"] in ("done", "error", "stopped", "interrupted"):
            return
    raise TimeoutError(tid)


async def test_running_long_task_stays_above_later_finished_short_task(client, monkeypatch, ws_root):
    from helmopc_webui import engine as eng
    monkeypatch.setattr(eng, "ALIVE_TOUCH_S", 0.2)
    monkeypatch.setenv("HELMOPC_FAKE_HANG_S", "6")          # 假 CLI：hang 6s（长任务；负载下也够跑完断言）
    _as(monkeypatch, UA)
    a = await _mk(client, "长任务")
    b = await _mk(client, "短任务")
    (ws_root / a / ".fake").mkdir(parents=True, exist_ok=True)
    (ws_root / a / ".fake" / "hang").write_text("", encoding="utf-8")
    ra = await client.post(f"/api/sessions/{a}/messages", json={"text": "跑", "mode": "background"})
    ta = ra.json()["turn"]["id"]
    await asyncio.sleep(0.5)                                  # A 已在跑（无事件：hang 场景只发一条「开始长任务」）
    rb = await client.post(f"/api/sessions/{b}/messages", json={"text": "跑", "mode": "background"})
    tb = rb.json()["turn"]["id"]
    await _wait_done(client, b, tb)                           # B 先收尾：updated_at = 收尾时刻
    # A 仍在跑：等心跳把 A 的 updated_at 追到不早于 B 的收尾（按条件轮询，最多 6s——固定 sleep 在负载下会错过窗口）
    ua = ub = ""
    for _ in range(40):
        ua, ub = await _updated_at(client, a), await _updated_at(client, b)
        if ua >= ub:
            break
        await asyncio.sleep(0.15)
    a_running = next(x for x in (await client.get(f"/api/sessions/{a}")).json()["turns"] if x["id"] == ta)
    assert a_running["status"] in ("queued", "running"), a_running
    assert ua >= ub, (ua, ub)                                # 秒级时间戳：至少不早于 B 的收尾
    order = [s["id"] for s in (await client.get("/api/sessions", params={"limit": 50})).json()["sessions"]]
    assert order.index(a) < order.index(b), order[:6]
    fields_before = (await client.get(f"/api/sessions/{a}")).json()
    await _wait_done(client, a, ta)
    fields_after = (await client.get(f"/api/sessions/{a}")).json()
    # 纯触碰：收尾前的字段不该被心跳改动（cost/usage/title/status 由收尾写）
    assert fields_before["title"] == fields_after["title"] and fields_before["status"] == fields_after["status"]


async def test_heartbeat_stops_after_turn(client, monkeypatch, ws_root):
    from helmopc_webui import engine as eng
    monkeypatch.setattr(eng, "ALIVE_TOUCH_S", 0.2)
    _as(monkeypatch, UA)
    a = await _mk(client, "心跳停止")
    r = await client.post(f"/api/sessions/{a}/messages", json={"text": "跑", "mode": "background"})
    await _wait_done(client, a, r.json()["turn"]["id"])
    u1 = await _updated_at(client, a)
    await asyncio.sleep(0.7)
    assert await _updated_at(client, a) == u1                 # 收尾后不再被触碰


async def test_no_bump_wake_switch(client, monkeypatch, ws_root):
    """定时唤醒不置顶（用户 12-21 裁决「合理」）：会话开了开关后，平台唤醒投递（文本以【定时唤醒 开头）
    的 turn 排队/运行心跳/收尾都不触碰 updated_at；用户手动消息照常置顶；开关本身不 touch；关着时唤醒照常置顶。"""
    from helmopc_webui import engine as eng
    monkeypatch.setattr(eng, "ALIVE_TOUCH_S", 0.2)
    monkeypatch.setenv("HELMOPC_FAKE_HANG_S", "1.2")
    _as(monkeypatch, UA)
    a = await _mk(client, "不置顶")
    (ws_root / a / ".fake").mkdir(parents=True, exist_ok=True)
    (ws_root / a / ".fake" / "hang").write_text("", encoding="utf-8")
    wake = "【定时唤醒 3/10】请继续巡检并汇报。"
    # 开关关着：唤醒投递照常置顶（排队触碰）
    r = await client.post(f"/api/sessions/{a}/messages", json={"text": wake, "mode": "background"})
    await _wait_done(client, a, r.json()["turn"]["id"])
    u_after_wake = await _updated_at(client, a)
    assert u_after_wake >= (await client.get(f"/api/sessions/{a}")).json()["created_at"]
    # 开开关：纯标记不 touch
    r = await client.patch(f"/api/sessions/{a}", json={"no_bump_wake": True})
    assert r.status_code == 200 and r.json()["session"]["no_bump_wake"] == 1, r.text
    assert await _updated_at(client, a) == u_after_wake
    await asyncio.sleep(1.1)                                   # 跨过秒级时间戳，确保「不变」可判
    r = await client.post(f"/api/sessions/{a}/messages", json={"text": wake, "mode": "background"})
    tid = r.json()["turn"]["id"]
    await asyncio.sleep(0.7)                                   # 运行中：心跳也不触碰
    assert await _updated_at(client, a) == u_after_wake
    await _wait_done(client, a, tid)
    assert await _updated_at(client, a) == u_after_wake        # 收尾也不触碰
    # 用户手动消息照常置顶
    r = await client.post(f"/api/sessions/{a}/messages", json={"text": "我来了，继续", "mode": "background"})
    await _wait_done(client, a, r.json()["turn"]["id"])
    assert await _updated_at(client, a) > u_after_wake
    # 列表行带开关字段
    row = next(x for x in (await client.get("/api/sessions", params={"limit": 50})).json()["sessions"] if x["id"] == a)
    assert row["no_bump_wake"] == 1
