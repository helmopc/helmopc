"""跨模块集成链路（B 模式）：一条链路先 API 后 UI 验证（真 uvicorn + fake 引擎，零 token）。

三条链路各一个用例：

① 定时任务 → 触发 → 会话 turn → 产物扫描 → 导出
   POST /api/schedules 建单次 message 任务（in 很短）→ 到期前 tick 不触发 →
   到期后 Scheduler.tick 投递【定时唤醒】→ turn 终态 done + fake 引擎回显 →
   artifacts 扫描到 report.md → export html 200 → UI 会话页可见回显与产物。
② 审批流：pending → approve → executed
   agent 侧发起 mail_send 审批（ask 档）→ pending（未批准 consume 被拒）→
   UI 审批横幅**不刷新**出现 → UI 点「批准」→ API 真态 approved + 一次性码
   已注回会话（后台 turn 的 user 消息）→ consume(码) → executed（单次有效）→
   UI 横幅消失、刷新后不再出现。
③ 分享链接：铸造 → 公开可见 → 撤销
   POST /api/sessions/{sid}/share → 无 cookie（裸 httpx + 匿名浏览器上下文）
   打开分享 URL 可见产物 → 吊销 shares 行 → 404。

UI 断言在 chromium 不可用时降级为等价的 API 断言（打印 UI_DOWNGRADED 行）。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

# 不 importorskip playwright：包缺席/chromium 未装时 UI 段整体降级为 API 断言
# （_chromium_ready 判定），API 链路断言照跑——不因环境假绿或整文件跳过。
pytestmark = [pytest.mark.coverage("e2e.ui")]

PREFIX = "sub-integration-"
TURN_TERMINAL = ("done", "error", "stopped", "interrupted")


# ---------------------------------------------------------------- 公共
def _chromium_ready() -> bool:
    try:
        from .conftest import _CHROMIUM_READY
        return bool(_CHROMIUM_READY)
    except Exception:  # noqa: BLE001 — 取不到一律按「不可用」降级
        return False


def _downgrade(flow: str) -> None:
    print(f"UI_DOWNGRADED {flow}: chromium 不可用，UI 断言已降级为 API 断言")


async def _new_session(client, title: str) -> str:
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    return r.json()["session"]["id"]


async def _detail(client, sid: str) -> dict:
    r = await client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200, r.text
    return r.json()


def _msg_text(m: dict) -> str:
    """消息全文（content + blocks）——回显可能落在正文块里。"""
    return json.dumps(m, ensure_ascii=False)


async def _wait_turn_terminal(client, sid: str, tid: int, timeout_s: float = 40,
                              eng=None) -> dict:
    t0 = asyncio.get_running_loop().time()
    t = None
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.2)
        t = next((x for x in (await _detail(client, sid))["turns"] if x["id"] == tid), None)
        if t and t["status"] in TURN_TERMINAL:
            return t
    tasks = {tk.get_name(): [f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_lineno}"
                             for f in tk.get_stack(limit=4)]
             for tk in asyncio.all_tasks() if tk is not asyncio.current_task()}
    raise TimeoutError(f"turn {tid} 未在 {timeout_s}s 内到终态：status="
                       f"{t and t['status']} workers={eng and list(eng._workers)} "
                       f"active={eng and list(eng.active)} tasks={tasks}")


async def _open_session_page(server_url, logged_context, browser, sid: str):
    """登录态浏览器上下文 + localStorage 恢复指定会话（App 启动读 helmopc_sid）。"""
    ctx = await logged_context(browser)
    await ctx.add_init_script(f"localStorage.setItem('helmopc_sid', {json.dumps(sid)})")
    page = await ctx.new_page()
    page.set_default_timeout(20000)
    await page.goto(server_url)
    await page.wait_for_selector("textarea.cinput")
    return page


async def _shot(page, name: str) -> None:
    """可选取证：HELMOPC_E2E_SHOT_DIR 设了才落截图（默认不写任何文件）。"""
    d = os.environ.get("HELMOPC_E2E_SHOT_DIR")
    if d:
        Path(d).mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(Path(d) / f"{name}.png"), full_page=True)


async def _release_engine(eng) -> None:
    for t in list(eng._workers.values()):
        t.cancel()
    for at in list(eng.active.values()):
        at.stop.stop()


# ---------------------------------------------------------------- ① 定时 → 触发 → 产物 → 导出
async def test_schedule_fire_to_artifact_export(server_url, client, ws_root,
                                                 logged_context):
    from helmopc_webui import db as db_mod
    from helmopc_webui.engine import Engine
    from helmopc_webui.scheduler import Scheduler

    sid = await _new_session(client, PREFIX + "定时链路")
    fake = ws_root / sid / ".fake"
    fake.mkdir(parents=True, exist_ok=True)
    echo = PREFIX + "回显：周报产物已生成"
    label = PREFIX + "单次唤醒"            # 含中文 → 原样显示（纯 slug 会被 display_label 回退）
    report_title = "测试报告"
    # fake 引擎（HELMOPC_PROVIDER=fake）控制文件：首轮 Write 落 artifacts/report.md，
    # 工具结果回填后下一轮回显 reply（fake.py 控制文件契约：无 artifacts 旋钮）
    (fake / "tools").write_text(json.dumps([{
        "name": "Write", "input": {
            "file_path": "artifacts/report.md",
            "content": f"# {report_title}\n\n{PREFIX}周报正文\n"}}],
        ensure_ascii=False), encoding="utf-8")
    (fake / "reply").write_text(echo, encoding="utf-8")

    # ① 建单次 message 任务（in 很短），指向本会话
    r = await client.post("/api/schedules", json={
        "kind": "message", "session_id": sid, "label": label,
        "prompt": PREFIX + "生成周报产物并落盘", "in": "3s"})
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    jid = job["id"]
    assert job["kind"] == "message" and job["session_id"] == sid
    assert job["status"] == "active" and job["max_fires"] == 1 and job["every_s"] is None
    d = await _detail(client, sid)
    assert d["turns"] == [], "到期前不得投递"
    assert [s["id"] for s in d["schedules"]] == [jid]
    assert d["next_wake"]["label"] == label

    eng = Engine()
    sched = Scheduler(eng)
    try:
        # ② 到期前 tick：不触发（job 仍 active、fires=0、会话无 turn）
        await sched.tick()
        with db_mod.conn() as c:
            job = db_mod.get_job(c, jid)
        assert job["fires"] == 0 and job["status"] == "active", dict(job)
        assert (await _detail(client, sid))["turns"] == []

        # 等到期（due_at 是服务端算的 UTC iso，同机时钟）→ tick 触发一次 → job done
        due = datetime.fromisoformat(job["due_at"])
        await asyncio.sleep(max(0.0, (due - datetime.now(UTC)).total_seconds()) + 0.4)
        assert await sched.tick() >= 1
        with db_mod.conn() as c:
            job = db_mod.get_job(c, jid)
            tids = [row["id"] for row in c.execute(
                "SELECT id FROM turns WHERE session_id=? ORDER BY id", (sid,)).fetchall()]
        assert job["fires"] == 1 and job["status"] == "done", dict(job)
        assert len(tids) == 1, tids

        # ③ 会话：投递轮在本引擎的 worker 上跑到终态（须在释放引擎之前等）
        t = await _wait_turn_terminal(client, sid, tids[0], eng=eng)
        assert t["status"] == "done", t
    finally:
        await _release_engine(eng)

    d = await _detail(client, sid)
    users = [_msg_text(m) for m in d["messages"] if m["role"] == "user"]
    bots = [_msg_text(m) for m in d["messages"] if m["role"] == "assistant"]
    assert any("【定时唤醒 1/1】" in m and label in m for m in users), users
    assert any(echo in m for m in bots), bots
    assert d["next_wake"] is None, "单次任务触发后不再有 active job"

    # ④ 产物扫描：fake 引擎写的 report.md 入库
    r = await client.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text
    paths = {a["path"] for a in r.json()["artifacts"]}
    assert "artifacts/report.md" in paths, paths
    assert (ws_root / sid / "artifacts" / "report.md").is_file()

    # ⑤ 导出：md → html 落 artifacts/ 并登记；下载可达
    r = await client.post(f"/api/sessions/{sid}/export",
                          json={"source_path": "artifacts/report.md", "format": "html"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["format"] == "html" and out["path"] == "artifacts/report.html", out
    r = await client.get(f"/api/artifacts/{out['artifact_id']}/download")
    assert r.status_code == 200 and "测试报告" in r.text
    # 否定路径：源不存在 / 非 md / 不支持的格式 → 400（导出不得凭空成功）
    for body in ({"source_path": "artifacts/nope.md", "format": "html"},
                 {"source_path": "artifacts/report.html", "format": "html"},
                 {"source_path": "artifacts/report.md", "format": "pdf"}):
        r = await client.post(f"/api/sessions/{sid}/export", json=body)
        assert r.status_code == 400, (body, r.text)
    paths = {a["path"] for a in (await _detail(client, sid))["artifacts"]}
    assert {"artifacts/report.md", "artifacts/report.html"} <= paths, paths

    # ⑥ UI：会话页（不靠 SSE——turn 由测试 loop 的引擎跑，页面首屏拉详情）
    if not _chromium_ready():
        _downgrade("flow1")
        return
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await _open_session_page(server_url, logged_context, browser, sid)
            await page.wait_for_selector(f"text={echo}")
            body = await page.inner_text("body")
            assert "【定时唤醒" in body and label in body, "唤醒投递未上屏"
            files = await page.evaluate(
                "() => [...document.querySelectorAll('.art-file')].map(e => e.textContent)")
            assert {"report.md", "report.html"} <= set(files), files
            await _shot(page, "flow1-schedule-export")
        finally:
            await browser.close()


# ---------------------------------------------------------------- ② 审批流
async def test_approval_pending_approve_execute(server_url, client, ws_root,
                                                 logged_context):
    params = {"to": "sub-integration@example.com", "subject": PREFIX + "审批链路"}
    sid = await _new_session(client, PREFIX + "审批链路")

    pw_ctx = browser = page = None
    ui = _chromium_ready()
    if ui:
        from contextlib import AsyncExitStack

        from playwright.async_api import async_playwright
        pw_ctx = AsyncExitStack()
        await pw_ctx.__aenter__()
        pw = await pw_ctx.enter_async_context(async_playwright())
        browser = await pw.chromium.launch()
        # 先开会话页（SSE 已连）——审批卡要不刷新出现
        page = await _open_session_page(server_url, logged_context, browser, sid)
        assert await page.locator(".approval-banner").count() == 0

    try:
        # ① agent 侧发起审批（ask 档：无常设策略 → 原审批门，码不在此步出现）
        r = await client.post(f"/api/sessions/{sid}/approvals", json={
            "action_type": "mail_send", "params": params,
            "note": PREFIX + "agent 附注"})
        assert r.status_code == 200, r.text
        created = r.json()
        aid = created["id"]
        assert created["summary"] == f"发邮件 → {params['to']}：{params['subject']}"
        assert "code" not in created and created.get("status") is None, created

        # ② pending：会话审批清单可见（三要素：params / agent_note）
        lst = (await client.get(f"/api/sessions/{sid}/approvals")).json()["approvals"]
        a = next(x for x in lst if x["id"] == aid)
        assert a["status"] == "pending" and a["action_type"] == "mail_send"
        assert a["params"] == params and a["agent_note"] == PREFIX + "agent 附注"
        assert (await client.get(f"/api/approvals/{aid}")).json()["status"] == "pending"
        # fail-closed：未批准即带码执行 → 拒
        r = await client.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params,
            "confirm_code": "000000"})
        assert r.status_code == 200 and r.json()["ok"] is False, r.text

        # ③ 裁决：UI 点「批准」（降级=API decide）
        if ui:
            await page.wait_for_selector(".approval-banner .approval-card", timeout=15000)
            card = page.locator(".approval-card").first
            txt = await card.inner_text()
            assert "需确认 · mail_send" in txt and params["to"] in txt, txt
            assert (PREFIX + "agent 附注") in txt, "agent 弱化说明须上卡"
            assert await card.locator("button:has-text('批准')").count() == 1
            await _shot(page, "flow2-approval-pending")
            await card.locator("button:has-text('批准')").click()
            await page.wait_for_selector(".approval-card.approved", timeout=15000)
            approved_txt = await page.locator(".approval-card.approved").first.inner_text()
            assert "已自动发给 agent" in approved_txt, approved_txt   # 批准即注码
            assert await page.locator(".approval-card:not(.approved)").count() == 0, \
                "pending 卡不得滞留"
        else:
            _downgrade("flow2")
            r = await client.post(f"/api/approvals/{aid}/decide", json={"approve": True})
            assert r.status_code == 200 and r.json()["injected"] is True, r.text

        # ④ API 真态迁移 pending → approved；非 pending 不可重复裁决
        assert (await client.get(f"/api/approvals/{aid}")).json()["status"] == "approved"
        r = await client.post(f"/api/approvals/{aid}/decide", json={"approve": True})
        assert r.json()["ok"] is False and r.json()["status"] == "approved", r.text

        # ⑤ 执行：码已由平台注回会话（后台 turn 的 user 消息）→ agent 侧带码 consume
        code = await _wait_injected_code(client, sid, aid)
        r = await client.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send",
            "params": {**params, "to": "other@example.com"}, "confirm_code": code})
        assert r.json()["ok"] is False, "批准 A 不得执行 B（params_hash 比对）"
        r = await client.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params,
            "confirm_code": code})
        assert r.status_code == 200 and r.json()["ok"] is True, r.text
        assert (await client.get(f"/api/approvals/{aid}")).json()["status"] == "executed"
        # 单次有效：同码再消费 → 拒
        r = await client.post("/api/approvals/consume", json={
            "sid": sid, "action_type": "mail_send", "params": params,
            "confirm_code": code})
        assert r.json()["ok"] is False, r.text

        # ⑥ UI：横幅消失（已批准卡可手动关；若已被事件刷新清掉则直接断空）
        if ui:
            from playwright.async_api import Error as PWError
            close = page.locator('.approval-card.approved button:has-text("关闭")')
            try:
                if await close.count():
                    await close.first.click(timeout=3000)
            except PWError:
                pass                      # 竞态：点前已被 SSE 刷新清掉
            await page.wait_for_selector(".approval-banner", state="detached")
            await page.reload()
            await page.wait_for_selector("textarea.cinput")
            await page.wait_for_timeout(800)       # 首屏 loadApprovals 往返
            assert await page.locator(".approval-banner").count() == 0, \
                "executed 的审批刷新后不得再出横幅"
            await _shot(page, "flow2-approval-cleared")
    finally:
        if pw_ctx is not None:
            await pw_ctx.__aexit__(None, None, None)


async def _wait_injected_code(client, sid: str, aid: int, timeout_s: float = 30) -> str:
    """等「批准即注码」的平台通知落进会话消息，取一次性码。"""
    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.25)
        d = await _detail(client, sid)
        for m in d["messages"]:
            if m["role"] == "user" and f"审批 #{aid} 已批准" in _msg_text(m):
                hit = re.search(r"一次性确认码：(\d{6})", m["content"])
                if hit:
                    return hit.group(1)
    raise TimeoutError(f"审批 {aid} 的确认码未在 {timeout_s}s 内注回会话")


# ---------------------------------------------------------------- ③ 分享链接
async def test_share_link_public_then_revoked(server_url, client, ws_root):
    import httpx

    from helmopc_webui import db as db_mod
    from helmopc_webui.config import CONFIG

    sid = await _new_session(client, PREFIX + "分享链路")
    marker = PREFIX + "分享报告正文"
    arts = ws_root / sid / "artifacts"
    arts.mkdir(parents=True, exist_ok=True)
    (arts / "report.md").write_text(f"# 分享报告\n\n{marker}\n")
    (ws_root / sid / "notes").mkdir(parents=True, exist_ok=True)
    (ws_root / sid / "notes" / "secret.md").write_text("内部笔记")

    old_base = CONFIG.share.base_url
    try:
        # 未配基地址 → 400（不得给出打不开的半成品链接）
        CONFIG.share.base_url = ""
        r = await client.post(f"/api/sessions/{sid}/share",
                              json={"path": "artifacts/report.md"})
        assert r.status_code == 400, r.text

        # 基地址指回本测试服务 → 返回的 url 可直接打开
        CONFIG.share.base_url = f"{server_url}/share"
        for bad in ("notes/secret.md", "artifacts/nope.md"):
            r = await client.post(f"/api/sessions/{sid}/share", json={"path": bad})
            assert r.status_code == 400, (bad, r.text)
        r = await client.post(f"/api/sessions/{sid}/share",
                              json={"path": "artifacts/report.md"})
        assert r.status_code == 200, r.text
        data = r.json()
        token = data["token"]
        assert re.fullmatch(r"[0-9a-f]{20}", token), token
        assert data["url"] == f"{server_url}/share/{token}/report.md"
        again = await client.post(f"/api/sessions/{sid}/share",
                                  json={"path": "artifacts/report.md"})
        assert again.json()["token"] == token, "同 (sid, path) 幂等复用同 token"
        url = f"{server_url}/share/{token}"

        # ① 无 cookie：裸 httpx（不带 token/admin 头、不带会话 cookie）可见产物
        async with httpx.AsyncClient(base_url=server_url, timeout=10) as anon:
            resp = await anon.get(url)
            assert resp.status_code == 200, resp.text
            assert "text/html" in resp.headers["content-type"]
            assert marker in resp.text
            assert resp.headers.get("content-security-policy") == "sandbox"

            # ② 无 cookie 的真实浏览器（全新上下文，零登录态）可见渲染后的产物
            if _chromium_ready():
                from playwright.async_api import async_playwright
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch()
                    try:
                        ctx = await browser.new_context()          # 不注入任何 cookie
                        page = await ctx.new_page()
                        resp_pw = await page.goto(url)
                        assert resp_pw is not None and resp_pw.status == 200
                        await page.wait_for_selector("h1")
                        assert (await page.inner_text("h1")) == "分享报告"
                        assert marker in await page.inner_text("body")
                        await _shot(page, "flow3-share-public")

                        # ③ 撤销（删除 shares 行即吊销——share.py 模块契约）
                        with db_mod.conn() as c:
                            c.execute("DELETE FROM shares WHERE token=?", (token,))
                        resp_pw = await page.goto(url)
                        assert resp_pw is not None and resp_pw.status == 404
                    finally:
                        await browser.close()
            else:
                _downgrade("flow3")
                with db_mod.conn() as c:
                    c.execute("DELETE FROM shares WHERE token=?", (token,))

            resp = await anon.get(url)
            assert resp.status_code == 404, "吊销后链接必须失效"
            # 带登录态也一样失效（吊销不是「只对匿名隐藏」）
            assert (await client.get(url)).status_code == 404
    finally:
        CONFIG.share.base_url = old_base
