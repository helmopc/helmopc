"""团队协作总览 / 日历 浏览器对赌（2026-12-16 团队流程修复批）。

种子：团队会话 + tasks.json（5 任务：done/doing/todo/blocked/review；依赖 T9←T2←T3、T9←T4——
根任务 id 不是最小编号，老比较器在这种输入下会把依赖排到后面）+ agent_runs（陈默×2 含一次
契约未过、江晓在跑、唐守拙与江晓重叠=并发、临时工无 team_task）。
断言：参与者名单齐（含未派单负责人与临时工）、甘特条数、任务卡与关联派单（契约未过显式标出）、
接力顺序满足依赖（拓扑排序）、「全部成功」不再与「契约未过」并存、日历当天条目按本地时间显示且
有序、五 tab 单行。截图落 $TEAM_PROBE_ART/（可选，CI 不落）。
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

import pytest

from helmopc_webui import db as db_mod
from helmopc_webui import org as org_mod
from helmopc_webui import workspace as ws_mod

pytest.importorskip("playwright", reason="playwright 未装")
pytestmark = [pytest.mark.coverage("e2e.ui")]

ART = Path(os.environ["TEAM_PROBE_ART"]) if os.environ.get("TEAM_PROBE_ART") else None
TITLE = "团队看板e2e对赌"


async def _seed(client) -> str:
    r = await client.post("/api/sessions", json={"title": TITLE, "profile": "team"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    d = ws_mod.ws_of(sid) / "work" / "team"
    d.mkdir(parents=True, exist_ok=True)
    tasks = [
        {"id": "T9", "owner": "陈默", "title": "后端 API", "contract": "artifacts/api.md", "reviewer": "周砚",
         "depends_on": "—", "status": "done", "retries": 1, "note": "首轮契约未过，重做后通过",
         "dispatches": [{"agent": "陈默", "at": "12-16 20:00", "result": "success"}]},
        {"id": "T2", "owner": "江晓", "title": "前端联调", "contract": "artifacts/ui.md", "reviewer": "周砚",
         "depends_on": "T9", "status": "doing", "retries": 0,
         "dispatches": [{"agent": "江晓", "at": "12-16 20:30"}]},
        {"id": "T3", "owner": "周砚", "title": "独立评审", "contract": "评审结论", "reviewer": "周砚",
         "depends_on": "T2", "status": "todo", "retries": 0},
        {"id": "T4", "owner": "林知夏", "title": "PRD 范围", "contract": "artifacts/prd.md", "reviewer": "周砚",
         "depends_on": "T9", "status": "blocked", "retries": 0, "note": "等用户裁决范围"},
        {"id": "T5", "owner": "唐守拙", "title": "指标口径核对", "contract": "artifacts/metrics.md", "reviewer": "周砚",
         "depends_on": "—", "status": "review", "retries": 0},
    ]
    (d / "tasks.json").write_text(json.dumps({"tasks": tasks}, ensure_ascii=False, indent=1), encoding="utf-8")
    # 时刻钉在「今天」的固定钟点而非 now-N 分钟：全量跑到跨零点时 now-70 落到昨天，
    # 「当天 5 条」变 3 条（首推全量实证）；日历不过滤未来时刻，固定钟点与当前几点无关
    base = dt.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)

    def ago(mins: int) -> str:
        """今天第 mins 分钟（固定钟点；参数名沿用，语义=「今天第几分钟」）"""
        return (base + dt.timedelta(minutes=mins)).isoformat(timespec="seconds")

    def run(ph, agent, st, s, e, tt=None, ok=None, ms=None, typ=None):
        return {"session_id": sid, "turn_id": 1, "prompt_hash": ph, "agent_name": agent,
                "subagent_type": typ or agent, "status": st, "handoff_ok": ok,
                "duration_ms": ms if ms is not None else (
                    int((dt.datetime.fromisoformat(e) - dt.datetime.fromisoformat(s)).total_seconds() * 1000)
                    if e else 60000),
                "started_at": s, "ended_at": e, "team_task": tt}

    with db_mod.conn() as c:
        org_mod.record_agent_run(c, run("h0", "陈默", "success", ago(10), ago(16), "T9", ok=False))
        org_mod.record_agent_run(c, run("h1", "陈默", "success", ago(30), ago(35), "T9", ok=True))
        org_mod.record_agent_run(c, run("h5", "唐守拙", "success", ago(40), ago(45), "T5", ok=True))
        org_mod.record_agent_run(c, run("h2", "江晓", "running", ago(50), None, "T2"))
        org_mod.record_agent_run(c, run("h9", "临时工·乙", "success", ago(20), ago(25), None, ok=None,
                                        ms=300000, typ="general"))
    return sid


async def test_team_board_and_calendar(server_url, client, logged_context):
    from playwright.async_api import async_playwright
    sid = await _seed(client)
    probs: list[str] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await (await logged_context(browser)).new_page()
            page.set_default_timeout(20000)
            await page.set_viewport_size({"width": 1440, "height": 900})
            await page.goto(server_url)
            await page.wait_for_selector(f".session-row:has-text('{TITLE}')")
            await page.click(f".session-row:has-text('{TITLE}')")
            await page.wait_for_selector(".panel-tabs .tab")
            tabs = page.locator(".panel-tabs .tab")
            labels = [t.strip() for t in await tabs.all_inner_texts()]
            ws = [await tabs.nth(i).evaluate("el => getComputedStyle(el).whiteSpace") for i in range(len(labels))]
            assert len(labels) == 5 and all(w == "nowrap" for w in ws), (labels, ws)
            # ① 团队 tab
            await page.click(".panel-tabs .tab:has-text('团队')")
            await page.wait_for_selector(".team-board .tb-person")
            await page.wait_for_timeout(500)
            names = {t.strip().split("\n")[0] for t in await page.locator(".team-board .tb-person-name").all_inner_texts()}
            cards = await page.locator(".team-board .tb-card").count()
            chain = [(t.strip().split() or [""])[0] for t in await page.locator(".tb-chain-node").all_inner_texts()]
            linked = [x.strip() for x in await page.locator(".tb-card .tb-runs .chip").all_inner_texts()]
            head = (await page.locator(".tb-head").inner_text()).replace("\n", " ")
            bars = await page.locator(".team-board .tb-bar").count()
            chen = (await page.locator(".team-board .tb-person", has_text="陈默").first.inner_text()).replace("\n", " | ")
            if ART:
                ART.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=str(ART / "team-board-e2e.png"), full_page=True)
                await page.set_viewport_size({"width": 1440, "height": 2600})
                await page.wait_for_timeout(400)
                await page.screenshot(path=str(ART / "team-board-e2e-tall.png"), full_page=True)
                await page.set_viewport_size({"width": 1440, "height": 900})
            if names != {"陈默", "江晓", "唐守拙", "临时工·乙", "周砚", "林知夏"}:
                probs.append(f"参与者名单应=5 负责人 ∪ 临时工：{sorted(names)}")
            if bars != 5 or cards != 5:
                probs.append(f"甘特条/任务卡应 5/5：{bars}/{cards}")
            if not (chain.index("T9") < chain.index("T2") < chain.index("T3") and chain.index("T9") < chain.index("T4")):
                probs.append(f"接力顺序违背依赖（根任务 id 非最小编号）：{chain}")
            if sum(1 for x in linked if "⚠ 契约未过" in x) != 1 or sum(1 for x in linked if x.endswith("✓") and "陈默" in x) != 1:
                probs.append(f"T9 卡应显示 1 条契约未过 + 1 条通过：{linked}")
            if "全部成功" in chen and "契约未过" in chen:
                probs.append(f"同一人「全部成功」与「契约未过」并存：{chen}")
            if "未终态 4" not in head:
                probs.append(f"头部未终态计数应 4：{head}")
            # ② 日历 tab：条目按本地时间显示、按时间有序
            await page.click(".panel-tabs .tab:has-text('日历')")
            await page.wait_for_selector(".cal-grid .cal-cell:not(.blank)")
            today = dt.date.today()
            await page.click(f".cal-cell:not(.blank):has(.cal-d:text-is('{today.day}'))")
            await page.wait_for_timeout(300)
            times = [t.strip() for t in await page.locator(".cal-entry .cal-time").all_inner_texts()]
            flags = await page.locator(f".cal-cell:not(.blank):has(.cal-d:text-is('{today.day}')) .cal-flags i").all_inner_texts()
            if ART:
                await page.screenshot(path=str(ART / "calendar-e2e.png"), full_page=True)
            expect_sorted = sorted(times)
            if len(times) != 5 or times != expect_sorted:
                probs.append(f"当天应 5 条且按时间有序：{times}")
            # 最早一条=今天 00:10（本地时间 HH:mm）——显示走 Date 解析按本地时区格式化
            if times and times[0] != "00:10":
                probs.append(f"条目时间应按本地时区显示（期望首条 00:10）：{times[0]}")
            if flags != ["R5"]:
                probs.append(f"当天格子角标应为 R5：{flags}")
            # ③ 窄视口：五 tab 仍单行可横滚
            await page.set_viewport_size({"width": 1024, "height": 768})
            await page.wait_for_timeout(400)
            await page.click(".panel-tabs .tab:has-text('团队')")
            await page.wait_for_timeout(400)
            if ART:
                await page.screenshot(path=str(ART / "team-board-e2e-narrow.png"), full_page=True)
            heights = [await tabs.nth(i).evaluate("el => el.getBoundingClientRect().height") for i in range(len(labels))]
            if max(heights) - min(heights) >= 6:
                probs.append(f"tab 高度不一致=有折行：{list(zip(labels, heights))}")
        finally:
            await browser.close()
    assert not probs, "\n".join(probs)
    _ = sid
