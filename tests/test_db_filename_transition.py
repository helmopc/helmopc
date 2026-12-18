"""改名过渡（v0.9.2）：DB 文件名只在 serve 首启改、任何进程都打开既有库；兼容壳支持 `python -m`。

v0.9.1 生产迁移升级实证（2026-12-18）：①upgrade CLI 以 root 按新名打开连接建出带 schema 的空
helmopc.db，首启改名被「已有数据的库」判定挡住（属主 root 也覆盖不了）；②生产 unit 的
`python -m loadn_webui serve` 撞 _AliasLoader 无 get_code 直接崩。"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _mk_db(p: Path, n_sessions: int) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p)
    c.execute("create table if not exists sessions(id integer primary key, title text)")
    c.executemany("insert into sessions(title) values (?)", [(f"s{i}",) for i in range(n_sessions)])
    c.commit()
    c.close()


def _sessions(p: Path) -> int:
    with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
        return c.execute("select count(*) from sessions").fetchone()[0]


def _run(argv_mock: str, home: Path) -> subprocess.CompletedProcess:
    """子进程：独立数据根 + 指定 argv（模拟 CLI / serve 启动），跑 ensure_dirs 后打印 PATHS["db"]。"""
    code = (
        "import sys; from pathlib import Path; sys.argv = ['helmopc-web', " + argv_mock + "];"
        "from helmopc_webui import config; config.ensure_dirs(); print('DBNAME=' + config.PATHS['db'].name)"
    )
    env = {"HELMOPC_WEBUI_HOME": str(home), "HOME": str(home), "PATH": os.environ.get("PATH", ""),
           "HELMOPC_PROVIDER": "fake"}
    return subprocess.run([sys.executable, "-c", code], cwd=home, env=env, capture_output=True, text=True, timeout=120)


def test_cli_process_opens_existing_db_and_never_renames(tmp_path):
    _mk_db(tmp_path / "var" / "loadn.db", 3)
    r = _run("'upgrade'", tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    assert "DBNAME=loadn.db" in r.stdout
    assert not (tmp_path / "var" / "helmopc.db").exists(), "CLI 不得新建另一名字的空库"
    assert _sessions(tmp_path / "var" / "loadn.db") == 3


def test_serve_start_renames_old_db(tmp_path):
    _mk_db(tmp_path / "var" / "loadn.db", 3)
    r = _run("'serve'", tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    assert "DBNAME=helmopc.db" in r.stdout
    assert not (tmp_path / "var" / "loadn.db").exists()
    assert _sessions(tmp_path / "var" / "helmopc.db") == 3


def test_serve_start_overwrites_fresh_empty_db(tmp_path):
    """被早起的命令误建出「有 schema、0 sessions」的新库：serve 首启用旧库覆盖它。"""
    _mk_db(tmp_path / "var" / "loadn.db", 3)
    _mk_db(tmp_path / "var" / "helmopc.db", 0)
    r = _run("'serve'", tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    assert "DBNAME=helmopc.db" in r.stdout
    assert _sessions(tmp_path / "var" / "helmopc.db") == 3
    assert not (tmp_path / "var" / "loadn.db").exists()


def test_serve_keeps_new_db_when_it_has_data(tmp_path):
    _mk_db(tmp_path / "var" / "loadn.db", 3)
    _mk_db(tmp_path / "var" / "helmopc.db", 2)
    r = _run("'serve'", tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    assert _sessions(tmp_path / "var" / "helmopc.db") == 2, "有数据的新库不被旧库覆盖"
    assert (tmp_path / "var" / "loadn.db").exists()


def test_fresh_install_uses_new_name(tmp_path):
    r = _run("'serve'", tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    assert "DBNAME=helmopc.db" in r.stdout


def test_is_fresh_empty_db_counts_sessions(tmp_path):
    from helmopc_webui import config
    p = tmp_path / "x.db"
    _mk_db(p, 0)
    assert config._is_fresh_empty_db(p) is True
    _mk_db(p, 1)
    assert config._is_fresh_empty_db(p) is False


def test_is_serve_cmd_accepts_compat_module():
    from helmopc_webui.claude_runner import _is_serve_cmd
    assert _is_serve_cmd(["python", "-m", "loadn_webui", "serve"]) is True
    assert _is_serve_cmd(["python", "-m", "helmopc_webui", "serve"]) is True
    assert _is_serve_cmd(["/x/.venv/bin/loadn-web", "serve"]) is True
    assert _is_serve_cmd(["python", "-m", "loadn_webui", "doctor"]) is False


def test_python_m_compat_shells_execute(tmp_path):
    """`python -m loadn` / `python -m loadn_webui` 走 runpy：兼容壳 loader 必须有 get_code/get_filename。"""
    env = {"HOME": str(tmp_path), "PATH": os.environ.get("PATH", ""), "HELMOPC_PROVIDER": "fake",
           "HELMOPC_WEBUI_HOME": str(tmp_path / "data")}
    r = subprocess.run([sys.executable, "-m", "loadn", "--version"], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "HelmOPC" in r.stdout, (r.stdout, r.stderr[-400:])
    assert "engine: helmopc" in r.stdout
    r2 = subprocess.run([sys.executable, "-m", "loadn_webui", "--help"], cwd=tmp_path, env=env,
                        capture_output=True, text=True, timeout=120)
    assert r2.returncode == 0, r2.stderr[-400:]
    assert "get_code" not in r2.stderr and "AttributeError" not in r2.stderr


def _real_m_argv(subcmd: str, tmp_path: Path) -> list[str]:
    """用真解释器跑 `python -m helmopc_webui <subcmd>`（桩包只打印 sys.argv）钉住进程内 argv 形态：
    解释器吃掉 -m 与模块名，argv[0] 是包内 __main__.py 的路径——生产 unit 正是这个形态。"""
    import json
    stub = tmp_path / "helmopc_webui"
    stub.mkdir(exist_ok=True)
    (stub / "__main__.py").write_text("import json, sys; print('STUB=' + json.dumps(sys.argv))\n")
    env = {"HOME": str(tmp_path), "PATH": os.environ.get("PATH", ""), "HELMOPC_WEBUI_HOME": str(tmp_path / "data")}
    r = subprocess.run([sys.executable, "-m", "helmopc_webui", subcmd], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    line = [l for l in r.stdout.splitlines() if l.startswith("STUB=")]
    assert line, "桩包未执行（-m 解析到了真包？）" + r.stdout[-200:] + r.stderr[-200:]
    argv = json.loads(line[0][5:])
    assert argv[0].endswith(os.path.join("helmopc_webui", "__main__.py")) and argv[1:] == [subcmd]
    assert "-m" not in argv, "解释器不会把 -m 留在 sys.argv 里"
    return argv


def test_serve_detection_accepts_real_python_m_argv(tmp_path, monkeypatch):
    """v0.9.2 生产实证：unit 的 `python -m helmopc_webui serve` 下 _invoked_as_serve 判 False
    （只认 "-m pkg" 字面），DB 改名永不触发。真实形态来自真解释器，不手造。"""
    from helmopc_webui import config
    from helmopc_webui.claude_runner import _is_serve_cmd
    argv = _real_m_argv("serve", tmp_path)
    assert config._argv_is_serve(argv) is True
    assert _is_serve_cmd(argv) is True                     # 进程内 sys.argv 形态（/proc cmdline 形态另有用例）
    monkeypatch.setattr(sys, "argv", argv)
    assert config._invoked_as_serve() is True
    notserve = _real_m_argv("doctor", tmp_path)
    assert config._argv_is_serve(notserve) is False
    assert _is_serve_cmd(notserve) is False
    assert config._argv_is_serve(["/x/otherpkg/__main__.py", "serve"]) is False   # 别的包的 __main__ 不是我们
    assert _is_serve_cmd(["/x/otherpkg/__main__.py", "serve"]) is False


def test_serve_start_renames_under_real_python_m_argv(tmp_path):
    """真实 -m 形态下 ensure_dirs 改名，且改名后同进程连接走新库、不再冒出 loadn.db。"""
    _mk_db(tmp_path / "var" / "loadn.db", 3)
    main_py = str(tmp_path / "helmopc_webui" / "__main__.py")
    code = (
        "import sys, sqlite3; sys.argv = " + repr([main_py, "serve"]) + ";"
        "from helmopc_webui import config; config.ensure_dirs();"
        "print('DBNAME=' + config.PATHS['db'].name);"
        "c = sqlite3.connect(config.PATHS['db']); print('N=' + str(c.execute('select count(*) from sessions').fetchone()[0])); c.close()"
    )
    env = {"HELMOPC_WEBUI_HOME": str(tmp_path), "HOME": str(tmp_path), "PATH": os.environ.get("PATH", ""),
           "HELMOPC_PROVIDER": "fake"}
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-400:]
    assert "DBNAME=helmopc.db" in r.stdout and "N=3" in r.stdout, r.stdout
    assert (tmp_path / "var" / "helmopc.db").exists()
    assert not (tmp_path / "var" / "loadn.db").exists(), "改名后不得再冒出旧名库"
