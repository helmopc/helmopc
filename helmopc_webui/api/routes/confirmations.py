"""首页「待确认」记账面（v0.9.13，rev29）。规则真源 helmopc_webui/confirmations.py。

GET   /api/confirmations?status=pending|replied|dismissed|all&sid=&limit=&category=  列表（属主过滤；category=只看某分类）+ pending_count
POST  /api/confirmations/send-drafts {ids?}                             统一发送（按会话合并一条；ids 限定条目）
PATCH /api/confirmations/{id}       {draft}                              存草稿（仅 pending）
POST  /api/confirmations/{id}/reply {text?, mode?}                       回复并发送回会话（text 缺省取 draft）
POST  /api/confirmations/{id}/dismiss {note?}                            标记已过时
POST  /api/admin/confirmations/backfill                                 手动回填（管理面）

普通面（不在 _ADMIN_PREFIXES）：登录即可；条目经所属会话的 owner_id 过滤——他人会话的条目
一律 404 不暴露存在性（与 _get_session_or_404 同语义）；admin / token 通道全见。
send-drafts 路由必须注册在 {item_id} 之前（Starlette 按注册序匹配，"send-drafts" 不是 int）。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ... import confirmations as cf
from ... import db as db_mod
from ...engine import EndpointNotConfigured
from ...security import userauth as _ua

router = APIRouter(prefix="/api")


def _item_or_404(c, item_id: int) -> dict:
    item = cf.get_item(c, item_id)
    if item is None or not _ua.owner_ok(item, _ua.current_user()):
        raise HTTPException(404, "条目不存在")
    return item


@router.get("/confirmations")
async def list_confirmations(status: str = "pending", sid: str | None = None, limit: int = 200,
                               category: int | None = None):
    st = status if status in ("pending", "replied", "dismissed", "all") else "pending"
    with db_mod.conn() as c:
        user = _ua.current_user()
        if sid:
            from .turns import _owned_or_404
            _owned_or_404(c, sid, "session not found")
        items = cf.list_items(c, user, st, sid, limit, category_id=category)
        pc = cf.pending_count(c, user, category_id=category)
    return {"items": [cf.to_api(x) for x in items], "pending_count": pc}


@router.post("/confirmations/send-drafts")
async def send_drafts(body: dict | None = None):
    ids = None
    if isinstance(body, dict) and isinstance(body.get("ids"), list):
        ids = [x for x in body["ids"] if isinstance(x, int)] or None
    r = await cf.send_drafts(_ua.current_user(), ids=ids)
    if r["sent"] == 0 and r["failed"] == 0:
        raise HTTPException(400, "没有待发送的草稿")
    return r


@router.post("/admin/confirmations/backfill")
async def admin_backfill():
    """手动回填（管理面：/api/admin 前缀对 cookie 用户要求 admin；token 双头通道照旧）。
    场景：升级前就停在【等待用户裁决】的会话没进账——v0.9.13 上线即实证。"""
    return cf.backfill()

@router.patch("/confirmations/{item_id}")
async def patch_confirmation(item_id: int, body: dict):
    body = body if isinstance(body, dict) else {}
    if "draft" not in body:
        raise HTTPException(400, "body 须含 draft")
    draft = body.get("draft")
    if draft is not None and not isinstance(draft, str):
        raise HTTPException(400, "draft 须为字符串")
    with db_mod.conn() as c:
        item = _item_or_404(c, item_id)
        if item["status"] != "pending":
            raise HTTPException(409, "该条目已回复，不能再改草稿")
        cf.set_draft(item_id, draft or "")
        return cf.to_api(cf.get_item(c, item_id))


@router.post("/confirmations/{item_id}/reply")
async def reply_confirmation(item_id: int, body: dict):
    body = body if isinstance(body, dict) else {}
    text = body.get("text") if isinstance(body.get("text"), str) else None
    mode = body.get("mode") if body.get("mode") in ("foreground", "background") else "foreground"
    with db_mod.conn() as c:
        item = _item_or_404(c, item_id)
    if item["status"] != "pending":
        raise HTTPException(409, "该条目已回复")
    text = (text if text is not None else (item.get("draft") or "")).strip()
    if not text:
        raise HTTPException(400, "回复内容为空")
    try:
        tid, resumed = await cf.send_reply(item, text, mode)
    except PermissionError as e:                 # W6.4 熔断（kill switch/canary 命中）
        raise HTTPException(403, str(e)) from e
    except EndpointNotConfigured as e:           # 未配端点：条目保持 pending、草稿保留
        raise HTTPException(400, str(e)) from e
    with db_mod.conn() as c:
        fresh = cf.get_item(c, item_id)
    return {"item": cf.to_api(fresh), "turn_id": tid, "await_resumed": resumed}


@router.post("/confirmations/{item_id}/dismiss")
async def dismiss_confirmation(item_id: int, body: dict | None = None):
    note = ""
    if isinstance(body, dict) and isinstance(body.get("note"), str):
        note = body["note"]
    with db_mod.conn() as c:
        item = _item_or_404(c, item_id)
        if item["status"] != "pending":
            raise HTTPException(409, "该条目已回复")
        cf.dismiss(item_id, note)
        return cf.to_api(cf.get_item(c, item_id))
