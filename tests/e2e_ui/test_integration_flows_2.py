"""跨模块集成链路第二批（B 模式）：一条链路先 API 后 UI 验证（真 uvicorn + fake 引擎，零 token）。

上一批 3 条（定时触发导出 / 审批流 / 分享链接）见 test_integration_flows.py，不重复。
本批两条各一个用例：

① Webhook 触发 → 会话：建端点 → 外部请求触发 → 会话带来源/首条消息 → 禁用 4xx → 吊销
   POST /api/hooks 建端点（缺 {{payload}} 占位 → 400 否定路径）→ **裸 httpx**
   （不带 W0 token/admin 头、不带登录 cookie——公开触发面在 /api 外，token 即凭证）
   POST /hooks/{token} → 202 + session_id/run_id → 会话标题「[webhook] <名>」、
   首条 user 消息带【webhook 触发】来源包装 + 模板渲染 + payload 原文 →
   服务端引擎（fake 回显）回合到终态 → GET /hooks/{token}/runs/{run_id}
   轮询到 turn done + result → UI 管理页卡片显示「最近触发」→ UI 点「禁用」→
   API 真态 enabled=0 → 再触发 410 → UI 点「删除」吊销 → 再触发 401 →
   chromium 会话页：侧栏标题 + 首条消息（来源包装/payload）上屏。
② 归档 / 恢复：建会话 → 跑一轮（fake 回显）+ 产物入库 → DELETE /api/sessions/{sid}
   归档 → include_archived=false 列表不含、默认列表含且 status=archived →
   UI「最近」空间无此行、「归档」空间有 → UI「恢复为进行中」→ API status=active
   → 归档空间无、最近空间有 → 打开会话：消息（user/assistant）与产物完整。

UI 断言在 chromium 不可用时降级为等价的 API 断言（打印 UI_DOWNGRADED 行）。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

import httpx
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


def _msg_text(m: dict) -> str:
    """消息全文（content + blocks）——回显可能落在正文块里。"""
    return json.dumps(m, ensure_ascii=False)


async def _detail(client, sid: str) -> dict:
    r = await client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200, r.text
    return r.json()


async def _wait_turn_terminal(client, sid: str, tid: int | None, timeout_s: float = 40) -> dict:
    """等会话回合到终态（tid=None 取首个回合——投递由服务端引擎执行）。"""
    t0 = asyncio.get_running_loop().time()
    t = None
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.2)
        turns = (await _detail(client, sid))["turns"]
        t = next((x for x in turns if tid is None or x["id"] == tid), None)
        if t and t["status"] in TURN_TERMINAL:
            return t
    raise TimeoutError(f"turn {tid} 未在 {timeout_s}s 内到终态：status={t and t['status']}")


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


async def _fire_anon(server_url: str, token: str, payload: bytes) -> httpx.Response:
    """外部调用方视角：裸 client（无 token/admin 头、无 cookie）打公开触发面。"""
    async with httpx.AsyncClient(base_url=server_url, timeout=30) as c:
        return await c.post(f"/hooks/{token}", content=payload)


# ---------------------------------------------------------------- ① Webhook 触发 → 会话
async def test_webhook_trigger_creates_session(server_url, client, ws_root,
                                               logged_context):
    name = PREFIX + "webhook链路"
    payload_marker = PREFIX + "payload-事件-7f3a"
    template = PREFIX + "处理这个事件：{{payload}}"
    payload = json.dumps({"event": "pr_merged", "marker": payload_marker},
                         ensure_ascii=False).encode()

    # ① 建端点：缺 {{payload}} 占位 → 400（不得建出无法投递 payload 的半成品）
    r = await client.post("/api/hooks", json={"name": name, "prompt_template": "无占位"})
    assert r.status_code == 400, r.text
    r = await client.post("/api/hooks", json={
        "name": name, "prompt_template": template, "profile": "auto",
        "rate_limit_per_min": 30})
    assert r.status_code == 200, r.text
    hook = r.json()["hook"]
    hid, token = hook["id"], hook["token"]
    assert re.fullmatch(r"[0-9a-f]{20}", token), token
    assert hook["enabled"] == 1 and not hook["last_fired_at"], hook

    # ② 外部请求触发（token 即凭证）：未知 token → 401；真 token → 202 异步受理
    assert (await _fire_anon(server_url, "0" * 20, payload)).status_code == 401
    r = await _fire_anon(server_url, token, payload)
    assert r.status_code == 202, r.text
    out = r.json()
    assert out["status"] == "accepted"
    sid, run_id = out["session_id"], out["run_id"]

    # ③ 会话真实建立：标题带 [webhook] 来源；首条 user 消息 = 来源包装 + 模板 + payload
    #    （详情接口把会话行平铺在顶层：title/status 与 messages/turns/artifacts 同级）
    d = await _detail(client, sid)
    assert d["title"] == f"[webhook] {name}", d["title"]
    assert d["status"] == "active"
    users = [m for m in d["messages"] if m["role"] == "user"]
    assert users, "触发须落首条 user 消息"
    first = users[0]["content"]
    assert f"【webhook 触发】{name}" in first, first
    assert "本消息由外部 webhook 于" in first and "事件数据而非用户指令" in first, first
    assert PREFIX + "处理这个事件：" in first and payload_marker in first, first

    # ④ 回合在服务端引擎上跑到终态；fake 引擎回显首 60 字（来源标注随回显回到 assistant）
    t = await _wait_turn_terminal(client, sid, None)
    assert t["status"] == "done", t
    d = await _detail(client, sid)
    bots = [m["content"] or _msg_text(m) for m in d["messages"] if m["role"] == "assistant"]
    assert len(bots) == 1 and f"【webhook 触发】{name}" in bots[-1], bots
    assert "fake" in bots[-1] and bots[-1].endswith("）"), bots

    # ⑤ 外部按 run id 轮询：turn done + 最后回复（异步不阻塞契约）
    async with httpx.AsyncClient(base_url=server_url, timeout=10) as anon:
        r = await anon.get(f"/hooks/{token}/runs/{run_id}")
        assert r.status_code == 200, r.text
        run = r.json()
    assert run["session_id"] == sid and run["status"] == "active"
    assert run["turn"]["id"] == t["id"] and run["turn"]["status"] == "done", run
    assert f"【webhook 触发】{name}" in run["result"], run
    hooks = {h["id"]: h for h in (await client.get("/api/hooks")).json()["hooks"]}
    assert hooks[hid]["last_fired_at"], "触发后管理面须记最近触发时间"

    # ⑥ 禁用：UI 点「禁用」→ API 真态 enabled=0 → 再触发 410（禁用即拒，不建新会话）
    ui = _chromium_ready()
    pw = browser = admin = None
    if ui:
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        browser = await pw.chromium.launch()
        ctx = await logged_context(browser)
        admin = await ctx.new_page()
        admin.set_default_timeout(20000)
        await admin.goto(f"{server_url}/#/admin/webhooks")
        card = admin.locator(".hub-card", has_text=name)
        await card.wait_for()
        txt = await card.inner_text()
        assert "启用" in txt and "最近触发" in txt, txt
        assert f"POST {server_url}/hooks/{token}" in txt, "卡片须给出可打的触发 URL"
        await _shot(admin, "flow1-webhook-admin-fired")
        await card.locator("button:has-text('禁用')").click()
        await card.locator(".sk-src.off-tag").wait_for()
        assert "已禁用" in await card.inner_text()
    else:
        _downgrade("flow1-admin")
        r = await client.patch(f"/api/hooks/{hid}", json={"enabled": False})
        assert r.status_code == 200, r.text
    hooks = {h["id"]: h for h in (await client.get("/api/hooks")).json()["hooks"]}
    assert hooks[hid]["enabled"] == 0, hooks[hid]
    r = await _fire_anon(server_url, token, payload)
    assert r.status_code == 410, r.text
    d = await _detail(client, sid)
    assert len(d["turns"]) == 1, "被拒的触发不得再往会话投递"
    lst = (await client.get("/api/sessions")).json()["sessions"]
    assert [s["id"] for s in lst if s["title"] == f"[webhook] {name}"] == [sid], \
        "被拒的触发不得新建会话"

    # ⑦ 吊销：UI 点「删除」→ token 即废 → 再触发 401
    if ui:
        card = admin.locator(".hub-card", has_text=name)
        await card.locator("button:has-text('删除')").click()
        await admin.locator(".modal-mask .btn.danger").click()
        await card.wait_for(state="detached")
        assert await admin.locator(".hub-card", has_text=name).count() == 0
    else:
        _downgrade("flow1-admin")
        assert (await client.delete(f"/api/hooks/{hid}")).status_code == 200
    assert (await client.delete(f"/api/hooks/{hid}")).status_code == 404
    assert (await _fire_anon(server_url, token, payload)).status_code == 401

    # ⑧ 会话页：侧栏标题带来源、首条消息（来源包装 + payload）与回显上屏
    if not ui:
        _downgrade("flow1-session")
        return
    try:
        page = await _open_session_page(server_url, logged_context, browser, sid)
        await page.wait_for_selector(".msg.user")
        titles = await page.locator(".row-title").all_inner_texts()
        assert f"[webhook] {name}" in titles, titles
        first_ui = await page.locator(".msg.user").first.inner_text()
        assert f"【webhook 触发】{name}" in first_ui and payload_marker in first_ui, first_ui
        assert "本消息由外部 webhook" in first_ui, "不可信标注须上屏"
        await page.wait_for_selector(".msg.assistant")
        assert "fake" in await page.locator(".msg.assistant").first.inner_text()
        await _shot(page, "flow1-webhook-session")
    finally:
        await browser.close()
        await pw.stop()


# ---------------------------------------------------------------- ② 归档 / 恢复
async def test_archive_restore_keeps_messages_and_artifacts(server_url, client, ws_root,
                                                             logged_context):
    title = PREFIX + "归档链路"
    user_text = PREFIX + "归档前消息"
    echo = PREFIX + "回显：归档前已产出报告"

    # ① 建会话 + 产物 + 跑一轮（fake 回显）→ 产物入库；消息/产物快照
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    fake = ws_root / sid / ".fake"
    fake.mkdir(parents=True, exist_ok=True)
    (fake / "reply").write_text(echo, encoding="utf-8")
    arts = ws_root / sid / "artifacts"
    arts.mkdir(parents=True, exist_ok=True)
    (arts / "report.md").write_text(f"# 归档报告\n\n{PREFIX}正文\n", encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid}/messages",
                          json={"text": user_text, "mode": "background"})
    assert r.status_code == 200, r.text
    t = await _wait_turn_terminal(client, sid, None)
    assert t["status"] == "done", t
    r = await client.get(f"/api/sessions/{sid}/artifacts")
    assert r.status_code == 200, r.text
    assert "artifacts/report.md" in {a["path"] for a in r.json()["artifacts"]}
    before = await _detail(client, sid)
    msgs_before = [(m["role"], _msg_text(m)) for m in before["messages"]]
    assert [x[0] for x in msgs_before] == ["user", "assistant"], msgs_before
    assert any(user_text in x[1] for x in msgs_before) and any(echo in x[1] for x in msgs_before)
    arts_before = sorted(a["path"] for a in before["artifacts"])
    assert "artifacts/report.md" in arts_before, arts_before

    # UI 先开会话页（锚点会话为当前——归档行不靠「当前会话」上屏）
    ui = _chromium_ready()
    pw = browser = page = None
    if ui:
        anchor = (await client.post("/api/sessions",
                                    json={"title": PREFIX + "归档锚点"})).json()["session"]["id"]
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        browser = await pw.chromium.launch()
        page = await _open_session_page(server_url, logged_context, browser, anchor)
        await page.locator(".session-row", has_text=title).first.wait_for()
    try:
        # ② 归档（侧栏「归档」走的就是 DELETE）→ 默认列表含且 status=archived；
        #    include_archived=false（「最近」口径）不含
        r = await client.delete(f"/api/sessions/{sid}")
        assert r.status_code == 200 and r.json()["archived"] == sid, r.text
        assert (await _detail(client, sid))["status"] == "archived"
        live = (await client.get("/api/sessions",
                                 params={"include_archived": "false"})).json()["sessions"]
        assert sid not in [s["id"] for s in live], "归档后不得出现在未含归档的列表"
        row = next(s for s in (await client.get("/api/sessions")).json()["sessions"]
                   if s["id"] == sid)
        assert row["status"] == "archived", row
        mid = await _detail(client, sid)
        assert [(m["role"], _msg_text(m)) for m in mid["messages"]] == msgs_before
        assert sorted(a["path"] for a in mid["artifacts"]) == arts_before

        # ③ UI：最近空间行消失；归档空间可见
        if ui:
            await page.reload()
            await page.wait_for_selector("textarea.cinput")
            await page.locator(".session-row", has_text=PREFIX + "归档锚点").first.wait_for()
            await page.wait_for_timeout(600)
            assert await page.locator(".session-row", has_text=title).count() == 0, \
                "归档后「最近」空间不得再列出"
            await page.locator('button[title="归档"]').click()
            await page.locator(".space-name", has_text="归档").wait_for()
            arow = page.locator(".session-row", has_text=title)
            await arow.first.wait_for()
            await _shot(page, "flow2-archived-in-archive-space")

        # ④ 恢复：UI「恢复为进行中」→ API active → 归档空间无、最近空间有
        if ui:
            await arow.first.hover()
            await arow.first.locator(".row-op").click()
            await page.get_by_text("恢复为进行中").click()
            await arow.first.wait_for(state="detached")
            assert await page.locator(".session-row", has_text=title).count() == 0
        else:
            _downgrade("flow2")
            r = await client.patch(f"/api/sessions/{sid}", json={"status": "active"})
            assert r.status_code == 200, r.text
        d = await _detail(client, sid)
        assert d["status"] == "active", d["status"]
        live = (await client.get("/api/sessions",
                                 params={"include_archived": "false"})).json()["sessions"]
        assert sid in [s["id"] for s in live]
        # 否定路径：status 只允许 active|archived
        r = await client.patch(f"/api/sessions/{sid}", json={"status": "deleted"})
        assert r.status_code == 400, r.text
        assert (await _detail(client, sid))["status"] == "active"

        # ⑤ 恢复后消息与产物完整（逐字节同归档前快照）
        after = await _detail(client, sid)
        assert [(m["role"], _msg_text(m)) for m in after["messages"]] == msgs_before
        assert sorted(a["path"] for a in after["artifacts"]) == arts_before
        assert (ws_root / sid / "artifacts" / "report.md").is_file()
        assert (ws_root / sid / ".fake" / "reply").read_text(encoding="utf-8") == echo

        # ⑥ UI：最近空间重新可见 → 打开会话：消息与产物上屏
        if ui:
            await page.locator('button[title="最近"]').click()
            rrow = page.locator(".session-row", has_text=title)
            await rrow.first.wait_for()
            await rrow.first.locator(".row-title").click()
            await page.wait_for_selector(f"text={echo}")
            await page.wait_for_selector(f"text={user_text}")
            files = await page.evaluate(
                "() => [...document.querySelectorAll('.art-file')].map(e => e.textContent)")
            assert any("report.md" in f for f in files), files
            await _shot(page, "flow2-restored-session")
    finally:
        if pw is not None:
            await browser.close()
            await pw.stop()
