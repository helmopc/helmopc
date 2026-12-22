"""行菜单「移动到」：悬停展开子菜单 + 任务移入已有项目（v0.9.22 对赌）。

用户报障（12-22）：① 任务无法移动到已有项目（PATCH project_id 一律 400）；② 「移动到」
子菜单要点一下才显示，希望鼠标移上去就显示。修：Menu.tsx 二级子菜单改悬停展开
（延时开/关、越界左翻、键盘 →/←、触屏点按切换）；Sidebar「移动到」加「项目」分组
（移入已有项目 / 移出为独立任务 / 新建项目并移入）；后端 POST /sessions/{sid}/move
搬目录（守卫在 tests/test_projects.py）。

断言：① 悬停「移动到…」**不点击**即出现子菜单，且含「项目」分组与目标项目名；
② 点目标项目 → toast + 任务行进入项目组 + API project_id 落位；③ 子任务的子菜单含
「移出项目（独立任务）」，点后回到顶层；④ 悬停普通项（改名）子菜单收起；
⑤ 键盘：焦点在「移动到…」按 → 子菜单展开且焦点落入其首项，← 收起并回到父项；
⑥ 全程控制台零 error。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = os.environ.get("HELMOPC_E2E_SHOT_DIR", "")
FLY = ".wd-menu-fly"


async def _shot(page, name: str) -> None:
    if not SHOT_DIR:
        return
    Path(SHOT_DIR).mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(Path(SHOT_DIR) / f"{name}.png"), full_page=False)


async def _open_menu(page, row):
    await row.hover()
    await row.locator(".row-op").click()
    await page.locator(".wd-menu-item", has_text="移动到…").wait_for()


async def test_browser_hover_submenu_and_move_into_project(server_url, logged_context, client):
    from playwright.async_api import async_playwright

    ts = int(time.time() * 1000)
    proj_title = f"项目-{ts}"
    task_title = f"任务-{ts}"
    r = await client.post("/api/projects", json={"title": proj_title})
    assert r.status_code == 200, r.text
    pid = r.json()["project"]["id"]
    r = await client.post("/api/sessions", json={"title": task_title})
    sid = r.json()["session"]["id"]

    pw = await async_playwright().start()
    browser = await pw.chromium.launch()
    ctx = await logged_context(browser)
    page = await ctx.new_page()
    await page.set_viewport_size({"width": 1280, "height": 800})
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.goto(server_url)
    row = page.locator(".sidebar-list > .session-row", has_text=task_title)
    await row.wait_for()

    # ① 悬停展开（不点击）
    await _open_menu(page, row)
    move_item = page.locator(".wd-menu > .wd-menu-item", has_text="移动到…")
    assert await page.locator(FLY).count() == 0, "子菜单不该在悬停前出现"
    assert await move_item.get_attribute("aria-expanded") == "false"
    await move_item.hover()
    fly = page.locator(FLY)
    await fly.wait_for(state="visible")
    assert await move_item.get_attribute("aria-expanded") == "true"
    caps = await fly.locator(".wd-menu-cap").all_inner_texts()
    assert "项目" in caps, caps
    assert await fly.locator(".wd-menu-item", has_text=proj_title).count() == 1
    await _shot(page, "move-fly-hover")

    # ④ 悬停普通项 → 子菜单收起
    await page.locator(".wd-menu > .wd-menu-item", has_text="改名").hover()
    await fly.wait_for(state="detached")

    # ② 点目标项目 → 移入项目组
    await move_item.hover()
    await fly.locator(".wd-menu-item", has_text=proj_title).click()
    await page.locator(".toast", has_text="已移入项目").wait_for()
    group = page.locator(".project-group", has_text=proj_title)
    await group.locator(".proj-kid .session-row", has_text=task_title).wait_for()
    assert await page.locator(".sidebar-list > .session-row", has_text=task_title).count() == 0
    me = next(x for x in (await client.get("/api/sessions")).json()["sessions"] if x["id"] == sid)
    assert me["project_id"] == pid and me["project_title"] == proj_title
    await _shot(page, "move-into-project")

    # ③ 子任务：子菜单含「移出项目」，点后回到顶层
    kid = group.locator(".proj-kid .session-row", has_text=task_title)
    await _open_menu(page, kid)
    await page.locator(".wd-menu > .wd-menu-item", has_text="移动到…").hover()
    await fly.wait_for(state="visible")
    assert await fly.locator(".wd-menu-item", has_text="移出项目（独立任务）").count() == 1
    await fly.locator(".wd-menu-item", has_text="移出项目（独立任务）").click()
    await page.locator(".toast", has_text="已移出项目").wait_for()
    await page.locator(".sidebar-list > .session-row", has_text=task_title).wait_for()
    d = (await client.get(f"/api/sessions/{sid}")).json()
    assert d["project_id"] is None
    assert await group.locator(".proj-kid").count() == 0   # 项目仍在（空组），任务已不在组内

    # ⑤ 键盘：焦点在「移动到…」→ 右方向键展开且焦点进子菜单首项；← 收起回父项
    row = page.locator(".sidebar-list > .session-row", has_text=task_title)
    await _open_menu(page, row)
    await move_item.focus()
    focused = await page.evaluate("document.activeElement?.textContent ?? ''")
    assert "移动到" in focused, focused
    await page.keyboard.press("ArrowRight")
    await fly.wait_for(state="visible")
    focused = await page.evaluate(
        "document.activeElement?.closest('.wd-menu-fly') ? document.activeElement.textContent : ''")
    assert focused and "置顶" in focused, focused
    await _shot(page, "move-fly-keyboard")
    await page.keyboard.press("ArrowLeft")
    await fly.wait_for(state="detached")
    focused = await page.evaluate("document.activeElement?.textContent ?? ''")
    assert "移动到" in focused, focused
    await page.keyboard.press("Escape")
    await page.locator(".wd-menu").wait_for(state="detached")

    # ⑥ 控制台零 error
    assert not errors, errors
    await ctx.close()
    await browser.close()
    await pw.stop()
