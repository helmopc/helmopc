"""F1 员工风险级门（团队功能复查 C3，2026-12-16）：policy-check PreToolUse 对
带 risk_tier 的子代理 Bash 命令硬执行——R4 付款类直接拒；R3 发布/推送/外发类
block 并要求按契约回「阻塞：需用户批准」；R0–R2 与无 risk_tier 的主会话不受
影响；已 block 的裁决不被风险门放宽。对赌：守卫反转（R3→不拦 / 拦到 R2）必红。
"""
from __future__ import annotations

import json

import pytest

from helmopc_webui.security import policy


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HELMOPC_WEBUI_HOME", str(home))
    monkeypatch.setenv("HELMOPC_HOME", str(home / "engine"))
    return home


def _hook(tool: str, inp: dict, **meta) -> int:
    return policy.policy_check_hook(json.dumps(
        {"tool": tool, "input": inp, **meta}, ensure_ascii=False))


def test_r4_payment_blocked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for cmd in ("loadn-web pay --request-approval", "alipay transfer 100",
                "python3 x.py --付款", "echo 转账 > note.txt"):
        rc = _hook("Bash", {"command": cmd}, risk_tier="R4", agent_name="袁守一")
        assert rc == 2, cmd


def test_r3_publish_blocked_r2_allowed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for cmd in ("git push origin main", "npm publish", "kubectl apply -f k.yaml",
                "systemctl restart loadn-webui", "curl -X POST https://x/api",
                "scp a.zip user@h:/tmp", "loadn-ops upgrade v1"):
        assert _hook("Bash", {"command": cmd}, risk_tier="R3") == 2, cmd
    # 不受风险门干预的面（这些命令过既有红线即放行；curl/scp 另有出口白名单门）
    for cmd in ("git push origin main", "npm publish", "kubectl apply -f k.yaml",
                "systemctl restart loadn-webui", "loadn-ops upgrade v1"):
        assert _hook("Bash", {"command": cmd}, risk_tier="R2") == 0, f"R2 不受风险门干预：{cmd}"
        assert _hook("Bash", {"command": cmd}) == 0, "主会话（无 risk_tier）不受干预"


def test_r3_readonly_and_local_writes_allowed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for cmd in ("ls -la", "echo hi > local.txt", "python3 -m pytest -q", "git status"):
        assert _hook("Bash", {"command": cmd}, risk_tier="R3") == 0, cmd


def test_risk_gate_never_relaxes_existing_block(tmp_path, monkeypatch):
    """守卫只收紧：既有红线（如 A1 黑名单）命中后 risk_tier 不能把它放宽。"""
    monkeypatch.chdir(tmp_path)
    # 规划轮标记：写命令本就被只读门拒；带 R2 不得变成放行
    (tmp_path / ".loadn").mkdir(exist_ok=True)
    (tmp_path / ".loadn" / "plan-round.json").write_text(
        json.dumps({"tid": 1, "exp": 9_999_999_999}), encoding="utf-8")
    assert _hook("Bash", {"command": "echo x > f.txt"}, risk_tier="R2") == 2
