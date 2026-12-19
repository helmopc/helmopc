"""会话详情加载失败的错误态（LB-013 对赌）：GET /api/sessions/{sid} 失败时页面须呈现
「加载失败：<原因>」+ 重试，而不是把失败伪装成空会话（聊天流空白 +「还没有产物」）。

stores/sessions.ts openSession 先清空状态再 await api() 且无 catch：此前 500 只剩一条
未处理的 Promise 拒绝进 console，页面看着像个没有消息的新会话——与其余页面
「加载失败：…」口径不一致。用例对 500 与断网两种失败注入断言：错误态可见、空态
文案与输入框不出现、无未处理拒绝；撤掉注入点「重试」须恢复会话；否定路径：正常
加载不得出现错误态（把 openSession 成功路径改坏 → 本用例红）。
"""
from __future__ import annotations

import json
import re
import time

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

ERROR_SEL = ".session-load-error"
INJECTED = "注入的服务端故障（LB-013 对赌）"


async def _fail_500(route):
    await route.fulfill(status=500, content_type="application/json",
                        body=json.dumps({"error": INJECTED}, ensure_ascii=False))


async def _abort(route):
    await route.abort("failed")


async def _open_with_failure(page, server_url: str, sid: str, mode: str) -> None:
    """带故障注入打开应用；init script 让首载经 localStorage 恢复到该会话。"""
    detail_re = re.compile(rf"{re.escape(server_url)}/api/sessions/{re.escape(sid)}$")
    await page.route(detail_re, _fail_500 if mode == "http500" else _abort)
    await page.goto(server_url)


async def test_browser_session_detail_load_failure_shows_error_not_empty(
        server_url, logged_context, client):
    from playwright.async_api import async_playwright

    title = f"sub-session-ui-load-error-{int(time.time() * 1000)}"
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    sid = next(s["id"] for s in (await client.get("/api/sessions")).json()["sessions"]
               if s["title"] == title)   # 响应形状不假设：按唯一标题回查

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await page.add_init_script(
                f"localStorage.setItem('helmopc_sid', {json.dumps(sid)});")

            async def _assert_error_state(expect_reason: str) -> None:
                box = page.locator(ERROR_SEL)
                await box.wait_for(state="visible")
                text = (await box.inner_text()).strip()
                assert "加载失败" in text, f"错误态缺「加载失败」口径：{text!r}"
                assert expect_reason in text, f"错误态未带原因（期望含 {expect_reason!r}）：{text!r}"
                # 失败不得伪装成空会话：空态文案与输入框都不该出现
                assert await page.get_by_text("还没有产物").count() == 0, "加载失败却显示「还没有产物」"
                assert await page.locator("textarea.cinput").count() == 0, "加载失败却渲染了空会话的输入框"
                # openSession 的拒绝须被消化（不再只是未处理的 Promise 拒绝）
                assert page_errors == [], f"未处理的页面异常：{page_errors}"

            for mode, reason in (("http500", INJECTED), ("aborted", "Failed to fetch")):
                page_errors.clear()
                await _open_with_failure(page, server_url, sid, mode)
                await _assert_error_state(reason)
                detail_re = re.compile(rf"{re.escape(server_url)}/api/sessions/{re.escape(sid)}$")
                await page.unroute(detail_re)                    # 故障恢复 → 点「重试」
                await page.get_by_role("button", name="重试").click()
                await page.wait_for_selector("textarea.cinput")  # 会话体回来了
                assert await page.locator(ERROR_SEL).count() == 0, "重试成功后错误态未撤"
                assert await page.get_by_text("加载失败").count() == 0, "重试成功后仍有「加载失败」"

            # 否定路径：不注入故障的正常加载（刷新 = 收藏/恢复的日常入口）不得出现错误态
            page_errors.clear()
            await page.reload()
            await page.wait_for_selector("textarea.cinput")
            assert await page.locator(ERROR_SEL).count() == 0, "正常加载却出现错误态"
            assert await page.get_by_text("加载失败").count() == 0, "正常加载却有「加载失败」文案"
            assert page_errors == [], f"正常加载的未处理异常：{page_errors}"
        finally:
            await browser.close()
