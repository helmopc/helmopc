"""管理页时间本地化对赌（LB-026 / LB-018）：系统页备份清单「时间」列、上次任务 chip、
进行中 chip 与 Webhook 卡片「最近触发」此前对服务端 UTC 串直接 slice()，把 UTC 当本地
时间显示（东八区差 8 小时）。修后统一走 admin/shared 的 fmtLocalTime（浏览器本地时间，
形状不变）。

做法：浏览器进程固定 TZ=Asia/Shanghai（不依赖宿主时区——UTC 宿主上 UTC 串与本地串相同，
分不出缺陷）；page.route 改写 GET /api/admin/system 与 /api/hooks 的响应注入固定 UTC
时间戳，断言上屏文本 = 东八区本地时间且 UTC 原串不再上屏。撤修复（slice 原串）必红。
"""
from __future__ import annotations

import os

import pytest

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]

UTC_TS = "2026-12-18T20:41:19.504949+00:00"      # 东八区本地 = 2026-12-19 04:41:19
ROW = "sub-utc-20261218-204119"
HOOK = "sub-utc-hook"


async def test_admin_times_render_in_browser_local_time(server_url, logged_context):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(env={**os.environ, "TZ": "Asia/Shanghai"})
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            state = {"running": False}

            async def _system(route):
                resp = await route.fetch()
                data = await resp.json()
                data["backup"].update(
                    running=state["running"], kind="verify", rc=0, detail="",
                    started_at=UTC_TS, finished_at=UTC_TS,
                    recent=[{"name": ROW, "timestamp": UTC_TS,
                             "full_workspace": False, "errors": [],
                             "complete": True}])
                await route.fulfill(response=resp, json=data)

            async def _hooks(route):
                await route.fulfill(json={"hooks": [{
                    "id": 9901, "token": "sub-utc-token", "name": HOOK,
                    "profile": None, "prompt_template": "sub-utc 探针", "enabled": 1,
                    "allowed_ips_json": None, "rate_limit_per_min": 60,
                    "last_fired_at": UTC_TS, "created_at": UTC_TS}]})

            await page.route("**/api/admin/system", _system)
            await page.route("**/api/hooks", _hooks)
            # Webhook 卡片「最近触发」（旧：12-18 20:41 = UTC 原串）
            await page.goto(server_url + "#/admin/webhooks")
            card = page.locator(".hub-card", has_text=HOOK)
            await card.first.wait_for()
            fired = await card.first.locator(".sk-time").inner_text()
            assert fired == "最近触发 12-19 04:41", fired
            # 系统 tab（点 tab 进入——admin.system hash 直达 LB-008 未修）
            await page.locator(".admin-tabs button", has_text="系统").click()
            row = page.locator("tr", has_text=ROW)
            await row.first.wait_for()
            assert await row.first.locator("td").nth(1).inner_text() == \
                "2026-12-19 04:41:19"                             # 清单「时间」列
            chip = await page.locator(".chip", has_text="上次 verify 成功").inner_text()
            assert "2026-12-19 04:41:19" in chip, chip            # 上次任务 chip
            body = await page.inner_text("body")
            assert "2026-12-18 20:41" not in body, "UTC 原串不得再上屏"
            assert "12-18 20:41" not in body, "UTC 原串不得再上屏"
            # 进行中 chip 的 started_at（旧：slice(5, 19) = 12-18 20:41:19）
            state["running"] = True
            await page.reload()
            await page.locator(".admin-tabs button", has_text="系统").click()
            running = page.locator(".chip.warn", has_text="验证进行中")
            await running.first.wait_for()
            txt = await running.first.inner_text()
            assert "12-19 04:41:19 起" in txt, txt
            assert "12-18 20:41" not in txt, txt
        finally:
            await browser.close()
