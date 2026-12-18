"""设置页「收敛度」卡片里的团队预算行（2026-12-17）：此前 UI 没有团队预算的设置面，只能手改
registry.yaml——用户问「ui 的设置有地方吗」。对赌：team 行下方出现三个输入（派单/token 百万/小时），
回显 registry 的值；改 token 上限→保存→服务端写回并能读回。"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]


async def test_settings_team_budget_row(server_url, client, logged_context):
    """坑：测试 HOME 的 profiles/ 是指向仓库 profiles/ 的 symlink（conftest「真实内容」），
    保存收敛度会**写穿到仓库的 profiles/registry.yaml**——首跑实证每跑一次 +7M，还随 git add -A 进了
    29c5fc0（48M 而非 20M）。用例开头快照、finally 字节级还原。"""
    from helmopc_webui import config as cfg
    reg = cfg.ROOT / "profiles" / "registry.yaml"
    orig = reg.read_bytes()
    try:
        await _run(server_url, client, logged_context)
    finally:
        reg.write_bytes(orig)


async def _run(server_url, client, logged_context):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url + "#/admin/settings")
            row = page.locator(".conv-budget-row")
            await row.first.wait_for()
            inputs = row.locator("input")
            assert await inputs.count() == 3
            before = await inputs.nth(1).input_value()          # token 上限（百万）
            new_m = int(float(before) or 0) + 7
            await inputs.nth(1).fill(str(new_m))
            card = page.locator(".setting-card", has=page.locator(".conv-budget-row"))
            await card.locator("button:has-text(\"保存\")").click()
            await card.locator("text=已保存").wait_for()
            # 服务端真写回：本进程读同一数据根的 registry，快照应带新值
            from helmopc_webui import settings_admin as sa
            snap = {p["name"]: p for p in sa.convergence_snapshot()}
            assert snap["team"]["team_budget"]["max_tokens"] == new_m * 1_000_000, snap["team"]["team_budget"]
        finally:
            await browser.close()
