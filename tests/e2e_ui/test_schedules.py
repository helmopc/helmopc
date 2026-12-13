"""定时任务页浏览器对赌（2026-12-13 用户反馈两条）：

① 入口太深——rail-spaces 区「归档」正下方新增「定时任务」，一键直达既有定时页
   （管理中心 · 定时），入口按钮在定时页时高亮；
② 已完成的任务不再只能删——可查看（编辑表单=详情）、编辑、再次启用：
   周期任务点「再次启用」确认即重跑（计数从 0）；单次任务时刻已过时被带进
   编辑表单并说明要先改期，「保存并重新启用」一次完成。
"""
from __future__ import annotations

import pytest

from loadn_webui import db as db_mod

pytest.importorskip("playwright", reason="playwright 未装")

pytestmark = [pytest.mark.coverage("e2e.ui")]


async def test_rail_entry_and_done_job_reactivate(server_url, client, logged_context):
    from playwright.async_api import TimeoutError as PWTimeout
    from playwright.async_api import async_playwright

    sid = (await client.post("/api/sessions", json={"title": "定时入口e2e"})
           ).json()["session"]["id"]
    j_cron = (await client.post(f"/api/sessions/{sid}/schedules", json={
        "prompt": "周期巡检", "cron": "0 20 * * *",
        "label": "e2e-已完成周期", "max_fires": 3})).json()["job"]["id"]
    j_once = (await client.post(f"/api/sessions/{sid}/schedules", json={
        "prompt": "单次任务", "at": "2020-01-01 08:00",
        "label": "e2e-已完成单次"})).json()["job"]["id"]
    with db_mod.conn() as c:
        db_mod.update_job(c, j_cron, status="done", fires=3,
                          last_fired_at="2026-12-10T20:00:00+00:00")
        db_mod.update_job(c, j_once, status="done", fires=1)
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await (await logged_context(browser)).new_page()
                page.set_default_timeout(20000)
                await page.goto(server_url)
                await page.wait_for_selector(".rail-spaces")

                # ① 入口在「归档」正下方；点击直达既有定时页且入口高亮
                #    入口与容器同一提交渲染；给 15s 窗口只是防慢 runner 的观测错位。
                #    仍缺席时带上诊断：页面实际加载的 bundle 里有没有这段代码——
                #    区分「服务端发的是旧前端」与「渲染问题」（CI 首跑实测缺入口，
                #    本地干净 worktree 重建后通过，必须拿事实定因）。
                try:
                    await page.wait_for_selector(
                        '.rail-spaces .rail-btn[title="定时任务"]', timeout=15000)
                except PWTimeout:
                    diag = await page.evaluate("""async () => {
                        const scripts = [...document.scripts].map(s => s.src).filter(Boolean);
                        let hit = null;
                        for (const src of scripts) {
                            try {
                                const t = await (await fetch(src)).text();
                                if (t.includes('定时任务')) { hit = src; break; }
                            } catch (e) {}
                        }
                        return { href: location.href, scripts, bundleWithEntry: hit,
                                 rails: document.querySelectorAll('.rail-spaces').length,
                                 buttons: [...document.querySelectorAll('.rail-spaces .rail-btn')]
                                   .map(b => b.getAttribute('title')) };
                    }""")
                    pytest.fail(f"rail 缺「定时任务」入口（15s 内未出现）：{diag}")
                rail = page.locator(".rail-spaces .rail-btn")
                titles = [await rail.nth(i).get_attribute("title")
                          for i in range(await rail.count())]
                assert "归档" in titles and "定时任务" in titles, titles
                assert titles.index("定时任务") == titles.index("归档") + 1, \
                    f"定时任务入口须紧挨归档下方：{titles}"
                entry = page.locator('.rail-spaces .rail-btn[title="定时任务"]')
                await entry.click()
                await page.wait_for_selector("text=新建定时任务")      # 既有定时页
                assert page.url.endswith("#/admin/schedules"), page.url
                assert "on" in (await entry.get_attribute("class")), "定时页里入口须高亮"
                await page.wait_for_selector("text=e2e-已完成周期")
                await page.wait_for_selector("text=已完成的任务保留")    # 保留期提示

                # 管理中心内切到别的 tab → 补发的 hashchange 让入口高亮跟上
                await page.click('.admin-tabs button:has-text("Webhook")')
                await page.wait_for_function(
                    "() => !document.querySelector('.rail-spaces .rail-btn[title=\"定时任务\"]').classList.contains('on')")
                await page.click('.admin-tabs button:has-text("定时")')
                await page.wait_for_function(
                    "() => document.querySelector('.rail-spaces .rail-btn[title=\"定时任务\"]').classList.contains('on')")
                await page.wait_for_selector("text=e2e-已完成周期")

                # ② 单次已完成任务：点「再次启用」→ 时刻已过 → 被带进编辑表单说明原因
                row_once = page.locator("tr", has_text="e2e-已完成单次").first
                await row_once.locator('button[title^="再次启用"]').click()
                form = page.locator(".sched-form", has_text="触发时刻已过去")
                await form.wait_for()
                assert "已完成 · 已执行 1/1 次" in await form.inner_text()
                # 改期 → 保存并重新启用（触发改动确认框 → 确认）
                await form.locator('input[type="datetime-local"]').fill("2031-06-01T09:30")
                await form.locator('button:has-text("保存并重新启用")').click()
                await page.locator(".modal-foot button.btn.primary").click()
                await page.wait_for_selector("text=已重新启用「e2e-已完成单次」")
                await form.wait_for(state="detached")

                # ③ 周期已完成任务：先「查看 / 编辑」（只读信息在、有「仅保存」）→ 收起
                row_cron = page.locator("tr", has_text="e2e-已完成周期").first
                await row_cron.locator('button[title^="查看 / 编辑"]').click()
                view = page.locator(".sched-form", has_text="已完成 · 已执行 3/3 次")
                await view.wait_for()
                assert "上次" in await view.inner_text()
                await view.locator('button:has-text("仅保存")').wait_for()
                await row_cron.locator('button[title^="查看 / 编辑"]').click()
                await view.wait_for(state="detached")
                # 再「再次启用」→ 确认 → 行变运行中
                await row_cron.locator('button[title^="再次启用"]').click()
                await page.wait_for_selector("text=触发次数从 0 重新计数")
                await page.locator(".modal-foot button.btn.primary").click()
                await page.wait_for_function(
                    "() => [...document.querySelectorAll('tr')].some(tr => "
                    "tr.innerText.includes('e2e-已完成周期') && tr.innerText.includes('运行中'))")
            finally:
                await browser.close()

        # API 侧终态：两条都 active、计数清零、周期任务 due_at 在未来
        jobs = {j["id"]: j for j in (await client.get("/api/schedules")).json()["schedules"]}
        for jid in (j_cron, j_once):
            assert jobs[jid]["status"] == "active" and jobs[jid]["fires"] == 0, jobs[jid]
        assert jobs[j_cron]["last_fired_at"] == "2026-12-10T20:00:00+00:00", "历史保留"
        assert jobs[j_once]["due_at"].startswith("2031-06-01")
    finally:
        for jid in (j_cron, j_once):
            await client.delete(f"/api/schedules/{jid}")
        await client.delete(f"/api/sessions/{sid}")
