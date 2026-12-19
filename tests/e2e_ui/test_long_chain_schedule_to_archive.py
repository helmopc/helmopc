"""跨 5 模块端到端长链路（B 模式）：一条链、真 uvicorn + fake 引擎（零 token），
每个环节断言上一环节的 id/状态确实传进来。

定时任务触发 → 自动建会话跑一轮产出产物 → 对该产物发起审批 → 另一用户（第二个
admin 账号）批准 → Webhook 端点承接审批结果 → 导出（md/html/zip）含产物 → 归档后
定时任务不再触发。

环节与传递断言：
① 定时（kind=new_session）：到期前 tick 不触发；到期 tick → 自动新建会话、
   job.session_id 回填 = 会话 id、fires=1/done；该会话恰好 1 个回合到终态；
   首条 user 消息带【定时唤醒】+ label；fake 落的 artifacts/report.md 入库。
② 审批发起（mail_send，对产物报审）：approval.sid = 会话 id；summary / agent_note
   带会话 id 与产物路径；pending。
③ 另一用户批准：非属主普通用户 decide → 404（越权不暴露存在性）；第二个 admin
   账号（cookie 登录，非 token 通道）decide → injected；状态 pending → approved；
   一次性码注回**同一会话**的消息。
④ Webhook 端点承接：未批准 consume 被拒（审批状态决定后续是否投递：此时端点
   未触发）；批准后 consume(码) → executed → 把 {审批 id, 审批结果, 会话 id, 产物}
   投到 /hooks/{token} → 202 → 端点会话首条 user 消息含三者；run 轮询到 done。
   （main 上没有出站 webhook：审批裁决不触发任何 HTTP 投递——此处由测试扮演
   下游把审批结果投到端点，见 summary「遗留」。）
⑤ 导出：md 原件下载 + md→html 导出 + 整个工作区 zip（包名 = <会话 id>.zip，
   包内含 <会话 id>/artifacts/report.md 与 report.html，正文一致）。
⑥ UI 两节点（真 chromium）：定时页该 job 行「上次执行」title = job.last_fired_at；
   会话页产物面板列出报审产物（report.md / report.html）+「审批 #id 已批准」通知上屏。
⑦ 归档：会话上的周期 job——归档前到期 tick 触发 1 次（对照组，+1 回合）；
   DELETE 归档后再到期 tick → 不触发：job paused、fires 不变、回合数不变。

否定路径（撤掉任一环节断言应红）的验证方式见 summary「数字」节（变异跑）。
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

pytestmark = [pytest.mark.coverage("e2e.ui")]

PREFIX = "sub-e2e-chain-"
TURN_TERMINAL = ("done", "error", "stopped", "interrupted")
ADMIN_PASS = "admin-pass-123"


# ---------------------------------------------------------------- 公共
def _msg_text(m: dict) -> str:
    """消息全文（content + blocks）——回显可能落在正文块里。"""
    return json.dumps(m, ensure_ascii=False)


async def _detail(client, sid: str) -> dict:
    r = await client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200, r.text
    return r.json()


async def _wait_turn_terminal(client, sid: str, tid: int, timeout_s: float = 40) -> dict:
    t0 = asyncio.get_running_loop().time()
    t = None
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.2)
        t = next((x for x in (await _detail(client, sid))["turns"] if x["id"] == tid), None)
        if t and t["status"] in TURN_TERMINAL:
            return t
    raise TimeoutError(f"turn {tid} 未在 {timeout_s}s 内到终态：status={t and t['status']}")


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


async def _login(server_url: str, username: str, password: str) -> httpx.AsyncClient:
    """cookie 登录的真实账号客户端（不带 token/admin 头——走真实身份与裁决权判定）。
    admin 首跑账号体系未建立 → setup 建（与 conftest.logged_context 同款兜底）。"""
    c = httpx.AsyncClient(base_url=server_url, timeout=30)
    r = await c.post("/api/auth/login", json={"username": username, "password": password})
    if r.status_code == 401 and username == "admin":
        r = await c.post("/api/auth/setup", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        r = await c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


async def _release_engine(eng) -> None:
    for t in list(eng._workers.values()):
        t.cancel()
    for at in list(eng.active.values()):
        at.stop.stop()


async def _shot(page, name: str) -> None:
    """可选取证：HELMOPC_E2E_SHOT_DIR 设了才落截图（默认不写任何文件）。"""
    d = os.environ.get("HELMOPC_E2E_SHOT_DIR")
    if d:
        Path(d).mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(Path(d) / f"{name}.png"), full_page=True)


async def _fire_anon(server_url: str, token: str, payload: bytes) -> httpx.Response:
    """外部调用方视角：裸 client（无 token/admin 头、无 cookie）打公开触发面。"""
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        return await c.post(f"/hooks/{token}", content=payload)


async def _wait_injected_code(client, sid: str, aid: int, timeout_s: float = 30) -> str:
    """等「批准即注码」的平台通知落进会话消息，取一次性码。"""
    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.25)
        for m in (await _detail(client, sid))["messages"]:
            if m["role"] == "user" and f"审批 #{aid} 已批准" in _msg_text(m):
                hit = re.search(r"一次性确认码：(\d{6})", m["content"])
                if hit:
                    return hit.group(1)
    raise TimeoutError(f"审批 {aid} 的确认码未在 {timeout_s}s 内注回会话")


# ---------------------------------------------------------------- 长链路
async def test_long_chain_schedule_to_archive(server_url, client, ws_root,
                                              logged_context, monkeypatch):
    from helmopc_webui import db as db_mod
    from helmopc_webui import workspace as ws_mod
    from helmopc_webui.engine import Engine
    from helmopc_webui.scheduler import Scheduler

    label = PREFIX + "巡检建会话"
    echo = PREFIX + "回显：巡检报告已落盘"
    # ⓪ new_session 的会话 id 到点才生成——包一层 create_session：会话一建、
    #    投递之前把 fake 控制文件塞进它的工作区（只动测试侧，产品代码不改）。
    #    .fake/artifacts：fake 首轮写 artifacts/report.md（产物扫描入库）。
    orig_create = ws_mod.create_session
    seeded: list[str] = []

    def _seeded_create(title, prof, *a, **kw):
        sid, ws = orig_create(title, prof, *a, **kw)
        fake = Path(ws) / ".fake"
        fake.mkdir(parents=True, exist_ok=True)
        (fake / "artifacts").write_text("", encoding="utf-8")
        (fake / "reply").write_text(echo, encoding="utf-8")
        seeded.append(sid)
        return sid, ws

    monkeypatch.setattr(ws_mod, "create_session", _seeded_create)
    before = {s["id"] for s in (await client.get("/api/sessions")).json()["sessions"]}

    # ① 定时任务（new_session，in 很短）→ 到期前不触发 → 到期 tick 自动建会话跑一轮
    r = await client.post("/api/schedules", json={
        "kind": "new_session", "label": label, "prompt": PREFIX + "生成巡检报告", "in": "3s"})
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    jid = job["id"]
    assert job["kind"] == "new_session" and job["session_id"] is None, job
    assert job["status"] == "active" and job["max_fires"] == 1, job

    def _job(row_id: str) -> dict:
        with db_mod.conn() as c:
            return db_mod.to_dict(db_mod.get_job(c, row_id))

    def _turn_ids(session_id: str) -> list[int]:
        with db_mod.conn() as c:
            return [row["id"] for row in c.execute(
                "SELECT id FROM turns WHERE session_id=? ORDER BY id",
                (session_id,)).fetchall()]

    eng = Engine()
    sched = Scheduler(eng)
    try:
        await sched.tick()
        j = _job(jid)
        assert j["fires"] == 0 and j["session_id"] is None and j["status"] == "active", \
            "到期前不得触发"
        due = datetime.fromisoformat(j["due_at"])
        await asyncio.sleep(max(0.0, (due - datetime.now(UTC)).total_seconds()) + 0.4)
        assert await sched.tick() >= 1, "到期 tick 须触发"
        j = _job(jid)
        sid = j["session_id"]
        assert j["fires"] == 1 and j["status"] == "done", j
        assert sid and sid not in before, "到点须自动新建会话并回填 job.session_id"
        assert seeded == [sid], "自动建的会话须经同一入口（恰好一次）"
        tids = _turn_ids(sid)
        assert len(tids) == 1, tids
        assert (await _wait_turn_terminal(client, sid, tids[0]))["status"] == "done"
    finally:
        monkeypatch.undo()            # 其后（webhook 端点）建的会话走原路径
        await _release_engine(eng)

    d = await _detail(client, sid)
    assert d["title"] == label, d["title"]
    users = [_msg_text(m) for m in d["messages"] if m["role"] == "user"]
    assert any("【定时唤醒" in m and label in m for m in users), users
    bots = [_msg_text(m) for m in d["messages"] if m["role"] == "assistant"]
    assert any(echo in m for m in bots), bots

    # 产物：fake 落的 report.md 入库，归属本会话
    r = await client.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text
    arts = {a["path"]: a for a in r.json()["artifacts"]}
    assert "artifacts/report.md" in arts, arts
    md_id = arts["artifacts/report.md"]["id"]
    md_text = (ws_root / sid / "artifacts" / "report.md").read_text(encoding="utf-8")
    assert "测试报告" in md_text, md_text

    # ② 对该产物发起审批：会话 id / 产物路径进 summary 与 agent_note
    params = {"to": PREFIX + "downstream@example.com",
              "subject": f"{PREFIX}报审@{sid}",       # 平台渲染截 60 字：会话 id 须完整进 summary
              "attachment": "artifacts/report.md"}
    note = f"{PREFIX}对产物 artifacts/report.md（会话 {sid}）发起报审"
    r = await client.post(f"/api/sessions/{sid}/approvals", json={
        "action_type": "mail_send", "params": params, "note": note})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    a = next(x for x in (await client.get(f"/api/sessions/{sid}/approvals")).json()["approvals"]
             if x["id"] == aid)
    assert a["status"] == "pending" and a["params"] == params and a["agent_note"] == note, a
    assert sid in a["summary"] and "报审" in a["summary"], a["summary"]

    # ③ 另一用户批准：普通用户（非属主）→ 404；第二个 admin 账号 → 批准 + 注码
    admin_c = await _login(server_url, "admin", ADMIN_PASS)
    viewer_c = approver_c = None
    try:
        for uname, role in ((PREFIX + "viewer", "user"), (PREFIX + "approver", "admin")):
            r = await admin_c.post("/api/auth/users", json={
                "username": uname, "password": "chain-pass-123", "role": role})
            assert r.status_code == 200, r.text
        viewer_c = await _login(server_url, PREFIX + "viewer", "chain-pass-123")
        r = await viewer_c.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.status_code == 404, "非属主普通用户不得裁决"
        # 未批准即 consume → 拒（审批状态决定后续是否投递）
        r = await client.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params,
            "confirm_code": "000000"})
        assert r.status_code == 200 and r.json()["ok"] is False, r.text
        approver_c = await _login(server_url, PREFIX + "approver", "chain-pass-123")
        r = await approver_c.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.status_code == 200 and r.json()["injected"] is True, r.text
    finally:
        for c in (admin_c, viewer_c, approver_c):
            if c is not None:
                await c.aclose()
    a = (await client.get(f"/api/approvals/{aid}")).json()
    assert a["status"] == "approved", a
    code = await _wait_injected_code(client, sid, aid)
    r = await client.post("/api/approvals/consume", json={
        "sid": sid, "action_type": "mail_send", "params": params, "confirm_code": code})
    assert r.status_code == 200 and r.json()["ok"] is True, r.text
    assert (await client.get(f"/api/approvals/{aid}")).json()["status"] == "executed"
    await _wait_session_idle(client, sid)

    # ④ Webhook 端点承接审批结果（载荷含审批 id / 结果 / 会话 id / 产物）
    hname = PREFIX + "下游端点"
    r = await client.post("/api/hooks", json={
        "name": hname, "prompt_template": PREFIX + "审批结果回调：{{payload}}",
        "profile": "auto", "rate_limit_per_min": 30})
    assert r.status_code == 200, r.text
    hook = r.json()["hook"]
    token = hook["token"]
    assert not hook["last_fired_at"], "未批准前不得有投递"
    payload = json.dumps({"approval_id": aid, "approval_status": "approved",
                          "session_id": sid, "artifact": "artifacts/report.md"},
                         ensure_ascii=False).encode()
    r = await _fire_anon(server_url, token, payload)
    assert r.status_code == 202, r.text
    dsid, run_id = r.json()["session_id"], r.json()["run_id"]
    assert dsid and dsid != sid
    first = next(m for m in (await _detail(client, dsid))["messages"]
                 if m["role"] == "user")["content"]
    assert '"approval_status": "approved"' in first, first
    assert f'"session_id": "{sid}"' in first and f'"approval_id": {aid}' in first, first
    dt = await _wait_turn_terminal(client, dsid, (await _detail(client, dsid))["turns"][0]["id"])
    async with httpx.AsyncClient(base_url=server_url, timeout=10) as anon:
        run = (await anon.get(f"/hooks/{token}/runs/{run_id}")).json()
    assert run["session_id"] == dsid and run["turn"]["id"] == dt["id"], run
    hooks = {h["id"]: h for h in (await client.get("/api/hooks")).json()["hooks"]}
    assert hooks[hook["id"]]["last_fired_at"], "投递后端点须记最近触发"

    # ⑤ 导出：md 原件下载 + md→html + 整个工作区 zip（包名=会话 id，含产物）
    r = await client.get(f"/api/artifacts/{md_id}/download")
    assert r.status_code == 200 and "测试报告" in r.text, r.status_code
    r = await client.post(f"/api/sessions/{sid}/export",
                          json={"source_path": "artifacts/report.md", "format": "html"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["path"] == "artifacts/report.html", out
    r = await client.get(f"/api/artifacts/{out['artifact_id']}/download")
    assert r.status_code == 200 and "测试报告" in r.text, r.status_code
    r = await client.get(f"/api/sessions/{sid}/archive")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip", r.text
    from urllib.parse import quote
    assert quote(f"{sid}.zip") in r.headers["content-disposition"], \
        r.headers["content-disposition"]        # 中文名走 RFC 5987 filename*
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        names = z.namelist()
        assert {f"{sid}/artifacts/report.md", f"{sid}/artifacts/report.html"} <= set(names), names
        assert z.read(f"{sid}/artifacts/report.md").decode() == md_text

    # ⑥ UI 两节点（真 chromium）
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            # 节点 1：定时页该 job 行「上次执行」= 触发记账
            admin_page = await ctx.new_page()
            admin_page.set_default_timeout(20000)
            await admin_page.goto(f"{server_url}/#/admin/schedules")
            row = admin_page.locator("tr.clickable", has_text=label).first
            await row.wait_for()
            last = row.locator("td.sched-last span")
            await last.wait_for()
            assert await last.get_attribute("title") == j["last_fired_at"], \
                (await last.get_attribute("title"), j["last_fired_at"])
            assert j["last_fired_at"] and not await row.locator("text=从未").count()
            await _shot(admin_page, "chain-1-schedules-last-fired")
            # 节点 2：会话页产物面板列出报审产物（md + 导出 html）+ 批准通知上屏
            await ctx.add_init_script(f"localStorage.setItem('helmopc_sid', {json.dumps(sid)})")
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            await page.wait_for_selector("textarea.cinput")
            await page.locator(".art-file", has_text="report.md").first.wait_for()
            files = await page.evaluate(
                "() => [...document.querySelectorAll('.art-file')].map(e => e.textContent)")
            assert {"report.md", "report.html"} <= set(files), files
            await page.get_by_text(f"审批 #{aid} 已批准").first.wait_for()
            await _shot(page, "chain-2-session-artifacts-approved")
        finally:
            await browser.close()

    # ⑦ 归档后定时任务不再触发（对照组：归档前到期 tick 会触发）
    r = await client.post(f"/api/sessions/{sid}/schedules", json={
        "prompt": PREFIX + "周期巡检", "cron": "*/5 * * * *",
        "label": PREFIX + "周期", "max_fires": 5})
    assert r.status_code == 200, r.text
    rjid = r.json()["job"]["id"]
    rlabel = PREFIX + "周期"

    def _force_due() -> None:
        with db_mod.conn() as c:
            c.execute("UPDATE scheduled_jobs SET due_at=? WHERE id=?",
                      ("2020-01-01T00:00:00+00:00", rjid))

    eng2 = Engine()
    sched2 = Scheduler(eng2)
    try:
        n_before = len(_turn_ids(sid))
        _force_due()
        assert await sched2.tick() >= 1, "归档前：会话上的周期 job 到期须触发（对照组）"
        rj = _job(rjid)
        assert rj["fires"] == 1 and rj["status"] == "active", rj
        tids = _turn_ids(sid)
        assert len(tids) == n_before + 1, (n_before, tids)
        assert (await _wait_turn_terminal(client, sid, tids[-1]))["status"] == "done"
        d = await _detail(client, sid)
        assert any("【定时唤醒 1/5】" in _msg_text(m) and rlabel in _msg_text(m)
                   for m in d["messages"] if m["role"] == "user"), "周期唤醒须投递到会话"
    finally:
        await _release_engine(eng2)
    await _wait_session_idle(client, sid)
    n_live = len(_turn_ids(sid))

    r = await client.delete(f"/api/sessions/{sid}")
    assert r.status_code == 200 and r.json()["archived"] == sid, r.text
    assert (await _detail(client, sid))["status"] == "archived"
    eng3 = Engine()
    sched3 = Scheduler(eng3)
    try:
        _force_due()
        await sched3.tick()
    finally:
        await _release_engine(eng3)
    await asyncio.sleep(1.0)             # 给可能的异步投递一个露头窗口
    rj = _job(rjid)
    assert rj["status"] == "paused" and rj["fires"] == 1, "归档会话上的 job 须 paused 且不计数"
    assert len(_turn_ids(sid)) == n_live, "归档后到期 tick 不得再产生新回合"
    await _wait_session_idle(client, sid)
    assert len(_turn_ids(sid)) == n_live
    hooks_after = {h["id"]: h for h in (await client.get("/api/hooks")).json()["hooks"]}
    assert hooks_after[hook["id"]]["enabled"] == 1

