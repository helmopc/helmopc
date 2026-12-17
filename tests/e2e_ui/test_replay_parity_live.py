"""浏览器级回放/实时渲染对账（2026-12-17，用户多轮反馈「回放历史消息的样式和
实时的不一样」仍未根治）。

真浏览器 + 真后端 + fake 引擎（.fake/tools + .fake/twotext + .fake/slow）：
同一 turn 先抓 live 渲染态（LiveTurn：过程项是 .msg.assistant.live 的 flex
子项），turn 终态 300ms 后前端拉全量切到 AssistantMsg 回放（过程项包在
.replay 里），再重载一次。三态断言：

  ① 过程项种类序列一致（think-card/tool-card/md…）；
  ② 相邻主控正文块合并成同一张 .md（live appendText 与回放 mergeAdjacentText
     同语义——此前 live 两张卡 / 回放两张贴合卡）；
  ③ 相邻项几何间距三态一致且 ≥ 父级 gap（此前 .replay 零 CSS 规则：live 项间距
     14–18px、回放只剩 4px，整条消息切换时「缩一截」+ 滚动跳位）；
  ④ 各项高度三态一致（同卡同高）。

修前红：回放 gaps=[4.0, 4.0, …, 0.0]（两张正文 0px 贴合）；修后绿。
"""
from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("playwright", reason="playwright 未装（pip install playwright）")

pytestmark = [pytest.mark.coverage("e2e.ui")]

# 过程项序列 + 相邻几何间距 + 高度（host=live 根 / 回放 .replay）
FLOW_JS = """
(rootSel) => {
  const root = document.querySelector(rootSel);
  if (!root) return null;
  const host = root.classList.contains('live') ? root : root.querySelector(':scope > .replay');
  if (!host) return null;
  const KINDS = ['think-card', 'tool-card', 'md', 'steer-note', 'sub-text-card', 'todos',
                 'load-earlier', 'turn-bar', 'cursor', 'bubble-actions', 'verify-badge',
                 'msg-meta', 'memory-chips'];
  const kind = el => { for (const k of KINDS) if (el.classList.contains(k)) return k;
                       return el.tagName.toLowerCase(); };
  const items = [...host.children].filter(el => !['cursor', 'todos', 'load-earlier', 'turn-bar'].includes(kind(el)));
  const rs = items.map(el => el.getBoundingClientRect());
  const cs = getComputedStyle(host);
  return { kinds: items.map(kind),
           gaps: rs.slice(1).map((r, i) => +(r.top - rs[i].bottom).toFixed(1)),
           heights: rs.map(r => +r.height.toFixed(1)),
           mdTexts: items.filter(el => kind(el) === 'md').map(el => el.textContent),
           display: cs.display, gap: cs.gap };
}
"""


async def _wait_turn_done(client, sid: str, timeout: float = 25.0) -> None:
    t0 = asyncio.get_event_loop().time()
    while asyncio.get_event_loop().time() - t0 < timeout:
        d = (await client.get(f"/api/sessions/{sid}")).json()
        turns = d["turns"]
        if turns and turns[-1]["status"] in ("done", "error"):
            return
        await asyncio.sleep(0.25)
    pytest.fail("turn 未终态")


async def test_live_replay_reload_same_turn_same_layout(server_url, client, ws_root,
                                                         logged_context):
    from playwright.async_api import async_playwright

    r = await client.post("/api/sessions", json={"title": "回放对账"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    fake = ws_root / sid / ".fake"
    fake.mkdir(parents=True, exist_ok=True)
    for flag in ("tools", "twotext", "slow"):      # 思考+Bash+Write；两条相邻正文；块间停顿
        (fake / flag).write_text("{}", encoding="utf-8")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            ctx = await logged_context(browser)
            await ctx.add_init_script(f"localStorage.setItem('loadn_sid', {sid!r})")
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.goto(server_url)
            await page.wait_for_selector("textarea.cinput")
            await page.fill("textarea.cinput", "回放对账锚点句")
            await page.keyboard.press("Enter")
            # ① live：两条正文块都到达且已在同一张 .md 里（相邻块合并）
            await page.wait_for_selector(".msg.assistant.live .md")
            await page.wait_for_selector(".msg.assistant.live .md :text('第二段正文')")
            # 末块（reply）也到达——三块已合并为一张 .md，再比高度才有意义
            await page.wait_for_selector(".msg.assistant.live .md :text('收到：')")
            live = await page.evaluate(FLOW_JS, ".msg.assistant.live")
            # ② turn 终态 → 300ms 后 resync 切回放
            await _wait_turn_done(client, sid)
            await page.wait_for_selector(".msg.assistant:not(.live) .replay")
            await asyncio.sleep(1.0)
            replay = await page.evaluate(FLOW_JS, ".msg.assistant:not(.live)")
            # ③ 重载回放
            await page.reload()
            await page.wait_for_selector(".msg.assistant:not(.live) .replay")
            await asyncio.sleep(0.8)
            reload = await page.evaluate(FLOW_JS, ".msg.assistant:not(.live)")
        finally:
            await browser.close()

    for name, snap in (("live", live), ("replay", replay), ("reload", reload)):
        assert snap, f"{name} 未抓到过程项"
        assert snap["mdTexts"], f"{name} 无正文"
        # 相邻主控正文块（两条 twotext + reply）合并为一张卡
        assert len([k for k in snap["kinds"] if k == "md"]) == 1, (name, snap["kinds"])
        assert "第二段正文" in snap["mdTexts"][0] and "收到：" in snap["mdTexts"][0], name
        # 间距：回放容器与 live 同为 flex + 10px gap；任何相邻项不贴合
        assert snap["display"] == "flex" and snap["gap"] == "10px", (name, snap["display"], snap["gap"])
        assert all(g >= 10.0 for g in snap["gaps"]), (name, snap["gaps"])
        assert snap["kinds"][0] == "think-card" and "tool-card" in snap["kinds"], (name, snap["kinds"])
    assert live["kinds"] == replay["kinds"] == reload["kinds"], (live["kinds"], replay["kinds"], reload["kinds"])
    assert live["gaps"] == replay["gaps"] == reload["gaps"], (live["gaps"], replay["gaps"], reload["gaps"])
    for a, b, c in zip(live["heights"], replay["heights"], reload["heights"]):
        assert abs(a - b) < 0.6 and abs(b - c) < 0.6, (live["heights"], replay["heights"], reload["heights"])
