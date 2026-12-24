
def test_skills_unmounted_hint():
    """v0.7.57：库内未挂载 skill 名单注入 constitution——agent 可主动提示
    补挂（生产实证：20261027_1450 会话 deep-person-recon 在库未挂载，
    agent 如实说「没有」）。"""
    from helmopc_webui import workspace as ws_mod

    fake = [{"name": "deep-person-recon", "disabled": False},
            {"name": "deep-research", "disabled": False},
            {"name": "x-disabled", "disabled": True}]
    orig = ws_mod.skills_mod.available
    ws_mod.skills_mod.available = lambda: fake
    try:
        h = ws_mod._skills_unmounted_hint(["deep-research"])
        assert "deep-person-recon" in h and "deep-research" not in h
        assert "x-disabled" not in h          # 禁用不进提示
        h2 = ws_mod._skills_unmounted_hint(["deep-research",
                                            "deep-person-recon"])
        assert h2.startswith("无")             # 全挂载=无额外项
    finally:
        ws_mod.skills_mod.available = orig


def test_render_claude_md_carries_unmounted(tmp_path, monkeypatch):
    """渲染端到端：模板占位符被替换（不残留 {{SKILLS_UNMOUNTED}}）。"""
    from types import SimpleNamespace

    from helmopc_webui import workspace as ws_mod
    monkeypatch.setattr(ws_mod.skills_mod, "available",
                        lambda: [{"name": "deep-person-recon",
                                  "disabled": False}])
    out = ws_mod.render_claude_md(
        "s1", "t", SimpleNamespace(name="assistant",
                                   render_context=lambda: "ctx"),
        ["file-parse"])
    assert "{{SKILLS_UNMOUNTED}}" not in out
    assert "deep-person-recon" in out


def test_constitution_has_planning_discipline():
    """宪法 §2.2 规划纪律（2026-11-23 复盘落地：此前只有一句「建任务清单」，
    何时该规划、计划多细零约束）：该规划/直接做两类情形、粒度要求、正反例
    齐备；新增文案不得引入渲染占位符（渲染用字符串替换）。"""
    import re

    from helmopc_webui.config import behavior_file
    tmpl = behavior_file("prompts", "workspace.md.tmpl").read_text()
    for must in ("复杂任务先规划再动手", "拿不准就规划", "该规划", "直接做",
                 "做什么 + 改哪里 + 怎么验证", "正例（先规划）", "反例（直接做）",
                 "没被平台拦进规划轮", "TaskCreate"):
        assert must in tmpl, f"宪法缺规划纪律要素: {must}"
    assert set(re.findall(r"\{\{([A-Z_]+)\}\}", tmpl)) == {
        "TITLE", "SESSION_ID", "PROFILE_NAME", "EXEC_ENV", "SKILLS_LIST",
        "SKILLS_UNMOUNTED", "FETCH_PAGE", "PROFILE_MD", "MCP_CATALOG", "VAULT_CATALOG"}
    # v0.9.24 资源对号入座：保险库/MCP 两段占位在位且写入指引带 notes/category/purpose
    for must in ("{{MCP_CATALOG}}", "{{VAULT_CATALOG}}", "--set notes=用途 --set category=分类",
                 "--purpose \"要做什么\""):
        assert must in tmpl, must


def test_render_claude_md_resource_catalogs(monkeypatch):
    """v0.9.24「凭据/MCP 乱调」批：宪法注入 MCP server 级说明（config 三键 + 平台注入说明，
    无说明标 ⚠）与保险库清单（按分类分组 + 备注首句；缺 meta 单独成组标 ⚠；不含密码）。"""
    from types import SimpleNamespace

    from helmopc_webui import workspace as ws_mod
    from helmopc_webui.config import CONFIG
    from helmopc_webui.security import vault as vault_mod
    monkeypatch.setattr(CONFIG.mcp, "servers", {
        "sandbox": {"type": "http", "url": "http://127.0.0.1:21111/mcp",
                    "description": "外置资源容器：浏览器/OCR 桥接", "do_not_use": "读宿主机文件"},
        "bare": {"type": "stdio", "command": "uvx", "args": ["x"]}})   # 旧库：无 description
    monkeypatch.setattr(CONFIG.resources, "cdp_url", "")
    monkeypatch.setattr(CONFIG.security, "lsp_enabled", False)
    monkeypatch.setattr(CONFIG.security, "codemode_enabled", False)
    monkeypatch.setattr(vault_mod, "list_platforms", lambda: [
        {"platform": "google", "username": "a@x.com", "email": "", "phone": "", "twofa": "",
         "status": "", "notes": "团队 Gmail 主号，登录 Google 服务用", "category": "邮箱",
         "has_password": True, "has_recovery": False, "missing_meta": [], "updated_at": "t"},
        {"platform": "glm", "username": "", "email": "", "phone": "", "twofa": "", "status": "",
         "notes": "团队共用 GLM 开放平台 Key，仅限 r search", "category": "模型",
         "has_password": True, "has_recovery": False, "missing_meta": [], "updated_at": "t"},
        {"platform": "edgeone1", "username": "e1", "email": "", "phone": "", "twofa": "", "status": "",
         "notes": "", "category": "", "has_password": True, "has_recovery": False,
         "missing_meta": ["notes", "category"], "updated_at": "t"},
    ])
    out = ws_mod.render_claude_md(
        "s1", "t", SimpleNamespace(name="assistant", render_context=lambda: "ctx"), [])
    assert "{{MCP_CATALOG}}" not in out and "{{VAULT_CATALOG}}" not in out
    # MCP 段：说明/不要用于来自 config；无 description 的标「无说明」
    assert "`mcp__sandbox__*`：外置资源容器：浏览器/OCR 桥接；**不要用于**：读宿主机文件" in out
    assert "`mcp__bare__*`：（**无说明**" in out
    assert "mcp__browser__" not in out                        # cdp_url 关 → 不注入
    # 保险库段：按分类分组、带用户名与备注首句、缺 meta 单独成组标 ⚠、不含 password 字段名
    assert "- 邮箱：`google`（a@x.com）：团队 Gmail 主号，登录 Google 服务用" in out
    glm_line = next(l for l in out.splitlines() if l.startswith("- 模型：`glm`"))
    assert glm_line.endswith("…") and "团队共用 GLM 开放平台 Key" in glm_line   # 备注首句截 28 字
    assert "⚠ 缺备注/分类" in out and "`edgeone1`（e1）（⚠缺notes/category）" in out
    assert "不要按名字猜" in out and '--field password --purpose' in out
    assert "has_password" not in out and "missing_meta" not in out


def test_write_mcp_json_strips_meta(tmp_path, monkeypatch):
    """落 .mcp.json 剥离说明三键（标准格式不认）；哈希锁只看 command/args，与说明无关。"""
    import json as _json

    from helmopc_webui import workspace as ws_mod
    from helmopc_webui.config import CONFIG
    monkeypatch.setattr(CONFIG.mcp, "servers", {
        "ctx7": {"type": "stdio", "command": "uvx", "args": ["mcp"], "description": "文档检索",
                 "when_to_use": "查库文档", "do_not_use": "跑代码"}})
    monkeypatch.setattr(CONFIG.resources, "cdp_url", "")
    monkeypatch.setattr(CONFIG.security, "lsp_enabled", False)
    monkeypatch.setattr(CONFIG.security, "codemode_enabled", False)
    ws_mod.write_mcp_json(tmp_path, None)
    spec = _json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"]["ctx7"]
    assert spec == {"type": "stdio", "command": "uvx", "args": ["mcp"]}
    # 会话级覆盖带 meta 同样剥离；禁用哨兵剔除
    ws_mod.write_mcp_json(tmp_path, {"ctx7": False,
                                     "own": {"type": "http", "url": "http://x/mcp", "description": "会话级"}})
    d = _json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"]
    assert set(d) == {"own"} and d["own"] == {"type": "http", "url": "http://x/mcp"}
