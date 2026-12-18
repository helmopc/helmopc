"""改名过渡层（v0.8.0 起 loadn → helmopc；导入名到 v1.0 前不变）对赌。

覆盖四件事：①HELMOPC_* → HELMOPC_* 别名映射规则与导入即生效；②默认目录回落
（新装 ~/.helmopc、老装仍 ~/.loadn，不搬数据）；③分发名/CLI 别名/URL；④进程判活
与引擎二进制解析认新名——漏了这条，升级窗口里在跑的 turn 会被判死收尸。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- ① 环境变量别名层
def test_map_env_aliases_rules():
    """别名层方向：旧名 LOADN_X → 正式名 HELMOPC_X（新名未设才写）。"""
    from helmopc import map_env_aliases
    env = {"LOADN_HOME": "/h", "LOADN_PROVIDER": "fake", "HELMOPC_PROVIDER": "keep",
           "PATH": "/bin", "LOADN_": "weird", "HELMOPC_TEAM_GATE": "1"}
    written = map_env_aliases(env)
    assert written == ["HELMOPC_HOME"]                       # 只写未设的新名
    assert env["HELMOPC_HOME"] == "/h"
    assert env["HELMOPC_PROVIDER"] == "keep"                 # 已显式设置的新名优先
    assert env["PATH"] == "/bin" and env["LOADN_"] == "weird" and "HELMOPC_" not in env
    assert map_env_aliases(env) == []                        # 幂等


def test_apply_env_aliases_on_import():
    """导入引擎包即生效：老 unit/老脚本带旧名也能跑（子进程验证，避开本进程已导入缓存）。"""
    code = ("import os; os.environ['LOADN_PROVIDER']='fake'; os.environ['HELMOPC_X']='1'; "
            "os.environ['LOADN_X']='2'; import loadn; "
            "print(os.environ.get('HELMOPC_PROVIDER'), os.environ.get('HELMOPC_X'))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       cwd=str(REPO), env={k: v for k, v in os.environ.items()
                                           if not k.startswith(("LOADN_", "HELMOPC_"))})
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["fake", "1"]


def test_home_env_precedence(tmp_path, monkeypatch):
    from helmopc import apply_env_aliases, helmopc_home
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("HELMOPC_HOME", raising=False)
    monkeypatch.setenv("LOADN_HOME", str(tmp_path / "legacy"))
    apply_env_aliases()
    assert os.environ["HELMOPC_HOME"] == str(tmp_path / "legacy")   # 旧名同步成新名
    assert helmopc_home() == tmp_path / "legacy"
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "new"))
    assert helmopc_home() == tmp_path / "new"


def test_resolve_home_order(tmp_path):
    from helmopc import resolve_home
    h = tmp_path
    assert resolve_home({}, h) == h / ".helmopc"                       # 全新安装 → 新名
    assert resolve_home({"LOADN_HOME": "/old"}, h) == Path("/old")     # 旧环境变量仍认
    assert resolve_home({"LOADN_HOME": "/old", "HELMOPC_HOME": "/new"}, h) == Path("/new")
    (h / ".loadn").mkdir()
    assert resolve_home({}, h) == h / ".loadn"                         # 老装：解析到旧目录（调用方建软链）
    (h / ".helmopc").mkdir()
    assert resolve_home({}, h) == h / ".helmopc"                       # 新老都在 → 新名


def test_resolve_webui_home_order(tmp_path):
    from helmopc_webui.config import resolve_webui_home
    h = tmp_path
    assert resolve_webui_home({}, h) == h / ".helmopc-data"
    assert resolve_webui_home({"LOADN_WEBUI_HOME": "/d"}, h) == Path("/d")
    (h / ".loadn-data").mkdir()
    assert resolve_webui_home({}, h) == h / ".loadn-data"
    (h / ".helmopc-data").mkdir()
    assert resolve_webui_home({}, h) == h / ".helmopc-data"


def test_old_data_root_gets_symlink_not_move(tmp_path, monkeypatch):
    """老装只有 ~/.loadn(-data)：数据不搬家，建 新名 → 旧名 软链并走新路径；旧路径照常可用
    （老会话写死的绝对路径零影响）。"""
    from helmopc import helmopc_home
    from helmopc_webui.config import webui_home
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for k in ("HELMOPC_HOME", "LOADN_HOME", "HELMOPC_WEBUI_HOME", "LOADN_WEBUI_HOME"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / ".loadn" / "sessions").mkdir(parents=True)
    (tmp_path / ".loadn" / "sessions" / "keep").write_text("x", encoding="utf-8")
    (tmp_path / ".loadn-data" / "var").mkdir(parents=True)
    (tmp_path / ".loadn-data" / "var" / "keep").write_text("y", encoding="utf-8")
    eng = helmopc_home()
    assert eng == tmp_path / ".helmopc" and eng.is_symlink()
    assert (eng / "sessions" / "keep").read_text(encoding="utf-8") == "x"
    assert (tmp_path / ".loadn" / "sessions" / "keep").exists()           # 旧路径仍有效
    web = webui_home()
    assert web == tmp_path / ".helmopc-data" and web.is_symlink()
    assert (web / "var" / "keep").read_text(encoding="utf-8") == "y"
    assert (tmp_path / ".loadn-data" / "var" / "keep").exists()


def test_pyproject_distribution_and_aliases():
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    proj = data["project"]
    assert proj["name"] == "helmopc"
    scripts = proj["scripts"]
    assert scripts["helmopc"] == scripts["loadn"] == "helmopc.cli.main:main"
    assert scripts["helmopc-web"] == scripts["loadn-web"] == "helmopc_webui.cli:main"
    for alias in ("helm", "opc"):                       # 三别名：helmopc / helm / opc（web 同）
        assert scripts[alias] == "helmopc.cli.main:main"
        assert scripts[f"{alias}-web"] == "helmopc_webui.cli:main"
    assert "formerly loadn" in proj["description"]
    urls = proj["urls"]
    assert urls["Homepage"] == "https://helmopc.com"
    assert all("github.com/helmopc/helmopc" in v for k, v in urls.items() if k != "Homepage")
    assert not any("loadn-ai" in v for v in urls.values())


def test_setuptools_packages_include_new_and_shim():
    """包发现含正式包 helmopc* 与兼容壳 loadn*（v1.0 移除壳）。"""
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["setuptools"]["packages"]["find"]["include"] == ["helmopc*", "loadn*"]   # 正式包 + 兼容壳


# ---------------------------------------------------------------- ④ 进程判活 / 二进制解析认新名
@pytest.mark.parametrize("argv0", ["helmopc-web", "helm-web", "opc-web", "loadn-web", "/opt/x/bin/helmopc-web"])
def test_parent_is_server_accepts_new_names(argv0):
    from helmopc_webui.claude_runner import _parent_is_server
    # 真实 argv[0] + serve 参数（exec -a 会把整个字符串当 argv[0]，这里用 execv 精确控制）
    p = subprocess.Popen([sys.executable, "-c",
                          "import os,sys,then" if False else "import os,sys,time; os.execv(sys.executable, [sys.argv[1], '-c', 'import time; time.sleep(30)', 'serve'])",
                          argv0])
    try:
        time.sleep(0.3)
        assert _parent_is_server(p.pid) is True
    finally:
        p.kill(); p.wait()


def test_serve_detection_is_argv0_based_not_substring():
    """「helm」子串会误中 Kubernetes helm 等无关进程：serve 判定只认 web 别名的 argv[0] 基名。"""
    from helmopc_webui.claude_runner import _is_serve_cmd
    assert _is_serve_cmd(["/usr/bin/helm", "serve"]) is False            # k8s helm 不是我们的服务
    assert _is_serve_cmd(["helm", "serve"]) is False                     # 短别名只给引擎，不是 web 服务
    assert _is_serve_cmd(["/x/helmopc", "serve"]) is True             # 引擎长名带 serve：保守视为在管（不收尸）
    assert _is_serve_cmd(["python", "-m", "helmopc_webui", "serve"]) is True
    assert _is_serve_cmd(["/r/helmopc_webui/__main__.py", "serve"]) is True   # python -m 的进程内 sys.argv 形态
    assert _is_serve_cmd(["/v/bin/opc-web", "serve", "--port", "1"]) is True
    assert _is_serve_cmd([]) is False


def test_engine_cmd_detection_tokens():
    from helmopc_webui.claude_runner import _is_engine_cmd
    assert _is_engine_cmd(["/v/bin/helmopc", "-p", "-"])
    assert _is_engine_cmd(["/v/bin/helm", "-p", "-"])
    assert _is_engine_cmd(["opc", "-p", "-"])
    assert _is_engine_cmd(["python3", "-m", "helmopc", "-p", "-"])      # -m 兜底形态
    assert _is_engine_cmd(["python3", "-m", "helmopc", "-p", "-"])         # 0.8.x 旧模块名
    assert _is_engine_cmd(["claude", "-p"]) and _is_engine_cmd(["opencode", "x"])
    assert not _is_engine_cmd(["helm", "install", "chart"])              # k8s helm 不是引擎
    assert not _is_engine_cmd(["python3", "-m", "http.server"])


def test_engine_cmd_fallback_accepts_new_name(monkeypatch):
    """environ 不可读时的 cmdline 启发式：opc 别名子进程不能被判死。"""
    from helmopc_webui import claude_runner as cr
    real = Path.read_bytes
    p = subprocess.Popen([sys.executable, "-c",
                          "import os,sys; os.execv(sys.executable, ['/x/opc', '-c', 'import time; time.sleep(30)', '-p', '-'])"])
    try:
        time.sleep(0.3)

        def fake(self, *a, **k):              # /proc/<pid>/environ 不可读 → 走 cmdline 启发式
            if str(self).endswith("/environ"):
                raise PermissionError("denied")
            return real(self, *a, **k)
        monkeypatch.setattr(Path, "read_bytes", fake)
        assert cr.pid_alive_for_turn(p.pid, 1) is True
    finally:
        p.kill(); p.wait()


def test_resolve_bin_prefers_new_name(monkeypatch):
    from helmopc_webui.engines import helmopc as eng
    monkeypatch.delenv("HELMOPC_ENGINE_BIN", raising=False)
    monkeypatch.setattr(eng.CONFIG.engines.helmopc, "bin", None, raising=False)
    monkeypatch.setattr(eng.shutil, "which",
                        lambda n: {"helmopc": "/venv/bin/helmopc", "loadn": "/old/bin/loadn"}.get(n))
    assert eng.HelmopcSpec().resolve_bin() == "/venv/bin/helmopc"
    monkeypatch.setattr(eng.shutil, "which", lambda n: {"loadn": "/old/bin/loadn"}.get(n))
    assert eng.HelmopcSpec().resolve_bin() == "/old/bin/loadn"          # 旧名兜底仍在


def test_resolve_bin_never_takes_path_helm_but_takes_venv_sibling(monkeypatch, tmp_path):
    """短别名 helm/opc 可能撞 PATH 上的 Kubernetes helm / 别家 opc：PATH 只认 helmopc 与 loadn；
    同 venv 的兄弟 helm/opc 才认。"""
    from helmopc_webui.engines import helmopc as eng
    monkeypatch.delenv("HELMOPC_ENGINE_BIN", raising=False)
    monkeypatch.setattr(eng.CONFIG.engines.helmopc, "bin", None, raising=False)
    monkeypatch.setattr(eng.shutil, "which", lambda n: {"helm": "/usr/bin/helm", "opc": "/usr/local/bin/opc"}.get(n))
    monkeypatch.setattr(eng.sys, "executable", str(tmp_path / "bin" / "python3"))
    (tmp_path / "bin").mkdir()
    assert eng.HelmopcSpec().resolve_bin() == [eng.sys.executable, "-m", "helmopc"]   # 兄弟都没有 → -m 兜底
    (tmp_path / "bin" / "helm").write_text("#!/bin/sh\n")
    assert eng.HelmopcSpec().resolve_bin() == str(tmp_path / "bin" / "helm")      # 同 venv 兄弟 helm 认
    (tmp_path / "bin" / "loadn").write_text("#!/bin/sh\n")
    assert eng.HelmopcSpec().resolve_bin() == str(tmp_path / "bin" / "loadn")     # helmopc > loadn > helm > opc
    (tmp_path / "bin" / "helmopc").write_text("#!/bin/sh\n")
    assert eng.HelmopcSpec().resolve_bin() == str(tmp_path / "bin" / "helmopc")


@pytest.mark.parametrize("name", ["helmopc", "helmopc-web", "helm", "opc", "helm-web", "opc-web", "loadn", "loadn-web"])
def test_console_script_bootstrap_covers_all_aliases(name):
    """release build 的 console-script 自举必须覆盖新旧名（漏了新名＝任意解释器调用形态炸）。"""
    import inspect

    from helmopc_webui import ops
    src = inspect.getsource(ops._patch_entry_scripts)
    assert f'"{name}"' in src
