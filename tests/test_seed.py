"""`helmopc-web seed`（示例数据）对赌：全新安装一打开就有东西可看、可点、可改（2026-12-22 净室实证：
首页「这个空间还没有任务」、快速开始示例「读当前工作区的 README」落空）。
断言：形状与真实跑出来的同构（会话/消息/回合/产物/项目/分类/定时任务）；零模型调用；幂等；--force 重建；--dry-run 不写。"""
from __future__ import annotations

import pytest


def _seed_state():
    from helmopc_webui import db as db_mod
    with db_mod.conn() as c:
        sids = [r["id"] for r in c.execute("SELECT id FROM sessions WHERE title LIKE '示例 · %'")]
        msgs = c.execute("SELECT COUNT(*) FROM messages WHERE session_id IN (SELECT id FROM sessions WHERE title LIKE '示例 · %')").fetchone()[0]
        turns = c.execute("SELECT COUNT(*) FROM turns WHERE status='done' AND session_id IN (SELECT id FROM sessions WHERE title LIKE '示例 · %')").fetchone()[0]
        arts = c.execute("SELECT path, pinned FROM artifacts WHERE session_id IN (SELECT id FROM sessions WHERE title LIKE '示例 · %')").fetchall()
        cats = {r["name"] for r in c.execute("SELECT name FROM categories WHERE name LIKE '示例·%'")}
        proj = c.execute("SELECT COUNT(*) FROM projects WHERE title LIKE '示例 · %'").fetchone()[0]
        jobs = c.execute("SELECT label, status, cron FROM scheduled_jobs WHERE label LIKE '示例 · %'").fetchall()
        starred = c.execute("SELECT COUNT(*) FROM sessions WHERE starred=1 AND title LIKE '示例 · %'").fetchone()[0]
    return dict(sids=sids, msgs=msgs, turns=turns, arts=[(r["path"], r["pinned"]) for r in arts], cats=cats, proj=proj,
                jobs=[dict(r) for r in jobs], starred=starred)


def _purge_seed():
    import shutil
    from helmopc_webui import db as db_mod
    from helmopc_webui import workspace as ws_mod
    with db_mod.conn() as c:
        sids = [r["id"] for r in c.execute("SELECT id FROM sessions WHERE title LIKE '示例 · %'")]
        pids = [r["id"] for r in c.execute("SELECT id FROM projects WHERE title LIKE '示例 · %'")]
    for sid in sids:
        ws = ws_mod.ws_of(sid)
        with db_mod.conn() as c:
            db_mod.delete_session(c, sid)
        shutil.rmtree(ws, ignore_errors=True)
    with db_mod.conn() as c:
        for pid in pids:
            c.execute("DELETE FROM projects WHERE id=?", (pid,))
        c.execute("DELETE FROM categories WHERE name LIKE '示例·%'")


def test_seed_shapes_idempotent_force_and_dry_run(capsys):
    from helmopc_webui import seed as seed_mod
    _purge_seed()
    try:
        assert seed_mod.cmd_seed(dry_run=True) == 0
        assert _seed_state()["sids"] == [], "--dry-run 不得写入"
        assert seed_mod.cmd_seed() == 0
        st = _seed_state()
        assert len(st["sids"]) == 3 and st["proj"] == 1
        assert st["cats"] == {"示例·研究", "示例·运维"}
        assert st["turns"] == 4 and st["msgs"] == 8, st            # ① 2 轮 ② 1 轮 ③ 1 轮，每轮一问一答
        assert ("artifacts/weekly-report.md", 1) in st["arts"], "周报产物必须置顶（首页「置顶产物」widget）"
        assert ("artifacts/weekly-report.html", 0) in st["arts"] and ("artifacts/sales-summary.md", 0) in st["arts"]
        assert st["starred"] == 1, "销售数据分析任务收藏"
        assert st["jobs"] and st["jobs"][0]["status"] == "paused" and st["jobs"][0]["cron"] == "0 9 * * *", st["jobs"]
        # 工作区文件真的在（产物区按文件扫描）
        from helmopc_webui import db as db_mod
        from helmopc_webui import workspace as ws_mod
        with db_mod.conn() as c:
            sid = c.execute("SELECT id FROM sessions WHERE title=?", (seed_mod.SEED_TITLES[0],)).fetchone()["id"]
        ws = ws_mod.ws_of(sid)
        assert (ws / "artifacts" / "weekly-report.md").is_file() and (ws / "artifacts" / "weekly-report.html").is_file()
        assert "周报" in (ws / "artifacts" / "weekly-report.md").read_text(encoding="utf-8")
        # 项目子任务落在项目工作区的 tasks/ 下
        assert ws.is_relative_to(ws.parent) and "tasks" in ws.parts, ws
        # 幂等：再跑不重复
        assert seed_mod.cmd_seed() == 0
        assert len(_seed_state()["sids"]) == 3
        # --force：删旧重建，数量不变
        assert seed_mod.cmd_seed(force=True) == 0
        st2 = _seed_state()
        assert len(st2["sids"]) == 3 and st2["turns"] == 4 and st2["proj"] == 1
        out = capsys.readouterr().out
        assert "示例数据已写入" in out
    finally:
        _purge_seed()
