"""平台侧 Task 子代理超时可配（档案 task_timeout_s → helmopc --task-timeout）。

链路：registry.yaml `task_timeout_s`（管理面「收敛度」第四键，留空=跟随引擎）
与会话参数 `params.task_timeout_s` → params.effective → TurnCall.task_timeout_s
→ engines/helmopc.py build_argv 的 `--task-timeout SECONDS`。引擎侧语义见
tests/test_task_timeout_config.py（入参只能调小 > 旗标 > 环境变量 > 缺省）。

红线：缺省（未配置）**不传旗标**——控制面可经 engines.helmopc.bin /
HELMOPC_ENGINE_BIN 指到不认该旗标的旧引擎，无条件传会让每一轮都报
unrecognized arguments。
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

# ---------------------------------------------------------------- 两边缺省对齐

def test_engine_default_mirrors_engine_constant():
    """平台复写的引擎缺省必须等于引擎常量（平台不 import 引擎内部，靠对赌防漂移）。"""
    from helmopc.constants import TASK_TIMEOUT_S
    from helmopc_webui import settings_admin
    assert settings_admin.TASK_TIMEOUT_ENGINE_DEFAULT_S == TASK_TIMEOUT_S


# ---------------------------------------------------------------- 档案与设置面

def _setup_registry(tmp, body: str):
    import helmopc_webui.config as config_mod
    import helmopc_webui.profile as profile_mod
    orig = config_mod.ROOT
    config_mod.ROOT = tmp
    d = tmp / "profiles"
    d.mkdir(exist_ok=True)
    (d / "registry.yaml").write_text(body)
    (d / "researcher.md").write_text("# 正文\n")
    profile_mod.reset_cache()
    return profile_mod, lambda: (setattr(config_mod, "ROOT", orig),
                                 profile_mod.reset_cache())


@pytest.fixture
def sa(tmp_path):
    import helmopc_webui.settings_admin as mod
    _, teardown = _setup_registry(tmp_path, (
        "profiles:\n"
        "  researcher:\n"
        "    description: 研究员\n"
        "    timeout_s: 1200\n"
        "    stall_timeout_s: 900\n"
    ))
    yield mod
    teardown()


def test_profile_reads_task_timeout_and_defaults_to_none(tmp_path):
    profile_mod, teardown = _setup_registry(tmp_path, (
        "profiles:\n"
        "  researcher:\n"
        "    description: 研究员\n"
        "    task_timeout_s: 1800\n"
        "  coder:\n"
        "    description: 开发\n"
    ))
    try:
        assert profile_mod.get("researcher").task_timeout_s == 1800
        assert profile_mod.get("coder").task_timeout_s is None      # 未设=跟随引擎
        assert profile_mod.PROFILE_DEFAULTS["task_timeout_s"] is None
    finally:
        teardown()


def test_settings_expose_fourth_key_and_engine_default(sa):
    s = sa.get_settings()
    assert s["convergence_defaults"]["task_timeout_s"] is None
    assert s["task_timeout_engine_default_s"] == 0    # 引擎缺省不限（0）
    row = {p["name"]: p for p in s["convergence"]}["researcher"]
    assert "task_timeout_s" in row and row["task_timeout_s"] is None


def test_put_convergence_write_clear_and_bounds(sa, tmp_path):
    import yaml as _y
    reg = tmp_path / "profiles" / "registry.yaml"
    out = sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": 1800}}})
    assert {p["name"]: p for p in out["profiles"]}["researcher"]["task_timeout_s"] == 1800
    assert _y.safe_load(reg.read_text())["profiles"]["researcher"]["task_timeout_s"] == 1800
    # 取值域两端可用（与引擎 resolve_task_timeout 对齐：0 < v ≤ 86400）
    for v in (30, 86400):
        sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": v}}})
    # 留空 / null / 0 = 跟随引擎缺省 → 键移除（不是写 0：0 在引擎侧是坏值）
    for blank in (None, "", 0):
        sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": 1800}}})
        sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": blank}}})
        assert "task_timeout_s" not in _y.safe_load(reg.read_text())["profiles"]["researcher"]
    # 兄弟键不受影响
    assert _y.safe_load(reg.read_text())["profiles"]["researcher"]["timeout_s"] == 1200


@pytest.mark.parametrize("bad", [29, 86401, -5])
def test_put_convergence_rejects_out_of_range(sa, bad):
    with pytest.raises(ValueError, match="task_timeout_s 需在 30-86400 秒"):
        sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": bad}}})


def test_put_convergence_rejects_non_numeric(sa):
    """非数字与兄弟键同语义：int() 抛 ValueError → 路由映射 400（不落盘）。"""
    with pytest.raises(ValueError):
        sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": "abc"}}})


def test_reset_pops_task_timeout_too(sa, tmp_path):
    import yaml as _y
    sa.put_convergence({"profiles": {"researcher": {"task_timeout_s": 1800}}})
    out = sa.put_convergence({"reset": ["researcher"]})
    entry = _y.safe_load((tmp_path / "profiles" / "registry.yaml").read_text())["profiles"]["researcher"]
    assert entry == {"description": "研究员"}                    # 条目保留，四键全弹
    assert {p["name"]: p for p in out["profiles"]}["researcher"]["task_timeout_s"] is None


async def test_convergence_api_carries_task_timeout(client):
    """API 面：PUT 回显 + GET 快照都带第四键（前端「收敛度」表靠它渲染）。"""
    from helmopc_webui import profile as profile_mod
    from helmopc_webui.config import behavior_file as _bf
    reg_path = _bf("profiles", "registry.yaml")
    orig_text = reg_path.read_text()
    try:
        r = await client.put("/api/settings/convergence",
                             json={"profiles": {"researcher": {"task_timeout_s": 5400}}})
        assert r.status_code == 200, r.text
        conv = {x["name"]: x for x in r.json()["profiles"]}
        assert conv["researcher"]["task_timeout_s"] == 5400
        assert profile_mod.get("researcher").task_timeout_s == 5400
        s = (await client.get("/api/settings")).json()
        assert {x["name"]: x for x in s["convergence"]}["researcher"]["task_timeout_s"] == 5400
        assert s["task_timeout_engine_default_s"] == 0    # 引擎缺省不限（0）
        # 越界 → 400
        r = await client.put("/api/settings/convergence",
                             json={"profiles": {"researcher": {"task_timeout_s": 10}}})
        assert r.status_code == 400
    finally:
        reg_path.write_text(orig_text)
        profile_mod.reset_cache()


# ---------------------------------------------------------------- 会话参数

def test_params_validate_task_timeout():
    from helmopc_webui import params as params_mod
    assert "task_timeout_s" in params_mod.ALLOWED
    out = json.loads(params_mod.validate({"task_timeout_s": 1800}))
    assert out == {"task_timeout_s": 1800}
    assert json.loads(params_mod.validate({"task_timeout_s": 0})) == {"task_timeout_s": 0}   # 0 = 不限
    for v in (29, 86401, "600", True, 600.5):
        with pytest.raises(ValueError, match="task_timeout_s 需为 0 或 30-86400"):
            params_mod.validate({"task_timeout_s": v})
    # null = 清除覆盖（跟随 profile）
    assert params_mod.validate({"task_timeout_s": None}) is None


@pytest.mark.parametrize("key", ["task_timeout_s", "timeout_s", "stall_timeout_s"])
@pytest.mark.parametrize("edge", [30, 86400])
def test_params_timeout_keys_accept_both_boundaries(key, edge):
    """取值域两端必须真能存进去（下界 30 尤其：突变 30→31 时没有任何用例会红）。"""
    from helmopc_webui import params as params_mod
    assert json.loads(params_mod.validate({key: edge})) == {key: edge}


@pytest.mark.parametrize("key", ["task_timeout_s", "timeout_s", "stall_timeout_s"])
def test_params_timeout_keys_reject_just_below_lower_bound(key):
    from helmopc_webui import params as params_mod
    with pytest.raises(ValueError, match="30-86400"):
        params_mod.validate({key: 29})


def test_params_effective_chain():
    from helmopc_webui import params as params_mod
    from helmopc_webui import profile as profile_mod
    prof = profile_mod.Profile(name="x", task_timeout_s=1800)
    assert params_mod.effective(prof, {})["task_timeout_s"] == 1800        # 跟 profile
    assert params_mod.effective(prof, {"task_timeout_s": 900})["task_timeout_s"] == 900
    bare = profile_mod.Profile(name="bare")        # 未设 = None = 引擎缺省
    assert params_mod.effective(bare, {})["task_timeout_s"] is None        # 引擎缺省
    assert params_mod.defaults(prof)["task_timeout_s"] == 1800


# ---------------------------------------------------------------- 引擎 argv

def _call(**kw):
    from helmopc_webui.claude_runner import TurnCall
    base = dict(prompt="PROMPT", cwd=Path("/tmp/ws"), session_id=str(uuid.uuid4()),
                resume=False, effort="high", model=None, engine="helmopc")
    base.update(kw)
    return TurnCall(**base)


def test_helmopc_argv_carries_task_timeout_when_configured():
    from helmopc_webui.engines import ENGINES
    cmd, _ = ENGINES["helmopc"].build_argv(_call(task_timeout_s=1800))
    assert cmd[cmd.index("--task-timeout") + 1] == "1800"
    assert cmd.index("--task-timeout") < cmd.index("--")            # 全部旗标在 -- 之前
    assert cmd[-1] == "PROMPT"                                      # argv[-1] 契约不变


def test_helmopc_argv_omits_task_timeout_when_unset():
    """未配置不传旗标：指到不认该旗标的旧引擎的部署零影响（缺省路径零噪声）。"""
    from helmopc_webui.engines import ENGINES
    for call in (_call(), _call(task_timeout_s=None), _call(task_timeout_s=0)):
        cmd, _ = ENGINES["helmopc"].build_argv(call)
        assert "--task-timeout" not in cmd


def test_claude_argv_never_carries_task_timeout():
    """claude CLI 没有这个旗标：配了也不传（传了整轮报错）。"""
    from helmopc_webui.engines import ENGINES
    cmd, _ = ENGINES["claude"].build_argv(_call(engine="claude", task_timeout_s=1800))
    assert "--task-timeout" not in cmd


def test_config_engines_task_timeout_is_not_a_dead_key():
    """config.yaml `engines.helmopc.task_timeout_s` 必须真进配置对象——平台的节加载
    对未知键是静默忽略的，只写文档不接消费点就是「写了个寂寞」。"""
    from helmopc_webui.config import EnginesConfig, _apply_section
    cfg = EnginesConfig()
    _apply_section(cfg, {"helmopc": {"task_timeout_s": 2400}})
    assert cfg.helmopc.task_timeout_s == 2400
    bare = EnginesConfig()
    _apply_section(bare, {"helmopc": {"task_timeout_s": None}})     # 裸键=未配置
    assert bare.helmopc.task_timeout_s is None


def test_config_engines_task_timeout_feeds_engine_env(monkeypatch):
    """部署级缺省走环境变量层：build_env 注入 HELMOPC_TASK_TIMEOUT_S，argv 面零噪声；
    档案/会话参数的显式值另走旗标（引擎侧旗标优先于环境变量）。"""
    from helmopc.constants import TASK_TIMEOUT_ENV
    from helmopc_webui.engines import ENGINES
    per = "helmopc_webui.config.CONFIG.engines.helmopc.task_timeout_s"
    monkeypatch.setattr(per, 1800)
    cmd, env = ENGINES["helmopc"].build_argv(_call())
    assert env[TASK_TIMEOUT_ENV] == "1800" and "--task-timeout" not in cmd
    cmd, env = ENGINES["helmopc"].build_argv(_call(task_timeout_s=900))
    assert cmd[cmd.index("--task-timeout") + 1] == "900"
    assert env[TASK_TIMEOUT_ENV] == "1800"                        # 两层同在，引擎自己分优先级
    monkeypatch.setattr(per, None)                                 # 未配置不注入
    _, env = ENGINES["helmopc"].build_argv(_call())
    assert TASK_TIMEOUT_ENV not in env


def test_old_engine_without_flag_is_untouched_by_default_path(monkeypatch, tmp_path):
    """端到端缺省路径：假引擎（不认 --task-timeout，照 argparse 报错）在未配置时
    照常跑通——证明缺省不带新旗标。"""
    import subprocess
    import sys

    from helmopc_webui.engines import ENGINES
    fake = tmp_path / "old-loadn.py"
    fake.write_text(
        "import sys\n"
        "if '--task-timeout' in sys.argv:\n"
        "    sys.stderr.write('loadn: error: unrecognized arguments: --task-timeout\\n')\n"
        "    sys.exit(2)\n"
        "sys.exit(0)\n")
    shim = tmp_path / "old-loadn"            # 引擎 bin 是单个可执行路径（不是命令行）
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
    shim.chmod(0o755)
    monkeypatch.setattr("helmopc_webui.config.CONFIG.engines.helmopc.bin", None)
    monkeypatch.setenv("HELMOPC_ENGINE_BIN", str(shim))
    monkeypatch.setattr("helmopc_webui.engines.helmopc.HelmopcSpec.build_env",
                        lambda self: {})
    for call, want in ((_call(), 0), (_call(task_timeout_s=1800), 2)):
        cmd, _ = ENGINES["helmopc"].build_argv(call)
        r = subprocess.run(cmd, capture_output=True, timeout=20)
        assert r.returncode == want
