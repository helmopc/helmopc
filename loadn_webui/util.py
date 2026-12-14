"""杂项：时间戳、日志、slug。"""
from __future__ import annotations

import logging
import re
import sys
from datetime import UTC, datetime
from pathlib import Path


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso() -> str:
    """UTC ISO 时间戳（DB 统一口径，含时区后缀）。"""
    return utcnow().isoformat(timespec="seconds")


def local_ts() -> str:
    """本地时间紧凑戳（备份目录名用）。"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def get_logger(name: str) -> logging.Logger:
    """进程内只装 root 一个 handler（与 loadn.util.get_logger 同构）。

    2026-12-15 净室实证（PyPI 0.7.94 × 四版本）：此前给每个模块 logger 各挂一个
    StreamHandler，而引擎侧 get_logger 经 basicConfig 又给 root 挂一个——同一条
    记录先走自己的 handler 再 propagate 到 root，`loadn-web serve` 的日志每行两遍。
    root 已有 handler（嵌入方/pytest）时不重复装；logger 级别仍首次钉 INFO
    （嵌入方把 root 调成 WARNING 时 webui 的 INFO 照常出）。"""
    lg = logging.getLogger(name)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(name)s %(levelname)s %(message)s",
                            stream=sys.stderr)
    if lg.level == logging.NOTSET:
        lg.setLevel(logging.INFO)
    return lg


def slugify(text: str, max_len: int = 48) -> str:
    """保留中文的 slug（承袭前身/workspace.py）。"""
    s = re.sub(r"[^\w一-鿿-]+", "-", text.strip()).strip("-").lower()
    return s[:max_len].rstrip("-") or "task"


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}GB"


def ensure_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | 0o755)
