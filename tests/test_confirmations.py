"""首页「待确认」记账对赌（v0.9.13，rev29；规格 work/confirm-ledger-spec.md）。

契约：
- 解析：回复末尾最后一个行首【等待用户裁决】行起到下一个标题/分隔线；编号行起条目，其余非空行
  并入当前条目；标记行同行文字/首个编号行前的说明=前言；无编号条目但有前言 → 整段一条；≤12 条
- 入账：engine._finish done 轮调 record_from_reply（同题 qhash 命中 pending → 只更新 last_seen/
  seen_count/turn_id，草稿不动；否则新建）
- 会话内回复：POST /sessions/{sid}/messages 成功后该会话全部 pending → replied（via=session，reply=消息）
- 首页逐项回复：POST /api/confirmations/{id}/reply（text 缺省取 draft；空 400；非 pending 409）
  → 先发回会话（【裁决答复】消息，resume_await_jobs）成功才记账（via=home，reply_turn_id=新 turn）；
  发送失败（EndpointNotConfigured）→ 400 且条目仍 pending、草稿保留
- 统一发送：POST /api/confirmations/send-drafts → 本人「pending 且有草稿」按会话分组各发一条合并消息；
  无草稿 400；单会话失败只影响该组
- 属主：普通用户只见自己会话的条目（他人一律 404 不暴露存在性）；admin / token 全见；pending 排除已归档会话
- 首页：白名单接受 confirmations；老布局 v1 → GET 一次性迁移（头部插入 + 升 v2），v2 保存后再读不回加
"""
from __future__ import annotations

import httpx
import pytest

UA = {"id": 913, "role": "user", "username": "confirm-user-a"}
UB = {"id": 914, "role": "user", "username": "confirm-user-b"}
ADMIN = {"id": 915, "role": "admin", "username": "confirm-admin"}
P = "/api/confirmations"

BLOCK = """## 本轮收束

做完了。
【等待用户裁决】
1. **方案选择**：走 A 还是 B？
   - A：稳
   - B：快
2. 是否现在发版？
3. 预算上限多少？

## 下一节标题应截断
1. 不该入账
"""


def _as(monkeypatch, user) -> None:
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _mk_session(client, title="confirm-ledger"):
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


async def _items(client, **params):
    r = await client.get(P, params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def _wait_turn(client, sid: str, tid: int, timeout_s: float = 40) -> dict:
    import asyncio
    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.15)
        turns = (await client.get(f"/api/sessions/{sid}")).json()["turns"]
        t = next((x for x in turns if x["id"] == tid), None)
        if t and t["status"] in ("done", "error", "stopped", "interrupted"):
            return t
    raise TimeoutError(f"turn {tid} 未在 {timeout_s}s 内到终态")


async def _clear_all() -> None:
    from helmopc_webui import db as db_mod
    with db_mod.conn() as c:
        c.execute("DELETE FROM confirmations")


# ---------------------------------------------------------------- 解析
def test_parse_numbered_multiline_preamble_and_truncation():
    from helmopc_webui.confirmations import parse_await_block
    note, items = parse_await_block(BLOCK)
    assert note == ""
    assert len(items) == 3
    assert items[0].startswith("**方案选择**") and "- A：稳" in items[0] and "- B：快" in items[0]
    assert items[1] == "是否现在发版？"
    assert items[2] == "预算上限多少？"
    assert not any("不该入账" in q for q in items)          # 标题行截断


def test_parse_preamble_on_marker_line_and_before_first_item():
    from helmopc_webui.confirmations import parse_await_block
    note, items = parse_await_block("正文\n【等待用户裁决】请拍板：\n先看背景一句\n1. 第一问\n2. 第二问")
    assert note.startswith("请拍板") and "先看背景一句" in note
    assert items == ["第一问", "第二问"]


def test_parse_no_number_falls_back_to_whole_text_and_no_marker_empty():
    from helmopc_webui.confirmations import parse_await_block
    note, items = parse_await_block("结果如下\n【等待用户裁决】\n要不要继续做下去？请回一句。")
    assert items == ["要不要继续做下去？请回一句。"]
    assert parse_await_block("没有标记的普通回复\n1. 不是条目") == ("", [])


def test_parse_uses_last_marker_and_caps_12():
    from helmopc_webui.confirmations import parse_await_block
    txt = "【等待用户裁决】\n1. 引用讨论\n正文继续\n【等待用户裁决】\n" + "\n".join(f"{i}. 第{i}问" for i in range(1, 16))
    _note, items = parse_await_block(txt)
    assert len(items) == 12 and items[0] == "第1问" and "引用讨论" not in " ".join(items)


def test_qhash_ignores_markdown_and_whitespace():
    from helmopc_webui.confirmations import plain, qhash
    assert qhash("**方案 A**：走不走？") == qhash("方案A：走不走？")
    assert qhash("第一问") != qhash("第二问")
    assert plain("**加粗** 与 `代码`\n换行") == "加粗 与 代码\n换行"


# ---------------------------------------------------------------- 入账 + 去重
async def test_record_from_reply_creates_and_dedups(client):
    from helmopc_webui import confirmations as cf
    from helmopc_webui import db as db_mod
    await _clear_all()
    sid = await _mk_session(client)
    assert cf.record_from_reply(sid, 1, "无标记") == 0
    assert cf.record_from_reply(sid, 1, BLOCK) == 3
    with db_mod.conn() as c:
        cf.set_draft(c.execute("SELECT id FROM confirmations WHERE session_id=? ORDER BY id LIMIT 1", (sid,)).fetchone()[0], "草稿保留")
    # 同题重提（强调符/空白不同也算同题）：不新建、seen_count+1、turn_id 更新、草稿不动
    again = BLOCK.replace("**方案选择**", "方案 选择").replace("2. 是否现在发版？", "2. 是否现在发版？ ")
    assert cf.record_from_reply(sid, 2, again) == 0
    with db_mod.conn() as c:
        rows = c.execute("SELECT question, seen_count, turn_id, draft, status FROM confirmations WHERE session_id=? ORDER BY id", (sid,)).fetchall()
    assert len(rows) == 3
    assert [r["seen_count"] for r in rows] == [2, 2, 2] and all(r["turn_id"] == 2 for r in rows)
    assert rows[0]["draft"] == "草稿保留" and all(r["status"] == "pending" for r in rows)
    # 刚答复的同题在宽限期内被复述（首页回复触发新一轮，agent 原样复述整块）→ 不复活
    with db_mod.conn() as c:
        c.execute("UPDATE confirmations SET status='replied', replied_at=? WHERE session_id=?", (__import__("datetime").datetime.now(__import__("datetime").UTC).isoformat(), sid))
    assert cf.record_from_reply(sid, 3, BLOCK) == 0
    # 宽限期外的重提 → 新建 pending（旧账保留）
    with db_mod.conn() as c:
        c.execute("UPDATE confirmations SET replied_at='2026-12-19T00:00:00+00:00' WHERE session_id=?", (sid,))
    assert cf.record_from_reply(sid, 4, BLOCK) == 3


# ---------------------------------------------------------------- 列表 / 属主
async def test_list_owner_isolation_admin_token_and_archived(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    _as(monkeypatch, UA)
    sid_a = await _mk_session(client, "A 的会话")
    assert cf.record_from_reply(sid_a, 1, BLOCK) == 3
    d = await _items(client)
    assert d["pending_count"] == 3 and len(d["items"]) == 3
    assert d["items"][0]["session_title"] == "A 的会话" and "owner_id" not in d["items"][0]
    _as(monkeypatch, UB)
    d = await _items(client)
    assert d == {"items": [], "pending_count": 0}            # B 看不见 A 的
    r = await client.get(P, params={"sid": sid_a})
    assert r.status_code == 404                              # 按会话过滤也过属主门
    _as(monkeypatch, ADMIN)
    assert len((await _items(client))["items"]) == 3
    _as(monkeypatch, None)                                   # token 通道全见
    assert len((await _items(client))["items"]) == 3
    # 归档会话的 pending 不出现在待回复列表，但 all 里仍在
    _as(monkeypatch, UA)
    r = await client.patch(f"/api/sessions/{sid_a}", json={"status": "archived"})
    assert r.status_code == 200, r.text
    assert (await _items(client))["pending_count"] == 0
    assert len((await _items(client, status="all"))["items"]) == 3


async def test_list_anonymous_401(server_url, monkeypatch):
    _as(monkeypatch, None)
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "token_grace_active", lambda: False)
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        r = await c.get(P)
    assert r.status_code == 401


# ---------------------------------------------------------------- 草稿
async def test_draft_patch_rules(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    iid = (await _items(client))["items"][0]["id"]
    r = await client.patch(f"{P}/{iid}", json={"draft": "同意 B"})
    assert r.status_code == 200 and r.json()["draft"] == "同意 B"
    assert (await client.patch(f"{P}/{iid}", json={"draft": 123})).status_code == 400
    assert (await client.patch(f"{P}/{iid}", json={})).status_code == 400
    _as(monkeypatch, UB)
    assert (await client.patch(f"{P}/{iid}", json={"draft": "x"})).status_code == 404
    _as(monkeypatch, UA)
    cf.dismiss(iid)
    assert (await client.patch(f"{P}/{iid}", json={"draft": "x"})).status_code == 409


# ---------------------------------------------------------------- 逐项回复
async def test_reply_sends_message_and_marks_home(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    from helmopc_webui import db as db_mod
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    items = (await _items(client))["items"]
    q2 = next(x for x in items if "发版" in x["question"])
    # 空回复且无草稿 → 400
    assert (await client.post(f"{P}/{q2['id']}/reply", json={})).status_code == 400
    r = await client.post(f"{P}/{q2['id']}/reply", json={"text": "现在就发"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["item"]["status"] == "replied" and body["item"]["via"] == "home"
    assert body["item"]["reply"] == "现在就发" and body["item"]["reply_turn_id"] == body["turn_id"]
    with db_mod.conn() as c:
        msg = c.execute("SELECT content FROM messages WHERE turn_id=? AND role='user'", (body["turn_id"],)).fetchone()
    assert msg and msg["content"].startswith("【裁决答复】（来自首页") and "问：是否现在发版？" in msg["content"] and "答：现在就发" in msg["content"]
    # 已回复 → 再回 409；pending 只剩 2
    assert (await client.post(f"{P}/{q2['id']}/reply", json={"text": "再来"})).status_code == 409
    assert (await _items(client))["pending_count"] == 2
    _as(monkeypatch, UB)
    other = next(x for x in items if x["id"] != q2["id"])
    assert (await client.post(f"{P}/{other['id']}/reply", json={"text": "x"})).status_code == 404


async def test_reply_uses_draft_and_send_failure_keeps_pending(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    from helmopc_webui.engine import ENGINE, EndpointNotConfigured
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    iid = (await _items(client))["items"][0]["id"]
    await client.patch(f"{P}/{iid}", json={"draft": "  按方案 A  "})

    async def _boom(*a, **k):
        raise EndpointNotConfigured("未配置端点")
    monkeypatch.setattr(ENGINE, "submit", _boom)
    r = await client.post(f"{P}/{iid}/reply", json={})
    assert r.status_code == 400
    it = next(x for x in (await _items(client))["items"] if x["id"] == iid)
    assert it["status"] == "pending" and it["draft"] == "  按方案 A  "      # 发送失败不记账、草稿保留


async def test_reply_draft_default_text_when_engine_ok(client, monkeypatch):
    """草稿缺省文本：body 不带 text → 用 draft 发送并记账（reply=trim 后的草稿）。"""
    await _clear_all()
    from helmopc_webui import confirmations as cf
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    iid = (await _items(client))["items"][0]["id"]
    await client.patch(f"{P}/{iid}", json={"draft": "  按方案 A  "})
    r = await client.post(f"{P}/{iid}/reply", json={})
    assert r.status_code == 200, r.text
    assert r.json()["item"]["reply"] == "按方案 A" and r.json()["item"]["via"] == "home"


# ---------------------------------------------------------------- 统一发送
async def test_send_drafts_groups_per_session(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    from helmopc_webui import db as db_mod
    _as(monkeypatch, UA)
    s1 = await _mk_session(client, "会话一")
    s2 = await _mk_session(client, "会话二")
    cf.record_from_reply(s1, 1, BLOCK)                       # 3 条
    cf.record_from_reply(s2, 1, "【等待用户裁决】\n1. 只有一问？")
    assert (await client.post(f"{P}/send-drafts", json={})).status_code == 400    # 无草稿
    items = (await _items(client))["items"]
    a1 = next(x for x in items if x["session_id"] == s1 and "方案" in x["question"])
    a2 = next(x for x in items if x["session_id"] == s1 and "预算" in x["question"])
    b1 = next(x for x in items if x["session_id"] == s2)
    for x, t in ((a1, "走 A"), (a2, "500"), (b1, "是")):
        assert (await client.patch(f"{P}/{x['id']}", json={"draft": t})).status_code == 200
    r = await client.post(f"{P}/send-drafts", json={})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["sent"] == 3 and d["failed"] == 0 and d["sessions"] == 2
    tids = {x["turn_id"] for x in d["results"]}
    assert len(tids) == 2                                       # 同会话合并一条
    with db_mod.conn() as c:
        msgs = [c.execute("SELECT content FROM messages WHERE turn_id=? AND role='user'", (t,)).fetchone()[0] for t in tids]
    combined = next(m for m in msgs if "共 2 项" in m)
    assert "1. 问：方案选择：走 A 还是 B？ - A：稳 - B：快" in combined      # plain() 去强调符、换行转空格
    assert "答：走 A" in combined and "答：500" in combined
    single = next(m for m in msgs if m != combined)
    assert "共 1 项" not in single and "答：是" in single
    # 三条全部 replied(via=home)；没写草稿的那条（是否发版）仍 pending
    st = {x["id"]: (x["status"], x["via"]) for x in (await _items(client, status="all"))["items"]}
    assert st[a1["id"]] == ("replied", "home") and st[a2["id"]] == ("replied", "home") and st[b1["id"]] == ("replied", "home")
    assert (await _items(client))["pending_count"] == 1


async def test_send_drafts_partial_failure_keeps_that_group_pending(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    from helmopc_webui.engine import ENGINE, EndpointNotConfigured
    _as(monkeypatch, UA)
    s1 = await _mk_session(client, "会话一")
    s2 = await _mk_session(client, "会话二")
    cf.record_from_reply(s1, 1, "【等待用户裁决】\n1. 一问？")
    cf.record_from_reply(s2, 1, "【等待用户裁决】\n1. 二问？")
    items = (await _items(client))["items"]
    for x in items:
        await client.patch(f"{P}/{x['id']}", json={"draft": "好"})
    real = ENGINE.submit

    async def _flaky(sid, text, mode="foreground", attachments=None, **kw):
        if sid == s1:
            raise EndpointNotConfigured("未配置端点")
        return await real(sid, text, mode, attachments=attachments, **kw)
    monkeypatch.setattr(ENGINE, "submit", _flaky)
    r = await client.post(f"{P}/send-drafts", json={})
    assert r.status_code == 200
    d = r.json()
    assert d["sent"] == 1 and d["failed"] == 1
    st = {x["session_id"]: x["status"] for x in (await _items(client, status="all"))["items"]}
    assert st[s1] == "pending" and st[s2] == "replied"
    assert next(x for x in (await _items(client))["items"])["draft"] == "好"


# ---------------------------------------------------------------- 会话内回复记账
async def test_session_reply_marks_pending_via_session(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    r = await client.post(f"/api/sessions/{sid}/messages", json={"text": "都按默认来", "mode": "background"})
    assert r.status_code == 200, r.text
    assert r.json()["confirmations_replied"] == 3
    await _wait_turn(client, sid, r.json()["turn"]["id"])
    rows = (await _items(client, status="replied"))["items"]
    assert len(rows) == 3 and all(x["via"] == "session" and x["reply"] == "都按默认来" for x in rows)
    assert all(x["reply_turn_id"] == r.json()["turn"]["id"] for x in rows)
    # 再发一条没有待确认的消息 → 计数 0
    r2 = await client.post(f"/api/sessions/{sid}/messages", json={"text": "继续"})
    assert r2.json()["confirmations_replied"] == 0


async def test_engine_finish_records_items_end_to_end(client, monkeypatch, ws_root):
    """真收尾链路：假引擎回一段带标记的回复 → engine._finish 入账。"""
    await _clear_all()
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    (ws_root / sid / ".fake").mkdir(parents=True, exist_ok=True)
    (ws_root / sid / ".fake" / "reply").write_text("做完了。\n\n【等待用户裁决】\n1. 是否继续？\n2. 预算多少？", encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid}/messages", json={"text": "跑一下"})
    await _wait_turn(client, sid, r.json()["turn"]["id"], timeout_s=40)
    d = await _items(client)
    assert [x["question"] for x in d["items"]] == ["是否继续？", "预算多少？"]
    assert all(x["session_id"] == sid and x["turn_id"] == r.json()["turn"]["id"] for x in d["items"])


# ---------------------------------------------------------------- dismiss
async def test_dismiss(client, monkeypatch):
    await _clear_all()
    from helmopc_webui import confirmations as cf
    _as(monkeypatch, UA)
    sid = await _mk_session(client)
    cf.record_from_reply(sid, 1, BLOCK)
    iid = (await _items(client))["items"][0]["id"]
    r = await client.post(f"{P}/{iid}/dismiss", json={"note": "已过时"})
    assert r.status_code == 200 and r.json()["status"] == "dismissed" and r.json()["reply"] == "已过时"
    assert (await client.post(f"{P}/{iid}/dismiss", json={})).status_code == 409
    assert (await _items(client))["pending_count"] == 2
    assert len((await _items(client, status="dismissed"))["items"]) == 1


# ---------------------------------------------------------------- 分类过滤（用户 12-20：「只看代码分类下的会话」）
async def test_list_category_filter_and_scoped_send_drafts(client, monkeypatch):
    from helmopc_webui import confirmations as cf
    await _clear_all()
    _as(monkeypatch, UA)
    s1 = await _mk_session(client, "代码分类会话")
    s2 = await _mk_session(client, "无分类会话")
    # 分类名全局唯一且列表按属主过滤：固定名在 CI 全量序里会被更早的用例先建（409）且对测试用户不可见
    # （0914b 全矩阵红的根因）→ 每例唯一名
    import uuid
    r = await client.post("/api/categories", json={"name": f"代码-{uuid.uuid4().hex[:6]}"})
    assert r.status_code == 200, r.text
    cid = r.json()["category"]["id"]
    assert (await client.patch(f"/api/sessions/{s1}", json={"category_id": cid})).status_code == 200
    cf.record_from_reply(s1, 1, BLOCK)                       # 3 条
    cf.record_from_reply(s2, 1, "【等待用户裁决】\n1. 只有一问？")
    d = await _items(client)
    assert d["pending_count"] == 4 and len(d["items"]) == 4
    d = await _items(client, category=cid)
    assert d["pending_count"] == 3 and {x["session_id"] for x in d["items"]} == {s1}
    assert all(x["category_id"] == cid for x in d["items"])
    # 统一发送只发 ids 指定（过滤视图内）的草稿：两条草稿，ids 只给无分类那条
    ids = {x["question"]: x["id"] for x in (await _items(client))["items"]}
    await client.patch(f"{P}/{ids['只有一问？']}", json={"draft": "好"})
    await client.patch(f"{P}/{ids['预算上限多少？']}", json={"draft": "500"})
    r = await client.post(f"{P}/send-drafts", json={"ids": [ids['只有一问？']]})
    assert r.status_code == 200 and r.json()["sent"] == 1, r.text
    st = {x["question"]: x["status"] for x in (await _items(client, status="all"))["items"]}
    assert st["只有一问？"] == "replied" and st["预算上限多少？"] == "pending"
    # 他人分类下的条目不可见（B 看不见 A）
    _as(monkeypatch, UB)
    assert (await _items(client, category=cid))["pending_count"] == 0
    _as(monkeypatch, UA)
    await client.patch(f"/api/sessions/{s1}", json={"category_id": None})


# ---------------------------------------------------------------- 回填（v0.9.14）
async def test_backfill_records_only_pre_upgrade_waiting_sessions(client, monkeypatch, ws_root):
    """升级前就停在【等待用户裁决】的会话进账（v0.9.13 上线即实证「不全」）：
    只回填「最后一条 user/assistant 消息是带标记的 assistant 回复」的非归档会话；已回话/已归档/无标记不回填；幂等。"""
    from helmopc_webui import confirmations as cf
    from helmopc_webui import db as db_mod
    await _clear_all()
    _as(monkeypatch, UA)
    with db_mod.conn() as c:
        db_mod.kv_del(c, "confirmations_backfill")
    a = await _mk_session(client, "回填-在等")
    b = await _mk_session(client, "回填-已答")
    d = await _mk_session(client, "回填-在等2")
    for sid in (a, b, d):
        (ws_root / sid / ".fake").mkdir(parents=True, exist_ok=True)
        (ws_root / sid / ".fake" / "reply").write_text("做完了。\n\n【等待用户裁决】\n1. 是否继续？\n2. 预算多少？", encoding="utf-8")
        r = await client.post(f"/api/sessions/{sid}/messages", json={"text": "跑"})
        await _wait_turn(client, sid, r.json()["turn"]["id"], timeout_s=40)
    await _clear_all()                                        # 模拟「升级前」：账本为空
    # b：用户已回话，且之后的回复不再带标记 → 不在等
    (ws_root / b / ".fake" / "reply").write_text("好的，按默认来。", encoding="utf-8")
    r = await client.post(f"/api/sessions/{b}/messages", json={"text": "按默认"})
    await _wait_turn(client, b, r.json()["turn"]["id"], timeout_s=40)
    res = cf.backfill()
    assert res["awaiting"] >= 2 and res["created"] >= 4, res     # a、d 各 2 条（共享库里其它用例残留只多不少）
    pend = {x["session_id"] for x in (await _items(client))["items"]}
    assert a in pend and d in pend and b not in pend
    assert cf.backfill()["created"] == 0                         # 幂等：同题不重复
    assert cf.backfill_once() is not None                        # 首次：置标记并跑
    assert cf.backfill_once() is None                            # 二次：标记在 → 不跑
    with db_mod.conn() as c:
        db_mod.kv_del(c, "confirmations_backfill")


async def test_backfill_endpoint_is_admin_plane(client, monkeypatch):
    await _clear_all()
    _as(monkeypatch, UB)
    r = await client.post("/api/admin/confirmations/backfill")
    assert r.status_code == 403, r.text                          # /api/admin 前缀：普通 cookie 用户 403
    _as(monkeypatch, ADMIN)
    r = await client.post("/api/admin/confirmations/backfill")
    assert r.status_code == 200 and set(r.json()) == {"sessions", "awaiting", "created"}, r.text
    _as(monkeypatch, None)                                       # token 通道照旧
    assert (await client.post("/api/admin/confirmations/backfill")).status_code == 200


# ---------------------------------------------------------------- 首页白名单 + 迁移
LAYOUT_V1 = {"v": 1, "template": "default", "layout": [
    {"id": "q1", "type": "quick", "w": 4, "h": 2, "props": {}},
    {"id": "r1", "type": "recent", "w": 8, "h": 2, "props": {"limit": 5}},
]}


async def test_home_layout_whitelist_and_v1_to_v2_migration(client, monkeypatch):
    from helmopc_webui import db as db_mod
    _as(monkeypatch, UA)
    with db_mod.conn() as c:
        db_mod.kv_del(c, f"home_layout:{UA['id']}")
    r = await client.put("/api/home/layout", json={"v": 2, "template": "default", "layout": [
        {"id": "c1", "type": "confirmations", "w": 8, "h": 2, "props": {}}]})
    assert r.status_code == 200 and r.json()["layout"][0]["type"] == "confirmations"
    # 模拟老记录（v1、无 confirmations）：直接写 kv → GET 一次性迁移
    with db_mod.conn() as c:
        db_mod.kv_set(c, f"home_layout:{UA['id']}", __import__("json").dumps(LAYOUT_V1, ensure_ascii=False))
    d = await client.get("/api/home/layout")
    rec = d.json()
    assert rec["v"] == 2 and rec["layout"][0]["type"] == "confirmations" and rec["layout"][0]["w"] == 8
    assert [x["id"] for x in rec["layout"][1:]] == ["q1", "r1"]
    with db_mod.conn() as c:
        stored = __import__("json").loads(db_mod.kv_get(c, f"home_layout:{UA['id']}"))
    assert stored["v"] == 2                                          # 已落库
    # 用户删掉该 widget 再保存（v2）→ 再读不回加
    kept = {**rec, "layout": [x for x in rec["layout"] if x["type"] != "confirmations"]}
    r = await client.put("/api/home/layout", json=kept)
    assert r.status_code == 200 and r.json()["v"] == 2
    again = (await client.get("/api/home/layout")).json()
    assert again["v"] == 2 and not any(x["type"] == "confirmations" for x in again["layout"])
    with db_mod.conn() as c:
        db_mod.kv_del(c, f"home_layout:{UA['id']}")


@pytest.mark.parametrize("bad", [
    {"v": 2, "template": "default", "layout": [{"id": "c1", "type": "confirmations", "w": 5, "h": 2, "props": {}}]},
])
async def test_home_layout_still_rejects_bad_width(client, monkeypatch, bad):
    _as(monkeypatch, UA)
    assert (await client.put("/api/home/layout", json=bad)).status_code == 400


# ---------------------------------------------------------------- v0.9.16：标记识别放宽 / 无标记兜底 / 全局标记 / 分类自动不置顶
async def test_marker_detection_accepts_bold_quote_bullet_forms():
    from helmopc_webui.confirmations import parse_await_block
    from helmopc_webui.scheduler import _await_hit
    for form in ("**【等待用户裁决】**", "> 【等待用户裁决】", "- 【等待用户裁决】", "  【等待用户裁决】",
                 "**【等待用户裁决】** 请拍板："):
        assert _await_hit(f"做完。\n{form}\n1. 是否继续？"), form
    note, items = parse_await_block("做完。\n\n**【等待用户裁决】**\n1. **M3-14 修复是否合入 main？**\n2. 预算？")
    assert items and "M3-14" in items[0] and items[1] == "预算？" and note == ""
    note2, _ = parse_await_block("x\n**【等待用户裁决】** 请拍板：\n1. 是否继续？")
    assert note2 == "请拍板："
    # 正文中间提到标记不算
    assert not _await_hit("我说【等待用户裁决】这个标记很有用。")


def test_marker_regex_semantics_unchanged_after_redos_fix():
    """v0.9.18 修回溯不得改语义：该命中的形态一个不少，不该命中的一个不多。"""
    from helmopc_webui.scheduler import _await_hit
    M = "【等待用户裁决】"
    hits = [M, f"**{M}**", f"__{M}__", f"> {M}", f"> **{M}**", f">>> {M}", f"- {M}",
            f"  {M}", f"** {M}**", f"> > {M}", f"    - {M}"]
    misses = [f"我说{M}这个标记很有用。", "普通文本", "", f"-{M}", f"_{M}", f"代码 {M}"]
    for line in hits:
        assert _await_hit(line), f"应命中：{line!r}"
    for line in misses:
        assert not _await_hit(line), f"不应命中：{line!r}"


def test_marker_regex_is_linear_on_deep_indent_and_quote_runs():
    """v0.9.18 事故对赌（否定路径）：v0.9.16 的 `(?:>*\\s*|[-*•]\\s+)*` 两分支皆可匹配空串，
    行首 48 个空格即指数回溯——生产 2026-12-21 10:54 事件循环被卡死 30+ 分钟（会话
    20261020_0945-新任务053d 的回复里有 48 空格缩进行，待确认回填端点扫到它）。

    断言**耗时**而非仅布尔：旧实现的失败形态是「不返回」，光断言 False 杀不死它。
    用例顺序是设计的一部分——首例必须是「旧实现慢但有限」的规模（24 空格实测 5.1s），
    回溯复发时第一例就在 5 秒内红掉、跑不到后面那些真正跑不完的用例。**不要**把它挪到
    列表后面：`re` 在 C 层匹配不让出 GIL，线程/信号都拦不住，只能靠「先撞有限规模」。
    """
    import time

    from helmopc_webui.scheduler import _await_hit
    landmine = " " * 48 + "能，而且你这问题问到点子上"          # 生产原形（48 空格缩进）
    adversarial = [
        " " * 24 + "正文",                                     # ← 哨兵：旧实现 5.1s（有限）
        landmine,
        " " * 72 + "正文",                                     # 全库最长行首（72）
        " " * 1000 + "正文",
        ">" * 48 + " 正文",
        ">" * 200 + " 正文",
        "> - * " * 50 + "正文",                                # 引用/列表/星号交替
        "-" * 200 + " 正文",
        "*" * 200 + " 正文",
        "•" * 200 + " 正文",
        "_" * 200 + "正文",
        "\n".join([landmine] * 20),                            # 多行同形（回填扫整篇）
    ]
    for content in adversarial:
        t0 = time.perf_counter()
        hit = _await_hit(content)
        cost = time.perf_counter() - t0
        assert hit is False, repr(content[:40])
        assert cost < 0.05, f"{content[:24]!r} 耗时 {cost:.3f}s——回溯又爆了"


def test_implicit_block_catches_unmarked_ending_questions():
    from helmopc_webui.confirmations import IMPLICIT_NOTE, awaiting_items
    note, items = awaiting_items("四校材料已整理。\n\n需要我把四校材料清单合并成一张「申请材料准备总表」吗？")
    assert items and "合并" in items[0] and note == IMPLICIT_NOTE
    note, items = awaiting_items("进度已记。\n\n**待你回复**：\n1) 是否授权抢注华为 Agent 题（12:00 前）；2) 知乎表格识别赛是否按建议起步？\n3) 预算 300 够吗？")
    assert len(items) == 3, items
    note, items = awaiting_items("## 本轮收束\n\n做完了。\n\n## 待确认\n- 要不要现在发版？\n- 是否通知团队？")
    assert items == ["要不要现在发版？", "是否通知团队？"]
    # 不算：解释性问句 / 无提问 / 标题下的纯陈述
    assert awaiting_items("这里的关键在于：为什么要用队列？因为要解耦。")[1] == []
    assert awaiting_items("已完成，结果见 artifacts/report.md。")[1] == []
    assert awaiting_items("## 待确认\n方案如下，已按默认执行。")[1] == []


async def test_record_from_reply_implicit_and_global_marking_via_engine_submit(client, monkeypatch, ws_root):
    """无标记结尾提问也入账；非网页入口（ENGINE.submit=电报/CLI 同路）的用户消息全局标记；平台投递不标记。"""
    from helmopc_webui import confirmations as cf
    from helmopc_webui.engine import ENGINE
    _as(monkeypatch, UA)
    await _clear_all()
    sid = await _mk_session(client, "全局标记")
    assert cf.record_from_reply(sid, 1, "方案写好了。\n\n要不要我现在直接在 work/ 里把脚本写掉？") == 1
    assert (await _items(client))["items"][0]["note"] == cf.IMPLICIT_NOTE
    # 平台唤醒投递：不标记
    tid = await ENGINE.submit(sid, "【定时唤醒 1/5】请继续巡检。", "background")
    await _wait_turn(client, sid, tid, timeout_s=40)
    assert (await _items(client))["pending_count"] == 1
    # 电报/CLI 同路（直接 submit 用户消息）：全局标记
    tid = await ENGINE.submit(sid, "写吧，放到 work/scripts/", "background")
    await _wait_turn(client, sid, tid, timeout_s=40)
    rows = (await _items(client, status="replied"))["items"]
    assert len(rows) == 1 and rows[0]["via"] == "session" and rows[0]["reply"] == "写吧，放到 work/scripts/"
    assert (await _items(client))["pending_count"] == 0


async def test_moving_into_schedule_category_enables_no_bump(client, monkeypatch):
    """用户裁决「1好」：移入「定时任务」分类的会话自动开「定时唤醒不置顶」；移出不改。"""
    from helmopc_webui import db as db_mod
    _as(monkeypatch, ADMIN)                                      # 分类名全局唯一：可能被更早用例建了（admin 全见）
    with db_mod.conn() as c:
        row = c.execute("SELECT id FROM categories WHERE name='定时任务'").fetchone()
    if row is None:
        r = await client.post("/api/categories", json={"name": "定时任务"})
        assert r.status_code == 200, r.text
        cid = r.json()["category"]["id"]
    else:
        cid = row["id"]
    sid = await _mk_session(client, "分类自动不置顶")
    d = (await client.get(f"/api/sessions/{sid}")).json()
    assert not d.get("no_bump_wake")
    r = await client.patch(f"/api/sessions/{sid}", json={"category_id": cid})
    assert r.status_code == 200 and r.json()["session"]["no_bump_wake"] == 1, r.text
    # 在分类内直接新建也开
    r = await client.post("/api/sessions", json={"title": "分类内新建", "category_id": cid})
    assert r.status_code == 200 and r.json()["session"]["no_bump_wake"] == 1, r.text
    # 移出分类不改开关
    r = await client.patch(f"/api/sessions/{sid}", json={"category_id": None})
    assert r.json()["session"]["no_bump_wake"] == 1
    await client.patch(f"/api/sessions/{sid}", json={"no_bump_wake": False})


def test_plan_catchall_question_detection():
    from helmopc_webui.engine import PLAN_CATCHALL_Q, _is_catchall_question, _norm_question
    assert _is_catchall_question(PLAN_CATCHALL_Q)
    assert _is_catchall_question("还有别的需要交代的吗？") and _is_catchall_question("其他补充说明？")
    assert not _is_catchall_question("是否现在发版？")
    assert _norm_question({"q": PLAN_CATCHALL_Q, "options": [], "default": None})["q"] == PLAN_CATCHALL_Q
