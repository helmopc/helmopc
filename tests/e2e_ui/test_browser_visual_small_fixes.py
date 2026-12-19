"""视觉小修对赌（LB-037 / LB-038 / LB-040 / LB-041）：四处确定性视觉缺陷各一例，
每例在未修复构建（main bcb5b2e 的 ui/dist）上必红——用
HELMOPC_WEBUI_FRONTEND_DIST 指向未修复构建跑本文件即得 4 红。

- LB-037 Webhook 页渠道卡「探测 getMe」：.res-btn 样式只在 .res-actions 作用域定义，
  按钮落在 .setting-row 里 → 浏览器原生外观。断言 computed 圆角/背景/边框与
  同页注入的 .res-actions .res-btn 参照一致，且非 UA 默认（outset 2px / ButtonFace）。
- LB-038 会话页 390px 顶栏「自动续跑」「工作区」逐字折行：断言两标签文本的
  Range client rects 只有 1 个、按钮高度 ≤ 单行高，且页面无横向溢出。
- LB-040 模板库「日程提醒」卡底部「建议档：notify 推送」+ 禁用态「一键启用」折行：
  page.route /api/routines 强制该模板 ready=false（带「缺：…」提示）——断言亮色 1280
  下全部模板卡底部行等高（单行）。
- LB-041 系统页「版本与升级」表「构建时间」ISO 原串带 T：page.route /api/admin/system
  注入固定 UTC 时间戳与一条 release，浏览器进程固定 TZ=Asia/Shanghai，断言上屏为
  本地时间且不含 T。

设置 HELMOPC_E2E_SHOT_DIR 时各例在断言前落一张截图（修前/修后对照用）。
"""
from __future__ import annotations

import json
import os

import pytest

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = os.environ.get("HELMOPC_E2E_SHOT_DIR")
UTC_TS = "2026-12-18T20:41:19+00:00"          # 东八区本地 = 2026-12-19 04:41:19
LOCAL_TS = "2026-12-19 04:41:19"
RELEASE = "v0.9.9-sub-visual"
TITLE = "sub-fix-visual-顶栏折行长标题超长超长超长超长超长超长"

# 标签文本的 Range client rects（逐字折行时 >1）+ 按钮盒高 + 单行高上限
_HEADER_JS = """
() => {
  const btns = [...document.querySelectorAll('.session-head .head-right .btn')];
  const pick = t => btns.find(b => (b.textContent || '').includes(t));
  const lines = el => { if (!el) return -1; const r = document.createRange();
    r.selectNodeContents(el); return r.getClientRects().length; };
  const box = el => { if (!el) return -1; const cs = getComputedStyle(el);
    const lh = cs.lineHeight === 'normal' ? parseFloat(cs.fontSize) * 1.5 : parseFloat(cs.lineHeight);
    return { h: el.getBoundingClientRect().height, textW: el.scrollWidth,
             oneLine: lh + parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom)
                      + parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth) + 1 }; };
  const a = pick('自动续跑'), w = pick('工作区') || pick('隐藏面板');
  // 窄屏「自动续跑」文字包在 .ar-label 里且 display:none（v0.9.10 起只留 ⟳）：
  // 只数 Range rects 对隐藏文本是空真，所以单独报 labelRects（0=确实隐藏）
  const labelRects = el => { if (!el) return -1; const s = el.querySelector('.ar-label');
    return s ? s.getClientRects().length : -1; };
  return { auto: a ? { lines: lines(a), labelRects: labelRects(a), ...box(a) } : null,
           ws: w ? { lines: lines(w), labelRects: labelRects(w), ...box(w) } : null,
           scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth };
}
"""

# 每张模板卡底部行：行高 / 文本行数 / 按钮文本行数
_FOOT_JS = """
() => [...document.querySelectorAll('.admin-list .hub-card.slim')].map(c => {
  const f = c.querySelector(':scope > .sk-foot');
  const lines = el => { if (!el) return -1; const r = document.createRange();
    r.selectNodeContents(el); return r.getClientRects().length; };
  return { name: (c.querySelector('.sk-head b') || {}).textContent || '',
           notReady: !!c.querySelector('.sk-src.off-tag'),
           footH: f ? Math.round(f.getBoundingClientRect().height * 10) / 10 : -1,
           timeLines: lines(f && f.querySelector('.sk-time')),
           btnLines: lines(f && f.querySelector('.btn')) };
})
"""


async def _shot(page, name: str) -> None:
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        await page.screenshot(path=os.path.join(SHOT_DIR, name + ".png"), full_page=False)


async def _open_admin(page, server_url: str, tab: str) -> None:
    """Webhook hash 直达可用；模板库/系统 hash 直达会落技能页（LB-008 未合入）→ 点 tab。"""
    await page.goto(server_url + "#/admin/webhooks")
    await page.locator(".admin-tabs button", has_text="Webhook").first.wait_for()
    await page.locator(".admin-tabs button", has_text=tab).click()


async def test_lb037_webhook_probe_button_is_styled_as_res_btn(server_url, logged_context):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.goto(server_url + "#/admin/webhooks")
            btn = page.locator(".setting-card .setting-row button.res-btn", has_text="探测 getMe")
            await btn.wait_for()
            got = await btn.evaluate("""
b => {
  const pick = el => { const cs = getComputedStyle(el);
    return [cs.borderRadius, cs.backgroundColor, cs.borderTopStyle, cs.borderTopWidth,
            cs.borderTopColor, cs.paddingLeft, cs.fontSize]; };
  // 参照：同一作用域（同一 .setting-row）里放一个 .res-actions .res-btn
  const ref = document.createElement('div');
  ref.className = 'res-actions';
  ref.innerHTML = '<button class="res-btn">x</button>';
  b.parentElement.appendChild(ref);
  const refStyle = pick(ref.firstElementChild);
  ref.remove();
  return { button: pick(b), ref: refStyle };
}""")
            await _shot(page, "lb037-webhooks-light-desktop")
            assert got["button"] == got["ref"], got                 # 与 .res-actions .res-btn 一致
            assert got["button"][2] == "solid" and got["button"][3] == "1px", got   # 非 UA outset 2px
            assert got["button"][1] != "rgb(239, 239, 239)", got    # 非 UA ButtonFace
            assert got["button"][0] not in ("", "0px"), got         # 有圆角
        finally:
            await browser.close()


async def test_lb038_session_header_labels_single_line_at_390(server_url, client, logged_context):
    r = await client.post("/api/sessions", json={"title": TITLE})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.add_init_script(
                "localStorage.setItem('wd_theme', 'light'); "
                f"localStorage.setItem('helmopc_sid', {json.dumps(sid)});")
            await page.goto(server_url + "/")
            await page.locator(".session-head .head-right .btn", has_text="自动续跑").wait_for()
            await page.wait_for_timeout(500)
            m = await page.evaluate(_HEADER_JS)
            await _shot(page, "lb038-session-chat-light-mobile-390")
            assert m["auto"] and m["ws"], m
            for key in ("auto", "ws"):
                assert m[key]["lines"] == 1, (key, m)            # 可见文本不折行
                assert m[key]["h"] <= m[key]["oneLine"], (key, m)  # 高度 ≤ 单行高
            assert m["auto"]["labelRects"] == 0, m               # 「自动续跑」文字在 390 下确实隐藏（不是折行挤着）
            assert m["scrollW"] <= 390, m                          # 顶栏无横向溢出
        finally:
            await browser.close()


async def test_lb040_routine_template_card_footer_single_line(server_url, logged_context):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.add_init_script("localStorage.setItem('wd_theme', 'light');")

            async def _routines(route):
                resp = await route.fetch()
                data = await resp.json()
                items = data.get("routines") if isinstance(data, dict) else None
                if isinstance(items, list) and items:
                    # 至少一张「需配置」卡（带「缺：…」提示）——折行的触发条件
                    tgt = next((t for t in items if "日程提醒" in str(t.get("name", ""))), items[0])
                    tgt["ready"] = False
                    tgt["missing"] = ["通知通道（设置→通知）"]
                await route.fulfill(response=resp, json=data)

            await page.route("**/api/routines", _routines)
            await _open_admin(page, server_url, "模板库")
            await page.locator(".admin-list .hub-card.slim").first.wait_for()
            await page.wait_for_timeout(500)
            rows = await page.evaluate(_FOOT_JS)
            await _shot(page, "lb040-routines-light-desktop-1280")
            assert len(rows) >= 2, rows                              # 至少 2 卡才谈「与其余一致」
            assert any(x["notReady"] for x in rows), rows            # 含「需配置」卡（缺陷触发态）
            heights = {x["footH"] for x in rows}
            assert len(heights) == 1, rows                           # 底部行等高 = 同为单行
            for x in rows:
                assert x["timeLines"] == 1 and x["btnLines"] == 1, (x, rows)
        finally:
            await browser.close()


async def test_lb041_system_build_time_renders_in_local_time(server_url, logged_context):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(env={**os.environ, "TZ": "Asia/Shanghai"})
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.add_init_script("localStorage.setItem('wd_theme', 'light');")

            async def _system(route):
                resp = await route.fetch()
                data = await resp.json()
                data["version"]["running"]["git_sha"] = "0123456789abcdef"
                data["version"]["running"]["built_at"] = UTC_TS
                data["version"]["releases"] = [{
                    "version": RELEASE, "git_sha": "0123456789abcdef", "built_at": UTC_TS,
                    "current": False, "previous": True, "venv_ok": True}]
                await route.fulfill(response=resp, json=data)

            await page.route("**/api/admin/system", _system)
            await _open_admin(page, server_url, "系统")
            row = page.locator(".mcp-table tr", has_text=RELEASE)
            await row.first.wait_for()
            cells = await row.first.locator("td").all_inner_texts()
            kpi = await page.locator(".kpi-card.accent .kpi-sub", has_text="0123456789").inner_text()
            await _shot(page, "lb041-system-light-desktop-1280")
            assert cells[2] == LOCAL_TS, cells                       # 「构建时间」列：本地时间
            assert LOCAL_TS in kpi, kpi                               # KPI 卡同步
            assert "T" not in cells[2] and "T" not in kpi, (cells, kpi)
            body = await page.inner_text("body")
            assert "2026-12-18T20:41" not in body, "UTC 原串不得再上屏"
        finally:
            await browser.close()
