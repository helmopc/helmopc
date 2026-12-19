"""安全页加载失败的错误态（LB-019 / LB-022 / LB-023 / LB-029 对赌）。

SecurityPanel 三处拉取此前吞错：①主姿态 GET /api/admin/security 失败永驻
「加载中…」（LB-019）；②出口管控子 tab GET /api/admin/egress 失败落到空态行
（「窗口内没有对外请求」「白名单（0 域）」「mode=-」，LB-022）；③保险库子 tab
GET /api/admin/vault 失败永驻「读取中…」（LB-023）——与其余页面「加载失败：…」
+ 重试的口径不一致。用例对三处分别注入 500：红字可见、带原因、带「重试」、
不得停在加载中/读取中、不得出现空态文案；解除注入点「重试」须恢复；否定路径：
不注入时三处均不得出现「加载失败」；401 交登录门（不算加载失败）。
撤掉修复 → 注入用例红。
LB-029（追加 audit 例）：主姿态成功、仅 GET /api/admin/audit 失败——此前与 posture
同一 try，「审计账本」子 tab 静默落空态行「（该类型暂无记录）」；修后须红字
「审计账本加载失败：…」+ 重试（只重拉 audit），未修复构建该例红。
注入的解除只由「重试」点击触发（页面侧 capture 监听回传 armed）：App 的 10s 轮询
也会重拉，靠 unroute 恢复时轮询可能抢在点击前自愈、按钮随即卸载。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

INJECTED = "注入的服务端故障（LB-019/022/023 对赌）"
ERR_SEL = ".admin-msg.err"
# (名称, 接口路径正则片段, 红字前缀, 子 tab 文本或 None=总览, 失败时不得出现的文案, 恢复标志文案)
CASES = [
    ("posture", r"/api/admin/security$", "安全态势加载失败", None,
     ["加载中…"], "出口策略"),
    ("egress", r"/api/admin/egress(\?.*)?$", "出口管控加载失败", "网络出口管控",
     ["读取中…", "窗口内没有对外请求", "白名单（0 域）", "mode=-"], "出口策略"),
    ("vault", r"/api/admin/vault(\?.*)?$", "凭证保险库加载失败", "凭证保险库",
     ["读取中…"], "入库凭证（"),
    # LB-029：主姿态正常、仅审计账本接口失败——不得落到空态行「（该类型暂无记录）」
    ("audit", r"/api/admin/audit(\?.*)?$", "审计账本加载失败", "审计账本",
     ["（该类型暂无记录）"], "全部敏感动作的防篡改流水"),
]
# 设了才落截图（修复班的修前/修后证据）；常规全量不写盘
SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None


def _gate_500(armed: list):
    """GET → 500，直到「重试」被点（armed）才放行。App 的 10s 轮询也会重拉：若靠
    unroute 恢复，轮询可能先于点击自愈、按钮随即卸载（全量并发下实测 click 报
    detached 超时，见 test_browser_list_error_state），所以恢复只能由点击触发。"""
    async def _h(route):
        if not armed:
            await asyncio.sleep(0.05)     # 给「已点重试」回传留余量，点击后紧跟的 GET 不误判
        if route.request.method != "GET" or armed:
            await route.continue_()
            return
        await route.fulfill(status=500, content_type="application/json",
                            body=json.dumps({"error": INJECTED}, ensure_ascii=False))
    return _h


async def _fail_401(route):
    await route.fulfill(status=401, content_type="application/json",
                        body=json.dumps({"detail": "unauthorized"}, ensure_ascii=False))


async def _open_security(page, server_url: str) -> None:
    """进安全页（管理中心「安全」tab）：hash 直达；未命中（深链被别处吃掉）则点 rail。"""
    await page.goto(f"{server_url}/#/admin/security")
    try:
        await page.wait_for_selector(".sh-subnav", timeout=8000)
    except AssertionError:
        await page.get_by_role("button", name="安全", exact=True).click()
        await page.wait_for_selector(".sh-subnav")


async def _open_case(page, server_url: str, case, handler) -> None:
    """带故障注入打开安全页并进入目标子 tab（总览无需切）。"""
    name, path_re, _prefix, sub, _forbid, _ok = case
    await page.route(re.compile(rf"{re.escape(server_url)}{path_re}"), handler)
    await page.goto(f"{server_url}/#/admin/security")
    if sub:
        # 主接口正常 → 子 tab 栏可用 → 切到目标子 tab 触发其接口（被注入 500）
        await page.wait_for_selector(".sh-subnav")
        await page.locator(".sh-subtab", has_text=sub).first.click()
    try:
        await page.locator(ERR_SEL).filter(has_text=_prefix).wait_for(state="visible")
    except Exception:
        # 未修复构建（撤修复必红）：把停在加载态/空态的现场留成修前证据
        if SHOT_DIR:
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(SHOT_DIR / f"security-before-{name}.png"), full_page=True)
        raise


async def _assert_error_state(page, case) -> None:
    name, _path, prefix, _sub, forbid, _ok = case
    box = page.locator(ERR_SEL).filter(has_text=prefix)
    await box.wait_for(state="visible")
    text = (await box.inner_text()).strip()
    assert "加载失败" in text, f"错误态缺「加载失败」口径：{text!r}"
    assert INJECTED in text, f"错误态未带原因（期望含 {INJECTED!r}）：{text!r}"
    assert await box.get_by_role("button", name="重试").count() == 1, "错误态缺「重试」按钮"
    for t in forbid:
        # 失败不得停在加载态、不得伪装成空态
        assert await page.get_by_text(t, exact=False).count() == 0, f"{name}：加载失败却显示 {t!r}"
    if SHOT_DIR:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOT_DIR / f"security-error-{name}.png"), full_page=True)


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
async def test_browser_security_load_failure_shows_error_not_empty(
        server_url, logged_context, client, case):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            # 「重试」点击经页面侧 capture 监听回传（先于 React onClick）→ 解除注入
            armed: list[str] = []
            await page.expose_function("__armHeal", lambda v: armed.append(v))
            await page.add_init_script(
                "document.addEventListener('click', e => {"
                " if (e.target.closest && e.target.closest('.admin-msg.err button'))"
                " window.__armHeal('retry'); }, true);")

            await _open_case(page, server_url, case, _gate_500(armed))
            await _assert_error_state(page, case)
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # 故障恢复 → 点「重试」→ 数据回来、错误态撤（总览=子 tab 栏回来）。
            # 注入只由这次点击解除：轮询不能抢在点击前自愈
            name, _path_re, prefix, sub, _forbid, ok = case
            await page.locator(ERR_SEL).filter(has_text=prefix).get_by_role("button", name="重试").click()
            assert armed == ["retry"], "「重试」点击未触发重拉（恢复只能由这次点击触发）"
            # 先等错误态撤（子 tab 的 hero 文案与卡内文案有重合，不能只等可见文案）
            await page.locator(ERR_SEL).filter(has_text=prefix).wait_for(state="detached")
            if sub is None:
                await page.wait_for_selector(".sh-subnav")
            else:
                await page.get_by_text(ok).first.wait_for(state="visible")
            assert await page.get_by_text("加载失败").count() == 0, "重试成功后仍有「加载失败」"
            if SHOT_DIR:
                await page.screenshot(path=str(SHOT_DIR / f"security-recovered-{name}.png"), full_page=True)
            assert page_errors == [], f"重试后的未处理页面异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_security_normal_load_has_no_error(server_url, logged_context, client):
    """否定路径：不注入故障——总览与各子 tab 均正常出数，不得出现「加载失败」。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await _open_security(page, server_url)
            for _name, _path, _prefix, sub, _forbid, ok in CASES[1:]:
                await page.locator(".sh-subtab", has_text=sub).first.click()
                await page.get_by_text(ok).first.wait_for(state="visible")
            assert await page.get_by_text("加载失败").count() == 0, "正常加载却有「加载失败」文案"
            assert await page.get_by_text("加载中…").count() == 0, "正常加载后仍停在「加载中…」"
            assert await page.get_by_text("读取中…").count() == 0, "正常加载后仍停在「读取中…」"
        finally:
            await browser.close()


async def test_browser_security_401_is_left_to_login_gate(server_url, logged_context, client):
    """401 不算「加载失败」：api() 已派发 wd-unauthorized 交登录门，页面不得显示列表错误。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            await page.route(re.compile(rf"{re.escape(server_url)}/api/admin/security$"), _fail_401)
            await page.goto(f"{server_url}/#/admin/security")
            await page.wait_for_timeout(1500)
            assert await page.get_by_text("安全态势加载失败").count() == 0, "401 被当成加载失败显示"
        finally:
            await browser.close()
