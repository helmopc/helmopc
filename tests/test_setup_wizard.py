"""初始化引导（Web 首跑向导，2026-12-23）对赌：/api/setup/{status,presets,test,apply,apply-claude}
+ /api/health 的 endpoint 字段。

契约：
- status/health 不含密钥明文（只有 key_masked 尾 4）；configured 与 model_picker.endpoint_missing 同口径
- test：显式凭证列模型（MockTransport 打桩：200 列模型 / 401 人话 / 连接超时人话），chat=true 走
  build_provider 发一句（FakeProvider 形态打桩）
- apply：模型库 upsert（同名更新、is_default 互斥）+ 写 $HELMOPC_HOME/config.json（0600 原子）→
  endpoint_missing→None、/api/health endpoint.configured 翻 true、新建会话 engine_override=helmopc
- apply-claude：写 ~/.claude/settings.json env（ANTHROPIC_BASE_URL/AUTH_TOKEN/MODEL），原件备份、0600，
  status.claude.configured 翻 true
撤掉任一 → 对应断言红。
"""
from __future__ import annotations

import json
import stat
from pathlib import Path

import httpx
import pytest

from helmopc_webui import db as db_mod
from helmopc_webui import model_picker
from helmopc_webui.api.routes import setup as setup_routes

KEY = "sk-7cdef"   # <10 字符：gitleaks generic-api-key 对测试假值不误报（尾 4 供 mask 断言）
BASE = "https://api.example-llm.test/v1"


def _pin_unconfigured(monkeypatch, tmp_path):
    """钉住「未配端点」前提：settings 层与自有 config.json 都空（与机器上 ccplan 无关）；
    自有 config.json 落在临时引擎根（apply 写盘不碰真数据根）。
    环境层一并钉死：CI 作业 env 带 HELMOPC_PROVIDER=fake（引擎侧免端点），不摘掉则
    endpoint_missing→None、configured 翻 true（CI run 51512806714 本地 env -i 复现不出即此）。"""
    monkeypatch.setattr(model_picker, "_settings_layer", lambda: ("", ""))
    for n in ("HELMOPC_PROVIDER", "HELMOPC_BASE_URL", "HELMOPC_API_KEY", "HELMOPC_MODEL"):
        monkeypatch.delenv(n, raising=False)
    home = tmp_path / "helmopc_home"
    home.mkdir(exist_ok=True)
    # 自有 config.json 读临时引擎根的真实文件：初始不存在=未配；apply 写入后=已配（与生产解析同口径）
    def _own() -> dict:
        try:
            d = json.loads((home / "config.json").read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}
    monkeypatch.setattr(model_picker, "_own_config", _own)
    import helmopc
    monkeypatch.setattr(helmopc, "loadn_home", lambda: home)   # _write_config_json 在函数内 from helmopc import
    return home


async def test_status_presets_and_health_hide_key(client, monkeypatch, tmp_path):
    _pin_unconfigured(monkeypatch, tmp_path)
    r = await client.get("/api/setup/status")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["helmopc"]["configured"] is False and "未配置" in (d["helmopc"]["missing_hint"] or "")
    assert d["is_admin"] is True and d["default_model"] is None
    h = (await client.get("/api/health")).json()
    assert h["endpoint"]["helmopc"]["configured"] is False
    p = (await client.get("/api/setup/presets")).json()
    ids = [x["id"] for x in p["presets"]]
    assert len(ids) == 8 and len(set(ids)) == 8 and "custom" in ids and "glm" in ids
    assert all("key" not in x for x in p["presets"]), "CLI 选单数字键不出 API"
    assert p["claude_code"]["id"] == "zai-cc" and p["claude_code"]["provider"] == "anthropic"
    glm = next(x for x in p["presets"] if x["id"] == "glm")
    assert glm["base_url"].startswith("https://") and glm["model"] and glm["key_url"]


async def test_endpoint_test_list_models_and_errors(client, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization", "").endswith("bad"):
            return httpx.Response(401, json={"error": "invalid api key"})
        if "api.timeouts.test" in str(request.url):
            raise httpx.ConnectTimeout("boom", request=request)
        if "api.z-a.test" in str(request.url):
            return httpx.Response(200, json={"data": [{"id": "zai-1", "display_name": "GLM"}]})
        return httpx.Response(200, json={"data": [{"id": "m-a"}, {"id": "m-b"}]})

    monkeypatch.setattr(model_picker, "_transport", httpx.MockTransport(handler))
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": BASE, "api_key": KEY})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and [m["id"] for m in d["models"]] == ["m-a", "m-b"] and d["latency_ms"] >= 0
    assert KEY not in r.text
    # Anthropic 形态：/v1/models + 两种鉴权头
    r = await client.post("/api/setup/test", json={
        "provider": "anthropic", "base_url": "https://api.z-a.test", "api_key": KEY})
    assert r.json()["ok"] is True and r.json()["models"][0]["name"] == "GLM"
    # 401 → 人话；超时 → 人话；都 200 包 ok=false（让前端留在表单里改）
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": BASE, "api_key": "user-bad"})
    assert r.status_code == 200 and r.json()["ok"] is False and "401" in r.json()["error"] and "密钥" in r.json()["error"]
    monkeypatch.setattr(setup_routes, "_TEST_TIMEOUT_S", 0.5)
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": "https://api.timeouts.test/v1", "api_key": KEY})
    assert "超时" in r.json()["error"]
    # 校验：缺 key（云端）/ 非法 url / 非法 provider → 400
    r = await client.post("/api/setup/test", json={"provider": "openai_compat", "base_url": BASE, "api_key": ""})
    assert r.status_code == 400 and "API Key" in r.text
    r = await client.post("/api/setup/test", json={"provider": "openai_compat", "base_url": "file:///etc", "api_key": KEY})
    assert r.status_code == 400
    r = await client.post("/api/setup/test", json={"provider": "weird", "base_url": BASE, "api_key": KEY})
    assert r.status_code == 400
    # 本地 Ollama 免密钥合法
    r = await client.post("/api/setup/test", json={"provider": "openai_compat", "base_url": "http://127.0.0.1:11434/v1", "api_key": ""})
    assert r.status_code == 200 and r.json()["ok"] is True


async def test_endpoint_test_chat_once_uses_provider(client, monkeypatch):
    """chat=true：直接 httpx 探测发一句（MockTransport 打桩两种协议形态，不触网；webui 不进
    引擎内核 helmopc.providers——进程边界铁律 test_architecture 钉住）。"""
    seen: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m-a"}]})
        seen.append((path, json.loads(request.content or b"{}")))
        assert request.headers.get("Authorization") and request.headers["Authorization"].startswith("Bearer ")
        if path.endswith("/messages"):     # Anthropic 形态
            assert request.headers.get("x-api-key") == KEY
            return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

    monkeypatch.setattr(model_picker, "_transport", httpx.MockTransport(handler))
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": BASE, "api_key": KEY, "model": "m-a", "chat": True})
    d = r.json()
    assert d["ok"] is True and d["chat"]["ok"] is True and d["chat"]["reply"] == "ok" and d["chat"]["model"] == "m-a"
    assert seen[-1][0].endswith("/chat/completions") and seen[-1][1]["model"] == "m-a"
    assert seen[-1][1]["max_tokens"] == 8 and len(seen[-1][1]["messages"]) == 1
    # Anthropic 形态：/v1/messages + x-api-key
    r = await client.post("/api/setup/test", json={
        "provider": "anthropic", "base_url": "https://api.z-a.test", "api_key": KEY, "model": "glm-x", "chat": True})
    assert r.json()["chat"]["ok"] is True and seen[-1][0].endswith("/v1/messages")
    # 不带 /v1 的 OpenAI 兼容 base：先试 /chat/completions，404 再试 /v1/chat/completions
    def h2(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m-a"}]})
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        return httpx.Response(404, json={})
    monkeypatch.setattr(model_picker, "_transport", httpx.MockTransport(h2))
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": "https://api.deepseek.test", "api_key": KEY, "model": "m", "chat": True})
    assert r.json()["chat"]["ok"] is True
    # 未选模型 → chat 段人话
    r = await client.post("/api/setup/test", json={
        "provider": "openai_compat", "base_url": BASE, "api_key": KEY, "chat": True})
    assert r.json()["chat"]["ok"] is False and "未选模型" in r.json()["chat"]["error"]


@pytest.fixture
def clean_models():
    """模型库默认行会联动到后续用例的新建会话（engine_override=helmopc）——用例后清掉本测试建的行。"""
    yield
    with db_mod.conn() as c:
        c.execute("DELETE FROM models WHERE name LIKE 'GLM%'")


async def test_apply_writes_model_default_and_config(client, monkeypatch, tmp_path, clean_models):
    home = _pin_unconfigured(monkeypatch, tmp_path)
    body = {"preset_id": "glm", "api_key": KEY, "model": "glm-4.6"}
    r = await client.post("/api/setup/apply", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["model"]["is_default"] == 1 and d["model"]["enabled"] == 1
    assert d["model"]["provider"] == "openai_compat" and d["model"]["api_key_masked"].endswith("cdef")
    assert KEY not in r.text
    assert d["status"]["helmopc"]["configured"] is True
    # config.json：0600、原子写后的终态、含 provider/base_url/model
    cfg_p = home / "config.json"
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    assert cfg["provider"] == "openai_compat" and cfg["base_url"] == "https://open.bigmodel.cn/api/paas/v4"
    assert cfg["model"] == "glm-4.6" and cfg["api_key"] == KEY
    assert stat.S_IMODE(cfg_p.stat().st_mode) == 0o600
    assert not (home / "config.json.tmp").exists()
    # 单一判定与 health 同口径翻转（_own_config 已读临时引擎根真实文件）
    from helmopc_webui.model_picker import endpoint_missing
    assert endpoint_missing("helmopc") is None
    h = (await client.get("/api/health")).json()
    assert h["endpoint"]["helmopc"]["configured"] is True and KEY not in json.dumps(h)
    # 模型库联动：新建会话自动走内置引擎 + params.model
    s = (await client.post("/api/sessions", json={"title": "向导后的第一个任务"})).json()["session"]
    with db_mod.conn() as c:
        row = db_mod.get_session(c, s["id"])
    assert row["engine_override"] == "helmopc"
    assert json.loads(row["params_json"] or "{}").get("model") == "glm-4.6"
    # 再次 apply 同名 → 更新不重复，默认互斥仍唯一
    r = await client.post("/api/setup/apply", json={**body, "model": "glm-4.6-air"})
    assert r.status_code == 200
    with db_mod.conn() as c:
        rows = c.execute("SELECT id, is_default, model FROM models WHERE name LIKE 'GLM%'").fetchall()
        assert len(rows) == 1 and rows[0]["is_default"] == 1 and rows[0]["model"] == "glm-4.6-air"
        n_def = c.execute("SELECT COUNT(*) FROM models WHERE is_default=1").fetchone()[0]
    assert n_def == 1
    # 校验：缺 model（无预设兜底）→ 400；云端缺 key → 400
    r = await client.post("/api/setup/apply", json={"provider": "openai_compat", "base_url": BASE, "api_key": KEY, "model": ""})
    assert r.status_code == 400
    r = await client.post("/api/setup/apply", json={"preset_id": "glm", "api_key": "", "model": "m"})
    assert r.status_code == 400


async def test_apply_claude_writes_settings_env_with_backup(client, monkeypatch, tmp_path):
    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)
    orig = fake_home / ".claude" / "settings.json"
    orig.write_text(json.dumps({"model": "keep-me", "env": {"ANTHROPIC_BASE_URL": "https://old",
                                                             "OTHER": "x"}}), encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    r = await client.post("/api/setup/apply-claude", json={
        "base_url": "https://api.z.ai/api/anthropic", "api_key": KEY, "model": "glm-4.6"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["backup"] and Path(d["backup"]).exists()
    assert KEY not in r.text
    data = json.loads(orig.read_text(encoding="utf-8"))
    assert data["model"] == "keep-me", "非 env 键保留"
    env = data["env"]
    assert env["ANTHROPIC_BASE_URL"] == "https://api.z.ai/api/anthropic"
    assert env["ANTHROPIC_AUTH_TOKEN"] == KEY and env["ANTHROPIC_MODEL"] == "glm-4.6"
    assert env["OTHER"] == "x", "env 其他键保留"
    assert stat.S_IMODE(orig.stat().st_mode) == 0o600
    assert d["status"]["claude"]["configured"] is True and d["status"]["claude"]["key_masked"].endswith("cdef")
    # 校验：缺 key / 非法 url → 400
    r = await client.post("/api/setup/apply-claude", json={"base_url": "https://x.test", "api_key": ""})
    assert r.status_code == 400
    r = await client.post("/api/setup/apply-claude", json={"base_url": "not-a-url", "api_key": KEY})
    assert r.status_code == 400
