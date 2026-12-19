"""亮色主题次级文字对比度·真实渲染面对赌（LB-002，2026-12-19 夜间视觉走查）。

令牌层面的断言在 tests/test_theme_contrast.py；本用例在真浏览器里量真实计算样式：
亮色主题打开 #/admin/settings，凡是计算色等于 `--text-dim` 的可见文本，对比其有效背景
（向上找第一个不透明底色）必须 ≥ 4.5:1。缺陷形态（修前）：分区导航「基础 / 引擎与模型 /
通知与分享…」等 11–13px 文字是 slate-500 压在 slate-100 凹陷底上，4.34:1。

测量前关掉 transition/animation：主题在首帧后由 effect 切换，颜色过渡途中量到的是
中间色（夜间走查脚本就因此在过渡窗口里量出成片假阳性）。
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]

_MEASURE = r"""
() => {
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const hasText = (el) => Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim().length > 0);
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(',').map(parseFloat);
    return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const bgOf = (el) => { let n = el; while (n && n !== document.documentElement) { const c = parse(getComputedStyle(n).backgroundColor);
    if (c && c.a > 0.9) return c; n = n.parentElement; } return {r: 255, g: 255, b: 255, a: 1}; };
  // 把 --text-dim 解析成计算色：挂一个临时元素读 color
  const probe = document.createElement('span'); probe.style.color = 'var(--text-dim)';
  document.body.appendChild(probe); const dim = getComputedStyle(probe).color; probe.remove();
  const out = {dim, theme: document.documentElement.dataset.theme, checked: 0, fails: []};
  for (const el of document.querySelectorAll('*')) {
    if (!vis(el) || !hasText(el)) continue;
    const s = getComputedStyle(el); if (s.color !== dim) continue;
    const fg = parse(s.color), bg = bgOf(el);
    const ratio = (Math.max(lum(fg), lum(bg)) + 0.05) / (Math.min(lum(fg), lum(bg)) + 0.05);
    out.checked++;
    if (ratio < 4.5 && out.fails.length < 8) out.fails.push({text: el.textContent.trim().slice(0, 20), size: parseFloat(s.fontSize),
      bg: `rgb(${bg.r},${bg.g},${bg.b})`, ratio: Math.round(ratio * 100) / 100});
  }
  return out;
}
"""


async def test_light_dim_text_meets_aa_on_settings_page(server_url, logged_context):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            await ctx.add_init_script("localStorage.setItem('wd_theme', 'light')")
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1280, "height": 800})
            await page.goto(server_url + "#/admin/settings")
            await page.wait_for_selector(".admin-page")
            await page.add_style_tag(content="*,*::before,*::after{transition:none!important;animation:none!important}")
            await page.wait_for_timeout(600)
            m = await page.evaluate(_MEASURE)
            assert m["theme"] == "light", m
            assert m["checked"] >= 5, f"页面上几乎没量到次级文字，断言空转：{m}"
            assert not m["fails"], m["fails"]
        finally:
            await browser.close()
