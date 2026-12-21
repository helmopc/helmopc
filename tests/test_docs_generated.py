"""生成页漂移门（v0.9.17 文档工程化）：docs/reference/{cli,api,config}.md 由 scripts/gen_docs_*.py 从
--help / OpenAPI / CONFIG 默认值生成；改了 CLI 参数、端点或配置键而没重跑生成脚本 → 这里红（CI docs job 也跑同一命令）。
脚本以子进程跑（与 CI 同一入口），PYTHONPATH 指向仓库根；不依赖安装形态。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("gen", ["gen_docs_cli.py", "gen_docs_api.py", "gen_docs_config.py"])
def test_generated_reference_pages_are_fresh(gen):
    env = {**os.environ, "PYTHONPATH": str(ROOT),
           "HELMOPC_WEBUI_HOME": str(ROOT / ".gen-docs-home")}   # 不碰真实数据根
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / gen), "--check"],
                       capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=180)
    assert r.returncode == 0, f"{gen} 报漂移：{(r.stdout + r.stderr)[-800:]}\n修法：python scripts/{gen}"


def test_generated_pages_carry_marker_and_reader_lines():
    for name in ("cli.md", "api.md", "config.md"):
        text = (ROOT / "docs" / "reference" / name).read_text(encoding="utf-8")
        assert text.startswith("<!-- 本文件由 scripts/gen_docs_"), name
    # 关键内容在位：CLI 页有 --output-format；API 页含属主/管理面口径；配置页含 schema 相关键
    assert "--output-format" in (ROOT / "docs/reference/cli.md").read_text(encoding="utf-8")
    api = (ROOT / "docs/reference/api.md").read_text(encoding="utf-8")
    assert "管理面（admin）" in api and "`/api/confirmations`" in api
    cfg = (ROOT / "docs/reference/config.md").read_text(encoding="utf-8")
    assert "`server.port`" in cfg and "`security.egress_mode`" in cfg
