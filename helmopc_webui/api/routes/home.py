"""首页布局（v0.9.12）：每个用户一份可自定义的 widget 布局，存 kv 表（无 schema 迁移）。

GET /api/home/layout → 记录（{v, template, layout}）或 null（前端用模板缺省）
PUT /api/home/layout → 服务端校验后整份落库

路径不走 /api/settings/（该前缀整体属管理面 _ADMIN_PREFIXES，普通用户 403——首跑对赌 3 红定谳）；
用户级数据走普通面 /api/home/，认证即可，隔离靠键。

键：`home_layout:<uid>`；token / 宽限通道（current_user() 为 None）读写 `home_layout:global`。
读=已登录用户读自己的；写=本人写自己的——键本身按 uid 隔离，B 读不到 A 的布局。
校验（非法一律 400，不落库）：layout 为数组且 ≤ 24 项；每项 id 非空短串且唯一、
type ∈ HOME_WIDGET_TYPES（与 ui/src/components/home/widgets.tsx 的 registry 同步）、
w ∈ {3,4,6,8,12}、h ∈ 1..4、props 为对象；template 为 ≤32 字符的 [a-z0-9_-]；整份 ≤ 64KB。
"""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, HTTPException

from ... import db as db_mod
from ...security import userauth as _ua

router = APIRouter(prefix="/api")

# 与前端 registry 同步：新增 widget 时两边各加一项（前端 widgets.tsx 顶部注释写了拓展点）
HOME_WIDGET_TYPES = frozenset({
    "quick", "recent", "artifacts", "schedule", "cost", "team", "system", "notes", "links",
    "confirmations"})            # v0.9.13：待确认记账 widget
WIDTHS = frozenset({3, 4, 6, 8, 12})
MAX_ITEMS = 24
MAX_BYTES = 64 * 1024
MAX_PROP_STR = 8000            # 单个字符串值上限（便签正文 / 链接标签）
_TEMPLATE_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _key(user) -> str:
    return f"home_layout:{user['id']}" if user else "home_layout:global"


def validate_layout(body) -> dict:
    """校验并归一化 PUT 体；非法抛 ValueError（路由映射 400）。"""
    if not isinstance(body, dict):
        raise ValueError("body 须为对象")
    # v2（v0.9.13）= 已含「待确认」迁移语义：PUT 保留前端回传的 v2，否则用户删掉该 widget 后
    # 下一次 GET 又会被加回（迁移只在 v1 记录上做一次）
    out = {"v": 2 if type(body.get("v")) is int and body.get("v") == 2 else 1}
    template = body.get("template", "default")
    if not isinstance(template, str) or not _TEMPLATE_RE.match(template):
        raise ValueError("template 非法（≤32 字符的 [a-z0-9_-]）")
    out["template"] = template
    layout = body.get("layout")
    if not isinstance(layout, list):
        raise ValueError("layout 须为数组")
    if len(layout) > MAX_ITEMS:
        raise ValueError(f"layout 最多 {MAX_ITEMS} 项")
    seen: set[str] = set()
    norm = []
    for i, it in enumerate(layout):
        if not isinstance(it, dict):
            raise ValueError(f"layout[{i}] 须为对象")
        wid = it.get("id")
        if not isinstance(wid, str) or not _ID_RE.match(wid):
            raise ValueError(f"layout[{i}].id 非法")
        if wid in seen:
            raise ValueError(f"layout id 重复：{wid}")
        seen.add(wid)
        typ = it.get("type")
        if typ not in HOME_WIDGET_TYPES:
            raise ValueError(f"layout[{i}].type 未登记：{typ!r}")
        w, h = it.get("w", 4), it.get("h", 1)
        # bool 是 int 子类：True 不能当 1 混过
        if isinstance(w, bool) or w not in WIDTHS:
            raise ValueError(f"layout[{i}].w 须为 3/4/6/8/12")
        if isinstance(h, bool) or not isinstance(h, int) or not 1 <= h <= 4:
            raise ValueError(f"layout[{i}].h 须为 1..4")
        props = it.get("props", {})
        if not isinstance(props, dict):
            raise ValueError(f"layout[{i}].props 须为对象")
        for k, v in props.items():
            if not isinstance(k, str) or len(k) > 64:
                raise ValueError(f"layout[{i}].props 键非法")
            if isinstance(v, str) and len(v) > MAX_PROP_STR:
                raise ValueError(f"layout[{i}].props.{k} 超长（>{MAX_PROP_STR} 字符）")
        norm.append({"id": wid, "type": typ, "w": int(w), "h": int(h), "props": props})
    out["layout"] = norm
    raw = json.dumps(out, ensure_ascii=False)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("布局超过 64KB")
    return out


@router.get("/home/layout")
def get_home_layout():
    u = _ua.current_user()
    with db_mod.conn() as c:
        raw = db_mod.kv_get(c, _key(u))
    if not raw:
        return None
    try:
        rec = json.loads(raw)
    except ValueError:
        return None
    # v1 → v2 一次性迁移（v0.9.13）：老布局没有「待确认」widget → 头部插入一个（8×2），升 v2 落库；
    # 之后用户删掉它不会被加回（PUT 保留 v2）。已满 24 项不加。
    if isinstance(rec, dict) and rec.get("v", 1) == 1 and isinstance(rec.get("layout"), list):
        lay = rec["layout"]
        if not any(isinstance(x, dict) and x.get("type") == "confirmations" for x in lay) and len(lay) < MAX_ITEMS:
            wid = "confirm-v13"
            while any(isinstance(x, dict) and x.get("id") == wid for x in lay):
                wid += "x"
            rec["layout"] = [{"id": wid, "type": "confirmations", "w": 8, "h": 2, "props": {}}] + lay
        rec["v"] = 2
        with db_mod.conn() as c:
            db_mod.kv_set(c, _key(u), json.dumps(rec, ensure_ascii=False))
    return rec


@router.put("/home/layout")
def put_home_layout(body: dict):
    u = _ua.current_user()
    try:
        norm = validate_layout(body)
    except ValueError as e:
        raise HTTPException(400, str(e))
    with db_mod.conn() as c:
        db_mod.kv_set(c, _key(u), json.dumps(norm, ensure_ascii=False))
    return norm
