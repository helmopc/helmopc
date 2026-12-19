"""管理页三处列表接口失败的错误态（LB-034 / LB-035 / LB-036 对赌）。

此前三处拉取的错误态口径不一致：①RoutinesLib GET /api/routines catch 静默，
500 落「（暂无例程模板…）」空态（LB-034）；②MemoryTab GET /api/memory/entries
失败虽在 toolbar 报红字，但左侧同时渲染「（暂无用户记忆）」、且无重试（LB-035）；
③WebhooksTab GET /api/hooks 失败红字缺模块名、同时渲染「还没有 webhook…」、无重试
（LB-036）——与全站「<模块>加载失败：<原因>」+ 重试的口径不一致。
修（口径同 SecurityPanel）：非 401 失败置 err → `.admin-msg.err`「<模块>加载失败：
<原因>」+「重试」，错误态不落空态行；首载挂起显示「加载中…」而非空态；401 静默
交登录门（不算加载失败）。
用例对三页分别注入：500 → 红字 + 带原因 + 恰好一个「重试」+ 无空态文案；挂起 →
「加载中…」可见且无空态文案；否定路径：不注入时正常落定、无「加载失败/加载中…」
残留；401 交登录门。撤掉修复 → 注入用例红（未修复构建：错误态/加载态等待超时）。
注入的解除只由「重试」点击触发（页面侧 capture 监听回传 armed，样板同
test_browser_list_error_state / test_browser_rightpanel_error_state）。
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

INJECTED = "注入的管理页列表接口故障（LB-034~036 对赌）"
ERR_SEL = ".admin-msg.err"
BODY = ".admin-body"
LOADING = "加载中…"
# 每页：tab 文案、主接口路径正则（拼在 server_url 后）、红字前缀、失败时不得出现的空态文案
CASES = [
    dict(id="routines", tab="模板库", path=r"/api/routines(\?.*)?$",
         prefix="模板库加载失败", forbid=["暂无例程模板"]),
    dict(id="memory", tab="记忆", path=r"/api/memory/entries(\?.*)?$",
         prefix="记忆列表加载失败", forbid=["暂无用户记忆"]),
    dict(id="webhooks", tab="Webhook", path=r"/api/hooks(\?.*)?$",
         prefix="Webhook 列表加载失败", forbid=["还没有 webhook"]),
]
# 落定标志：真数据行或真空态行（二者之一出现即列表已落定）
SETTLED = [f"{BODY} .hub-card", f"{BODY} .panel-empty"]
# 设了才落截图（修复班的修前/修后证据）；常规全量不写盘
SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None


def _gate_500(armed: list):
    """GET → 500，直到「重试」被点（armed）才放行（恢复只能由点击触发，
    防 App 侧轮询/回焦重拉抢在点击前自愈、按钮随即卸载）。"""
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


async def _shot(page, name: str) -> None:
    if SHOT_DIR:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOT_DIR / f"admin-list-{name}.png"), full_page=True)


async def _open_tab(page, server_url: str, tab: str, first: bool, force: bool = False) -> None:
    """admin 页 hash 直达会落技能页（LB-008 未合入）——先进技能页再点 tab。"""
    if first:
        await page.goto(f"{server_url}/#/admin/skills", wait_until="domcontentloaded")
        await page.wait_for_selector(".admin-tabs [role=tab]", timeout=15000)
        await page.wait_for_timeout(600)
    await page.click(f".admin-tabs [role=tab]:has-text('{tab}')", force=force)


async def _wait_any(page, sels: list) -> None:
    last = None
    for s in sels:
        try:
            await page.locator(s).first.wait_for(state="visible", timeout=8000)
            return
        except Exception as e:  # noqa: BLE001 — 换下一个候选标志
            last = e
    raise AssertionError(f"未见落定标志 {sels}：{last}")


async def _n_loading(page) -> int:
    return await page.locator(BODY).get_by_text(LOADING, exact=True).count()


async def _assert_error_state(page, case: dict) -> None:
    box = page.locator(ERR_SEL).filter(has_text=case["prefix"])
    await box.wait_for(state="visible")
    text = (await box.inner_text()).strip()
    assert "加载失败" in text, f"错误态缺「加载失败」口径：{text!r}"
    assert INJECTED in text, f"错误态未带原因（期望含 {INJECTED!r}）：{text!r}"
    n = await box.get_by_role("button", name="重试").count()
    assert n == 1, f"{case['prefix']}：错误框内应恰好一个「重试」，实得 {n}"
    assert await page.get_by_role("button", name="重试").count() == 1, \
        "页面「重试」应恰好一个（只该模块失败）"
    for t in case["forbid"]:
        # 失败不得伪装成空态、不得停在加载态
        assert await page.locator(BODY).get_by_text(t, exact=False).count() == 0, \
            f"{case['id']}：加载失败却显示空态文案 {t!r}"
    assert await _n_loading(page) == 0, f"{case['id']}：失败落定后仍显示「{LOADING}」"


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
async def test_browser_admin_list_load_failure_shows_error_not_empty(
        server_url, logged_context, case):
    """主接口 500：红字「<模块>加载失败：<原因>」+ 恰好一个「重试」，无空态文案；
    点「重试」（唯一恢复触发）→ 错误态撤、列表落定。"""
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

            handler = _gate_500(armed)
            await page.route(re.compile(rf"{re.escape(server_url)}{case['path']}"), handler)
            try:
                await _open_tab(page, server_url, case["tab"], first=True)
                await _assert_error_state(page, case)
            except Exception:
                # 未修复构建（撤修复必红）：把停在空态的现场留成修前证据
                await _shot(page, f"before-{case['id']}")
                raise
            assert page_errors == [], f"未处理的页面异常：{page_errors}"
            await _shot(page, f"error-{case['id']}")

            # 故障恢复 → 点「重试」→ 错误态撤、列表落定（真数据行或真空态行）
            box = page.locator(ERR_SEL).filter(has_text=case["prefix"])
            await box.get_by_role("button", name="重试").click()
            await box.wait_for(state="detached")
            await _wait_any(page, SETTLED)
            assert armed == ["retry"], "「重试」点击未触发重拉（恢复只能由点击触发）"
            assert await page.locator(BODY).get_by_text("加载失败").count() == 0, "重试成功后仍有「加载失败」"
            assert await _n_loading(page) == 0, "重试落定后仍显示「加载中…」"
            await _shot(page, f"recovered-{case['id']}")
            assert page_errors == [], f"重试后的未处理页面异常：{page_errors}"
        finally:
            await browser.close()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
async def test_browser_admin_list_pending_shows_loading_not_empty(server_url, logged_context, case):
    """主接口挂起（route 持续不回）→ 「加载中…」可见、无空态文案、无错误态；
    放行 → 「加载中…」撤、列表落定（真数据行或真空态行才出现）。"""
    from playwright.async_api import async_playwright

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

            await page.route(re.compile(rf"{re.escape(server_url)}{case['path']}"), _hang)
            await _open_tab(page, server_url, case["tab"], first=True)
            try:
                await page.locator(BODY).get_by_text(LOADING, exact=True).wait_for(state="visible")
                for t in case["forbid"]:
                    assert await page.locator(BODY).get_by_text(t, exact=False).count() == 0, \
                        f"{case['id']}：请求未返回却显示空态文案 {t!r}"
                assert await page.locator(BODY).get_by_text("加载失败").count() == 0, \
                    "挂起期间不得出现错误态"
            except Exception:
                await _shot(page, f"before-pending-{case['id']}")
                raise
            await _shot(page, f"pending-{case['id']}")
            assert page_errors == [], f"挂起期间的未处理页面异常：{page_errors}"

            # 放行（真数据）→ 「加载中…」撤、列表落定
            for route in pending:
                await route.continue_()
            await page.locator(BODY).get_by_text(LOADING, exact=True).wait_for(state="detached")
            await _wait_any(page, SETTLED)
            assert await page.locator(BODY).get_by_text("加载失败").count() == 0, "落定后却有「加载失败」"
            await _shot(page, f"pending-settled-{case['id']}")
            assert page_errors == [], f"落定后的未处理页面异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_admin_list_normal_load_has_no_error(server_url, logged_context):
    """否定路径：不注入故障——三页均正常落定（数据行或真空态行），不得出现
    「加载失败」或「加载中…」残留。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            for i, case in enumerate(CASES):
                await _open_tab(page, server_url, case["tab"], first=(i == 0))
                await _wait_any(page, SETTLED)
                assert await page.locator(BODY).get_by_text("加载失败").count() == 0, \
                    f"{case['id']}：正常加载却有「加载失败」文案"
                assert await _n_loading(page) == 0, f"{case['id']}：正常落定后仍显示「{LOADING}」"
                await _shot(page, f"normal-{case['id']}")
            assert page_errors == [], f"正常加载的未处理异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_admin_list_401_is_left_to_login_gate(server_url, logged_context):
    """401 不算「加载失败」：api() 已派发 wd-unauthorized 交登录门，三页不得显示错误态
    （登录门 overlay 在场，force 点击只为把 tab 挂上）。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            for case in CASES:
                await page.route(re.compile(rf"{re.escape(server_url)}{case['path']}"), _fail_401)
            for i, case in enumerate(CASES):
                await _open_tab(page, server_url, case["tab"], first=(i == 0), force=True)
            await page.wait_for_timeout(1500)
            for case in CASES:
                assert await page.locator(BODY).get_by_text(case["prefix"]).count() == 0, \
                    f"{case['id']}：401 被当成加载失败显示"
            assert await page.get_by_text("加载失败").count() == 0, "401 被当成加载失败显示"
        finally:
            await browser.close()
