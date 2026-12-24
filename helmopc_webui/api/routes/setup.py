"""初始化引导（Web 首跑向导，2026-12-23 用户：「新环境 LLM endpoint 填写非常不友好，在后台页
配置了半天也没成功」）：内置常用端点预设 + 一键测试 + 保存即生效。

  GET  /api/setup/status         当前端点状态（内置引擎 helmopc + Claude Code 引擎），**不含密钥**
  GET  /api/setup/presets        预设表（helmopc/endpoint_presets.py 单一真源，CLI `loadn setup` 同表）
  POST /api/setup/test           {provider, base_url, api_key, model?, chat?} → 列模型（零 token）/
                                 可选发一句最小对话（耗 token）；返回延迟/模型列表/人话错误
  POST /api/setup/apply          {provider, base_url, api_key, model, name?, preset_id?}（admin）→
                                 写模型库默认行 + apply 写 $HELMOPC_HOME/config.json（即刻生效，
                                 新会话自动走内置引擎——sessions.create 的模型库联动）
  POST /api/setup/apply-claude   {base_url, api_key, model?}（admin）→ 写 ~/.claude/settings.json
                                 env（ANTHROPIC_BASE_URL/AUTH_TOKEN/MODEL），备份原文件，0600 原子写

安全：api_key 只进请求头与落盘（config.json / settings.json / models 表），日志与响应全文不含
明文；test/apply 对 cookie 用户要求 admin（与模型库同一把尺）；base_url 必须是 http(s) 绝对地址。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ... import db as db_mod
from ...security import userauth as _ua
from ...util import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/api")

_PROVIDERS = ("openai_compat", "anthropic")
_URL_RE = re.compile(r"^https?://[^\s/:]+(:\d+)?(/[^\s]*)?$")
_TEST_TIMEOUT_S = 20.0
_CHAT_TIMEOUT_S = 40.0


def _require_admin() -> None:
    u = _ua.current_user()
    if u is not None and u["role"] != "admin":
        raise HTTPException(403, "初始化引导的写入仅管理员可操作（读状态不限）")


def _mask(key: str) -> str:
    k = (key or "").strip()
    return (f"***{k[-4:]}" if len(k) > 4 else "***") if k else ""


def _norm_base(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _validate_ep(provider: str, base_url: str, need_model: bool) -> tuple[str, str]:
    provider = (provider or "").strip().lower().replace("openai-compatible", "openai_compat")
    if provider == "openai":
        provider = "openai_compat"
    if provider not in _PROVIDERS:
        raise HTTPException(400, "provider 只能是 anthropic（Claude/Z.AI 形态）或 openai_compat（OpenAI 兼容）")
    base_url = _norm_base(base_url)
    if not _URL_RE.match(base_url or ""):
        raise HTTPException(400, "base_url 必须是 http(s) 绝对地址，如 https://api.deepseek.com 或 https://open.bigmodel.cn/api/paas/v4")
    if need_model and not base_url:
        raise HTTPException(400, "base_url 不能为空")
    return provider, base_url


def _claude_env() -> dict:
    """~/.claude/settings.json 的 env 块（Claude Code 引擎的端点/密钥来源；读不到=空）。"""
    try:
        envs = json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8")).get("env")
        return envs if isinstance(envs, dict) else {}
    except (OSError, ValueError):
        return {}


def _status() -> dict:
    from helmopc import endpoint_presets

    from ... import engines as engines_mod
    from ...model_picker import endpoint_missing, engine_endpoint

    ep = engine_endpoint("helmopc")
    missing = endpoint_missing("helmopc")
    with db_mod.conn() as c:
        dm = c.execute("SELECT id, name, provider, base_url, model, enabled FROM models"
                       " WHERE is_default=1").fetchone()
        n_models = c.execute("SELECT COUNT(*) FROM models").fetchone()[0]
    cenv = _claude_env()
    cb = (cenv.get("ANTHROPIC_BASE_URL") or "").strip()
    ck = (cenv.get("ANTHROPIC_AUTH_TOKEN") or cenv.get("ANTHROPIC_API_KEY") or "").strip()
    u = _ua.current_user()
    return {
        "helmopc": {
            "configured": missing is None,
            "missing_hint": missing,
            "provider": ep.get("provider") or "",
            "base_url": ep.get("base_url") or "",
            "model": ep.get("model") or "",
            "key_masked": _mask(str(ep.get("api_key") or "")),
        },
        "claude": {
            "configured": bool(cb and ck),
            "base_url": cb,
            "model": (cenv.get("ANTHROPIC_MODEL") or cenv.get("ANTHROPIC_DEFAULT_SONNET_MODEL") or "").strip(),
            "key_masked": _mask(ck),
            "engine_ok": bool(engines_mod.ENGINES.get("claude") and engines_mod.ENGINES["claude"].health().get("ok")),
        },
        "default_engine": engines_mod.default_engine(),
        "default_model": db_mod.to_dict(dm) if dm else None,
        "models_count": int(n_models),
        "is_admin": u is None or u["role"] == "admin",
        "presets_version": len(endpoint_presets.PRESETS),
    }


@router.get("/setup/status")
def setup_status():
    return _status()


@router.get("/setup/presets")
def setup_presets():
    from helmopc import endpoint_presets
    return {"presets": [endpoint_presets.to_api(p) for p in endpoint_presets.PRESETS],
            "claude_code": dict(endpoint_presets.CLAUDE_CODE_PRESET)}


def _friendly_error(e: BaseException, base_url: str) -> str:
    import httpx
    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        if code in (401, 403):
            return f"密钥无效或无权限（HTTP {code}）——检查 API Key 是否复制完整、是否过期/欠费"
        if code == 404:
            return (f"端点路径不对（HTTP 404）——{base_url} 下没有 /models；"
                    "OpenAI 兼容端点通常要带 /v1（智谱是 /api/paas/v4），Anthropic 形态填到域名即可")
        if code == 429:
            return "端点限流/额度不足（HTTP 429）——检查账户余额或稍后再试"
        if code >= 500:
            return f"端点服务端错误（HTTP {code}）——稍后再试或换个端点"
        return f"端点返回 HTTP {code}"
    if isinstance(e, httpx.ConnectError):
        return f"连不上 {base_url}（网络/代理/防火墙，或地址写错）"
    if isinstance(e, (httpx.TimeoutException, asyncio.TimeoutError)):
        return f"端点 {base_url} 超时（{_TEST_TIMEOUT_S:.0f}s 无响应）"
    if isinstance(e, httpx.HTTPError):
        return f"请求失败：{type(e).__name__}"
    return f"{type(e).__name__}: {str(e)[:160]}"


@router.post("/setup/test")
async def setup_test(body: dict):
    """显式凭证的连通性测试：列模型（零 token）为主；chat=true 再发一句最小对话。"""
    _require_admin()
    body = body if isinstance(body, dict) else {}
    provider, base_url = _validate_ep(body.get("provider") or "", body.get("base_url") or "", need_model=True)
    api_key = str(body.get("api_key") or "").strip()
    model = str(body.get("model") or "").strip()
    # Ollama 等本地端点免密钥；云端缺密钥直接人话拒（别让用户等 401）
    if not api_key and "127.0.0.1" not in base_url and "localhost" not in base_url:
        raise HTTPException(400, "API Key 不能为空（本地 Ollama/vLLM 可留空——地址须是 127.0.0.1/localhost）")
    from ... import model_picker
    ep = {"base_url": base_url, "api_key": api_key}
    t0 = time.perf_counter()
    out: dict = {"ok": False, "provider": provider, "base_url": base_url, "models": []}
    try:
        rows = await asyncio.wait_for(model_picker._fetch(provider, ep), _TEST_TIMEOUT_S)
        out["ok"] = True
        out["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        out["models"] = [{"id": r.get("id") or r.get("name") or "", "name": r.get("name") or r.get("id") or ""}
                         for r in rows][:300]
    except Exception as e:                                   # noqa: BLE001 — 人话归类
        out["error"] = _friendly_error(e, base_url)
        return out
    # 可选：真发一句（验证鉴权+模型名+计费链路；耗极少 token）
    if body.get("chat"):
        out["chat"] = await _chat_once(provider, base_url, api_key, model)
    return out


async def _chat_once(provider: str, base_url: str, api_key: str, model: str) -> dict:
    """真发一句最小对话（验证鉴权+模型名+计费链路；max_tokens 极小）。**直接 httpx 探测，不 import
    helmopc.providers**——进程边界铁律（PROTOCOL.md §0 / test_architecture：webui 不进引擎内核）；
    与 model_picker._fetch 同款 transport/代理取法。只取首段文本，不实现协议。"""
    import httpx

    from ... import model_picker
    if not model:
        return {"ok": False, "error": "未选模型——先从模型列表选一个再发测试句"}
    base = base_url.rstrip("/")
    kw: dict = {"timeout": _CHAT_TIMEOUT_S}
    if model_picker._transport is not None:
        kw["transport"] = model_picker._transport
    elif (p := model_picker._proxy_from_settings()):
        kw["proxy"] = p
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(**kw) as cl:
            if provider == "anthropic":
                root = base[:-3] if base.endswith("/v1") else base
                r = await cl.post(f"{root}/v1/messages", timeout=_CHAT_TIMEOUT_S, headers={
                    "x-api-key": api_key, "Authorization": f"Bearer {api_key}",
                    "anthropic-version": getattr(model_picker, "_ANTHROPIC_VERSION", "2023-06-01"),
                    "content-type": "application/json"},
                    json={"model": model, "max_tokens": 8,
                          "messages": [{"role": "user", "content": "只回复两个字母：ok"}]})
                r.raise_for_status()
                d = r.json()
                text = "".join(b.get("text") or "" for b in d.get("content") or [] if b.get("type") == "text")
            else:
                urls = [f"{base}/chat/completions"] if base.endswith("/v1") or "/paas/" in base \
                    else [f"{base}/chat/completions", f"{base}/v1/chat/completions"]
                text = ""
                for i, u in enumerate(urls):
                    r = await cl.post(u, timeout=_CHAT_TIMEOUT_S,
                                      headers={"Authorization": f"Bearer {api_key}",
                                               "content-type": "application/json"},
                                      json={"model": model, "max_tokens": 8,
                                            "messages": [{"role": "user", "content": "只回复两个字母：ok"}]})
                    if r.status_code == 404 and i + 1 < len(urls):
                        continue
                    r.raise_for_status()
                    text = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    break
        return {"ok": True, "reply": str(text).strip()[:80], "model": model,
                "latency_ms": round((time.perf_counter() - t0) * 1000)}
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "error": _friendly_error(e, base_url),
                "latency_ms": round((time.perf_counter() - t0) * 1000)}


@router.post("/setup/apply")
def setup_apply(body: dict):
    """保存为内置引擎默认端点：模型库 upsert（同名更新）+ is_default/enabled=1 + apply 写 config.json。"""
    _require_admin()
    body = body if isinstance(body, dict) else {}
    from helmopc import endpoint_presets

    from . import models as models_routes
    preset = endpoint_presets.by_id(str(body.get("preset_id") or "")) if body.get("preset_id") else None
    provider, base_url = _validate_ep(body.get("provider") or (preset or {}).get("provider") or "",
                                      body.get("base_url") or (preset or {}).get("base_url") or "",
                                      need_model=True)
    api_key = str(body.get("api_key") or "").strip()
    model = str(body.get("model") or (preset or {}).get("model") or "").strip()[:120]
    if not api_key and "127.0.0.1" not in base_url and "localhost" not in base_url:
        raise HTTPException(400, "API Key 不能为空（本地 Ollama/vLLM 可留空）")
    if not model:
        raise HTTPException(400, "model 不能为空——填模型名或先「测试连接」从列表选")
    name = (str(body.get("name") or "").strip() or (preset or {}).get("name") or model)[:60]
    with db_mod.conn() as c:
        row = c.execute("SELECT id FROM models WHERE name=?", (name,)).fetchone()
        if row:
            mid = row["id"]
            models_routes._write(c, mid, {
                "engine": "helmopc", "provider": provider, "base_url": base_url,
                "api_key": api_key, "model": model, "is_default": 1, "enabled": 1,
                "notes": (preset or {}).get("desc", "")[:500]})
        else:
            cur = c.execute(
                "INSERT INTO models(name, engine, provider, base_url, api_key, model,"
                " is_default, enabled, notes, created_at, updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,datetime('now'),datetime('now'))",
                (name, "helmopc", provider, base_url[:500], api_key[:500], model[:120],
                 1, 1, (preset or {}).get("desc", "")[:500]))
            mid = cur.lastrowid
        models_routes._clear_other_defaults(c, mid)
        full = models_routes._get_or_404(c, mid)
    models_routes._write_config_json(full)
    log.info("初始化引导 apply：模型库 #%s %s (provider=%s model=%s)", mid, name, provider, model)
    return {"ok": True, "model": models_routes._to_api(full), "status": _status()}


@router.post("/setup/apply-claude")
def setup_apply_claude(body: dict):
    """Claude Code 引擎端点（可选第二步）：写 ~/.claude/settings.json env（备份原件，0600 原子写）。"""
    _require_admin()
    body = body if isinstance(body, dict) else {}
    base_url = _norm_base(str(body.get("base_url") or ""))
    if not _URL_RE.match(base_url):
        raise HTTPException(400, "base_url 必须是 http(s) 绝对地址（如 https://api.z.ai/api/anthropic）")
    api_key = str(body.get("api_key") or "").strip()
    if not api_key:
        raise HTTPException(400, "API Key 不能为空")
    model = str(body.get("model") or "").strip()
    p = Path.home() / ".claude" / "settings.json"
    data: dict = {}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            data = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            data = {}
        bak = p.with_name(f"settings.json.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        bak.write_bytes(p.read_bytes())
    else:
        bak = None
        p.parent.mkdir(parents=True, exist_ok=True)
    env = dict(data.get("env") or {})
    env["ANTHROPIC_BASE_URL"] = base_url
    env["ANTHROPIC_AUTH_TOKEN"] = api_key
    if model:
        env["ANTHROPIC_MODEL"] = model
    data["env"] = env
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.chmod(0o600)
    os.replace(tmp, p)
    log.info("初始化引导 apply-claude：settings.json env ← base_url=%s model=%s（密钥不记日志）", base_url, model)
    return {"ok": True, "path": str(p), "backup": str(bak) if bak else None,
            "env_keys": ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"] + (["ANTHROPIC_MODEL"] if model else []),
            "status": _status()}
