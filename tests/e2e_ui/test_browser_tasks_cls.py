"""任务管理页（admin.tasks）移动端首屏 CLS 对赌（LB-046，2026-12-19）。

性能基线实测：亮色移动 390×844 冷缓存打开 #/admin/tasks，CLS 0.1424–0.1521
（阈值 0.1）。diag 归因到三处源码（TasksTab.tsx）：
  ① 加载占位行 padding 20（≈60px 高）→ 数据行 36px：表格下方脚注随表格长高
     被推出视口（距离按满格计）；
  ② 挂载期双拉：立即 reload + 去抖 effect 首次也 reload（300ms 后）→ 占位行
     在数据行上方再次插入又卸载，全部可见行下移 60px 再回弹（两次重排）；
  ③ 工具栏统计文案随数据变宽（贡献 <0.001，本班不动）。

对赌两段：
  (a) 布局一致性（确定性，不依赖时序）：page.route 扣住 /api/admin/tasks，
      量「加载占位首行」包围盒；放行并等数据态稳定后量「数据态首行」包围盒，
      x/y/宽/高一致（≤2px）。
  (b) CLS：亮色 390×844 新 context（冷缓存）打开 #/admin/tasks，
      PerformanceObserver layout-shift 观测 2s，3 轮取中位数 < 0.1。
      未修复构建上两段都必须红（实测 ≈0.13；本用例自造 30 行任务，保证脚注
      被推出视口的距离按满格计，不依赖套件里别的用例留下的数据量）。
"""
from __future__ import annotations

import asyncio
import re
import statistics
from urllib.parse import quote

import pytest

pytest.importorskip("playwright", reason="playwright 未装")

pytestmark = [pytest.mark.coverage("e2e.ui")]

VIEWPORT = {"width": 390, "height": 844}
SEED_N = 30                      # ≥26 行：脚注从 y≈353 被推到 ≥1197（≥844px 满格距离）

# 与 artifacts/helmopc/20261219-1115/perf/diag_cls.py 同口径的观测器
_INIT = r"""
(() => {
  localStorage.setItem('wd_theme', 'light');
  localStorage.removeItem('helmopc_sid');
  window.__shifts = [];
  const desc = n => !n ? 'null' : (n.nodeType === 1 ? n.tagName + '.' + String(n.className || '').slice(0, 40) : '#' + n.nodeName);
  const rect = r => JSON.stringify([Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]);
  new PerformanceObserver(l => { for (const e of l.getEntries()) { if (!e.hadRecentInput) window.__shifts.push({
    t: Math.round(e.startTime), v: Math.round(e.value * 10000) / 10000,
    src: (e.sources || []).map(s => desc(s.node) + ' ' + rect(s.previousRect) + '->' + rect(s.currentRect))}); } })
    .observe({type: 'layout-shift', buffered: true});
})();
"""

_ROW_RECT = """
selector => {
  const r = document.querySelector(selector).getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height};
}
"""


async def _seed(client, n: int, tag: str) -> list[str]:
    """自造 n 行任务（sub- 前缀；无回合/消息，行高只由标题文字决定）。

    标题带中文：表格行高由单元格内文字的字体回退决定——中文走 CJK 字族
    （normal 行高 ≈19px → 行高 36），纯 ASCII 走主字族（≈16px → 33）。占位文案
    「加载中…」是中文，生产任务标题也以中文为主（8799 实测数据行 36），所以
    对赌数据必须用中文标题才是在比「同一种行」。
    """
    ids = []
    for i in range(n):
        r = await client.post("/api/sessions", json={"title": f"sub-fix-tasks-cls-{tag}任务{i:02d}"})
        assert r.status_code == 200, r.text
        ids.append(r.json()["session"]["id"])
    return ids


async def _purge(client, ids: list[str]) -> None:
    for sid in ids:
        r = await client.delete(f"/api/sessions/{quote(sid, safe='')}?purge=true")
        assert r.status_code in (200, 404), r.text


async def test_tasks_loading_placeholder_matches_first_data_row(server_url, client, logged_context):
    """(a) 占位首行与数据态首行包围盒一致——不依赖时序：扣住接口量占位，放行后量数据。"""
    from playwright.async_api import async_playwright

    ids = await _seed(client, 3, "layout")
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                ctx = await logged_context(browser)
                page = await ctx.new_page()
                await page.set_viewport_size(VIEWPORT)
                page.set_default_timeout(20000)
                release = asyncio.Event()
                hits = {"n": 0}

                async def hold(route):
                    hits["n"] += 1
                    await release.wait()
                    await route.continue_()

                await page.route(re.compile(r"/api/admin/tasks(\?|$)"), hold)
                await page.goto(server_url + "/#/admin/tasks")
                await page.wait_for_selector(".tasks-table tbody td[colspan]")
                assert "加载中" in await page.inner_text(".tasks-table tbody td[colspan]")
                ph = await page.evaluate(_ROW_RECT, ".tasks-table tbody tr")
                ph_wrap = await page.evaluate(_ROW_RECT, ".tasks-table-wrap")
                # 机制对赌（CI 2026-12-22 偶发红，31ebe74 webui 作业）：汇总文案长度随库规模/
                # 在跑数变（共享大库「N 个任务 · M 轮 · … · K 个在跑」），在 flex-wrap 工具栏里
                # 曾把表格整体顶下一行（38px）——占位态文案短、数据态文案长即复现。
                # 本地小库文案短永不复现，故注入超长汇总文案钉住机制：首行位置不得变。
                await page.evaluate(
                    "document.querySelector('.tasks-totals').textContent = "
                    "'12345 个任务 · 67890 轮 · 12.3M tok · $123.45 · 4.5 GB · 3 个在跑'")
                ph_long = await page.evaluate(_ROW_RECT, ".tasks-table tbody tr")
                assert abs(ph_long["y"] - ph["y"]) <= 2, \
                    f"汇总文案变长不得移动表格首行（工具栏折行 CLS）：短 {ph} 长 {ph_long}"
                release.set()
                await page.wait_for_selector(".tasks-table tbody tr .tt-title")
                # 越过 300ms 去抖窗口再量：数据态必须稳定（未修复构建会在此再次
                # 插入占位行——这里断言它不再出现）
                await page.wait_for_timeout(900)
                assert await page.locator(".tasks-table tbody td[colspan]").count() == 0, \
                    "数据态下不得再次出现加载占位行（挂载期双拉）"
                assert hits["n"] == 1, f"挂载期 /api/admin/tasks 只应请求一次，实际 {hits['n']} 次"
                row = await page.evaluate(_ROW_RECT, ".tasks-table tbody tr")
                wrap = await page.evaluate(_ROW_RECT, ".tasks-table-wrap")
                # 首行位置/高度一致（行宽是横向滚动容器内的内容宽，随列内容变化，
                # 不可见——改量外框：表格可见盒的 x/y/宽不得变）
                for k in ("x", "y", "h"):
                    assert abs(ph[k] - row[k]) <= 2, \
                        f"加载占位首行 {ph} 与数据态首行 {row} 的 {k} 相差 >2px"
                for k in ("x", "y", "w"):
                    assert abs(ph_wrap[k] - wrap[k]) <= 2, \
                        f"表格可见盒 加载态 {ph_wrap} vs 数据态 {wrap} 的 {k} 相差 >2px"
            finally:
                await browser.close()
    finally:
        await _purge(client, ids)


async def test_admin_tasks_mobile_first_paint_cls(server_url, client, logged_context):
    """(b) 亮色移动 390×844 冷缓存首屏 CLS：3 轮中位数 < 0.1。"""
    from playwright.async_api import async_playwright

    ids = await _seed(client, SEED_N, "cls")
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                cls_vals, all_shifts = [], []
                for _ in range(3):
                    ctx = await logged_context(browser)          # 新 context = 冷缓存
                    page = await ctx.new_page()
                    await page.set_viewport_size(VIEWPORT)
                    await page.add_init_script(_INIT)
                    await page.goto(server_url + "/#/admin/tasks", wait_until="load")
                    await page.wait_for_timeout(2000)
                    shifts = await page.evaluate("() => window.__shifts")
                    cls_vals.append(round(sum(s["v"] for s in shifts), 4))
                    all_shifts.append(shifts)
                    await ctx.close()
            finally:
                await browser.close()
        med = statistics.median(cls_vals)
        assert med < 0.1, (
            f"admin.tasks 移动端首屏 CLS 中位数 {med} ≥ 0.1：{cls_vals}；"
            f"位移明细 {all_shifts!r}")
    finally:
        await _purge(client, ids)
