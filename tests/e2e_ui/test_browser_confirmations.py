"""首页「待确认」记账（v0.9.13）浏览器端到端对赌。

契约（work/confirm-ledger-spec.md §3/§4）：
- 假引擎回一段末尾带【等待用户裁决】的回复 → engine._finish 入账 → 首页缺省模板第一个 widget「待确认」
  按会话分组显示条目；rail 首页按钮出红点；会话头出「待确认 N」徽标
- 写草稿 → 刷新后草稿仍在（PATCH 落服务端）→「回复并发送」→ 条目从待回复消失、账本标「首页回复」，
  会话里出现【裁决答复】用户消息
- 会话内直接回话 → 该会话待确认条目标「会话内回复」（账本页可见）
- 两条草稿 →「统一发送」→ 同会话合并一条消息（含「共 2 项」），两条都标「首页回复」
- 账本页 #/confirmations：待回复 / 已回复 计数、?sid= 过滤；首页与账本页三视口零横溢、无 pageerror
撤掉入账 → 「首页出现条目」红；撤掉草稿落库 → 「刷新后仍在」红；撤掉统一发送合并 → 「共 2 项」红。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None
BLOCK_S1 = "三件事做完了。\n\n【等待用户裁决】\n1. **是否发版**：现在发还是等 CI？\n2. 预算上限多少？\n3. 是否通知团队？"
BLOCK_S2 = "报告已出。\n\n【等待用户裁决】\n1. 要不要顺手把官网也更新？"


async def _shot(page, name: str) -> None:
    if SHOT_DIR:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOT_DIR / f"confirm-{name}.png"), full_page=True)


async def _overflow(page) -> int:
    return await page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


async def _reset_state() -> None:
    from helmopc_webui import db as db_mod
    with db_mod.conn() as c:
        for k in db_mod.kv_get_prefix(c, "home_layout:"):
            db_mod.kv_del(c, k)
        c.execute("DELETE FROM confirmations")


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


async def _session_with_block(client, ws_root, title: str, reply: str) -> str:
    """建会话 + 让假引擎回一段带标记块的回复（真走 engine._finish 入账链路）。"""
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    (ws_root / sid / ".fake").mkdir(parents=True, exist_ok=True)
    (ws_root / sid / ".fake" / "reply").write_text(reply, encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid}/messages", json={"text": "跑一下", "mode": "background"})
    assert r.status_code == 200, r.text
    t = await _wait_turn(client, sid, r.json()["turn"]["id"])
    assert t["status"] == "done", t
    return sid


async def test_browser_confirmations_home_widget_draft_send_batch_and_ledger(server_url, logged_context, client, ws_root):
    from playwright.async_api import async_playwright

    await _reset_state()
    s1 = await _session_with_block(client, ws_root, "confirm-e2e-会话一", BLOCK_S1)
    s2 = await _session_with_block(client, ws_root, "confirm-e2e-会话二", BLOCK_S2)
    d = (await client.get("/api/confirmations?status=pending")).json()
    assert d["pending_count"] == 4, d                                   # 入账：3 + 1

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await page.goto(f"{server_url}/", wait_until="domcontentloaded")
            await page.wait_for_selector("aside.right-panel, .welcome, .session-view", timeout=15000)

            # ---- 会话头徽标：打开会话一 → 「待确认 3」
            await page.get_by_text("confirm-e2e-会话一", exact=True).first.click()
            await page.wait_for_selector("[data-testid=confirm-badge]")
            assert "3" in await page.locator("[data-testid=confirm-badge]").inner_text()

            # ---- rail 首页红点 + 首页 widget 按会话分组
            home_btn = page.locator(".icon-rail .rail-btn[title*='首页']")
            assert await home_btn.locator(".rail-dot").count() == 1, "有待确认时 rail 首页应有红点"
            await home_btn.click()
            await page.wait_for_function("location.hash === '#/home'")
            widget = page.locator(".home-grid section.widget", has_text="待确认").first
            await widget.wait_for(state="visible")
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 4")
            assert await widget.locator(".cf-group").count() == 2                 # 两个会话各一组
            g1 = widget.locator(".cf-group").filter(has_text="confirm-e2e-会话一")
            g2 = widget.locator(".cf-group").filter(has_text="confirm-e2e-会话二")
            assert await g1.locator(".cf-item").count() == 3 and await g2.locator(".cf-item").count() == 1
            assert "**" not in await g1.locator(".cf-q").first.inner_text() and "是否发版" in await g1.locator(".cf-q").first.inner_text()  # 强调符已去
            assert await page.locator(".icon-rail .rail-btn[title*='首页'] .rail-dot").count() == 1
            await _shot(page, "home-pending")

            # ---- 草稿落库：写草稿 → 刷新 → 仍在
            first_item = widget.locator(".cf-item").filter(has_text="是否发版")
            await first_item.locator("textarea.cf-draft").fill("现在就发")
            await page.wait_for_timeout(900)                                    # 防抖 600ms 后 PATCH
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_function("location.hash === '#/home'")
            w2 = page.locator(".home-grid section.widget", has_text="待确认").first
            await w2.wait_for(state="visible")
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 4")
            assert await w2.locator(".cf-item").filter(has_text="是否发版").locator("textarea.cf-draft").input_value() == "现在就发"

            # ---- 逐项「回复并发送」→ 条目消失、账本标首页回复、会话里出现裁决答复消息
            await w2.locator(".cf-item").filter(has_text="是否发版").locator("button", has_text="回复并发送").click()
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 3")
            items = (await client.get("/api/confirmations?status=all")).json()["items"]
            done = [x for x in items if x["status"] == "replied"]
            assert len(done) == 1 and done[0]["via"] == "home" and done[0]["reply"] == "现在就发", done
            turns = (await client.get(f"/api/sessions/{s1}")).json()["turns"]
            new_tid = done[0]["reply_turn_id"]
            assert any(t["id"] == new_tid for t in turns), "首页回复应在会话一里产生新 turn"
            assert not any(x["status"] == "pending" and "是否发版" in x["question"] for x in items)

            # ---- 会话内回话 → 该会话待确认标「会话内回复」
            r = await client.post(f"/api/sessions/{s2}/messages", json={"text": "官网先不动", "mode": "background"})
            assert r.json()["confirmations_replied"] == 1
            await _wait_turn(client, s2, r.json()["turn"]["id"])

            # ---- 统一发送：会话一剩下两条写草稿 → 一条合并消息（会话内的回复走的是 API，首页靠轮询/刷新跟上）
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_function("location.hash === '#/home'")
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 2")
            w3 = page.locator(".home-grid section.widget", has_text="待确认").first
            assert await w3.locator(".cf-item").count() == 2                          # 只剩会话一的两条
            await w3.locator(".cf-item").filter(has_text="预算上限").locator("textarea.cf-draft").fill("500 以内")
            await w3.locator(".cf-item").filter(has_text="通知团队").locator("textarea.cf-draft").fill("先不通知")
            await page.wait_for_timeout(900)
            batch_btn = w3.locator("button", has_text="统一发送")
            assert "2 项草稿" in await batch_btn.inner_text()
            await batch_btn.click()
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 0")
            items = (await client.get("/api/confirmations?status=all")).json()["items"]
            by_status = {}
            for x in items:
                by_status[x["status"]] = by_status.get(x["status"], 0) + 1
            assert by_status == {"replied": 4}, by_status
            via_session = [x for x in items if x["via"] == "session"]
            assert len(via_session) == 1 and via_session[0]["reply"] == "官网先不动" and via_session[0]["session_id"] == s2
            batch_turns = {x["reply_turn_id"] for x in items if x["via"] == "home" and x["session_id"] == s1 and x["reply"] in ("500 以内", "先不通知")}
            assert len(batch_turns) == 1, batch_turns                                 # 同会话合并一条
            await page.wait_for_function("document.querySelector('.icon-rail .rail-btn[title*=\"首页\"] .rail-dot') === null")
            await _shot(page, "home-after")

            # ---- 账本页：已回复 4 条、来源徽标、按会话过滤
            await page.evaluate("location.hash = '#/confirmations'")
            await page.wait_for_selector(".cf-page")
            await page.locator(".cf-tab", has_text="已回复").click()
            await page.wait_for_function("document.querySelectorAll('.cf-ledger .cf-item').length === 4")
            assert await page.locator(".cf-via.home").count() == 3
            assert await page.locator(".cf-via.session").count() == 1
            assert "首页回复" in await page.locator(".cf-via.home").first.inner_text()
            assert "会话内回复" in await page.locator(".cf-via.session").first.inner_text()
            assert "共" not in await page.locator(".cf-reply-text").first.inner_text()  # 记的是用户写的答复，不是合并消息
            await page.evaluate(f"location.hash = '#/confirmations?sid={s2}'")
            await page.wait_for_function("document.querySelectorAll('.cf-ledger .cf-item').length === 1")
            assert "待回复 0" in await page.locator(".cf-tab", has_text="待回复").inner_text()
            await _shot(page, "ledger")

            # ---- 三视口零横溢（账本页 + 首页）
            for vw in (390, 768, 1440):
                await page.set_viewport_size({"width": vw, "height": 900})
                await page.wait_for_timeout(250)
                o = await _overflow(page)
                assert o <= 0, f"账本页 {vw}px 横向溢出 {o}px"
            await page.evaluate("location.hash = '#/home'")
            await page.wait_for_selector(".home-grid .widget")
            for vw in (390, 768, 1440):
                await page.set_viewport_size({"width": vw, "height": 900})
                await page.wait_for_timeout(250)
                o = await _overflow(page)
                assert o <= 0, f"首页 {vw}px 横向溢出 {o}px"
            assert not page_errors, page_errors[:3]
        finally:
            await browser.close()


async def test_browser_confirmations_category_filter(server_url, logged_context, client, ws_root):
    """分类过滤（用户 12-20：「只看代码分类下的会话」）：widget 属性 category=代码 → 只显示该分类会话的条目，
    头部标「已按分类过滤，全部 N」；账本页分类下拉同样生效。"""
    from playwright.async_api import async_playwright

    await _reset_state()
    s1 = await _session_with_block(client, ws_root, "confirm-e2e-代码会话", BLOCK_S1)
    s2 = await _session_with_block(client, ws_root, "confirm-e2e-无分类会话", BLOCK_S2)
    r = await client.post("/api/categories", json={"name": "代码"})
    if r.status_code == 409:                                   # 共享库里已存在（另一用例建的）
        cid = next(c["id"] for c in (await client.get("/api/categories")).json()["categories"] if c["name"] == "代码")
    else:
        assert r.status_code == 200, r.text
        cid = r.json()["category"]["id"]
    assert (await client.patch(f"/api/sessions/{s1}", json={"category_id": cid})).status_code == 200
    assert (await client.get("/api/confirmations", params={"category": cid})).json()["pending_count"] == 3

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.goto(f"{server_url}/#/home", wait_until="domcontentloaded")
            await page.wait_for_selector(".home-grid .widget")
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 4")
            # 编辑态 → 待确认 ⚙ 属性 → 只看分类=代码 → 保存
            await page.locator(".home-tools button", has_text="编辑").first.click()
            widget = page.locator(".home-grid section.widget", has_text="待确认").first
            await widget.locator(".widget-btn[title='属性']").click()
            await widget.locator(".widget-props select").select_option(value=str(cid))
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 3")
            txt = await widget.locator(".cf-count").inner_text()
            assert "待回复 3 项" in txt and "已按分类过滤，全部 4" in txt, txt
            assert await widget.locator(".cf-group").count() == 1
            await page.locator(".home-tools button", has_text="保存布局").first.click()
            await page.wait_for_function("document.querySelector('.home-dirty') === null")
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_function("document.querySelectorAll('.cf-widget .cf-item').length === 3")   # 刷新后过滤仍在（随布局保存）
            # 账本页：分类下拉
            await page.evaluate("location.hash = '#/confirmations'")
            await page.wait_for_selector(".cf-page")
            await page.locator("select.cf-cat").select_option(value=str(cid))
            await page.wait_for_function("document.querySelectorAll('.cf-ledger .cf-item').length === 3")
            assert "待回复 3" in await page.locator(".cf-tab", has_text="待回复").inner_text()
            await page.locator("select.cf-cat").select_option(value="0")
            await page.wait_for_function("document.querySelectorAll('.cf-ledger .cf-item').length === 4")
        finally:
            await browser.close()
