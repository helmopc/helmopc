"""引擎健康探针：未安装的可选引擎不执行空路径（2026-12-17 净室首装自检）。"""
from __future__ import annotations

from helmopc_webui.engines.base import EngineSpec


class _Uninstalled(EngineSpec):
    name = "optional"

    def resolve_bin(self) -> str:  # noqa: D102
        return ""          # opencode 等可选引擎未安装时的约定返回值


class _UninstalledList(EngineSpec):
    name = "optional-list"

    def resolve_bin(self) -> list[str]:  # noqa: D102
        return []


def test_health_uninstalled_engine_reports_not_installed():
    """此前 doctor 对未安装的可选引擎报 `[Errno 13] Permission denied: ''`（去执行空串），
    净室首装时让人误以为权限问题——现在直说「未安装」。"""
    for cls in (_Uninstalled, _UninstalledList):
        h = cls().health()
        assert h["ok"] is False
        assert "未安装" in h["error"] and h["bin"] == "（未安装）"


class _MissingDefaultPath(EngineSpec):
    """claude 引擎形态：resolve 给的是默认安装路径（~/.local/bin/claude），不检查存在。"""
    name = "claude-like"

    def resolve_bin(self) -> str:  # noqa: D102
        return "/nonexistent/.local/bin/claude"


def test_health_missing_default_path_reports_not_installed():
    """2026-12-22 净室实证：pip 安装的机器没装 claude CLI，doctor 却打出
    「claude: /root/.local/bin/claude / version: FAILED ([Errno 2] No such file or directory: …)」
    ——像坏了，其实只是可选引擎没装。路径不存在一律归「未安装」，文案不再提旧名 loadn。"""
    h = _MissingDefaultPath().health()
    assert h["ok"] is False and h["bin"] == "（未安装）"
    assert "未安装" in h["error"] and "Errno" not in h["error"]
    assert "loadn 引擎" not in h["error"] and "helmopc 引擎" in h["error"]
