"""多用户隔离端到端链路（B 模式）：第二用户 → 分享链接 → 审批越权 → 部门
可见性 → 禁用即踢。一条链、真 uvicorn + fake 引擎（零 token），每个环节
断言上一环节的 id/状态确实传进来；身份全部走真实 cookie 登录（不带
token/admin 头——走真实身份与属主判定）。

角色：A = admin（admin-pass-123，首跑 setup 建）；B = admin 建的 role=user
普通用户。口径来源：docs/ATTACK_SURFACE.md「多用户属主隔离」行 + 源码
docstring（security/userauth.py、api/routes/_common.py、integrations/share.py）。

环节与传递断言：
① 第二用户：A 建号 → B 登录拿到独立 cookie（/me 的 id=建号返回的 id）→
   B 访问 admin 专属面（/api/auth/users、敏感读面 /api/settings、
   PUT /api/settings/share）403；A 的同款接口不受影响（200）。
② 分享链接：A 的会话经 fake 引擎落产物 → POST /sessions/{sid}/share 铸造
   （幂等同 token；非 artifacts/ 路径 400）→ /share/<token> 是「免认证公开
   只读、URL 即凭证」：B 的会话与未登录上下文都能看到该产物；B 不能对 A
   的会话铸造（404）→ 删除 shares 行即吊销：B/匿名再开 404；重铸得新 token。
③ 审批越权：B（非属主 role=user）decide A 的审批 → 404 且仍 pending；
   B 不能在 A 的会话上发起审批（404）；B 读 A 的审批详情 → 404（main 上
   200 泄 sid/summary = LB-049，钉 xfail strict，修好后 XPASS 自动暴露）。
④ 会话可见性：B 读 A 的会话详情/timeline/approvals/artifacts → 404（不暴露
   存在性）；B 的会话列表不含 A 的会话；B 按 id 下载/预览 A 的产物 → 404
   （main 上 200 = LB-048，钉 xfail strict）。
⑤ 属主裁决：A decide → approved + 注码；consume(码) → executed；错码/重复
   consume 拒。B 自己的审批 B 可读（自己的）。
⑥ 部门可见性：部门/数字员工「全局共享」（ATTACK_SURFACE 口径）——A 建的
   部门 B 也可见；users / sessions 表无部门关联字段（记为观察项）。
⑦ UI（真 chromium，2 节点）：B 的 context 打开分享页能看到产物；吊销后
   同一 URL 显示 not found；B 的 context 进 #/admin：adminOnly tab 不下发、
   页内请求 /api/auth/users 403。
⑧ 禁用即踢：A PATCH disabled=true → B 用**已持有**的 cookie 再请求立即
   401；B 重新登录 401；A 不能禁用自己（400）。

否定路径（撤掉任一环节断言应红）的变异跑见 summary「数字」节。
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import httpx
import pytest

pytestmark = [pytest.mark.coverage("e2e.ui")]

PREFIX = "sub-multiuser-"
ADMIN_PASS = "admin-pass-123"
B_PASS = "mu-pass-123"
TURN_TERMINAL = ("done", "error", "stopped", "interrupted")
CH: dict = {}          # 链路状态：上一环节的 id/状态传给下一环节


# ---------------------------------------------------------------- 公共
async def _login(server_url: str, username: str, password: str) -> httpx.AsyncClient:
    """cookie 登录的真实账号客户端（不带 token/admin 头）。admin 首跑无账号
    体系 → setup 建（与 conftest.logged_context 同款兜底）。"""
    c = httpx.AsyncClient(base_url=server_url, timeout=30)
    r = await c.post("/api/auth/login", json={"username": username, "password": password})
    if r.status_code == 401 and username == "admin":
        r = await c.post("/api/auth/setup", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        r = await c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def _cookie_of(c: httpx.AsyncClient) -> str:
    return c.cookies.get("loadn_session", "")


async def _detail(client, sid: str) -> dict:
    r = await client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200, r.text
    return r.json()


async def _wait_session_idle(client, sid: str, timeout_s: float = 40) -> dict:
    """等会话全部回合到终态（注码的后台回合跑在服务端引擎上）。"""
    t0 = asyncio.get_running_loop().time()
    d = {}
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.25)
        d = await _detail(client, sid)
        if d["turns"] and all(t["status"] in TURN_TERMINAL for t in d["turns"]):
            return d
    raise TimeoutError(f"会话 {sid} 回合未全部到终态：{[t['status'] for t in d.get('turns', [])]}")


async def _session_with_artifact(a: httpx.AsyncClient, ws_root: Path, title: str,
                                 echo: str) -> tuple[str, int]:
    """A（cookie 身份）建会话 → 工作区铺 .fake/（artifacts：fake 首轮写
    artifacts/report.md；reply：回显）→ 跑一轮 → 返回 (sid, report.md 的产物 id)。"""
    from helmopc_webui import db as db_mod

    r = await a.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    j = r.json()
    sid = j.get("id") or j["session"]["id"]
    with db_mod.conn() as c:
        row = db_mod.to_dict(db_mod.get_session(c, sid))
    assert row["owner_id"] == CH["a_uid"], "cookie 建的会话须归属建号人"
    fake = Path(ws_root) / sid / ".fake"
    fake.mkdir(parents=True, exist_ok=True)
    (fake / "artifacts").write_text("", encoding="utf-8")
    (fake / "reply").write_text(echo, encoding="utf-8")
    r = await a.post(f"/api/sessions/{sid}/messages", json={"text": PREFIX + "出产物", "mode": "background"})
    assert r.status_code == 200, r.text
    await _wait_session_idle(a, sid)
    r = await a.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text
    arts = {x["path"]: x for x in r.json()["artifacts"]}
    assert "artifacts/report.md" in arts, arts
    return sid, arts["artifacts/report.md"]["id"]


def _revoke_share(token: str) -> int:
    """吊销 = 删除 shares 行（share.py 口径；main 上没有吊销 API——见 summary 遗留）。"""
    from helmopc_webui import db as db_mod

    with db_mod.conn() as c:
        cur = c.execute("DELETE FROM shares WHERE token=?", (token,))
        return cur.rowcount or 0


def _observe(name: str, obj) -> None:
    """观察项落盘（HELMOPC_MU_OUT 设了才写）：无明文口径的行为只记录不臆造期望。"""
    d = os.environ.get("HELMOPC_MU_OUT")
    if not d:
        return
    p = Path(d) / "observations.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"case": name, "observed": obj}, ensure_ascii=False) + "\n")


async def _shot(page, name: str) -> None:
    """可选取证：HELMOPC_E2E_SHOT_DIR 设了才落截图。"""
    d = os.environ.get("HELMOPC_E2E_SHOT_DIR")
    if d:
        Path(d).mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(Path(d) / f"{name}.png"), full_page=True)


async def _cookie_context(browser, server_url: str, username: str, password: str):
    """playwright context：API 登录后注入 httpOnly cookie（真实 cookie 通道）。"""
    c = await _login(server_url, username, password)
    try:
        kv = _cookie_of(c)
    finally:
        await c.aclose()
    assert kv, "登录须下发 loadn_session cookie"
    ctx = await browser.new_context()
    await ctx.add_cookies([{"name": "loadn_session", "value": kv, "url": server_url}])
    return ctx


# ---------------------------------------------------------------- ① 第二用户
async def test_01_second_user_cookie_and_admin_plane_403(server_url):
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = None
    try:
        r = await a.get("/api/auth/me")
        assert r.status_code == 200, r.text
        CH["a_uid"] = r.json()["id"]
        assert r.json()["role"] == "admin", r.json()

        uname = PREFIX + "b"
        r = await a.post("/api/auth/users", json={"username": uname, "password": B_PASS, "role": "user"})
        assert r.status_code == 200, r.text
        CH["b_uid"] = r.json()["id"]
        CH["b_name"] = uname
        r = await a.post("/api/auth/users", json={"username": uname, "password": B_PASS, "role": "user"})
        assert r.status_code == 409, "重名建号须 409"
        r = await a.post("/api/auth/users", json={"username": PREFIX + "x", "password": B_PASS, "role": "root"})
        assert r.status_code == 400, "role 只能是 admin|user"

        b = await _login(server_url, uname, B_PASS)
        CH["b_cookie"] = _cookie_of(b)
        assert CH["b_cookie"] and CH["b_cookie"] != _cookie_of(a), "B 须拿到独立会话 cookie"
        r = await b.get("/api/auth/me")
        assert r.status_code == 200 and r.json()["id"] == CH["b_uid"], r.text
        assert r.json()["role"] == "user", r.json()

        # B 访问 admin 专属面 → 403（_require_admin / 敏感读面 / 管理面写）
        r = await b.get("/api/auth/users")
        assert r.status_code == 403, r.text
        r = await b.get("/api/settings")
        assert r.status_code == 403, r.text
        r = await b.put("/api/settings/share", json={"base_url": "https://evil.example.com/share"})
        assert r.status_code == 403, "普通用户不得改分享配置"
        r = await b.patch(f"/api/auth/users/{CH['b_uid']}", json={"role": "admin"})
        assert r.status_code == 403, "普通用户不得给自己提权"
        r = await b.get("/api/auth/me")
        assert r.json()["role"] == "user", "提权被拒后仍是 user"

        # A 的接口不受影响
        r = await a.get("/api/auth/users")
        assert r.status_code == 200, r.text
        rows = {u["id"]: u for u in r.json()["users"]}
        assert rows[CH["b_uid"]]["role"] == "user" and rows[CH["b_uid"]]["disabled"] == 0, rows
        r = await a.get("/api/sessions")
        assert r.status_code == 200, r.text
        r = await b.get("/api/sessions")
        assert r.status_code == 200 and r.json()["sessions"] == [], "新用户起初只见自己的（空）"
    finally:
        await a.aclose()
        if b is not None:
            await b.aclose()


# ---------------------------------------------------------------- ② 分享链接
async def test_02_share_link_mint_open_revoke(server_url, ws_root, monkeypatch):
    from helmopc_webui.config import CONFIG

    monkeypatch.setattr(CONFIG.share, "base_url", f"{server_url}/share")
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        sid, art_id = await _session_with_artifact(a, ws_root, PREFIX + "分享源会话", PREFIX + "回显：产物已落盘")
        CH["a_sid"], CH["a_art_id"] = sid, art_id
        text = (Path(ws_root) / sid / "artifacts" / "report.md").read_text(encoding="utf-8")
        assert "测试报告" in text, text

        r = await a.post(f"/api/sessions/{sid}/share", json={"path": "notes/nope.md"})
        assert r.status_code == 400, "只能分享 artifacts/ 下的产物"
        r = await a.post(f"/api/sessions/{sid}/share", json={"path": "artifacts/report.md"})
        assert r.status_code == 200, r.text
        out = r.json()
        token = out["token"]
        assert len(token) == 20 and out["url"].startswith(f"{server_url}/share/{token}/"), out
        r2 = await a.post(f"/api/sessions/{sid}/share", json={"path": "artifacts/report.md"})
        assert r2.status_code == 200 and r2.json()["token"] == token, "同 (sid, path) 幂等复用同 token"
        CH["share_token_1"] = token

        # B 不能对 A 的会话铸造（他人会话 404，不暴露存在性）
        r = await b.post(f"/api/sessions/{sid}/share", json={"path": "artifacts/report.md"})
        assert r.status_code == 404, r.text

        # /share 免认证公开只读、URL 即凭证：B 的会话与未登录上下文都能看到
        for who, c in (("B", b), ("anon", httpx.AsyncClient(base_url=server_url, timeout=30))):
            try:
                r = await c.get(f"/share/{token}")
                assert r.status_code == 200 and "测试报告" in r.text, (who, r.status_code)
                assert "sandbox" in r.headers.get("content-security-policy", ""), who
                r = await c.get(f"/share/{token}/report.md")
                assert r.status_code == 200 and "测试报告" in r.text, (who, "带文件名美化 URL")
                r = await c.head(f"/share/{token}")
                assert r.status_code == 200, (who, "链接预览器先发 HEAD")
            finally:
                if who == "anon":
                    await c.aclose()
        r = await b.get(f"/share/{'0' * 20}")
        assert r.status_code == 404, "未知 token 404"

        # 吊销 = 删除 shares 行 → B/匿名再开 404；重铸得新 token
        assert _revoke_share(token) == 1
        r = await b.get(f"/share/{token}")
        assert r.status_code == 404 and r.json() == {"error": "not found"}, r.text
        async with httpx.AsyncClient(base_url=server_url, timeout=30) as anon:
            r = await anon.get(f"/share/{token}")
            assert r.status_code == 404, "吊销后匿名也不可开"
        r = await a.post(f"/api/sessions/{sid}/share", json={"path": "artifacts/report.md"})
        assert r.status_code == 200 and r.json()["token"] != token, "吊销后重铸须换 token"
        CH["share_token_2"] = r.json()["token"]
        CH["share_url_2"] = r.json()["url"]
        r = await b.get(f"/share/{CH['share_token_2']}")
        assert r.status_code == 200 and "测试报告" in r.text, "新链接对 B 可开"
    finally:
        await a.aclose()
        await b.aclose()


# ---------------------------------------------------------------- ③ 审批越权
async def test_03_approval_decide_by_non_owner_rejected(server_url):
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        sid = CH["a_sid"]
        params = {"to": PREFIX + "downstream@example.com", "subject": f"{PREFIX}报审@{sid}",
                  "attachment": "artifacts/report.md"}
        note = f"{PREFIX}对产物 artifacts/report.md（会话 {sid}）发起报审"
        r = await a.post(f"/api/sessions/{sid}/approvals", json={
            "action_type": "mail_send", "params": params, "note": note})
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        CH["aid"], CH["approval_params"] = aid, params
        rows = (await a.get(f"/api/sessions/{sid}/approvals")).json()["approvals"]
        assert rows[0]["id"] == aid and rows[0]["status"] == "pending", rows
        assert rows[0]["params"] == params and rows[0]["agent_note"] == note, rows[0]

        # B（非属主 role=user）裁决 → 404（不暴露存在性）且仍 pending
        r = await b.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.status_code == 404, r.text
        r = await b.post(f"/api/approvals/{aid}/decide", json={"approve": False})
        assert r.status_code == 404, r.text
        st = (await a.get(f"/api/approvals/{aid}")).json()
        assert st["status"] == "pending" and st["sid"] == sid, st
        # 未批准即 consume → 拒（审批状态决定后续是否投递）
        r = await b.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params, "confirm_code": "000000"})
        assert r.status_code == 200 and r.json()["ok"] is False, r.text

        # B 不能在 A 的会话上发起审批
        r = await b.post(f"/api/sessions/{sid}/approvals", json={
            "action_type": "mail_send", "params": params, "note": PREFIX + "越权发起"})
        assert r.status_code == 404, r.text
        rows = (await a.get(f"/api/sessions/{sid}/approvals")).json()["approvals"]
        assert [x["id"] for x in rows] == [aid], rows
    finally:
        await a.aclose()
        await b.aclose()


# ---------------------------------------------------------------- ④ 会话可见性
async def test_04_b_cannot_read_a_session(server_url):
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        sid = CH["a_sid"]
        assert (await a.get(f"/api/sessions/{sid}")).status_code == 200, "A 读自己的会话 200"
        for path in (f"/api/sessions/{sid}", f"/api/sessions/{sid}/timeline",
                     f"/api/sessions/{sid}/approvals", f"/api/sessions/{sid}/artifacts"):
            r = await b.get(path)
            assert r.status_code == 404, (path, r.status_code, r.text[:200])
        r = await b.patch(f"/api/sessions/{sid}", json={"title": PREFIX + "改名越权"})
        assert r.status_code == 404, "B 改 A 的会话须 404"
        assert (await a.get(f"/api/sessions/{sid}")).json()["title"] == PREFIX + "分享源会话"
        r = await b.post(f"/api/sessions/{sid}/messages", json={"text": PREFIX + "越权发消息"})
        assert r.status_code == 404, r.text
        ids = {s["id"] for s in (await b.get("/api/sessions")).json()["sessions"]}
        assert sid not in ids, "B 的会话列表不得含 A 的会话"
        ids_a = {s["id"] for s in (await a.get("/api/sessions")).json()["sessions"]}
        assert sid in ids_a, "admin 列表见全部"
        # SSE 事件流同一道属主门（ATTACK_SURFACE：已修，对赌 test_sse_events_owner_scoped）
        r = await b.get(f"/api/sessions/{sid}/events", timeout=5)
        assert r.status_code == 404, r.status_code
    finally:
        await a.aclose()
        await b.aclose()


@pytest.mark.xfail(strict=True, reason="LB-048 普通用户按产物 id 可下载/预览他人产物（artifacts.py 无属主门）")
async def test_05_b_cannot_download_a_artifact_by_id(server_url):
    """ATTACK_SURFACE：产物/文件域按 owner_id 收口，越权一律 404。产物 id 是
    自增整数——若按 id 可直接下载他人产物，等于产物域没有属主门。"""
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        aid = CH["a_art_id"]
        r = await a.get(f"/api/artifacts/{aid}/download")
        assert r.status_code == 200 and "测试报告" in r.text, r.status_code
        r = await b.get(f"/api/artifacts/{aid}/download")
        assert r.status_code == 404, (r.status_code, r.text[:200])
        r = await b.get(f"/api/artifacts/{aid}/preview")
        assert r.status_code == 404, (r.status_code, r.text[:200])
    finally:
        await a.aclose()
        await b.aclose()


@pytest.mark.xfail(strict=True, reason="LB-049 审批详情 GET /api/approvals/{aid} 无属主检查，非属主可读 sid/summary")
async def test_06_b_cannot_read_a_approval_detail(server_url):
    """decide 对非属主 404「不暴露存在性」——详情端点若对同一人 200 并回
    sid/summary，存在性与会话 id 就从旁路泄出去了。口径：userauth.py 模块
    docstring「越权 fail-closed：owner 检查不过=404（不暴露存在性）」。"""
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        r = await b.get(f"/api/approvals/{CH['aid']}")
        assert r.status_code == 404, (r.status_code, r.text[:300])
    finally:
        await b.aclose()


# ---------------------------------------------------------------- ⑤ 属主裁决
async def test_07_owner_decide_and_consume(server_url):
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        sid, aid, params = CH["a_sid"], CH["aid"], CH["approval_params"]

        # B 自己的会话与审批：自己的可读；admin 全见可裁决
        r = await b.post("/api/sessions", json={"title": PREFIX + "B 的会话"})
        assert r.status_code == 200, r.text
        b_sid = r.json().get("id") or r.json()["session"]["id"]
        r = await b.post(f"/api/sessions/{b_sid}/approvals", json={
            "action_type": "mail_send", "params": {"to": PREFIX + "b@example.com", "subject": PREFIX + "B 报审"},
            "note": PREFIX + "B 自己发起"})
        assert r.status_code == 200, r.text
        b_aid = r.json()["id"]
        assert (await b.get(f"/api/approvals/{b_aid}")).status_code == 200, "自己的审批自己可读"
        assert (await a.get(f"/api/sessions/{b_sid}")).status_code == 200, "admin 读 B 的会话（全见）"
        assert b_sid in {s["id"] for s in (await b.get("/api/sessions")).json()["sessions"]}

        r = await a.post(f"/api/approvals/{b_aid}/decide", json={"approve": False})
        assert r.status_code == 200 and r.json()["status"] == "denied", r.text    # AC-4.2 admin 驳回

        # A 裁决自己的审批 → approved + 注码回同一会话
        r = await a.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["ok"] is True and out["status"] == "approved" and out["injected"] is True, out
        assert (await a.get(f"/api/approvals/{aid}")).json()["status"] == "approved"
        code = await _wait_injected_code(a, sid, aid)
        # 错码 / 参数不符 → 拒；对码 → executed；重复消费 → 拒
        r = await b.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params, "confirm_code": "000000"})
        assert r.status_code == 200 and r.json()["ok"] is False, r.text
        r = await a.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": {**params, "to": "x@y.z"}, "confirm_code": code})
        assert r.json()["ok"] is False, "批准 A 不能执行 B（params_hash 比对）"
        r = await a.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params, "confirm_code": code})
        assert r.status_code == 200 and r.json()["ok"] is True and r.json()["id"] == aid, r.text
        assert (await a.get(f"/api/approvals/{aid}")).json()["status"] == "executed"
        r = await a.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params, "confirm_code": code})
        assert r.json()["ok"] is False, "单次有效：重复消费拒"
        await _wait_session_idle(a, sid)
    finally:
        await a.aclose()
        await b.aclose()


async def _wait_injected_code(client, sid: str, aid: int, timeout_s: float = 30) -> str:
    """等「批准即注码」的平台通知落进会话消息，取一次性码。"""
    import re

    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.25)
        for m in (await _detail(client, sid))["messages"]:
            blob = json.dumps(m, ensure_ascii=False)
            if m["role"] == "user" and f"审批 #{aid} 已批准" in blob:
                hit = re.search(r"一次性确认码：(\d{6})", blob)
                if hit:
                    return hit.group(1)
    raise TimeoutError(f"审批 {aid} 的确认码未在 {timeout_s}s 内注回会话")


# ---------------------------------------------------------------- ⑥ 部门可见性
async def test_08_departments_shared_across_users(server_url):
    """ATTACK_SURFACE「多用户 ≠ 多租户」：角色/数字员工全局共享——部门对 B
    可见；users / sessions 无部门关联字段（仅记录，不臆造按部门隔离的期望）。"""
    from helmopc_webui import db as db_mod
    from helmopc_webui.security import userauth as ua

    a = await _login(server_url, "admin", ADMIN_PASS)
    b = await _login(server_url, CH["b_name"], B_PASS)
    try:
        name = PREFIX + "部门"
        r = await a.post("/api/org/departments", json={"name": name, "icon": "briefcase", "sort": 77})
        assert r.status_code == 200, r.text
        dept = r.json()
        CH["dept_id"] = dept["id"]
        r = await a.post("/api/org/departments", json={"name": name})
        assert r.status_code == 409, "重名部门 409"

        r = await a.post("/api/org/employees", json={
            "name": PREFIX + "员工甲", "dept_id": dept["id"], "title": "测试员", "duty": "只做隔离验证"})
        assert r.status_code == 200, r.text
        emp = r.json()

        r = await b.get("/api/org")
        assert r.status_code == 200, r.text
        names = {d["name"]: d for d in r.json()["departments"]}
        assert name in names, "数字员工/部门全局共享：B 须可见 A 建的部门"
        assert emp["name"] in {e["name"] for e in names[name]["employees"]}, "部门→员工关联字段 dept_id"
        r = await a.get("/api/org")
        assert name in {d["name"] for d in r.json()["departments"]}

        with db_mod.conn() as c:
            cols_user = set(ua.get_user(CH["b_uid"]).keys())
            cols_sess = set(db_mod.get_session(c, CH["a_sid"]).keys())
        assert not (cols_user & {"dept_id", "department_id"}), cols_user
        assert not (cols_sess & {"dept_id", "department_id"}), cols_sess
        _observe("dept_linkage", {"users_cols": sorted(cols_user), "sessions_cols": sorted(cols_sess),
                                  "dept_cols": sorted(dept.keys()), "emp_cols": sorted(emp.keys())})

        # 观察项（无明文口径）：/api/org 不在管理面前缀表里、OrgPage 对全员开放
        # ——普通用户对组织写面的实际行为只记录，不臆造「按属主隔离」的期望
        r = await b.post("/api/org/departments", json={"name": PREFIX + "B建部门", "sort": 78})
        _observe("b_create_department", {"status": r.status_code, "body": r.text[:200]})
        r = await a.post("/api/org/departments", json={"name": PREFIX + "待删部门", "sort": 79})
        assert r.status_code == 200, r.text
        victim = r.json()["id"]
        r = await b.delete(f"/api/org/departments/{victim}")
        still = any(d["id"] == victim for d in (await a.get("/api/org")).json()["departments"])
        _observe("b_delete_a_department", {"status": r.status_code, "body": r.text[:200],
                                           "dept_still_present_for_a": still})
        r = await a.get("/api/org")
        assert name in {d["name"] for d in r.json()["departments"]}, "A 建的部门未被本用例动过"
    finally:
        await a.aclose()
        await b.aclose()


# ---------------------------------------------------------------- ⑦ UI（真 chromium）
async def test_09_ui_share_page_and_admin_block(server_url):
    from playwright.async_api import async_playwright

    url = CH["share_url_2"]
    token = CH["share_token_2"]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            # 节点 1：B 的 context 打开分享页看到产物；吊销后同一 URL 显示失效态
            ctx_b = await _cookie_context(browser, server_url, CH["b_name"], B_PASS)
            page = await ctx_b.new_page()
            page.set_default_timeout(20000)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            await page.goto(url)
            await page.get_by_text("测试报告").first.wait_for()
            assert "fake 产物" in await page.content(), "分享页须渲染产物正文"
            await _shot(page, "mu-1-b-share-open")
            assert _revoke_share(token) == 1
            resp = await page.goto(url)
            assert resp is not None and resp.status == 404, resp and resp.status
            await page.get_by_text("not found").first.wait_for()
            await _shot(page, "mu-2-b-share-revoked")
            assert errors == [], errors

            # 节点 2：B 的 context 进 #/admin——adminOnly tab 不下发 + 页内 403
            page_b = await ctx_b.new_page()
            page_b.set_default_timeout(20000)
            await page_b.goto(f"{server_url}/#/admin")
            await page_b.locator(".admin-tabs [role=tab]").first.wait_for()
            # tab 列表按 /api/auth/status 的角色过滤——首屏 status 未回前会先
            # 渲染全量 tab，须等 adminOnly tab（技能）被过滤掉再读（防竞态）
            await page_b.locator(".admin-tabs [role=tab]", has_text="技能").wait_for(state="detached")
            tabs_b = await page_b.locator(".admin-tabs [role=tab]").all_text_contents()
            api = await page_b.request.get(f"{server_url}/api/auth/users")
            assert api.status == 403, "B 的 context 页内请求 /api/auth/users 须 403"
            await _shot(page_b, "mu-3-b-admin-blocked")

            ctx_a = await _cookie_context(browser, server_url, "admin", ADMIN_PASS)
            page_a = await ctx_a.new_page()
            page_a.set_default_timeout(20000)
            await page_a.goto(f"{server_url}/#/admin")
            await page_a.locator(".admin-tabs [role=tab]").first.wait_for()
            tabs_a = await page_a.locator(".admin-tabs [role=tab]").all_text_contents()
            assert len(tabs_b) < len(tabs_a), (tabs_b, tabs_a)
            assert set(tabs_b) <= set(tabs_a), (tabs_b, tabs_a)
            _observe("ui_admin_tabs", {"b": tabs_b, "a": tabs_a})
            await ctx_a.close()
            await ctx_b.close()
        finally:
            await browser.close()


# ---------------------------------------------------------------- ⑧ 禁用即踢
async def test_10_disable_kicks_held_session(server_url):
    a = await _login(server_url, "admin", ADMIN_PASS)
    b = httpx.AsyncClient(base_url=server_url, timeout=30,
                          cookies={"loadn_session": CH["b_cookie"]})
    try:
        r = await b.get("/api/auth/me")
        assert r.status_code == 200 and r.json()["id"] == CH["b_uid"], "禁用前 B 的旧 cookie 仍有效"

        r = await a.patch(f"/api/auth/users/{CH['a_uid']}", json={"disabled": True})
        assert r.status_code == 400, "不能禁用自己"
        r = await a.patch(f"/api/auth/users/{CH['b_uid']}", json={"disabled": True})
        assert r.status_code == 200, r.text
        # 已持有的 cookie：下一次请求立即 401（会话行已删 + session_user 查 disabled）
        r = await b.get("/api/auth/me")
        assert r.status_code == 401, (r.status_code, r.text)
        r = await b.get("/api/sessions")
        assert r.status_code == 401, r.status_code
        r = await b.get(f"/api/sessions/{CH['a_sid']}")
        assert r.status_code == 401, r.status_code
        r = await b.post("/api/auth/login", json={"username": CH["b_name"], "password": B_PASS})
        assert r.status_code == 401, "禁用账号不得重新登录"
        rows = {u["id"]: u for u in (await a.get("/api/auth/users")).json()["users"]}
        assert rows[CH["b_uid"]]["disabled"] == 1 and rows[CH["b_uid"]]["active_sessions"] == 0, rows
        assert (await a.get("/api/auth/me")).status_code == 200, "A 不受影响"
    finally:
        await a.aclose()
        await b.aclose()
