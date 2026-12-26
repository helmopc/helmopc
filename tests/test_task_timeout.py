"""Task 工具专属超时 + 被掐时回收子代理在跑的进程（KNOWN-ISSUES「绕过中」条根治）。

此前：TaskTool 未声明 timeout_s，吃 loop 层通用保险丝 300s——子代理单次
长思考即可耗尽预算被掐：成果不回传；且 asyncio 取消传播到子代理的 Bash
时，`_foreground` 没有 CancelledError 处理，start_new_session 的进程组
成了孤儿（泄漏）。11-29 一轮派 6 个子代理被掐 2 个即此。

修法：TASK_TIMEOUT_S=3600（子代理 max_turns=50 的合理上限；STALL 判死
兜底 1800s 的两倍）声明在 TaskTool 上；Bash 前台执行被取消即收割进程组
再抛；loop 超时文案对 Task 带改道提示。

2026-12-15 追加：3600 不再是写死的上限而是缺省值——取值链（Task 入参
timeout_s 只能调小 > --task-timeout / 档案 > HELMOPC_TASK_TIMEOUT_S > 缺省）
的对赌在 tests/test_task_timeout_config.py；本文件留「专属预算 + 被掐回收」。
"""
from __future__ import annotations

import asyncio
import math
import os
import signal
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.coverage("engine.task")]

import tests.helpers as H
from helmopc.constants import TASK_TIMEOUT_S, TOOL_TIMEOUT_DEFAULT_S
from helmopc.core.loop import AgentCore, LoopSettings
from helmopc.core.session import SessionManager
from helmopc.core.subagent import SubagentManager, TaskTool
from helmopc.tools.base import Tool
from helmopc.tools.bash import BashTool


class _Registry:
    def __init__(self, tools):
        self._tools = tools

    def get(self, name):
        return self._tools.get(name)


def _manager(tmp_path: Path, rounds, tools=None, **kw) -> SubagentManager:
    session = SessionManager.create(tmp_path, home=tmp_path)
    return SubagentManager(
        registry=_Registry(tools or {}),
        provider_factory=lambda: H.ScriptedProvider(rounds),
        cwd=tmp_path, session_id=session.session_id, home=tmp_path, **kw)


# ---------------------------------------------------------------- 专属预算

def test_task_tool_declares_own_budget(tmp_path):
    """Task 不再吃通用 300s 保险丝：2026-12-26 起缺省不限时（TASK_TIMEOUT_S=0 → None），
    loop 保险丝走 timeout_for → inf；配了预算时仍 ≥ 1800s（子代理 STALL 判死的两倍）。"""
    tool = TaskTool(_manager(tmp_path, []))
    assert TASK_TIMEOUT_S == 0 and tool.timeout_s is None
    assert tool.timeout_for({"prompt": "x"}) == math.inf > TOOL_TIMEOUT_DEFAULT_S
    capped = TaskTool(_manager(tmp_path, [], task_timeout_s=1800))
    assert capped.timeout_for({"prompt": "x"}) == 1800 > TOOL_TIMEOUT_DEFAULT_S


class _SlowTask(Tool):
    name = "Task"
    description = "慢子代理桩"
    input_schema = {"type": "object", "properties": {}}
    timeout_s = 0.2

    async def execute(self, args, ctx):
        await asyncio.sleep(5)
        return "never"


async def test_loop_timeout_message_for_task_carries_redirect_hint(tmp_path):
    """loop 层超时回填对 Task 带改道提示（拆小/后台脚本），不再是裸「超时」。"""
    rounds = [H.tool_round("t1", "Task", {}), H.text_round("after")]
    session = SessionManager.create(tmp_path, home=tmp_path)
    core = AgentCore(provider=H.ScriptedProvider(rounds), tools={"Task": _SlowTask()},
                     session=session, cwd=tmp_path, settings=LoopSettings(max_turns=5))
    events = []
    await core.run_turn("派个慢的", emit=events.append)
    tr = next(e for e in events if e["type"] == "tool_result")
    assert tr["block"].is_error
    assert "执行超时（>0.2s）" in tr["block"].content
    assert "拆小" in tr["block"].content and "子代理" in tr["block"].content


# ---------------------------------------------------------------- 被掐时回收子进程

def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


async def _wait_gone(pid: int, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        await asyncio.sleep(0.05)
    return not _pid_alive(pid)


def _reap(pid: int) -> None:      # 修前红时清理泄漏进程，别污染测试机
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.1)


async def test_subagent_timeout_kills_running_bash(tmp_path):
    """Task 被 wait_for 掐断 → 子代理在跑的 Bash 进程组被回收（修前泄漏成孤儿）。"""
    pidfile = tmp_path / "pid"
    cmd = f"echo $$ > {pidfile}; sleep 30"
    rounds = [H.tool_round("t1", "Bash", {"command": cmd, "timeout_s": 60}),
              H.text_round("done")]
    mgr = _manager(tmp_path, rounds, tools={"Bash": BashTool()})
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(mgr.task("跑个长命令", subagent_type="general"), timeout=1.5)
    assert pidfile.exists(), "子代理没来得及起 Bash——用例前提失效"
    pid = int(pidfile.read_text().strip())
    try:
        assert await _wait_gone(pid), f"子代理被掐后 bash 进程组 {pid} 仍存活（泄漏）"
    finally:
        _reap(pid)


async def test_task_cancel_via_registry_kills_running_bash(tmp_path):
    """TaskCancel 路径（registry.cancel → asyncio task.cancel）同样回收。"""
    from helmopc.core.tasks import TaskRegistry
    pidfile = tmp_path / "pid"
    cmd = f"echo $$ > {pidfile}; sleep 30"
    rounds = [H.tool_round("t1", "Bash", {"command": cmd, "timeout_s": 60}),
              H.text_round("done")]
    mgr = _manager(tmp_path, rounds, tools={"Bash": BashTool()})
    reg = TaskRegistry()
    mgr.task_registry = reg
    t = asyncio.create_task(mgr.gather(
        [type("ST", (), {"prompt": "x", "subagent_type": "general"})()], emit=None))
    deadline = time.monotonic() + 5
    while not pidfile.exists() and time.monotonic() < deadline:
        await asyncio.sleep(0.05)
    assert pidfile.exists()
    pid = int(pidfile.read_text().strip())
    try:
        rows = reg.list_alive()
        assert rows, "注册表应有在跑的子代理"
        out = await reg.cancel(rows[0]["id"])
        assert out.get("ok")
        assert await _wait_gone(pid), "TaskCancel 后 bash 进程组仍存活（泄漏）"
    finally:
        _reap(pid)
        t.cancel()
