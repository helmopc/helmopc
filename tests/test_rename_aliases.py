"""改名过渡层（v0.8.0 起 loadn → helmopc；导入名到 v1.0 前不变）对赌。

覆盖四件事：①HELMOPC_* → LOADN_* 别名映射规则与导入即生效；②默认目录回落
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
    from loadn import map_env_aliases
    env = {"HELMOPC_HOME": "/h", "HELMOPC_PROVIDER": "fake", "LOADN_PROVIDER": "keep",
           "PATH": "/bin", "HELMOPC_": "weird", "LOADN_TEAM_GATE": "1"}
    written = map_env_aliases(env)
    assert written == ["LOADN_HOME"]                       # 只写未设的旧名
    assert env["LOADN_HOME"] == "/h"
    assert env["LOADN_PROVIDER"] == "keep"                 # 已显式设置的旧名优先
    assert env["PATH"] == "/bin" and env["HELMOPC_"] == "weird" and "LOADN_" not in env
    assert map_env_aliases(env) == []                      # 幂等


def test_apply_env_aliases_on_import():
    """导入 loadn 即生效：宿主/引擎/子进程统一口径（子进程验证，避开本进程已导入缓存）。"""
    code = ("import os; os.environ['HELMOPC_PROVIDER']='fake'; os.environ['LOADN_X']='1'; "
            "os.environ['HELMOPC_X']='2'; import loadn; "
            "print(os.environ.get('LOADN_PROVIDER'), os.environ.get('LOADN_X'))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       cwd=str(REPO), env={k: v for k, v in os.environ.items()
                                           if not k.startswith(("LOADN_", "HELMOPC_"))})
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["fake", "1"]


def test_loadn_home_env_precedence(tmp_path, monkeypatch):
    from loadn import apply_env_aliases, loadn_home
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "x"))
    monkeypatch.delenv("LOADN_HOME", raising=False)
    apply_env_aliases()
    assert os.environ["LOADN_HOME"] == str(tmp_path / "x")
    assert loadn_home() == tmp_path / "x"


# ---------------------------------------------------------------- ② 默认目录回落
def test_resolve_home_order(tmp_path):
    from loadn import resolve_home
    h = tmp_path
    assert resolve_home({}, h) == h / ".helmopc"                       # 全新安装 → 新名
    (h / ".loadn").mkdir()
    assert resolve_home({}, h) == h / ".loadn"                         # 老装 → 旧名（零影响）
    (h / ".helmopc").mkdir()
    assert resolve_home({}, h) == h / ".helmopc"                       # 新老都在 → 新名
    assert resolve_home({"LOADN_HOME": "/e"}, h) == Path("/e")         # env 最高


def test_resolve_webui_home_order(tmp_path):
    from loadn_webui.config import resolve_webui_home
    h = tmp_path
    assert resolve_webui_home({}, h) == h / ".helmopc-data"
    (h / ".loadn-data").mkdir()
    assert resolve_webui_home({}, h) == h / ".loadn-data"
    (h / ".helmopc-data").mkdir()
    assert resolve_webui_home({}, h) == h / ".helmopc-data"
    assert resolve_webui_home({"LOADN_WEBUI_HOME": "/d"}, h) == Path("/d")


def test_loadn_home_does_not_move_old_data(tmp_path, monkeypatch):
    """老装目录原样保留，不搬家、不建软链（326 个会话的绝对路径写死在 state/脚本里）。"""
    from loadn import loadn_home
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("LOADN_HOME", raising=False)
    (tmp_path / ".loadn" / "sessions").mkdir(parents=True)
    (tmp_path / ".loadn" / "sessions" / "keep").write_text("x", encoding="utf-8")
    p = loadn_home()
    assert p == tmp_path / ".loadn" and not (tmp_path / ".helmopc").exists()
    assert (p / "sessions" / "keep").read_text(encoding="utf-8") == "x"


# ---------------------------------------------------------------- ③ 分发名 / CLI 别名 / URL
def test_pyproject_distribution_and_aliases():
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    proj = data["project"]
    assert proj["name"] == "helmopc"
    scripts = proj["scripts"]
    assert scripts["helmopc"] == scripts["loadn"] == "loadn.cli.main:main"
    assert scripts["helmopc-web"] == scripts["loadn-web"] == "loadn_webui.cli:main"
    assert "formerly loadn" in proj["description"]
    urls = proj["urls"]
    assert urls["Homepage"] == "https://helmopc.com"
    assert all("github.com/helmopc/helmopc" in v for k, v in urls.items() if k != "Homepage")
    assert not any("loadn-ai" in v for v in urls.values())


def test_setuptools_packages_still_import_names():
    """分发名改了，导入名不变（v1.0 前）：包发现仍是 loadn*。"""
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["setuptools"]["packages"]["find"]["include"] == ["loadn*"]


# ---------------------------------------------------------------- ④ 进程判活 / 二进制解析认新名
def test_parent_is_server_accepts_new_name():
    from loadn_webui.claude_runner import _parent_is_server
    p = subprocess.Popen(["bash", "-c", 'exec -a "helmopc-web serve" sleep 30'])
    try:
        time.sleep(0.3)
        assert _parent_is_server(p.pid) is True
    finally:
        p.kill(); p.wait()
    p2 = subprocess.Popen(["sleep", "30"])
    try:
        time.sleep(0.3)
        assert _parent_is_server(p2.pid) is False
    finally:
        p2.kill(); p2.wait()


def test_engine_cmd_fallback_accepts_new_name(monkeypatch):
    """environ 不可读时的 cmdline 启发式：helmopc 子进程不能被判死。"""
    from loadn_webui import claude_runner as cr
    real = Path.read_bytes
    p = subprocess.Popen(["bash", "-c", 'exec -a "/x/helmopc -p -" sleep 30'])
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
    from loadn_webui.engines import loadn as eng
    monkeypatch.delenv("LOADN_ENGINE_BIN", raising=False)
    monkeypatch.setattr(eng.CONFIG.engines.loadn, "bin", None, raising=False)
    monkeypatch.setattr(eng.shutil, "which",
                        lambda n: {"helmopc": "/venv/bin/helmopc", "loadn": "/old/bin/loadn"}.get(n))
    assert eng.LoadnSpec().resolve_bin() == "/venv/bin/helmopc"
    monkeypatch.setattr(eng.shutil, "which", lambda n: {"loadn": "/old/bin/loadn"}.get(n))
    assert eng.LoadnSpec().resolve_bin() == "/old/bin/loadn"          # 旧名兜底仍在


@pytest.mark.parametrize("name", ["helmopc", "helmopc-web", "loadn", "loadn-web"])
def test_console_script_bootstrap_covers_all_aliases(name):
    """release build 的 console-script 自举必须覆盖新旧名（漏了新名＝任意解释器调用形态炸）。"""
    import inspect

    from loadn_webui import ops
    src = inspect.getsource(ops._patch_entry_scripts)
    assert f'"{name}"' in src
