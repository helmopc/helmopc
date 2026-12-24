"""数据备份系统（R8）：定时+手动备份，异盘存储，恢复验证。

备份目标（<数据根>/var/backups/<date>/；环境变量 HELMOPC_BACKUP_ROOT 可指到异物理盘——NVMe 坏不丢）：
  config.yaml        配置（小，每次必备）
  var/helmopc.db     主 DB（201M，sqlite3 backup API 保证一致性；文件名按 config 规则
                     解析——helmopc.db > 旧名 loadn.db > helmopc.db）
  var/vault.enc      凭证库（小，加密）
  var/.vault_key     vault 密钥（小，0600）
  var/server_token   API token（小）
  var/audit.db       审计账本（小）
  var/audit_heads/   审计锚点（小）
  engine-home/       数字员工 agent def + temp_pool.json（引擎 home，不在数据根内）
  workspace/         会话数据（选择性：排除 node_modules/.venv/.snapshots/
                                chrome*/.git 等可重建内容）

命令：
  helmopc-web backup run [--full-workspace]   手动备份
  helmopc-web backup verify                   验证最近备份完整性
  helmopc-web backup list                     列出备份
  helmopc-web backup restore <date>           恢复（谨慎——会覆盖数据根）
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from .config import PATHS, _resolve_db_path

# 老部署的异盘备份目录（维护机/生产原本就落这里）。**只在它已存在时沿用**：
# 2026-12-22 净室实证——默认值写死成 /mnt/sata1/loadn-backup，用户机器上该路径不存在：
# 非 root 直接 PermissionError、root 悄悄在根目录建目录；而文档写的是「落 <数据根>/var/backups/<日期>/」。
_LEGACY_BACKUP_ROOT = Path("/mnt/sata1/loadn-backup")


def _default_backup_root() -> Path:
    """备份根：环境变量 HELMOPC_BACKUP_ROOT 优先 → 老部署的异盘目录已存在则沿用 → 数据根 var/backups。"""
    env = os.environ.get("HELMOPC_BACKUP_ROOT")
    if env:
        return Path(env)
    if _LEGACY_BACKUP_ROOT.is_dir():
        return _LEGACY_BACKUP_ROOT
    return PATHS["root"] / "var" / "backups"


BACKUP_ROOT = _default_backup_root()

# 每次必备的小文件（快速，秒级）
CRITICAL_FILES = [
    "config.yaml",
    "var/server_token",
    "var/vault.enc",
    "var/.vault_key",
    "var/audit.db",
]

# 主 DB 用 backup API（WAL 安全）。文件名不写死：按 config 的解析规则（helmopc.db > 旧名
# loadn.db > helmopc.db）对所在目录解析。LB-025：此前写死 var/loadn.db，库自 v0.9.2 改名后
# run 见 db_src 不存在即静默跳过且不计 errors——备份「完整」却不含主库、verify 报「缺主
# DB」、restore 不回滚 DB、WAL 活库检测查的是不存在的 loadn.db-wal。run / verify / restore /
# WAL 检测四处同源走 _db_path()；显式传 root 而不用 PATHS["db"]：备份/恢复的数据根可能
# 不是本进程的那一个（独立数据根、测试夹具、备份目录本身）。


def _db_path(root: Path) -> Path:
    """`root`（数据根，或备份目录）下主 DB 的实际路径——规则本体只在 config._resolve_db_path。"""
    return _resolve_db_path(root)

# 引擎 home（$HELMOPC_HOME / ~/.loadn）侧的数字员工数据——不在数据根内，单独纳入
ENGINE_HOME_ITEMS = ("agents", "temp_pool.json")


def _engine_home() -> Path | None:
    """引擎 home（与 org._loadn_home 同源）；解析失败=跳过不阻断备份。"""
    try:
        from . import org as _org
        return _org._loadn_home()
    except Exception:  # noqa: BLE001
        return None

# workspace 排除项（可重建/可再生/体积大不可替代价值低）
WORKSPACE_EXCLUDES = [
    "node_modules", ".venv", ".snapshots", ".git",
    "chrome_profile", ".cache", "__pycache__",
    ".benchmarks", "*.egg-info", ".pytest_cache",
]

# 保留天数
RETENTION_DAYS = 30


def _backup_dir(date: str | None = None) -> Path:
    d = date or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return BACKUP_ROOT / d


def _sync_tree(src: Path, dst: Path, excludes: list[str], *, delete: bool = False) -> tuple[bool, str]:
    """目录树同步：有 rsync 用 rsync（保权限/符号链接/增量），没有就走纯 Python 拷贝。

    2026-12-22 净室实证：python:3.12-slim 这类干净环境没有 rsync，`backup run` 在 workspace 段直接
    `FileNotFoundError: 'rsync'` traceback，留下没有 manifest 的半截备份目录（verify 报「缺 manifest」）。
    rsync 不是 Python 包能带的依赖——降级为纯 Python（慢但可用），返回 (ok, 错误尾)。"""
    try:
        args = ["rsync", "-a"] + (["--delete"] if delete else [])
        for exc in excludes:
            args.append(f"--exclude={exc}")
        args += [str(src) + "/", str(dst) + "/"]
        r = subprocess.run(args, capture_output=True, text=True, timeout=3600)
        return r.returncode == 0, (r.stderr or "")[-200:]
    except FileNotFoundError:
        pass
    try:
        if delete and dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(*excludes))
        return True, ""
    except OSError as e:
        return False, str(e)[-200:]


def cmd_backup_run(full_workspace: bool = False) -> int:
    """执行备份（手动或 cron 调用）。"""
    base = _backup_dir()
    # 备份不可变纪律（T2 修）：同秒重入不得混写已有目录——restore 的
    # 「先备份当前状态」若撞上恢复源同秒目录，会把当前（可能已损坏的）
    # workspace rsync 进恢复源，恢复等于没恢复。已含 manifest=完成品，换名。
    dst = base
    for i in range(1, 100):
        if not (dst / "manifest.json").exists():
            break
        dst = base.with_name(base.name + f"-{i}")
    dst.mkdir(parents=True, exist_ok=True)
    data_root = PATHS["root"]
    errors = []

    # 1) 关键小文件（直接拷贝）
    print("[1/3] 关键文件（config/token/vault/audit）")
    absent: list[str] = []                     # 备份时就不存在的（全新安装可能没有 config.yaml / vault.enc）
    for rel in CRITICAL_FILES:
        src = data_root / rel
        if not src.exists():
            absent.append(rel)
            continue
        dst_f = dst / rel
        dst_f.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src, dst_f)
            os.chmod(dst_f, 0o600)
        except OSError as e:
            errors.append(f"{rel}: {e}")

    # 2) 主 DB（backup API 保证一致性）
    print("[2/3] 主 DB（sqlite3 backup API）")
    db_src = _db_path(data_root)
    db_dst = dst / "var" / db_src.name
    if db_src.exists():
        db_dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            src_conn = sqlite3.connect(str(db_src), timeout=30)
            dst_conn = sqlite3.connect(str(db_dst))
            with dst_conn:
                src_conn.backup(dst_conn)
            src_conn.close()
            dst_conn.close()
            os.chmod(db_dst, 0o600)
            size_mb = db_dst.stat().st_size >> 20
            print(f"  → {db_dst}（{size_mb}MB）")
        except sqlite3.Error as e:
            errors.append(f"db: {e}")

    # 3) 审计锚点目录
    heads_src = data_root / "var" / "audit_heads"
    if heads_src.exists():
        heads_dst = dst / "var" / "audit_heads"
        if not heads_dst.exists():
            shutil.copytree(heads_src, heads_dst)

    # 3b) 引擎 home 侧的数字员工数据（agents/*.md 员工 def + temp_pool.json
    #     临时工池）：不在 HELMOPC_WEBUI_HOME 内，此前备份不含（2026-12-08 审计 #13）
    eh = _engine_home()
    if eh is not None:
        for rel in ENGINE_HOME_ITEMS:
            src = eh / rel
            try:
                if src.is_dir():
                    shutil.copytree(src, dst / "engine-home" / rel,
                                    dirs_exist_ok=True)
                elif src.is_file():
                    (dst / "engine-home" / rel).parent.mkdir(
                        parents=True, exist_ok=True)
                    shutil.copy2(src, dst / "engine-home" / rel)
            except OSError as e:
                errors.append(f"engine-home/{rel}: {e}")

    # 4) workspace（选择性）
    print("[3/3] workspace（排除可重建目录）")
    ws_src = data_root / "workspace"
    if ws_src.exists():
        ws_dst = dst / "workspace"
        excludes = WORKSPACE_EXCLUDES if not full_workspace else [
            "node_modules", ".venv", ".snapshots"]
        ok_ws, err_ws = _sync_tree(ws_src, ws_dst, excludes)
        if not ok_ws:
            errors.append(f"workspace 同步: {err_ws}")

    # manifest
    manifest = {
        "timestamp": datetime.now(UTC).isoformat(),
        "data_root": str(data_root),
        "full_workspace": full_workspace,
        "errors": errors,
        "absent_files": absent,          # 备份时就不存在的关键文件：verify 据此不把它们当「缺」
    }
    (dst / "manifest.json").write_text(json.dumps(manifest, indent=2))

    if errors:
        print(f"✗ 备份完成但有问题：{errors}", file=sys.stderr)
        return 1
    print(f"✓ 备份完成 → {dst}")

    # 5) 清理过期备份
    _cleanup_old()
    return 0


def cmd_backup_list() -> int:
    """列出所有备份。"""
    if not BACKUP_ROOT.exists():
        print("（无备份目录）")
        return 0
    print(f"{'备份':24s} {'大小':8s} {'workspace':10s} {'错误':4s}")
    for d in sorted(BACKUP_ROOT.iterdir(), reverse=True):
        if not d.is_dir():
            continue
        manifest = d / "manifest.json"
        full = False
        errs = 0
        if manifest.exists():
            try:
                m = json.loads(manifest.read_text())
                full = m.get("full_workspace", False)
                errs = len(m.get("errors", []))
            except (OSError, json.JSONDecodeError):
                errs = -1
        size = sum(f.stat().st_size for f in d.rglob("*")
                   if f.is_file())
        size_str = f"{size >> 30}G" if size > (1 << 30) else f"{size >> 20}M"
        print(f"{d.name:24s} {size_str:8s} {'full' if full else 'select':10s}"
              f" {errs:4d}")
    return 0


def cmd_backup_verify(date: str | None = None) -> int:
    """验证备份完整性：关键文件存在+DB 可打开+manifest 可读。"""
    if date:
        dirs = [BACKUP_ROOT / date] if (BACKUP_ROOT / date).exists() else []
    else:
        dirs = sorted(
            [d for d in BACKUP_ROOT.iterdir() if d.is_dir()],
            reverse=True)[:1]

    if not dirs:
        print("✗ 无备份可验证", file=sys.stderr)
        return 1

    d = dirs[0]
    problems = []

    # 备份时就不存在的关键文件（run 记在 manifest.absent_files）不算「缺」：全新安装没有
    # config.yaml / vault.enc 时，备份本身完整，verify 却固定报「缺 config.yaml / 缺
    # var/vault.enc」（LB-025 同类的假警报，2026-12-19 e2e 链路实证）。旧 manifest 没有这个键
    # → 按原规则；manifest 损坏在下面单独报。
    absent_then: set[str] = set()
    mf0 = d / "manifest.json"
    if mf0.exists():
        try:
            absent_then = set(json.loads(mf0.read_text()).get("absent_files") or [])
        except (OSError, json.JSONDecodeError):
            absent_then = set()

    # 关键文件
    for rel in CRITICAL_FILES:
        f = d / rel
        if not f.exists():
            # vault_key 可选
            if rel == "var/.vault_key" or rel in absent_then:
                continue
            problems.append(f"缺 {rel}")

    # DB 可打开
    db = _db_path(d)                  # 旧名 loadn.db 的历史备份同样可验
    if db.exists():
        try:
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            conn.execute("SELECT COUNT(*) FROM sessions").fetchone()
            conn.close()
        except sqlite3.Error as e:
            problems.append(f"DB 不可读: {e}")
    else:
        problems.append("缺主 DB")

    # manifest
    mf = d / "manifest.json"
    if not mf.exists():
        problems.append("缺 manifest")
    else:
        try:
            m = json.loads(mf.read_text())
            if m.get("errors"):
                problems.append(f"备份时有错误: {m['errors'][:2]}")
        except (OSError, json.JSONDecodeError):
            problems.append("manifest 损坏")

    if problems:
        print(f"✗ 备份 {d.name} 有问题：")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"✓ 备份 {d.name} 完整（关键文件+DB+manifest 均 OK）")
    return 0


def cmd_backup_restore(date: str) -> int:
    """恢复备份到数据根（危险操作——覆盖现有数据）。"""
    src = BACKUP_ROOT / date
    if not src.exists():
        print(f"✗ 备份 {date} 不存在", file=sys.stderr)
        return 1
    data_root = PATHS["root"]

    print(f"⚠️  即将从 {src} 恢复到 {data_root}——现有数据将被覆盖！")
    print("建议先手动备份当前状态。确认请输入 yes：")
    confirm = input().strip()
    if confirm != "yes":
        print("取消")
        return 1

    # 三轮修（backlog 清）：restore 源必须是**完成品**（有 manifest=备份
    # 全部落盘）——半成品目录（备份中途被杀留下的）可能是截断 DB，直接
    # 覆盖生产=数据损坏
    if not (src / "manifest.json").exists():
        print(f"✗ 备份 {date} 不是完成品（缺 manifest.json——备份中断的"
              "半成品不可恢复）", file=sys.stderr)
        return 1

    # 活库检测：主 DB 有活跃 WAL 且服务可能在跑——覆盖 live WAL 库会二次
    # 损坏（checkpoint 与 copy 竞争）。检测到即要求先停服务
    wal = Path(str(_db_path(data_root)) + "-wal")
    if wal.exists() and wal.stat().st_size > 0:
        print("✗ 检测到数据库 WAL 非空——服务可能正在运行。"
              "请先 systemctl stop helmopc（或确认无进程持有 DB）后重试",
              file=sys.stderr)
        return 1

    # 先备份当前状态（失败即中止——预备份是唯一回滚副本，静默失败会让
    # 「恢复失败」等于「丢当前状态」）
    print("  先备份当前状态…")
    if cmd_backup_run() != 0:
        print("✗ 预备份失败——已中止恢复（当前状态未被改动）", file=sys.stderr)
        return 1

    # 恢复关键文件
    for rel in CRITICAL_FILES:
        f = src / rel
        if f.exists():
            dst_f = data_root / rel
            dst_f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst_f)
            os.chmod(dst_f, 0o600 if "vault" in rel or "token" in rel
                     else 0o644)

    # 恢复 DB：写回数据根里「config 会选中的那个名字」（_resolve_db_path 同规则），而非
    # 备份件里的文件名——备份件是旧名 loadn.db 而数据根已迁到 helmopc.db 时，若按备份名
    # 落盘，服务会继续跑在没回滚的 helmopc.db 上（恢复静默失效，正是 LB-025 这类故障）
    db_src = _db_path(src)
    if db_src.exists():
        shutil.copy2(db_src, _db_path(data_root))

    # 恢复引擎 home 的数字员工数据（def 是引擎侧真源，与 DB 同一份备份同时点）
    eh = _engine_home()
    if eh is not None:
        for rel in ENGINE_HOME_ITEMS:
            s_p = src / "engine-home" / rel
            try:
                if s_p.is_dir():
                    shutil.copytree(s_p, eh / rel, dirs_exist_ok=True)
                elif s_p.is_file():
                    (eh / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(s_p, eh / rel)
            except OSError as e:
                print(f"  ! engine-home/{rel} 恢复失败：{e}", file=sys.stderr)

    # 恢复 workspace（rsync 返回码必须查——半恢复=新 DB 配旧/缺工作区，
    # sessions 指向不存在的任务文件）
    ws_src = src / "workspace"
    if ws_src.exists():
        try:
            ok_ws, err_ws = _sync_tree(ws_src, data_root / "workspace", [], delete=True)
        except subprocess.TimeoutExpired:
            print("✗ workspace 同步超时——恢复不完整，请检查后重试",
                  file=sys.stderr)
            return 1
        if not ok_ws:
            print(f"✗ workspace 同步失败（{err_ws}）——恢复不完整",
                  file=sys.stderr)
            return 1

    print(f"✓ 恢复完成（来源 {date}）——建议重启 helmopc-web serve / systemctl restart helmopc")
    return 0


def _cleanup_old() -> None:
    """清理超过保留天数的备份。"""
    if not BACKUP_ROOT.exists():
        return
    cutoff = time.time() - RETENTION_DAYS * 86400
    removed = 0
    for d in BACKUP_ROOT.iterdir():
        if not d.is_dir():
            continue
        try:
            if d.stat().st_mtime < cutoff:
                shutil.rmtree(d)
                removed += 1
        except OSError:
            pass
    if removed:
        print(f"  清理 {removed} 个过期备份（>{RETENTION_DAYS}天）")


import time  # noqa: E402 （_cleanup_old 用）
