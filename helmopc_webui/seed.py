"""`helmopc-web seed`：示例数据（让全新安装一打开就有东西可看、可点、可改）。

为什么要有：2026-12-22 净室实证——全新安装首页是「这个空间还没有任务」，快速开始里的示例任务
「读当前工作区的 README」也会落空（会话工作区只有平台生成的宪法文件，没有 README）。

落什么（全部走平台自己的数据形状——与真实跑出来的一行一列同构，UI 零特判）：
  · 2 个分类空间：「示例·研究」「示例·运维」
  · 1 个项目「示例项目 · 周报流水线」（其下 1 个子任务）
  · 3 个示例任务（用户/助手消息 + 已完成回合 + 工作区文件 + 产物）：
      ① 示例 · 周报生成（artifacts/weekly-report.md + 导出 html；产物置顶 → 首页「置顶产物」）
      ② 示例 · 销售数据分析（data/sales.csv → artifacts/sales-summary.md；任务收藏）
      ③ 示例 · 每日巡检（带一条 **暂停** 的 cron 09:00 定时任务——点「再次启用」即生效，不偷跑花 token）
  · 示例会话没有引擎 transcript：续聊 = 新开引擎会话（历史照常显示）。

纪律：零模型调用、不碰用户已有数据（只按「示例 · 」标题前缀识别自己的东西）；
幂等（已存在即跳过）；`--force` 先删旧示例再建；`--dry-run` 只打印计划。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import db as db_mod
from . import profile as profile_mod
from . import workspace as ws_mod
from .util import get_logger

log = get_logger(__name__)

SEED_PREFIX = "示例 · "
SEED_TITLES = (
    SEED_PREFIX + "周报生成（产物 + 导出）",
    SEED_PREFIX + "销售数据分析（CSV → 表格）",
    SEED_PREFIX + "每日巡检（定时唤醒示例）",
)
SEED_PROJECT = SEED_PREFIX + "示例项目 · 周报流水线"
SEED_CATEGORIES = (("示例·研究", "🔬"), ("示例·运维", "🛠️"))

# ------------------------------------------------------------------ 示例内容
WEEKLY_MD = """# 周报 · 示例周（12-15 ~ 12-21）

> 这是 `helmopc-web seed` 生成的示例产物：用来演示「产物 → 预览 / 导出 html·docx / 分享 / 置顶」。

## 本周进展
1. 完成执行域隔离方案评审，输出 ADR-007。
2. 数据管道重跑脚本上线，重跑耗时由 42 分钟降到 9 分钟。
3. 客户门户新增「最近任务」看板（灰度 10%）。

## 风险
1. 第三方搜索接口配额临近上限（剩余 12%），需在下周三前切换到备用源。
2. 新同事对发布流水线不熟，两次误触发生产升级——已补 runbook 与双人复核。

## 下周计划
- [ ] 搜索源切换 + 回归（负责人：我）
- [ ] 门户看板全量
- [ ] 季度成本复盘材料

## 数据速览

| 指标 | 本周 | 上周 | 变化 |
|---|---|---|---|
| 任务数 | 38 | 31 | +22% |
| 平均耗时 | 6.2 min | 7.9 min | -22% |
| 失败率 | 1.1% | 2.4% | -1.3pt |
"""
WEEKLY_HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>周报 · 示例周</title>
<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;line-height:1.6;color:#1f2937}
table{border-collapse:collapse}td,th{border:1px solid #d1d5db;padding:4px 10px}</style></head>
<body><h1>周报 · 示例周（12-15 ~ 12-21）</h1><p>示例导出件（html）。</p><h2>本周进展</h2>
<ol><li>完成执行域隔离方案评审，输出 ADR-007。</li><li>数据管道重跑耗时 42 → 9 分钟。</li><li>客户门户新增「最近任务」看板。</li></ol>
<h2>数据速览</h2><table><tr><th>指标</th><th>本周</th><th>上周</th></tr><tr><td>任务数</td><td>38</td><td>31</td></tr><tr><td>失败率</td><td>1.1%</td><td>2.4%</td></tr></table></body></html>
"""
SALES_CSV = """date,region,product,units,amount
2026-12-15,华东,标准版,120,59880
2026-12-15,华南,标准版,80,39920
2026-12-16,华东,专业版,45,44955
2026-12-16,华北,标准版,60,29940
2026-12-17,华南,专业版,22,21978
2026-12-17,华东,标准版,130,64870
2026-12-18,华北,专业版,18,17982
2026-12-18,华南,标准版,95,47405
2026-12-19,华东,专业版,52,51948
2026-12-19,华北,标准版,75,37425
2026-12-20,华南,专业版,30,29970
2026-12-20,华东,标准版,140,69860
"""
SALES_MD = """# 销售数据分析（示例数据）

> 示例产物：由 `data/sales.csv`（12 行）汇总而来。

## 按地区汇总（12-15 ~ 12-20）

| 地区 | 订单行 | 销量（件） | 销售额（元） | 占比 |
|---|---|---|---|---|
| 华东 | 5 | 487 | 291,513 | 51.7% |
| 华南 | 4 | 227 | 139,273 | 24.7% |
| 华北 | 3 | 153 | 85,347 | 15.1% |

## 三条结论
1. 华东占一半以上销售额，标准版是主力（华东 12-20 单日 140 件为全周峰值）。
2. 专业版在华东/华南的比例明显更高（华东 97/487、华南 52/227），华北几乎只买标准版。
3. 销量集中在 12-15 与 12-17/12-20 三个峰值日，建议把促销资源对齐到这些节奏点。
"""

# 每个示例任务：标题、profile、分类、项目、(用户话, 助手话) 列表、工作区文件、产物、置顶/收藏、定时
SEEDS = [
    dict(title=SEED_TITLES[0], profile="researcher", category="示例·研究", project=True, starred=0,
         turns=[("根据本周的工作记录生成一份周报：3 个进展、2 个风险、下周计划，写到 artifacts/weekly-report.md，再导出一份 html。",
                "周报已写好：`artifacts/weekly-report.md`（进展 3 / 风险 2 / 下周计划 3 项 + 数据速览表），"
                "并导出了 `artifacts/weekly-report.html`。\n\n两点需要你拍板：搜索源切换 deadline 我按「下周三」写的；"
                "发布流水线误触发我写成「双人复核」，如果只想留 runbook 可以告诉我。"),
               ("风险一再说具体一点：配额剩余多少、哪天到期。",
                "已补充：第三方搜索接口本月配额剩余 **12%**（约 1.4 万次），按近 7 天日均用量预计 **下周二 20:00** 前耗尽；"
                "建议周一完成备用源切换。两份文件都已更新。")],
         files={"artifacts/weekly-report.md": WEEKLY_MD, "artifacts/weekly-report.html": WEEKLY_HTML},
         artifacts=[("artifacts/weekly-report.md", "md", "weekly-report", True),
                    ("artifacts/weekly-report.html", "html", "weekly-report", False)]),
    dict(title=SEED_TITLES[1], profile="researcher", category="示例·研究", project=False, starred=1,
         turns=[("分析 data/sales.csv：按地区汇总销售额与占比，给出 3 条结论，写到 artifacts/sales-summary.md。",
                "分析完成：`artifacts/sales-summary.md`。\n\n| 地区 | 销售额 | 占比 |\n|---|---|---|\n| 华东 | 291,513 | 51.7% |\n| 华南 | 139,273 | 24.7% |\n| 华北 | 85,347 | 15.1% |\n\n"
                "结论：华东过半、专业版偏向华东/华南、销量集中在三个峰值日。")],
         files={"data/sales.csv": SALES_CSV, "artifacts/sales-summary.md": SALES_MD},
         artifacts=[("artifacts/sales-summary.md", "md", "sales-summary", False)]),
    dict(title=SEED_TITLES[2], profile="assistant", category="示例·运维", project=False, starred=0,
         turns=[("【定时唤醒 1/20】示例 · 每日巡检\n\n只读巡检：检查各任务最近 24 小时是否有出错的回合、待确认账本是否有积压，有问题才展开，没有就回「OK」。",
                "OK：近 24 小时 0 个出错回合，待确认 0 条，磁盘剩余充足。")],
         files={}, artifacts=[],
         schedule=dict(cron="0 9 * * *", label="示例 · 每日巡检", max_fires=20,
                       prompt="只读巡检：检查各任务最近 24 小时是否有出错的回合、待确认账本是否有积压，有问题才展开，没有就回「OK」。")),
]


def _blocks(text: str, brief: str) -> str:
    return json.dumps([{"type": "thinking", "text": "（示例会话：过程块为演示占位）"},
                       {"type": "tool", "id": "seed_tool", "name": "Write", "brief": brief},
                       {"type": "text", "text": text}], ensure_ascii=False)


def _owner(c: sqlite3.Connection) -> int | None:
    r = c.execute("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1").fetchone()
    return r["id"] if r else None


def _existing_seed_ids(c: sqlite3.Connection) -> list[str]:
    rows = c.execute("SELECT id FROM sessions WHERE title LIKE ?", (SEED_PREFIX + "%",)).fetchall()
    return [r["id"] for r in rows]


def cmd_seed(*, force: bool = False, dry_run: bool = False) -> int:
    with db_mod.conn() as c:
        existing = _existing_seed_ids(c)
        owner = _owner(c)
    if existing and not force:
        print(f"示例数据已存在（{len(existing)} 个示例任务）——跳过。重做：helmopc-web seed --force")
        return 0
    plan = [f"分类 ×{len(SEED_CATEGORIES)}", "项目 ×1（含 1 个子任务）", f"示例任务 ×{len(SEEDS)}（含 1 条暂停的定时任务、1 个置顶产物、1 个收藏）"]
    print("将创建：" + "；".join(plan) + (f"；先删除旧示例任务 ×{len(existing)}" if existing else ""))
    if dry_run:
        print("（--dry-run：未写入）")
        return 0
    if existing:
        import shutil
        for sid in existing:                       # 与 DELETE /api/sessions/{sid}?purge 同口径
            ws = ws_mod.ws_of(sid)
            with db_mod.conn() as c:
                shared = db_mod.workspace_refcount(c, str(ws), exclude_sid=sid) > 0
                db_mod.delete_session(c, sid)      # 级联删 messages/turns/artifacts/jobs
            if not shared:
                shutil.rmtree(ws, ignore_errors=True)
        print(f"已删除旧示例任务 ×{len(existing)}")

    created = []
    # 分类
    cat_ids: dict[str, int] = {}
    with db_mod.conn() as c:
        for name, icon in SEED_CATEGORIES:
            if db_mod.category_name_taken(c, name):
                r = c.execute("SELECT id FROM categories WHERE name=?", (name,)).fetchone()
                cat_ids[name] = int(r["id"])
                continue
            cid = db_mod.create_category(c, name, icon)
            if owner is not None:
                c.execute("UPDATE categories SET owner_id=? WHERE id=?", (owner, cid))
            cat_ids[name] = cid
    # 项目（其下子任务 ①）
    project_id = None
    with db_mod.conn() as c:
        r = c.execute("SELECT id FROM projects WHERE title=?", (SEED_PROJECT,)).fetchone()
    if r is None:
        project_id, _pws = ws_mod.create_project(SEED_PROJECT, profile_mod.get("researcher"), None)
        with db_mod.conn() as c:
            if owner is not None:
                c.execute("UPDATE projects SET owner_id=? WHERE id=?", (owner, project_id))
            # 项目与其子任务不落分类：侧栏按「分类 → 否则最近」分桶，项目分组只在「最近」桶内生效
            # （子任务若带分类会脱离项目组、项目组计数显示 0——2026-12-22 复验实证）
    else:
        project_id = r["id"]

    base = datetime.now(UTC) - timedelta(days=1)
    for i, s in enumerate(SEEDS):
        prof = profile_mod.get(s["profile"])
        sid, ws = ws_mod.create_session(s["title"], prof, list(prof.skills), None,
                                        project_id=project_id if s["project"] else None)
        for rel, content in s["files"].items():
            p = Path(ws) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        with db_mod.conn() as c:
            db_mod.update_session(c, sid, touch=False,
                                  category_id=None if s["project"] else cat_ids[s["category"]],
                                  starred=s["starred"], owner_id=owner, engine="helmopc")
            total_cost, total_dur, in_tok, out_tok = 0.0, 0.0, 0, 0
            for k, (u, a) in enumerate(s["turns"]):
                t0 = base + timedelta(hours=1 + i, minutes=3 * k)
                t1 = t0 + timedelta(seconds=48 + 17 * k)
                tid = db_mod.create_turn(c, session_id=sid, status="done", mode="foreground", engine="helmopc",
                                         duration_s=round((t1 - t0).total_seconds(), 1), cost_usd=round(0.021 + 0.007 * k, 4),
                                         usage_json=json.dumps({"input_tokens": 8120 + 900 * k, "output_tokens": 640 + 120 * k}),
                                         started_at=t0.isoformat(), finished_at=t1.isoformat())
                uid_ = db_mod.add_message(c, session_id=sid, turn_id=tid, role="user", content=u, created_at=t0.isoformat())
                db_mod.add_message(c, session_id=sid, turn_id=tid, role="assistant", content=a,
                                         blocks_json=_blocks(a, s["turns"][k][0][:40]), created_at=t1.isoformat())
                db_mod.update_turn(c, tid, message_id=uid_)
                total_cost += 0.021 + 0.007 * k
                total_dur += (t1 - t0).total_seconds()
                in_tok += 8120 + 900 * k
                out_tok += 640 + 120 * k
                # 会话的 updated_at 跟随最后一轮（列表按最近动作排序）
            db_mod.update_session(c, sid, touch=False, cost_usd=round(total_cost, 4),
                                  usage_json=json.dumps({"input_tokens": in_tok, "output_tokens": out_tok}),
                                  updated_at=(base + timedelta(hours=1 + i, minutes=3 * (len(s["turns"]) - 1), seconds=60)).isoformat())
            for rel, kind, title, pinned in s["artifacts"]:
                p = Path(ws) / rel
                db_mod.upsert_artifact(c, session_id=sid, path=rel, kind=kind, title=title, size=p.stat().st_size,
                                       mtime=int(p.stat().st_mtime), created_by="agent", pinned=1 if pinned else 0,
                                       pinned_at=base.isoformat() if pinned else None)
            if s.get("schedule"):
                sch = s["schedule"]
                db_mod.create_job(c, kind="message", session_id=sid, label=sch["label"], prompt=sch["prompt"],
                                  cron=sch["cron"], max_fires=sch["max_fires"], status="paused",
                                  title=s["title"], owner_id=owner)
        created.append(sid)
    print(f"✓ 示例数据已写入：分类 {len(cat_ids)} / 项目 1 / 示例任务 {len(created)}")
    print("  打开 http://127.0.0.1:8792 → 首页看板与「最近」列表即可看到；定时任务在「定时任务」页（示例为暂停态）")
    return 0
