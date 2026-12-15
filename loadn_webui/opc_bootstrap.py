"""OPC 控制面启动引导（2026-12-15）：内置岗位主 Skill 同步 + 24 岗角色补齐/绑定。

两件事，都幂等、都可重入、失败都不阻断启动（lifespan 调用方兜底）：

1. sync_builtin_skills()：把包内 loadn_webui/skills_builtin/<name>/ 同步到
   **引擎可见根** loadn_home()/skills/<name>/（引擎 discover_skills 扫
   ~/.loadn/skills；webui skills_dirs 也含它——两边都看得见）。
   判定与 refresh_default_assets 同口径：目标缺失 → 拷入；目标与当前内置逐字节
   相同 → 不动；目标与**任一历史 release 的内置拷贝**相同（未定制的旧拷贝）→
   用新版覆盖；全部不同 → 用户定制，保留不动。包内目录本身只读、不可写。

2. ensure_roles(c)：存量库补齐 OPC 组织——新增部门（财务与经营支持部 / 安全与
   AI 治理部；增长与客户部角色落到既有「运营部」若存在，不改用户部门名）、
   新增 5 岗（陆知远/秦拓/许安禾/袁守一/霍谨言，按名判存），24 岗中 skills
   列为空者补绑 ROLE_BINDINGS（非空=用户定制不动）；新岗同时落 TOOLS_BINDINGS。
   存量 19 岗的 tools 不动（升级不悄悄收紧现有工作流）。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

from .config import BUILTIN_SKILLS_DIR
from .util import get_logger, iso

log = get_logger(__name__)

NEW_ROLE_NAMES = ("陆知远", "秦拓", "许安禾", "袁守一", "霍谨言")
NEW_DEPARTMENTS = (("财务与经营支持部", "wallet", 9), ("安全与 AI 治理部", "shield", 10))


# ------------------------------------------------------------------ 技能同步
def builtin_skill_dirs() -> list[Path]:
    """包内岗位主 Skill 目录（含 SKILL.md；跳过 _shared 等下划线辅助目录）。"""
    if not BUILTIN_SKILLS_DIR.is_dir():
        return []
    return sorted(d for d in BUILTIN_SKILLS_DIR.iterdir()
                  if d.is_dir() and not d.name.startswith("_") and (d / "SKILL.md").is_file())


def tree_hash(d: Path) -> str:
    """目录内容哈希（相对路径 + 文件内容；忽略 __pycache__/*.pyc）。"""
    h = hashlib.sha256()
    for p in sorted(x for x in d.rglob("*") if x.is_file()):
        if "__pycache__" in p.parts or p.suffix == ".pyc":
            continue
        h.update(str(p.relative_to(d)).encode())
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _historical_pristine(name: str, target_hash: str) -> bool:
    """目标目录内容是否等于任一历史 release 的内置拷贝（= 未定制的旧版）。"""
    try:
        from .ops import RELEASES_DIR
    except Exception:                                      # noqa: BLE001
        return False
    if not RELEASES_DIR.is_dir():
        return False
    for rel in sorted(RELEASES_DIR.iterdir()):
        cand = rel / "loadn_webui" / "skills_builtin" / name
        if cand.is_dir() and (cand / "SKILL.md").is_file():
            try:
                if tree_hash(cand) == target_hash:
                    return True
            except OSError:
                continue
    return False


def engine_skills_root() -> Path:
    from loadn import loadn_home
    return loadn_home() / "skills"


def sync_builtin_skills(*, dry_run: bool = False) -> dict:
    out = {"copied": [], "refreshed": [], "kept_customized": [], "unchanged": 0}
    srcs = builtin_skill_dirs()
    if not srcs:
        return out
    root = engine_skills_root()
    for src in srcs:
        dst = root / src.name
        if not dst.exists():
            out["copied"].append(src.name)
            if not dry_run:
                root.mkdir(parents=True, exist_ok=True)
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            continue
        new_hash = tree_hash(src)
        try:
            cur_hash = tree_hash(dst)
        except OSError:
            cur_hash = ""
        if cur_hash == new_hash:
            out["unchanged"] += 1
            continue
        if _historical_pristine(src.name, cur_hash):
            out["refreshed"].append(src.name)
            if not dry_run:
                shutil.rmtree(dst)
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            out["kept_customized"].append(src.name)
    return out


# ------------------------------------------------------------------ 角色补齐
def _dept_id(c: sqlite3.Connection, name: str) -> int | None:
    r = c.execute("SELECT id FROM org_departments WHERE name=?", (name,)).fetchone()
    return r["id"] if r else None


def _ensure_dept(c: sqlite3.Connection, name: str, icon: str, sort: int) -> int:
    did = _dept_id(c, name)
    if did is None:
        cur = c.execute(
            "INSERT INTO org_departments(name, icon, sort, created_at) VALUES (?,?,?,?)",
            (name, icon, sort, iso()))
        did = cur.lastrowid
    return did


def ensure_roles(c: sqlite3.Connection) -> dict:
    """存量库幂等补齐：部门 / 5 新岗 / 空技能列绑定。返回计数。"""
    from . import org as org_mod

    out = {"departments_added": [], "roles_added": [], "bound": []}

    # 部门：两个新独立职能必建；增长与客户部角色优先落既有「运营部」（不改名）
    for name, icon, sort in NEW_DEPARTMENTS:
        if _dept_id(c, name) is None:
            _ensure_dept(c, name, icon, sort)
            out["departments_added"].append(name)
    growth_dept = "增长与客户部" if _dept_id(c, "增长与客户部") is not None else (
        "运营部" if _dept_id(c, "运营部") is not None else None)
    if growth_dept is None:
        _ensure_dept(c, "增长与客户部", "trending-up", 7)
        out["departments_added"].append("增长与客户部")
        growth_dept = "增长与客户部"

    seeds = {row[1]: row for row in org_mod._SEED_EMPLOYEES}
    existing = {r["name"] for r in c.execute("SELECT name FROM org_employees")}
    colors = org_mod._EMP_COLORS
    n_rows = c.execute("SELECT COUNT(*) FROM org_employees").fetchone()[0]
    for i, name in enumerate(NEW_ROLE_NAMES):
        if name in existing:
            continue
        dept, _, title, duty, mbti, traits, persona = seeds[name]
        dept = growth_dept if dept == "增长与客户部" else dept
        did = _dept_id(c, dept)
        if did is None:                                    # 总经办等既有部门理论上必在
            did = _ensure_dept(c, dept, "compass", 1)
        now = iso()
        c.execute(
            "INSERT INTO org_employees(dept_id, name, title, duty, mbti, traits, persona,"
            " color, skills, tools, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?, 'active', ?,?)",
            (did, name, title, duty, mbti, traits, persona,
             colors[(n_rows + i) % len(colors)],
             json.dumps(org_mod.ROLE_BINDINGS.get(name, []), ensure_ascii=False),
             json.dumps(org_mod.TOOLS_BINDINGS.get(name, []), ensure_ascii=False),
             now, now))
        out["roles_added"].append(name)

    # 空技能列 → 绑定主 Skill（非空=用户定制不动）
    for emp_name, skills in org_mod.ROLE_BINDINGS.items():
        if not skills:
            continue
        r = c.execute("SELECT id, skills FROM org_employees WHERE name=?", (emp_name,)).fetchone()
        if r is None:
            continue
        cur = r["skills"]
        empty = cur is None or not str(cur).strip() or str(cur).strip() in ("[]",)
        if empty:
            c.execute("UPDATE org_employees SET skills=?, updated_at=? WHERE id=?",
                      (json.dumps(skills, ensure_ascii=False), iso(), r["id"]))
            out["bound"].append(emp_name)

    # def 文件同步（新增 + 刚绑定的）
    names = set(out["roles_added"]) | set(out["bound"])
    for r in c.execute("SELECT id, name FROM org_employees"):
        if r["name"] in names:
            org_mod.sync_agent_def(c, r["id"])
    return out


def bootstrap() -> dict:
    """lifespan 调用入口：技能同步 + 角色补齐 + 团队任务类型登记（各自兜底，不阻断启动）。"""
    res: dict = {}
    try:
        res["skills"] = sync_builtin_skills()
    except Exception:                                      # noqa: BLE001
        log.exception("[OPC] 内置岗位技能同步失败（不阻断启动）")
    try:
        from . import db as db_mod
        with db_mod.conn() as c:
            res["roles"] = ensure_roles(c)
    except Exception:                                      # noqa: BLE001
        log.exception("[OPC] 角色补齐失败（不阻断启动）")
    try:
        res["team"] = ensure_team_profile()
    except Exception:                                      # noqa: BLE001
        log.exception("[OPC] 团队任务类型登记失败（不阻断启动）")
    return res


# ------------------------------------------------------------------ 团队任务类型
TEAM_PROFILE_ENTRY = """  team:
    description: 智能体团队负责人——拆解任务单、按职责点名数字员工协作交付、校验交接契约、独立评审门、综合交付
    profile: team.md
    match_keywords:
    - 团队
    - 组队
    - 多人协作
    - 分工协作
    - 智能体团队
    skills:
    - doc-export
    - file-parse
    - web-hands-on
    - mobile-sms
    - email-inbox
    - pay-hands-on
    - wechat-send
    effort: high
    timeout_s: 86400
    stall_timeout_s: 86400
    rotate:
      input_tokens: 500000
    disallowed_tools:
    - WebSearch
    - WebFetch
"""


def ensure_team_profile() -> dict:
    """「团队」任务类型登记（加性迁移）：数据根 registry.yaml 是用户定制层时，
    refresh_default_assets 不会覆盖它（生产实证：数据根 registry 与任一 release
    原版都不同），仓内新增的 team 角色就进不了老部署。这里只在**数据根**副本
    缺 `team` 条目时追加（原文不重排，先备份 .pre-opc-team.bak），代码根副本
    永不改；team.md 缺失时从代码根拷入数据根（与 refresh 缺失即拷同语义）。"""
    import yaml

    from . import profile as profile_mod
    from .config import BUILTIN_SKILLS_DIR, CODE_ROOT, behavior_dirs

    out = {"appended": False, "team_md_copied": False}
    dirs = behavior_dirs("profiles")
    if not dirs:
        return out
    data_dir = dirs[0]
    code_dirs = {(CODE_ROOT / "profiles").resolve(),
                 (Path(BUILTIN_SKILLS_DIR).parent / "profiles").resolve()}
    if data_dir.resolve() in code_dirs:
        return out                                   # 数据根无 profiles：代码根直接服务，不动
    md = data_dir / "team.md"
    src_md = CODE_ROOT / "profiles" / "team.md"
    if src_md.is_file() and not md.exists():
        shutil.copy2(src_md, md)
        out["team_md_copied"] = True
    target = data_dir / "registry.yaml"
    if not target.is_file():
        return out
    text = target.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        out["why"] = "registry.yaml 不可解析，不动"
        return out
    if "team" in (data.get("profiles") or {}):
        return out
    backup = target.with_name("registry.yaml.pre-opc-team.bak")
    shutil.copy2(target, backup)
    target.write_text(text.rstrip("\n") + "\n\n" + TEAM_PROFILE_ENTRY, encoding="utf-8")
    profile_mod.reset_cache()
    out.update(appended=True, backup=str(backup))
    return out
