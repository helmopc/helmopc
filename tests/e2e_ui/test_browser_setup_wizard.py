"""初始化引导（SetupWizard，v0.9.23）浏览器端到端对赌。

用户 12-23：「新环境 LLM endpoint 填写非常不友好，在后台页配置了半天也没成功，希望有初始化引导页面、内置常用端点」。

契约（/api/setup/* 用 route mock，与机器上真实端点配置无关）：
- /api/setup/status 的 helmopc.configured=false 且未「稍后再说」→ 向导自动打开，第一步列出预设卡（≥8，含 GLM / 自定义）
- 点预设卡 → 第二步；粘密钥 →「测试连接」→ ok 结果框 + 模型下拉；「保存并启用」→ 第三步完成页 + toast；
  apply 请求体 = 预设 id + 预填 base_url + 密钥 + 模型
- 「完成」关闭；「稍后再说」写 localStorage，刷新后不再自动弹；模型库页「初始化引导」按钮能重新唤起
- 390px 视口零横向溢出；全程控制台零 error
撤掉任一 → 对应断言红。
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

STATUS_UNCONF = {"helmopc": {"configured": False, "missing_hint": "未配置模型端点", "provider": "", "base_url": "",
                             "model": "", "key_masked": ""},
                 "claude": {"configured": False, "base_url": "", "model": "", "key_masked": "", "engine_ok": False},
                 "default_engine": "claude", "default_model": None, "models_count": 0, "is_admin": True,
                 "presets_version": 8}
PRESETS = [
    {"id": "glm", "name": "GLM 开放平台（智谱 BigModel）", "provider": "openai_compat",
     "base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4.6", "desc": "国内直连", "key_url": "https://k"},
    {"id": "custom", "name": "自定义 OpenAI 兼容端点", "provider": "openai_compat", "base_url": "", "model": "",
     "desc": "手填", "key_url": "", "custom": True},
]


async def test_browser_setup_wizard_flow(server_url, logged_context):
    from playwright.async_api import async_playwright

    state = {"applied": False, "apply_body": None, "test_bodies": []}
    test_js = "document.documentElement.scrollWidth - document.documentElement.clientWidth"

    async def handle(route):
        req = route.request
        path = urlparse(req.url).path
        if path == "/api/setup/status":
            body = json.dumps({**STATUS_UNCONF, "helmopc": {**STATUS_UNCONF["helmopc"], **(
                {"configured": True, "provider": "openai_compat", "base_url": "https://open.bigmodel.cn/api/paas/v4",
                 "model": "glm-4.6", "key_masked": "***cdef", "missing_hint": None} if state["applied"] else {})}})
            await route.fulfill(status=200, content_type="application/json", body=body)
        elif path == "/api/setup/presets":
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"presets": PRESETS, "claude_code": {"id": "zai-cc", "name": "Z.AI CC",
                                                                                       "provider": "anthropic"}}))
        elif path == "/api/setup/test":
            state["test_bodies"].append(json.loads(req.post_data or "{}"))
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "ok": True, "latency_ms": 123, "models": [{"id": "glm-4.6", "name": "GLM-4.6"}, {"id": "glm-4.5", "name": ""}]}))
        elif path == "/api/setup/apply":
            state["applied"] = True
            state["apply_body"] = json.loads(req.post_data or "{}")
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "ok": True, "model": {"id": 1, "name": "GLM", "is_default": 1, "enabled": 1, "api_key_masked": "***cdef"}}))
        else:
            await route.fallback()

    pw = await async_playwright().start()
    browser = await pw.chromium.launch()
    try:
        ctx = await logged_context(browser)
        page = await ctx.new_page()
        page.set_default_timeout(15000)
        await page.set_viewport_size({"width": 1280, "height": 860})
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route(re.compile(r"/api/setup/"), handle)
        await page.goto(server_url)
        mask = page.locator(".sw-mask")
        await mask.wait_for(state="visible")                       # ① 未配置 → 自动打开
        await page.wait_for_selector("text=选一个模型端点")
        cards = page.locator(".sw-preset")
        assert await cards.count() == 2                            # mock 的预设表
        assert "GLM" in await cards.first.inner_text()
        assert "手填" in await cards.nth(1).inner_text()

        # ② 选 GLM → 第二步：预填地址、粘密钥、测试连接
        await cards.first.click()
        await page.wait_for_selector("text=填密钥并测试")
        assert await page.input_value(".sw-adv input >> nth=0") == "https://open.bigmodel.cn/api/paas/v4"
        await page.fill(".sw-key-row input[type=password]", "sk-e2e-wizard")
        await page.get_by_role("button", name=re.compile("测试连接")).click()
        await page.wait_for_selector(".sw-test.ok")
        assert "123 ms" in await page.inner_text(".sw-test.ok")
        assert state["test_bodies"][0]["base_url"].startswith("https://open.bigmodel.cn") \
            and state["test_bodies"][0]["api_key"] == "sk-e2e-wizard"
        sel = page.locator(".sw-test select")
        assert await sel.locator("option").count() == 2
        assert await sel.input_value() == "glm-4.6"                # 预设模型在列表 → 保持
        # 「保存并启用」前：第三步按钮不在
        assert await page.locator(".sw-done").count() == 0
        await page.get_by_role("button", name="保存并启用").click()
        await page.wait_for_selector(".sw-done")                    # ③ 完成页
        await page.locator(".toast", has_text="已启用").wait_for()
        b = state["apply_body"]
        assert b["preset_id"] == "glm" and b["model"] == "glm-4.6" and b["api_key"] == "sk-e2e-wizard"
        assert b["provider"] == "openai_compat"
        assert "内置引擎" in await page.inner_text(".sw-done")
        await page.get_by_role("button", name="完成").click()
        await mask.wait_for(state="detached")
        assert await page.evaluate("localStorage.getItem('helmopc_setup_skipped')") is None

        # ④ 已配置后手动唤起 → 直接完成页（可改 Claude Code）；「关闭」收起
        await page.evaluate("window.dispatchEvent(new Event('helmopc-open-setup'))")
        await mask.wait_for(state="visible")
        await page.wait_for_selector(".sw-done")
        assert "Z.AI" in await page.inner_text(".sw-cc")
        await page.get_by_role("button", name="关闭").click()
        await mask.wait_for(state="detached")

        # ⑤ 未配置 + 稍后再说：写 localStorage，刷新不再自动弹；事件仍可唤起
        state["applied"] = False
        await page.evaluate("window.dispatchEvent(new Event('helmopc-open-setup'))")
        await mask.wait_for(state="visible")
        await page.wait_for_selector("text=选一个模型端点")
        await page.get_by_role("button", name="稍后再说").click()
        await mask.wait_for(state="detached")
        assert await page.evaluate("localStorage.getItem('helmopc_setup_skipped')") == "1"
        await page.reload()
        await page.wait_for_selector("textarea.cinput, .welcome, .session-head", timeout=15000)
        await page.wait_for_timeout(800)
        assert await mask.count() == 0
        await page.evaluate("localStorage.removeItem('helmopc_setup_skipped')")

        # ⑥ 移动端 390px：唤起 → 零横向溢出，预设单列
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.evaluate("window.dispatchEvent(new Event('helmopc-open-setup'))")
        await mask.wait_for(state="visible")
        await page.wait_for_timeout(300)
        assert await page.evaluate(test_js) <= 0
        assert await page.locator(".sw-preset").first.is_visible()

        assert not errors, errors
        await ctx.close()
    finally:
        await browser.close()
        await pw.stop()


async def test_browser_unconfigured_send_opens_wizard(server_url, logged_context, client):
    """A6：发消息撞「未配端点」400 → 不再是死文案 alert，而是带「打开初始化引导」按钮的确认框；
    点按钮 → 向导打开；取消 → 草稿仍在输入框。"""
    from playwright.async_api import async_playwright

    r = await client.post("/api/sessions", json={"title": "未配端点的任务"})
    sid = r.json()["session"]["id"]
    pw = await async_playwright().start()
    browser = await pw.chromium.launch()
    try:
        ctx = await logged_context(browser)
        page = await ctx.new_page()
        page.set_default_timeout(15000)
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        # 用户已「稍后再说」过（否则首跑向导会自动开，与本用例的 400 路径无关）
        await page.add_init_script(f"localStorage.setItem('helmopc_sid', {json.dumps(sid)});"
                                   "localStorage.setItem('helmopc_setup_skipped', '1');")
        posts = {"n": 0}

        async def _msgs(route):
            posts["n"] += 1
            await route.fulfill(status=400, content_type="application/json",
                                body=json.dumps({"detail": "未配置模型端点——loadn 引擎不知道该连哪个 LLM。修复：编辑 config.yaml 的 engines.helmopc 段。"}))
        await page.route(re.compile(r"/api/sessions/[^/]+/messages$"), _msgs)
        await page.route(re.compile(r"/api/setup/status"), lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(STATUS_UNCONF)))
        await page.route(re.compile(r"/api/setup/presets"), lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps({"presets": PRESETS, "claude_code": {"id": "zai-cc", "name": "Z.AI CC", "provider": "anthropic"}})))
        await page.goto(server_url)
        await page.wait_for_selector("textarea.cinput")
        await page.fill("textarea.cinput", "这条消息发不出去")
        await page.keyboard.press("Enter")
        dlg = page.locator(".modal", has_text="还没有配置模型端点")
        await dlg.wait_for()
        assert await page.get_by_role("button", name="打开初始化引导").count() == 1
        # 先取消：向导不开，草稿回填
        await dlg.locator("button.ghost").click()
        await dlg.wait_for(state="detached")
        assert await page.locator(".sw-mask").count() == 0
        assert "这条消息发不出去" in await page.input_value("textarea.cinput")
        # 再发（对话框关了焦点不在输入框——先点回输入框；Composer 对同文本 400ms 内去重，
        # 快机上「取消→重发」整段可能 <400ms 被当双击吞掉，等过了窗口再发）
        await page.wait_for_timeout(500)
        await page.click("textarea.cinput")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(600)
        assert posts["n"] == 2, f"第二次发送应再发一次 POST（实际 {posts['n']}）"
        dlg = page.locator(".modal", has_text="还没有配置模型端点")
        await dlg.wait_for()
        await page.get_by_role("button", name="打开初始化引导").click()
        await page.locator(".sw-mask").wait_for(state="visible")
        await page.wait_for_selector("text=选一个模型端点")
        # 本用例故意让 POST 回 400：浏览器自带的「Failed to load resource: 400」是网络层日志，不是应用错误
        app_errors = [e for e in errors if "status of 400" not in e]
        assert not app_errors, app_errors
        await ctx.close()
    finally:
        await browser.close()
        await pw.stop()
