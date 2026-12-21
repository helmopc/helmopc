"""首页「待确认」记账（v0.9.13，rev29）：各会话回复末尾【等待用户裁决】块里的条目汇成一本账。

用户 2026-12-19：想在首页搞一个 todo 记账——各会话里希望我确认的东西可以在首页逐项确认并把结果
发送回各会话；会话内回复与首页回复都要记账并标「已回复」；追加：可以「回复一个发送一个」，也可以
「先逐项回复，再统一发送」。

规则（确定性，不调模型；规格 work/confirm-ledger-spec.md）：
- 提取：engine._finish 在 done 轮紧随 scheduler.check_await_gate 调 record_from_reply——
  取最后一个行首标记行到下一个标题行/分隔线之间的文本；标记行同行文字=前言；编号行起一条，
  其余非空行并入当前条目；无编号条目但有前言 → 整段作一条。
- 同题重提：qhash（问题文本归一化 sha1[:16]）命中该会话 pending 行 → 只更新 last_seen_at /
  seen_count / turn_id，草稿与状态不动；否则新建 pending。
- 会话内回复：routes/turns.py::post_message 成功 submit 后调 mark_session_replied——该会话
  全部 pending → replied（via=session，reply=那条用户消息）。用户在会话里说了话就是裁决本身。
- 首页回复：send_reply 先把答复作为用户消息投回会话（resume_await_jobs + ENGINE.submit），
  成功后才记账（via=home，reply_turn_id=新 turn）；发送失败条目保持 pending、草稿保留。
- 统一发送：send_drafts 把本人「pending 且有草稿」的条目按会话分组，各发一条合并消息，逐条记账。
- 不自动 supersede：agent 是否仍在等某一条只有用户知道；用户可 dismiss（标已过时）。
"""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

from . import db as db_mod
from .util import iso

MAX_ITEMS_PER_BLOCK = 12
MAX_QUESTION = 2000
MAX_NOTE = 1000
MAX_DRAFT = 8000
MAX_REPLY = 2000
Q_PREFIX = 300                 # 发回会话的消息里「问：」截断长度
REPLY_GRACE_MIN = 10          # 答复/忽略后同题不复活的宽限期（分钟）
_ITEM_RE = re.compile(r"^\s*(\d{1,2})[.、．)）]\s+(.*)$")   # 条目原文保留 markdown（展示时 plain() 去强调符）


# ---------------------------------------------------------------- 解析
def parse_await_block(content: str) -> tuple[str, list[str]]:
    """回复末尾的【等待用户裁决】块 → (前言, [条目…])。

    以**最后一个**行首标记行为起点（宪法 §2.8④ 要求标记块放回复末尾；取最后一个防正文
    引用标记文本时误截）；到下一个标题行（#）/分隔线（---）为止。无标记 → ("", [])。
    """
    from .scheduler import _AWAIT_LINE_RE, AWAIT_MARK
    lines = (content or "").splitlines()
    idx = [i for i, ln in enumerate(lines) if _AWAIT_LINE_RE.match(ln)]
    if not idx:
        return "", []
    start = idx[-1]
    ln0 = lines[start].strip()
    note = ln0[ln0.index(AWAIT_MARK) + len(AWAIT_MARK):].strip().strip("*").strip()   # 去掉加粗尾巴
    items: list[str] = []
    for ln in lines[start + 1:]:
        s = ln.strip()
        if re.match(r"#{1,6}\s", s) or re.fullmatch(r"-{3,}|\*{3,}|_{3,}", s):
            break
        m = _ITEM_RE.match(ln)
        if m:
            items.append(m.group(2).strip())
        elif s and items:
            items[-1] = f"{items[-1]}\n{s}" if items[-1] else s
        elif s:
            note = f"{note}\n{s}" if note else s       # 首个编号行之前的说明文字并入前言
    if not items and note:
        items = [note]
    items = [q.strip() for q in items if q and q.strip()]
    return note[:MAX_NOTE], [q[:MAX_QUESTION] for q in items[:MAX_ITEMS_PER_BLOCK]]


def qhash(question: str) -> str:
    """问题文本归一化（去 markdown 强调符/反引号/全部空白）后的 sha1 前 16。"""
    norm = re.sub(r"[\s`*]+", "", question or "")
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]          # noqa: S324 — 去重键非密码学用途


def plain(question: str) -> str:
    """展示用：去掉 markdown 强调符与反引号（保留换行）。"""
    return re.sub(r"(\*\*|__|`+)", "", question or "").strip()


# ---------------------------------------------------------------- 记账
_Q_LINE_RE = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.、．)）])\s*(?:\*\*)?(.+)$")
_ASK_RE = re.compile(r"(？\s*$|吗[？?]?\s*$|要不要|是否|能否|可否|请(?:确认|拍板|选择|回复|裁决|定夺|决定)|"
                     r"需要你|等你|待你|由你|你来定|你定|你拍板)")
_EXPLAIN_RE = re.compile(r"^(?:为什么|为何|什么是|怎么理解|如何理解)")
_CTX_RE = re.compile(r"等你|需要你|待你|请你|请确认|请拍板|请选择|由你|你定|要不要|是否|裁决|确认|？")
_SECTION_RE = re.compile(r"^#{1,6}\s")


def parse_implicit_block(content: str) -> list[str]:
    """无标准标记时的兜底（v0.9.16，用户：「无论在哪里处理了这些问题，都要全局标记」——
    生产实测 19 个会话用「要不要我…？/需要你…吗？/等你一句话/待你回复：1)…」收尾却没入账）：
    取最后一个带「待/裁决/确认/等你/需要你/问题/决定/选项」字样的标题之后的区域（没有就取末 6 行），
    区域里有向你提问的语境时，抓编号/要点行里的问句；没有条目行但末行整句是提问 → 整句一条。
    解释性问句（为什么/为何/什么是…）不算。"""
    lines = [ln.rstrip() for ln in (content or "").splitlines() if ln.strip()]
    if not lines:
        return []
    start = None
    for i in range(len(lines) - 1, -1, -1):
        if _SECTION_RE.match(lines[i]) and re.search(r"待|裁决|确认|等你|需要你|问题|决定|选项|选择", lines[i]):
            start = i + 1
            break
    region = lines[start:] if start is not None else lines[-6:]
    if not region or not _CTX_RE.search(" ".join(region)):
        return []
    items: list[str] = []
    for ln in region:
        m = _Q_LINE_RE.match(ln)
        if m and _ASK_RE.search(ln) and not _EXPLAIN_RE.search(m.group(1)):
            items.append(m.group(1).strip())
    if not items:
        last = region[-1].strip()
        if (not _SECTION_RE.match(last) and len(last) < 400 and _ASK_RE.search(last)
                and not _EXPLAIN_RE.search(last)):
            items = [last]
    return [q[:MAX_QUESTION] for q in items if q][:MAX_ITEMS_PER_BLOCK]


IMPLICIT_NOTE = "（未写标准标记【等待用户裁决】，按结尾提问识别）"


def awaiting_items(content: str) -> tuple[str, list[str]]:
    """回复是否在等用户裁决 → (前言, 条目)：标准标记块优先；无标记则按结尾提问兜底。"""
    from .scheduler import _await_hit
    if _await_hit(content):
        return parse_await_block(content)
    items = parse_implicit_block(content)
    return (IMPLICIT_NOTE if items else ""), items


_PLATFORM_PREFIXES = ("【定时唤醒", "【平台续跑", "【平台通知", "【裁决答复", "【系统")


def is_platform_text(text) -> bool:
    """平台投递的用户角色消息（唤醒/续跑/通知/首页裁决答复/系统）——不算用户裁决，不触碰列表。"""
    return str(text or "").startswith(_PLATFORM_PREFIXES)


def record_from_reply(sid: str, tid, content: str) -> int:
    """done 轮收尾：回复在等裁决（标准标记块或结尾提问）→ 建条目 / 同题重提只更新。返回新建条数。"""
    if not sid:
        return 0
    note, items = awaiting_items(content)
    if not items:
        return 0
    now = iso()
    cutoff = (datetime.now(UTC) - timedelta(minutes=REPLY_GRACE_MIN)).isoformat()
    created = 0
    with db_mod.conn() as c:
        pending = {r["qhash"]: r for r in c.execute(
            "SELECT id, qhash FROM confirmations WHERE session_id=? AND status='pending'",
            (sid,)).fetchall()}
        # 刚答复/刚忽略的同题（REPLY_GRACE_MIN 内）不复活：首页回复会触发会话新一轮，agent 常把
        # 整块问题原样复述一遍——没有这道闸，刚答完的条目立刻又回到待回复（e2e 首跑实证）。
        # 文本不同的追问（qhash 不同）照常新建；宽限期外的重提也照常新建。
        recent = {r["qhash"] for r in c.execute(
            "SELECT qhash FROM confirmations WHERE session_id=? AND status IN ('replied','dismissed') "
            "AND replied_at >= ?", (sid, cutoff)).fetchall()}
        for q in items:
            h = qhash(q)
            if not h or h in recent:
                continue
            if h in pending:
                c.execute("UPDATE confirmations SET last_seen_at=?, seen_count=seen_count+1, "
                          "turn_id=COALESCE(?, turn_id) WHERE id=?", (now, tid, pending[h]["id"]))
            else:
                c.execute(
                    "INSERT INTO confirmations(session_id, turn_id, qhash, question, note, status,"
                    " created_at, last_seen_at, seen_count) VALUES(?,?,?,?,?,'pending',?,?,1)",
                    (sid, tid, h, q, note or None, now, now))
                created += 1
    return created


def mark_session_replied(sid: str, text: str, tid=None) -> int:
    """用户在会话里回了话 → 该会话全部 pending 记 replied（via=session）。返回条数。"""
    if not sid:
        return 0
    with db_mod.conn() as c:
        cur = c.execute(
            "UPDATE confirmations SET status='replied', via='session', reply=?, replied_at=?, "
            "reply_turn_id=COALESCE(?, reply_turn_id) WHERE session_id=? AND status='pending'",
            ((text or "")[:MAX_REPLY], iso(), tid, sid))
        return cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0


def set_draft(item_id: int, draft: str) -> None:
    with db_mod.conn() as c:
        c.execute("UPDATE confirmations SET draft=? WHERE id=? AND status='pending'",
                  ((draft or "")[:MAX_DRAFT], item_id))


def dismiss(item_id: int, note: str = "") -> None:
    with db_mod.conn() as c:
        c.execute("UPDATE confirmations SET status='dismissed', reply=?, replied_at=? "
                  "WHERE id=? AND status='pending'", ((note or "")[:MAX_REPLY] or None, iso(), item_id))


# ---------------------------------------------------------------- 回填（v0.9.14）
def backfill() -> dict:
    """一次性回填：非归档会话里「最后一条 user/assistant 消息是带标记的 assistant 回复」= 仍在等裁决
    → 其条目入账（走 record_from_reply，同题去重）。

    背景（v0.9.13 上线后用户：「待确认项是不是不全？」）：入账只挂在 turn 收尾钩子上，升级前就已停在
    【等待用户裁决】的会话永远进不了账——生产实测 12 个会话在等、账上 0 条。判定只看消息序：
    标记回复之后若有任何用户消息（含平台续跑/唤醒投递）即视为已在处理，不回填。
    返回 {sessions, awaiting, created}。
    """
    cands: list[tuple[str, object, str]] = []
    with db_mod.conn() as c:
        sids = [r[0] for r in c.execute(
            "SELECT id FROM sessions WHERE COALESCE(status,'') != 'archived'")]
        for sid in sids:
            m = c.execute(
                "SELECT role, content, turn_id FROM messages WHERE session_id=? AND role IN "
                "('user','assistant') ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
            if not m or m["role"] != "assistant":
                continue
            content = m["content"] or ""
            _note, items = awaiting_items(content)               # 标准块或结尾提问兜底（v0.9.16）
            if not items:
                continue
            cands.append((sid, m["turn_id"], content))
    created = 0
    for sid, tid, content in cands:
        try:
            created += record_from_reply(sid, tid, content)
        except Exception:  # noqa: BLE001 — 单会话失败不拖垮回填
            import logging
            logging.getLogger(__name__).exception("待确认回填失败 sid=%s", sid)
    return {"sessions": len(sids), "awaiting": len(cands), "created": created}


def backfill_once() -> dict | None:
    """启动时后台跑一次（kv `confirmations_backfill` 记账，幂等）；手动接口可无视标记重跑 backfill()。"""
    import logging
    with db_mod.conn() as c:
        if db_mod.kv_get(c, "confirmations_backfill"):
            return None
        db_mod.kv_set(c, "confirmations_backfill", "1")
    r = backfill()
    logging.getLogger(__name__).info(
        "待确认回填：扫 %d 会话，%d 个仍在等裁决，新建 %d 条", r["sessions"], r["awaiting"], r["created"])
    return r

# ---------------------------------------------------------------- 查询
_SEL = ("SELECT cf.*, s.title AS session_title, s.owner_id AS owner_id, "
        "s.status AS session_status, s.category_id AS category_id "
        "FROM confirmations cf JOIN sessions s ON s.id = cf.session_id ")


def _order(status: str) -> str:
    if status == "pending":
        return " ORDER BY COALESCE(cf.last_seen_at, cf.created_at) DESC, cf.id ASC"   # 同一轮内按提问顺序
    return " ORDER BY COALESCE(cf.replied_at, cf.created_at) DESC, cf.id ASC"


def list_items(c, user, status: str = "pending", sid: str | None = None, limit: int = 200,
              category_id: int | None = None) -> list[dict]:
    """按属主过滤（owner_ok 同一把尺：普通用户只见自己会话的条目）。pending 排除已归档会话。
    category_id：只看某分类下的会话（用户 12-20：「只看代码分类下的会话」）。"""
    from .security.userauth import owner_ok
    if status == "pending":
        sql = _SEL + "WHERE cf.status='pending' AND COALESCE(s.status,'') != 'archived'"
    elif status in ("replied", "dismissed"):
        sql = _SEL + f"WHERE cf.status='{status}'"
    else:
        sql = _SEL + "WHERE 1=1"
    args: list = []
    if sid:
        sql += " AND cf.session_id=?"
        args.append(sid)
    if category_id is not None:
        sql += " AND s.category_id=?"
        args.append(int(category_id))
    sql += _order(status)
    rows = [dict(r) for r in c.execute(sql, args).fetchall()]
    rows = [r for r in rows if user is None or owner_ok(r, user)]
    return rows[: max(1, min(1000, int(limit or 200)))]


def pending_count(c, user, category_id: int | None = None) -> int:
    return len(list_items(c, user, "pending", limit=1000, category_id=category_id))


def get_item(c, item_id: int):
    r = c.execute(_SEL + "WHERE cf.id=?", (item_id,)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------- 发回会话
def format_single(question: str, reply: str) -> str:
    q = plain(question).replace("\n", " ")
    if len(q) > Q_PREFIX:
        q = q[:Q_PREFIX] + "…"
    return f"【裁决答复】（来自首页·待确认）\n问：{q}\n答：{reply.strip()}"


def format_group(items: list[dict]) -> str:
    parts = [f"【裁决答复】（来自首页·待确认，共 {len(items)} 项）"]
    for i, it in enumerate(items, 1):
        q = plain(it["question"]).replace("\n", " ")
        if len(q) > Q_PREFIX:
            q = q[:Q_PREFIX] + "…"
        parts.append(f"{i}. 问：{q}\n   答：{(it['draft'] or '').strip()}")
    return "\n".join(parts)


async def _submit(sid: str, text: str, mode: str) -> tuple[int, int]:
    """投递用户消息到会话：恢复 await 暂停的唤醒 + 引擎 submit。返回 (turn_id, 恢复 job 数)。"""
    from .engine import ENGINE
    from .scheduler import resume_await_jobs
    resumed = resume_await_jobs(sid)
    tid = await ENGINE.submit(sid, text, mode if mode in ("foreground", "background") else "foreground")
    with db_mod.conn() as c:
        db_mod.kv_del(c, f"autocont:{sid}")
        db_mod.kv_del(c, f"autocont_prev:{sid}")
    return tid, resumed


async def send_reply(item: dict, text: str, mode: str = "foreground") -> tuple[int, int]:
    """首页逐项回复：先发回会话，成功才记账。返回 (turn_id, 恢复 job 数)。"""
    msg = format_single(item["question"], text)
    tid, resumed = await _submit(item["session_id"], msg, mode)
    with db_mod.conn() as c:
        c.execute("UPDATE confirmations SET status='replied', via='home', reply=?, replied_at=?, "
                  "reply_turn_id=? WHERE id=? AND status='pending'",
                  (text.strip()[:MAX_REPLY], iso(), tid, item["id"]))
    return tid, resumed


async def send_drafts(user, ids=None) -> dict:
    """统一发送：本人「pending 且有草稿」的条目按会话分组各发一条合并消息，逐条记账。

    ids：只发这些条目（widget 按分类过滤时只发过滤视图内的草稿）；None = 全部。
    返回 {results:[{id, ok, turn_id?, error?}], sent, failed, sessions}。单会话失败只影响该组
    （条目保持 pending、草稿保留）。
    """
    with db_mod.conn() as c:
        rows = [r for r in list_items(c, user, "pending", limit=1000) if (r.get("draft") or "").strip()]
    if ids is not None:
        want = {int(x) for x in ids}
        rows = [r for r in rows if int(r["id"]) in want]
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["session_id"], []).append(r)
    results: list[dict] = []
    for sid, items in groups.items():
        try:
            if len(items) == 1:
                msg = format_single(items[0]["question"], items[0]["draft"])
            else:
                msg = format_group(items)
            tid, _resumed = await _submit(sid, msg, "foreground")
        except Exception as e:  # noqa: BLE001 — 单组失败不拖垮其它会话
            for it in items:
                results.append({"id": it["id"], "ok": False, "error": str(e)[:300]})
            continue
        with db_mod.conn() as c:
            for it in items:
                c.execute("UPDATE confirmations SET status='replied', via='home', reply=?, replied_at=?, "
                          "reply_turn_id=? WHERE id=? AND status='pending'",
                          ((it["draft"] or "").strip()[:MAX_REPLY], iso(), tid, it["id"]))
                results.append({"id": it["id"], "ok": True, "turn_id": tid})
    sent = sum(1 for r in results if r["ok"])
    return {"results": results, "sent": sent, "failed": len(results) - sent, "sessions": len(groups)}


def to_api(row: dict) -> dict:
    """对外形态：会话标题并入；属主列不下发。"""
    out = {k: row.get(k) for k in (
        "id", "session_id", "turn_id", "qhash", "question", "note", "status", "draft", "reply", "via",
        "reply_turn_id", "replied_at", "created_at", "last_seen_at", "seen_count")}
    out["session_title"] = row.get("session_title")
    out["category_id"] = row.get("category_id")
    return out


__all__ = ["parse_await_block", "parse_implicit_block", "awaiting_items", "is_platform_text", "IMPLICIT_NOTE", "qhash", "plain", "record_from_reply", "mark_session_replied", "backfill", "backfill_once",
           "set_draft", "dismiss", "list_items", "pending_count", "get_item", "format_single",
           "format_group", "send_reply", "send_drafts", "to_api", "MAX_DRAFT", "MAX_REPLY"]
