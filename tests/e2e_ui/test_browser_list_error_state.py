"""会话列表接口失败的错误态（LB-027 对赌）+ 台账页加载态（LB-020 对赌）。

LB-027：stores/sessions.ts loadSessions 对 GET /api/sessions 失败无 catch——500 只剩一条
未处理的 Promise 拒绝进 console，侧栏按 sessions=[] 渲染「这个空间还没有任务 / 累计 0
tokens」，与真空态无法区分；createSession 建成后 await loadSessions() 抛出，把已成功的
创建一并拖死（欢迎页「新建任务」只弹 toast 不进会话）。修：loadSessions 非 401 失败置
listError（侧栏红字「会话列表加载失败：…」+ 重试，成功后清除；401 匿名态静默交登录门），
错误已承载不再向上抛。
LB-020：admin ActivityTab 首载/换过滤期间 rows 为空即渲染「（该过滤下无记录）」。修：
loading 态——请求未返回显示「加载中…」，错误态口径不动。
否定路径：不注入故障时空态文案正常、不出现「加载失败/加载中」。撤掉修复本用例红
（未修复构建同一用例：错误态/加载态选择器等待超时）。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

INJECTED = "注入的列表接口故障（LB-027 对赌）"
LIST_ERROR_SEL = ".sidebar-list-error"
ACTIVITY_LOADING_SEL = "[data-testid=activity-loading]"
EMPTY_ACTIVITY = "（该过滤下无记录）"
# 设了才落截图（人工走查/修前修后对照用；默认零副作用）
SHOT_DIR = os.environ.get("HELMOPC_E2E_SHOT_DIR", "")


async def _shot(page, name: str) -> None:
    if not SHOT_DIR:
        return
    Path(SHOT_DIR).mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(Path(SHOT_DIR) / f"{name}.png"), full_page=True)


async def test_browser_sidebar_list_error_not_empty_and_retry_recovers(
        server_url, logged_context, client):
    from playwright.async_api import async_playwright

    title = f"sub-list-error-{int(time.time() * 1000)}"
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    before_ids = {s["id"] for s in (await client.get("/api/sessions")).json()["sessions"]}

    list_re = re.compile(rf"{re.escape(server_url)}/api/sessions$")
    # GET /api/sessions → 500（建会话的 POST 放行，创建必须成功）；直到「重试」被点
    # （armed）才放行。App 的 10s 轮询/回焦 resync 也会调 loadSessions：若靠 unroute
    # 恢复，轮询可能先于点击自愈、按钮随即卸载（全量并发下实测 click 报 detached 超时），
    # 所以恢复只能由这次点击触发——页面侧 capture 监听先于 React 的 onClick 回传信号。
    armed: list[str] = []

    async def _list_500(route):
        if not armed:
            await asyncio.sleep(0.05)     # 给「已点重试」回传留余量，点击后紧跟的 GET 不误判
        if route.request.method != "GET" or armed:
            await route.continue_()
            return
        await route.fulfill(status=500, content_type="application/json",
                            body=json.dumps({"error": INJECTED}, ensure_ascii=False))

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await page.expose_function("__armHeal", lambda v: armed.append(v))
            await page.add_init_script(
                "document.addEventListener('click', e => {"
                " if (e.target.closest && e.target.closest('.sidebar-list-error button'))"
                " window.__armHeal('retry'); }, true);")

            # 首载即 500：侧栏须红字「会话列表加载失败：<原因>」+ 重试，不得伪装空态
            await page.route(list_re, _list_500)
            await page.goto(server_url)
            await page.wait_for_load_state("networkidle")
            await _shot(page, "sidebar-P5-list-error")
            box = page.locator(LIST_ERROR_SEL)
            await box.wait_for(state="visible")
            text = (await box.inner_text()).strip()
            assert "会话列表加载失败" in text, f"错误态缺「会话列表加载失败」口径：{text!r}"
            assert INJECTED in text, f"错误态未带原因（期望含 {INJECTED!r}）：{text!r}"
            assert await page.get_by_text("这个空间还没有任务").count() == 0, "列表失败却显示空态文案"
            assert await page.get_by_text("没有归档任务").count() == 0, "列表失败却显示归档空态文案"
            # loadSessions 的拒绝须被消化（不再只是未处理的 Promise 拒绝）
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # 欢迎页「新建任务」：POST 成功 + 随后列表刷新 500 → 仍须进入新会话
            await page.get_by_role("button", name="新建任务").click()
            await page.wait_for_selector("textarea.cinput")
            await _shot(page, "sidebar-P5-quicknew-entered")
            after = (await client.get("/api/sessions")).json()["sessions"]
            new_ids = {s["id"] for s in after} - before_ids
            assert len(new_ids) == 1, f"「新建任务」应恰好建 1 个会话，实际新增 {len(new_ids)}"
            new_sid = next(iter(new_ids))
            assert await page.evaluate("localStorage.getItem('helmopc_sid')") == new_sid, \
                "进入的不是刚建的会话"
            assert await page.locator(LIST_ERROR_SEL).count() == 1, "列表仍失败时错误态应保留"
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # 点「重试」即恢复（恢复只由这次点击触发）：错误态撤、真会话行回来
            await page.locator(LIST_ERROR_SEL).get_by_role("button", name="重试").click()
            await page.locator(".sidebar .row-title", has_text=title).first.wait_for()
            assert armed == ["retry"], "「重试」点击未触发列表重拉"
            await _shot(page, "sidebar-P5-list-error-recovered")
            assert await page.locator(LIST_ERROR_SEL).count() == 0, "重试成功后错误态未撤"
            assert await page.get_by_text("会话列表加载失败").count() == 0, "重试成功后仍有错误文案"

            # 否定路径：不注入故障的正常加载不得出现错误态/空态（库里已有会话）
            page_errors.clear()
            await page.reload()
            await page.wait_for_load_state("networkidle")
            await page.wait_for_selector("textarea.cinput")   # 恢复上次会话
            assert await page.locator(LIST_ERROR_SEL).count() == 0, "正常加载却出现错误态"
            assert await page.get_by_text("加载失败").count() == 0, "正常加载却有「加载失败」文案"
            assert await page.get_by_text("这个空间还没有任务").count() == 0, "有会话却显示空态"
            assert page_errors == [], f"正常加载的未处理异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_activity_tab_shows_loading_not_empty(server_url, logged_context):
    """/api/activity 挂起（route 持续不回）→ 「加载中…」而非空态行；放行后真空态才出空态行。"""
    from playwright.async_api import async_playwright

    act_re = re.compile(rf"{re.escape(server_url)}/api/activity\?")
    pending: list = []

    async def _hang(route):
        pending.append(route)          # 不 fulfill/continue → 请求挂起

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            await page.route(act_re, _hang)
            await page.goto(server_url + "/#/admin/activity")
            await page.wait_for_timeout(1500)                 # 给未修复构建留出渲染空态行的时间（修前截图）
            await _shot(page, "admin-activity-P5-loading")
            await page.locator(ACTIVITY_LOADING_SEL).wait_for(state="visible")
            assert "加载中" in await page.locator(ACTIVITY_LOADING_SEL).inner_text()
            assert await page.get_by_text(EMPTY_ACTIVITY).count() == 0, "请求未返回却显示空态行"
            assert await page.get_by_text("加载失败").count() == 0, "挂起期间不得出现错误态"

            # 放行（真空态）→ 「加载中…」撤、空态行才出现
            for route in pending:
                await route.fulfill(status=200, content_type="application/json",
                                    body=json.dumps({"items": [], "has_more": False}))
            await page.get_by_text(EMPTY_ACTIVITY).wait_for(state="visible")
            assert await page.locator(ACTIVITY_LOADING_SEL).count() == 0, "落定后仍显示「加载中」"
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # 否定路径：不注入 → 正常落定后既无「加载中」也无「加载失败」
            page_errors.clear()
            await page.unroute(act_re)
            async with page.expect_response(lambda r: "/api/activity" in r.url):
                await page.reload()
            await page.wait_for_load_state("networkidle")
            await _shot(page, "admin-activity-P5-settled")
            assert await page.locator(ACTIVITY_LOADING_SEL).count() == 0, "正常落定后仍显示「加载中」"
            assert await page.get_by_text("加载失败").count() == 0, "正常加载却有「加载失败」"
            has_rows = await page.locator(".admin-list .hub-card").count()
            assert has_rows > 0 or await page.get_by_text(EMPTY_ACTIVITY).count() == 1, \
                "落定后应显示记录行或真空态行"
            assert page_errors == [], f"正常加载的未处理异常：{page_errors}"
        finally:
            await browser.close()
