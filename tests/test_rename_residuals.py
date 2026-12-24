"""改名残余清扫守卫（v0.9.24，用户 12-25「为什么还有 loadn 的影子」）。

v0.9.0 深度改名保留了**设计内**的兼容层（`loadn`/`loadn_webui` 兼容壳、bin 别名 loadn/loadn-web/wd、
`LOADN_*` 环境变量别名、`~/.loadn-data` 软链、release/loadn-ops 别名包装——v1.0 移除）；本文件守的是
**不该留**的那类：用户可见文案与平台注入命令里的旧名（曾实证：`systemctl restart loadn` 照做报 unit
不存在、`--engine` 帮助写 loadn、注入 MCP server 写死 `loadn-web` 启动命令——别名一撤就断）。
撤掉任一清扫 → 对应断言红。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = [p for p in (ROOT / "helmopc_webui").rglob("*.py") if "__pycache__" not in p.parts]
SRC += [p for p in (ROOT / "helmopc").rglob("*.py") if "__pycache__" not in p.parts]
SRC += list((ROOT / "helmopc_webui" / "prompts").glob("*.tmpl"))


def _user_facing_lines(path: Path):
    """只取用户可见面：print(...) / help= / 日志 / 异常文案 / 模板正文；注释与 docstring 不算。"""
    out = []
    if path.suffix == ".tmpl":
        return [(i, l) for i, l in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if l.strip()]
    in_doc = False
    for i, l in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = l.strip()
        if s.count('"""') % 2 == 1:
            in_doc = not in_doc
            continue
        if in_doc or s.startswith("#") or not s:
            continue
        if re.search(r"\bprint\(|help=|log\.(warning|error|info|exception)\(|_log\(|HTTPException\(|ValueError\(|ToolError\(", s):
            out.append((i, s))
    return out


def test_no_old_service_name_in_user_facing_text():
    """systemctl restart/stop/start loadn：unit 早已是 helmopc.service。"""
    bad = []
    for p in SRC:
        for i, s in _user_facing_lines(p):
            if re.search(r"systemctl (restart|stop|start|status) loadn\b", s):
                bad.append(f"{p.relative_to(ROOT)}:{i}: {s[:90]}")
    assert not bad, bad


def test_platform_injected_mcp_uses_official_bin():
    """平台注入的 MCP server（codemode/browser/lsp）启动命令用正式名 helmopc-web，不靠 bin 别名。"""
    ws = (ROOT / "helmopc_webui" / "workspace.py").read_text(encoding="utf-8")
    # 注入形态是 `Path(sys.executable).parent / "<bin>"`——不得再写旧名；_mcp_lock_hash 里按 legacy 换名算哈希的 with_name("loadn-web") 不算
    assert '/ "loadn-web"' not in ws, "注入命令写死了旧名 loadn-web"
    assert ws.count('/ "helmopc-web"') == 3, ws.count('/ "helmopc-web"')


def test_engine_help_and_hints_say_helmopc():
    """--engine 帮助 / 未配端点指路 / init 提示：正式名，旧名只以「别名」身份出现。"""
    cli = (ROOT / "helmopc_webui" / "cli.py").read_text(encoding="utf-8")
    assert "claude/helmopc/opencode" in cli and "claude/loadn/opencode" not in cli
    mp = (ROOT / "helmopc_webui" / "model_picker.py").read_text(encoding="utf-8")
    assert "helmopc-web init --force" in mp and "loadn-web init" not in mp
    assert "helmopc 引擎不知道" in mp and "loadn 引擎不知道" not in mp
    init = (ROOT / "helmopc_webui" / "init_cmd.py").read_text(encoding="utf-8")
    assert "helmopc-web init --force" in init and "loadn-web init" not in init
    backup = (ROOT / "helmopc_webui" / "backup.py").read_text(encoding="utf-8")
    assert "systemctl stop helmopc" in backup and "stop loadn" not in backup


def test_auth_sync_prefers_official_bin_then_alias(monkeypatch, tmp_path):
    """引擎 auth 同步 vault：正式名 helmopc-web 优先，别名 loadn-web 兜底（同 venv 目录也找）。"""
    import shutil as _sh

    from helmopc.cli import auth as A
    monkeypatch.setattr(_sh, "which", lambda name: None)
    monkeypatch.setattr(A.sys, "executable", str(tmp_path / "python"))
    assert A._loadn_web_bin() is None
    (tmp_path / "loadn-web").write_text("#!/bin/sh\n")
    assert A._loadn_web_bin() == str(tmp_path / "loadn-web")          # 只有别名 → 兜底
    (tmp_path / "helmopc-web").write_text("#!/bin/sh\n")
    assert A._loadn_web_bin() == str(tmp_path / "helmopc-web")       # 正式名优先


def test_mcp_lock_hash_treats_alias_to_official_as_unchanged():
    """.mcp-lock.json：注入命令从别名 loadn-web 换成正式名 helmopc-web 时，旧锁按 legacy 哈希识别为
    「同一程序」——不触发 rug pull 告警/审计（376 个存量会话重物化时的假阳性）。"""
    from helmopc_webui import workspace as ws_mod
    old = {"command": "/opt/x/.venv/bin/loadn-web", "args": ["_browser-mcp"]}
    new = {"command": "/opt/x/.venv/bin/helmopc-web", "args": ["_browser-mcp"]}
    assert ws_mod._mcp_lock_hash(old) == ws_mod._mcp_lock_hash(new, legacy=True)
    assert ws_mod._mcp_lock_hash(old) != ws_mod._mcp_lock_hash(new)
    tampered = {"command": "/opt/x/.venv/bin/helmopc-web", "args": ["_browser-mcp", "--evil"]}
    assert ws_mod._mcp_lock_hash(tampered, legacy=True) != ws_mod._mcp_lock_hash(old)   # 真 rug pull 仍报警
