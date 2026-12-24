"""账号保险库（P0-2）：schema 白名单 / 0600 / 打码视图 / CLI 语义。"""
import json
import os
import stat

from helmopc_webui.cli import main
from helmopc_webui.security import vault


def test_put_get_mask_delete():
    vault.put("Google", username="user@example.com", password="s3cret",
              email="alias@example.com", status="ok", notes="别名同一账号：团队 Gmail 主号，登录 Google 服务用",
              category="邮箱")
    # platform 大小写/空格规范化
    e = vault.get("google")
    assert e["password"] == "s3cret" and e["username"] == "user@example.com"

    # 默认视图打码；reveal 全量
    v = vault.view("google")
    assert "s3cret" not in json.dumps(v)
    assert "••••" in v["password"]
    assert vault.view("google", reveal=True)["password"] == "s3cret"

    # 列表概览不泄密（按名取行——保险库是 session 共享的测试数据根，
    # 其它用例可能留有条目，不假设 rows[0] 就是本例写入的）
    rows = vault.list_platforms()
    row = next(r for r in rows if r["platform"] == "google")
    assert row["has_password"] is True
    assert "s3cret" not in json.dumps(rows)

    # 单字段（登录脚本取用）
    assert vault.field("google", "password") == "s3cret"
    assert vault.field("google", "email") == "alias@example.com"
    assert vault.field("google", "twofa") is None

    # 白名单外字段拒绝
    try:
        vault.put("google", passwd="x")
        raise AssertionError("应当抛 ValueError")
    except ValueError as e:
        assert "passwd" in str(e)

    assert vault.delete("google") is True and vault.delete("google") is False


def test_file_permissions_atomic():
    vault.put("testplat", password="p1", notes="测试平台条目，仅单测用，勿当真实凭据", category="运维")
    p = vault.vault_path()
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    # 增量 merge 不丢字段
    vault.put("testplat", status="suspended")
    e = vault.get("testplat")
    assert e["password"] == "p1" and e["status"] == "suspended"
    assert vault.delete("testplat")


def test_cli_roundtrip(capsys, monkeypatch):
    # 写入 → 单字段（脚本取值模式，stdout 只有值）→ 概览
    # （审批门单测另见 test_a3；此处测 vault 本体——终端直调形态）
    from helmopc_webui.config import CONFIG
    monkeypatch.setattr(CONFIG.security, "approval_enforce", "warn")
    monkeypatch.delenv("HELMOPC_SESSION_ID", raising=False)
    monkeypatch.delenv("HELMOPC_SESSION_ID", raising=False)
    monkeypatch.delenv("HELMOPC_PROJECT_ID", raising=False)
    monkeypatch.delenv("HELMOPC_PROJECT_ID", raising=False)
    assert main(["r", "account", "--platform", "hubspot",
                 "--set", "password=Hs!2026", "--set", "username=me@x.com",
                 "--set", "notes=Hubspot 测试号，仅 r fetch 登录态用",
                 "--set", "category=邮箱"]) == 0
    capsys.readouterr()
    assert main(["r", "account", "--platform", "hubspot",
                 "--field", "password"]) == 0
    assert capsys.readouterr().out.strip() == "Hs!2026"
    assert main(["r", "account", "--list"]) == 0
    out = capsys.readouterr().out
    assert "hubspot" in out and "Hs!2026" not in out
    assert "[邮箱]" in out and "仅 r fetch 登录态用" in out          # v0.9.24：分类/备注首句进清单
    assert "⚠" not in next(l for l in out.splitlines() if l.startswith("hubspot"))
    # 未知条目取字段 → 非零退出（脚本 $(...) 取到空串即失败可见）
    assert main(["r", "account", "--platform", "nope", "--field", "password"]) == 1
    assert main(["r", "account", "--platform", "hubspot", "--del"]) == 0


def test_meta_gate_and_bypass():
    """备注门（v0.9.24）：新条目 notes/category 必填且 notes≥8 字；存量缺 meta 的条目更新
    时必须补齐；require_meta=False 绕过必审计；清单带 missing_meta；--audit 只列不补。"""
    from helmopc_webui.security.audit import tail
    def _rej(platform, **f):
        try:
            vault.put(platform, **f)
            raise AssertionError("应当抛 ValueError")
        except ValueError as e:
            return str(e)
    assert "缺少备注" in _rej("gate-a", password="x", category="邮箱")
    assert "缺少分类" in _rej("gate-b", password="x", notes="够长的备注八个字以上")
    assert "缺少备注" in _rej("gate-c", password="x", category="邮箱", notes="测试")   # <8 字
    assert vault.get("gate-a") is None and vault.get("gate-b") is None   # 校验失败库不变
    # 存量缺 meta（模拟旧库条目）：只改密码被拒，必须连带补齐
    vault.put("gate-old", password="p0", require_meta=False)
    assert "必须一并" in _rej("gate-old", password="p1")
    assert vault.get("gate-old")["password"] == "p0"
    vault.put("gate-old", password="p1", notes="旧库条目补写备注：仅单测用", category="运维")
    assert vault.get("gate-old")["password"] == "p1" and vault.get("gate-old")["category"] == "运维"
    # 绕过必审计 + 清单标记
    vault.put("gate-nometa", password="x", require_meta=False)
    ev = [e for e in tail(80, "vault") if json.loads(e["detail_json"]).get("action") == "write_without_meta"]
    assert ev and json.loads(ev[0]["detail_json"])["platform"] == "gate-nometa", ev[:2]
    row = next(r for r in vault.list_platforms() if r["platform"] == "gate-nometa")
    assert row["missing_meta"] == ["notes", "category"]
    assert any(r["platform"] == "gate-nometa" for r in vault.audit_missing())
    for p in ("gate-nometa", "gate-old"):
        assert vault.delete(p)


def test_cli_meta_gate_audit_purpose(capsys, monkeypatch):
    """CLI：缺 meta 的 --set 在审批门之前被拒（exit 2、不弹审批）；--audit 列缺口与补写命令；
    --field --purpose 进审计且 stderr 回显备注、stdout 仍单值；--wide 不截断。"""
    from helmopc_webui.config import CONFIG
    from helmopc_webui.security.audit import tail
    monkeypatch.setattr(CONFIG.security, "approval_enforce", "warn")
    monkeypatch.delenv("HELMOPC_SESSION_ID", raising=False)
    monkeypatch.delenv("HELMOPC_PROJECT_ID", raising=False)
    rc = main(["r", "account", "--platform", "cli-gate", "--set", "password=x"])
    assert rc == 2 and "缺少备注" in capsys.readouterr().err
    assert vault.get("cli-gate") is None
    vault.put("cli-gate", password="x", notes="一条超过四十个字以测 --list 截断而 --wide 不截断的备注文案：这是单测专用条目，加长到五十个字以上", category="运维")
    assert main(["r", "account", "--platform", "cli-gate", "--field", "password",
                 "--purpose", "登录测试站"]) == 0
    io = capsys.readouterr()
    assert io.out.strip() == "x"                           # stdout 单值不变
    assert "[运维]" in io.err and "--wide" in io.err        # stderr 自证（备注首句）
    ev = [e for e in tail(40, "vault") if json.loads(e["detail_json"]).get("action") == "read"]
    assert ev and json.loads(ev[0]["detail_json"])["purpose"] == "登录测试站" and ev[0]["detail_json"].count('"x"') == 0   # 值不进审计
    vault.put("cli-nometa", password="y", require_meta=False)
    assert main(["r", "account", "--audit"]) == 0
    out = capsys.readouterr().out
    assert "cli-nometa" in out and "--set notes=…" in out and "--set category=…" in out
    assert main(["r", "account", "--list"]) == 0
    short = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("cli-gate "))
    assert short.rstrip().endswith("…") and "⚠" not in short
    assert main(["r", "account", "--list", "--wide"]) == 0
    wide = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("cli-gate "))
    assert "五十个字以上" in wide and not wide.rstrip().endswith("…")
    assert main(["r", "account", "--platform", "cli-gate", "--del"]) == 0
    assert main(["r", "account", "--platform", "cli-nometa", "--del"]) == 0


# ---------------------------------------------------------------- 管理面编辑端点
async def test_admin_vault_editor_roundtrip(client):
    """安全中心可视化编辑：掩码视图 / merge 写（留空不改·空串清除）/ 删除。"""
    from helmopc_webui.security import vault as v
    v.put("editor-test", username="old@x.com", password="S3cret!", notes="编辑器测试条目备注", category="运维")

    d = (await client.get("/api/admin/vault/editor-test")).json()
    assert d["username"] == "old@x.com"
    assert "S3cret" not in json.dumps(d)                 # 掩码：明文不出 HTTP
    assert "已设置" in d["password"] or "位" in d["password"]

    # merge：改 username、设 recovery、不动 password（未送）
    r = await client.put("/api/admin/vault/editor-test",
                         json={"fields": {"username": "new@x.com", "recovery": "RC-1"}})
    assert r.status_code == 200 and set(r.json()["set"]) == {"username", "recovery"}
    e = v.view("editor-test", reveal=True)
    assert e["username"] == "new@x.com" and e["password"] == "S3cret!"
    assert e["recovery"] == "RC-1"

    # 空串=清除（非 meta 字段）
    await client.put("/api/admin/vault/editor-test",
                     json={"fields": {"twofa": "1"}})
    r = await client.put("/api/admin/vault/editor-test",
                         json={"fields": {"twofa": ""}})
    assert r.status_code == 200 and v.view("editor-test", reveal=True)["twofa"] == ""
    # v0.9.24 备注门：清空 notes / 缺 notes 的新条目 → 400 人话，库不变
    r = await client.put("/api/admin/vault/editor-test", json={"fields": {"notes": ""}})
    assert r.status_code == 400 and "备注" in r.text
    assert v.view("editor-test", reveal=True)["notes"] == "编辑器测试条目备注"
    r = await client.put("/api/admin/vault/editor-new-no-meta", json={"fields": {"password": "p"}})
    assert r.status_code == 400 and "缺少备注" in r.text and v.get("editor-new-no-meta") is None
    r = await client.post("/api/admin/vault/entry", json={"platform": "legacy-no-meta", "password": "p"})
    assert r.status_code == 400 and v.get("legacy-no-meta") is None

    # 校验：未知字段/空 fields/非串值 → 400
    for bad in ({"fields": {"hack": 1}}, {"fields": {}}, {"fields": {"username": 9}},
                {"nofields": True}):
        r = await client.put("/api/admin/vault/editor-test", json=bad)
        assert r.status_code == 400, bad

    # 删除 → 404 重复删
    r = await client.delete("/api/admin/vault/editor-test")
    assert r.status_code == 200
    assert (await client.delete("/api/admin/vault/editor-test")).status_code == 404
    assert v.get("editor-test") is None


def test_decrypt_min_frame_boundary():
    """34B 恰好最小帧长：过格式门进 AESGCM（InvalidTag），不误报 LDV1
    （L89 常数+1 对赌——门槛边界精确性）。"""
    import pytest as _pytest
    from cryptography.exceptions import InvalidTag

    from helmopc_webui.security.vault import _decrypt
    blob = b"LDV1" + b"\x00\x00" + b"\x00" * 12 + b"\x00" * 16   # =34B
    assert len(blob) == 34
    with _pytest.raises(InvalidTag):
        _decrypt(blob)                    # 过门后 GCM 校验失败（非 LDV1 错）


# ----------------------------------------------------- 凭证库统一批（分类+资源密钥区）
async def test_admin_vault_category_roundtrip(client):
    """category 进白名单：put/列表概览/PUT 端点 merge 全链放行。"""
    from helmopc_webui.security import vault as v
    v.put("cat-test", username="u@x.com", password="p",
          category="邮箱", notes="工作主邮箱，收验证码与登录邮件用")
    row = [r for r in v.list_platforms() if r["platform"] == "cat-test"]
    assert row and row[0]["category"] == "邮箱" and row[0]["notes"].startswith("工作主邮箱")

    r = await client.put("/api/admin/vault/cat-test",
                         json={"fields": {"category": "模型"}})
    assert r.status_code == 200 and "category" in r.json()["set"]
    assert v.get("cat-test")["category"] == "模型"
    assert v.delete("cat-test")


async def test_admin_vault_resource_secrets_view(client):
    """资源密钥区推导：svc: 键带来源卡 title/category，值不出 HTTP。"""
    from helmopc_webui.config import CONFIG
    from helmopc_webui.security import vault as v
    svcs = list(CONFIG.resources.custom_services or []) + [
        {"name": "cat-svc", "title": "测试搜索服务", "category": "搜索", "desc": "供测试"}]
    old = CONFIG.resources.custom_services
    try:
        CONFIG.resources.custom_services = svcs
        v.set_res_secret("svc:cat-svc", "k-secret-1")
        d = (await client.get("/api/admin/vault")).json()
        rs = {r["key"]: r for r in d["resource_secrets"]}
        assert rs["svc:cat-svc"]["bound"] is True
        assert rs["svc:cat-svc"]["source"] == "测试搜索服务"
        assert rs["svc:cat-svc"]["category"] == "搜索"
        assert rs["svc:cat-svc"]["set"] is True
        assert "k-secret-1" not in json.dumps(d)            # 明文不出 HTTP
        assert "bocha_key" in rs and "svc:bocha" in rs       # 锚键全集+预置卡恒在场
    finally:
        CONFIG.resources.custom_services = old
        v.del_res_secret("svc:cat-svc")
