"""产物/审批属主门补洞对赌（LB-048 + LB-049，多用户 e2e test_05/06 钉出的两处）。

修前：`GET /api/artifacts/{aid}/download|preview` 取到行后直接读文件、
`GET /api/approvals/{aid}` 直接 approve.status(aid)——都没过属主门。产物 id /
审批 id 是自增整数：普通用户按 id 枚举即可下载他人产物、读他人审批的
sid/summary。口径 docs/ATTACK_SURFACE.md「会话/项目/产物/文件/定时/Webhook/
记忆域按 owner_id 收口，越权一律 404 不暴露存在性」；属主门单点
api/routes/_common.py::_get_session_or_404。

对赌矩阵（三条端点 × 五通道；修前「普通用户 B」一列必须红）：
- 普通用户 B 读属主 A 的 → 404，响应体不含 A 的 sid/产物正文，且与
  「id 不存在」的 404 文案逐字一致（存在性不可分辨）
- 属主 A → 200（确实是自己那一份）；admin → 200；token 通道（user=None）
  → 200；匿名（宽限已结束）→ 401（认证先于属主门）
- 不存在的 id → 各通道一律 404（修后不误伤）
- 守卫反转：B 读**自己**的产物/审批 → 200（不是「普通用户一律 404」）；
  B 越权 decide 仍 404 且审批仍 pending（抽 helper 不得弄坏既有裁决门）
"""
from __future__ import annotations

import types

import httpx

UA = {"id": 707, "role": "user", "username": "og-owner-a"}
UB = {"id": 808, "role": "user", "username": "og-user-b"}
ADMIN = {"id": 701, "role": "admin", "username": "og-admin"}
MARKER = "og-secret-7f3a9c"
TO = "sub-owner-gate@example.com"
NO_ID = 999_999_999
ART_PATHS = ("/api/artifacts/{aid}/download", "/api/artifacts/{aid}/preview")
APPROVAL_PATH = "/api/approvals/{aid}"


def _as(monkeypatch, user) -> None:
    """切换请求通道：None=token/宽限通道（无属主语义），dict=cookie 用户。"""
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _anonymous(server_url, monkeypatch, path: str):
    """匿名（无 cookie/无 token）裸请求；通道切回「无 cookie」并钉住「宽限已
    结束」——否则共享库里无账号时宽限放行会把它变成 token 通道语义（200），
    测不到 401。"""
    from helmopc_webui.security import userauth as ua
    _as(monkeypatch, None)
    monkeypatch.setattr(ua, "token_grace_active", lambda: False)
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        return await c.get(path)


async def _seed(client, ws_root, tag: str) -> dict:
    """当前通道建会话 → 落一个 md 产物并扫描入库 → 发起一条审批。"""
    r = await client.post("/api/sessions", json={"title": f"og 属主门会话 {tag}"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    d = ws_root / sid / "artifacts"
    d.mkdir(parents=True, exist_ok=True)
    (d / "secret.md").write_text(f"# 机密产物\n\n仅属主可见 {MARKER}\n", encoding="utf-8")
    r = await client.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text
    arts = [a for a in r.json()["artifacts"] if a["path"] == "artifacts/secret.md"]
    assert arts, r.text
    r = await client.post(f"/api/sessions/{sid}/approvals", json={
        "action_type": "mail_send",
        "params": {"to": TO, "subject": "og 报审", "attachment": "artifacts/secret.md"},
        "note": "sub:fix-owner-gate 属主门对赌"})
    assert r.status_code == 200, r.text
    return {"sid": sid, "aid_art": arts[0]["id"], "aid_appr": r.json()["id"]}


async def _teardown(client, monkeypatch, sid: str) -> None:
    _as(monkeypatch, None)
    await client.delete(f"/api/sessions/{sid}")


async def test_artifact_download_preview_owner_gate(client, ws_root, server_url, monkeypatch):
    """>>> LB-048 对赌：B 按 id 下载/预览 A 的产物须 404 且不泄露 sid；A /
    admin / token 通道 200；匿名 401；id 不存在 404。"""
    _as(monkeypatch, UA)
    rows = await _seed(client, ws_root, "A")
    sid, aid = rows["sid"], rows["aid_art"]
    try:
        for tpl in ART_PATHS:
            path = tpl.format(aid=aid)
            # ① 普通用户 B：404，不回 sid/正文，文案与「id 不存在」逐字一致
            _as(monkeypatch, UB)
            r = await client.get(path)
            assert r.status_code == 404, (path, r.status_code, r.text[:200])
            assert sid not in r.text and MARKER not in r.text, (path, r.text[:200])
            miss = await client.get(tpl.format(aid=NO_ID))
            assert miss.status_code == 404, miss.status_code
            assert r.json() == miss.json(), ("存在性可分辨", path, r.text, miss.text)
            # ② 匿名：401（认证先于属主门）
            r = await _anonymous(server_url, monkeypatch, path)
            assert r.status_code == 401, (path, r.status_code, r.text[:200])
            # ③ 属主 A / admin / token 通道：200，且确实是那一份；id 不存在 404
            for who in (UA, ADMIN, None):
                _as(monkeypatch, who)
                r = await client.get(path)
                assert r.status_code == 200, (who, path, r.status_code, r.text[:200])
                assert MARKER in r.text, (who, path)
                miss = await client.get(tpl.format(aid=NO_ID))
                assert miss.status_code == 404, (who, path, miss.status_code)
    finally:
        await _teardown(client, monkeypatch, sid)


async def test_approval_status_owner_gate(client, ws_root, server_url, monkeypatch):
    """>>> LB-049 对赌：B 读 A 的审批详情须 404 且不泄露 sid/summary；A /
    admin / token 通道 200；匿名 401；id 不存在 404；越权 decide 仍 404。"""
    _as(monkeypatch, UA)
    rows = await _seed(client, ws_root, "P")
    sid, aid = rows["sid"], rows["aid_appr"]
    path = APPROVAL_PATH.format(aid=aid)
    try:
        _as(monkeypatch, UB)
        r = await client.get(path)
        assert r.status_code == 404, (r.status_code, r.text[:300])
        assert sid not in r.text and TO not in r.text, r.text[:300]
        miss = await client.get(APPROVAL_PATH.format(aid=NO_ID))
        assert miss.status_code == 404, miss.status_code
        # 文案同模板（只差调用方自己给的 id）：越权与不存在不可分辨
        assert r.json()["detail"] == miss.json()["detail"].replace(str(NO_ID), str(aid)), \
            ("存在性可分辨", r.text, miss.text)
        r = await _anonymous(server_url, monkeypatch, path)
        assert r.status_code == 401, (r.status_code, r.text[:200])
        for who in (UA, ADMIN, None):
            _as(monkeypatch, who)
            r = await client.get(path)
            assert r.status_code == 200 and r.json()["sid"] == sid, \
                (who, r.status_code, r.text[:200])
            miss = await client.get(APPROVAL_PATH.format(aid=NO_ID))
            assert miss.status_code == 404, (who, miss.status_code)
        # 抽 helper 不得弄坏既有裁决门：B 越权 decide 仍 404，审批仍 pending
        _as(monkeypatch, UB)
        r = await client.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.status_code == 404 and sid not in r.text, (r.status_code, r.text[:200])
        _as(monkeypatch, UA)
        assert (await client.get(path)).json()["status"] == "pending"
    finally:
        await _teardown(client, monkeypatch, sid)


async def test_owner_and_other_user_symmetry(client, ws_root, monkeypatch):
    """>>> 守卫反转对赌：同样的 id 对属主 200、对他人 404——不是「普通用户
    一律 404」（那会把 B 自己的产物/审批也挡掉）。"""
    _as(monkeypatch, UB)
    rows = await _seed(client, ws_root, "B")
    sid = rows["sid"]
    paths = [t.format(aid=rows["aid_art"]) for t in ART_PATHS]
    paths.append(APPROVAL_PATH.format(aid=rows["aid_appr"]))
    try:
        for who, want in ((UB, 200), (UA, 404)):
            _as(monkeypatch, who)
            for path in paths:
                r = await client.get(path)
                assert r.status_code == want, (who["username"], path, r.status_code)
                if want == 404:
                    assert sid not in r.text, (who["username"], path)
    finally:
        await _teardown(client, monkeypatch, sid)


# ---------------------------------------------------------------- LB-052 ~ LB-055
# 2026-12-19 夜间 QA 的 fix-owner-gate 班按同模式只读排查又登记四处（均 high/det，
# 当时「本班不修」）——v0.9.11 合并夜间批时一并补门，口径与上面三条完全一致：
#   LB-052 PATCH /api/artifacts/{aid}（置顶）无属主门——B 可置顶 A 的产物，响应还回传 A 的 sid
#   LB-053 stop_turn / retract_turn / delete_message / edit_message 无属主门；
#         retract 的 409「运行中」排在存在性检查之前，非属主可凭状态码分辨他人回合
#   LB-054 PATCH /api/projects/{pid}/restore 只查存在性——B 可恢复 A 的已归档项目
#   LB-055 PATCH/DELETE /api/categories/{cid} 只查存在性——B 可改名/删除 A 的分类


async def _anonymous_call(server_url, monkeypatch, method: str, path: str, **kw):
    """匿名（无 cookie/无 token、宽限已结束）任意方法裸请求——认证须先于属主门（401）。"""
    from helmopc_webui.security import userauth as ua
    _as(monkeypatch, None)
    monkeypatch.setattr(ua, "token_grace_active", lambda: False)
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        return await c.request(method, path, **kw)


async def _pin(client, aid: int, pinned: bool = True):
    return await client.patch(f"/api/artifacts/{aid}", json={"pinned": pinned})


async def _pinned_state(client, sid: str, aid: int) -> bool:
    r = await client.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text[:200]
    return bool(next(a for a in r.json()["artifacts"] if a["id"] == aid).get("pinned"))


async def test_artifact_pin_owner_gate(client, ws_root, server_url, monkeypatch):
    """>>> LB-052 对赌：B 置顶 A 的产物须 404（与 id 不存在同句、不带 sid）且不落地；
    A / admin / token 通道 200 且真置顶/取消；匿名 401；B 置顶自己的 → 200。"""
    _as(monkeypatch, UA)
    rows = await _seed(client, ws_root, "PIN")
    sid, aid = rows["sid"], rows["aid_art"]
    try:
        _as(monkeypatch, UB)
        r = await _pin(client, aid)
        assert r.status_code == 404, (r.status_code, r.text[:200])
        assert sid not in r.text, r.text[:200]
        miss = await _pin(client, NO_ID)
        assert miss.status_code == 404 and r.json() == miss.json(), ("存在性可分辨", r.text, miss.text)
        _as(monkeypatch, UA)
        assert not await _pinned_state(client, sid, aid), "越权置顶落地"
        r = await _anonymous_call(server_url, monkeypatch, "PATCH",
                                  f"/api/artifacts/{aid}", json={"pinned": True})
        assert r.status_code == 401, (r.status_code, r.text[:200])
        for who in (UA, ADMIN, None):
            _as(monkeypatch, who)
            r = await _pin(client, aid, True)
            assert r.status_code == 200 and r.json()["artifact"].get("pinned"), \
                (who and who["username"], r.status_code, r.text[:200])
            _as(monkeypatch, UA)
            assert await _pinned_state(client, sid, aid), "置顶未落地"
            _as(monkeypatch, who)
            r = await _pin(client, aid, False)
            assert r.status_code == 200, (who and who["username"], r.status_code)
        # 守卫反转：B 置顶自己的产物
        _as(monkeypatch, UB)
        own = await _seed(client, ws_root, "PIN-B")
        try:
            r = await _pin(client, own["aid_art"], True)
            assert r.status_code == 200, r.text[:200]
        finally:
            await _teardown(client, monkeypatch, own["sid"])
    finally:
        await _teardown(client, monkeypatch, sid)


async def test_message_and_turn_endpoints_owner_gate(client, server_url, monkeypatch):
    """>>> LB-053 对赌：stop / 撤回 / 删气泡 / 编辑气泡四条裸 id 端点——B 对 A 的行
    一律 404 且与「id 不存在」逐字同句、不落地；运行中的回合对 B 也是 404 而非 409
    （修前 409 排在存在性检查前）；A / admin / token 通道照常；匿名 401。"""
    import helmopc_webui.api.routes.turns as turns_mod
    from helmopc_webui import db as db_mod

    _as(monkeypatch, UA)
    r = await client.post("/api/sessions", json={"title": "og 属主门 消息与回合"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    with db_mod.conn() as c:
        mid = db_mod.add_message(c, session_id=sid, turn_id=None, role="user", content="A 的原话")
        tid_q = db_mod.create_turn(c, session_id=sid, status="queued")
        tid_r = db_mod.create_turn(c, session_id=sid, status="running")
    try:
        _as(monkeypatch, UB)
        put = {"json": {"text": "B 改写"}}
        cases = (("POST", f"/api/turns/{tid_q}/stop", f"/api/turns/{NO_ID}/stop", {}),
                 ("DELETE", f"/api/turns/{tid_q}", f"/api/turns/{NO_ID}", {}),
                 ("DELETE", f"/api/messages/{mid}", f"/api/messages/{NO_ID}", {}),
                 ("PUT", f"/api/messages/{mid}", f"/api/messages/{NO_ID}", put))
        for method, hit, miss_path, kw in cases:
            r = await client.request(method, hit, **kw)
            miss = await client.request(method, miss_path, **kw)
            assert r.status_code == 404, (method, hit, r.status_code, r.text[:200])
            assert miss.status_code == 404, (method, miss_path, miss.status_code)
            assert r.json() == miss.json(), ("存在性可分辨", method, hit, r.text, miss.text)
            assert sid not in r.text, (method, hit)
        # 「运行中」分支可达（只换本路由模块看到的 ENGINE，不碰调度器在用的那张表）：
        # 修前 B 在这里拿到 409「turn 运行中」= 他人回合存在性可分辨
        with monkeypatch.context() as mp:
            mp.setattr(turns_mod, "ENGINE", types.SimpleNamespace(active={tid_r: object()}))
            r = await client.delete(f"/api/turns/{tid_r}")
            miss = await client.delete(f"/api/turns/{NO_ID}")
            assert r.status_code == 404 and r.json() == miss.json(), (r.status_code, r.text[:200])
            _as(mp, UA)                           # 属主对运行中的仍须先停（409）——门在 409 之前
            r = await client.delete(f"/api/turns/{tid_r}")
            assert r.status_code == 409, (r.status_code, r.text[:200])
        # 越权不落地
        with db_mod.conn() as c:
            assert db_mod.get_turn(c, tid_q)["status"] == "queued", "越权 stop / 撤回落地"
            assert db_mod.get_turn(c, tid_r) is not None, "越权撤回落地"
            row = c.execute("SELECT content FROM messages WHERE id=?", (mid,)).fetchone()
            assert row is not None and row["content"] == "A 的原话", "越权删除 / 编辑落地"
        r = await _anonymous_call(server_url, monkeypatch, "DELETE", f"/api/messages/{mid}")
        assert r.status_code == 401, (r.status_code, r.text[:200])
        # admin 编辑 → 落地；token 通道 stop 排队中 → stopped；属主对运行中的仍须先停（409）
        _as(monkeypatch, ADMIN)
        r = await client.put(f"/api/messages/{mid}", json={"text": "admin 改写"})
        assert r.status_code == 200, r.text[:200]
        _as(monkeypatch, None)
        r = await client.post(f"/api/turns/{tid_q}/stop")
        assert r.status_code == 200, r.text[:200]
        with db_mod.conn() as c:
            assert db_mod.get_turn(c, tid_q)["status"] == "stopped"
        _as(monkeypatch, UA)
        r = await client.delete(f"/api/messages/{mid}")
        assert r.status_code == 200, r.text[:200]
        with db_mod.conn() as c:
            assert c.execute("SELECT 1 FROM messages WHERE id=?", (mid,)).fetchone() is None
    finally:
        await _teardown(client, monkeypatch, sid)


async def test_project_restore_owner_gate(client, server_url, monkeypatch):
    """>>> LB-054 对赌：B 恢复 A 的已归档项目须 404（与不存在同句、不带 pid）且项目
    仍归档；A / admin / token 通道 200 → active；匿名 401。"""
    _as(monkeypatch, UA)
    r = await client.post("/api/projects", json={"title": "og 属主门 项目"})
    assert r.status_code == 200, r.text[:300]
    pid = r.json()["project"]["id"]

    async def status() -> str:
        r = await client.get("/api/projects")
        assert r.status_code == 200, r.text[:200]
        return next(p["status"] for p in r.json()["projects"] if p["id"] == pid)
    try:
        assert (await client.delete(f"/api/projects/{pid}")).status_code == 200   # 归档（非 purge）
        assert await status() == "archived"
        _as(monkeypatch, UB)
        r = await client.patch(f"/api/projects/{pid}/restore")
        assert r.status_code == 404, (r.status_code, r.text[:200])
        miss = await client.patch("/api/projects/og-no-such-project/restore")
        assert miss.status_code == 404, miss.status_code
        # 文案只回显调用方自己给的 pid（路径里带来的，不算泄露）：模板一致即存在性不可分辨
        assert r.json()["detail"] == miss.json()["detail"].replace("og-no-such-project", pid), (r.text, miss.text)
        _as(monkeypatch, UA)
        assert await status() == "archived", "越权恢复落地"
        r = await _anonymous_call(server_url, monkeypatch, "PATCH", f"/api/projects/{pid}/restore")
        assert r.status_code == 401, (r.status_code, r.text[:200])
        for who in (UA, ADMIN, None):
            _as(monkeypatch, UA)
            assert (await client.delete(f"/api/projects/{pid}")).status_code == 200   # 再归档
            _as(monkeypatch, who)
            r = await client.patch(f"/api/projects/{pid}/restore")
            assert r.status_code == 200, (who and who["username"], r.status_code, r.text[:200])
            _as(monkeypatch, UA)
            assert await status() == "active", (who and who["username"], "恢复未落地")
    finally:
        _as(monkeypatch, None)
        await client.delete(f"/api/projects/{pid}", params={"purge": "true"})


async def test_category_patch_delete_owner_gate(client, server_url, monkeypatch):
    """>>> LB-055 对赌：B 改名/删除 A 的分类须 404（与不存在同句）且分类原样；无主
    分类（token 通道建的）对普通用户同样 404——与列表可见性同一把尺；A 改名 200、
    admin 删除 200；匿名 401。"""
    _as(monkeypatch, UA)
    r = await client.post("/api/categories", json={"name": "og-cat-A"})
    assert r.status_code == 200, r.text[:200]
    cid = r.json()["category"]["id"]
    _as(monkeypatch, None)
    r = await client.post("/api/categories", json={"name": "og-cat-legacy"})
    assert r.status_code == 200, r.text[:200]
    cid0 = r.json()["category"]["id"]            # 无主（owner_id NULL）

    async def rows():
        r = await client.get("/api/categories")
        assert r.status_code == 200, r.text[:200]
        return {c["id"]: c for c in r.json()["categories"]}
    try:
        _as(monkeypatch, UB)
        for method, kw in (("PATCH", {"json": {"name": "B 改名"}}), ("DELETE", {})):
            r = await client.request(method, f"/api/categories/{cid}", **kw)
            miss = await client.request(method, f"/api/categories/{NO_ID}", **kw)
            assert r.status_code == 404 and miss.status_code == 404, (method, r.status_code, miss.status_code)
            # 文案只回显调用方自己给的 cid：模板一致即存在性不可分辨
            assert r.json()["detail"] == miss.json()["detail"].replace(str(NO_ID), str(cid)), \
                ("存在性可分辨", method, r.text, miss.text)
            r0 = await client.request(method, f"/api/categories/{cid0}", **kw)
            assert r0.status_code == 404, (method, "无主分类对普通用户", r0.status_code, r0.text[:200])
        r = await _anonymous_call(server_url, monkeypatch, "DELETE", f"/api/categories/{cid}")
        assert r.status_code == 401, (r.status_code, r.text[:200])
        _as(monkeypatch, None)                   # token 通道全见：核对越权未落地
        got = await rows()
        assert got[cid]["name"] == "og-cat-A", "越权改名落地"
        assert got[cid0]["name"] == "og-cat-legacy", "无主分类被普通用户改/删"
        _as(monkeypatch, UA)
        r = await client.patch(f"/api/categories/{cid}", json={"name": "og-cat-A2"})
        assert r.status_code == 200 and r.json()["category"]["name"] == "og-cat-A2", r.text[:200]
        _as(monkeypatch, ADMIN)
        assert (await client.delete(f"/api/categories/{cid0}")).status_code == 200
        assert (await client.delete(f"/api/categories/{cid}")).status_code == 200
    finally:
        _as(monkeypatch, None)
        for x in (cid, cid0):
            await client.delete(f"/api/categories/{x}")
