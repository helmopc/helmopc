"""Task 子代理超时可配（用户多轮反馈：「Task 子代理的 300 秒超时要做成可配」）。

此前：3ba48f5 把通用保险丝 300s 换成常量 TASK_TIMEOUT_S=3600——仍是写死的：
部署不能按角色/任务调，调用方也不能给短任务调小；钉着旧提交的产品
（QuantMan 的研究任务）照样吃 300s。现在一条优先级链，高→低：

    Task 入参 timeout_s（只能调小）> --task-timeout / 档案 task_timeout_s
    > 环境变量 HELMOPC_TASK_TIMEOUT_S > 常量缺省 3600

解析单点 core.subagent.resolve_task_timeout；loop 层经 Tool.timeout_for
拿本次上限（不另起一条超时路径——取消回收 / 超时文案都还是原来那条）。
"""
from __future__ import annotations

import asyncio
import math

import pytest

pytestmark = [pytest.mark.coverage("engine.task")]

import tests.helpers as H
from helmopc.constants import (
    TASK_TIMEOUT_ENV,
    TASK_TIMEOUT_MAX_S,
    TASK_TIMEOUT_S,
)
from helmopc.core.loop import AgentCore, LoopSettings
from helmopc.core.session import SessionManager
from helmopc.core.subagent import (
    SubagentManager,
    TaskTool,
    resolve_task_timeout,
)
from helmopc.tools.base import Tool, ToolError


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    """用例之间不继承宿主的 HELMOPC_TASK_TIMEOUT_S（各自显式设置）。"""
    monkeypatch.delenv(TASK_TIMEOUT_ENV, raising=False)


class _Registry:
    def __init__(self, tools=None):
        self._tools = tools or {}

    def get(self, name):
        return self._tools.get(name)


def _manager(tmp_path, rounds=None, tools=None, **kw) -> SubagentManager:
    session = SessionManager.create(tmp_path, home=tmp_path)
    return SubagentManager(
        registry=_Registry(tools),
        provider_factory=lambda: H.ScriptedProvider(rounds or []),
        cwd=tmp_path, session_id=session.session_id, home=tmp_path, **kw)


# ---------------------------------------------------------------- 解析链

def test_default_is_constant_when_nothing_configured():
    # 2026-12-26 起缺省 0 = 不限（None）：子任务以全面完成为主，非正常结束靠自愈续跑
    assert TASK_TIMEOUT_S == 0 and resolve_task_timeout() is None


def test_env_overrides_default(monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "1800")
    assert resolve_task_timeout() == 1800.0


def test_explicit_beats_env(monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "1800")
    assert resolve_task_timeout(900) == 900.0


@pytest.mark.parametrize("raw", ["1", str(TASK_TIMEOUT_MAX_S), " 1200 "])
def test_env_accepts_boundary_and_whitespace(raw, monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, raw)
    assert resolve_task_timeout() == pytest.approx(float(raw))


def test_env_empty_means_default(monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "")
    assert resolve_task_timeout() is None


@pytest.mark.parametrize("raw", ["0", " 0 ", "0.0"])
def test_env_zero_means_unlimited(raw, monkeypatch, caplog):
    """0 在任何配置面都 = 不限（None），不是坏值：不告警、不抛。"""
    monkeypatch.setenv(TASK_TIMEOUT_ENV, raw)
    with caplog.at_level("WARNING", logger="helmopc.core.subagent"):
        assert resolve_task_timeout() is None
    assert TASK_TIMEOUT_ENV not in caplog.text


@pytest.mark.parametrize("raw", ["abc", "-5", "nan", str(TASK_TIMEOUT_MAX_S + 1)])
def test_env_bad_value_falls_back_with_warning(raw, monkeypatch, caplog):
    """环境变量写坏不该让所有会话起不来：告警 + 回缺省（不是静默，也不是炸）。"""
    monkeypatch.setenv(TASK_TIMEOUT_ENV, raw)
    with caplog.at_level("WARNING", logger="helmopc.core.subagent"):
        assert resolve_task_timeout() is None
    assert TASK_TIMEOUT_ENV in caplog.text and raw.strip() in caplog.text


@pytest.mark.parametrize("bad", [-1, "abc", "nan", TASK_TIMEOUT_MAX_S + 1, True])
def test_explicit_bad_value_raises(bad, monkeypatch):
    """显式值（旗标/档案）写错该当场知道——抛 ValueError，不悄悄回缺省。"""
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "1800")
    with pytest.raises(ValueError) as ei:
        resolve_task_timeout(bad)
    assert "task_timeout_s" in str(ei.value)


def test_explicit_zero_means_unlimited(monkeypatch):
    """显式 0（旗标 / 档案 / 会话参数）= 不限，且优先于环境变量。"""
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "1800")
    assert resolve_task_timeout(0) is None
    assert resolve_task_timeout("0") is None


# ---------------------------------------------------------------- 预算落到工具

def test_manager_and_tool_default_budget(tmp_path):
    """缺省不限：manager/TaskTool.timeout_s 为 None；loop 层保险丝走 timeout_for → inf
    （loop 对 None 会回落 300s 通用保险丝，「不限」必须是显式 inf）。"""
    mgr = _manager(tmp_path)
    assert mgr.task_timeout_s is None
    tool = TaskTool(mgr)
    assert tool.timeout_s is None
    assert tool.timeout_for({}) == math.inf and tool.timeout_for({"timeout_s": ""}) == math.inf
    assert "不设时间上限" in tool.description and "自动续跑" in tool.description
    assert "不限" in tool.input_schema["properties"]["timeout_s"]["description"]


def test_unlimited_budget_accepts_any_positive_per_call(tmp_path):
    """不限预算下入参 timeout_s 是「给本次设上限」：任意正数都行，非正数拒。"""
    tool = TaskTool(_manager(tmp_path))
    assert tool.timeout_for({"timeout_s": 0.5}) == 0.5
    assert tool.timeout_for({"timeout_s": 999999}) == 999999
    for bad in (0, -3):
        with pytest.raises(ToolError, match="正数"):
            tool.timeout_for({"timeout_s": bad})


def test_manager_env_budget(tmp_path, monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "2400")
    mgr = _manager(tmp_path)
    assert mgr.task_timeout_s == 2400.0
    assert TaskTool(mgr).timeout_s == 2400.0


def test_manager_explicit_budget_beats_env(tmp_path, monkeypatch):
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "2400")
    mgr = _manager(tmp_path, task_timeout_s=900)
    assert mgr.task_timeout_s == 900.0
    assert TaskTool(mgr).timeout_s == 900.0


def test_manager_rejects_bad_explicit_budget(tmp_path):
    for bad in (-1, "abc", TASK_TIMEOUT_MAX_S + 1):
        with pytest.raises(ValueError):
            _manager(tmp_path, task_timeout_s=bad)
    assert _manager(tmp_path, task_timeout_s=0).task_timeout_s is None   # 0 = 不限


def test_tool_tells_model_the_budget(tmp_path):
    """模型得知道上限是多少、超时会怎样——写进工具说明与入参描述。"""
    tool = TaskTool(_manager(tmp_path, task_timeout_s=1200))
    assert "1200s" in tool.description and "超时" in tool.description
    prop = tool.input_schema["properties"]["timeout_s"]
    assert prop["type"] == "number" and "1200" in prop["description"]


# ---------------------------------------------------------------- 单次入参

@pytest.mark.parametrize("args", [{}, {"prompt": "x"}, {"timeout_s": None}, {"timeout_s": ""}])
def test_per_call_absent_uses_budget(tmp_path, args):
    tool = TaskTool(_manager(tmp_path, task_timeout_s=1200))
    assert tool.timeout_for(args) == 1200.0


@pytest.mark.parametrize("raw,want", [(30, 30.0), ("45", 45.0), (0.5, 0.5), (1200, 1200.0)])
def test_per_call_smaller_or_equal_wins(tmp_path, raw, want):
    tool = TaskTool(_manager(tmp_path, task_timeout_s=1200))
    assert tool.timeout_for({"timeout_s": raw}) == want


@pytest.mark.parametrize("raw", [1200.5, 7200, "99999"])
def test_per_call_larger_than_budget_is_rejected(tmp_path, raw):
    """调大直接拒，不悄悄夹到预算：模型以为还有 7200s 实际 3600s 被掐更糟。
    拒绝文案要给出上限和调高的三条路（旗标 / 档案 / 环境变量）。"""
    tool = TaskTool(_manager(tmp_path, task_timeout_s=1200))
    with pytest.raises(ToolError) as ei:
        tool.timeout_for({"timeout_s": raw})
    msg = str(ei.value)
    assert "0-1200" in msg and "调小" in msg
    assert "--task-timeout" in msg and "task_timeout_s" in msg
    assert TASK_TIMEOUT_ENV in msg


@pytest.mark.parametrize("raw", ["abc", 0, -1, True, [1]])
def test_per_call_invalid_value_is_rejected(tmp_path, raw):
    tool = TaskTool(_manager(tmp_path, task_timeout_s=1200))
    with pytest.raises(ToolError) as ei:
        tool.timeout_for({"timeout_s": raw})
    assert "timeout_s 需" in str(ei.value)


# ---------------------------------------------------------------- loop 层接线

async def _run_main(tmp_path, tools, rounds):
    session = SessionManager.create(tmp_path, home=tmp_path)
    core = AgentCore(provider=H.ScriptedProvider(rounds), tools=tools,
                     session=session, cwd=tmp_path, settings=LoopSettings(max_turns=5))
    events = []
    await core.run_turn("派个慢的", emit=events.append)
    return next(e for e in events if e["type"] == "tool_result")


class _PerCallSlow(Tool):
    """类级 50s，逐次 0.2s——loop 必须认 timeout_for，而不是类级 timeout_s。"""

    name = "Task"
    description = "逐次预算桩"
    input_schema = {"type": "object", "properties": {}}
    timeout_s = 50

    def timeout_for(self, args):
        return 0.2

    async def execute(self, args, ctx):
        await asyncio.sleep(5)
        return "never"


async def test_loop_honors_per_call_timeout(tmp_path):
    tr = await _run_main(tmp_path, {"Task": _PerCallSlow()},
                         [H.tool_round("t1", "Task", {}), H.text_round("after")])
    assert tr["block"].is_error
    assert "执行超时（>0.2s）" in tr["block"].content


class _DuckSlow:
    """不继承 Tool、手写协议（def_/execute/timeout_s）的第三方工具：没有
    timeout_for 也要走得通——loop 按属性探测，不假设基类方法在场。"""

    name = "Duck"
    description = "鸭子工具桩"
    input_schema = {"type": "object", "properties": {}}
    timeout_s = 0.2

    def def_(self):
        from helmopc.types import ToolDef
        return ToolDef(name=self.name, description=self.description,
                       input_schema=self.input_schema, timeout_s=self.timeout_s)

    def execute(self, args, ctx):
        return _duck_slow()


async def _duck_slow():
    await asyncio.sleep(5)
    return "never"


async def test_loop_duck_tool_without_timeout_for_still_fuses(tmp_path):
    tr = await _run_main(tmp_path, {"Duck": _DuckSlow()},
                         [H.tool_round("t1", "Duck", {}), H.text_round("after")])
    assert tr["block"].is_error
    assert "执行超时（>0.2s）" in tr["block"].content


class _Refuses(Tool):
    name = "Task"
    description = "逐次预算拒绝桩"
    input_schema = {"type": "object", "properties": {}}
    executed = False

    def timeout_for(self, args):
        raise ToolError("timeout_s 需在 0-1200 秒")

    async def execute(self, args, ctx):
        type(self).executed = True
        return "should not run"


async def test_loop_feeds_back_timeout_for_refusal_without_executing(tmp_path):
    tr = await _run_main(tmp_path, {"Task": _Refuses()},
                         [H.tool_round("t1", "Task", {"timeout_s": 99999}),
                          H.text_round("after")])
    assert tr["block"].is_error
    assert "timeout_s 需在 0-1200 秒" in tr["block"].content
    assert _Refuses.executed is False


class _SleepyProvider:
    """子代理侧 provider：首个 chat 睡 3s——模拟一次长思考。"""

    model_name = "sleepy"

    async def chat(self, messages, tools, system, *, stream=True, model=None,
                   use_cache=True):
        await asyncio.sleep(3)
        for c in H.text_round("睡醒了"):
            yield c


async def test_real_task_cut_at_configured_budget(tmp_path):
    """真 TaskTool：配置预算 0.5s → 子代理被掐，回填带改道提示。"""
    sub = _manager(tmp_path, task_timeout_s=0.5)
    sub.provider_factory = lambda: _SleepyProvider()
    tool = TaskTool(sub)
    assert tool.timeout_for({"prompt": "慢"}) == 0.5
    tr = await _run_main(tmp_path, {"Task": tool},
                         [H.tool_round("t1", "Task", {"prompt": "慢"}),
                          H.text_round("after")])
    assert tr["block"].is_error
    assert "执行超时（>0.5s）" in tr["block"].content
    assert "拆小" in tr["block"].content and "子代理" in tr["block"].content


async def test_real_task_per_call_smaller_than_budget(tmp_path):
    """缺省不限时：单次入参写小照样生效（短任务早超时早改道）。"""
    sub = _manager(tmp_path)
    sub.provider_factory = lambda: _SleepyProvider()
    tr = await _run_main(tmp_path, {"Task": TaskTool(sub)},
                         [H.tool_round("t1", "Task", {"prompt": "慢", "timeout_s": 0.5}),
                          H.text_round("after")])
    assert tr["block"].is_error
    assert "执行超时（>0.5s）" in tr["block"].content


async def test_real_task_per_call_above_budget_refused_before_spawn(tmp_path):
    sub = _manager(tmp_path, task_timeout_s=1200)
    spawned = []
    sub.provider_factory = lambda: spawned.append(1) or _SleepyProvider()
    tr = await _run_main(tmp_path, {"Task": TaskTool(sub)},
                         [H.tool_round("t1", "Task", {"prompt": "慢", "timeout_s": 7200}),
                          H.text_round("after")])
    assert tr["block"].is_error
    assert "0-1200" in tr["block"].content
    assert spawned == []


# ---------------------------------------------------------------- 装配与命令行

async def test_build_agent_threads_task_timeout(tmp_path, monkeypatch):
    from helmopc.core.build import build_agent
    monkeypatch.setenv("HELMOPC_PROVIDER", "fake")
    bundle = await build_agent(tmp_path, enable_mcp=False, task_timeout_s=900)
    try:
        assert bundle.core.subagents.task_timeout_s == 900.0
        assert bundle.core.tools["Task"].timeout_s == 900.0
    finally:
        await bundle.core.drain_bg(timeout_s=1)


async def test_build_agent_env_when_flag_absent(tmp_path, monkeypatch):
    from helmopc.core.build import build_agent
    monkeypatch.setenv("HELMOPC_PROVIDER", "fake")
    monkeypatch.setenv(TASK_TIMEOUT_ENV, "1800")
    bundle = await build_agent(tmp_path, enable_mcp=False)
    try:
        assert bundle.core.subagents.task_timeout_s == 1800.0
    finally:
        await bundle.core.drain_bg(timeout_s=1)


def test_parser_task_timeout_default_none():
    from helmopc.cli.main import build_parser
    assert build_parser().parse_args(["x"]).task_timeout is None
    assert build_parser().parse_args(["--task-timeout", "900", "x"]).task_timeout == 900.0


@pytest.fixture
def _cli(tmp_path, monkeypatch):
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HELMOPC_PROVIDER", "fake")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("helmopc.cli.main._kill_my_children", lambda: None)
    return tmp_path


@pytest.mark.parametrize("bad", ["-1", str(TASK_TIMEOUT_MAX_S + 1)])
def test_cli_rejects_bad_task_timeout_before_session(_cli, bad, capsys):
    from helmopc.cli.main import main
    assert main(["-p", "--output-format", "stream-json", "--task-timeout", bad, "x"]) == 2
    err = capsys.readouterr().err
    assert "--task-timeout" in err and bad in err


def test_cli_rejects_non_numeric_task_timeout(_cli):
    from helmopc.cli.main import main
    with pytest.raises(SystemExit):
        main(["-p", "--task-timeout", "abc", "x"])


class _Stop(Exception):
    pass


def test_cli_passes_task_timeout_to_build_agent(_cli, monkeypatch):
    """旗标 → build_agent(task_timeout_s=)：接线点在 _run 里，用假装配截参。"""
    import helmopc.core.build as build_mod
    from helmopc.cli.main import _run, build_parser
    seen = {}

    def fake_build(cwd, **kw):
        seen.update(kw)
        raise _Stop()

    monkeypatch.setattr(build_mod, "build_agent", fake_build)
    args = build_parser().parse_args(["-p", "--output-format", "stream-json",
                                      "--task-timeout", "900", "x"])
    args.task_timeout = 900.0
    with pytest.raises(_Stop):
        asyncio.run(_run(args, "x", _cli, {"provider": "fake"}, "bypassPermissions"))
    assert seen["task_timeout_s"] == 900.0
