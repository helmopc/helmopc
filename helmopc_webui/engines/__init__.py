"""引擎注册表：claude | helmopc（默认候选）| opencode。旧引擎名 loadn 在 resolve() 归一为 helmopc
（数据在启动时由 db.migrate_engine_ids 幂等迁移；hahaness 已于 rev19 退役）。

选择序：profile.engine > CONFIG.engines.default；未知名 log 警告回落 claude。
（旧引擎名 hahaness 已于 db rev19 全量数据迁移后退役。）
"""
from __future__ import annotations

from ..config import CONFIG
from ..util import get_logger
from .base import EngineSpec
from .base import EventAdapter as EventAdapter
from .claude import ClaudeSpec
from .claude import resolve_claude_bin as resolve_claude_bin
from .helmopc import HelmopcSpec
from .opencode import OpencodeSpec

log = get_logger(__name__)

ENGINES: dict[str, EngineSpec] = {
    "claude": ClaudeSpec(),
    "helmopc": HelmopcSpec(),
    # opencode 能力位速览：supports_transcript=False（判死只剩 stdout 一路）｜
    # max_turns_flag=False（无 --max-turns，靠 timeout_s 收敛）｜
    # session_id_domain="any"（ses_… 非 UUID，轮换=空串 fresh）｜
    # 有状态适配器（NDJSON→stream-json，result 恒在 finalize 合成）
    "opencode": OpencodeSpec(),
}


ENTRYPOINT_GROUP = "helmopc.webui.engines"   # 第三方引擎挂载 entry point 组
LEGACY_ENTRYPOINT_GROUPS = ("loadn.webui.engines",)   # 旧组名仍读（第三方包不必立刻改）读）


def load_entrypoint_engines(registry: dict | None = None) -> list[str]:
    """第三方引擎挂载：entry point 组 ``helmopc.webui.engines``（兼容旧组名 ``loadn.webui.engines``）。

    外部包在自身 pyproject 声明::

        [project.entry-points."helmopc.webui.engines"]
        myagent = "my_pkg.engine:MySpec"

    值须是 EngineSpec 实例（或返回它的零参 callable）。加载失败只告警
    不炸平台（第三方代码不该能挡住启动）。返回成功挂载的名字。
    """
    import warnings
    from importlib.metadata import entry_points
    target = registry if registry is not None else ENGINES
    loaded: list[str] = []
    try:
        eps = [*entry_points(group=ENTRYPOINT_GROUP), *entry_points(group=LEGACY_ENTRYPOINT_GROUPS[0])]
    except Exception:                      # noqa: BLE001 — 老 Python 兼容
        return loaded
    for ep in eps:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                obj = ep.load()
            spec = obj() if callable(obj) and not isinstance(obj, EngineSpec) else obj
            if isinstance(spec, EngineSpec):
                target[ep.name] = spec
                loaded.append(ep.name)
                log.info("第三方引擎挂载：%s (%s)", ep.name, ep.value)
            else:
                log.warning("entry point %s 不是 EngineSpec，跳过", ep.name)
        except Exception:                  # noqa: BLE001
            log.warning("第三方引擎 %s 加载失败（忽略）", ep.name, exc_info=True)
    return loaded


load_entrypoint_engines()   # import 即挂载（含测试收集路径）


def default_engine() -> str:
    d = normalize_engine(CONFIG.engines.default) or "claude"     # 配置里写旧名 loadn 也认
    return d if d in ENGINES else "claude"


LEGACY_ENGINE_ALIASES = {"loadn": "helmopc"}     # 旧引擎名（0.8.x 过渡；DB/配置里的 loadn 归一到 helmopc）


def normalize_engine(name: str | None) -> str | None:
    return LEGACY_ENGINE_ALIASES.get(name, name) if name else name


def resolve(engine: str | None) -> EngineSpec:
    name = normalize_engine(engine) or default_engine()
    spec = ENGINES.get(name)
    if spec is None:
        log.warning("未知引擎 %s，回落 claude", name)
        spec = ENGINES["claude"]
    return spec
