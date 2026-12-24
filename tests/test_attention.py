"""侧栏关注点（v0.9.23）：/api/sessions 每行附 attention{approvals, approvals_expires_in_s, confirmations, plan}。

用户 12-23：「会话多了经常忽略其它会话状态——待审批的没及时看审批码就失效了；待裁决、规划卡待确认也一样」。
口径：
- approvals = 独立审批库里**未过期**的 pending 数（过期口径复用 approve._expired：TTL 到点即不再计数），
  approvals_expires_in_s = 最近一张卡的剩余秒数（前端「N 分钟后失效」）
- confirmations = 首页「待确认」记账里 pending 条目数（【等待用户裁决】入账）
- plan = 规划卡待确认（kv plan:<sid> 在场，decide 即删）→ 0/1
- 批量取数：主库两条（GROUP BY + 前缀），审批库一次；计数只附着在已按属主过滤的行上。
撤掉任一 → 对应断言红。
"""
from __future__ import annotations

import json
import time

from helmopc_webui import confirmations as cf
from helmopc_webui import db as db_mod
from helmopc_webui.security import approve


async def _at(client, sid: str) -> dict:
    rows = (await client.get("/api/sessions")).json()["sessions"]
    return next(r for r in rows if r["id"] == sid)["attention"]


async def test_attention_counts_lifecycle(client, ws_root):
    r = await client.post("/api/sessions", json={"title": "关注点任务"})
    sid = r.json()["session"]["id"]
    r = await client.post("/api/sessions", json={"title": "无关任务"})
    other = r.json()["session"]["id"]
    assert await _at(client, sid) == {"approvals": 0, "approvals_expires_in_s": None,
                                      "confirmations": 0, "plan": 0}

    # ① 待审批：创建即 1，带剩余秒；批准即 0
    a = approve.create(sid, "bash_allow", {"prefix": ["ls"]}, "测试关注点", ttl_s=600)
    at = await _at(client, sid)
    assert at["approvals"] == 1 and 500 <= at["approvals_expires_in_s"] <= 600, at
    assert (await _at(client, other))["approvals"] == 0, "计数只落在自己的行上"
    d = approve.decide(a["id"], approve=True)
    assert d["ok"], d
    assert (await _at(client, sid))["approvals"] == 0

    # 过期卡不计数（TTL 1s 且创建时间拨回过去）
    a2 = approve.create(sid, "bash_allow", {"prefix": ["rm -rf /tmp/x"]}, "会过期", ttl_s=1)
    with approve._conn() as c:
        c.execute("UPDATE approvals SET created_at='2000-01-01T00:00:00+00:00' WHERE id=?", (a2["id"],), )
    assert (await _at(client, sid))["approvals"] == 0, "过期 pending 不得再计入"
    with approve._conn() as c:
        c.execute("DELETE FROM approvals WHERE id=?", (a2["id"],))

    # ② 待裁决：【等待用户裁决】块入账 → confirmations=1；回复后 → 0
    n = cf.record_from_reply(sid, 1, "做完了。\n\n【等待用户裁决】\n1. **是否发版**：现在发还是等 CI？")
    assert n == 1
    assert (await _at(client, sid))["confirmations"] == 1
    with db_mod.conn() as c:
        item = next(x for x in cf.list_items(c, None, "pending", sid, 10) if x["session_id"] == sid)
        c.execute("UPDATE confirmations SET status='replied' WHERE id=?", (item["id"],))
    assert (await _at(client, sid))["confirmations"] == 0

    # ③ 规划卡待确认：kv plan:<sid> 在场 → 1；删 → 0
    with db_mod.conn() as c:
        db_mod.kv_set(c, f"plan:{sid}", json.dumps({"steps": ["a"], "questions": []}))
    assert (await _at(client, sid))["plan"] == 1
    with db_mod.conn() as c:
        db_mod.kv_del(c, f"plan:{sid}")
    assert (await _at(client, sid))["plan"] == 0

    # 多张审批卡累计 + 最近到期取最小
    a3 = approve.create(sid, "bash_allow", {"prefix": ["cat /a"]}, "一", ttl_s=600)
    a4 = approve.create(sid, "bash_allow", {"prefix": ["cat /b"]}, "二", ttl_s=300)
    with approve._conn() as c:
        c.execute("UPDATE approvals SET created_at=? WHERE id=?",
                  (time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 200)), a4["id"]))
    at = await _at(client, sid)
    assert at["approvals"] == 2 and 90 <= at["approvals_expires_in_s"] <= 110, at
    for x in (a3, a4):
        approve.decide(x["id"], approve=False)


def test_pending_counts_by_sid_matches_expired():
    """聚合函数本身：过期行排除、按 sid 累计、最近到期取最小。"""
    with approve._conn() as c:
        c.execute("DELETE FROM approvals WHERE sid LIKE 'attn-%'")
    approve.create("attn-a", "bash_allow", {"prefix": ["ls"]}, "x", ttl_s=600)
    approve.create("attn-a", "bash_allow", {"prefix": ["ls -l"]}, "y", ttl_s=600)
    approve.create("attn-b", "bash_allow", {"prefix": ["pwd"]}, "z", ttl_s=1)
    with approve._conn() as c:
        c.execute("UPDATE approvals SET created_at='2000-01-01T00:00:00+00:00' WHERE sid='attn-b'")
    out = approve.pending_counts_by_sid()
    assert out["attn-a"]["n"] == 2 and "attn-b" not in out
    with approve._conn() as c:
        c.execute("DELETE FROM approvals WHERE sid LIKE 'attn-%'")


# ---------------------------------------------------------------- B3 事件 hook 推送（默认关）
async def test_attention_hooks_fire_events_and_default_off(client, ws_root, monkeypatch):
    """三处 hook 各发一条带事件名的运维通知（审批按 id 一条 / 待裁决按 turn 汇总一条 / 规划落地一条）；
    用户裁决默认全关：event_enabled 为 False、配了 provider 也不出网；设置页打开后才真发。"""
    import asyncio

    from helmopc_webui import settings_admin
    from helmopc_webui.config import CONFIG
    from helmopc_webui.engine import ENGINE
    from helmopc_webui.integrations import notify

    sent: list[tuple[str, str, str]] = []

    async def _rec(title: str, body: str = "", event: str = "") -> bool:
        sent.append((event, title, body))
        return True

    real_send = notify.send
    monkeypatch.setattr(notify, "send", _rec)
    monkeypatch.setattr(CONFIG.notify, "provider", "")
    monkeypatch.setattr(CONFIG.notify, "events", {})
    for ev in ("on_approval", "on_confirm", "on_plan"):
        assert notify.event_enabled(ev) is False, ev

    # ① 审批创建 → on_approval（标题带 #id 与失效分钟）
    a = approve.create("hook-a", "bash_allow", {"prefix": ["ls"]}, "hook", ttl_s=600)
    await asyncio.sleep(0.05)
    assert [e for e, _, _ in sent] == ["on_approval"] and f"#{a['id']}" in sent[0][1] and "10 分钟" in sent[0][2]
    approve.decide(a["id"], approve=False)
    sent.clear()

    # ② 规划卡落地 → on_plan（kv planq 匹配 tid 才收割）
    sid = (await client.post("/api/sessions", json={"title": "hook 规划"})).json()["session"]["id"]
    with db_mod.conn() as c:
        db_mod.kv_set(c, f"planq:{sid}", json.dumps({"tid": 7, "task": "做件事"}))
    ENGINE._maybe_harvest_plan(sid, 7, "```plan\n{\"goal\": \"目标\", \"steps\": [\"a\", \"b\"], \"questions\": []}\n```")
    await asyncio.sleep(0.05)
    assert [e for e, _, _ in sent] == ["on_plan"]
    assert "规划卡待确认" in sent[0][1] and "目标" in sent[0][1] and "2 步" in sent[0][2]
    with db_mod.conn() as c:
        db_mod.kv_del(c, f"plan:{sid}")
    sent.clear()

    # ③ 待裁决入账 → on_confirm（假引擎回【等待用户裁决】块；每 turn 一条汇总）
    from helmopc_webui.workspace import ws_of
    from tests.conftest import wait_turn
    sid2 = (await client.post("/api/sessions", json={"title": "hook 裁决"})).json()["session"]["id"]
    ctrl = ws_of(sid2) / ".fake"
    ctrl.mkdir(exist_ok=True)
    (ctrl / "reply").write_text("做完了。\n\n【等待用户裁决】\n1. **是否发版**：现在发？\n2. 预算？", encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid2}/messages", json={"text": "跑"})
    await wait_turn(client, sid2, r.json()["turn"]["id"], timeout_s=30)
    await asyncio.sleep(0.1)
    confirms = [t for e, t, _ in sent if e == "on_confirm"]
    assert len(confirms) == 1 and "待裁决 2 项" in confirms[0] and "hook 裁决" in confirms[0], sent
    # 关注点事件只发了一条（其余是既有 on_turn_done 等 hook，经真实 send 的事件门各自静默）
    assert [e for e, _, _ in sent if e in ("on_approval", "on_confirm", "on_plan")] == ["on_confirm"], sent

    # ④ 默认关的真实门：配了 provider 也不出网（send 在 event 门处静默返回 False）
    monkeypatch.setattr(notify, "send", real_send)          # ④ 走真实 send 验事件门
    monkeypatch.setattr(CONFIG.notify, "provider", "bark")
    called: list[str] = []

    async def _bark(title, body=""):
        called.append(title)

    monkeypatch.setattr(notify, "_bark", _bark)
    assert await notify.send("x", event="on_approval") is False and not called
    monkeypatch.setattr(CONFIG.notify, "events", {"on_approval": True})
    assert await notify.send("x", event="on_approval") is True and called == ["x"]
    # ⑤ 设置面：事件白名单含三项；PUT 落 events 并往返
    d = settings_admin.put_notify({"events": {"on_approval": True, "on_plan": True, "bogus": True}})
    assert d["notify"]["events"]["on_approval"] is True and d["notify"]["events"]["on_plan"] is True
    assert "bogus" not in d["notify"]["events"]
    monkeypatch.setattr(CONFIG.notify, "events", {})
    monkeypatch.setattr(CONFIG.notify, "provider", "")
