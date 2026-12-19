"""首页布局 `GET/PUT /api/home/layout` 对赌（v0.9.12 首页 + 可自定义 widget）。

契约（work/home-page-spec.md §2 / routes/home.py；路径自 /api/settings/home 改为 /api/home/layout——
/api/settings/ 整体属管理面前缀，普通用户 PUT 被 403，首跑对赌定谳）：
- 读：无记录 → null（前端用模板缺省）；有记录 → {v:1, template, layout:[...]}
- 写：PUT 整份结构；服务端校验 layout 为数组 ≤24 项、每项 id 非空短串且唯一、
  type ∈ 登记白名单、w ∈ {3,4,6,8,12}、h ∈ 1..4、props 为对象、template ≤32 字符
  [a-z0-9_-]、整份 ≤ 64KB；非法一律 400 且不落库
- 隔离：键 `home_layout:<uid>`——B 读不到 A 的布局；token/宽限通道读写
  `home_layout:global`；匿名（宽限已结束）401（认证先于一切）
- 归一化：缺省 w/h/props 补 4/1/{}；bool 不混过 int 校验（True 不是 1）
"""
from __future__ import annotations

import httpx

UA = {"id": 707, "role": "user", "username": "home-user-a"}
UB = {"id": 808, "role": "user", "username": "home-user-b"}
ADMIN = {"id": 701, "role": "admin", "username": "home-admin"}
PATH = "/api/home/layout"      # 不走 /api/settings/（管理面前缀，普通用户 403）
GOOD = {"v": 2, "template": "default", "layout": [   # v2：不做 v1→v2「待确认」迁移（迁移对赌见 test_confirmations）
    {"id": "q1", "type": "quick", "w": 4, "h": 2, "props": {}},
    {"id": "r1", "type": "recent", "w": 8, "h": 2, "props": {"limit": 5}},
    {"id": "n1", "type": "notes", "w": 4, "h": 2, "props": {"text": "hello"}},
]}


def _as(monkeypatch, user) -> None:
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _put(client, body):
    return await client.put(PATH, json=body)


async def _reset(monkeypatch, client, user) -> None:
    """清掉某通道的记录，避免与其它用例共享残留。"""
    _as(monkeypatch, user)
    from helmopc_webui import db as db_mod
    key = f"home_layout:{user['id']}" if user else "home_layout:global"
    with db_mod.conn() as c:
        db_mod.kv_del(c, key)


async def test_home_layout_anonymous_is_401(server_url, monkeypatch):
    """>>> 匿名（宽限已结束）读首页布局 → 401：认证先于一切。"""
    _as(monkeypatch, None)
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "token_grace_active", lambda: False)
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        r = await c.get(PATH)
    assert r.status_code == 401, r.text


async def test_home_layout_crud_roundtrip_and_defaults(client, monkeypatch):
    """>>> 无记录 null → PUT 合法 200 → GET 回读一致；缺省 w/h/props 被补齐。"""
    await _reset(monkeypatch, client, UA)
    _as(monkeypatch, UA)
    r = await client.get(PATH)
    assert r.status_code == 200 and r.json() is None, r.text
    r = await _put(client, GOOD)
    assert r.status_code == 200, r.text
    assert r.json()["layout"] == GOOD["layout"] and r.json()["template"] == "default"
    r = await client.get(PATH)
    assert r.status_code == 200 and r.json() == r.json() | {}, r.text
    got = r.json()
    assert [x["id"] for x in got["layout"]] == ["q1", "r1", "n1"]
    assert got["layout"][2]["props"] == {"text": "hello"}
    # 缺省补齐：只给 id/type → w=4 h=1 props={}
    r = await _put(client, {"template": "minimal", "layout": [{"id": "s1", "type": "system"}]})
    assert r.status_code == 200, r.text
    assert r.json()["layout"] == [{"id": "s1", "type": "system", "w": 4, "h": 1, "props": {}}]
    await _reset(monkeypatch, client, UA)


async def test_home_layout_isolation_per_user_and_global_token_channel(client, monkeypatch):
    """>>> 键按 uid 隔离：B 读不到 A 的布局；admin 自己一份；token 通道读写 global。"""
    await _reset(monkeypatch, client, UA)
    await _reset(monkeypatch, client, UB)
    await _reset(monkeypatch, client, ADMIN)
    await _reset(monkeypatch, client, None)
    _as(monkeypatch, UA)
    r = await _put(client, GOOD)
    assert r.status_code == 200, r.text
    _as(monkeypatch, UB)
    r = await client.get(PATH)
    assert r.status_code == 200 and r.json() is None, f"B 读到了 A 的布局：{r.text}"
    r = await _put(client, {"v": 2, "template": "minimal", "layout": [{"id": "b1", "type": "recent", "w": 6, "h": 2}]})
    assert r.status_code == 200, r.text
    _as(monkeypatch, ADMIN)
    r = await client.get(PATH)
    assert r.status_code == 200 and r.json() is None, "admin 读到了他人的布局（键没按 uid 隔离）"
    _as(monkeypatch, None)                      # token / 宽限通道 → global
    r = await client.get(PATH)
    assert r.status_code == 200 and r.json() is None, r.text
    r = await _put(client, {"v": 2, "template": "ops", "layout": [{"id": "g1", "type": "system", "w": 4, "h": 1}]})
    assert r.status_code == 200, r.text
    _as(monkeypatch, UA)
    r = await client.get(PATH)
    assert r.json()["template"] == "default" and [x["id"] for x in r.json()["layout"]] == ["q1", "r1", "n1"], "A 的布局被别人覆盖"
    _as(monkeypatch, UB)
    assert (await client.get(PATH)).json()["layout"][0]["id"] == "b1"
    for u in (UA, UB, ADMIN, None):
        await _reset(monkeypatch, client, u)


async def test_home_layout_invalid_bodies_are_400_and_not_persisted(client, monkeypatch):
    """>>> 非法 type / w / h / 重复 id / 超项 / 非数组 / template / props 非 / bool 混过 → 400 且不落库。"""
    await _reset(monkeypatch, client, UA)
    _as(monkeypatch, UA)
    r = await _put(client, GOOD)
    assert r.status_code == 200, r.text
    before = (await client.get(PATH)).json()
    bad_bodies = [
        {"template": "default", "layout": "nope"},                                      # 非数组
        {"template": "default", "layout": [{"id": "x", "type": "evil", "w": 4, "h": 1}]},   # 未登记类型
        {"template": "default", "layout": [{"id": "x", "type": "recent", "w": 5, "h": 1}]},  # w 不在集合
        {"template": "default", "layout": [{"id": "x", "type": "recent", "w": True, "h": 1}]},   # bool 混过 int
        {"template": "default", "layout": [{"id": "x", "type": "recent", "w": 4, "h": 5}]},   # h 越界
        {"template": "default", "layout": [{"id": "x", "type": "recent", "w": 4, "h": True}]},  # bool h
        {"template": "default", "layout": [{"id": "", "type": "recent"}]},                 # 空 id
        {"template": "default", "layout": [{"id": "x", "type": "recent"}, {"id": "x", "type": "cost"}]},  # 重复 id
        {"template": "default", "layout": [{"id": "x", "type": "recent", "props": "nope"}]},  # props 非对象
        {"template": "Bad Template!", "layout": []},                                    # template 非法
        {"template": "default", "layout": [{"id": f"i{i}", "type": "cost"} for i in range(25)]},  # 超过 24 项
        {"template": "default", "layout": [{"id": "x", "type": "notes", "props": {"text": "é" * 9000}}]},  # 单值超长
    ]
    for body in bad_bodies:
        r = await _put(client, body)
        assert r.status_code == 400, f"应 400：{body} → {r.status_code} {r.text[:120]}"
    r = await client.get(PATH)
    assert r.json() == before, "非法 PUT 不应改动已存布局"
    await _reset(monkeypatch, client, UA)
