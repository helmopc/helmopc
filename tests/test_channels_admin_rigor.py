"""channels_admin（P9 渠道管理面）补强：此前 5 个端点只有 PUT /channels 的启停被测过
（2026-12-15 变异探针：19 个变异体只杀 3 个，存活 16）。逐端点对赌：
- GET  /channels：config（token 只报有无）/ status / bindings（含 LEFT JOIN 的 owner_name）
- PUT  /channels/bindings/{chat_id}：认领给用户；用户不存在→404；绑定不存在→404；空 owner=清空；审计载荷
- PUT  /channels：白名单须为数组（否则 400）、strip 并丢弃空项、空数组=清空白名单、无字段→400；落盘+热生效
- PUT  /channels/token：只进 vault（password 位）、空串=清除
- GET  /channels/probe：getMe 成功报 bot；失败报截断到 200 字的错误且 ok=False
"""
from __future__ import annotations

import uuid

import pytest

from helmopc_webui import db as db_mod
from helmopc_webui import settings_admin
from helmopc_webui.config import CONFIG
from helmopc_webui.integrations.channels import VAULT_KEY, TelegramAPI
from helmopc_webui.security import audit as audit_mod
from helmopc_webui.security import userauth as ua
from helmopc_webui.security import vault


@pytest.fixture
def binding():
    """一条专属渠道绑定（chat_id 唯一），用完即删。"""
    chat_id = f"rigor-{uuid.uuid4().hex[:10]}"
    with db_mod.conn() as c:
        c.execute("INSERT INTO channel_bindings(chat_id, session_id, created_at) VALUES(?,?,?)",
                  (chat_id, None, "2026-12-15T00:00:00"))
    yield chat_id
    with db_mod.conn() as c:
        c.execute("DELETE FROM channel_bindings WHERE chat_id=?", (chat_id,))


@pytest.fixture
def user():
    name = f"rigor_owner_{uuid.uuid4().hex[:8]}"
    uid = ua.create_user(name, "pw-not-used-anywhere-1")
    yield name, uid
    with db_mod.conn() as c:
        c.execute("DELETE FROM users WHERE id=?", (uid,))


@pytest.fixture
def clean_vault():
    """telegram token 不残留（vault 在测试 HOME 下，与生产无关）。"""
    vault.delete(VAULT_KEY)
    yield
    vault.delete(VAULT_KEY)


@pytest.fixture
def owner_of(binding):
    def read():
        with db_mod.conn() as c:
            r = c.execute("SELECT owner_id FROM channel_bindings WHERE chat_id=?", (binding,)).fetchone()
            return None if r is None else r["owner_id"]
    return read


# ---------- GET /channels ----------

async def test_overview_reports_config_token_presence_and_bindings(client, binding, monkeypatch, clean_vault):
    monkeypatch.setattr(CONFIG.channels, "telegram_enabled", False)   # 退出时还原（PUT 用例会改它）
    monkeypatch.setattr(CONFIG.channels, "telegram_allow", ["111", "222"])
    r = await client.get("/api/admin/channels")
    assert r.status_code == 200
    j = r.json()
    assert j["config"] == {"telegram_enabled": False, "telegram_allow": ["111", "222"], "token_set": False}
    assert isinstance(j["status"], dict) and "running" in j["status"]
    mine = [b for b in j["bindings"] if b["chat_id"] == binding]
    assert len(mine) == 1 and mine[0]["owner_name"] is None and mine[0]["owner_id"] is None


# ---------- PUT /channels/token ----------

async def test_token_roundtrip_lands_in_vault_and_overview_reports_presence(client, clean_vault):
    r = await client.put("/api/admin/channels/token", json={"token": "  123:abc  "})
    assert r.status_code == 200 and r.json() == {"ok": True, "token_set": True}
    assert vault.get(VAULT_KEY)["password"] == "123:abc"          # strip 后入 vault（password 位）
    assert (await client.get("/api/admin/channels")).json()["config"]["token_set"] is True
    r = await client.put("/api/admin/channels/token", json={"token": "   "})
    assert r.json() == {"ok": True, "token_set": False}              # 空白串=清除
    assert vault.get(VAULT_KEY) is None
    assert (await client.get("/api/admin/channels")).json()["config"]["token_set"] is False
    assert (await client.put("/api/admin/channels/token", json={})).json() == {"ok": True, "token_set": False}


# ---------- GET /channels/probe ----------

async def test_probe_reports_bot_or_truncated_error(client, monkeypatch):
    monkeypatch.setattr(TelegramAPI, "call", lambda self, method, params: {"username": "rigor_bot", "id": 42})
    r = await client.get("/api/admin/channels/probe")
    assert r.status_code == 200 and r.json() == {"ok": True, "bot": "rigor_bot", "id": 42}

    def boom(self, method, params):
        raise RuntimeError("x" * 500)
    monkeypatch.setattr(TelegramAPI, "call", boom)
    j = (await client.get("/api/admin/channels/probe")).json()
    assert j["ok"] is False and j["error"] == "x" * 200            # 错误截断到 200 字


# ---------- PUT /channels ----------

async def test_put_allow_normalises_rejects_non_list_and_requires_a_field(client, monkeypatch):
    written: list[tuple[str, dict]] = []
    monkeypatch.setattr(settings_admin, "_write_section", lambda section, updates: written.append((section, updates)))
    monkeypatch.setattr(CONFIG.channels, "telegram_allow", ["before"])
    r = await client.put("/api/admin/channels", json={"telegram_allow": ["  12 ", "", "  34  "]})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert written == [("channels", {"telegram_allow": ["12", "34"]})]   # 落盘内容
    assert CONFIG.channels.telegram_allow == ["12", "34"]              # 热生效
    r = await client.put("/api/admin/channels", json={"telegram_allow": "12"})
    assert r.status_code == 400 and "须为字符串数组" in r.json()["detail"]
    assert written[-1] == ("channels", {"telegram_allow": ["12", "34"]})  # 400 不落盘
    r = await client.put("/api/admin/channels", json={})
    assert r.status_code == 400 and r.json()["detail"] == "无可更新字段"
    r = await client.put("/api/admin/channels", json={"telegram_allow": []})
    assert r.status_code == 200 and written[-1] == ("channels", {"telegram_allow": []})  # 空数组=清空白名单
    assert CONFIG.channels.telegram_allow == []


# ---------- PUT /channels/bindings/{chat_id} ----------

async def test_binding_owner_claim_clear_and_both_404s(client, binding, user, owner_of, monkeypatch):
    name, uid = user
    audited: list[tuple[str, dict]] = []
    monkeypatch.setattr(audit_mod, "audit", lambda type_, detail, **kw: audited.append((type_, detail)))
    url = f"/api/admin/channels/bindings/{binding}"

    r = await client.put(url, json={"owner": "no-such-user-rigor"})
    assert r.status_code == 404 and "用户不存在" in r.json()["detail"]
    assert owner_of() is None and audited == []                           # 404 不落库不审计

    r = await client.put(url, json={"owner": f"  {name}  "})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert owner_of() == uid
    assert audited == [("channel", {"action": "binding_owner_set", "chat_id": binding, "owner": name})]
    mine = [b for b in (await client.get("/api/admin/channels")).json()["bindings"] if b["chat_id"] == binding]
    assert mine[0]["owner_id"] == uid and mine[0]["owner_name"] == name   # LEFT JOIN 带出用户名

    r = await client.put(url, json={"owner": ""})                         # 空 owner=解除认领
    assert r.status_code == 200 and owner_of() is None
    assert audited[-1][1]["owner"] is None

    r = await client.put("/api/admin/channels/bindings/rigor-not-exist", json={"owner": name})
    assert r.status_code == 404 and "绑定不存在" in r.json()["detail"]
