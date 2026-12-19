"""右栏四处加载失败的红字错误态（LB-030 / LB-031 / LB-032 / LB-033 对赌）。

RightPanel 与 PropertiesPanel 四处拉取此前吞错：①文件树 GET /api/sessions/{sid}/tree
失败整块空白（LB-030）；②记忆 GET …/memory 失败落「（暂无记忆…）」空态（LB-031）；
③快照 GET …/snapshots 失败落「（暂无快照…）」空态（LB-032）；④属性面板「安全与外联」
GET …/egress 与「资源与 MCP」GET /api/tools 失败静默、未加载的 null 渲染成
「出口模式 - · 白名单 0 域」「（未配置全局 MCP server）」（LB-033）——与全站
「<模块>加载失败：<原因>」+ 重试的口径不一致。用例对四处分别注入 500：红字可见、
带原因、每个错误框内恰好一个「重试」、不得出现空态文案/「-」；点「重试」解除注入后
恢复；否定路径：不注入时四处均不得出现「加载失败」（外联区不得渲染「-」）；
401 交登录门（不算加载失败）。撤掉修复 → 注入用例红。
注入的解除只由「重试」点击触发（页面侧 capture 监听回传 armed）：文件树有 8s 轮询，
靠 unroute 恢复时轮询可能抢在点击前自愈、按钮随即卸载（同 test_browser_list_error_state）。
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

INJECTED = "注入的服务端故障（LB-030~033 对赌）"
ERR_SEL = ".admin-msg.err"
PANEL = "aside.right-panel"
# 注入接口路径正则（拼在 server_url 后）
P_TREE = r"/api/sessions/[^/]+/tree(\?.*)?$"
P_MEMORY = r"/api/sessions/[^/]+/memory(\?.*)?$"
P_SNAPS = r"/api/sessions/[^/]+/snapshots(\?.*)?$"
P_TOOLS = r"/api/tools(\?.*)?$"
P_EGRESS = r"/api/sessions/[^/]+/egress(\?.*)?$"
# 每个错误框：(红字前缀, 所在属性分区标题或 None=工作区子 tab, 重试恢复后的标志 selector 列表)
CASES = [
    dict(id="files", paths=[P_TREE], tab="工作区", sub="文件",
         forbid=["该筛选条件下工作区暂无文件"],
         boxes=[("文件树加载失败", None, [".file-tree .fn"])]),
    dict(id="memory", paths=[P_MEMORY], tab="工作区", sub="记忆",
         forbid=["暂无记忆"],
         boxes=[("记忆加载失败", None, [".ws-memory .hub-card", ".ws-memory .panel-empty"])]),
    dict(id="snapshots", paths=[P_SNAPS], tab="工作区", sub="历史",
         forbid=["暂无快照"],
         boxes=[("快照加载失败", None, [".ws-snaps .hub-card", ".ws-snaps .panel-empty"])]),
    dict(id="properties", paths=[P_TOOLS, P_EGRESS], tab="属性", sub=None,
         forbid=["出口模式", "（全局 -）", "白名单 0 域", "（未配置全局 MCP server）"],
         boxes=[("安全与外联加载失败", "安全与外联", ["text=出口模式"]),
                ("资源与 MCP 加载失败", "资源与 MCP", ["text=管理全局 MCP"])]),
]
# 设了才落截图（修复班的修前/修后证据）；常规全量不写盘
SHOT_DIR = Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None


def _gate_500(armed: list):
    """GET → 500，直到「重试」被点（armed）才放行。文件树的 8s 轮询也会重拉：若靠
    unroute 恢复，轮询可能先于点击自愈、按钮随即卸载，所以恢复只能由点击触发。"""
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


async def _seed_session(client) -> str:
    """自建会话（sub- 前缀）+ 上传一个文件：文件树恢复后须有节点可验。"""
    r = await client.post("/api/sessions", json={"title": f"sub-fix-rightpanel-{int(time.time()) % 100000}"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    r = await client.post(f"/api/sessions/{sid}/upload",
                          files={"file": ("sub-fix-rightpanel-note.md",
                                          b"# sub-fix-rightpanel\n\nseed file.\n", "text/markdown")})
    assert r.status_code < 300, r.text
    return sid


async def _shot(page, name: str) -> None:
    if SHOT_DIR:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOT_DIR / f"rightpanel-{name}.png"), full_page=True)


async def _click(page, sel: str, force: bool = False) -> None:
    """force=False → 真实坐标点击（过命中检查）。
    force=True → DOM 级点击（el.click()）。登录门 overlay 随每次 401 **开又合**（api() 派发
    wd-unauthorized → setOpen(true) → probe 探到已登录 → setOpen(false)），而坐标点击的
    force 只是跳过命中检查、并不穿透遮罩——点到正开着的门上，tab 没切、面板不渲染，
    下游 get_attribute 等 20s 超时（v0.9.11 CI webui 红的根因：门开着的时间窗随机器负载
    变化，本地空闲恰好躲过）。el.click() 直接派发到目标节点，React onClick 照常，与门开合无关。"""
    if force:
        await page.locator(sel).first.evaluate("el => el.click()")
    else:
        await page.click(sel)


async def _expand_section(page, title: str, force: bool = False) -> None:
    """属性面板低频分区默认收起（PP-11）：点标题展开，错误态/数据才在画面内。
    展开后核验 class：上方分区的错误态/数据到达会改变高度、挤走下方标题，点击偶发
    落空（实测「资源与 MCP」点后仍 collapsed）→ 未展开则重点，最多 3 次。"""
    sec = page.locator(".props-section", has_text=title).first
    await sec.wait_for(state="attached")
    for _ in range(3):
        if "collapsed" not in (await sec.get_attribute("class") or ""):
            return
        if force:
            await sec.locator(".props-sec-head").evaluate("el => el.click()")
        else:
            await sec.locator(".props-sec-head").click()
        await page.wait_for_timeout(200)
    cls = await sec.get_attribute("class") or ""
    assert "collapsed" not in cls, f"分区「{title}」展开失败（class={cls!r}）"


async def _open_panel(page, server_url: str, sid: str, case: dict, force: bool = False) -> None:
    await page.add_init_script(f"localStorage.setItem('helmopc_sid', {json.dumps(sid)});")
    await page.goto(f"{server_url}/", wait_until="domcontentloaded")
    await page.wait_for_selector(PANEL, timeout=15000)
    await page.wait_for_timeout(800)
    await _click(page, f".panel-tabs .tab:has-text('{case['tab']}')", force=force)
    if case["sub"]:
        await page.wait_for_timeout(300)
        await _click(page, f".ws-subtabs button:has-text('{case['sub']}')", force=force)
    else:
        await page.wait_for_timeout(300)     # 让首屏拉取落地再展开分区（布局稳定）
    for _prefix, sec, _ok in case["boxes"]:
        if sec:
            await _expand_section(page, sec, force=force)


async def _wait_any(page, sels: list) -> None:
    last = None
    for s in sels:
        try:
            await page.locator(s).first.wait_for(state="visible", timeout=8000)
            return
        except Exception as e:  # noqa: BLE001 — 换下一个候选标志
            last = e
    raise AssertionError(f"重试后未见恢复标志 {sels}：{last}")


async def _assert_error_state(page, case: dict) -> None:
    n_retry = 0
    for prefix, _sec, _ok in case["boxes"]:
        box = page.locator(ERR_SEL).filter(has_text=prefix)
        await box.wait_for(state="visible")
        text = (await box.inner_text()).strip()
        assert "加载失败" in text, f"错误态缺「加载失败」口径：{text!r}"
        assert INJECTED in text, f"错误态未带原因（期望含 {INJECTED!r}）：{text!r}"
        n = await box.get_by_role("button", name="重试").count()
        assert n == 1, f"{prefix}：错误框内应恰好一个「重试」，实得 {n}"
        n_retry += n
    # 每个失败模块各一个重试，不多不少
    assert await page.get_by_role("button", name="重试").count() == n_retry, "重试按钮数与失败模块数不符"
    for t in case["forbid"]:
        # 失败不得停在加载态、不得伪装成空态、不得把未加载渲染成「-」/0 域
        assert await page.locator(PANEL).get_by_text(t, exact=False).count() == 0, \
            f"{case['id']}：加载失败却显示 {t!r}"
    await _shot(page, f"error-{case['id']}")


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
async def test_browser_rightpanel_load_failure_shows_error_not_empty(
        server_url, logged_context, client, case):
    from playwright.async_api import async_playwright

    sid = await _seed_session(client)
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
            for p in case["paths"]:
                await page.route(re.compile(rf"{re.escape(server_url)}{p}"), handler)
            try:
                await _open_panel(page, server_url, sid, case)
                await _assert_error_state(page, case)
            except Exception:
                # 未修复构建（撤修复必红）：把停在空白/空态/「-」的现场留成修前证据
                await _shot(page, f"before-{case['id']}")
                raise
            assert page_errors == [], f"未处理的页面异常：{page_errors}"

            # 故障恢复 → 逐个点「重试」→ 数据回来、错误态撤。
            # 注入只由点击解除：文件树轮询不能抢在点击前自愈
            for prefix, _sec, ok in case["boxes"]:
                box = page.locator(ERR_SEL).filter(has_text=prefix)
                await box.get_by_role("button", name="重试").click()
                await box.wait_for(state="detached")
                await _wait_any(page, ok)
            assert len(armed) == len(case["boxes"]), "「重试」点击未触发重拉（恢复只能由点击触发）"
            assert await page.locator(PANEL).get_by_text("加载失败").count() == 0, "重试成功后仍有「加载失败」"
            if case["id"] == "properties":
                # 恢复后出的是真实数据，不是未加载占位
                assert await page.get_by_text("（全局 -）").count() == 0, "恢复后出口模式仍是「-」"
            await _shot(page, f"recovered-{case['id']}")
            assert page_errors == [], f"重试后的未处理页面异常：{page_errors}"
        finally:
            await browser.close()


async def test_browser_rightpanel_normal_load_has_no_error(server_url, logged_context, client):
    """否定路径：不注入故障——工作区三子 tab 与属性两分区均正常出数，不得出现「加载失败」，
    外联区不得把已加载的数据渲染成「-」。"""
    from playwright.async_api import async_playwright

    sid = await _seed_session(client)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await _open_panel(page, server_url, sid, CASES[0])
            await _wait_any(page, [".file-tree .fn"])
            for case in CASES[1:3]:
                await page.click(f".ws-subtabs button:has-text('{case['sub']}')")
                await _wait_any(page, case["boxes"][0][2])
            # 属性 tab：两分区展开后出真实数据
            await page.click(".panel-tabs .tab:has-text('属性')")
            for _prefix, sec, ok in CASES[3]["boxes"]:
                await _expand_section(page, sec)
                await _wait_any(page, ok)
            assert await page.locator(PANEL).get_by_text("加载失败").count() == 0, "正常加载却有「加载失败」文案"
            assert await page.get_by_text("（全局 -）").count() == 0, "已加载却渲染「（全局 -）」占位"
            egress = page.locator(".props-section", has_text="安全与外联").first
            assert await egress.get_by_text("加载中…").count() == 0, "外联数据到齐后仍停在「加载中…」"
            await _shot(page, "normal-all")
        finally:
            await browser.close()


async def test_browser_rightpanel_401_is_left_to_login_gate(server_url, logged_context, client):
    """401 不算「加载失败」：api() 已派发 wd-unauthorized 交登录门，右栏四处不得显示错误态。"""
    from playwright.async_api import async_playwright

    sid = await _seed_session(client)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            for p in [P_TREE, P_MEMORY, P_SNAPS, P_TOOLS, P_EGRESS]:
                await page.route(re.compile(rf"{re.escape(server_url)}{p}"), _fail_401)
            # 登录门随每次 401 开又合：用 DOM 级点击（_click force=True）切 tab/展开分区——
            # 坐标点击会落到正开着的遮罩上，tab 没切、面板不渲染（CI v0.9.11 webui 红）
            await _open_panel(page, server_url, sid, CASES[0], force=True)
            for sub in ("记忆", "历史"):
                await _click(page, f".ws-subtabs button:has-text('{sub}')", force=True)
            await _click(page, ".panel-tabs .tab:has-text('属性')", force=True)
            for _prefix, sec, _ok in CASES[3]["boxes"]:
                await _expand_section(page, sec, force=True)
            await page.wait_for_timeout(1500)
            assert await page.locator(PANEL).get_by_text("加载失败").count() == 0, "401 被当成加载失败显示"
        finally:
            await browser.close()
