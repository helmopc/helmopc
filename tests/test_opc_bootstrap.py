"""OPC 控制面（2026-12-15）：内置岗位主 Skill 同步 + 存量库角色补齐/绑定 对赌。

对赌焦点：
①24 个内置主 Skill 结构合法（frontmatter name==目录、description 含触发语境、≤500 行、
  references×2 + scripts/check_handoff.py 在位）——缺一即红；
②sync_builtin_skills 三态：目标缺失→拷入；目标与内置相同→不动；目标=历史 release 的
  内置旧拷贝（未定制）→覆盖刷新；目标被用户改动→保留；二次运行零变化（幂等）；
③ensure_roles 存量库：19 人旧库 → 补 2 部门 + 5 岗（含 skills/tools）+ 空 skills 列的
  19 岗补绑；非空 skills（用户定制）不动；存量 19 岗 tools 保持 NULL；agent def 同步落盘；
④skills_dirs 含内置目录且排最后；_writable_root 永不返回内置目录；available() 能列出内置技能。
"""
from __future__ import annotations

import json
import sqlite3


def _fresh_db(tmp_path):
    from helmopc_webui.db import SCHEMA
    c = sqlite3.connect(tmp_path / "opc.db")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


# ---------------------------------------------------------------- ① 结构
def test_builtin_skills_structure():
    import re

    from helmopc.util import parse_frontmatter
    from helmopc_webui.config import BUILTIN_SKILLS_DIR
    from helmopc_webui.opc_bootstrap import builtin_skill_dirs

    dirs = builtin_skill_dirs()
    assert len(dirs) == 24, f"内置主 Skill 应 24 个，实为 {len(dirs)}"
    for d in dirs:
        t = (d / "SKILL.md").read_text(encoding="utf-8")
        fm, _ = parse_frontmatter(t)
        assert fm.get("name") == d.name, f"{d.name}: frontmatter name 不符"
        assert re.search(r"使用本 Skill|都用本 Skill", fm.get("description", "")), \
            f"{d.name}: description 缺触发语境（何时用）"
        assert t.count("\n") + 1 <= 500, f"{d.name}: SKILL.md 超 500 行"
        for f in ("references/deliverable-templates.md", "references/research-basis.md",
                  "scripts/check_handoff.py"):
            assert (d / f).is_file(), f"{d.name}: 缺 {f}"
    assert not (BUILTIN_SKILLS_DIR / "_shared" / "SKILL.md").exists(), "_shared 不得算技能"


def test_check_handoff_script_catches_missing_paths_and_mixed_status(tmp_path):
    import subprocess
    import sys

    from helmopc_webui.config import BUILTIN_SKILLS_DIR

    chk = BUILTIN_SKILLS_DIR / "work-intake-orchestration" / "scripts" / "check_handoff.py"
    doc = tmp_path / "h.md"
    doc.write_text("## 结论\nx\n## 交付物\n- artifacts/nope.md：无\n## 证据\n- e\n"
                   "## 未完成与原因\n- 已完成全部\n## 建议下一步\n- y\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(chk), str(doc)], capture_output=True, text=True)
    assert r.returncode == 1 and "nope.md" in r.stdout and "状态混写" in r.stdout
    doc.write_text("## 结论\nx\n## 交付物\n- 正文见上\n## 证据\n- e\n"
                   "## 未完成与原因\n- 无\n## 建议下一步\n- y\n", encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(chk), str(doc)], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stdout


# ---------------------------------------------------------------- ② 同步
def test_sync_builtin_skills_three_states_and_idempotent(tmp_path, monkeypatch):
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import ops as ops_mod
    from helmopc_webui.config import BUILTIN_SKILLS_DIR

    home = tmp_path / "home"
    monkeypatch.setenv("HELMOPC_HOME", str(home))
    root = home / "skills"
    root.mkdir(parents=True)
    # 预置三态：缺失（大多数）/ 相同（a）/ 用户定制（b）/ 历史旧拷贝（c）
    names = [d.name for d in ob.builtin_skill_dirs()]
    a, b, c = names[0], names[1], names[2]
    import shutil
    shutil.copytree(BUILTIN_SKILLS_DIR / a, root / a)                      # 相同
    shutil.copytree(BUILTIN_SKILLS_DIR / b, root / b)
    (root / b / "SKILL.md").write_text((root / b / "SKILL.md").read_text() + "\n用户改动\n")  # 定制
    old_release = tmp_path / "releases" / "v0.7.95"
    old_copy = old_release / "helmopc_webui" / "skills_builtin" / c
    shutil.copytree(BUILTIN_SKILLS_DIR / c, old_copy)
    (old_copy / "SKILL.md").write_text((old_copy / "SKILL.md").read_text() + "\n旧版差异\n")
    shutil.copytree(old_copy, root / c)                                     # 目标=历史旧拷贝
    monkeypatch.setattr(ops_mod, "RELEASES_DIR", tmp_path / "releases")

    res = ob.sync_builtin_skills()
    assert a not in res["copied"] and res["unchanged"] >= 1, "相同的不动"
    assert b in res["kept_customized"], "用户定制必须保留"
    assert c in res["refreshed"], "历史旧拷贝（未定制）必须刷新"
    assert len(res["copied"]) == 21, f"其余缺失应拷入 21，实为 {len(res['copied'])}"
    assert (root / c / "SKILL.md").read_text() == (BUILTIN_SKILLS_DIR / c / "SKILL.md").read_text()
    assert "用户改动" in (root / b / "SKILL.md").read_text(), "定制内容不得被覆盖"
    # 幂等：再跑一次零拷入零刷新（b 仍定制保留）
    res2 = ob.sync_builtin_skills()
    assert res2["copied"] == [] and res2["refreshed"] == []
    assert res2["kept_customized"] == [b] and res2["unchanged"] == 23
    assert ob.engine_skills_root() == root


# ---------------------------------------------------------------- ③ 角色补齐
def _legacy_org_19(c):
    """模拟存量库：旧种子 8 部门 19 人（含李白），skills/tools 全 NULL。"""
    from helmopc_webui import org as org_mod
    from helmopc_webui.util import iso
    depts = [("总经办", "compass", 1), ("产品部", "package", 2), ("研发部", "cpu", 3),
             ("设计部", "palette", 4), ("法务部", "scale", 5), ("人力资源部", "users", 6),
             ("运营部", "trending-up", 7), ("数据部", "bar-chart", 8)]
    did = {}
    for n, ic, s in depts:
        did[n] = c.execute("INSERT INTO org_departments(name, icon, sort, created_at) VALUES (?,?,?,?)",
                           (n, ic, s, iso())).lastrowid
    now = iso()
    for i, (dept, name, title, duty, mbti, traits, persona) in enumerate(org_mod._SEED_EMPLOYEES):
        if name in ("陆知远", "秦拓", "许安禾", "袁守一", "霍谨言"):
            continue
        dept = {"组织与知识运营部": "人力资源部", "增长与客户部": "运营部"}.get(dept, dept)
        c.execute("INSERT INTO org_employees(dept_id, name, title, duty, mbti, traits, persona,"
                  " color, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (did[dept], name, title, duty, mbti, traits, persona,
                   org_mod._EMP_COLORS[i % 10], now, now))
    # 19 人 = 旧种子 18 + 李白（李白已入种子）；skills/tools 全 NULL


def test_ensure_roles_on_legacy_db(tmp_path, monkeypatch):
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import org as org_mod
    home = tmp_path / "home"
    monkeypatch.setenv("HELMOPC_HOME", str(home))
    c = _fresh_db(tmp_path)
    _legacy_org_19(c)
    # 模拟用户已给一名存量员工定制技能、另一名留空
    c.execute("UPDATE org_employees SET skills=? WHERE name='李白'",
              (json.dumps(["ui-redesign"], ensure_ascii=False),))
    res = ob.ensure_roles(c)
    assert set(res["roles_added"]) == {"陆知远", "秦拓", "许安禾", "袁守一", "霍谨言"}
    assert set(res["departments_added"]) == {"财务与经营支持部", "安全与 AI 治理部"}, \
        "增长与客户部角色应落既有「运营部」，不新建同名部门"
    assert "李白" not in res["bound"], "用户定制 skills 不得被覆盖"
    assert "陈默" in res["bound"]
    rows = {r["name"]: r for r in c.execute("SELECT * FROM org_employees")}
    assert len(rows) == 24
    assert json.loads(rows["李白"]["skills"]) == ["ui-redesign"]
    assert json.loads(rows["陈默"]["skills"])[0] == "backend-change-delivery"
    assert rows["陈默"]["tools"] is None, "存量 19 岗 tools 不动"
    assert json.loads(rows["霍谨言"]["tools"]) == org_mod.TOOLS_BINDINGS["霍谨言"]
    assert json.loads(rows["霍谨言"]["skills"])[0] == "agent-security-governance"
    dept_of = {r["name"]: r["dn"] for r in c.execute(
        "SELECT e.name, d.name dn FROM org_employees e JOIN org_departments d ON d.id=e.dept_id")}
    assert dept_of["秦拓"] == "运营部" and dept_of["陆知远"] == "总经办"
    assert dept_of["袁守一"] == "财务与经营支持部" and dept_of["霍谨言"] == "安全与 AI 治理部"
    # agent def 落盘：新岗 + 刚绑定的
    assert (home / "agents" / "霍谨言.md").exists() and (home / "agents" / "陈默.md").exists()
    assert "skills: agent-security-governance" in (home / "agents" / "霍谨言.md").read_text()
    # 幂等：再跑零变化
    res2 = ob.ensure_roles(c)
    assert res2["roles_added"] == [] and res2["bound"] == [] and res2["departments_added"] == []


def test_ensure_roles_seeds_full_roster_on_fresh_db(tmp_path, monkeypatch):
    """2026-12-22 净室实证：全新安装岗位目录只有 5 人——ensure_roles 只插 5 个 OPC 新岗，
    init_org 的「仅空库可用」护栏随后挡死默认 24 岗（文档里的周砚/林知夏/江晓永远不存在）。
    空库必须直接种完整花名册；二次运行幂等。"""
    from helmopc_webui import opc_bootstrap as ob
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    c = _fresh_db(tmp_path)
    res = ob.ensure_roles(c)
    assert res.get("seeded") == 24, res
    names = {r["name"] for r in c.execute("SELECT name FROM org_employees")}
    assert len(names) == 24 and {"周砚", "林知夏", "江晓", "陆知远", "霍谨言"} <= names, sorted(names)
    assert c.execute("SELECT COUNT(*) FROM org_departments").fetchone()[0] == 10
    skills = {r["name"]: r["skills"] for r in c.execute("SELECT name, skills FROM org_employees")}
    assert "quality-risk-verification" in (skills.get("周砚") or ""), "种子须带岗位主 Skill 绑定"
    res2 = ob.ensure_roles(c)
    assert "seeded" not in res2 and res2["roles_added"] == [] and res2["departments_added"] == []


def test_ensure_roles_partial_org_keeps_legacy_behavior(tmp_path, monkeypatch):
    """非空库（有部门无员工，或存量 19 岗）走原补齐路径：不重种、只补部门与 5 新岗。"""
    from helmopc_webui import opc_bootstrap as ob
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    c = _fresh_db(tmp_path)
    ob._ensure_dept(c, "运营部", "briefcase", 1)
    res = ob.ensure_roles(c)
    assert "seeded" not in res and sorted(res["roles_added"]) == sorted(ob.NEW_ROLE_NAMES)
    assert sorted(res["departments_added"]) == ["增长与客户部"] or res["departments_added"] == [] or set(res["departments_added"]) <= {"财务与经营支持部", "安全与 AI 治理部", "增长与客户部"}


def test_ensure_roles_fresh_db_after_init_is_noop(tmp_path, monkeypatch):
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import org as org_mod
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "home"))
    c = _fresh_db(tmp_path)
    org_mod.init_org(c)
    res = ob.ensure_roles(c)
    assert res == {"departments_added": [], "roles_added": [], "bound": [],
                   "backfilled": [], "defs_refreshed": []}


# ---------------------------------------------------------------- ④ 技能根
def test_skills_dirs_include_builtin_last_and_never_writable(tmp_path, monkeypatch):
    from helmopc_webui import skills as skills_mod
    from helmopc_webui.config import BUILTIN_SKILLS_DIR, skills_dirs

    dirs = skills_dirs()
    assert BUILTIN_SKILLS_DIR in dirs and dirs[-1] == BUILTIN_SKILLS_DIR, "内置目录须在且排最后"
    assert skills_mod._writable_root().resolve() != BUILTIN_SKILLS_DIR.resolve()
    names = {s["name"] for s in skills_mod.available()}
    for n in ("executive-operating-review", "agent-security-governance"):
        assert n in names, f"available() 应列出内置技能 {n}"


# ---------------------------------------------------------------- ⑤ 团队任务类型
def test_team_profile_registered_in_code_root():
    """>>> 代码根 registry 含 team；team.md 含任务单/交接契约/评审门/迭代上限四要素；
    lead 不得禁 Task；关键词能 auto_match 到 team。"""
    from helmopc_webui import profile as profile_mod

    reg = profile_mod.load_registry()
    assert "team" in reg, f"registry 缺 team：{sorted(reg)}"
    p = reg["team"]
    md = p.profile_md
    for must in ("TASKS.md", "## 结论", "评审", "最多 2 轮", "subagent_type"):
        assert must in md, f"team.md 缺要素 {must!r}"
    assert "Task" not in (p.disallowed_tools or []), "团队 lead 必须保有 Task 工具"
    assert profile_mod.auto_match("组建一个智能体团队来完成这个交付").name == "team"
    assert profile_mod.auto_match("今天天气怎么样").name != "team", "普通任务不得被 team 劫持"


def test_ensure_team_profile_appends_to_customized_data_root(tmp_path, monkeypatch):
    """>>> 数据根 registry 是定制旧版（无 team）→ 追加 team 条目（原文其余不动、先备份）+
    拷入 team.md；已有 team 则不动；代码根副本永不改。"""

    import yaml

    from helmopc_webui import config as cfg
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import profile as profile_mod

    data_root = tmp_path / "webui_home"
    (data_root / "profiles").mkdir(parents=True)
    code_reg = (cfg.CODE_ROOT / "profiles" / "registry.yaml").read_text(encoding="utf-8")
    # 构造「定制旧版」：去掉 team 段 + 改一条 description
    customized = code_reg.split("\n  team:")[0].rstrip("\n") + "\n"
    customized = customized.replace("深度研究员——", "深度研究员（用户改过）——", 1)
    (data_root / "profiles" / "registry.yaml").write_text(customized, encoding="utf-8")
    monkeypatch.setattr(cfg, "ROOT", data_root)
    code_reg_before = (cfg.CODE_ROOT / "profiles" / "registry.yaml").read_text(encoding="utf-8")

    res = ob.ensure_team_profile()
    assert res["appended"] is True and res["team_md_copied"] is True
    text = (data_root / "profiles" / "registry.yaml").read_text(encoding="utf-8")
    assert text.startswith(customized.rstrip("\n")), "用户原文必须原样保留在前面"
    d = yaml.safe_load(text)
    assert "team" in d["profiles"] and "researcher" in d["profiles"]
    assert "用户改过" in d["profiles"]["researcher"]["description"], "用户定制不得被改"
    assert (data_root / "profiles" / "registry.yaml.pre-opc-team.bak").read_text() == customized
    assert (data_root / "profiles" / "team.md").is_file()
    assert (cfg.CODE_ROOT / "profiles" / "registry.yaml").read_text(encoding="utf-8") == code_reg_before, \
        "代码根 registry 永不改"
    # 幂等
    res2 = ob.ensure_team_profile()
    assert res2["appended"] is False and res2["team_md_copied"] is False
    profile_mod.reset_cache()


def test_ensure_team_profile_patches_legacy_team_entry(tmp_path, monkeypatch):
    """>>> 数据根已有 v0.7.97 追加的旧 team 条目（无控制面键）→ 文本级补齐四键
    （原文其余不动、先备份 .pre-team-gate.bak）；再跑零变化；代码根不改。"""
    import yaml

    from helmopc_webui import config as cfg
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import profile as profile_mod

    data_root = tmp_path / "webui_home"
    (data_root / "profiles").mkdir(parents=True)
    code_reg = (cfg.CODE_ROOT / "profiles" / "registry.yaml").read_text(encoding="utf-8")
    legacy_team = ob.TEAM_PROFILE_ENTRY
    for key in ("    task_timeout_s: 7200\n", "    task_type_help: full\n",
                "    completion_gate: team\n", profile_mod.team_budget_yaml()):
        legacy_team = legacy_team.replace(key, "")     # 预算块由 team_budget_yaml() 生成，别写死数值
    legacy = "profiles:\n  assistant:\n    description: 用户定制助手\n" + legacy_team
    (data_root / "profiles" / "registry.yaml").write_text(legacy, encoding="utf-8")
    monkeypatch.setattr(cfg, "ROOT", data_root)
    res = ob.ensure_team_profile()
    assert res["appended"] is False and res.get("patched") == [
        "task_timeout_s", "task_type_help", "completion_gate", "team_budget"]
    text = (data_root / "profiles" / "registry.yaml").read_text(encoding="utf-8")
    assert text.startswith("profiles:\n  assistant:\n    description: 用户定制助手\n"), "原文前段不动"
    d = yaml.safe_load(text)
    assert d["profiles"]["team"]["completion_gate"] == "team"
    from helmopc_webui import opc_bootstrap as _opc
    from helmopc_webui.profile import TEAM_BUDGET_DEFAULT as _TB
    from helmopc_webui.profile import team_budget_yaml as _tby
    assert d["profiles"]["team"]["team_budget"] == _TB, "种子/补丁由 profile.TEAM_BUDGET_DEFAULT 单一真源生成"
    assert _opc.TEAM_PROFILE_PATCH["team_budget"] == _tby()
    assert d["profiles"]["assistant"]["description"] == "用户定制助手"
    assert (data_root / "profiles" / "registry.yaml.pre-team-gate.bak").read_text() == legacy
    res2 = ob.ensure_team_profile()
    assert res2.get("patched") is None and res2["appended"] is False
    assert (cfg.CODE_ROOT / "profiles" / "registry.yaml").read_text(encoding="utf-8") == code_reg
    profile_mod.reset_cache()


def test_ensure_team_profile_bumps_legacy_budget(tmp_path, monkeypatch):
    """数据根 team 条目仍是 v0.7.99 旧缺省预算（40/400 万/8）→ 一次性抬到 TEAM_BUDGET_DEFAULT；
    用户改过（非旧缺省）不动；幂等。"""
    import yaml

    from helmopc_webui import config as cfg
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import profile as profile_mod

    data_root = tmp_path / "webui_home"
    (data_root / "profiles").mkdir(parents=True)
    legacy_block = profile_mod.team_budget_yaml(profile_mod.TEAM_BUDGET_LEGACY_DEFAULT)
    reg = "profiles:\n" + ob.TEAM_PROFILE_ENTRY.replace(profile_mod.team_budget_yaml(), legacy_block)
    (data_root / "profiles" / "registry.yaml").write_text(reg, encoding="utf-8")
    monkeypatch.setattr(cfg, "ROOT", data_root)
    res = ob.ensure_team_profile()
    assert res["budget_bumped"] is True and res.get("patched", []) == []
    d = yaml.safe_load((data_root / "profiles" / "registry.yaml").read_text(encoding="utf-8"))
    assert d["profiles"]["team"]["team_budget"] == profile_mod.TEAM_BUDGET_DEFAULT
    profile_mod.reset_cache()
    res2 = ob.ensure_team_profile()
    assert res2.get("budget_bumped") is False and res2.get("patched", []) == []
    # 用户定制值不动
    custom = reg.replace(legacy_block, profile_mod.team_budget_yaml({"max_dispatch": 7, "max_tokens": 7_000_000, "max_hours": 3}))
    (data_root / "profiles" / "registry.yaml").write_text(custom, encoding="utf-8")
    profile_mod.reset_cache()
    res3 = ob.ensure_team_profile()
    assert res3.get("budget_bumped") is False
    assert yaml.safe_load((data_root / "profiles" / "registry.yaml").read_text(encoding="utf-8"))["profiles"]["team"]["team_budget"]["max_dispatch"] == 7


def test_ensure_team_profile_bumps_v2_legacy_budget(tmp_path, monkeypatch):
    """v0.7.101 缺省（80/20M/16h，终身累计口径）→ 升级时一次性抬到新缺省（滚动窗口口径）；
    与第一代旧缺省走同一条迁移路径。"""
    import yaml

    from helmopc_webui import config as cfg
    from helmopc_webui import opc_bootstrap as ob
    from helmopc_webui import profile as profile_mod

    data_root = tmp_path / "webui_home"
    (data_root / "profiles").mkdir(parents=True)
    v2 = profile_mod.TEAM_BUDGET_LEGACY_DEFAULTS[1]
    assert v2["max_tokens"] == 20_000_000
    legacy_block = profile_mod.team_budget_yaml(v2)
    reg = "profiles:\n" + ob.TEAM_PROFILE_ENTRY.replace(profile_mod.team_budget_yaml(), legacy_block)
    (data_root / "profiles" / "registry.yaml").write_text(reg, encoding="utf-8")
    monkeypatch.setattr(cfg, "ROOT", data_root)
    res = ob.ensure_team_profile()
    assert res["budget_bumped"] is True
    d = yaml.safe_load((data_root / "profiles" / "registry.yaml").read_text(encoding="utf-8"))
    assert d["profiles"]["team"]["team_budget"] == profile_mod.TEAM_BUDGET_DEFAULT
    profile_mod.reset_cache()
