"""scripts/mutate.py 与定时突变门的接线对赌（2026-12-17）。

定时 CI 的 mutation job 自 2026-09-26 引入起 11/11 红、从未产出过一份报告：
两次定时 run 里该 job 都只跑了 16–20 秒。真因是脚本缺省解释器硬指向
`.venv/bin/python`，而 CI 没有 .venv（setup-python 直装）且 workflow 没传
HELMOPC_MUT_PY——首个基线就 FileNotFoundError，被步骤里的 `|| true` 吞掉，
门禁读不到报告后 exit 1，annotations 只露「Process completed with exit code 1」。
这里把三段都钉住：解释器回落 / 启动失败不炸 / 门禁结论走 annotations。
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
pytestmark = [pytest.mark.coverage("tooling.mutate")]


def _load_mutate():
    spec = importlib.util.spec_from_file_location(
        "mutate_tool_under_test", REPO / "scripts" / "mutate.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m            # 模块级 @dataclass 要能在 sys.modules 找到本模块
    spec.loader.exec_module(m)
    return m


def _gate_script() -> tuple[str, list[str]]:
    """从 ci.yml 取出下限门步骤里 heredoc 包着的 python 源码 + 文件清单。"""
    doc = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    steps = doc["jobs"]["mutation"]["steps"]
    run = next(s for s in steps if s.get("name") == "逐文件杀伤率下限门")["run"]
    lines = [ln for ln in run.splitlines() if ln.strip()]
    assert lines[0].strip() == "python - <<'EOF'", lines[0]
    assert lines[-1].strip() == "EOF", lines[-1]
    body = "\n".join(lines[1:-1])
    files = re.findall(r'"([^"]+\.py)":\s*\d+', body)
    return body, files


def _run_gate(script: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", script], cwd=cwd,
                          capture_output=True, text=True, timeout=60)


# ---------------------------------------------------------------- 解释器

def test_resolve_interpreter_env_then_venv_then_self(monkeypatch, tmp_path):
    m = _load_mutate()
    nov = tmp_path / "novenv"                 # CI 形态：仓内没有 .venv
    nov.mkdir()
    monkeypatch.delenv("HELMOPC_MUT_PY", raising=False)
    assert m.resolve_interpreter(nov) == sys.executable, "无 .venv 必须回落到当前解释器"
    v = tmp_path / "venv"
    (v / ".venv" / "bin").mkdir(parents=True)
    (v / ".venv" / "bin" / "python").write_text("#!/bin/sh\n")
    assert m.resolve_interpreter(v) == str(v / ".venv" / "bin" / "python")
    monkeypatch.setenv("HELMOPC_MUT_PY", "/custom/python")
    assert m.resolve_interpreter(nov) == "/custom/python", "显式 env 最优先"


def test_run_tests_missing_interpreter_reports_instead_of_raising(monkeypatch, tmp_path):
    m = _load_mutate()
    monkeypatch.setattr(m, "PY", str(tmp_path / "nope" / "bin" / "python"))
    rc, _dt = m.run_tests(["tests/x.py"], 30)
    assert rc == -2
    assert "测试解释器启动失败" in m._LAST_OUT["txt"]


def test_pytest_really_runs_without_venv_like_ci(tmp_path):
    """端到端：无 .venv 的仓 → 回落解释器 → 真起一个 pytest 子进程跑通。"""
    m = _load_mutate()
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    m.REPO = root
    m.PY = m.resolve_interpreter(root)
    rc, _dt = m.run_tests(["tests/test_ok.py"], 120)
    assert rc == 0, m._LAST_OUT["txt"][-800:]


# ---------------------------------------------------------------- 门禁步骤

def test_mutation_gate_missing_report_is_an_explicit_error(tmp_path):
    """CI 此前 11 周的真实形态：报告不存在——要给出能读懂的 ::error，而不是 traceback。"""
    script, _files = _gate_script()
    r = _run_gate(script, tmp_path)
    assert r.returncode == 1
    assert "::error::突变报告缺失" in r.stdout
    assert "Traceback" not in r.stderr


def test_mutation_gate_verdicts_go_to_annotations(tmp_path):
    script, files = _gate_script()
    assert len(files) == 8, files
    (tmp_path / "reports").mkdir()
    rep = tmp_path / "reports" / "ci-mutation.json"

    def write(killed: dict[str, int], drop: set[str] | None = None):
        drop = drop or set()
        rep.write_text(json.dumps({
            "results": {f: {"total": 10, "killed": killed.get(f, 10)}
                        for f in files if f not in drop}}))

    write({})
    r = _run_gate(script, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "::notice::突变门：8 个文件全部不低于下限" in r.stdout
    assert r.stdout.count("::notice::") == 9

    write({"helmopc/core/memory.py": 1})
    r = _run_gate(script, tmp_path)
    assert r.returncode == 1
    assert "::error::helmopc/core/memory.py: 10% < 50%" in r.stdout

    write({}, drop={"helmopc/providers/cassette.py"})
    r = _run_gate(script, tmp_path)
    assert r.returncode == 1
    assert "::error::helmopc/providers/cassette.py: 无结果" in r.stdout
