"""首页 + 可自定义 widget（v0.9.12，用户 15:1x 插话）浏览器端到端对赌。

契约（work/home-page-spec.md §6）：
- rail 有「首页」按钮且在「最近」之前（DOM 顺序）；点击 → `#/home` 且 `.home-grid` 渲染缺省模板 ≥5 个 widget
- 编辑态：添加「便签」→ 写字 → 上移 → 保存布局 → 刷新后布局与文字都在（PUT /api/home/layout 落库）
- 三视口（390 / 768 / 1440）零横向溢出、无 pageerror
- 再点 rail 首页 = 收起回会话页（hash 清空）
- 顺带：侧栏搜索框前的诱饵登录表单（autocomplete username / current-password，不可聚焦、不可见），
  搜索框挂载时 readOnly、点进来后可输入（自动填充修复 spec §7）
撤掉首页实现 → 「rail 有首页」即红；撤掉保存/回读 → 「刷新后仍在」红。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None
NOTE_TEXT = "sub-home-便签：布局要能保存并回读"


async def _shot(page, name: str) -> None:
    if SHOT_DIR:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOT_DIR / f"home-{name}.png"), full_page=True)


async def _overflow(page) -> int:
    return await page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


async def _clear_home_layouts() -> None:
    """测试实例与用例同进程（uvicorn 线程）：直接清掉所有 home_layout:* 记录，让首页从「无记录」起步。
    （没有 DELETE 端点——空布局是合法的已保存状态，不能拿它当「无记录」。）"""
    from helmopc_webui import db as db_mod
    with db_mod.conn() as c:
        for k in db_mod.kv_get_prefix(c, "home_layout:"):
            db_mod.kv_del(c, k)


async def test_browser_home_rail_entry_grid_edit_save_and_viewports(server_url, logged_context, client):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await _clear_home_layouts()          # 从「无记录」起步 → 缺省模板

            await page.goto(f"{server_url}/", wait_until="domcontentloaded")
            await page.wait_for_selector("aside.right-panel, .welcome, .session-view", timeout=15000)

            # ---- rail：「首页」在「最近」之前
            home_btn = page.locator(".icon-rail .rail-btn[title='首页']")
            recent_btn = page.locator(".icon-rail .rail-btn[title='最近']")
            assert await home_btn.count() == 1 and await recent_btn.count() == 1, "rail 缺「首页」或「最近」"
            y_home = (await home_btn.bounding_box())["y"]
            y_recent = (await recent_btn.bounding_box())["y"]
            assert y_home < y_recent, f"「首页」应在「最近」之上：home.y={y_home} recent.y={y_recent}"

            # ---- 诱饵登录表单（自动填充修复①）：在搜索框之前、两个 autocomplete 正确、不可聚焦、不可见
            decoy = page.locator("form.pw-decoy")
            assert await decoy.count() == 1, "缺诱饵登录表单"
            assert await decoy.locator('input[autocomplete="username"]').count() == 1
            assert await decoy.locator('input[autocomplete="current-password"]').count() == 1
            assert await decoy.locator("input").evaluate_all("els => els.every(e => e.tabIndex === -1)"), "诱饵输入不得可聚焦"
            decoy_box = await decoy.bounding_box()
            assert decoy_box is None or decoy_box["x"] < -1000, f"诱饵表单应不可见：{decoy_box}"
            # ②搜索框：挂载时 readOnly，点进来后可输入
            search = page.locator(".sidebar-search input[type='search']")
            assert await search.get_attribute("readonly") is not None, "搜索框挂载时应 readOnly"
            assert await search.get_attribute("data-lpignore") == "true"
            await search.click()
            assert await search.get_attribute("readonly") is None, "点进搜索框后应可输入"
            await search.fill("zzz-不存在的任务")
            assert await search.input_value() == "zzz-不存在的任务"
            await search.press("Escape")

            # ---- 点首页 → #/home + 缺省模板 ≥5 个 widget
            await home_btn.click()
            await page.wait_for_function("location.hash === '#/home'")
            await page.wait_for_selector(".home-grid .widget")
            n = await page.locator(".home-grid .widget").count()
            assert n >= 5, f"缺省模板应 ≥5 个 widget，实得 {n}"
            titles = await page.locator(".home-grid .widget-head h3").all_inner_texts()
            assert "快速开始" in titles and "最近任务" in titles, titles
            # 主区是首页而不是会话页
            assert await page.locator(".home-page").count() == 1
            await _shot(page, "default")

            # ---- 编辑：添加「便签」→ 写字 → 上移 → 保存
            await page.locator(".home-tools button", has_text="编辑").first.click()
            await page.locator(".home-tools button", has_text="添加组件").first.click()
            await page.locator(".home-add-item", has_text="便签").first.click()
            note = page.locator(".home-grid section.widget", has_text="便签").first
            await note.wait_for(state="visible")
            await note.locator("textarea.hw-notes").fill(NOTE_TEXT)
            order_before = await page.locator(".home-grid .widget-head h3").all_inner_texts()
            await note.locator(".widget-btn[title='上移']").click()
            order_after = await page.locator(".home-grid .widget-head h3").all_inner_texts()
            assert order_after != order_before, "上移后顺序应变化"
            assert await page.locator(".home-dirty", has_text="未保存").count() == 1
            await page.locator(".home-tools button", has_text="保存布局").first.click()
            await page.wait_for_selector(".home-dirty", state="detached")
            await page.locator(".home-tools button", has_text="完成").first.click()

            # ---- 刷新：布局与文字都在（PUT 落库 → GET 回读）
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_selector(".home-grid .widget")
            note2 = page.locator(".home-grid section.widget", has_text="便签").first
            assert await note2.count() == 1
            assert await note2.locator("textarea.hw-notes").input_value() == NOTE_TEXT
            assert await page.locator(".home-grid .widget-head h3").all_inner_texts() == order_after, "刷新后布局顺序应与保存时一致"
            # 服务端确实有记录（不是前端缓存）——用浏览器上下文的 cookie 通道读（admin 的键）
            rr = await page.request.get(f"{server_url}/api/home/layout")
            assert rr.status == 200 and await rr.json() is not None, await rr.text()
            assert any(w["type"] == "notes" and w["props"].get("text") == NOTE_TEXT for w in (await rr.json())["layout"])

            # ---- 三视口零横向溢出
            for w, h in ((390, 844), (768, 1024), (1440, 900)):
                await page.set_viewport_size({"width": w, "height": h})
                await page.wait_for_timeout(300)
                ov = await _overflow(page)
                assert ov <= 0, f"{w}px 横向溢出 {ov}px"
                await _shot(page, f"saved-{w}")
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # ---- 再点 rail 首页 = 收起回会话页
            await page.set_viewport_size({"width": 1440, "height": 900})
            await page.locator(".icon-rail .rail-btn[title='首页']").click()
            await page.wait_for_function("location.hash === '' || location.hash === '#'")
            await page.wait_for_selector(".home-page", state="detached")   # React 重渲染落后 hashchange 一拍
            assert await page.locator(".home-page").count() == 0, "再点首页应收起"
            assert page_errors == [], f"收起后的未处理页面异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_home_unsaved_leave_asks(server_url, logged_context, client):
    """有未保存改动时离开首页要问一句：取消 → 留在首页；确认 → 离开。"""
    from playwright.async_api import async_playwright

    await _clear_home_layouts()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            # 预置一份已保存的极简布局（走浏览器上下文的 cookie 通道 = admin 的键；client 是 token 通道 = global 键）
            # v:2 = 不触发服务端 v1→v2「待确认」迁移（迁移对赌见 test_confirmations）
            pr = await ctx.request.put(f"{server_url}/api/home/layout", data={"v": 2, "template": "minimal", "layout": [
                {"id": "u1", "type": "recent", "w": 6, "h": 2, "props": {"limit": 3}}]})
            assert pr.status == 200, await pr.text()
            await page.goto(f"{server_url}/#/home", wait_until="domcontentloaded")
            await page.wait_for_selector(".home-grid .widget")
            assert await page.locator(".home-grid .widget").count() == 1, "应渲染预置的 1 个 widget"
            await page.locator(".home-tools button", has_text="编辑").first.click()
            await page.locator(".home-tools button", has_text="添加组件").first.click()
            await page.locator(".home-add-item", has_text="系统状态").first.click()
            await page.wait_for_selector(".home-dirty")
            # 点「定时任务」（rail → #/admin/schedules）触发离开 → 确认框出现；取消 → 拨回首页
            await page.locator(".icon-rail .rail-btn[title='定时任务']").click()
            dialog = page.locator("text=首页布局有未保存的改动")
            await dialog.first.wait_for(state="visible")
            # 确认框按钮：找「取消」
            await page.get_by_role("button", name=re.compile("取消")).first.click()
            await page.wait_for_function("location.hash === '#/home'")
            await page.wait_for_selector(".home-page")
            assert await page.locator(".home-page").count() == 1, "取消后应留在首页"
            # 「撤销」回到已保存布局（系统状态 消失、未保存标记消失）
            await page.locator(".home-tools button", has_text="撤销").first.click()
            await page.wait_for_selector(".home-dirty", state="detached")
            assert await page.locator(".home-grid section.widget", has_text="系统状态").count() == 0
        finally:
            await browser.close()
