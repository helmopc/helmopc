"""团队完工门（团队功能复查 C2，2026-12-16）——纯函数，loop._completion_gate 调用。

「团队」任务类型的纪律此前全在提示词：lead 不写任务单、不派评审也能收工。
本门在纯文本终局前做确定性检查（最多注入 TEAM_GATE_MAX_NUDGES 次续战提示）：
  (a) 派发了子任务却没有任务单（任务单先行）→ 打回；
  (b) 任务单里仍有 todo/doing/review/blocked → 打回（列出来）；
  (c) work/team/REPORT.md 不存在或没有「评审结论」节 → 打回；
  (d) 本轮没派过评审岗（周砚/顾聆/方维正/贺聿岩/唐守拙），宿主也没报
      「此前轮次已评审」（HELMOPC_TEAM_REVIEW_DONE=1）→ 打回。
任务单真源：work/team/tasks.json（TeamTask 工具写）优先，否则解析 TASKS.md 表格。
没派单且没有任务单 = lead 判断「5 分钟小事直接做」，放行。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from helmopc.constants import TEAM_REVIEWER_TYPES

TEAM_GATE_ENV = "HELMOPC_TEAM_GATE"
TEAM_REVIEW_DONE_ENV = "HELMOPC_TEAM_REVIEW_DONE"
TEAM_GATE_MAX_NUDGES = 2
REVIEWER_TYPES = TEAM_REVIEWER_TYPES      # 单一真源在 helmopc.constants（平台 session_team_usage 同读）
_OPEN_STATES = ("todo", "doing", "review", "blocked")
TASKS_MD = ("work", "team", "TASKS.md")
TASKS_JSON = ("work", "team", "tasks.json")
REPORT_MD = ("work", "team", "REPORT.md")


def gate_enabled() -> bool:
    return (os.environ.get(TEAM_GATE_ENV, "").strip() == "1")


def _load_tasks(cwd: Path) -> tuple[list[dict], str | None]:
    """→ (任务列表, 来源)。tasks.json 优先；否则解析 TASKS.md 表格；都没有=([], None)。"""
    tj = cwd.joinpath(*TASKS_JSON)
    if tj.is_file():
        try:
            data = json.loads(tj.read_text(encoding="utf-8"))
            items = data.get("tasks") if isinstance(data, dict) else data
            if isinstance(items, list):
                return [t for t in items if isinstance(t, dict)], "tasks.json"
        except (ValueError, OSError):
            pass
    tm = cwd.joinpath(*TASKS_MD)
    if tm.is_file():
        rows: list[dict] = []
        for ln in tm.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln.startswith("|") or set(ln) <= set("|-: "):
                continue
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if not cells or cells[0] in ("id", "ID"):
                continue
            # 表头契约：| id | 负责人 | 目标 | 契约 | 验收人 | 依赖 | 状态 |——状态取最后一个非空单元
            status = next((c for c in reversed(cells) if c), "")
            rows.append({"id": cells[0], "title": cells[2] if len(cells) > 2 else "",
                         "owner": cells[1] if len(cells) > 1 else "",
                         "status": status.lower()})
        return rows, "TASKS.md"
    return [], None


def evaluate(*, cwd: Path, dispatch_log: list[dict] | None, final_text: str,
             review_done: bool = False, attempt: int = 1) -> str | None:
    """返回 None=放行收工；返回字符串=注入的续战提示（≤TEAM_GATE_MAX_NUDGES 由调用方计）。"""
    log = [d for d in (dispatch_log or []) if isinstance(d, dict)]
    tasks, source = _load_tasks(Path(cwd))
    tag = f"（团队完工门第 {attempt}/{TEAM_GATE_MAX_NUDGES} 次，之后将接受你的结论）"
    if not tasks and not log:
        return None                      # 未拆解的小事：放行
    if log and not tasks:
        return ("【团队完工门未过】本轮派发了子任务，但没有任务单 work/team/TASKS.md"
                "（铁律：任务单先行）。请先写任务单（id/负责人/目标/交付契约/验收人/"
                "依赖/状态），把已派子任务登记进去并置终态，再交付。" + tag)
    open_rows = [t for t in tasks
                 if str(t.get("status") or "").strip().lower() in _OPEN_STATES]
    if open_rows:
        lines = [f"- {t.get('id', '?')} {t.get('title', '')[:40]} → {t.get('status')}"
                 for t in open_rows[:8]]
        return ("【团队完工门未过】任务单仍有未终态的子任务（" + (source or "") + "）：\n  "
                + "\n  ".join(lines)
                + "\n终态只能是 done 或 failed（+原因）。继续推进/改派/升级用户后更新任务单，"
                  "不要把 doing 留在交付里。" + tag)
    rep = Path(cwd).joinpath(*REPORT_MD)
    if not rep.is_file() or "评审结论" not in rep.read_text(encoding="utf-8", errors="replace"):
        return ("【团队完工门未过】work/team/REPORT.md 缺失或没有「评审结论」节。"
                "综合交付必须含：谁做了什么 / 证据路径 / 评审结论 / 未完成与原因 / 建议下一步。"
                + tag)
    reviewed = review_done or any(str(d.get("type")) in REVIEWER_TYPES for d in log)
    if not reviewed:
        return ("【团队完工门未过】全部子任务 done 后必须过独立评审门：派 "
                + "/".join(REVIEWER_TYPES)
                + " 中与风险匹配的一位（prompt 只给需求原文+验收标准+产物路径+风险清单，"
                  "不给实现过程），评审结论写进 REPORT.md 的「评审结论」节。"
                  "阻塞项建修复任务回原责任岗（≤2 轮）。" + tag)
    _ = final_text
    return None
