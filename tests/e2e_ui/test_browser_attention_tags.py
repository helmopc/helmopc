"""侧栏关注点胶囊（v0.9.23）浏览器端到端对赌。

用户 12-23：「会话多了经常忽略其它会话状态——待审批的没及时看审批码就失效了；待裁决、规划卡待确认也一样，
希望左侧任务列表 tag 式标记」。数据源 = /api/sessions 的 attention（10s 轮询即巡检）。

契约：
- 会话有未过期 pending 审批 → 行上出现红胶囊「审批 N M′」，title 含「分钟后失效」；批准后下一轮刷新消失
- 【等待用户裁决】入账 → 琥珀「裁决 N」；回复后消失
- kv plan:<sid> 在场 → 靛「规划」；decide（删 kv）后消失
- 项目组头汇总子任务（折叠也能看到）；点胶囊=打开会话
- 390px：只留图标+数（.row-attn-name 隐藏），零横向溢出
撤掉任一 → 对应断言红。
"""
from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

import time

TS = int(time.time() * 1000)


async def _flush(page):
    """不等 10s 轮询：触发 visibilitychange 让列表立刻重拉（App 的回焦即刷路径）。"""
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await page.wait_for_timeout(500)


async def test_browser_attention_tags(server_url, logged_context, client):
    from playwright.async_api import async_playwright

    from helmopc_webui import confirmations as cf
    from helmopc_webui import db as db_mod
    from helmopc_webui.security import approve

    title = f"关注点-{TS}"
    sid = (await client.post("/api/sessions", json={"title": title})).json()["session"]["id"]
    proj = f"关注项目-{TS}"
    pid = (await client.post("/api/projects", json={"title": proj})).json()["project"]["id"]
    kid = (await client.post("/api/sessions", json={"project_id": pid, "title": f"子任务-{TS}"})).json()["session"]["id"]

    pw = await async_playwright().start()
    browser = await pw.chromium.launch()
    try:
        ctx = await logged_context(browser)
        page = await ctx.new_page()
        page.set_default_timeout(15000)
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(server_url)
        row = page.locator(".sidebar-list > .session-row", has_text=title)
        await row.wait_for()
        assert await row.locator(".row-attn").count() == 0                       # 基线无胶囊

        # ① 待审批：API 建卡 → 一轮刷新内出现红胶囊（带剩余分钟 + title）
        a = approve.create(sid, "bash_allow", {"prefix": ["ls"]}, "e2e 关注点", ttl_s=600)
        await _flush(page)
        chip = row.locator(".row-attn.appr")
        await chip.wait_for()
        assert await chip.get_attribute("data-n") == "1"
        txt = await chip.inner_text()
        assert "审批" in txt and "1" in txt and "′" in txt, txt
        assert "分钟后失效" in (await chip.get_attribute("title") or "")
        # 点胶囊=打开会话（行高亮）
        await chip.click()
        await page.wait_for_selector("textarea.cinput")
        assert "current" in (await row.get_attribute("class") or "")
        # 批准 → 下一轮刷新消失
        assert approve.decide(a["id"], approve=True)["ok"]
        await _flush(page)
        await chip.wait_for(state="detached")

        # ② 待裁决：入账 → 琥珀胶囊；回复（置 replied）→ 消失
        assert cf.record_from_reply(sid, 1, "做完了。\n\n【等待用户裁决】\n1. **是否发版**：现在发？") == 1
        await _flush(page)
        chip = row.locator(".row-attn.confirm")
        await chip.wait_for()
        assert await chip.get_attribute("data-n") == "1" and "裁决" in await chip.inner_text()
        with db_mod.conn() as c:
            item = next(x for x in cf.list_items(c, None, "pending", sid, 10) if x["session_id"] == sid)
            c.execute("UPDATE confirmations SET status='replied' WHERE id=?", (item["id"],))
        await _flush(page)
        await chip.wait_for(state="detached")

        # ③ 规划待确认：kv 在场 → 靛「规划」；删 → 消失
        with db_mod.conn() as c:
            db_mod.kv_set(c, f"plan:{sid}", json.dumps({"steps": ["a"], "questions": []}))
        await _flush(page)
        chip = row.locator(".row-attn.plan")
        await chip.wait_for()
        assert "规划" in await chip.inner_text()
        with db_mod.conn() as c:
            db_mod.kv_del(c, f"plan:{sid}")
        await _flush(page)
        await chip.wait_for(state="detached")

        # ④ 项目组头汇总：子任务有 3 项待裁决（1+2）→ 组头琥珀胶囊 data-n=3（组折叠时也在）
        assert cf.record_from_reply(kid, 1, "A。\n\n【等待用户裁决】\n1. 第一题？") == 1
        assert cf.record_from_reply(kid, 1, "B。\n\n【等待用户裁决】\n1. 第二题？\n2. 第三题？") == 2
        await _flush(page)
        group = page.locator(".project-group", has_text=proj)
        await group.wait_for()
        gchip = group.locator(".project-row .row-attn.confirm")
        await gchip.wait_for()
        assert await gchip.get_attribute("data-n") == "3"          # 1 + 2 条
        assert "项目内任务" in (await gchip.get_attribute("title") or "")
        # 组内子行自己也带胶囊
        assert await group.locator(".proj-kid .row-attn.confirm").count() == 1

        # ⑤ 390px：名称隐藏只留图标+数，零横向溢出
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.wait_for_timeout(300)
        assert await page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
        assert await page.evaluate("getComputedStyle(document.querySelector('.row-attn.confirm .row-attn-name')).display") == "none"
        assert await gchip.is_visible()

        assert not errors, errors
        await ctx.close()
    finally:
        await browser.close()
        await pw.stop()
