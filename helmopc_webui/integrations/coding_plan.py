"""GLM Coding Plan 额度（2026-12-21 用户需求：配置用了 Coding Plan 时，侧栏底栏
「累计 tokens」与「额度剩余（5 小时 / 周 / 月）」每 30s 轮换显示）。

数据源：智谱监控接口 ``GET {host}/api/monitor/usage/quota/limit``——官方控制台与
社区状态栏插件（dsh-glm-quota / QuotaBarWin / glm-for-copilot）打的是同一个接口
（2026-12-21 三源交叉 + 生产只读实测，见 notes）。

- **判定**：引擎端点（model_picker.engine_endpoint，与引擎 provider_config 同序）
  的 host 落在 open.bigmodel.cn / bigmodel.cn（国内站）或 api.z.ai（海外站）才算
  「配置用了 Coding Plan」；其它端点不出网（reason=not_coding_plan）。端点由本机
  配置决定、不吃请求参数——无 SSRF 面。
- **鉴权**：国内站认原始 key、海外站认 ``Bearer``（glm-for-copilot 实测；国内站
  两种头都收）；业务码 401/1001 换另一种头重试一次。
- **密钥边界**：只进请求头——不落盘、不打日志、不进响应（缓存键只存 SHA-256 指纹）。
- **limits 项**：``type`` ∈ TOKENS_LIMIT / TIME_LIMIT / CREDIT_LIMIT（Lite 套餐是
  积分制）；``unit`` 3=小时 6=周 5=月（z.ai 前端源码语义），``number`` 是倍数
  （5 小时 / 1 周 / 1 月）；``percentage`` = 已用百分比；``usage``/``currentValue``/
  ``remaining`` 在部分窗口缺省（生产 Max 的 5 小时窗只有 percentage + nextResetTime）；
  月窗 TIME_LIMIT 是联网工具调用配额（usageDetails 按 modelCode 分）。
- **响应** ``{ok, reason, plan, host, windows[], fetched_at, age_s, cached}``，永不抛：
  成功缓存 60s、无套餐 10 分钟（success=false 且 msg 提到 coding plan）、其它失败 2 分钟。
"""
from __future__ import annotations

import hashlib
import time
from urllib.parse import urlsplit

from ..util import get_logger

log = get_logger(__name__)

_TTL_OK_S = 60.0
_TTL_NO_PLAN_S = 600.0
_TTL_FAIL_S = 120.0
_TIMEOUT_S = 6.0
_PATH = "/api/monitor/usage/quota/limit"

# 端点 host → 监控接口站（base_url 路径随意：/api/anthropic、/api/coding/paas/v4 都算）
_HOSTS = {
    "open.bigmodel.cn": "https://open.bigmodel.cn",
    "bigmodel.cn": "https://open.bigmodel.cn",
    "api.z.ai": "https://api.z.ai",
}
# unit 枚举 → 窗口类别（z.ai 前端源码：3=hour 5=month 6=week）
_UNIT_KIND = {3: "h", 6: "w", 5: "m"}
_KIND_ORDER = {"h": 0, "w": 1, "m": 2, "other": 9}
_AUTH_BIZ_CODES = (401, 1001)

_cache: dict[tuple, tuple[float, dict]] = {}
_transport = None        # httpx.AsyncBaseTransport；测试注入 MockTransport


def reset_cache() -> None:
    """测试用：清额度缓存。"""
    _cache.clear()


def plan_site(base_url: str) -> tuple[str, str] | None:
    """端点 base_url → (host, 监控站 origin)；不是 Coding Plan 站 → None。"""
    try:
        host = (urlsplit((base_url or "").strip()).hostname or "").lower()
    except ValueError:
        return None
    site = _HOSTS.get(host)
    return (host, site) if site else None


def _num(v, default=None):
    """数值清洗：bool/NaN/字符串数字（部分网关回 '10'）→ float|int；坏值 → default。"""
    if isinstance(v, bool) or v is None:
        return default
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f != f or f in (float("inf"), float("-inf")):
        return default
    return int(f) if f.is_integer() else f


def parse_limits(limits) -> list[dict]:
    """limits[] → 窗口列表（按 5 小时 → 周 → 月 → 其它 排序）。

    每窗：kind ∈ h/w/m/other、used_pct / remaining_pct（0–100）、
    used / total / remaining（接口缺省 → None）、reset_at（epoch ms 或 None）、
    details（月窗联网工具分项 [{model, usage}]）。
    """
    out: list[dict] = []
    for lim in limits if isinstance(limits, list) else []:
        if not isinstance(lim, dict):
            continue
        unit = _num(lim.get("unit"))
        number = _num(lim.get("number"), 1)
        kind = _UNIT_KIND.get(int(unit), "other") if unit is not None else "other"
        pct = _num(lim.get("percentage"), 0)
        used = _num(lim.get("currentValue"))
        total = _num(lim.get("usage"))
        remaining = _num(lim.get("remaining"))
        if pct is None:
            pct = 0
        pct = max(0.0, min(100.0, float(pct)))
        reset = _num(lim.get("nextResetTime"))
        details = []
        for d in lim.get("usageDetails") or [] if isinstance(lim.get("usageDetails"), list) else []:
            if isinstance(d, dict) and d.get("modelCode"):
                details.append({"model": str(d["modelCode"])[:60],
                                "usage": _num(d.get("usage"), 0)})
        out.append({
            "kind": kind, "type": str(lim.get("type") or "")[:30],
            "unit": int(unit) if unit is not None else None, "number": number,
            "used_pct": pct, "remaining_pct": round(100.0 - pct, 1),
            "used": used, "total": total, "remaining": remaining,
            "reset_at": int(reset) if reset else None,
            "details": details,
        })
    out.sort(key=lambda w: (_KIND_ORDER.get(w["kind"], 9), w["number"] or 0))
    return out


async def _get(cl, url: str, headers: dict) -> dict:
    r = await cl.get(url, headers=headers)
    r.raise_for_status()
    d = r.json()
    if not isinstance(d, dict):
        raise ValueError("响应不是 JSON 对象")
    return d


async def fetch(site: str, api_key: str) -> dict:
    """抓一次监控接口 → 成功返回 data（dict）；业务失败抛 _Biz(code, msg)。

    鉴权头两形：国内站原始 key 优先、海外站 Bearer 优先；业务码 401/1001 换另一形重试一次。
    """
    import httpx

    class _Biz(Exception):
        def __init__(self, code, msg: str):
            super().__init__(msg)
            self.code, self.msg = code, msg

    cn = "bigmodel.cn" in site
    forms = [api_key, f"Bearer {api_key}"] if cn else [f"Bearer {api_key}", api_key]
    url = f"{site}{_PATH}"
    kw = {"timeout": _TIMEOUT_S}
    if _transport is not None:
        kw["transport"] = _transport
    else:
        from .. import model_picker
        if (p := model_picker._proxy_from_settings()):
            kw["proxy"] = p
    async with httpx.AsyncClient(**kw) as cl:
        base = {"Accept": "application/json", "User-Agent": "helmopc-coding-plan/1"}
        last: dict = {}
        for i, auth in enumerate(forms):
            d = await _get(cl, url, {**base, "Authorization": auth})
            if d.get("success") is True:
                return d.get("data") if isinstance(d.get("data"), dict) else {}
            last = d
            code = _num(d.get("code"))
            if code not in _AUTH_BIZ_CODES or i + 1 >= len(forms):
                break
        raise _Biz(_num(last.get("code")), str(last.get("msg") or "额度接口返回失败状态")[:120])


def _reason(e: BaseException) -> tuple[str, str]:
    """(reason 码, 人读原因)——不含 URL/响应体/密钥。"""
    import httpx
    if isinstance(e, httpx.HTTPStatusError):
        c = e.response.status_code
        return ("auth", "鉴权失败（HTTP 401）") if c == 401 else \
               ("http", {403: "无权限（HTTP 403）", 404: "端点不提供额度接口（HTTP 404）",
                         429: "限流（HTTP 429）"}.get(c, f"HTTP {c}"))
    if isinstance(e, httpx.TimeoutException):
        return "timeout", "超时"
    if isinstance(e, httpx.ConnectError):
        return "network", "连接失败"
    if isinstance(e, httpx.ProxyError):
        return "network", "代理失败"
    if isinstance(e, ValueError):
        return "parse", "响应不是合法 JSON"
    return "error", type(e).__name__


async def snapshot(engine: str | None = None) -> dict:
    """→ {ok, reason, plan, host, windows, fetched_at, age_s, cached}。永不抛。

    reason：not_coding_plan（端点不在 Coding Plan 站）/ no_endpoint（没配端点或密钥）/
    no_plan（key 没有生效套餐）/ auth / http / network / timeout / parse / error。
    """
    from .. import model_picker
    from ..config import CONFIG
    from ..engines import normalize_engine

    eng = normalize_engine(engine or CONFIG.engines.default) or CONFIG.engines.default
    ep = model_picker.engine_endpoint(eng)
    base = (ep.get("base_url") or "").strip()
    site = plan_site(base)
    if ep.get("provider") == "fake" or not site:
        return {"ok": False, "reason": "not_coding_plan", "plan": "", "host": site[0] if site else
                ((urlsplit(base).hostname or "") if base else ""), "windows": [],
                "fetched_at": None, "age_s": None, "cached": False}
    host, origin = site
    key = (ep.get("api_key") or "").strip()
    if not key:
        return {"ok": False, "reason": "no_endpoint", "plan": "", "host": host, "windows": [],
                "fetched_at": None, "age_s": None, "cached": False}

    fp = hashlib.sha256(key.encode()).hexdigest()[:12]
    ckey = (origin, fp)
    now = time.monotonic()
    hit = _cache.get(ckey)
    if hit and hit[0] > now:
        out = hit[1]
        return {**out, "cached": True,
                "age_s": round(time.time() - out["fetched_at"], 1) if out.get("fetched_at") else None}

    try:
        data = await fetch(origin, key)
        windows = parse_limits(data.get("limits"))
        out = {"ok": True, "reason": "", "plan": str(data.get("level") or "").upper()[:20],
               "host": host, "windows": windows, "fetched_at": time.time(), "cached": False}
        ttl = _TTL_OK_S
        log.info("Coding Plan 额度（%s，%s）：%d 窗", eng, host, len(windows))
    except Exception as e:  # noqa: BLE001 —— 额度是增强面，任何失败都降级不外抛
        code = getattr(e, "code", None)
        msg = getattr(e, "msg", "") if code is not None else ""
        if code is not None:
            reason, text = ("no_plan", "该 key 没有生效的 Coding Plan 套餐") \
                if "coding plan" in msg.lower() else ("auth", f"鉴权失败（业务码 {code}）") \
                if code in _AUTH_BIZ_CODES else ("error", f"额度接口业务码 {code}")
            ttl = _TTL_NO_PLAN_S if reason == "no_plan" else _TTL_FAIL_S
        else:
            reason, text = _reason(e)
            ttl = _TTL_FAIL_S
        out = {"ok": False, "reason": reason, "plan": "", "host": host, "windows": [],
               "fetched_at": time.time(), "cached": False, "detail": text}
        log.warning("Coding Plan 额度（%s，%s）失败：%s", eng, host, text)
    _cache[ckey] = (now + ttl, out)
    return {**out, "age_s": 0.0}
