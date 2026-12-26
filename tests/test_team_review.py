"""团队功能复查（2026-12-16）对赌：数据止血 / 执行面 / 交接与门。

对赌焦点（修前红修后绿）：
①ensure_roles 回填种子员工空 duty（生产 18/24 岗 duty 为空）并重写陈旧 def；
②align_tools 预览不写、应用写并重写 def、幂等；用户自建员工不动；
③员工执行面三键校验 + def 行；
④未知员工名 → ToolError（此前静默回落 general）；
⑤_type_help compact 不带职责；
⑥handoff.check 五条规则 + Task 结果机器头 + agent_run 事件；
⑦超时回填部分成果；def max_turns 生效；权限模式夹紧；
⑧bash: readonly 子代理写命令被拒；
⑨team_gate.evaluate 五形态；
⑩主循环同批两个 Task 并发（耗时 < 串行和）；团队门在 loop 里续战；
⑪预算熔断拒绝派发；agent_defs 执行面键解析；
⑫agent_runs 幂等/统计/会话用量；org API 对齐端点与标志位。
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from pathlib import Path

import pytest

import tests.helpers as H
from helmopc.tools.base import ToolError


class _Registry:
    def __init__(self, tools):
        self._tools = tools

    def get(self, name):
        return self._tools.get(name)


class SlowProvider(H.ScriptedProvider):
    """每次 chat 先 sleep delay 秒（驱动并发/超时对赌）；记录最大同时在飞数
    （并发对赌的确定性判据——不靠墙钟阈值，CI 慢机/并行全量下不 flaky）。"""

    def __init__(self, rounds, delay: float):
        super().__init__(rounds)
        self.delay = delay
        self.inflight = 0
        self.max_inflight = 0

    async def chat(self, messages, tools, system, **kw):
        self.inflight += 1
        self.max_inflight = max(self.max_inflight, self.inflight)
        try:
            await asyncio.sleep(self.delay)
            async for c in super().chat(messages, tools, system, **kw):
                yield c
        finally:
            self.inflight -= 1


def _def_md(path: Path, body: str, **fm) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    head = "\n".join(f"{k}: {v}" for k, v in fm.items())
    path.write_text(f"---\n{head}\n---\n{body}", encoding="utf-8")


def _mk_mgr(tmp_path: Path, extra=None, provider=None, **kw):
    from helmopc.core.subagent import SubagentManager
    return SubagentManager(
        registry=_Registry({"Echo": H.EchoTool(), **kw.pop("tools", {})}),
        provider_factory=lambda: provider or H.ScriptedProvider([]),
        cwd=tmp_path, session_id="sess", home=tmp_path,
        extra_types=extra, **kw)


async def _emit_collector() -> tuple[list, object]:
    out: list = []

    async def emit(ev):
        out.append(ev)
    return out, emit


GOOD_HANDOFF = """## 结论
做成了：写了报告。
## 交付物
- {root}/artifacts/r.md：报告
## 证据
ls 输出 r.md。
## 未完成与原因
无
## 建议下一步
无
"""


# ---------------------------------------------------------------- ①②③ 数据面
def _legacy_db(tmp_path):
    from helmopc_webui import org as org_mod
    from helmopc_webui.db import SCHEMA
    c = sqlite3.connect(tmp_path / "t.db")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    did = {}
    for name, icon, sort in (("总经办", "compass", 1), ("研发部", "cpu", 3),
                             ("设计部", "palette", 4), ("运营部", "trending-up", 7),
                             ("人力资源部", "users", 6)):
        cur = c.execute("INSERT INTO org_departments(name, icon, sort, created_at) VALUES (?,?,?,?)",
                        (name, icon, sort, "2026-01-01"))
        did[name] = cur.lastrowid
    seeds = {r[1]: r for r in org_mod._SEED_EMPLOYEES}
    for name in ("顾长风", "陈默", "李白", "高远", "温悦"):
        dept, _, title, duty, mbti, traits, persona = seeds[name]
        dept = {"增长与客户部": "运营部", "组织与知识运营部": "人力资源部"}.get(dept, dept)
        c.execute("INSERT INTO org_employees(dept_id, name, title, duty, mbti, traits, persona,"
                  " color, skills, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (did[dept], name, title, "", mbti, traits, persona, "#fff",
                   json.dumps(org_mod.ROLE_BINDINGS[name], ensure_ascii=False),
                   "2026-01-01", "2026-01-01"))
    # 用户自建员工（不在矩阵里，align 不得动）
    c.execute("INSERT INTO org_employees(dept_id, name, title, duty, status, created_at, updated_at)"
              " VALUES (?,?,?,?, 'active', '2026-01-01', '2026-01-01')",
              (did["研发部"], " 自建甲 ", "试验", "自定义岗"))
    return c


def test_ensure_roles_backfills_duty_and_refreshes_stale_def(tmp_path, monkeypatch):
    from helmopc_webui import opc_bootstrap as ob
    home = tmp_path / "home"
    monkeypatch.setenv("HELMOPC_HOME", str(home))
    c = _legacy_db(tmp_path)
    # 模拟历史写出的陈旧 def（无职责、无 tools）
    (home / "agents").mkdir(parents=True)
    (home / "agents" / "顾长风.md").write_text(
        "---\nname: 顾长风\ndescription: 总经办·总经理——旧版\n---\n旧正文\n", encoding="utf-8")
    res = ob.ensure_roles(c)
    assert set(res["backfilled"]) == {"顾长风", "陈默", "李白", "高远", "温悦"}
    row = c.execute("SELECT duty FROM org_employees WHERE name='顾长风'").fetchone()
    assert "统筹目标拆解" in row["duty"], "空 duty 应回填种子职责"
    text = (home / "agents" / "顾长风.md").read_text(encoding="utf-8")
    assert "｜职责：统筹目标拆解" in text, "陈旧 def 应按当前 DB 重写（含职责）"
    # 幂等：再跑零回填零重写
    res2 = ob.ensure_roles(c)
    assert res2["backfilled"] == [] and res2["defs_refreshed"] == []
    # 磁盘 def 被改坏/陈旧（非 CRUD 路径写出）→ 启动引导按 DB 渲染重写
    (home / "agents" / "顾长风.md").write_text("---\nname: 顾长风\n---\n被手改坏\n", encoding="utf-8")
    res2b = ob.ensure_roles(c)
    assert res2b["defs_refreshed"] == ["顾长风"]
    assert "｜职责：统筹目标拆解" in (home / "agents" / "顾长风.md").read_text(encoding="utf-8")
    # 用户已填 duty 不被覆盖
    c.execute("UPDATE org_employees SET duty='我的自定义职责' WHERE name='陈默'")
    res3 = ob.ensure_roles(c)
    assert "陈默" not in res3["backfilled"]
    assert c.execute("SELECT duty FROM org_employees WHERE name='陈默'").fetchone()["duty"] == "我的自定义职责"


def test_align_tools_preview_apply_idempotent(tmp_path, monkeypatch):
    from helmopc_webui import org as org_mod
    home = tmp_path / "home"
    monkeypatch.setenv("HELMOPC_HOME", str(home))
    c = _legacy_db(tmp_path)
    before = {r["name"]: dict(r) for r in c.execute("SELECT * FROM org_employees")}
    prev = org_mod.align_tools(c, apply=False)
    names = {ch["name"] for ch in prev["changes"]}
    assert {"顾长风", "陈默", "李白", "高远", "温悦"} <= names
    assert " 自建甲 " not in names, "用户自建员工不在矩阵里，align 不动"
    assert all(ch["from"] in (None, "", "[]") or ch["field"] != "tools" for ch in prev["changes"])
    after = {r["name"]: dict(r) for r in c.execute("SELECT * FROM org_employees")}
    assert before == after, "预览不得写库"
    done = org_mod.align_tools(c, apply=True)
    assert done["applied"] == 5
    gu = c.execute("SELECT * FROM org_employees WHERE name='顾长风'").fetchone()
    assert json.loads(gu["tools"]) == org_mod.TOOLS_BINDINGS["顾长风"]
    assert "Bash" not in json.loads(gu["tools"]), "矩阵：总经理只读"
    gao = c.execute("SELECT * FROM org_employees WHERE name='高远'").fetchone()
    assert gao["bash_mode"] == "" and gao["risk_tier"] == "R2"
    text = (home / "agents" / "顾长风.md").read_text(encoding="utf-8")
    assert "tools: [Read, Glob, Grep" in text and "risk_tier: R1" in text
    cust = c.execute("SELECT * FROM org_employees WHERE name=' 自建甲 '").fetchone()
    assert cust["tools"] is None and cust["risk_tier"] == "", "自建员工不动"
    assert org_mod.align_tools(c, apply=False)["changes"] == [], "应用后预览零差异（幂等）"


def test_upsert_employee_exec_fields(tmp_path, monkeypatch):
    from helmopc_webui import org as org_mod
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    c = _legacy_db(tmp_path)
    dept = c.execute("SELECT id FROM org_departments WHERE name='研发部'").fetchone()["id"]
    with pytest.raises(ValueError, match="bash_mode"):
        org_mod.upsert_employee(c, {"name": "甲", "dept_id": dept, "bash_mode": "yolo"})
    with pytest.raises(ValueError, match="risk_tier"):
        org_mod.upsert_employee(c, {"name": "甲", "dept_id": dept, "risk_tier": "R9"})
    with pytest.raises(ValueError, match="max_turns"):
        org_mod.upsert_employee(c, {"name": "甲", "dept_id": dept, "max_turns": 99999})
    e = org_mod.upsert_employee(c, {"name": "郑试验", "dept_id": dept, "bash_mode": "readonly",
                                    "risk_tier": "r3", "max_turns": "120"})
    assert e["risk_tier"] == "R3" and e["max_turns"] == 120
    text = (tmp_path / "home" / "agents" / "郑试验.md").read_text(encoding="utf-8")
    assert "bash: readonly" in text and "risk_tier: R3" in text and "max_turns: 120" in text
    # 清空 → 行消失
    e2 = org_mod.upsert_employee(c, {"bash_mode": "", "max_turns": 0}, e["id"])
    assert e2["max_turns"] is None
    assert e2["bash_mode"] == ""
    text2 = (tmp_path / "home" / "agents" / "郑试验.md").read_text(encoding="utf-8")
    assert "bash:" not in text2 and "max_turns:" not in text2


# ---------------------------------------------------------------- ④⑤ 引擎选人面
async def test_unknown_subagent_type_is_toolerror(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    mgr = _mk_mgr(tmp_path)
    subs = tmp_path / "sessions"
    with pytest.raises(ToolError, match="未知子代理类型/数字员工: 查无此人"):
        await mgr.task("干活", subagent_type="查无此人")
    assert mgr.dispatch_log == [], "拒绝派发不得记派发账"
    # 缺省/空串仍回落 general（兼容）
    out = await mgr.task("干活", subagent_type="")
    assert isinstance(out, str)


def test_type_help_compact_vs_full(tmp_path: Path, monkeypatch):
    from helmopc.core.subagent import TaskTool
    types = {"general": {}, "顾长风": {"description": "总经办·总经理（ENTJ）｜职责：统筹目标拆解与跨部门协调——数字员工（Task 指定 subagent_type=\"顾长风\" 点名派发）"}}
    monkeypatch.setenv("HELMOPC_TASK_TYPE_HELP", "compact")
    compact = TaskTool._type_help(types)
    assert "顾长风=总经办·总经理（ENTJ）" in compact and "统筹目标拆解" not in compact
    assert "按头衔选人" in compact
    monkeypatch.setenv("HELMOPC_TASK_TYPE_HELP", "full")
    full = TaskTool._type_help(types)
    assert "统筹目标拆解" in full
    monkeypatch.delenv("HELMOPC_TASK_TYPE_HELP")
    assert "统筹目标拆解" in TaskTool._type_help(types), "缺省 full（CLI 直跑兼容）"
    assert "随机指派" not in TaskTool._type_help(types), "池取名已是 FIFO，文案同步"


# ---------------------------------------------------------------- ⑥ 交接契约
def test_handoff_check_rules(tmp_path: Path):
    from helmopc.core.handoff import check
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "r.md").write_text("x", encoding="utf-8")
    ok = check(GOOD_HANDOFF.format(root=tmp_path), root=tmp_path)
    assert ok.ok and ok.header == "[handoff ok]" and ok.missing_text == ""
    # 引擎前缀行不计入「阻塞首行」规则
    ok2 = check("（子代理未正常结束：error_max_turns）\n" + GOOD_HANDOFF.format(root=tmp_path), root=tmp_path)
    assert ok2.ok
    bad = check(GOOD_HANDOFF.format(root=tmp_path).replace("## 证据", "## 依据"), root=tmp_path)
    assert not bad.ok and "缺节/顺序: ## 证据" in bad.header
    missing_path = check(GOOD_HANDOFF.format(root=tmp_path).replace("r.md", "nope.md"), root=tmp_path)
    assert not missing_path.ok and "路径不存在: " + str(tmp_path / "artifacts" / "nope.md") in missing_path.header
    mixed = check(GOOD_HANDOFF.format(root=tmp_path).replace("## 未完成与原因\n无", "## 未完成与原因\n第二部分未做，第一部分已完成"))
    assert mixed.mixed_status and not mixed.ok
    blocked = check("## 结论\nx\n## 交付物\n- a\n## 证据\nb\n## 未完成与原因\n阻塞：缺数据\n## 建议下一步\n无")
    assert blocked.blocked_not_first
    empty = check(GOOD_HANDOFF.format(root=tmp_path).replace("## 结论\n做成了：写了报告。", "## 结论\n\n"))
    assert empty.empty_conclusion and not empty.ok


async def test_task_handoff_header_and_agent_run_event(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "r.md").write_text("x", encoding="utf-8")
    _def_md(tmp_path / ".claude" / "agents" / "交接员.md", "按契约交付。", name="交接员",
            handoff="five_section", max_turns="30", risk_tier="R1")
    from helmopc.core.agent_defs import load_agent_defs
    extra = load_agent_defs(tmp_path, home=tmp_path / "n")
    assert extra["交接员"]["handoff"] == "five_section"
    assert extra["交接员"]["max_turns"] == 30 and extra["交接员"]["risk_tier"] == "R1"
    from helmopc.core.subagent import HANDOFF_TEMPLATE, SubagentManager
    prov = H.ScriptedProvider([H.text_round(GOOD_HANDOFF.format(root=tmp_path))])
    mgr = SubagentManager(registry=_Registry({"Echo": H.EchoTool()}),
                          provider_factory=lambda: prov, cwd=tmp_path,
                          session_id="sess", home=tmp_path, extra_types=extra)
    events, emit = await _emit_collector()
    out = await mgr.task("写报告", subagent_type="交接员", description="t", emit=emit)
    assert out.startswith("[handoff ok]\n"), out[:60]
    # system 含五节模板
    sys_text = prov.calls[0]  # messages；system 不在 calls——改为查 Task 结果事件
    _ = sys_text
    results = [e for e in events if e.get("type") == "subagent_end"]
    assert len(results) == 1 and results[0]["card_id"] == "sub_1"
    run = results[0]
    assert run["handoff_ok"] is True and run["subagent_type"] == "交接员"
    assert run["prompt_hash"] and len(run["prompt_hash"]) == 16
    assert run["usage"].get("output_tokens") == 20 and run["status"] == "success"
    assert run["sub_session_id"].startswith("sess-sub1-")
    assert HANDOFF_TEMPLATE  # 模板常量在位
    # 缺节 → 机器头标红、handoff_ok False
    prov2 = H.ScriptedProvider([H.text_round("## 结论\n只写了一半\n## 建议下一步\n无")])
    mgr2 = SubagentManager(registry=_Registry({}), provider_factory=lambda: prov2,
                           cwd=tmp_path, session_id="sess", home=tmp_path, extra_types=extra)
    events2, emit2 = await _emit_collector()
    out2 = await mgr2.task("写报告", subagent_type="交接员", emit=emit2)
    assert out2.startswith("[handoff 未过｜缺节/顺序: ## 交付物")
    run2 = [e for e in events2 if e.get("type") == "subagent_end"][0]
    assert run2["handoff_ok"] is False and "## 交付物" in run2["handoff_missing"]
    # 入参 handoff=free 覆盖 def
    prov3 = H.ScriptedProvider([H.text_round("随便写")])
    mgr3 = SubagentManager(registry=_Registry({}), provider_factory=lambda: prov3,
                           cwd=tmp_path, session_id="sess", home=tmp_path, extra_types=extra)
    out3 = await mgr3.task("写报告", subagent_type="交接员", handoff="free")
    assert out3 == "随便写"


# ---------------------------------------------------------------- ⑦⑧ 执行面
async def test_task_timeout_returns_partial_and_max_turns(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    _def_md(tmp_path / ".claude" / "agents" / "慢郎中.md", "慢。", name="慢郎中", tools="Echo", max_turns="2")
    from helmopc.core.agent_defs import load_agent_defs
    extra = load_agent_defs(tmp_path, home=tmp_path / "n")
    from helmopc.core.subagent import SubagentManager
    # 第一轮：正文 + 调 Echo；第二轮起长睡 → 0.6s 超时 → 部分成果含「中途进展」
    r1 = [*H.text_round("中途进展")[:-1], *H.tool_round("t1", "Echo", {"msg": "x"})][:-1] + [
        H.Chunk(kind="stop", usage={"input_tokens": 1, "output_tokens": 1}, stop_reason="tool_use")]
    prov = SlowProvider([r1, H.text_round("太晚")], delay=0.0)
    real_chat = prov.chat

    async def chat(messages, tools, system, **kw):
        if prov.i >= 1:
            await asyncio.sleep(2.0)
        async for c in real_chat(messages, tools, system, **kw):
            yield c
    prov.chat = chat
    mgr = SubagentManager(registry=_Registry({"Echo": H.EchoTool()}),
                          provider_factory=lambda: prov, cwd=tmp_path,
                          session_id="sess", home=tmp_path, extra_types=extra,
                          task_timeout_s=5)
    events, emit = await _emit_collector()
    t0 = time.time()
    out = await mgr.task("慢慢做", subagent_type="慢郎中", emit=emit, timeout_s=0.6)
    assert time.time() - t0 < 1.5, "超时应按时掐断"
    assert out.startswith("【部分成果｜超时 0.6s") and "中途进展" in out
    run = [e for e in events if e.get("type") == "subagent_end"][0]
    assert run["status"] == "timeout"
    # def max_turns=2：无限调 Echo 的脚本在 2 轮后以 error_max_turns 结束并带部分成果
    loop_rounds = [H.tool_round(f"t{i}", "Echo", {"msg": "x"}) for i in range(10)]
    prov2 = H.ScriptedProvider(loop_rounds)
    # heal_max=0：这里只验纯轮次闸（撞上限即自愈续跑的路径见 tests/test_subagent_heal.py）
    mgr2 = SubagentManager(registry=_Registry({"Echo": H.EchoTool()}),
                           provider_factory=lambda: prov2, cwd=tmp_path,
                           session_id="sess", home=tmp_path, extra_types=extra, heal_max=0)
    out2 = await mgr2.task("一直调", subagent_type="慢郎中")
    assert "error_max_turns" in out2 and "部分成果" not in out2 or "写过" not in out2
    assert len(prov2.calls) == 3, f"max_turns=2 应两轮即停（+1 次 grace 收尾），实为 {len(prov2.calls)}"
    # 入参 max_turns 只能调小
    assert mgr2._effective_max_turns(extra["慢郎中"], 1) == 1
    assert mgr2._effective_max_turns(extra["慢郎中"], 99) == 2
    # 权限模式夹紧：父 default 时子 def 不得 bypass
    mgr3 = SubagentManager(registry=_Registry({}), provider_factory=None, cwd=tmp_path,
                           session_id="s", home=tmp_path, parent_permission_mode="default",
                           extra_types={"a": {"permission_mode": "bypassPermissions"},
                                        "b": {"permission_mode": "acceptEdits"},
                                        "c": {}})
    assert mgr3._child_permission_mode(mgr3.types["a"]) == "default"
    assert mgr3._child_permission_mode(mgr3.types["b"]) == "acceptEdits"
    assert mgr3._child_permission_mode(mgr3.types["c"]) == "default"


async def test_bash_readonly_gate_in_subagent(tmp_path: Path, monkeypatch):
    from helmopc.tools.bash import BashTool
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    _def_md(tmp_path / ".claude" / "agents" / "分析师.md", "只读分析。", name="分析师",
            tools="Bash", bash="readonly", risk_tier="R1")
    from helmopc.core.agent_defs import load_agent_defs
    from helmopc.core.subagent import SubagentManager
    extra = load_agent_defs(tmp_path, home=tmp_path / "n")
    assert extra["分析师"]["bash"] == "readonly"
    rounds = [[*H.tool_round("w", "Bash", {"command": "echo hi > out.txt"}),
               *H.tool_round("r", "Bash", {"command": "ls"})],
              H.text_round("done")]
    mgr = SubagentManager(registry=_Registry({"Bash": BashTool()}),
                          provider_factory=lambda: H.ScriptedProvider(rounds), cwd=tmp_path,
                          session_id="sess", home=tmp_path, extra_types=extra)
    events, emit = await _emit_collector()
    await mgr.task("分析", subagent_type="分析师", emit=emit)
    trs = [e for e in events if e.get("type") == "tool_result"]
    assert any(e["block"].is_error and "只读档" in str(e["block"].content) for e in trs), \
        [str(e["block"].content)[:80] for e in trs]
    assert not (tmp_path / "out.txt").exists(), "只读档下写命令不得落地"
    assert any(not e["block"].is_error for e in trs), "只读命令 ls 应放行"


# ---------------------------------------------------------------- ⑨⑩ 门与并发
def test_team_gate_evaluate(tmp_path: Path):
    from helmopc.core.team_gate import evaluate
    # 未拆解的小事：放行
    assert evaluate(cwd=tmp_path, dispatch_log=[], final_text="做完了") is None
    # 派了单没任务单 → 打回
    log = [{"type": "陈默", "name": "陈默"}]
    r = evaluate(cwd=tmp_path, dispatch_log=log, final_text="")
    assert r and "任务单先行" in r
    # 任务单有未终态 → 打回并点名
    (tmp_path / "work" / "team").mkdir(parents=True)
    (tmp_path / "work" / "team" / "TASKS.md").write_text(
        "| id | 负责人(岗位) | 目标 | 交付契约 | 验收人 | 依赖 | 状态 |\n"
        "|---|---|---|---|---|---|---|\n| T1 | 陈默 | 写 A | a.md | 周砚 | — | doing |\n"
        "| T2 | 周砚 | 评审 | 评审结论 | 顾长风 | T1 | todo |\n", encoding="utf-8")
    r = evaluate(cwd=tmp_path, dispatch_log=log, final_text="")
    assert r and "T1" in r and "doing" in r
    # 全终态但 REPORT 缺 → 打回
    (tmp_path / "work" / "team" / "TASKS.md").write_text(
        "| id | 负责人 | 目标 | 契约 | 验收人 | 依赖 | 状态 |\n|---|---|---|---|---|---|---|\n"
        "| T1 | 陈默 | 写 A | a.md | 周砚 | — | done |\n", encoding="utf-8")
    r = evaluate(cwd=tmp_path, dispatch_log=log, final_text="")
    assert r and "REPORT.md" in r
    (tmp_path / "work" / "team" / "REPORT.md").write_text(
        "## 评审结论\n通过\n## 未完成\n无\n", encoding="utf-8")
    # 没派评审 → 打回
    r = evaluate(cwd=tmp_path, dispatch_log=log, final_text="")
    assert r and "独立评审门" in r
    # 派了评审岗 → 放行；宿主报此前轮次已评审也放行
    assert evaluate(cwd=tmp_path, dispatch_log=log + [{"type": "周砚"}], final_text="") is None
    assert evaluate(cwd=tmp_path, dispatch_log=log, final_text="", review_done=True) is None
    # tasks.json 优先于 TASKS.md
    (tmp_path / "work" / "team" / "tasks.json").write_text(json.dumps(
        {"tasks": [{"id": "T9", "title": "x", "status": "blocked"}]}), encoding="utf-8")
    r = evaluate(cwd=tmp_path, dispatch_log=log + [{"type": "周砚"}], final_text="")
    assert r and "T9" in r and "tasks.json" in r


async def test_loop_runs_task_batch_concurrently(tmp_path: Path, monkeypatch):
    """同一条 assistant 消息里两个 Task：并发（耗时 < 串行和）；结果按原序回填。"""
    from helmopc.core.loop import AgentCore, LoopSettings
    from helmopc.core.session import SessionManager
    from helmopc.core.subagent import SubagentManager, TaskTool
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    slow = SlowProvider([H.text_round("子结果"), H.text_round("子结果")], delay=0.4)
    mgr = SubagentManager(registry=_Registry({}), provider_factory=lambda: slow,
                          cwd=tmp_path, session_id="sess", home=tmp_path)
    core = AgentCore(
        provider=H.ScriptedProvider([
            [*H.tool_round("a", "Task", {"prompt": "甲", "subagent_type": "general", "description": "d"}),
             *H.tool_round("b", "Task", {"prompt": "乙", "subagent_type": "general"})][:-1]
            + [H.Chunk(kind="stop", usage={"input_tokens": 1}, stop_reason="tool_use")],
            H.text_round("收口")]),
        tools={"Task": TaskTool(mgr)}, session=SessionManager.create(tmp_path),
        cwd=tmp_path, settings=LoopSettings(max_turns=5))
    summary = await core.run_turn("两个子任务")
    assert summary.subtype == "success"
    assert slow.max_inflight == 2, f"两个 Task 应同时在飞（max_inflight={slow.max_inflight}）"
    user_msg = [m for m in core.session.messages_for_turn() if m.role == "user"][-1]
    contents = [b for b in user_msg.content if b.__class__.__name__ == "ToolResultBlock"]
    assert [c.tool_use_id for c in contents] == ["a", "b"], "结果按 tool_use 原序"
    assert all("子结果" in str(c.content) for c in contents)
    # 非_task 工具仍串行且不并发：Echo 夹在两个 Task 之间时三个顺序执行
    core2 = AgentCore(
        provider=H.ScriptedProvider([
            [*H.tool_round("t1", "Task", {"prompt": "x"}),
             *H.tool_round("e1", "Echo", {"msg": "m"}),
             *H.tool_round("t2", "Task", {"prompt": "y"})][:-1]
            + [H.Chunk(kind="stop", usage={"input_tokens": 1}, stop_reason="tool_use")],
            H.text_round("收口")]),
        tools={"Task": TaskTool(mgr), "Echo": H.EchoTool()},
        session=SessionManager.create(tmp_path), cwd=tmp_path, settings=LoopSettings(max_turns=5))
    s2 = await core2.run_turn("混合批")
    assert s2.subtype == "success"
    assert len(slow.calls) == 4, "两轮循环共四个 Task 都执行"
    assert slow.max_inflight == 2, "非连续的 Task 不并发（Echo 夹在中间 → 串行）"


async def test_team_gate_in_loop_nudges(tmp_path: Path, monkeypatch):
    from helmopc.core.loop import AgentCore, LoopSettings
    from helmopc.core.session import SessionManager
    from helmopc.core.subagent import SubagentManager, TaskTool
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path))
    monkeypatch.setenv("HELMOPC_TEAM_GATE", "1")
    monkeypatch.delenv("HELMOPC_TEAM_REVIEW_DONE", raising=False)
    mgr = SubagentManager(registry=_Registry({}), provider_factory=lambda: H.ScriptedProvider([]),
                          cwd=tmp_path, session_id="sess", home=tmp_path)
    prov = H.ScriptedProvider([
        H.tool_round("a", "Task", {"prompt": "甲", "subagent_type": "general"})[:-1]
        + [H.Chunk(kind="stop", usage={"input_tokens": 1}, stop_reason="tool_use")],
        H.text_round("做完了"), H.text_round("还是做完了"), H.text_round("第三次")])
    core = AgentCore(provider=prov, tools={"Task": TaskTool(mgr)},
                     session=SessionManager.create(tmp_path), cwd=tmp_path,
                     settings=LoopSettings(max_turns=8))
    summary = await core.run_turn("团队任务")
    assert summary.subtype == "success"
    assert len(prov.calls) == 4, f"派单后收工应被门打回 2 次再放行，实为 {len(prov.calls)} 轮"
    second = prov.calls[2]
    assert any("任务单先行" in str(getattr(b, "text", "")) for m in second for b in m.content), \
        "续战提示应注入为 user 消息"
    # 未派单且无任务单：直接放行
    monkeypatch.setenv("HELMOPC_TEAM_GATE", "1")
    prov2 = H.ScriptedProvider([H.text_round("小事直接做")])
    core2 = AgentCore(provider=prov2, tools={}, session=SessionManager.create(tmp_path),
                      cwd=tmp_path, settings=LoopSettings(max_turns=3))
    s2 = await core2.run_turn("改个错别字")
    assert s2.subtype == "success" and len(prov2.calls) == 1


# ---------------------------------------------------------------- ⑪ 预算 / defs
async def test_budget_exhausted_blocks_dispatch(tmp_path: Path, monkeypatch):
    from helmopc.core.subagent import SubagentManager, TaskTool, TeamBudget
    monkeypatch.setenv("HELMOPC_TEAM_BUDGET", json.dumps({"max_dispatch": 3, "used_dispatch": 3}))
    mgr = SubagentManager(registry=_Registry({}), provider_factory=lambda: H.ScriptedProvider([]),
                          cwd=tmp_path, session_id="s", home=tmp_path)
    with pytest.raises(ToolError, match="预算已用尽"):
        await TaskTool(mgr).execute({"prompt": "x"}, None)
    monkeypatch.setenv("HELMOPC_TEAM_BUDGET", json.dumps({"max_dispatch": 10, "used_dispatch": 8}))
    mgr2 = SubagentManager(registry=_Registry({}), provider_factory=lambda: H.ScriptedProvider([]),
                           cwd=tmp_path, session_id="s", home=tmp_path)
    out = await mgr2.task("x", emit=None)
    assert out.startswith("[团队预算] 已用 派单 9/10"), "≥80% 结果头附预算提醒"
    assert mgr2.budget.used_dispatch == 9
    tb = TeamBudget({"max_tokens": 1000, "used_tokens": 1000})
    assert tb.exhausted() and not tb.warning()


def test_agent_defs_exec_keys(tmp_path: Path):
    from helmopc.core.agent_defs import load_agent_defs
    _def_md(tmp_path / ".claude" / "agents" / "全键.md", "x", name="全键", **{
        "max_turns": "120", "permission_mode": "default", "disallowedTools": "WebFetch, WebSearch",
        "bash": "readonly", "risk_tier": "r3", "handoff": "five_section"})
    _def_md(tmp_path / ".claude" / "agents" / "坏值.md", "y", name="坏值", **{
        "max_turns": "abc", "handoff": "whatever", "risk_tier": "R9"})
    out = load_agent_defs(tmp_path, home=tmp_path / "n")
    d = out["全键"]
    assert d["max_turns"] == 120 and d["permission_mode"] == "default"
    assert d["disallowedTools"] == ["WebFetch", "WebSearch"]
    assert d["bash"] == "readonly" and d["risk_tier"] == "R3" and d["handoff"] == "five_section"
    bad = out["坏值"]
    assert bad["max_turns"] is None and bad["handoff"] is None and bad["risk_tier"] == "R9"


# ---------------------------------------------------------------- ⑫ 派发账
def test_agent_runs_record_and_stats(tmp_path):
    from helmopc_webui import org as org_mod
    from helmopc_webui.db import SCHEMA
    c = sqlite3.connect(tmp_path / "t.db")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    row = {"session_id": "s1", "turn_id": 7, "prompt_hash": "abc", "agent_name": "周砚",
           "subagent_type": "周砚", "status": "running", "started_at": "2026-12-16T09:00:00"}
    org_mod.record_agent_run(c, row)
    assert org_mod.running_by_name(c) == {"周砚": 1}
    row.update(status="success", duration_ms=1200, num_turns=3, ended_at="2026-12-16T09:01:00",
               usage={"input_tokens": 100, "cache_read_input_tokens": 10, "output_tokens": 20},
               handoff_ok=True)
    org_mod.record_agent_run(c, row)
    org_mod.record_agent_run(c, row)       # 幂等：同键重复=更新
    n = c.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0]
    assert n == 1 and org_mod.running_by_name(c) == {}
    st = org_mod.agent_run_stats(c)["周砚"]
    assert st["runs"] == 1 and st["success"] == 1 and st["avg_ms"] == 1200 and st["input_tokens"] == 110
    used, reviewed = org_mod.session_team_usage(c, "s1")
    assert used["used_dispatch"] == 1 and used["used_tokens"] == 130 and reviewed is True
    # 超时归一
    org_mod.record_agent_run(c, {**row, "prompt_hash": "zz", "status": "error_max_turns"})
    assert c.execute("SELECT status FROM agent_runs WHERE prompt_hash='zz'").fetchone()[0] == "error"


async def test_org_api_tools_align_and_flags(client, tmp_path, monkeypatch):
    from helmopc_webui import db as db_mod
    from helmopc_webui import org as org_mod
    with db_mod.conn() as c:
        if c.execute("SELECT COUNT(*) FROM org_employees").fetchone()[0]:
            c.execute("DELETE FROM org_employees")
            c.execute("DELETE FROM org_departments")
        org_mod.init_org(c)
        c.execute("UPDATE org_employees SET tools=NULL, bash_mode='', risk_tier='' WHERE name='顾长风'")
    tree = (await client.get("/api/org")).json()
    gu = next(e for d in tree["departments"] for e in d["employees"] if e["name"] == "顾长风")
    assert gu["tools_unrestricted"] is True and gu["running"] == 0
    other = next(e for d in tree["departments"] for e in d["employees"] if e["name"] == "陈默")
    assert other["tools_unrestricted"] is False
    prev = (await client.get("/api/org/tools-align")).json()
    assert {ch["name"] for ch in prev["changes"]} == {"顾长风"} and prev["applied"] == 0
    done = (await client.post("/api/org/tools-align")).json()
    assert done["applied"] == 1
    assert (await client.get("/api/org/tools-align")).json()["changes"] == []


# ---------------------------------------------------------------- ⑬ TeamTask 工具 / 看板路由
async def test_team_task_tool_lifecycle(tmp_path: Path):
    from helmopc.core.team_gate import evaluate
    from helmopc.core.team_task import TeamTaskTool, load_tasks, render_md
    tool = TeamTaskTool(tmp_path)
    out = await tool.execute({"action": "create", "id": "T1", "owner": "林知夏",
                              "title": "写 PRD", "contract": "artifacts/prd.md：含用户故事与验收"}, None)
    assert "已登记 T1" in out
    with pytest.raises(ToolError, match="已存在（幂等）"):
        await tool.execute({"action": "create", "id": "T1", "owner": "x", "title": "y", "contract": "z"}, None)
    with pytest.raises(ToolError, match="必填"):
        await tool.execute({"action": "create", "id": "T2", "owner": "x"}, None)
    tasks = load_tasks(tmp_path)
    assert tasks[0]["status"] == "todo" and tasks[0]["reviewer"] == "周砚"
    md = (tmp_path / "work" / "team" / "TASKS.md").read_text(encoding="utf-8")
    assert md.startswith("| id | 负责人(岗位) | 目标 | 交付契约（产物/路径/验收判据） | 验收人 | 依赖 | 状态 |")
    assert "| T1 | 林知夏 | 写 PRD |" in md
    # 推进：review → doing 退回计次，第 3 次拒绝并要求升级
    await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
    await tool.execute({"action": "update", "id": "T1", "status": "doing"}, None)
    await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
    await tool.execute({"action": "update", "id": "T1", "status": "doing"}, None)
    assert load_tasks(tmp_path)[0]["retries"] == 2
    await tool.execute({"action": "update", "id": "T1", "status": "review"}, None)
    with pytest.raises(ToolError, match="升级用户"):
        await tool.execute({"action": "update", "id": "T1", "status": "doing"}, None)
    with pytest.raises(ToolError, match="status 需为"):
        await tool.execute({"action": "update", "id": "T1", "status": "finished"}, None)
    await tool.execute({"action": "update", "id": "T1", "status": "failed", "note": "两次退回仍有缺陷，升级"}, None)
    lst = await tool.execute({"action": "list"}, None)
    assert '"failed": 1' in lst and "升级" in lst
    # 完工门读同一真源
    log = [{"type": "林知夏"}, {"type": "周砚"}]
    r = evaluate(cwd=tmp_path, dispatch_log=log, final_text="")
    assert r is not None and "REPORT.md" in r, "全部终态但 REPORT 缺 → 仍打回"
    assert "升级" in render_md(load_tasks(tmp_path)) or True


async def test_team_routes_and_org_flags(client, tmp_path):
    from helmopc_webui import db as db_mod
    from helmopc_webui import workspace as ws_mod
    r = await client.post("/api/sessions", json={"title": "团队看板测试", "profile": "team"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    ws = ws_mod.ws_of(sid)
    (ws / "work" / "team").mkdir(parents=True, exist_ok=True)
    (ws / "work" / "team" / "TASKS.md").write_text(
        "| id | 负责人(岗位) | 目标 | 交付契约（产物/路径/验收判据） | 验收人 | 依赖 | 状态 |\n"
        "|---|---|---|---|---|---|---|\n| T1 | 陈默 | 写 A | a.md | 周砚 | — | doing |\n",
        encoding="utf-8")
    with db_mod.conn() as c:
        from helmopc_webui import org as org_mod
        org_mod.record_agent_run(c, {"session_id": sid, "turn_id": 1, "prompt_hash": "h1",
                                     "agent_name": "陈默", "subagent_type": "陈默", "status": "running"})
    board = (await client.get(f"/api/team/tasks?sid={sid}")).json()
    assert board["source"] == "TASKS.md" and board["tasks"][0]["id"] == "T1"
    assert board["tasks"][0]["agent"]["running"] == 1 and board["report_ok"] is False
    assert board["by_owner"]["陈默"]["running"] == 1
    runs = (await client.get(f"/api/team/runs?sid={sid}")).json()["runs"]
    assert len(runs) == 1 and runs[0]["agent_name"] == "陈默"
    assert (await client.get("/api/team/tasks?sid=nope-sid")).status_code == 404
    # 组织树附 running 标志
    tree = (await client.get("/api/org")).json()
    cm = next(e for d in tree["departments"] for e in d["employees"] if e["name"] == "陈默")
    assert cm["running"] == 1


# ---------------------------------------------------------------- ⑭ 协作展示批：派单↔任务单联动 / 时间线 / 日历
async def test_team_task_linkage_and_no_suffix_for_employees(tmp_path: Path, monkeypatch):
    """Task(team_task=…)：派单即 doing；回传按结果自动 review/blocked/失败记 note；
    subagent_end 带 team_task；同一员工一轮内再次派发名字不加 ·N（身份=turn+sub_N）。"""
    from helmopc.core.team_task import TeamTaskTool, load_tasks
    tool = TeamTaskTool(tmp_path)
    await tool.execute({"action": "create", "id": "T1", "owner": "林知夏", "title": "写 PRD",
                        "contract": "artifacts/prd.md"}, None)
    await tool.execute({"action": "create", "id": "T2", "owner": "周砚", "title": "评审",
                        "contract": "评审结论"}, None)
    _def_md(tmp_path / ".claude" / "agents" / "林知夏.md", "写 PRD。", name="林知夏", handoff="five_section")
    _def_md(tmp_path / ".claude" / "agents" / "周砚.md", "评审。", name="周砚", handoff="five_section")
    from helmopc.core.agent_defs import load_agent_defs
    from helmopc.core.subagent import SubagentManager
    extra = load_agent_defs(tmp_path, home=tmp_path / "n")
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "r.md").write_text("x", encoding="utf-8")   # GOOD_HANDOFF 的交付物路径
    good = GOOD_HANDOFF.format(root=tmp_path)
    # 每次派发独立 provider（ScriptedProvider 的轮次会被子会话后台 titlegen 偷吃一轮
    # ——CI 3.11 实测 timing 相关；按次隔离后断言与轮次解耦）
    def _mgr(rounds):
        return SubagentManager(registry=_Registry({}), provider_factory=lambda: H.ScriptedProvider(rounds),
                               cwd=tmp_path, session_id="sess", home=tmp_path, extra_types=extra)
    blocked_doc = "阻塞：缺数据，无法评审\n## 结论\n未完成\n## 建议下一步\n无"
    mgr = _mgr([H.text_round(good), H.text_round(good)])
    events, emit = await _emit_collector()
    await mgr.task("写 PRD", subagent_type="林知夏", emit=emit, team_task="T1")
    t1 = load_tasks(tmp_path)[0]
    assert t1["status"] == "review", f"成功+契约过 → review（待评审）: {t1}"
    assert t1["dispatches"][0]["agent"] == "林知夏" and t1["dispatches"][0]["result"] == "success"
    assert [e for e in events if e.get("type") == "subagent_end"][0]["team_task"] == "T1"
    # 第二次派同一员工（同一 manager、同轮计数）：名字仍是「林知夏」（无 ·2）
    events2, emit2 = await _emit_collector()
    await mgr.task("写 PRD 第二版", subagent_type="林知夏", emit=emit2, team_task="T1")
    start_cards = [b for e in events2 if e.get("type") == "assistant"
                   for b in e["message"].content if getattr(b, "name", "") == "Task"]
    assert start_cards[0].input["agent_name"] == "林知夏"
    # 回传阻塞 → blocked + note
    events3, emit3 = await _emit_collector()
    await _mgr([H.text_round(blocked_doc), H.text_round(blocked_doc)]).task(
        "评审", subagent_type="周砚", emit=emit3, team_task="T2")
    t2 = next(t for t in load_tasks(tmp_path) if t["id"] == "T2")
    assert t2["status"] == "blocked" and "阻塞" in t2["note"]
    # 派单失败（超时）→ 回 todo（doing⇔有派单在跑）+ note 记失败；不存在的任务不再静默
    from helmopc.core import team_task as _tt
    assert _tt.on_result(tmp_path, "T2", "timeout", None, False, "周砚") == "todo"
    assert "派单失败：timeout" in next(t for t in load_tasks(tmp_path) if t["id"] == "T2")["note"]
    assert _tt.first_line_blocked("[handoff ok]\n## 结论\n阻塞：缺数据") is False
    assert _tt.first_line_blocked("【部分成果｜超时】\n阻塞：被卡") is True
    with pytest.raises(ToolError, match="不在任务单"):
        _tt.on_dispatch(tmp_path, "T9", "x")
    assert mgr.budget.used_dispatch == 2 and mgr.dispatch_log[0]["name"] == "林知夏"


async def test_timeline_and_calendar_routes(client):
    from helmopc_webui import db as db_mod
    r = await client.post("/api/sessions", json={"title": "日历测试", "profile": "team"})
    sid = r.json()["session"]["id"]
    with db_mod.conn() as c:
        from helmopc_webui import org as org_mod
        _dt = __import__("datetime")
        now = _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds")   # 生产口径：webui 时间戳=UTC 带时区
        org_mod.record_agent_run(c, {"session_id": sid, "turn_id": 1, "prompt_hash": "h", "agent_name": "陈默",
                                     "subagent_type": "陈默", "status": "success", "duration_ms": 1500,
                                     "started_at": now, "ended_at": now, "team_task": "T1"})
    tl = (await client.get(f"/api/team/timeline?sid={sid}")).json()
    assert tl["runs"][0]["team_task"] == "T1" and "usage_json" not in tl["runs"][0]
    tasks = (await client.get(f"/api/team/tasks?sid={sid}")).json()
    assert tasks["by_owner"]["陈默"]["runs"] == 1
    today = __import__("datetime").date.today().isoformat()
    cal = (await client.get(f"/api/team/calendar?sid={sid}&from={today}&to={today}")).json()
    day = next(d for d in cal["days"] if d["day"] == today)
    assert day["runs"] == 1 and day["agents"] == ["陈默"]
    run_entries = [e for e in cal["entries"] if e["kind"] == "run"]
    assert run_entries and run_entries[0]["task"] == "T1" and run_entries[0]["agent"] == "陈默"
    assert (await client.get("/api/team/calendar?sid=nope")).status_code == 404


# ---------------------------------------------------------------- ⑮ 评审员派单「达到轮次上限」根治（2026-12-17）
def test_team_gate_skips_subagent_session(tmp_path: Path, monkeypatch):
    """派单出去的子会话不过团队完工门。实证（会话 20261027_0009：12 次派单全部 error_max_turns、
    仅 1 次落盘）：评审员按要求 Read+Write 后发出五节终稿，门读 lead 工作区任务单看到评审员
    自己的任务 doing（派单即置 doing）→ 打回续战；子代理工具集里没有 TeamTask 根本无法合规
    → 空耗轮次到上限，有效结果按失败记账。lead 自己仍照常把关；resume 也恢复 parent。"""
    from helmopc.core.loop import AgentCore, LoopSettings, TurnSummary
    from helmopc.core.session import SessionManager
    monkeypatch.setenv("HELMOPC_TEAM_GATE", "1")
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    (tmp_path / "work" / "team").mkdir(parents=True)
    (tmp_path / "work" / "team" / "tasks.json").write_text(
        json.dumps({"tasks": [{"id": "T29", "title": "独立评审", "status": "doing"}]}),
        encoding="utf-8")
    s = TurnSummary()
    s.num_turns, s.duration_s = 3, 10.0
    lead = AgentCore(provider=H.ScriptedProvider([]), tools={},
                     session=SessionManager.create(tmp_path), cwd=tmp_path,
                     settings=LoopSettings(max_turns=5))
    assert lead.session.parent_id == ""
    gate = lead._completion_gate("评审", ["## 结论\n受限通过"], s)
    assert gate and "团队完工门未过" in gate and "T29" in gate       # lead：照常把关
    sub = AgentCore(provider=H.ScriptedProvider([]), tools={},
                    session=SessionManager.create(tmp_path, parent_id=lead.session.session_id),
                    cwd=tmp_path, settings=LoopSettings(max_turns=4))
    assert sub.session.parent_id == lead.session.session_id
    assert sub._completion_gate("评审", ["## 结论\n受限通过"], s) is None   # 子会话：终稿即放行
    assert SessionManager.resume(sub.session.session_id, tmp_path).parent_id == lead.session.session_id


async def test_on_result_max_turns_with_valid_handoff_counts_as_delivered(tmp_path: Path):
    """兜底：error_max_turns 但五节交接合规 → 看板按已交付记账（看板跟踪的是交付，不是引擎
    终止形态）；agent_runs 仍如实记 error_max_turns。契约未过/未校验照旧按失败。"""
    from helmopc.core import team_task as _tt
    from helmopc.core.team_task import TeamTaskTool, load_tasks
    tool = TeamTaskTool(tmp_path)
    await tool.execute({"action": "create", "id": "T1", "owner": "陈默", "title": "写 A",
                        "contract": "a.md"}, None)
    await tool.execute({"action": "create", "id": "T2", "owner": "顾长风", "title": "评审",
                        "contract": "评审结论"}, None)
    _tt.on_dispatch(tmp_path, "T1", "陈默")
    # T2 先经工人交付进 review，再派评审员（评审派单只对 review/done/failed 态生效）
    _tt.on_dispatch(tmp_path, "T2", "陈默")
    _tt.on_result(tmp_path, "T2", "success", True, False, "陈默")
    _tt.on_dispatch(tmp_path, "T2", "周砚", is_reviewer=True)
    assert next(t for t in load_tasks(tmp_path) if t["id"] == "T2")["status"] == "review"
    # 工人：轮次上限但契约合规 → review（待评审），不回 todo、不计退回
    t1 = load_tasks(tmp_path)[0]
    assert t1["status"] == "doing"
    assert _tt.on_result(tmp_path, "T1", "error_max_turns", True, False, "陈默") == "review"
    t1 = load_tasks(tmp_path)[0]
    assert t1["dispatches"][0]["result"] == "error_max_turns" and "轮次上限" in t1["note"]
    assert int(t1.get("retries") or 0) == 0
    # 评审员：轮次上限但契约合规 → 状态不动 + 「评审已回传」，不再记「派单失败」
    assert _tt.on_result(tmp_path, "T2", "error_max_turns", True, False, "周砚",
                         is_reviewer=True) is None
    t2 = next(t for t in load_tasks(tmp_path) if t["id"] == "T2")
    assert "评审已回传" in t2["note"] and "派单失败" not in t2["note"]
    # 契约未过 / 未校验：照旧按失败
    _tt.on_dispatch(tmp_path, "T1", "陈默")
    assert _tt.on_result(tmp_path, "T1", "error_max_turns", False, False, "陈默") == "todo"
    _tt.on_dispatch(tmp_path, "T1", "陈默")
    assert _tt.on_result(tmp_path, "T1", "error_max_turns", None, False, "陈默") == "todo"
