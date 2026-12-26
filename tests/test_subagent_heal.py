"""子代理自愈续跑 + 取消时间上限（2026-12-26）。

用户 12-26 定时任务：会话 20261226_0052-5592 的子任务 34 次派单 18 次非正常结束
（轮次上限 50 ×7、限流 429 ×9、首响超时 ×2）——「非常耽误效率，希望有个自愈的
机制，让这些非正常结束的重新跑完任务；另外不再设置 subagent 的时间上限」。

对赌三层：
- 判定表 `heal_verdict`：只有「再来一次可能就好了」的终态续跑，其余一律不续；
- 真跑 Task：429 → 同子会话续跑（transcript 保留、user 消息带自愈提示）→ 成功回传
  带尾注 + 派发账续跑痕迹 + UI 实况文字卡；轮次上限 → 续跑；续跑耗尽 → 如实回传；
  heal_max=0 关；计费 429 不续；配了预算的超时不续、预算含续跑不翻倍；
- 不限时：缺省 None → TaskTool.timeout_for 返 inf（loop 保险丝不回落 300s）。
"""
from __future__ import annotations

import asyncio
import time

import pytest

import tests.helpers as H
from helmopc.core.loop import TurnSummary
from helmopc.core.session import SessionManager
from helmopc.core.subagent import (
    DEFAULT_MAX_TURNS,
    SubagentManager,
    heal_prompt,
    heal_verdict,
    resolve_heal_max,
    resolve_task_timeout,
)
from helmopc.providers import Chunk


class _Registry:
    def __init__(self, tools=None):
        self._tools = tools or {}

    def get(self, name):
        return self._tools.get(name)


ERR_429 = ("HTTPStatusError: HTTP 429: [1302][您的账户已达到速率限制，请您控制请求频率]"
           "[20261226015553a3d0c093e4e241b1]（重试 2 次后仍失败）")


class HealProvider:
    """按脚本逐次 chat：'err:<文本>' = 产出 retriable error chunk；列表 = 正常 chunk 轮。
    脚本用尽后回 "(scripted done)"。calls 记每次 chat 收到的 messages（核续跑 user 消息）。"""

    model_name = "heal"

    def __init__(self, script):
        self.script = list(script)
        self.calls: list[list] = []

    async def chat(self, messages, tools, system, *, stream=True, model=None, use_cache=True):
        # 回合结束后的后台记忆抽取（loop._memory_extract）与本测试共用同一 provider 实例
        # （生产里工厂每次新建）：它不吃脚本、不计入 calls，否则「每失败轮 3 次调用」算不准
        if "长期记忆" in _last_user_text(list(messages)):
            for c in H.text_round("[]"):
                yield c
            return
        self.calls.append(list(messages))
        item = self.script.pop(0) if self.script else H.text_round("(scripted done)")
        if isinstance(item, str):
            yield Chunk(kind="error", error=item[4:], retriable=True)
            return
        for c in item:
            yield c


class _Sleepy:
    model_name = "sleepy"

    def __init__(self):
        self.calls = 0

    async def chat(self, messages, tools, system, *, stream=True, model=None, use_cache=True):
        self.calls += 1
        await asyncio.sleep(3)
        for c in H.text_round("睡醒了"):
            yield c


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    """流重试退避与续跑等待归零（真实值 1–16s / 60–240s 在单测里不该等）。"""
    import helmopc.core.loop as loop_mod
    import helmopc.core.subagent as sub_mod
    monkeypatch.setattr(loop_mod, "backoff_delay", lambda *a, **k: 0.0)
    monkeypatch.setattr(sub_mod, "SUBAGENT_HEAL_BACKOFF_S", 0.0)
    monkeypatch.setattr(sub_mod, "SUBAGENT_HEAL_429_BACKOFF_S", 0.0)
    monkeypatch.delenv("HELMOPC_SUBAGENT_HEAL_MAX", raising=False)
    monkeypatch.delenv("HELMOPC_TASK_TIMEOUT_S", raising=False)


def _manager(tmp_path, provider, tools=None, **kw) -> SubagentManager:
    session = SessionManager.create(tmp_path, home=tmp_path)
    return SubagentManager(registry=_Registry(tools), provider_factory=lambda: provider,
                           cwd=tmp_path, session_id=session.session_id, home=tmp_path, **kw)


async def _emit_collector():
    out: list = []

    async def emit(ev):
        out.append(ev)
    return out, emit


def _last_user_text(messages) -> str:
    for m in reversed(messages):
        if getattr(m, "role", "") == "user":
            blk = m.content[0] if isinstance(m.content, list) else None
            return getattr(blk, "text", "") or ""
    return ""


# ---------------------------------------------------------------- 判定表

def _err(text, subtype="error_during_execution"):
    return TurnSummary(subtype=subtype, error=text)


def test_heal_verdict_only_transient_or_cap():
    m = SubagentManager.__new__(SubagentManager)
    assert m is not None
    assert heal_verdict(TurnSummary(subtype="success"), 3, 0) is None
    assert heal_verdict(_err("达到轮次上限 50", "error_max_turns"), 3, 0).reason == "轮次上限"
    v429 = heal_verdict(_err("provider error: " + ERR_429), 3, 0)
    assert v429.reason == "限流 429" and v429.delay_s == 0.0            # fixture 归零；倍率见下一例
    assert heal_verdict(_err("provider error: HTTPStatusError: HTTP 503: Service Unavailable（重试 2 次后仍失败）"),
                        3, 0).reason == "网关 5xx"
    assert heal_verdict(_err("provider error: TimeoutError: 首响超时（>240s，网关挂死兜底）（重试 2 次后仍失败）"),
                        3, 0).reason == "网关超时/断连"
    assert heal_verdict(_err("stream interrupted: connection reset（重试 2 次后仍失败）"), 3, 0).reason == "断流"
    # 不自愈：用户停 / 超时 / 计费 429 / 鉴权 / 溢出 / 压缩自救失败 / internal / 达上限
    assert heal_verdict(TurnSummary(subtype="error_stopped", stopped=True), 3, 0) is None
    assert heal_verdict(TurnSummary(subtype="timeout", error="子代理超时（>10s）"), 3, 0) is None
    assert heal_verdict(_err("provider error: HTTPStatusError: HTTP 429: 余额不足或无可用资源包,请充值。"), 3, 0) is None
    assert heal_verdict(_err("provider error: HTTPStatusError: HTTP 401: unauthorized"), 3, 0) is None
    assert heal_verdict(_err("provider error: HTTPStatusError: HTTP 413: Request body too large. Maximum size is 67108864 bytes"), 3, 0) is None
    assert heal_verdict(_err("provider error: HTTP 413: Request body too large｜压缩自救失败: RuntimeError('x')"), 3, 0) is None
    assert heal_verdict(_err("internal error: TypeError('x')"), 3, 0) is None
    assert heal_verdict(_err("达到轮次上限 50", "error_max_turns"), 3, 3) is None   # 续跑额度用尽
    assert heal_verdict(_err("达到轮次上限 50", "error_max_turns"), 0, 0) is None   # heal_max=0 关


def test_429_backoff_doubles(monkeypatch):
    import helmopc.core.subagent as sub_mod
    monkeypatch.setattr(sub_mod, "SUBAGENT_HEAL_429_BACKOFF_S", 60.0)
    assert heal_verdict(_err("provider error: " + ERR_429), 3, 0).delay_s == 60.0
    assert heal_verdict(_err("provider error: " + ERR_429), 3, 1).delay_s == 120.0
    assert heal_verdict(_err("provider error: " + ERR_429), 3, 2).delay_s == 240.0


def test_resolve_heal_max_chain(monkeypatch):
    assert resolve_heal_max() == 3
    assert resolve_heal_max(0) == 0 and resolve_heal_max(99) == 10
    monkeypatch.setenv("HELMOPC_SUBAGENT_HEAL_MAX", "5")
    assert resolve_heal_max() == 5 and resolve_heal_max(1) == 1
    monkeypatch.setenv("HELMOPC_SUBAGENT_HEAL_MAX", "abc")
    assert resolve_heal_max() == 3


def test_heal_prompt_tells_to_continue_not_restart():
    p = heal_prompt("限流 429", "five_section")
    assert "自愈续跑" in p and "限流 429" in p and "不要从头重做" in p and "五节交接契约" in p
    assert "五节" not in heal_prompt("断流", "free")


# ---------------------------------------------------------------- 真跑 Task

async def test_task_heals_after_429_and_succeeds(tmp_path):
    """12-26 实况：429 限流 → 此前把错误抛回 lead；现在同一子会话续跑 → 成功。"""
    prov = HealProvider(["err:" + ERR_429] * 3 + [H.text_round("## 结论\n好了")])   # 1+2 次流重试全败才算一轮失败
    mgr = _manager(tmp_path, prov)
    events, emit = await _emit_collector()
    out = await mgr.task("做调研", subagent_type="general", emit=emit)
    assert out.startswith("## 结论\n好了"), out
    assert "（自愈：中断 1 次后续跑完成——限流 429）" in out
    # 第 1 轮：error chunk × (1 + STREAM_RETRY_MAX 2) 次调用；续跑 1 次调用
    assert len(prov.calls) == 4
    cont = _last_user_text(prov.calls[3])
    assert cont.startswith("【系统·自愈续跑】") and "限流 429" in cont
    # 续跑建立在同一子会话之上：messages 里带着第 1 轮的原 prompt
    assert any("做调研" in _last_user_text(c) for c in prov.calls[:3])
    assert prov.calls[3][:-1] != [] and any(
        getattr(b, "text", "") == "做调研" for m in prov.calls[3] for b in m.content)
    # UI 实况文字卡 + 派发账痕迹
    notices = [e for e in events if e.get("type") == "subagent_text" and "【自愈续跑 1/3】" in e.get("text", "")]
    assert notices and "限流 429" in notices[0]["text"]
    end = [e for e in events if e.get("type") == "subagent_end"][0]
    assert end["status"] == "success" and end["heal_attempts"] == 1 and end["heal_trail"] == ["限流 429"]
    assert end["error"].startswith("自愈续跑 1 次后成功")
    assert mgr.dispatch_log[-1]["status"] == "success" and mgr.dispatch_log[-1]["heal"] == 1
    tr = [e for e in events if e.get("type") == "tool_result"][0]
    assert tr["block"].is_error is False


async def test_task_continues_after_max_turns(tmp_path):
    """撞轮次上限：grace 收尾后不交给 lead，续跑接着做。"""
    script = [H.tool_round("t1", "Echo", {"msg": "a"}), H.tool_round("t2", "Echo", {"msg": "b"}),
              H.text_round("grace：先写到一半"), H.text_round("## 结论\n做完了")]
    prov = HealProvider(script)
    mgr = _manager(tmp_path, prov, tools={"Echo": H.EchoTool()})
    out = await mgr.task("一直调", subagent_type="general", max_turns=2)
    assert out.startswith("## 结论\n做完了") and "（自愈：中断 1 次后续跑完成——轮次上限）" in out
    assert "【系统·自愈续跑】" in _last_user_text(prov.calls[-1]) and "轮次上限" in _last_user_text(prov.calls[-1])


async def test_task_gives_up_after_heal_max(tmp_path):
    prov = HealProvider(["err:" + ERR_429] * 12)
    mgr = _manager(tmp_path, prov)
    events, emit = await _emit_collector()
    out = await mgr.task("永远 429", subagent_type="general", emit=emit)
    assert out.startswith("（子代理未正常结束：error_during_execution")
    assert "（已自动续跑 3 次仍失败——限流 429；限流 429；限流 429）" in out
    assert len(prov.calls) == 4 * 3            # 4 轮 × 每轮 1+2 次流重试
    end = [e for e in events if e.get("type") == "subagent_end"][0]
    assert end["status"] == "error_during_execution" and end["heal_attempts"] == 3
    assert [e for e in events if e.get("type") == "tool_result"][0]["block"].is_error is True


async def test_heal_disabled_by_zero(tmp_path):
    prov = HealProvider(["err:" + ERR_429] * 3 + [H.text_round("不该跑到这里")])
    out = await _manager(tmp_path, prov, heal_max=0).task("x", subagent_type="general")
    assert "子代理未正常结束" in out and "自愈" not in out and "不该跑到这里" not in out
    assert len(prov.calls) == 3


async def test_no_heal_for_billing_429(tmp_path):
    """没余额：续跑只是空转——如实报错。"""
    prov = HealProvider(["err:HTTPStatusError: HTTP 429: 余额不足或无可用资源包,请充值。"] * 3)
    out = await _manager(tmp_path, prov).task("x", subagent_type="general")
    assert "子代理未正常结束" in out and "自愈" not in out and len(prov.calls) == 3


async def test_configured_budget_is_total_and_timeout_not_healed(tmp_path):
    """配了预算：超时不续跑；预算是整次派发（含续跑）的总预算，不翻倍。"""
    prov = HealProvider(["err:" + ERR_429] * 3)
    sleepy = _Sleepy()

    class _Two:
        model_name = "two"

        def __init__(self):
            self.i = 0

        async def chat(self, *a, **k):
            self.i += 1
            inner = prov if self.i <= 3 else sleepy
            async for c in inner.chat(*a, **k):
                yield c

    two = _Two()
    mgr = _manager(tmp_path, two, task_timeout_s=1.0)
    t0 = time.time()
    out = await mgr.task("x", subagent_type="general")
    assert out.startswith("【部分成果｜超时 1s") and time.time() - t0 < 2.5
    assert "已自动续跑 1 次仍失败" in out          # 续跑过一次的事实如实留在尾注
    assert mgr.dispatch_log[-1]["status"] == "timeout" and mgr.dispatch_log[-1]["heal"] == 1


# ---------------------------------------------------------------- 不限时

def test_default_unlimited_reaches_loop_fuse(tmp_path):
    from helmopc.core.subagent import TaskTool
    assert resolve_task_timeout() is None and DEFAULT_MAX_TURNS == 100
    tool = TaskTool(_manager(tmp_path, HealProvider([])))
    assert tool.timeout_for({"prompt": "x"}) == float("inf")   # loop：inf or 300 → inf
    mgr = _manager(tmp_path, HealProvider([]))
    assert mgr._effective_max_turns({"max_turns": 0}, None) is None   # def 0 = 不限
    assert mgr._effective_max_turns({"max_turns": 0}, 7) == 7         # 入参给了按入参
    assert mgr._effective_max_turns({}, None) == 100
    assert mgr._effective_max_turns({"max_turns": 9999}, None) == 400


# ---------------------------------------------------------------- 不限时的活性兜底：零输出判死

class _HangAfterText:
    """第 1 次 chat：吐一片 text 后挂死（首片已到，provider read=None 无限等）；之后正常。"""

    model_name = "hang"

    def __init__(self):
        self.calls = 0

    async def chat(self, messages, tools, system, *, stream=True, model=None, use_cache=True):
        if "长期记忆" in _last_user_text(list(messages)):   # 回合后记忆抽取不计
            for c in H.text_round("[]"):
                yield c
            return
        self.calls += 1
        if self.calls == 1:
            yield Chunk(kind="text_delta", text="开头一片")
            await asyncio.sleep(30)
        for c in H.text_round("## 结论\n活过来了"):
            yield c


async def test_idle_guard_kills_hung_stream_and_heals(tmp_path, monkeypatch):
    """不限时 + 流中途挂死：零输出看门狗判死 → 按瞬时故障续跑 → 成功。"""
    import helmopc.core.subagent as sub_mod
    monkeypatch.setattr(sub_mod, "SUBAGENT_IDLE_GUARD_S", 0.2)
    monkeypatch.setattr(sub_mod, "SUBAGENT_IDLE_POLL_S", 0.05)
    prov = _HangAfterText()
    events, emit = await _emit_collector()
    t0 = time.time()
    out = await _manager(tmp_path, prov).task("x", subagent_type="general", emit=emit)
    assert time.time() - t0 < 5
    assert out.startswith("## 结论\n活过来了") and "（自愈：中断 1 次后续跑完成——网关超时/断连）" in out
    assert prov.calls == 2
    end = [e for e in events if e.get("type") == "subagent_end"][0]
    assert end["status"] == "success" and end["heal_trail"] == ["网关超时/断连"]


def test_idle_verdict_is_transient():
    v = heal_verdict(_err("provider error: 网关挂死判死（子代理零输出 >1800s）"), 3, 0)
    assert v is not None and v.reason == "网关超时/断连"
