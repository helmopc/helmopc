"""`/api/health` 的 release 字段：release 布局读 RELEASE.json；pip 安装回填包版本（2026-12-22 净室实证
pip 用户看到 "release":{}，而 quickstart §4 的预期输出带 "version":"v0.9.x"）。"""
from __future__ import annotations

import json

import helmopc
from helmopc_webui.api.routes import stats as stats_mod


def test_release_payload_prefers_release_json(tmp_path, monkeypatch):
    import helmopc_webui.config as cfg
    (tmp_path / "RELEASE.json").write_text(json.dumps({"version": "v9.9.9", "git_sha": "abc"}), encoding="utf-8")
    monkeypatch.setattr(cfg, "CODE_ROOT", tmp_path)
    assert stats_mod._release_payload() == {"version": "v9.9.9", "git_sha": "abc"}


def test_release_payload_falls_back_to_package_version(tmp_path, monkeypatch):
    import helmopc_webui.config as cfg
    monkeypatch.setattr(cfg, "CODE_ROOT", tmp_path)          # 没有 RELEASE.json = pip 安装
    r = stats_mod._release_payload()
    assert r["version"] == f"v{helmopc.__version__}" and r["source"] == "pip", r
    assert r["version"].startswith("v0."), "version 须带 v 前缀，与 release 布局口径一致"
