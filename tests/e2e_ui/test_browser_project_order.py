"""侧栏「最近」时间线：项目组随子任务最新动作落位，不回落（2026-12-22 对赌）。

用户报障：项目里的 task 运行时带着项目在列表前置，停止后项目回到原位——期望整个
排序按最近动作倒序，不回去。根因：前端 projects store 只在侧栏挂载/项目 CRUD 时刷新
（loadProjects 不随 10s 会话轮询 / turn 收尾），项目行排序只看 p.updated_at=页面加载
时的快照；运行中靠 kidsRunning 置顶，收尾后置顶解除即回落陈旧位置（刷新页面才对——
后端排队/收尾两处已触碰 projects.updated_at）。修：项目行排序键 =
max(项目 updated_at, 子任务 updated_at)，子任务时间戳随 sessions 刷新。

断言：① 页面加载后经 API 让子任务跑完一轮（fake 引擎），前端刷到收尾态后项目组排在
比它晚建的独立任务之上（修前：永不——置顶解除即回落）；② 再让独立任务跑一轮，独立
任务回到项目组之上（最近动作倒序双向成立，修法不是「项目恒在上」）；③ 控制台零 error。
"""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = os.environ.get("HELMOPC_E2E_SHOT_DIR", "")

ORDER_JS = "Array.from(document.querySelectorAll('.sidebar-list > *')).map(e => e.textContent ?? '')"


async def _shot(page, name: str) -> None:
    if not SHOT_DIR:
        return
    Path(SHOT_DIR).mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(Path(SHOT_DIR) / f"{name}.png"), full_page=False)


async def _order(page) -> list[str]:
    return await page.evaluate(ORDER_JS)


def _idx(rows: list[str], title: str) -> int:
    for i, t in enumerate(rows):
        if title in t:
            return i
    return -1


async def _wait_order(page, above: str, below: str, timeout_s: float = 25) -> list[str]:
    """轮询直到 `above` 行排在 `below` 行之上；超时返回最后一次快照（断言处报清晰）。"""
    t0 = asyncio.get_running_loop().time()
    rows = await _order(page)
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        rows = await _order(page)
        ia, ib = _idx(rows, above), _idx(rows, below)
        if 0 <= ia < ib:
            return rows
        await asyncio.sleep(0.25)
    return rows


async def _run_turn_in_ui(client, page, sid: str, anchor: str) -> None:
    """经 API 发一轮（fake 引擎回复写成锚点句），等 UI 渲染到回复（= turn 收尾后
    前端已刷过一次列表：turn_done → 300ms loadSessions）。会话须已在浏览器打开
    （SSE 订阅在位），否则只能等 10s 轮询。"""
    from helmopc_webui.workspace import ws_of

    ctrl = ws_of(sid) / ".fake"
    ctrl.mkdir(exist_ok=True)
    (ctrl / "reply").write_text(anchor, encoding="utf-8")
    r = await client.post(f"/api/sessions/{sid}/messages", json={"text": f"跑一轮 {anchor}"})
    assert r.status_code == 200, r.text
    from tests.conftest import wait_turn
    await wait_turn(client, sid, r.json()["turn"]["id"], timeout_s=30)
    await page.wait_for_selector(f"text={anchor}", timeout=20000)
    await asyncio.sleep(0.8)   # turn_done → 300ms 拉全量 → 重渲染的余量


async def test_browser_project_group_follows_subtask_activity(server_url, logged_context, client):
    from playwright.async_api import async_playwright

    ts = int(time.time() * 1000)
    proj_title = f"排序项目-{ts}"
    kid_title = f"排序子任务-{ts}"
    solo_title = f"独立任务-{ts}"
    r = await client.post("/api/projects", json={"title": proj_title})
    assert r.status_code == 200, r.text
    pid = r.json()["project"]["id"]
    r = await client.post("/api/sessions", json={"project_id": pid, "title": kid_title})
    assert r.status_code == 200, r.text
    kid = r.json()["session"]["id"]
    await asyncio.sleep(1.1)   # iso() 秒粒度：保证独立任务严格晚于项目/子任务
    r = await client.post("/api/sessions", json={"title": solo_title})
    assert r.status_code == 200, r.text
    solo = r.json()["session"]["id"]
    # 秒粒度第二刀：子任务的收尾 bump 也必须落在独立任务创建的**下一秒之后**——假引擎 0.1s 就
    # 跑完，快机上「建独立任务 → 发消息 → 收尾」全在同一秒，max(kid.updated_at) 与独立任务
    # 并列、稳定排序保持原序（全量序下实证：两者都 04:36:19）。这里等过这一秒再起浏览器。
    await asyncio.sleep(1.1)

    pw = await async_playwright().start()
    browser = await pw.chromium.launch()
    ctx = await logged_context(browser)
    page = await ctx.new_page()
    page.set_default_timeout(20000)
    await page.set_viewport_size({"width": 1280, "height": 900})
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.goto(server_url)
    await page.bring_to_front()
    group = page.locator(".project-group", has_text=proj_title)
    await group.wait_for()
    solo_row = page.locator(".sidebar-list > .session-row", has_text=solo_title)
    await solo_row.wait_for()
    # 基线：页面加载时独立任务在项目组之上（它建得最晚）
    rows = await _order(page)
    assert _idx(rows, solo_title) < _idx(rows, proj_title), rows[:6]

    # ① 子任务跑一轮 → 项目组排到独立任务之上（修前：收尾后回落到独立任务之下）
    kid_row = group.locator(".proj-kid .session-row", has_text=kid_title)
    await kid_row.click()
    await page.wait_for_selector("textarea.cinput")
    await _run_turn_in_ui(client, page, kid, f"子任务回复-{ts}")
    kid_row = page.locator(".project-group .proj-kid .session-row", has_text=kid_title)
    assert await kid_row.locator(".row-status.run").count() == 0, "子任务仍在运行态（置顶非排序）"
    rows = await _wait_order(page, proj_title, solo_title)
    ia, ib = _idx(rows, proj_title), _idx(rows, solo_title)
    assert 0 <= ia < ib, (
        f"子任务收尾后项目组应排在独立任务之上（活动序回落 bug）："
        f"项目 idx={ia} 独立 idx={ib} rows={rows[:6]}")
    await _shot(page, "project-order-after-kid-turn")

    # ② 独立任务再跑一轮 → 回到项目组之上（最近动作倒序，修法不是「项目恒在上」）
    await solo_row.click()
    await page.wait_for_selector("textarea.cinput")
    await _run_turn_in_ui(client, page, solo, f"独立回复-{ts}")
    assert await page.locator(".sidebar-list > .session-row",
                              has_text=solo_title).locator(".row-status.run").count() == 0
    rows = await _wait_order(page, solo_title, proj_title)
    ia, ib = _idx(rows, solo_title), _idx(rows, proj_title)
    assert 0 <= ia < ib, f"独立任务最近动作后应回到项目组之上：独立 idx={ia} 项目 idx={ib} rows={rows[:6]}"
    await _shot(page, "project-order-after-solo-turn")

    # ③ 控制台零 error
    assert not errors, errors
    await ctx.close()
    await browser.close()
    await pw.stop()
