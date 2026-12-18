"""loadn（HelmOPC 的引擎包；项目 2026-12 由 loadn 更名为 **HelmOPC**，导入名到 v1.0 前不变）——
自研 Claude Code 内涵的原生 agent 引擎。

Python 3.11+ / asyncio，仅一个运行时依赖（httpx）。CLI 输出刻意兼容 claude CLI
stream-json 契约（宿主以子进程接入，判死/记账/SSE 外层零改动），
同时可独立使用（REPL/headless）。工程详设见仓库计划文档。

目录：core/（循环引擎）tools/ providers/ supervisor/ mcp/ persistence/ cli/。

改名过渡层（v0.8.0 起，v1.0 移除）：环境变量 HELMOPC_* 一一对应 LOADN_*——
本包被 import 时把进程环境里的 HELMOPC_X 同步为 LOADN_X（旧名未设才写），
111 处读旧名的代码不用逐处改；默认目录新装 ~/.helmopc、老装仍用 ~/.loadn（见 resolve_home）。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

__version__ = "0.7.102"

NEW_PREFIX = "HELMOPC_"
OLD_PREFIX = "LOADN_"
_NEW_HOME = ".helmopc"
_OLD_HOME = ".loadn"


def map_env_aliases(env: dict, *, new_prefix: str = NEW_PREFIX,
                    old_prefix: str = OLD_PREFIX) -> list[str]:
    """HELMOPC_X → LOADN_X（纯函数）：旧名未设时才写入，返回写入的键列表。

    已显式设置的 LOADN_X 优先（不覆盖）；非前缀键不动；幂等（第二次调用写 0 个）。
    """
    written: list[str] = []
    for k in list(env):
        if k.startswith(new_prefix) and len(k) > len(new_prefix):
            old = old_prefix + k[len(new_prefix):]
            if old not in env:
                env[old] = env[k]
                written.append(old)
    return written


def apply_env_aliases() -> None:
    """把进程环境里的 HELMOPC_* 同步到 LOADN_*（见 map_env_aliases）。幂等。"""
    map_env_aliases(os.environ)


def resolve_home(env: dict, home: Path, *, new_name: str = _NEW_HOME,
                 old_name: str = _OLD_HOME, env_key: str = "LOADN_HOME") -> Path:
    """数据根的纯解析：env_key > ~/new（存在）> ~/old（存在）> ~/new（全新安装）。

    老装（只有 ~/.loadn）零影响；新老都在时新名优先；两者都无=新装用新名。
    不搬数据、不建软链——历史会话的绝对路径写死在 state/脚本里，搬家即断。
    webui 数据根同构（new_name=".helmopc-data", old_name=".loadn-data", env_key="LOADN_WEBUI_HOME"）。
    """
    if env.get(env_key):
        return Path(env[env_key])
    new, old = home / new_name, home / old_name
    if new.exists():
        return new
    if old.exists():
        return old
    return new


def loadn_home() -> Path:
    """引擎数据根（sessions/transcript/session.db/agents/skills 落点）。

    env 优先级：HELMOPC_HOME（别名层同步为 LOADN_HOME）> ~/.helmopc > ~/.loadn > ~/.helmopc。
    首次调用若解析出的目录不存在而旧 ~/.agent 存在，整体搬迁（旧名留 .bak 不删）。
    """
    p = resolve_home(os.environ, Path.home())
    old = Path.home() / ".agent"
    if not p.exists() and old.exists():
        try:
            shutil.move(str(old), str(p))
        except OSError:
            return old          # 搬不动（占用/权限）就用旧根，行为不坏
    return p


apply_env_aliases()   # 导入即生效：宿主/引擎/子进程 inherits 的环境统一口径
