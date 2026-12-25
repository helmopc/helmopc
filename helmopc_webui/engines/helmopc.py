"""loadn 引擎：自研原生 agent 引擎（monorepo loadn/ 包）的子进程接缝。

flag 面与 claude CLI 刻意同构（-p --verbose --output-format stream-json …），
事件流原生 stream-json（恒等适配器）——webui 的判死/记账/SSE 外层零改动。
loadn 侧契约详见 helmopc/cli/ 与 docs/PROTOCOL.md：argv[-1]=PROMPT、session flag
恒 --session-id/--resume、"Session ID already in use" 同文案错误（复用 engine
的 fresh→resume 翻转分支）。R1 起不再注入 PYTHONPATH=CODE_ROOT——引擎经
console_script/pip 解析（v1.1 §4.3）。
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from helmopc.constants import TASK_TIMEOUT_ENV

from ..config import CONFIG
from .base import EngineSpec, summarize_transcript_tail
from .claude import _uuid_or_new

if TYPE_CHECKING:
    from ..claude_runner import TurnCall


from helmopc import loadn_home as _lh


def loadn_home() -> Path:
    """HelmOPC 引擎数据根（transcript/session.db 落点）；HELMOPC_HOME/HELMOPC_HOME 覆盖（测试隔离），
    默认目录新装 ~/.helmopc、老装 ~/.loadn（见 loadn.resolve_home）。"""
    return _lh()


class HelmopcSpec(EngineSpec):
    name = "helmopc"

    def resolve_bin(self) -> str | list[str]:
        override = (CONFIG.engines.helmopc.bin
                    or os.environ.get("HELMOPC_ENGINE_BIN"))
        if override:
            return override
        which = shutil.which("helmopc") or shutil.which("loadn")   # 新名优先、旧名兜底（T2 改名）
        if which:
            return which
        # 本进程同 venv 兜底（webui 与引擎同环境安装的常见形态）。helm/opc 两个短别名只在
        # 同 venv 认——PATH 上的 helm 可能是 Kubernetes helm、opc 可能是别家工具，不能用 which 取。
        for name in ("helmopc", "loadn", "helm", "opc"):
            sibling = Path(sys.executable).parent / name
            if sibling.exists():
                return str(sibling)
        return [sys.executable, "-m", "helmopc"]

    def build_env(self) -> dict:
        # R1 起 clearenv 白名单的起点：不再注入 PYTHONPATH hack。
        # init 批：config.yaml engines.helmopc 端点/密钥 → 引擎 env（provider_
        # config 环境层优先级高于进程继承——config.yaml 配置真正生效）。
        # provider 一并注入（v0.7.89 修：此前只注入 base_url/api_key，init 模板
        # 推荐的 `provider: openai_compat` 写了等于没写——引擎按默认 anthropic
        # 协议打 /api/paas/v4 端点 404；2026-12-08 全新安装实证）。
        env = {}
        e = CONFIG.engines.helmopc
        if e.provider:
            env["HELMOPC_PROVIDER"] = e.provider
        if e.base_url:
            env["HELMOPC_BASE_URL"] = e.base_url
        if e.api_key:
            env["HELMOPC_API_KEY"] = e.api_key
        # Task 子代理单次超时的部署级缺省：档案/会话参数配置时另传 --task-timeout
        # （显式旗标优先于环境变量，见 build_argv）
        if getattr(e, "task_timeout_s", None):
            env[TASK_TIMEOUT_ENV] = str(int(e.task_timeout_s))
        return env

    def _call_env(self, call: TurnCall) -> dict:
        """每轮引擎 env（团队控制面，2026-12-16）：Task schema 员工表详略、完工门、
        预算/评审态——都是 HELMOPC_ 前缀，经 spawn 白名单放行；非 team 会话只下发
        compact（24 人职责表 ≈3k token 不再每轮进所有会话的 schema）。"""
        env: dict = {}
        if getattr(call, "task_type_help", None):
            env["HELMOPC_TASK_TYPE_HELP"] = str(call.task_type_help)
        if getattr(call, "team_gate", False):
            env["HELMOPC_TEAM_GATE"] = "1"
        for k, v in (getattr(call, "engine_env", None) or {}).items():
            if v is not None:
                env[str(k)] = str(v)
        return env

    def build_argv(self, call: TurnCall) -> tuple[list[str], dict]:
        binp = self.resolve_bin()
        if not isinstance(binp, list):
            binp = [binp]        # str 路径包一层（防 *str 逐字符解包）
        cmd = [*binp, "-p",
               "--verbose",
               "--output-format", "stream-json",
               "--dangerously-skip-permissions",
               "--permission-mode", "bypassPermissions",
               "--effort", call.effort or CONFIG.claude.effort,
               ]
        cmd += list(CONFIG.engines.helmopc.extra_args or [])
        model = call.model or CONFIG.claude.model or CONFIG.engines.helmopc.model
        if model:
            cmd += ["--model", model]
        if call.max_turns:
            cmd += ["--max-turns", str(call.max_turns)]
        # Task 子代理单次超时：档案/会话显式配置才传（缺省 None=引擎自己的
        # 缺省或 HELMOPC_TASK_TIMEOUT_S；也保证指到不认该旗标的旧引擎时零影响）
        if getattr(call, "task_timeout_s", None):
            cmd += ["--task-timeout", str(call.task_timeout_s)]
        # 双重压缩协调：外层轮换（rotate_input_tokens）已设 → 禁 loadn 内压；
        # engines.no_compact 显式覆盖两头（True 恒禁 / False 恒放行）。
        no_compact = CONFIG.engines.no_compact
        if no_compact is None:
            no_compact = call.rotate_input_tokens is not None
        if no_compact:
            cmd += ["--no-compact"]
        # off 档执行域门（第 4 起实证 2026-10-10）：settings deny 只拦调用，
        # 模型仍被 ToolSearch enum 里的容器 bash 广告吸走、deny 后原地重试
        # 3 次放弃——argv 直通引擎 disallow 四层同拒（面不注入/索引不广告/
        # 物化即拒带改道路标/调用兜底），冷启动不再看见诱饵。
        for t in (call.disallowed_tools or []):
            cmd += ["--disallowedTools", t]
        session = _uuid_or_new(call.session_id)
        if call.resume:
            cmd += ["--resume", session]
        else:
            cmd += ["--session-id", session]
        cmd += ["--", call.prompt]   # 三轮修：-- 终结符（单词消息
        env = self.build_env()          # 不被当 flag 劫持——argv[-1] 契约）
        # 随时插话（steering）：宿主把用户插话追加进 workspace 的
        # .steer.<sid>.jsonl（带 sid 段——共享工作区多任务并发时插话不串台），
        # loadn 主循环每轮 LLM 调用前轮询注入——运行中的消息不等排队。
        env["HELMOPC_STEER_FILE"] = str(Path(call.cwd) / f".steer.{call.sid}.jsonl")
        env.update(self._call_env(call))
        return cmd, env

    def transcript_age(self, session_id: str) -> float | None:
        try:
            p = loadn_home() / "sessions" / session_id / "transcript.jsonl"
            return time.time() - p.stat().st_mtime if p.exists() else None
        except OSError:
            return None

    def transcript_path(self, session_id: str):
        """引擎 transcript 路径（engine._transcript_bytes 按字节判轮换用；不存在由调用方判）。"""
        return loadn_home() / "sessions" / session_id / "transcript.jsonl"

    def session_tail(self, session_id: str, *, max_chars: int = 1800) -> str:
        # 缺文件 → ''（summarize 内 OSError 兜底）
        return summarize_transcript_tail(
            loadn_home() / "sessions" / session_id / "transcript.jsonl",
            max_chars=max_chars)
