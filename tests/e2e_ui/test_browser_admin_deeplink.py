"""管理页深链直达（LB-006 对赌）：#/admin/<tab> 新开/刷新必须落到对应 tab。

App.tsx 的 hash→adminTab 映射曾漏 routines / system：地址栏是 #/admin/routines，
页面却渲染「技能」——AdminPanel 首载不触发 hashchange，initialTab=undefined 回落
skills；只有先进管理页再点 tab 才能到。用例对全部管理 tab 逐个走「新开页面」
与「刷新」两条首载路径，断言标题与选中 tab；后续再加 tab 漏映射会在这里先红
（不改映射直接加 tab → 本用例红）。
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

# 与 ui/src/components/AdminPanel.tsx 的 TABS 同源（id → 中文标签）
ADMIN_TABS = {
    "skills": "技能", "tools": "工具", "memory": "记忆", "tasks": "任务",
    "schedules": "定时", "routines": "模板库", "webhooks": "Webhook",
    "activity": "台账", "cost": "成本", "security": "安全", "settings": "设置",
    "resources": "资源", "system": "系统",
}


async def _landing(page) -> tuple[str, str]:
    """首载后的（页面标题, 选中 tab 文案）。"""
    await page.wait_for_selector(".admin-head h2")
    await page.wait_for_selector(".admin-tabs .tab.on")
    title = (await page.locator(".admin-head h2").inner_text()).strip()
    selected = (await page.locator(".admin-tabs .tab.on").inner_text()).strip()
    return title, selected


async def test_browser_admin_deeplink_each_tab_lands_on_itself(server_url, logged_context):
    """每个管理 tab：新开页面 /#/admin/<tab> 与随后刷新，标题与选中 tab 都须是该 tab。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            bad: list[str] = []
            for tab, label in ADMIN_TABS.items():
                page = await ctx.new_page()                 # 新开页面 = 真首载（非 hashchange）
                page.set_default_timeout(20000)
                try:
                    await page.goto(f"{server_url}/#/admin/{tab}")
                    title, selected = await _landing(page)
                    if not (title == label == selected):
                        bad.append(f"新开 #/{tab}：标题「{title}」 选中「{selected}」 期望「{label}」")
                    await page.reload()                     # 刷新 = 收藏/分享链接的日常入口
                    title, selected = await _landing(page)
                    if not (title == label == selected):
                        bad.append(f"刷新 #/{tab}：标题「{title}」 选中「{selected}」 期望「{label}」")
                    if not page.url.endswith(f"#/admin/{tab}"):
                        bad.append(f"地址栏被改写：{page.url}（期望以 #/admin/{tab} 结尾）")
                finally:
                    await page.close()
            assert not bad, "管理页深链未落到对应 tab：\n" + "\n".join(bad)
        finally:
            await browser.close()
