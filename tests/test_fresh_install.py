"""全新环境安装→配置→使用 开箱即对赌（v0.7.89；2026-12-08 python:3.12-slim 容器实证）。

实验定谳（按 README/init 模板走）：
- 按模板注释填 OpenAI 兼容端点（provider: openai_compat + /api/paas/v4）→ webui 没把
  provider 注入引擎 → Anthropic 协议打 /v1/messages 404；且 provider 错误处理对
  `{"error": "<str>"}`/非 JSON 体调 .get() → AttributeError 把真因盖掉；
- `r fetch` 的 CDP 兜底脚本路径硬编码 site-packages/scripts/ 在 pip 形态落空；
- 默认 sandbox: bwrap 而最小安装无 bwrap → 每次启动 WARNING；角色默认引用 7 个
  平台技能而技能库为空 → 每次建会话 7 条 WARNING；
- 新会话 API 回 engine=claude（列默认历史值）直到首条消息才切 helmopc；
- 钩子拦截 curl 白名单外域名只说「不在白名单」不说怎么走。
"""
from __future__ import annotations

import json
import logging

import httpx
import pytest

from helmopc_webui.config import CONFIG


# ------------------------------------------------------------ ① provider 注入
def test_loadn_spec_injects_provider_base_url_key(monkeypatch):
    """config.yaml engines.helmopc 的 provider/base_url/api_key 三件都要进引擎 env——
    模板推荐的 `provider: openai_compat` 写了必须生效。"""
    from helmopc_webui.engines.helmopc import HelmopcSpec
    e = CONFIG.engines.helmopc
    monkeypatch.setattr(e, "provider", "openai_compat")
    monkeypatch.setattr(e, "base_url", "https://open.bigmodel.cn/api/paas/v4")
    monkeypatch.setattr(e, "api_key", "k-1")
    env = HelmopcSpec().build_env()
    assert env["HELMOPC_PROVIDER"] == "openai_compat"
    assert env["HELMOPC_BASE_URL"] == "https://open.bigmodel.cn/api/paas/v4"
    assert env["HELMOPC_API_KEY"] == "k-1"


def test_loadn_spec_no_provider_key_when_unset(monkeypatch):
    from helmopc_webui.engines.helmopc import HelmopcSpec
    monkeypatch.setattr(CONFIG.engines.helmopc, "provider", None)
    assert "HELMOPC_PROVIDER" not in HelmopcSpec().build_env()


# ------------------------------------------------------------ ② provider 错误不被掩盖
def _resp(status: int, body: bytes) -> httpx.Response:
    req = httpx.Request("POST", "https://x.test/api/paas/v4/v1/messages")
    return httpx.Response(status, content=body, request=req)


def test_anthropic_status_error_str_error_body():
    """`{"error":"Not Found"}`（裸字符串）→ 不抛 AttributeError，文本含原因与 404 提示。"""
    from helmopc.providers.anthropic import _status_error
    exc = _status_error(_resp(404, b'{"error":"Not Found"}'), b'{"error":"Not Found"}')
    assert "HTTP 404" in str(exc) and "Not Found" in str(exc)
    assert "provider" in str(exc) and "openai_compat" in str(exc)


def test_anthropic_status_error_non_json_body():
    from helmopc.providers.anthropic import _status_error
    exc = _status_error(_resp(404, b"<html>404 page</html>"), b"<html>404 page</html>")
    assert "404 page" in str(exc)


def test_anthropic_status_error_dict_body_unchanged():
    from helmopc.providers.anthropic import _status_error
    exc = _status_error(_resp(400, b'{"error":{"message":"bad request"}}'),
                        b'{"error":{"message":"bad request"}}')
    assert "HTTP 400: bad request" in str(exc) and "provider" not in str(exc)


def test_openai_compat_status_error_hint_on_404():
    from helmopc.providers.openai_compat import _status_error
    exc = _status_error(_resp(404, b'{"error":"no route"}'), b'{"error":"no route"}')
    assert "no route" in str(exc) and "chat/completions" in str(exc)


# ------------------------------------------------------------ ③ CDP 兜底脚本路径（pip 形态）
def test_fetch_via_cdp_uses_fetch_script_path_and_sys_executable(monkeypatch, tmp_path):
    """子进程 argv[0]=sys.executable、argv[1]=_fetch_script_path()（wheel 内无执行位，
    路径不得硬编码 parent.parent.parent/scripts/）。"""
    import asyncio
    import sys

    from helmopc_webui.integrations import resources as res
    from helmopc_webui.workspace import _fetch_script_path
    captured: dict = {}

    class _P:
        returncode = 0

        async def communicate(self):
            return json.dumps({"ok": True, "title": "T"}).encode(), b""

    async def fake_exec(*argv, **kw):
        captured["argv"] = argv
        return _P()

    monkeypatch.setattr(res.asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(res, "_res", lambda: type("R", (), {"cdp_url": "http://127.0.0.1:9222"})())
    monkeypatch.setattr(res, "_sec", lambda k: "")
    monkeypatch.setattr(res, "PATHS", {**res.PATHS, "root": tmp_path})
    html_out = tmp_path / "x.html"
    html_out.write_text("<html><body>" + "a" * 300 + "</body></html>")
    asyncio.run(res._fetch_via_cdp("https://example.com", wait=0.5, html_out=html_out))
    script = _fetch_script_path()
    assert script.exists(), "fetch_page.py 应随包存在（源码树或 wheel 内）"
    assert captured["argv"][0] == sys.executable
    assert captured["argv"][1] == str(script)


# ------------------------------------------------------------ ④ init 模板按环境/按参数
def test_init_sandbox_follows_bwrap_presence(tmp_path, monkeypatch):
    from helmopc_webui import init_cmd
    real_which = init_cmd.shutil.which

    def which_no_bwrap(name, *a, **k):
        return None if name == "bwrap" else real_which(name, *a, **k)

    monkeypatch.setattr(init_cmd.shutil, "which", which_no_bwrap)
    assert init_cmd.cmd_init(str(tmp_path)) == 0
    cfg = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "sandbox: off" in cfg and "sandbox: bwrap" not in cfg.split("\n")[0]
    assert "sandbox: off" in cfg

    monkeypatch.setattr(init_cmd.shutil, "which", lambda name, *a, **k: "/usr/bin/bwrap")
    root2 = tmp_path / "d2"
    assert init_cmd.cmd_init(str(root2)) == 0
    assert "sandbox: bwrap" in (root2 / "config.yaml").read_text(encoding="utf-8")


def test_init_template_documents_both_endpoint_forms_and_egress(tmp_path):
    """模板：两种端点写法都在 engines.helmopc 段内、provider 与协议匹配的说明、
    egress 白名单从 SecurityConfig 渲染（不手抄）、不引用 pip 用户拿不到的本地 example。"""
    from helmopc_webui import init_cmd
    init_cmd.cmd_init(str(tmp_path))
    cfg = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "provider: openai_compat" in cfg and "provider: anthropic" in cfg
    assert "/api/paas/v4" in cfg and "/api/anthropic" in cfg
    assert "egress_allow:" in cfg
    for d in init_cmd._default_egress_allow():
        assert f"- {d}" in cfg, d
    assert "见 config.yaml.example" not in cfg
    assert "github.com/helmopc/helmopc/blob/main/config.yaml.example" in cfg


@pytest.mark.parametrize("base_url, want", [
    ("https://open.bigmodel.cn/api/anthropic", "anthropic"),
    ("https://open.bigmodel.cn/api/paas/v4", "openai_compat"),
    ("https://api.deepseek.com/v1", "openai_compat"),
    ("", "openai_compat"),
])
def test_guess_provider(base_url, want):
    from helmopc_webui.init_cmd import guess_provider
    assert guess_provider(base_url) == want


def test_init_params_render_provider_line(tmp_path):
    from helmopc_webui import init_cmd
    rc = init_cmd.cmd_init(str(tmp_path), base_url="https://api.deepseek.com/v1",
                           api_key="sk-x", model="deepseek-chat")
    assert rc == 0
    cfg = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "provider: openai_compat" in cfg and "api_key: sk-x" in cfg
    assert "model: deepseek-chat" in cfg and "base_url: https://api.deepseek.com/v1" in cfg
    assert "# provider: anthropic" not in cfg, "实值替换后不再留注释写法"
    # 显式 --provider 优先
    root2 = tmp_path / "d2"
    init_cmd.cmd_init(str(root2), base_url="https://h/api/paas/v4", api_key="k", provider="anthropic")
    assert "provider: anthropic" in (root2 / "config.yaml").read_text(encoding="utf-8")


def test_init_engine_block_is_loadable_yaml(tmp_path):
    """渲染结果必须是合法 YAML 且 engines.helmopc 段落对（init 参数形态）。"""
    import yaml

    from helmopc_webui import init_cmd
    init_cmd.cmd_init(str(tmp_path), base_url="https://open.bigmodel.cn/api/paas/v4",
                      api_key="k", model="glm-4.6")
    d = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert d["engines"]["default"] == "helmopc"
    assert d["engines"]["helmopc"] == {"provider": "openai_compat", "model": "glm-4.6",
                                     "base_url": "https://open.bigmodel.cn/api/paas/v4",
                                     "api_key": "k"}
    assert isinstance(d["security"]["egress_allow"], list) and "open.bigmodel.cn" in d["security"]["egress_allow"]


# ------------------------------------------------------------ ⑤ 技能挂载噪音
def test_mount_unknown_skills_is_one_info_not_warnings(tmp_path, caplog, monkeypatch):
    from helmopc_webui import skills as skills_mod
    monkey_home = tmp_path / "ws"
    monkey_home.mkdir()
    # 全新安装 = 技能库为空：把搜索路径指到空目录，结论不再取决于开发机是否装有这些 skill
    # （2026-12-15 在装有 doc-export/file-parse/web-hands-on 的机器上本用例假红：mounted 多出 3 项）
    empty_lib = tmp_path / "empty_skills"
    empty_lib.mkdir()
    monkeypatch.setattr(skills_mod, "skills_dirs", lambda: [empty_lib])
    with caplog.at_level(logging.INFO, logger="helmopc_webui.skills"):
        mounted = skills_mod.mount(monkey_home, ["doc-export", "file-parse", "web-hands-on"])
    assert mounted == []
    warns = [r for r in caplog.records if r.levelno >= logging.WARNING and "未知 skill" in r.getMessage()]
    assert not warns, [r.getMessage() for r in warns]
    infos = [r for r in caplog.records if "未知 skill" in r.getMessage()]
    assert len(infos) == 1 and "doc-export" in infos[0].getMessage()


# ------------------------------------------------------------ ⑥ 新会话 engine 列=配置默认
def test_create_session_writes_configured_default_engine():
    """新会话 sessions.engine 写配置默认（此前落列默认 'claude'——API/UI 在首条消息前
    显示的是假引擎，首条消息才「引擎切换 claude → helmopc」）。"""
    from helmopc_webui import db as db_mod
    from helmopc_webui import profile as profile_mod
    from helmopc_webui import workspace as ws_mod
    prof = profile_mod.get("assistant") or profile_mod.auto_match("hi")
    sid, _ = ws_mod.create_session("fresh-engine-test", prof, [], None)
    with db_mod.conn() as c:
        row = db_mod.get_session(c, sid)
    assert row["engine"] == CONFIG.engines.default   # init 模板 default: helmopc；测试树无 config=claude


def test_create_session_session_id_follows_engine_domain(monkeypatch):
    """engine 列写真引擎后会话 id 占位必须跟引擎 id 域走（CI 450e691 四 job 同一例红）：
    uuid 域（claude/loadn）fresh `--session-id` 用的就是建会话时的 uuid；"any" 域
    （opencode ses_… 引擎自建）写空串——此前一律写 uuid4，opencode 会话不再经
    _align_engine 清占位，fast-fail 无 result 路径把假 id 留在 sessions/turns 行。"""
    import dataclasses
    import uuid as uuid_mod

    from helmopc_webui import db as db_mod
    from helmopc_webui import profile as profile_mod
    from helmopc_webui import workspace as ws_mod
    base = profile_mod.get("assistant") or profile_mod.auto_match("hi")

    monkeypatch.setattr(CONFIG.engines, "default", "opencode")
    sid, _ = ws_mod.create_session("fresh-any-domain", base, [], None)
    with db_mod.conn() as c:
        row = db_mod.get_session(c, sid)
    assert row["engine"] == "opencode"
    assert row["session_fresh"] == 1
    assert row["claude_session_id"] == ""          # any 域：空串起步，引擎自建 ses_…

    monkeypatch.setattr(CONFIG.engines, "default", "helmopc")
    sid2, _ = ws_mod.create_session("fresh-uuid-domain", base, [], None)
    with db_mod.conn() as c:
        row2 = db_mod.get_session(c, sid2)
    assert row2["engine"] == "helmopc"
    assert uuid_mod.UUID(row2["claude_session_id"]).version == 4   # uuid 域：真 --session-id

    monkeypatch.setattr(CONFIG.engines, "default", "claude")
    sid3, _ = ws_mod.create_session("fresh-bogus-engine", dataclasses.replace(base, engine="nope"), [], None)
    with db_mod.conn() as c:
        row3 = db_mod.get_session(c, sid3)
    assert row3["engine"] == "claude"               # 未知名与 engines.resolve 同口径回落 claude
    assert uuid_mod.UUID(row3["claude_session_id"]).version == 4


def test_create_session_engine_follows_profile_engine(monkeypatch):
    """profile.engine > config 默认（与 _run_turn 的 resolve 口径一致）：角色指定引擎时
    首条消息前 engine 列就是该引擎，而非配置默认。"""
    import dataclasses

    from helmopc_webui import db as db_mod
    from helmopc_webui import profile as profile_mod
    from helmopc_webui import workspace as ws_mod
    monkeypatch.setattr(CONFIG.engines, "default", "claude")
    base = profile_mod.get("assistant") or profile_mod.auto_match("hi")
    sid, _ = ws_mod.create_session("fresh-profile-engine", dataclasses.replace(base, engine="opencode"), [], None)
    with db_mod.conn() as c:
        row = db_mod.get_session(c, sid)
    assert row["engine"] == "opencode"
    assert row["claude_session_id"] == ""


# ------------------------------------------------------------ ⑦ 拦截文案给路标
def test_policy_block_message_points_to_fetch_channel(tmp_path, monkeypatch):
    from helmopc_webui.security import policy as pol
    monkeypatch.setattr(CONFIG.security, "egress_mode", "enforce")
    monkeypatch.setattr(CONFIG.security, "egress_allow", ["open.bigmodel.cn"])
    monkeypatch.chdir(tmp_path)
    d = pol.check_command("curl -s https://not-allowed.example.org/x", source="hook")
    assert d.action == pol.ACTION_BLOCK
    assert "r fetch" in d.reason and "egress_allow" in d.reason


def test_egress_hint_covers_not_listed_domain(monkeypatch):
    from helmopc_webui.integrations import resources as res
    monkeypatch.setattr(CONFIG.security, "egress_mode", "enforce")
    monkeypatch.setattr(CONFIG.security, "egress_allow", ["open.bigmodel.cn"])
    assert "curl 直连" in res._egress_hint("https://open.bigmodel.cn/x")
    h = res._egress_hint("https://example.com/x")
    assert "egress_allow" in h and "enforce" in h
    monkeypatch.setattr(CONFIG.security, "egress_mode", "warn")
    assert res._egress_hint("https://example.com/x") == ""


# ------------------------------------------------------------ ⑧ 远程访问 403 给路标
def test_forbidden_host_response_has_hint():
    """按 IP/域名远程访问（Host 不在白名单）的 403 必须说明加 extra_hosts——
    此前只有 {"error":"forbidden host"}，用户以为服务没起来。"""
    import asyncio

    from helmopc_webui.api.app import host_guard_middleware

    class _Req:
        headers = {"host": "10.0.0.5:18792"}

    async def _call_next(_r):
        raise AssertionError("不应放行")

    resp = asyncio.run(host_guard_middleware(_Req(), _call_next))
    assert resp.status_code == 403
    body = json.loads(resp.body)
    assert body["error"] == "forbidden host"
    assert "extra_hosts" in body["hint"] and "10.0.0.5" in body["hint"]


def test_init_template_mentions_extra_hosts_for_remote(tmp_path):
    from helmopc_webui import init_cmd
    init_cmd.cmd_init(str(tmp_path))
    cfg = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "extra_hosts" in cfg and "forbidden host" in cfg


# ------------------------------------------------------------ ⑨ 未配端点：首条消息必须秒拒并指路
# 2026-12-15 PyPI 0.7.94 净室实证（python:3.12-slim 四版本复验）：init 后没填端点
# 就发消息 → 引擎被指到虚拟网关域 → 网关 503 no upstream credentials → 引擎按 5xx
# 重试 5 次 → 空转 64~80s，气泡里是半行截断的 stderr，没有一个字说去哪配；
# 同机 `loadn-web doctor` 判 PASS（最关键的前提没检查）。
_ENDPOINT_VARS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY",
                  "HELMOPC_PROVIDER", "HELMOPC_BASE_URL", "HELMOPC_API_KEY", "HELMOPC_MODEL")


def _no_endpoint(monkeypatch, tmp_path):
    """端点三来源全空（进程 env / ~/.claude/settings.json / config.yaml engines.helmopc），
    网关开（出厂态）。"""

    from helmopc import model_tiers as mt
    from helmopc_webui.security import egress_proxy

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "lhome"))
    for v in _ENDPOINT_VARS:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(CONFIG.engines.helmopc, "provider", None)
    monkeypatch.setattr(CONFIG.engines.helmopc, "base_url", None)
    monkeypatch.setattr(CONFIG.engines.helmopc, "api_key", None)
    monkeypatch.setattr(CONFIG.security, "egress_proxy_port", 41000)
    monkeypatch.setattr(egress_proxy, "_UPSTREAM", ("", ""))
    mt.reset_cache()
    return home, mt, egress_proxy


def test_endpoint_missing_names_where_to_configure(monkeypatch, tmp_path):
    """endpoint_missing：未配=报缺并指路；config.yaml / fake / ~/.claude settings 任一
    可用即不缺；非 loadn 内核不管；返回文本不夹带密钥。"""
    from pathlib import Path

    from helmopc_webui import model_picker as mp
    home, mt, egress_proxy = _no_endpoint(monkeypatch, tmp_path)
    try:
        why = mp.endpoint_missing("loadn")
        assert why, "未配端点必须报缺"
        assert "未配置模型端点" in why
        assert "engines.helmopc" in why and "helmopc-web init --force" in why
        assert "config.yaml" in why

        # config.yaml 配了端点 → 不缺
        monkeypatch.setattr(CONFIG.engines.helmopc, "base_url", "https://gw.example/api/anthropic")
        monkeypatch.setattr(CONFIG.engines.helmopc, "api_key", "uk77")
        assert mp.endpoint_missing("loadn") is None
        # 密钥可缺：本地无鉴权端点（vLLM/ollama）合法，网关也只认 base
        monkeypatch.setattr(CONFIG.engines.helmopc, "api_key", None)
        assert mp.endpoint_missing("loadn") is None

        # fake provider 不需要端点（测试树/回放通道）
        monkeypatch.setattr(CONFIG.engines.helmopc, "base_url", None)
        monkeypatch.setattr(CONFIG.engines.helmopc, "provider", "fake")
        assert mp.endpoint_missing("loadn") is None

        # 非 loadn 内核不管（claude 走 CLI 自己的登录态，opencode 自带 provider 配置）
        monkeypatch.setattr(CONFIG.engines.helmopc, "provider", None)
        assert mp.endpoint_missing("claude") is None
        assert mp.endpoint_missing("opencode") is None

        # 网关上游来自 ~/.claude/settings.json（复用 Claude CLI 网关配置）→ 不缺
        claude = Path(home) / ".claude"
        claude.mkdir()
        (claude / "settings.json").write_text(json.dumps(
            {"env": {"ANTHROPIC_BASE_URL": "https://gw.example/api/anthropic",
                     "ANTHROPIC_AUTH_TOKEN": "uk77"}}))
        monkeypatch.setattr(egress_proxy, "_UPSTREAM", None)
        assert mp.endpoint_missing("loadn") is None
    finally:
        mt.reset_cache()


async def test_message_fails_fast_when_endpoint_unconfigured(client, monkeypatch, tmp_path):
    """聊天路径 pre-flight：loadn 引擎未配端点 → POST 消息 400 + 指路，库里不留
    半条（无 turn、无 user 消息——前端 alert 后把草稿放回输入框）。"""
    home, mt, egress_proxy = _no_endpoint(monkeypatch, tmp_path)
    try:
        r = await client.post("/api/sessions", json={"title": "未配端点"})
        sid = r.json()["session"]["id"]
        r = await client.patch(f"/api/sessions/{sid}", json={"engine": "helmopc"})
        assert r.status_code == 200
        r = await client.post(f"/api/sessions/{sid}/messages", json={"text": "你好"})
        assert r.status_code == 400, r.text
        det = r.json()["detail"]
        assert "未配置模型端点" in det and "helmopc-web init --force" in det
        d = (await client.get(f"/api/sessions/{sid}")).json()
        assert d["turns"] == [] and d["messages"] == []
    finally:
        mt.reset_cache()


async def test_first_message_at_creation_fails_fast_too(client, monkeypatch, tmp_path):
    """建会话带 first_message 的路径直调 ENGINE.submit（不过 post_message 路由）——
    门必须在 submit 里：默认引擎=loadn 且未配端点 → 建会话 400。"""
    home, mt, egress_proxy = _no_endpoint(monkeypatch, tmp_path)
    monkeypatch.setattr(CONFIG.engines, "default", "helmopc")
    try:
        r = await client.post("/api/sessions", json={"title": "x", "first_message": "hi"})
        assert r.status_code == 400, r.text
        assert "未配置模型端点" in r.json()["detail"]
    finally:
        mt.reset_cache()


def test_doctor_fails_when_endpoint_unconfigured(monkeypatch, tmp_path, capsys):
    """doctor 必须检查「模型端点配了没」——净室实证：没配端点的机器 doctor 判 PASS。"""
    home, mt, egress_proxy = _no_endpoint(monkeypatch, tmp_path)
    monkeypatch.setattr(CONFIG.engines, "default", "helmopc")
    from helmopc_webui.cli import main
    try:
        rc = main(["doctor"])
    finally:
        mt.reset_cache()
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("endpoint:")]
    assert lines and "未配置模型端点" in lines[0] and "helmopc-web init --force" in lines[0], out
    assert "result: FAIL" in out and rc == 1


def test_err_tail_starts_at_line_boundary():
    """引擎 stderr 尾巴：截断后不得以半行开头（净室气泡实证：`exit=1 ernal/v1/messages…`）。"""
    from helmopc_webui.claude_runner import _err_tail

    text = "line one\nline two\n" + ("x" * 400) + "\nlast line\n"
    out = _err_tail(text, 300)
    assert "last line" in out
    assert not out.startswith("x"), "截断后不得以半行（上一行的残片）开头"
    assert _err_tail("short text", 300) == "short text"
    assert _err_tail("", 300) == ""
    # 整段无换行（单行长栈）→ 只能保留残片，不丢信息
    assert _err_tail("y" * 500, 300) == "y" * 300


def test_friendly_turn_error_maps_unconfigured_endpoint(monkeypatch, tmp_path):
    """报错气泡：stderr 尾巴命中「未配端点」特征 → 给人话指路；其它错误不碰。"""
    from helmopc_webui import model_picker as mp
    home, mt, egress_proxy = _no_endpoint(monkeypatch, tmp_path)
    try:
        raw = ('exit=1 ernal/v1/messages "HTTP/1.1 503 no upstream credentials"')
        msg = mp.friendly_turn_error(raw)
        assert msg and "未配置模型端点" in msg and "engines.helmopc" in msg
        assert "no upstream credentials" not in msg, "人话提示不夹带原始网关术语"
        assert mp.friendly_turn_error(
            "loadn: 未配置模型端点（base_url）——运行 loadn setup 交互配置") is not None
        assert mp.friendly_turn_error("exit=1 some other failure") is None
        assert mp.friendly_turn_error("") is None
        # 端点此刻已配好（失败后用户改了配置）→ 仍给通用指路（提示去哪看）
        monkeypatch.setattr(CONFIG.engines.helmopc, "base_url", "https://gw.example/api")
        assert mp.friendly_turn_error(raw) is not None
    finally:
        mt.reset_cache()


# ------------------------------------------------------------ ⑩ serve 日志每行两遍
def _emit_in_subprocess(order: str) -> str:
    """子进程里按指定顺序取 logger（进程内 logging 状态零污染），各发一条再数遍数。"""
    import subprocess
    import sys

    code = (
        "import logging\n"
        "from helmopc_webui.util import get_logger as w\n"
        "from helmopc.util import get_logger as e\n"
        f"{'w' if order == 'webui-first' else 'e'}('helmopc_webui.diag.a')\n"
        f"{'e' if order == 'webui-first' else 'w'}('loadn.diag.b')\n"
        "w('helmopc_webui.diag.c')\n"
        "logging.getLogger('helmopc_webui.diag.a').info('LINE-A')\n"
        "logging.getLogger('loadn.diag.b').info('LINE-B')\n"
        "logging.getLogger('helmopc_webui.diag.c').warning('LINE-C')\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       timeout=60, env={"PATH": "/usr/bin:/bin"})
    return r.stderr


def test_serve_log_lines_emitted_once():
    """净室实证（PyPI 0.7.94 四版本）：`loadn-web serve` 的日志每行都打两遍——
    webui 的 get_logger 给每个模块 logger 各挂一个 StreamHandler，引擎侧 get_logger
    又经 basicConfig 给 root 挂一个，记录先走自己的 handler 再 propagate 到 root。
    修后全进程只有 root 一个 handler，与取 logger 的先后顺序无关。"""
    for order in ("webui-first", "engine-first"):
        err = _emit_in_subprocess(order)
        assert err.count("LINE-A") == 1, (order, err)
        assert err.count("LINE-B") == 1, (order, err)
        assert err.count("LINE-C") == 1, (order, err)
        # 格式不变：时间戳 logger 名 级别 消息
        assert " helmopc_webui.diag.a INFO LINE-A" in err, err


# ------------------------------------------------------------ ⑪ 建号之后的 API 面（README 写了 interactive API docs at /docs）
def _req(path: str):
    from starlette.requests import Request

    return Request({"type": "http", "method": "GET", "path": path, "headers": [],
                    "query_string": b"", "scheme": "http", "server": ("127.0.0.1", 8792),
                    "client": ("127.0.0.1", 1)})


async def test_unauthenticated_docs_401_carries_hint(monkeypatch):
    """净室实证：建号后匿名打开 /docs 只看到 {"error":"unauthorized"}——README 承诺的
    交互文档像坏了。401 体要带路标（登录 / ?token= / 脚本的 Bearer 头）。普通 /api
    的 401 体保持原样（前端按 error 字段判定）。"""
    from helmopc_webui.api import app as app_mod

    monkeypatch.setattr(app_mod, "_in_grace", lambda: False)       # 建号后：无宽限
    monkeypatch.setattr(CONFIG.server, "token", "unit-token-xyz")   # 不依赖服务启动

    async def _noop(_r):
        raise AssertionError("未认证不应放行")

    resp = await app_mod.auth_middleware(_req("/docs"), _noop)
    assert resp.status_code == 401
    body = json.loads(resp.body)
    assert body["error"] == "unauthorized"
    assert "登录" in body["hint"] and "Authorization: Bearer" in body["hint"]
    assert "server_token" in body["hint"]
    resp = await app_mod.auth_middleware(_req("/openapi.json"), _noop)
    assert resp.status_code == 401 and "hint" in json.loads(resp.body)
    resp = await app_mod.auth_middleware(_req("/api/sessions"), _noop)
    assert resp.status_code == 401 and json.loads(resp.body) == {"error": "unauthorized"}


def test_openapi_declares_auth_schemes_and_real_version():
    """净室实证：schema 没有 securitySchemes → Swagger UI 没有 Authorize 按钮，建号后
    「Try it out」全部 401；info.version 硬编码 0.1.0（包是 0.7.x）。"""
    from helmopc import __version__
    from helmopc_webui.api.app import app
    spec = app.openapi()
    ss = spec["components"]["securitySchemes"]
    assert ss["BearerAuth"]["type"] == "http" and ss["BearerAuth"]["scheme"] == "bearer"
    assert ss["LoadnToken"]["in"] == "header" and ss["LoadnToken"]["name"] == "X-Helmopc-Token"
    assert spec["security"] == [{"BearerAuth": []}, {"LoadnToken": []}]
    assert spec["info"]["version"] == __version__
