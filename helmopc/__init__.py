"""helmopc——HelmOPC 的 agent 引擎（Claude Code stream-json 方言；项目 2026-12 由 loadn 更名，v0.9 起包名 helmopc）。

Python 3.11+ / asyncio，仅一个运行时依赖（httpx）。CLI 输出刻意兼容 claude CLI
stream-json 契约（宿主以子进程接入，判死/记账/SSE 外层零改动），
同时可独立使用（REPL/headless）。工程详设见仓库计划文档。

目录：core/（循环引擎）tools/ providers/ supervisor/ mcp/ persistence/ cli/。

改名过渡层（0.8.x，v1.0 移除）：环境变量以 `HELMOPC_*` 为正式名；进程里仍带旧名
`LOADN_*` 的（老 unit、老脚本、老会话宪法）在 import 时同步为 `HELMOPC_*`（新名未设才写）。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

__version__ = "0.9.17"

NEW_PREFIX = "HELMOPC_"
OLD_PREFIX = "LOADN_"
_NEW_HOME = ".helmopc"
_OLD_HOME = ".loadn"


def map_env_aliases(env: dict, *, new_prefix: str = NEW_PREFIX,
                    old_prefix: str = OLD_PREFIX) -> list[str]:
    """LOADN_X → HELMOPC_X（纯函数）：新名未设时才写入，返回写入的键列表。

    已显式设置的 HELMOPC_X 优先（不覆盖）；非前缀键不动；幂等（第二次调用写 0 个）。
    """
    written: list[str] = []
    for k in list(env):
        if k.startswith(old_prefix) and len(k) > len(old_prefix):
            new = new_prefix + k[len(old_prefix):]
            if new not in env:
                env[new] = env[k]
                written.append(new)
    return written


def apply_env_aliases() -> None:
    """把进程环境里的旧名 LOADN_* 同步到正式名 HELMOPC_*（见 map_env_aliases）。幂等。"""
    map_env_aliases(os.environ)


def resolve_home(env: dict, home: Path, *, new_name: str = _NEW_HOME,
                 old_name: str = _OLD_HOME, env_key: str = "HELMOPC_HOME",
                 legacy_env_key: str = "LOADN_HOME") -> Path:
    """数据根的纯解析：env_key > legacy_env_key > ~/new（存在）> ~/old（存在，调用方负责建软链后改用新路径）> ~/new。

    老装只有 ~/old 时数据不搬家：调用方（helmopc_home/webui_home）建 ~/new → ~/old 软链，
    新旧两条路径都有效，老会话写死的绝对路径零影响。
    """
    if env.get(env_key):
        return Path(env[env_key])
    if env.get(legacy_env_key):
        return Path(env[legacy_env_key])
    new, old = home / new_name, home / old_name
    if new.exists():
        return new
    if old.exists():
        return old
    return new


def symlink_to_legacy(new: Path, old: Path) -> Path:
    """老装（只有 old）：建 new → old 软链并返回 new；建不了（权限/非软链冲突）就用 old。"""
    try:
        new.symlink_to(old, target_is_directory=True)
        return new
    except OSError:
        return old


def helmopc_home() -> Path:
    """引擎数据根（sessions/transcript/session.db/agents/skills 落点）。

    正式名环境变量 HELMOPC_HOME（旧名 LOADN_HOME 经别名层同步）> ~/.helmopc > ~/.loadn（建软链后走新路径）> ~/.helmopc。
    首次调用若解析出的目录不存在而旧 ~/.agent 存在，整体搬迁（旧名留 .bak 不删）。
    """
    p = resolve_home(os.environ, Path.home())
    home = Path.home()
    if p == home / _OLD_HOME and not (home / _NEW_HOME).exists():
        p = symlink_to_legacy(home / _NEW_HOME, home / _OLD_HOME)
    old = home / ".agent"
    if not p.exists() and old.exists():
        try:
            shutil.move(str(old), str(p))
        except OSError:
            return old          # 搬不动（占用/权限）就用旧根，行为不坏
    return p


# 旧函数名（0.8.x 兼容；调用方已改用 helmopc_home）
def loadn_home() -> Path:
    return helmopc_home()


apply_env_aliases()   # 导入即生效：宿主/引擎/子进程 inherits 的环境统一口径
