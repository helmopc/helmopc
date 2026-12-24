"""对话里的工作区文件自动成链（v0.9.25，用户 12-25「出现在对话中的产物……加个超链接，点击后自动打开这个文件，不必再去工作区翻」）。

契约：
- 助手消息正文里的裸路径（artifacts/… PROGRESS.md 等约定目录/根文件）自动渲染为链接（a.ws-link），点开 = 主区文件预览 tab
  显示该文件内容；markdown 写法 [文字](artifacts/…) 同样走预览；行内代码是路径（`logs/x.out`）可点（code.ws-code）
- 不碰：围栏代码块里的路径、非工作区路径（package.json）、已是链接目标的路径不二次包裹
撤掉 linkify → 「裸路径成链」红；撤掉 mdA → 「点击开预览 tab」红；撤掉行内代码可点 → code.ws-code 红。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

SHOT_DIR = (
    Path(os.environ["HELMOPC_E2E_SHOT_DIR"]) if os.environ.get("HELMOPC_E2E_SHOT_DIR") else None
)


async def _wait_turn(client, sid: str, tid: int, timeout_s: float = 40) -> dict:
    import asyncio

    t0 = asyncio.get_running_loop().time()
    while asyncio.get_running_loop().time() - t0 < timeout_s:
        await asyncio.sleep(0.15)
        turns = (await client.get(f"/api/sessions/{sid}")).json()["turns"]
        t = next((x for x in turns if x["id"] == tid), None)
        if t and t["status"] in ("done", "error", "stopped", "interrupted"):
            return t
    raise TimeoutError(f"turn {tid} 未在 {timeout_s}s 内到终态")


REPLY = (
    "## 发版已上线\n\n"
    "发版记录见 artifacts/release-ws-link-e2e.md §3；进度在 PROGRESS.md。\n\n"
    "也可以点[这份报告](artifacts/report-ws-link-e2e.md)，日志在 `logs/run-ws-link-e2e.out`。\n\n"
    "不是工作区文件的不链：package.json、config.yaml。\n\n"
    "```bash\ncat artifacts/in-code-block.md   # 代码块里不成链\n```\n"
)


async def test_browser_workspace_path_links(server_url, logged_context, client, ws_root):
    from playwright.async_api import async_playwright

    r = await client.post("/api/sessions", json={"title": "ws-link-e2e"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    ws = ws_root / sid
    (ws / ".fake").mkdir(parents=True, exist_ok=True)
    (ws / ".fake" / "reply").write_text(REPLY, encoding="utf-8")
    for rel, body in (
        ("artifacts/release-ws-link-e2e.md", "# 发版记录 WS-LINK-RELEASE\n内容 A\n"),
        ("artifacts/report-ws-link-e2e.md", "# 报告 WS-LINK-REPORT\n内容 B\n"),
        ("logs/run-ws-link-e2e.out", "WS-LINK-LOG line1\nline2\n"),
        ("PROGRESS.md", "# PROGRESS WS-LINK-PROGRESS\n- 进度行\n"),
    ):
        p = ws / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    r = await client.post(
        f"/api/sessions/{sid}/messages", json={"text": "跑一下", "mode": "background"}
    )
    tid = r.json()["turn"]["id"]
    t = await _wait_turn(client, sid, tid)
    assert t["status"] == "done", t

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            await page.goto(f"{server_url}/", wait_until="domcontentloaded")
            await page.wait_for_selector(
                "aside.right-panel, .welcome, .session-view", timeout=15000
            )
            await page.get_by_text("ws-link-e2e", exact=True).first.click()
            await page.wait_for_selector(".md a.ws-link", timeout=15000)

            # ---- 裸路径 / markdown 链接 / 根文件：三类都成链，href 是工作区相对路径
            hrefs = sorted(
                await page.locator(".md a.ws-link").evaluate_all(
                    "els => els.map(e => e.getAttribute('href'))"
                )
            )
            assert hrefs == [
                "PROGRESS.md",
                "artifacts/release-ws-link-e2e.md",
                "artifacts/report-ws-link-e2e.md",
            ], hrefs
            # 链接文本：裸路径显示路径本身；markdown 链接显示原文字
            txt = await page.locator(".md a.ws-link", has_text="这份报告").inner_text()
            assert txt.strip() == "这份报告"
            # ---- 行内代码是路径 → 可点；非工作区路径不成链；代码块里不成链
            assert await page.locator(".md code.ws-code").count() == 1
            assert "run-ws-link-e2e.out" in await page.locator(".md code.ws-code").inner_text()
            body = await page.locator(".md").first.inner_text()
            assert "package.json" in body and "in-code-block.md" in body
            assert await page.locator(".md a.ws-link[href='package.json']").count() == 0
            assert await page.locator(".md a.ws-link[href*='in-code-block']").count() == 0
            assert "{{" not in body and "[" not in body.split("发版记录见")[1].split("§3")[0], (
                "链接语法不得裸露"
            )

            # ---- 点击 → 主区预览 tab 打开并显示文件内容。md 走 sandbox iframe（render=html）——正文在 frame 里；
            #      .out 走 <pre>。预览打开后聊天流不可见，逐个回到会话（点侧栏会话名）再点下一个链接。
            async def _back_to_chat():
                # 文件预览 tab 的 ×（关闭预览 → 回到聊天）
                await page.locator(".mtab .mtab-x").first.click()
                await page.wait_for_selector(".md a.ws-link", timeout=10000)

            await page.locator(".md a.ws-link", has_text="release-ws-link-e2e.md").first.click()
            fr = page.frame_locator(".fp-frame")
            await fr.get_by_text("WS-LINK-RELEASE").wait_for(timeout=10000)
            assert (
                "release-ws-link-e2e.md"
                in await page.locator(".session-head, header").first.inner_text()
            )
            await _back_to_chat()
            await page.locator(".md a.ws-link", has_text="这份报告").first.click()
            await (
                page.frame_locator(".fp-frame")
                .get_by_text("WS-LINK-REPORT")
                .wait_for(timeout=10000)
            )
            await _back_to_chat()
            await page.locator(".md code.ws-code").first.click()
            await page.wait_for_selector("pre.fp-pre:has-text('WS-LINK-LOG line1')", timeout=10000)
            await _back_to_chat()
            await page.locator(".md a.ws-link", has_text="PROGRESS.md").first.click()
            await (
                page.frame_locator(".fp-frame")
                .get_by_text("WS-LINK-PROGRESS")
                .wait_for(timeout=10000)
            )
            # 浏览器地址没有被相对路径带跑（仍是 SPA 根 + hash/查询）
            assert "/artifacts/" not in page.url and page.url.startswith(
                server_url.rstrip("/") + "/"
            ), page.url

            if SHOT_DIR:
                SHOT_DIR.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=str(SHOT_DIR / "ws-link.png"), full_page=True)
            assert not errors, errors[:3]
        finally:
            await browser.close()
