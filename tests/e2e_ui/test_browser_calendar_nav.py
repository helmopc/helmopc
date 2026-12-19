"""日历翻月重置选中日（LB-028 对赌）。

CalendarTab 的 ‹ / › 此前只 setMonth、不动 sel（初始化为今天）：翻到别的月后月历
没有选中格（.cal-cell.on 为空），条目区标题仍是翻月前的日期（「2026-12-19 · 0 条」
挂在「2027 年 1 月」月历下）。修后：点「›」→ 选中日=新月的 1 日（新月含今天则取
今天）、条目区日期前缀=月历头年月；点「‹」回当月 → 选中格回到今天。
否定路径：未修复构建上「翻月后 .cal-cell.on 为空 / 条目标题仍是旧日期」必须红。
撤掉修复 → 本用例红。
"""
from __future__ import annotations

import datetime as dt
import os
import re
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

# 设了才落截图（修复班的修前/修后证据）；常规全量不写盘
SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None

YEAR_MONTH = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) · \d+ 条$")


async def _shot(page, name: str) -> None:
    if not SHOT_DIR:
        return
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(SHOT_DIR / f"{name}.png"), full_page=True)


async def _head(page) -> str:
    return (await page.locator(".cal-head b").inner_text()).strip()


async def _selected(page) -> list[str]:
    """选中格的日期数字（.cal-d 文本）；.out=不属于当前显示月的邻月格"""
    return [t.strip() for t in await page.locator(".cal-cell.on .cal-d").all_inner_texts()]


async def _entries_day(page) -> str:
    """条目区标题的日期前缀（YYYY-MM-DD）"""
    text = (await page.locator(".cal-entries-h").inner_text()).strip()
    m = YEAR_MONTH.match(text)
    assert m, f"条目区标题不是「YYYY-MM-DD · N 条」：{text!r}"
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


async def test_browser_calendar_nav_resets_selected_day(server_url, logged_context, client):
    from playwright.async_api import async_playwright

    title = f"sub-fix-small-cal-{int(time.time() * 1000)}"
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    today = dt.date.today()
    today_key = f"{today.year}-{today.month:02d}-{today.day:02d}"
    # 下月 / 上月的年月（月历头文案「YYYY 年 M 月」）
    ny, nm = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    py, pm = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await page.set_viewport_size({"width": 1440, "height": 900})
            await page.goto(server_url)
            await page.wait_for_selector(f".session-row:has-text('{title}')")
            await page.click(f".session-row:has-text('{title}')")
            await page.wait_for_selector(".panel-tabs .tab")
            await page.click(".panel-tabs .tab:has-text('日历')")
            await page.wait_for_selector(".cal-grid .cal-cell:not(.blank)")
            assert await _head(page) == f"{today.year} 年 {today.month} 月", "月历头应是当月"
            assert await _selected(page) == [str(today.day)], "初始选中格应是今天"
            assert await _entries_day(page) == today_key, "初始条目区应是今天"
            assert await page.locator(".cal-cell.on.out").count() == 0, "初始选中格不该是邻月格"

            # 点「›」翻到下月：选中日=下月 1 日（下月不含今天），条目区跟着走
            await page.locator(".cal-head .icon-btn").nth(1).click()
            await page.wait_for_selector(f".cal-head b:text-is('{ny} 年 {nm} 月')")
            try:
                sel = await _selected(page)
                assert len(sel) >= 1, "翻月后没有选中格（.cal-cell.on 为空）"
                assert sel == ["1"], f"翻到下月后选中格应是下月 1 日，实际 {sel}"
                assert await page.locator(".cal-cell.on.out").count() == 0, "翻月后选中格仍是邻月（旧日期）格"
                assert await _entries_day(page) == f"{ny}-{nm:02d}-01", "翻月后条目区日期没跟到下月 1 日"
            except Exception:
                await _shot(page, "calendar-before-nav-next")      # 修前证据
                raise
            await _shot(page, "calendar-after-nav-next")

            # 再点「‹」回当月：当月含今天 → 选中格回到今天
            await page.locator(".cal-head .icon-btn").nth(0).click()
            await page.wait_for_selector(f".cal-head b:text-is('{today.year} 年 {today.month} 月')")
            try:
                assert await _selected(page) == [str(today.day)], "回当月后选中格应是今天"
                assert await _entries_day(page) == today_key, "回当月后条目区应是今天"
            except Exception:
                await _shot(page, "calendar-before-nav-back")
                raise
            await _shot(page, "calendar-after-nav-back")

            # 点「‹」翻到上月同理（上月不含今天 → 上月 1 日）
            await page.locator(".cal-head .icon-btn").nth(0).click()
            await page.wait_for_selector(f".cal-head b:text-is('{py} 年 {pm} 月')")
            assert await _selected(page) == ["1"], "翻到上月后选中格应是上月 1 日"
            assert await _entries_day(page) == f"{py}-{pm:02d}-01", "翻到上月后条目区没跟上月 1 日"

            assert page_errors == [], f"未处理的页面异常：{page_errors}"
        finally:
            await browser.close()
