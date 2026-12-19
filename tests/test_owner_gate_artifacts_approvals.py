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
