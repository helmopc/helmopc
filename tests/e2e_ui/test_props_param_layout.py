"""属性面板「模型参数」行布局对赌（LB-001，2026-12-19 夜间视觉走查）。

缺陷形态：参数行有覆盖值时行尾多出 ↺「清除本项覆盖」按钮；输入框被
`.setting-row input{min-width:220px}` 撑到 220px（与本意「输入弹性」的
`.props-param input{min-width:0}` 优先级平手、源码序在后），行 scrollWidth
326 > clientWidth 291，按钮 x=1271–1301 顶出 .panel-body 右缘（1280）——
不横向滚动看不到也点不到。

对赌（撤修复即红）：经真实 UI 路径造出两个覆盖值（填「轮次上限」「超时」
→ 保存参数 → ↺ 出现），断言 ①输入框计算 min-width 为 0 ②行不横向溢出
③按钮完整落在面板可视区内 ④面板体无需横向滚动。
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]

_MEASURE = r"""
() => {
  const box = (el) => { const r = el.getBoundingClientRect();
    return {x: r.x, right: r.right, w: r.width}; };
  const body = document.querySelector('.panel-body');
  return {
    panelBody: box(body), panelScrollW: body.scrollWidth, panelClientW: body.clientWidth,
    rows: [...document.querySelectorAll('.setting-row.props-param')].map(row => ({
      k: row.querySelector('.props-k')?.textContent.trim(),
      scrollW: row.scrollWidth, clientW: row.clientWidth,
      inputMinW: getComputedStyle(row.querySelector('input,select')).minWidth,
      btn: row.querySelector('button.mini-btn') ? box(row.querySelector('button.mini-btn')) : null,
    })),
  };
}
"""


async def test_props_param_rows_fit_with_override(server_url, client, logged_context):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.goto(server_url)
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            await page.click(".panel-tabs .tab:has-text('属性')")
            rows = page.locator(".setting-row.props-param")
            await rows.first.wait_for()

            def row(label: str):
                return page.locator(".setting-row.props-param",
                                    has=page.locator(".props-k", has_text=label)).first

            await row("轮次上限").locator("input[type=number]").fill("7")
            await row("超时").locator("input[type=number]").fill("1234")
            await page.click("button:has-text('保存参数')")
            await page.wait_for_selector("text=参数已保存")
            await page.wait_for_timeout(300)

            m = await page.evaluate(_MEASURE)
            with_btn = [r for r in m["rows"] if r["btn"]]
            assert len(with_btn) == 2, m["rows"]            # 前提：两个覆盖值 → 两个 ↺
            for r in with_btn:
                assert r["inputMinW"] == "0px", r           # ① 输入弹性
                assert r["scrollW"] <= r["clientW"] + 1, r  # ② 行不横向溢出
                # ③ 按钮完整落在面板可视区内
                assert r["btn"]["x"] >= m["panelBody"]["x"] - 1, r
                assert r["btn"]["right"] <= m["panelBody"]["right"] + 1, r
            # ④ 面板体不需要横向滚动
            assert m["panelScrollW"] <= m["panelClientW"] + 1, m
        finally:
            await browser.close()
