"""T2：backup.py 全单测（原 0% 覆盖——数据安全最高风险面）。

- run：关键文件拷贝（0600）/sqlite backup API 一致性/manifest 落盘
  /缺文件跳过不报错；workspace 排除项（node_modules 排、正文留；
  full 档带 node_modules）
- verify：完整备份过；缺 DB/缺 manifest/备份时 errors → rc 1 列问题；
  无备份 rc 1；指定 date 验旧档
- restore：roundtrip（config/db/workspace 全回来+权限）；非 yes 取消
  不动数据
- 保留期清理：>30 天删、新留
- list：名字/大小/档位/错误数
- LB-025 对赌：主库文件名跟随 config 解析（helmopc.db 为主，旧名 loadn.db
  过渡兼容）——夹具不再写死 var/loadn.db（写死旧名正是本缺陷没被拦住的原因）
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from helmopc_webui import backup as bk
from helmopc_webui.config import PATHS


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    """数据根与备份根全隔离（PATHS dict 项 + 模块常量）。"""
    root = tmp_path / "root"
    (root / "var").mkdir(parents=True)
    monkeypatch.setitem(PATHS, "root", root)
    monkeypatch.setattr(bk, "BACKUP_ROOT", tmp_path / "backup")
    return root


def _dbrel(root: Path) -> str:
    """主 DB 相对数据根的路径——跟随 backup 的解析规则（夹具不写死文件名，LB-025）。"""
    return str(bk._db_path(root).relative_to(root))


def _mk_db(path: Path, rows: int = 3) -> None:
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT)")
    conn.executemany("INSERT INTO sessions VALUES (?)",
                     [(f"s-{i}",) for i in range(rows)])
    conn.commit()
    conn.close()


def _seed(root: Path, ws_file: str = "work/a.txt",
          db_name: str | None = None) -> None:
    (root / "config.yaml").write_text("server: {}\n", encoding="utf-8")
    (root / "var" / "server_token").write_text("tok", encoding="utf-8")
    (root / "var" / "vault.enc").write_bytes(b"LDV1xxxx")
    (root / "var" / "audit.db").write_bytes(b"audit")
    # 主库名跟随解析（空数据根 → helmopc.db，v0.9.2 起）；旧名兼容用例显式传 loadn.db
    _mk_db(bk._db_path(root) if db_name is None else root / "var" / db_name,
           rows=3)
    f = root / "workspace" / ws_file
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("data", encoding="utf-8")


# ---------------------------------------------------------------- run
def test_run_copies_critical_and_db(tmp_path, _iso, capsys):
    _seed(_iso)
    assert _dbrel(_iso) == "var/helmopc.db"              # v0.9.2 起的新名
    rc = bk.cmd_backup_run()
    assert rc == 0, capsys.readouterr().err
    dirs = sorted((tmp_path / "backup").iterdir())
    assert len(dirs) == 1
    dst = dirs[0]
    assert (dst / "config.yaml").read_text() == "server: {}\n"
    # 0600 纪律（备份面同凭证面权限）
    for rel in ("var/server_token", "var/vault.enc", "var/audit.db",
                _dbrel(_iso)):
        p = dst / rel
        assert p.exists(), rel
        assert oct(p.stat().st_mode & 0o777) == "0o600", rel
    # DB 经 backup API 复制后可读且行数一致
    conn = sqlite3.connect(f"file:{dst / _dbrel(_iso)}?mode=ro", uri=True)
    n = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    conn.close()
    assert n == 3
    m = json.loads((dst / "manifest.json").read_text())
    assert m["errors"] == [] and m["data_root"].endswith("root")


def test_run_empty_root_no_errors(_iso, capsys):
    """数据根缺文件=跳过（不误报）；manifest 仍落。"""
    rc = bk.cmd_backup_run()
    assert rc == 0
    dirs = sorted(bk.BACKUP_ROOT.iterdir())
    m = json.loads((dirs[0] / "manifest.json").read_text())
    assert m["errors"] == []


def test_run_wal_db_consistency(_iso):
    """WAL 模式下 backup API 拷贝仍一致（不止 file copy 的关键时刻）。"""
    p = bk._db_path(_iso)
    conn = sqlite3.connect(str(p))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE sessions (id TEXT)")
    conn.execute("INSERT INTO sessions VALUES ('w1')")
    conn.execute("INSERT INTO sessions VALUES ('w2')")
    conn.commit()                                        # 已提交但未 checkpoint
    assert bk.cmd_backup_run() == 0
    dst = next(bk.BACKUP_ROOT.iterdir())
    c2 = sqlite3.connect(f"file:{dst / _dbrel(_iso)}?mode=ro", uri=True)
    assert c2.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 2
    c2.close()
    conn.close()


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync 缺席")
def test_workspace_excludes(_iso):
    _seed(_iso)
    nm = _iso / "workspace" / "proj" / "node_modules" / "big.bin"
    nm.parent.mkdir(parents=True)
    nm.write_bytes(b"x" * 100)
    gt = _iso / "workspace" / "proj" / ".git"
    gt.mkdir()
    (gt / "HEAD").write_text("ref", encoding="utf-8")
    assert bk.cmd_backup_run() == 0
    dst = next(bk.BACKUP_ROOT.iterdir())
    assert (dst / "workspace" / "work" / "a.txt").exists()
    assert not (dst / "workspace" / "proj" / "node_modules").exists()
    assert not (dst / "workspace" / "proj" / ".git").exists()
    # full 档：.git/chrome* 等带上（node_modules 恒排——可重建物永不备份）
    assert bk.cmd_backup_run(full_workspace=True) == 0
    dst2 = sorted(bk.BACKUP_ROOT.iterdir())[-1]
    assert dst2 != dst                                     # 同秒也不混目录
    assert (dst2 / "workspace" / "proj" / ".git" / "HEAD").exists()
    assert not (dst2 / "workspace" / "proj" / "node_modules").exists()


def test_run_same_second_new_dir(_iso):
    """备份不可变（T2 bug 修）：同秒重入换名，不混写完成品。"""
    _seed(_iso)
    assert bk.cmd_backup_run() == 0
    assert bk.cmd_backup_run() == 0                        # 同秒第二次
    dirs = sorted(bk.BACKUP_ROOT.iterdir())
    assert len(dirs) == 2                                  # 两个独立目录
    first, second = dirs
    assert first.name != second.name
    # 两次都有完整 manifest（第二次不是半成品）
    for d in dirs:
        assert json.loads((d / "manifest.json").read_text())["errors"] == []


# ---------------------------------------------------------------- list
def test_list(_iso, capsys):
    assert bk.cmd_backup_list() == 0                   # 无根目录
    assert "无备份" in capsys.readouterr().out
    _seed(_iso)
    bk.cmd_backup_run()
    (bk.BACKUP_ROOT / "19990101-000000").mkdir()
    (bk.BACKUP_ROOT / "19990101-000000" / "manifest.json").write_text(
        json.dumps({"full_workspace": True, "errors": ["x"]}), encoding="utf-8")
    assert bk.cmd_backup_list() == 0
    out = capsys.readouterr().out
    assert "full" in out and "select" in out            # 两档都列出


# ---------------------------------------------------------------- verify
def test_verify_ok_recent(_iso, capsys):
    _seed(_iso)
    bk.cmd_backup_run()
    assert bk.cmd_backup_verify() == 0
    assert "完整" in capsys.readouterr().out


def test_verify_problems(_iso, capsys):
    d = bk.BACKUP_ROOT / "20260101-000000"
    d.mkdir(parents=True)
    # 空目录：缺关键文件+缺 DB+缺 manifest
    assert bk.cmd_backup_verify("20260101-000000") == 1
    out = capsys.readouterr().out
    assert "缺" in out and "manifest" in out


def test_verify_manifest_errors_flagged(_iso, capsys):
    d = bk.BACKUP_ROOT / "20260102-000000"
    (d / "var").mkdir(parents=True)
    _mk_db(bk._db_path(d))                               # 跟随解析（→ helmopc.db）
    for rel in ("config.yaml", "var/server_token", "var/vault.enc",
                "var/audit.db"):
        (d / rel).touch()
    (d / "manifest.json").write_text(
        json.dumps({"errors": ["workspace rsync: boom"]}), encoding="utf-8")
    assert bk.cmd_backup_verify("20260102-000000") == 1
    assert "workspace rsync" in capsys.readouterr().out


def test_verify_no_backup(_iso, capsys):
    bk.BACKUP_ROOT.mkdir(parents=True)
    assert bk.cmd_backup_verify() == 1
    assert "无备份" in capsys.readouterr().err


def test_verify_fresh_install_without_optional_critical_files(_iso, capsys):
    """>>> 全新安装（没有 config.yaml / vault.enc）备份后 verify 必须 0：run 把「备份时
    就不存在」的关键文件记进 manifest.absent_files，verify 不再把它们当「缺」。修前
    固定报「缺 config.yaml / 缺 var/vault.enc」——备份本身完整却永远红（e2e 链路
    test_backup_contains_main_db_and_verify_passes 在 LB-025 修好后仍 xfail 即此）。"""
    root = _iso
    (root / "var" / "server_token").write_text("tok", encoding="utf-8")
    (root / "var" / "audit.db").write_bytes(b"audit")
    _mk_db(bk._db_path(root))
    assert bk.cmd_backup_run() == 0
    mf = next(bk.BACKUP_ROOT.iterdir()) / "manifest.json"
    m = json.loads(mf.read_text(encoding="utf-8"))
    assert "config.yaml" in m["absent_files"] and "var/vault.enc" in m["absent_files"], m["absent_files"]
    assert bk.cmd_backup_verify() == 0
    assert "完整" in capsys.readouterr().out


def test_verify_still_flags_real_losses(_iso, capsys):
    """>>> 否定路径：①备份时在、备份件里丢了 → 仍报「缺」；②旧 manifest（没有
    absent_files 键）对缺失文件保持原规则——放行只认 manifest 的记录，不是「缺了就算了」。"""
    _seed(_iso)
    assert bk.cmd_backup_run() == 0
    d = next(bk.BACKUP_ROOT.iterdir())
    (d / "config.yaml").unlink()                        # ① 备份时存在：丢了必须报
    assert bk.cmd_backup_verify() == 1
    assert "缺 config.yaml" in capsys.readouterr().out
    # ② 同一备份件抹掉 absent_files 键、放回 config.yaml、再拿掉 vault.enc → 按旧规则报缺
    mf = d / "manifest.json"
    m = json.loads(mf.read_text(encoding="utf-8"))
    m.pop("absent_files")
    mf.write_text(json.dumps(m), encoding="utf-8")
    (d / "config.yaml").write_text("server: {}\n", encoding="utf-8")
    (d / "var" / "vault.enc").unlink()
    assert bk.cmd_backup_verify() == 1
    out = capsys.readouterr().out
    assert "缺 var/vault.enc" in out and "缺 config.yaml" not in out, out


# ---------------------------------------------------------------- restore
def test_restore_roundtrip(_iso, monkeypatch, capsys):
    _seed(_iso)
    bk.cmd_backup_run()
    src = next(bk.BACKUP_ROOT.iterdir())
    # 改坏数据根：删 db/config，workspace 塞垃圾
    db = bk._db_path(_iso)
    db.unlink()
    (_iso / "config.yaml").unlink()
    junk = _iso / "workspace" / "junk.txt"
    junk.write_text("junk", encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert bk.cmd_backup_restore(src.name) == 0, capsys.readouterr().err
    assert (_iso / "config.yaml").exists()             # 关键文件回来
    assert oct((_iso / "var" / "vault.enc").stat().st_mode & 0o777) == "0o600"
    assert _dbrel(_iso) == "var/helmopc.db"            # 回到原名，不另起一名
    conn = sqlite3.connect(str(db))
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 3
    conn.close()
    assert not junk.exists()                           # --delete 语义（垃圾清）


def test_restore_confirm_refused(_iso, monkeypatch):
    _seed(_iso)
    bk.cmd_backup_run()
    src = next(bk.BACKUP_ROOT.iterdir())
    (_iso / "config.yaml").unlink()
    monkeypatch.setattr("builtins.input", lambda: "no")
    assert bk.cmd_backup_restore(src.name) == 1
    assert not (_iso / "config.yaml").exists()         # 取消=零副作用


def test_restore_missing_date(_iso, capsys):
    assert bk.cmd_backup_restore("20200101-000000") == 1
    assert "不存在" in capsys.readouterr().err


# ---------------------------------------------------------------- 清理
def test_cleanup_old(_iso):
    old = bk.BACKUP_ROOT / "20200101-000000"
    new = bk.BACKUP_ROOT / "20990101-000000"
    for d in (old, new):
        d.mkdir(parents=True)
    # mtime 设为 40 天前（>RETENTION_DAYS）
    old_ts = __import__("time").time() - 40 * 86400
    os.utime(old, (old_ts, old_ts))
    bk._cleanup_old()
    assert not old.exists() and new.exists()


def test_backup_dir_form():
    assert bk._backup_dir("20260101-120000") == bk.BACKUP_ROOT / "20260101-120000"
    assert bk._backup_dir().parent == bk.BACKUP_ROOT


def test_r3_restore_rejects_incomplete_and_locked(monkeypatch, tmp_path, capsys):
    """三轮修（backlog 清）对赌：restore 三守卫——①源缺 manifest（半成品）
    拒；②主库 WAL 非空（服务在跑）拒；③预备份失败中止（当前状态不动）。
    ②的 WAL 文件名跟随解析（LB-025：此前查的是写死的 loadn.db-wal）。"""
    import helmopc_webui.backup as bk
    from helmopc_webui.config import PATHS
    # 隔离数据根与备份根
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setitem(PATHS, "root", root)
    monkeypatch.setattr(bk, "BACKUP_ROOT", tmp_path / "bk")
    # ① 半成品源（无 manifest）
    half = tmp_path / "bk" / "half"
    half.mkdir(parents=True)
    (half / "var").mkdir(parents=True)
    (half / "var" / "loadn.db").write_bytes(b"sqlite-truncated")
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert bk.cmd_backup_restore("half") == 1
    # ② WAL 非空（活库）：主库是 v0.9.2 起的 helmopc.db → 检测须落在 helmopc.db-wal
    (root / "var").mkdir(parents=True, exist_ok=True)
    _mk_db(root / "var" / "helmopc.db", rows=1)
    wal = root / "var" / "helmopc.db-wal"
    assert str(wal) == str(bk._db_path(root)) + "-wal"
    wal.write_bytes(b"x" * 32)
    full = tmp_path / "bk" / "full"
    (full / "var").mkdir(parents=True)
    (full / "var" / "server_token").write_text("restored", encoding="utf-8")
    (full / "manifest.json").write_text("{}")
    assert bk.cmd_backup_restore("full") == 1
    assert "WAL" in capsys.readouterr().err
    # ③ 预备份失败 → 中止（当前状态零改动：full 里的文件不得落到数据根）
    wal.unlink()
    monkeypatch.setattr(bk, "cmd_backup_run", lambda *a, **k: 1)
    assert bk.cmd_backup_restore("full") == 1
    assert not (root / "var" / "server_token").exists(), \
        "失败中止：不得落任何恢复"


# ---------------------------------------------------------------- LB-025 对赌
def test_lb025_helmopc_db_backed_up_verified_and_restored(_iso, monkeypatch,
                                                          capsys):
    """LB-025 对赌（撤修复必红）：数据根主库是 v0.9.2 起的 helmopc.db——备份件
    必须含 var/helmopc.db、verify 通过、restore 把它回滚到 helmopc.db。修复前
    run 见写死的 var/loadn.db 不存在即静默跳过且不计 errors（备份「完整」却不含
    主库）、verify 报「缺主 DB」、restore 不回滚 DB。"""
    _seed(_iso)
    assert not (_iso / "var" / "loadn.db").exists()
    assert bk.cmd_backup_run() == 0, capsys.readouterr().err
    src = next(bk.BACKUP_ROOT.iterdir())
    assert (src / "var" / "helmopc.db").is_file(), "备份件缺主 DB var/helmopc.db"
    assert json.loads((src / "manifest.json").read_text())["errors"] == []
    assert bk.cmd_backup_verify(src.name) == 0, capsys.readouterr().out
    assert "完整" in capsys.readouterr().out
    # 弄坏数据根（清空 sessions）→ restore 后行数回来 = DB 真被回滚
    conn = sqlite3.connect(str(_iso / "var" / "helmopc.db"))
    conn.execute("DELETE FROM sessions")
    conn.commit()
    conn.close()
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert bk.cmd_backup_restore(src.name) == 0, capsys.readouterr().err
    conn = sqlite3.connect(str(_iso / "var" / "helmopc.db"))
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 3, \
        "restore 须回滚到 var/helmopc.db"
    conn.close()
    assert not (_iso / "var" / "loadn.db").exists()     # 不另起一名


def test_legacy_loadn_db_name_still_works(_iso, monkeypatch, capsys):
    """改名过渡兼容（否定路径）：数据根仍是旧名 var/loadn.db（serve 首启改名前 /
    改名失败）——备份取 loadn.db、绝不新建另一名字的库、verify 通过、WAL 活库检测
    看 loadn.db-wal、restore 写回 loadn.db。"""
    _seed(_iso, db_name="loadn.db")
    assert _dbrel(_iso) == "var/loadn.db"
    assert bk.cmd_backup_run() == 0, capsys.readouterr().err
    src = next(bk.BACKUP_ROOT.iterdir())
    assert (src / "var" / "loadn.db").is_file()
    assert not (src / "var" / "helmopc.db").exists()    # 绝不新建另一名字的库
    assert bk.cmd_backup_verify(src.name) == 0, capsys.readouterr().out
    (_iso / "var" / "loadn.db-wal").write_bytes(b"x" * 32)
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert bk.cmd_backup_restore(src.name) == 1
    assert "WAL" in capsys.readouterr().err
    (_iso / "var" / "loadn.db-wal").unlink()
    conn = sqlite3.connect(str(_iso / "var" / "loadn.db"))
    conn.execute("DELETE FROM sessions")
    conn.commit()
    conn.close()
    assert bk.cmd_backup_restore(src.name) == 0, capsys.readouterr().err
    conn = sqlite3.connect(str(_iso / "var" / "loadn.db"))
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 3
    conn.close()
    assert not (_iso / "var" / "helmopc.db").exists()


def test_restore_writes_to_the_name_config_picks(_iso, monkeypatch, capsys):
    """交叉名：备份件是旧名 loadn.db、数据根已迁到 helmopc.db（且已坏）→ 必须写回
    helmopc.db（config 优先选它）。若按备份件的文件名落盘 loadn.db，服务会继续跑在
    没回滚的 helmopc.db 上——恢复静默失效。"""
    _seed(_iso, db_name="loadn.db")
    assert bk.cmd_backup_run() == 0
    src = next(bk.BACKUP_ROOT.iterdir())
    (_iso / "var" / "loadn.db").rename(_iso / "var" / "helmopc.db")   # 首启改名迁移
    conn = sqlite3.connect(str(_iso / "var" / "helmopc.db"))
    conn.execute("DELETE FROM sessions")
    conn.commit()
    conn.close()
    monkeypatch.setattr("builtins.input", lambda: "yes")
    assert bk.cmd_backup_restore(src.name) == 0, capsys.readouterr().err
    conn = sqlite3.connect(str(_iso / "var" / "helmopc.db"))
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 3, \
        "恢复须落到 config 会选中的 helmopc.db"
    conn.close()
    assert not (_iso / "var" / "loadn.db").exists()


def test_r13_refresh_default_assets(tmp_path, monkeypatch):
    """十三轮对赌（生产实证：v0.7.2 执行环境节被数据根 v0.6.x 旧拷贝
    遮蔽）：refresh_default_assets——与历史 release 原版相同的未定制
    拷贝被新版覆盖；用户定制版（与全部历史版不同）原样保留。"""
    import helmopc_webui.ops as ops

    rels = tmp_path / "releases"
    # 历史 release vOld：旧模板；新 release vNew：新模板
    old_dir = rels / "vOld" / "prompts"
    old_dir.mkdir(parents=True)
    (old_dir / "workspace.md.tmpl").write_text("旧模板内容", encoding="utf-8")
    new_root = rels / "vNew"
    (new_root / "prompts").mkdir(parents=True)
    (new_root / "prompts" / "workspace.md.tmpl").write_text(
        "新模板内容+执行环境节", encoding="utf-8")
    # 数据根：一份旧拷贝（未定制）+ 一份定制（与历史都不同）
    data = tmp_path / "data" / "prompts"
    data.mkdir(parents=True)
    (data / "workspace.md.tmpl").write_text("旧模板内容", encoding="utf-8")
    (data / "other.md.tmpl").write_text("用户定制版", encoding="utf-8")
    (rels / "vOld" / "prompts" / "other.md.tmpl").write_text(
        "旧 other", encoding="utf-8")
    import helmopc_webui.config as cfg_mod
    monkeypatch.setattr(ops, "RELEASES_DIR", rels)
    # 真实形态：PATHS 是 dict（首版写成 .root 假对象——测试绿生产炸）
    monkeypatch.setattr(cfg_mod, "PATHS", {"root": tmp_path / "data"})

    n = ops.refresh_default_assets(new_root)
    # 只刷新「新版有同名文件」的未定制拷贝；other 在新版已不存在→不动
    assert n == 1
    assert (data / "workspace.md.tmpl").read_text(
        encoding="utf-8") == "新模板内容+执行环境节"
    assert (data / "other.md.tmpl").read_text(
        encoding="utf-8") == "用户定制版"


def test_engine_home_items_roundtrip(_iso, monkeypatch):
    """数字员工 def / temp_pool.json 在引擎 home（不在数据根内）：备份纳入
    engine-home/、恢复回引擎 home（2026-12-08 审计 #13：此前备份不含）。"""
    import uuid
    eh = bk._engine_home()
    assert eh is not None
    agents = eh / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    marker = agents / f"_bkprobe-{uuid.uuid4().hex[:6]}.md"
    marker.write_text("---\nname: probe\n---\n正文", encoding="utf-8")
    pool = eh / "temp_pool.json"
    old = pool.read_text(encoding="utf-8") if pool.exists() else None
    pool.write_text('{"names": ["probe"]}', encoding="utf-8")
    try:
        _seed(_iso)
        assert bk.cmd_backup_run() == 0
        src = next(bk.BACKUP_ROOT.iterdir())
        assert (src / "engine-home" / "agents" / marker.name).exists()
        assert (src / "engine-home" / "temp_pool.json").exists()
        marker.unlink()
        pool.unlink()
        monkeypatch.setattr("builtins.input", lambda: "yes")
        assert bk.cmd_backup_restore(src.name) == 0
        assert marker.exists(), "恢复后员工 def 应回到引擎 home"
        assert pool.exists() and "probe" in pool.read_text(encoding="utf-8")
    finally:
        marker.unlink(missing_ok=True)
        if old is None:
            pool.unlink(missing_ok=True)
        else:
            pool.write_text(old, encoding="utf-8")


def test_backup_and_restore_without_rsync(_iso, monkeypatch, capsys):
    """2026-12-22 净室实证：干净环境（python:3.12-slim）没有 rsync，`backup run` 在 workspace 段直接
    FileNotFoundError traceback 且留下半截备份目录。没有 rsync 必须降级为纯 Python 拷贝，备份/恢复都完整。"""
    root = _iso
    real_run = bk.subprocess.run

    def no_rsync(args, **kw):                    # 任何 rsync 调用都当「没装」
        if args and args[0] == "rsync":
            raise FileNotFoundError(2, "No such file or directory", "rsync")
        return real_run(args, **kw)
    monkeypatch.setattr(bk.subprocess, "run", no_rsync)
    _seed(root)
    (root / "workspace" / "s1").mkdir(parents=True)
    (root / "workspace" / "s1" / "note.md").write_text("x", encoding="utf-8")
    (root / "workspace" / "s1" / "node_modules").mkdir()
    (root / "workspace" / "s1" / "node_modules" / "junk.js").write_text("j", encoding="utf-8")
    assert bk.cmd_backup_run() == 0
    dirs = sorted(p.name for p in bk.BACKUP_ROOT.iterdir() if p.is_dir())
    dst = bk.BACKUP_ROOT / dirs[-1]
    assert (dst / "manifest.json").exists(), "没有 rsync 也必须写出 manifest（完成品）"
    assert (dst / "workspace" / "s1" / "note.md").exists()
    assert not (dst / "workspace" / "s1" / "node_modules").exists(), "排除项照旧生效"
    assert bk.cmd_backup_verify() == 0
    # 恢复：同样走纯 Python（delete=True 先清目标）
    (root / "workspace" / "s1" / "note.md").unlink()
    (root / "workspace" / "s2").mkdir()
    monkeypatch.setattr("builtins.input", lambda _prompt="": "yes")
    assert bk.cmd_backup_restore(dst.name) == 0
    assert (root / "workspace" / "s1" / "note.md").exists()
    assert not (root / "workspace" / "s2").exists(), "--delete 语义：目标里多出的目录要清掉"


def test_backup_root_default_is_data_root_unless_legacy_dir_exists(monkeypatch, tmp_path):
    """2026-12-22 净室实证：BACKUP_ROOT 默认值写死成维护机的 /mnt/sata1/loadn-backup——用户机器上不存在，
    非 root PermissionError、root 悄悄建到根目录；文档写的却是 <数据根>/var/backups。"""
    from helmopc_webui.config import PATHS
    monkeypatch.delenv("HELMOPC_BACKUP_ROOT", raising=False)
    monkeypatch.setitem(PATHS, "root", tmp_path / "root")
    legacy = tmp_path / "legacy"
    monkeypatch.setattr(bk, "_LEGACY_BACKUP_ROOT", legacy)
    assert bk._default_backup_root() == tmp_path / "root" / "var" / "backups", "默认落数据根 var/backups（与文档一致）"
    legacy.mkdir()
    assert bk._default_backup_root() == legacy, "老部署的异盘目录已存在则沿用（生产不改配置不变行为）"
    monkeypatch.setenv("HELMOPC_BACKUP_ROOT", str(tmp_path / "elsewhere"))
    assert bk._default_backup_root() == tmp_path / "elsewhere", "环境变量优先"
