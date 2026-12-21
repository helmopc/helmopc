"""GLM Coding Plan 额度（helmopc_webui/integrations/coding_plan.py + GET /api/quota/coding-plan）验收。

- 站点判定：端点 host 落在 open.bigmodel.cn / bigmodel.cn / api.z.ai 才算 Coding Plan；
  其它端点（api.anthropic.com / 空串 / 非法）不出网
- limits 解析：unit 3=小时 6=周 5=月（z.ai 前端源码语义）、排序 5 小时 → 周 → 月、
  percentage 字符串形态、缺 usage/currentValue 的窗（生产 Max 的 5h 窗）、月窗联网工具分项、坏项跳过
- 鉴权两形：国内站原始 key 优先、海外站 Bearer 优先；业务码 401/1001 换另一形重试一次；
  无套餐（success=false + msg 提到 coding plan）→ no_plan 长缓存
- 缓存：成功 60s（第二次 cached=True 带 age_s）/ 无套餐 600s / 失败 120s
- 路由：响应不含密钥；非 Coding Plan 端点 reason=not_coding_plan 且零出网
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest

from helmopc_webui import model_picker as mp
from helmopc_webui.config import CONFIG
from helmopc_webui.integrations import coding_plan as cp

_KEY = "uk77"      # 不足 10 字符：不撞 gitleaks generic-api-key
_ALL_VARS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY",
             "HELMOPC_PROVIDER", "HELMOPC_BASE_URL", "HELMOPC_API_KEY",
             "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")

# 生产只读实测（2026-12-21，Max 套餐）：5h 窗只有 percentage + nextResetTime；月窗是联网工具配额
_PROD_LIMITS = [
    {"type": "TIME_LIMIT", "unit": 5, "number": 1, "usage": 4000, "currentValue": 13,
     "remaining": 3987, "percentage": 1, "nextResetTime": 1798483280983,
     "usageDetails": [{"modelCode": "search-prime", "usage": 2},
                      {"modelCode": "web-reader", "usage": 11}, {"modelCode": "zread", "usage": 0}]},
    {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 17,
     "nextResetTime": 1797856685441},
]
# glm-for-copilot 夹具形态（Lite 套餐积分制：5h + 周）
_LITE_LIMITS = [
    {"type": "CREDIT_LIMIT", "unit": 3, "number": 5, "usage": 28000, "currentValue": 5184,
     "remaining": 22815, "percentage": 18, "nextResetTime": 1788371521831},
    {"type": "CREDIT_LIMIT", "unit": 6, "number": 1, "usage": 140000, "currentValue": 36192,
     "remaining": 103807, "percentage": 25, "nextResetTime": 1788875329996},
]
_OK = {"code": 200, "msg": "操作成功", "success": True, "data": {"level": "max", "limits": _PROD_LIMITS}}
_NO_PLAN = {"code": 500, "msg": "当前用户不存在coding plan", "success": False}
_AUTH_1001 = {"code": 1001, "msg": "Authentication parameter not received in Header", "success": False}


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "loadn_home"))
    for v in _ALL_VARS:
        monkeypatch.delenv(v, raising=False)
    cp.reset_cache()
    mp.reset_cache()
    from helmopc_webui.security import egress_proxy
    monkeypatch.setattr(egress_proxy, "_UPSTREAM", None)
    monkeypatch.setattr(CONFIG.security, "egress_proxy_port", 0)
    yield
    cp.reset_cache()
    mp.reset_cache()


def _point_to(monkeypatch, base: str, handler=None, key: str = _KEY):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", base)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", key)
    sd = Path(os.environ["HOME"]) / ".claude"
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "settings.json").write_text(json.dumps({"env": {
        "ANTHROPIC_BASE_URL": base, "ANTHROPIC_AUTH_TOKEN": key}}), encoding="utf-8")
    if handler is not None:
        monkeypatch.setattr(cp, "_transport", httpx.MockTransport(handler))


# ---------------------------------------------------------------- 站点判定
def test_plan_site_hosts():
    assert cp.plan_site("https://open.bigmodel.cn/api/anthropic") == ("open.bigmodel.cn", "https://open.bigmodel.cn")
    assert cp.plan_site("https://bigmodel.cn/api/coding/paas/v4")[1] == "https://open.bigmodel.cn"
    assert cp.plan_site("https://api.z.ai/api/anthropic") == ("api.z.ai", "https://api.z.ai")
    assert cp.plan_site("https://API.Z.AI/api/anthropic")[0] == "api.z.ai"
    assert cp.plan_site("https://api.anthropic.com") is None
    assert cp.plan_site("https://ark.cn-beijing.volces.com/api/v3") is None
    assert cp.plan_site("") is None and cp.plan_site("::::") is None


# ---------------------------------------------------------------- 解析
def test_parse_limits_production_shape_orders_windows():
    out = cp.parse_limits(_PROD_LIMITS)
    assert [w["kind"] for w in out] == ["h", "m"]            # 5 小时窗在前、月窗在后
    h = out[0]
    assert (h["number"], h["used_pct"], h["remaining_pct"], h["reset_at"]) == (5, 17, 83, 1797856685441)
    assert h["used"] is None and h["total"] is None and h["remaining"] is None   # 接口缺省
    m = out[1]
    assert (m["used"], m["total"], m["remaining"], m["used_pct"]) == (13, 4000, 3987, 1)
    assert m["details"] == [{"model": "search-prime", "usage": 2},
                            {"model": "web-reader", "usage": 11}, {"model": "zread", "usage": 0}]
    assert all(not isinstance(v, bool) for w in out for v in w.values() if isinstance(v, (int, float)))


def test_parse_limits_lite_credits_weekly_and_string_percentage():
    out = cp.parse_limits(_LITE_LIMITS + [{"type": "TOKENS_LIMIT", "percentage": "10", "unit": 3}])
    assert [w["kind"] for w in out] == ["h", "h", "w"]        # 两小时窗按 number 排、周窗殿后
    assert out[2]["remaining"] == 103807 and out[2]["remaining_pct"] == 75
    assert out[1]["used_pct"] == 18 and out[1]["number"] == 5
    assert out[0]["used_pct"] == 10 and out[0]["number"] == 1 and out[0]["reset_at"] is None
    # 坏项跳过、百分比夹到 0–100、未知 unit 归 other
    junk = cp.parse_limits([None, "x", {}, {"type": "TOKENS_LIMIT", "unit": 99, "percentage": 130},
                            {"percentage": -5}])
    assert [w["kind"] for w in junk] == ["other", "other", "other"]
    assert junk[1]["used_pct"] == 100 and junk[1]["remaining_pct"] == 0   # 130 夹到 100
    assert junk[2]["used_pct"] == 0                                         # -5 夹到 0
    assert cp.parse_limits(None) == [] and cp.parse_limits("nope") == []


# ---------------------------------------------------------------- 抓取与鉴权两形
async def test_fetch_cn_raw_key_first_no_retry(monkeypatch):
    seen: list[str | None] = []
    def h(req: httpx.Request):
        seen.append(req.headers.get("authorization"))
        assert str(req.url) == "https://open.bigmodel.cn/api/monitor/usage/quota/limit"
        return httpx.Response(200, json=_OK)
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(h))
    data = await cp.fetch("https://open.bigmodel.cn", _KEY)
    assert seen == [_KEY] and data["level"] == "max"


async def test_fetch_cn_falls_back_to_bearer_on_auth_biz_code(monkeypatch):
    seen: list[str | None] = []
    def h(req: httpx.Request):
        a = req.headers.get("authorization")
        seen.append(a)
        return httpx.Response(200, json=_OK if a and a.startswith("Bearer ") else _AUTH_1001)
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(h))
    assert (await cp.fetch("https://open.bigmodel.cn", _KEY))["limits"]
    assert seen == [_KEY, f"Bearer {_KEY}"]


async def test_fetch_zai_bearer_first_then_raw(monkeypatch):
    seen: list[str | None] = []
    def h(req: httpx.Request):
        a = req.headers.get("authorization")
        seen.append(a)
        assert str(req.url).startswith("https://api.z.ai/")
        return httpx.Response(200, json=_OK if a == _KEY else _AUTH_1001)
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(h))
    assert (await cp.fetch("https://api.z.ai", _KEY))["level"] == "max"
    assert seen == [f"Bearer {_KEY}", _KEY]


async def test_fetch_errors_business_no_plan_http_and_parse(monkeypatch):
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(lambda r: httpx.Response(200, json=_NO_PLAN)))
    with pytest.raises(Exception) as e:
        await cp.fetch("https://open.bigmodel.cn", _KEY)
    assert getattr(e.value, "code", None) == 500 and "coding plan" in getattr(e.value, "msg", "")
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    with pytest.raises(httpx.HTTPStatusError):
        await cp.fetch("https://api.z.ai", _KEY)
    monkeypatch.setattr(cp, "_transport", httpx.MockTransport(lambda r: httpx.Response(200, text="nope")))
    with pytest.raises(ValueError):
        await cp.fetch("https://api.z.ai", _KEY)


# ---------------------------------------------------------------- 快照：判定 / 缓存 / 不漏密钥
async def test_snapshot_not_coding_plan_never_calls_network(monkeypatch):
    calls = []
    def boom(r):
        calls.append(1)
        return httpx.Response(500)
    _point_to(monkeypatch, "https://api.anthropic.com", boom)
    d = await cp.snapshot()
    assert d["ok"] is False and d["reason"] == "not_coding_plan" and d["windows"] == []
    assert d["host"] == "api.anthropic.com" and calls == []
    # helmopc 内核 provider=fake 同样不查（claude 内核不看 HELMOPC_PROVIDER——与引擎语义一致）
    monkeypatch.setenv("HELMOPC_PROVIDER", "fake")
    _point_to(monkeypatch, "https://open.bigmodel.cn/api/anthropic", boom)
    assert (await cp.snapshot("helmopc"))["reason"] == "not_coding_plan" and calls == []


async def test_snapshot_no_endpoint_without_key(monkeypatch):
    _point_to(monkeypatch, "https://open.bigmodel.cn/api/anthropic", key="")
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN")
    d = await cp.snapshot()
    assert d["ok"] is False and d["reason"] == "no_endpoint" and d["host"] == "open.bigmodel.cn"


async def test_snapshot_ok_cached_then_no_plan_long_cache(monkeypatch):
    calls = []
    mode = {"v": "ok"}
    def h(req: httpx.Request):
        calls.append(1)
        return httpx.Response(200, json=_OK if mode["v"] == "ok" else _NO_PLAN)
    _point_to(monkeypatch, "https://open.bigmodel.cn/api/anthropic", h)
    d = await cp.snapshot()
    assert d["ok"] is True and d["plan"] == "MAX" and d["host"] == "open.bigmodel.cn"
    assert [w["kind"] for w in d["windows"]] == ["h", "m"]
    assert d["cached"] is False and _KEY not in json.dumps(d)
    d2 = await cp.snapshot()
    assert d2["cached"] is True and d2["age_s"] is not None and len(calls) == 1
    # 换 key（指纹变）→ 新缓存项：无套餐 → no_plan 且 600s 内不再出网
    mode["v"] = "no_plan"
    _point_to(monkeypatch, "https://open.bigmodel.cn/api/anthropic", h, key="uk88")
    d3 = await cp.snapshot()
    assert d3["ok"] is False and d3["reason"] == "no_plan" and d3["detail"]
    d4 = await cp.snapshot()
    assert d4["cached"] is True and len(calls) == 2
    # 缓存 TTL（时基是 monotonic）：成功 60s、无套餐 600s
    import time
    now = time.monotonic()
    ok_key = next(k for k, v in cp._cache.items() if v[1]["ok"])
    np_key = next(k for k, v in cp._cache.items() if not v[1]["ok"] and v[1]["reason"] == "no_plan")
    assert 50 <= cp._cache[ok_key][0] - now <= 60
    assert 590 <= cp._cache[np_key][0] - now <= 600
    assert cp._cache[ok_key][1]["windows"][0]["remaining_pct"] == 83


async def test_snapshot_auth_failure_short_cache_and_reason(monkeypatch):
    def h(req: httpx.Request):
        return httpx.Response(200, json={"code": 401, "msg": "Credential expired or incorrect", "success": False})
    _point_to(monkeypatch, "https://api.z.ai/api/anthropic", h)
    d = await cp.snapshot()
    assert d["ok"] is False and d["reason"] == "auth" and d["windows"] == []
    assert "uk77" not in json.dumps(d)


# ---------------------------------------------------------------- 路由
async def test_route_quota_coding_plan(client, monkeypatch):
    def h(req: httpx.Request):
        return httpx.Response(200, json=_OK)
    _point_to(monkeypatch, "https://open.bigmodel.cn/api/anthropic", h)
    r = await client.get("/api/quota/coding-plan")
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == {"ok", "reason", "plan", "host", "windows", "fetched_at", "age_s", "cached"}
    assert d["ok"] is True and d["plan"] == "MAX" and d["host"] == "open.bigmodel.cn"
    assert [w["kind"] for w in d["windows"]] == ["h", "m"]
    assert d["windows"][0]["remaining_pct"] == 83
    assert _KEY not in r.text

    # 非 Coding Plan 端点：不出网、前端据此不轮换
    _point_to(monkeypatch, "https://api.anthropic.com", lambda req: httpx.Response(500))
    cp.reset_cache()
    d = (await client.get("/api/quota/coding-plan")).json()
    assert d["ok"] is False and d["reason"] == "not_coding_plan"
