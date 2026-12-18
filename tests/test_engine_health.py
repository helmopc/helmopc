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
