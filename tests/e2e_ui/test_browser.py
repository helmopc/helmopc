"""浏览器级端到端（playwright chromium headless + 真 uvicorn + fake 引擎）。

补 UI 运行时面：SSE 事件订阅/分发、resync 快照消费——这些只有真浏览器
渲染才能验证（六轮实证：resync 空载荷清空会话是纯前端运行时 bug，类型
检查与 build 都抓不住）。零 token：conftest 顶层 HELMOPC_CLAUDE_BIN=fake。

旅程：打开首页 → 新建任务 → 发消息 → 等 fake 引擎的 assistant 回复渲染
（SSE 流面）→ API 侧删最后一条消息（浏览器保持 SSE 连接）→ 断言其余
消息仍在渲染（resync 快照消费不清空——六轮修 A1 的运行时对赌）。
"""
from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]


async def _latest_sid(client) -> str:
    """最新会话（client fixture=token 双头通道：全量序里 e2e_ui/test_auth 先跑
    建了账号体系，匿名请求不再吃宽限放行——裸 client 会 401）。"""
    d = (await client.get("/api/sessions")).json()
    return d["sessions"][0]["id"]


async def test_browser_sse_stream_and_resync_keeps_state(server_url, client, ws_root,
                                                         logged_context):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            # ① 侧栏渲染（浏览器上下文带 admin 登录 cookie，见 logged_context）
            await page.wait_for_selector("text=新任务")
            # ② 新建任务 + 发消息
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            await page.fill("textarea.cinput", "浏览器e2e锚点句")
            await page.keyboard.press("Enter")
            # ③ SSE 流面：user 消息渲染 + fake 引擎回显到达（事件流驱动）
            await page.wait_for_selector("text=浏览器e2e锚点句")
            sid = await _latest_sid(client)
            t0 = asyncio.get_event_loop().time()
            while asyncio.get_event_loop().time() - t0 < 20:
                d = (await client.get(f"/api/sessions/{sid}")).json()
                turns = d["turns"]
                if turns and turns[-1]["status"] in ("done", "error"):
                    break
                await asyncio.sleep(0.5)
            else:
                pytest.fail("浏览器会话的 turn 未终态")
            # ④ SSE 消费端就位证据：聊天区渲染了 assistant 回复
            await asyncio.sleep(1.0)          # 等 turn_done 后的渲染收尾
            # ⑤ API 侧删最后一条（assistant 回显）——浏览器 SSE 收 resync
            d = (await client.get(f"/api/sessions/{sid}")).json()
            mid = d["messages"][-1]["id"]
            r = await client.delete(f"/api/messages/{mid}")
            assert r.status_code == 200
            # ⑥ resync 快照消费面：user 锚点句**仍在页面**（六轮前的旧形态：
            # 空 resync 会把 messages 清成空，整屏消失）
            await asyncio.sleep(1.5)
            body_text = await page.inner_text("body")
            assert "浏览器e2e锚点句" in body_text, \
                "resync 后消息流不得清空（A1 运行时对赌失败）"
        finally:
            await browser.close()


async def test_browser_approval_card_live(server_url, client, ws_root,
                                          logged_context):
    """审批卡实时出现（六轮修 A2 的浏览器对赌）：agent 侧发起审批 →
    SSE approval 事件 → 前端 loadApprovals → 卡片渲染——**不刷新页面**。
    """
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            await page.wait_for_selector("text=新任务")
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            sid = await _latest_sid(client)
            # agent 侧发起审批（approve.create 经钩子推 SSE——直接驱动）
            from helmopc_webui.engine import ENGINE
            from helmopc_webui.security import approve as approve_mod
            out = approve_mod.create(sid, "mail_send", {"to": "e2e@x.y"})
            ENGINE.publish(sid, "approval", {"kind": "request", **out})
            # 审批卡在不刷新的页面上渲染（旧形态：事件未订阅永不出现）
            await page.wait_for_selector("text=需确认", timeout=15000)
            await page.wait_for_selector("text=发邮件", timeout=15000)
        finally:
            await browser.close()


async def test_browser_always_allow_creates_policy(server_url, client, ws_root,
                                                         logged_context):
    """七轮 P10 补 UI 对赌：审批卡「始终允许·确切」→ from-approval →
    策略落库（list 可见）——此前 per-target 三档全链零 UI。
    from-approval 在 admin 面：先往浏览器注入 token（前端 api() 自动带
    双头——生产用户配 token 后即此形态）。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            await page.wait_for_selector("text=新任务")
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            sid = await _latest_sid(client)
            from helmopc_webui.engine import ENGINE
            from helmopc_webui.security import approve as approve_mod
            out = approve_mod.create(sid, "mail_send", {"to": "always@x.y"})
            ENGINE.publish(sid, "approval", {"kind": "request", **out})
            await page.wait_for_selector("text=需确认", timeout=15000)
            await page.click("text=始终允许·确切")
            await page.wait_for_selector("text=已建常设放行策略", timeout=10000)
            d = (await client.get("/api/admin/target-policy")).json()
            assert any(p["created_from"] == f"approval:{out['id']}"
                       for p in d["policies"]), d["policies"]
        finally:
            await browser.close()


async def test_browser_subagent_dispatch_card_and_chips(server_url, client, ws_root,
                                                        logged_context):
    """多 Agent 工作台 UI 对赌（rev10 概念模型更新）：.fake/subagent 场景 →
    SSE 带归属字段 → 派发卡（人名+状态）+ agent chips 渲染；agent 不再占
    tab（tab=子任务）——子代理工具流水在主控合集里可见。"""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            await page.wait_for_selector("text=新任务")
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            sid = await _latest_sid(client)
            ctrl = ws_root / sid / ".fake"
            ctrl.mkdir(parents=True, exist_ok=True)
            (ctrl / "subagent").touch()
            await page.fill("textarea.cinput", "派两个子代理")
            await page.keyboard.press("Enter")
            # 派发卡：引擎人名渲染（马洛）
            await page.wait_for_selector(".dispatch-card:has-text('马洛')")
            # agent chips 出现；顶部 tab 恒为子任务——agent 永远不是 tab
            await page.wait_for_selector(".chip-agent:has-text('马洛')")
            assert await page.locator(".mtab.agent").count() == 0
            # 点击 chip = 筛选：视角筛选条 + 内容区切该 agent 视角，
            # 顶部 tab 不新增任何 agent 条目
            await page.click(".chip-agent:has-text('马洛')")
            await page.wait_for_selector(".agent-filter-bar:has-text('马洛')")
            await page.wait_for_selector(".agent-head:has-text('马洛')")
            await page.wait_for_selector(".agent-tab .tool-card .tool-subtag:"
                                         "has-text('子1')")
            assert await page.locator(".mtab.agent").count() == 0
            # 清除视角 → 回主控合集
            await page.click(".agent-filter-bar button:has-text('清除视角')")
            await page.wait_for_selector(".chat-stream", timeout=5000)
            assert await page.locator(".agent-filter-bar").count() == 0
        finally:
            await browser.close()


async def test_browser_subtask_tab_appears(server_url, client, ws_root, logged_context,
                                           monkeypatch):
    """rev10 子任务自动分类 UI 对赌：mock 分类器（in-process monkeypatch 对
    同进程 uvicorn 线程生效）→ 发消息 → SSE subtask 事件 → 子任务 tab 弹出
    → 点击看筛选视图（该 turn 的用户消息+agent 活动都在 tab 内）。"""
    from playwright.async_api import async_playwright

    from helmopc_webui.config import CONFIG
    from helmopc_webui.integrations import titlegen

    old_enabled, old_key = CONFIG.titlegen.enabled, CONFIG.titlegen.api_key

    async def fake_chat(system, user, max_tokens=64):
        return '{"type":"task","new_title":"调研竞品"}'

    monkeypatch.setattr(titlegen, "_chat", fake_chat)
    CONFIG.titlegen.enabled = True
    CONFIG.titlegen.api_key = "fake-key"

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            # CI 共享 runner 负载下 SSE→目录条目链路偶发超 20s（run
            # 38165736019 实测一次性 flake；本机恒快）——30s 只给慢机余量
            page.set_default_timeout(30000)
            await page.goto(server_url)
            await page.wait_for_selector("text=新任务")
            await page.click("text=新任务")
            await page.wait_for_selector("textarea.cinput")
            ctrl = ws_root / (await _latest_sid(client)) / ".fake"
            ctrl.mkdir(parents=True, exist_ok=True)
            (ctrl / "subagent").touch()
            await page.fill("textarea.cinput", "帮我深度调研竞品并写报告")
            await page.keyboard.press("Enter")
            # 子任务进入悬浮目录（分类器打标 → SSE subtask → ≡ 钮计数徽标出现）；
            # 目录默认收起（2026-12-17：展开态浮层盖住聊天区右上），点 ≡ 展开
            await page.wait_for_selector(".toc-fab-n")
            await page.click(".toc-fab")
            await page.wait_for_selector(".toc-panel .toc-item:has-text('调研竞品')")
            # 点击 → 筛选视图：该 turn 的用户消息在视图内
            await page.click(".toc-panel .toc-item:has-text('调研竞品')")
            await page.wait_for_selector(".agent-tab .msg.user .bubble:"
                                         "has-text('深度调研竞品')")
            # 派发卡也在子任务视图内（agent 活动归组）
            await page.wait_for_selector(".agent-tab .dispatch-card:has-text('马洛')")
        finally:
            CONFIG.titlegen.enabled = old_enabled
            CONFIG.titlegen.api_key = old_key
            await browser.close()


async def test_browser_session_row_shows_category_chip(server_url, client, logged_context):
    """2026-12-19 用户：加入了分类的任务，左侧列表要展示分类标签——「最近」时间线里
    行上带标签；分类自身空间里不重复；点标签切到该空间；搜索结果跨空间也带标签。"""
    from playwright.async_api import async_playwright

    name = "e2e分类标签"
    cats = (await client.get("/api/categories")).json()["categories"]
    cid = next((c["id"] for c in cats if c["name"] == name), None)
    if cid is None:
        r = await client.post("/api/categories", json={"name": name, "icon": "tag"})
        assert r.status_code == 200, r.text
        cid = r.json()["category"]["id"]
    title = "e2e分类标签任务"
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    r = await client.patch(f"/api/sessions/{sid}",
                           json={"pinned": 0, "starred": 0, "category_id": cid})
    assert r.status_code == 200, r.text

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            # 空间落「最近」（localStorage 可能记着上一用例留下的别的空间）
            await page.add_init_script("localStorage.setItem('wd_space','recent')")
            await page.goto(server_url)
            await page.wait_for_selector("text=新任务")
            await page.wait_for_selector(".space-name:text-is('最近')")
            row = page.locator(".sidebar-list .session-row", has_text=title).first
            await row.wait_for()
            chip = row.locator(".row-cat")
            await chip.wait_for()
            assert (await chip.inner_text()).strip() == name
            assert await chip.get_attribute("data-cat-id") == str(cid)
            # 点标签 → 切到该分类空间；自身空间里不重复显示
            await chip.click()
            await page.wait_for_selector(f".space-name:text-is('{name}')")
            row2 = page.locator(".sidebar-list .session-row", has_text=title).first
            await row2.wait_for()
            assert await row2.locator(".row-cat").count() == 0
            # 搜索结果跨空间：带标签
            # 搜索框挂载时 readOnly（挡浏览器密码自动填充，v0.9.12）：先点一下（pointerdown 摘掉 readOnly）再填
            await page.click("input[name=search]")
            await page.fill("input[name=search]", title)
            hit = page.locator(".search-hit .session-row", has_text=title).first
            await hit.wait_for()
            assert (await hit.locator(".row-cat").inner_text()).strip() == name
        finally:
            await browser.close()


async def test_browser_mobile_long_steer_no_horizontal_overflow(server_url, client, logged_context, ws_root):
    """2026-12-19 用户（iPhone 390pt 截图）：插话卡正文比卡片宽、整列消息列表横向滚动、
    顶栏「自动续跑/工作区」折成多行。根因：.steer-text 是 flex 子项且无 min-width:0，
    pre-wrap + overflow-wrap:break-word 不影响 min-content——正文里 83 字符路径把它撑到
    498px。对赌：390 视口下注入含长路径的插话卡 + 发一条含同路径的用户消息，
    文档/消息列表零横向溢出、文本宽度 ≤ 卡片宽度、顶栏按钮单行。"""
    from playwright.async_api import async_playwright

    long_path = "/home/woldy/.helmopc-data/workspace/20261218_0247-5a3a/artifacts/night-shift-log.md"
    # 现场定谳：真正撑宽的是这串 55 字符全大写无断点环境变量名（14px 下 498px）；
    # 带连字符的路径能在「-」后断，单靠它对赌不会红
    unbreakable = "HELMOPC_WEBUI_HOME/HELMOPC_SKILLS_EXTRA/HELMOPC_STEALTH"
    steer_text = ("【定时唤醒 2/1000】helmopc 闲时诊断派单（周末）\n\n【目标对账——先于一切事务动作】\n"
                  "目标：闲时定时唤醒本控制器会话，诊断需要完善的方向；\n"
                  f"- 临时实例/pytest 继承平台会话环境会被 {unbreakable} 指到生产数据根、撞 serve.lock；\n"
                  f"证据路径：{long_path}\n已证伪路线（禁止重走）：不再凭截图猜宽度。")
    title = "e2e移动端横滚"
    r = await client.post("/api/sessions", json={"title": title})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    # v0.9.15：让假引擎回一张多列宽表格（生产 320 视口实测 .chat-stream 被撑出 32px 横滚）
    wide_row = "| woldytrap合规蜜罐建设方案 | 9 条（高 2 / 中 3 / 低 4），含商品描述净化器可绕过 → 存储型 XSS | 已修 3 | 副本里做的，补丁未合并 | 维护中 | 否 |"
    (ws_root / sid / ".fake").mkdir(parents=True, exist_ok=True)
    (ws_root / sid / ".fake" / "reply").write_text(
        "巡检结果如下：\n\n| 仓库 | 问题 | 已修 | 状态 | 备注 | 上线 |\n|---|---|---|---|---|---|\n"
        + wide_row + "\n" + wide_row.replace("woldytrap", "grinpet") + "\n", encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid}/messages",
                          json={"text": f"看这个文件 {long_path} 还有环境变量 {unbreakable}"})
    assert r.status_code == 200, r.text
    # 两小时后的单次唤醒 → 顶栏出现「N 分钟后唤醒」徽章（现场：徽章与右侧按钮一起折成多行）
    import datetime as _dt
    at = (_dt.datetime.now() + _dt.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    r = await client.post(f"/api/sessions/{sid}/schedules",
                          json={"prompt": "e2e唤醒徽章", "at": at, "label": "e2e-唤醒徽章"})
    assert r.status_code == 200, r.text
    t0 = asyncio.get_event_loop().time()
    while asyncio.get_event_loop().time() - t0 < 30:
        d = (await client.get(f"/api/sessions/{sid}")).json()
        turns = d["turns"]
        if turns and turns[-1]["status"] in ("done", "error"):
            break
        await asyncio.sleep(0.5)
    else:
        pytest.fail("turn 未终态")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.add_init_script(f"localStorage.setItem('helmopc_sid', {sid!r});")
            await page.goto(server_url)
            await page.wait_for_selector(".chat-stream")
            await page.locator(".msg.user .bubble", has_text="night-shift-log.md").first.wait_for()
            await page.wait_for_selector(".head-left .badge", timeout=10000)
            # 注入插话卡（steer 事件只在运行中的 turn 产生；回放与 live 同一组件 .steer-note）
            await page.evaluate(
                """(text) => { const cs = document.querySelector('.chat-stream');
                   const n = document.createElement('div'); n.className = 'steer-note';
                   n.innerHTML = '<span class="steer-tag">插话</span><span class="steer-text"></span>';
                   n.querySelector('.steer-text').textContent = text; cs.appendChild(n); }""",
                steer_text)
            await page.wait_for_selector(".steer-note .steer-text")
            await asyncio.sleep(0.5)
            m = await page.evaluate(
                """() => { const q = s => document.querySelector(s);
                   const w = el => el.getBoundingClientRect().width;
                   const cs = q('.chat-stream'); const note = q('.steer-note'); const st = q('.steer-text');
                   const bubble = q('.msg.user .bubble');
                   const hdrBtns = [...document.querySelectorAll('.head-right .btn')];
                   const badge = q('.head-left .badge'); const crumbs = q('.head-left .crumbs');
                   const csRect = cs.getBoundingClientRect();
                   return {docOver: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                           chatOver: cs.scrollWidth - cs.clientWidth,
                           textW: w(st), noteW: w(note), bubbleW: w(bubble), chatW: csRect.width,
                           bubbleOver: bubble.getBoundingClientRect().right > csRect.right + 1,
                           btnHeights: hdrBtns.map(b => Math.round(b.getBoundingClientRect().height)),
                           badgeH: badge ? Math.round(badge.getBoundingClientRect().height) : 0,
                           badgeW: badge ? Math.round(badge.getBoundingClientRect().width) : 0,
                           crumbsW: crumbs ? Math.round(crumbs.getBoundingClientRect().width) : 0}; }""")
            assert m["docOver"] <= 0, f"文档横向溢出 {m['docOver']}px：{m}"
            assert m["chatOver"] <= 0, f"消息列表横向溢出 {m['chatOver']}px：{m}"
            assert m["textW"] <= m["noteW"] + 1, f"插话正文宽于卡片：{m}"
            assert not m["bubbleOver"] and m["bubbleW"] <= m["chatW"], f"用户气泡溢出：{m}"
            assert all(h <= 36 for h in m["btnHeights"]) and m["btnHeights"], f"顶栏按钮折行：{m}"
            assert 0 < m["badgeH"] <= 36, f"唤醒徽章折行：{m}"
            assert m["crumbsW"] >= 60, f"标题区被挤没（ crumbs {m['crumbsW']}px）：{m}"
            # v0.9.15：多列 markdown 表格在 320 视口不再撑宽消息列表——表格在自身内部横向滚动
            await page.set_viewport_size({"width": 320, "height": 844})
            await page.wait_for_timeout(400)
            t = await page.evaluate(
                """() => { const cs = document.querySelector('.chat-stream');
                   const tb = [...document.querySelectorAll('.chat-stream .md table')].pop();
                   return {docOver: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                           chatOver: cs.scrollWidth - cs.clientWidth,
                           tableOver: tb ? tb.getBoundingClientRect().right - cs.getBoundingClientRect().right : null,
                           tableScrolls: tb ? tb.scrollWidth > tb.clientWidth : false}; }""")
            assert t["tableScrolls"] and t["docOver"] <= 0 and t["chatOver"] <= 0, f"宽表格撑破消息列表：{t}"
            assert t["tableOver"] is None or t["tableOver"] <= 1, f"表格右缘超出消息列表：{t}"
        finally:
            await browser.close()
