"""OPC 控制面启动引导（2026-12-15）：内置岗位主 Skill 同步 + 24 岗角色补齐/绑定。

两件事，都幂等、都可重入、失败都不阻断启动（lifespan 调用方兜底）：

1. sync_builtin_skills()：把包内 helmopc_webui/skills_builtin/<name>/ 同步到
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
from .profile import team_budget_yaml  # noqa: E402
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


_HASH_CACHE: dict[str, tuple[float, str]] = {}


def _cached_tree_hash(cand: Path) -> str | None:
    """release 内置拷贝的 tree_hash 缓存：键=路径，值=(目录 mtime, hash)。
    release 目录不可变（新版本=新目录），mtime 不变即哈希不变——启动时不再
    对每个 release × 每个非 pristine 技能逐文件重算（复查 D6）。"""
    try:
        mt = cand.stat().st_mtime
    except OSError:
        return None
    hit = _HASH_CACHE.get(str(cand))
    if hit and hit[0] == mt:
        return hit[1]
    try:
        h = tree_hash(cand)
    except OSError:
        return None
    _HASH_CACHE[str(cand)] = (mt, h)
    return h


def _historical_pristine(name: str, target_hash: str) -> bool:
    """目标目录内容是否等于任一历史 release 的内置拷贝（= 未定制的旧版）。"""
    try:
        from .ops import RELEASES_DIR
    except Exception:                                      # noqa: BLE001
        return False
    if not RELEASES_DIR.is_dir():
        return False
    for rel in sorted(RELEASES_DIR.iterdir()):
        cand = rel / "helmopc_webui" / "skills_builtin" / name
        if cand.is_dir() and (cand / "SKILL.md").is_file():
            h = _cached_tree_hash(cand)
            if h is not None and h == target_hash:
                return True
    return False


def engine_skills_root() -> Path:
    from helmopc import loadn_home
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

    out = {"departments_added": [], "roles_added": [], "bound": [],
           "backfilled": [], "defs_refreshed": []}

    # 全新安装（2026-12-22 净室实证）：部门与员工都为空 → 直接种**完整默认花名册**（24 岗）。
    # 此前这里只插 5 个 OPC 新岗，而 init_org 的「仅空库可用」护栏随后就把默认 24 岗挡死——
    # 新装用户的岗位目录只剩 5 人，文档里的「周砚·测试 / 林知夏·产品 / 江晓·前端」永远不存在。
    n_dept = c.execute("SELECT COUNT(*) FROM org_departments").fetchone()[0]
    n_emp = c.execute("SELECT COUNT(*) FROM org_employees").fetchone()[0]
    if n_dept == 0 and n_emp == 0:
        out["seeded"] = org_mod.init_org(c)
        return out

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

    # 种子员工空字段回填（2026-12-16 复查 D1——生产实证 18/24 岗 duty 为空：
    # 种子早于 rev15 duty 列、从未回填；def description 无「职责」→ lead 按职责
    # 点名的输入残缺）。只填空不覆盖用户内容；回填者重写 def。
    # (dept, name, title, duty, mbti, traits, persona)
    for _dept, name, title, duty, mbti, traits, persona in org_mod._SEED_EMPLOYEES:
        r = c.execute(
            "SELECT id, title, duty, mbti, traits, persona FROM org_employees"
            " WHERE name=?", (name,)).fetchone()
        if r is None:
            continue
        sets = {k: v for k, v in (("title", title), ("duty", duty), ("mbti", mbti),
                                  ("traits", traits), ("persona", persona))
                if v and not str(r[k] or "").strip()}
        if sets:
            c.execute("UPDATE org_employees SET "
                      + ",".join(f"{k}=?" for k in sets)
                      + ", updated_at=? WHERE id=?",
                      (*sets.values(), iso(), r["id"]))
            out["backfilled"].append(name)
            org_mod.sync_agent_def(c, r["id"])

    # 种子员工 def 陈旧检测：磁盘内容 ≠ 当前 DB 渲染（如 duty 回填前写出的旧版、
    # 历史版本格式）即重写——sync_agent_def 内容一致时不动 mtime。
    for r in c.execute("SELECT id, name, status FROM org_employees"):
        if r["status"] != "active" or r["name"] not in seeds:
            continue
        path, text = org_mod.agent_def_text(c, r["id"])
        try:
            cur = path.read_text(encoding="utf-8") if path.is_file() else None
        except OSError:
            cur = None
        if text is not None and cur != text:
            org_mod.sync_agent_def(c, r["id"])
            out["defs_refreshed"].append(r["name"])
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
    task_timeout_s: 0
    task_type_help: full
    completion_gate: team
""" + team_budget_yaml() + """    rotate:
      input_tokens: 500000
    disallowed_tools:
    - WebSearch
    - WebFetch
"""

# 已有 team 条目可能缺的控制面键（v0.7.97 追加的旧条目）→ 文本级加性补齐。
# task_timeout_s 0 = 不限（2026-12-26：子任务以全面完成为主，非正常结束靠引擎自愈续跑；
# 此前 7200 只是补缺省，不会覆盖用户已写的值）
TEAM_PROFILE_PATCH = {
    "task_timeout_s": "    task_timeout_s: 0\n",
    "task_type_help": "    task_type_help: full\n",
    "completion_gate": "    completion_gate: team\n",
    "team_budget": team_budget_yaml(),
}


def _patch_team_entry(text: str, data: dict) -> tuple[str, list[str]]:
    """给已存在的 `  team:` 条目文本级补缺键（不重排原文）。返回 (新文本, 补了哪些键)。"""
    team = (data.get("profiles") or {}).get("team") or {}
    missing = [k for k in TEAM_PROFILE_PATCH if k not in team]
    if not missing:
        return text, []
    lines = text.splitlines(keepends=True)
    start = next((i for i, ln in enumerate(lines) if ln.rstrip("\n") == "  team:"), None)
    if start is None:
        return text, []
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].strip() and not lines[j].startswith("    "):
            end = j
            break
    insert = "".join(TEAM_PROFILE_PATCH[k] for k in TEAM_PROFILE_PATCH if k in missing)
    return "".join(lines[:end]) + insert + "".join(lines[end:]), missing


def ensure_team_profile() -> dict:
    """「团队」任务类型登记（加性迁移）：数据根 registry.yaml 是用户定制层时，
    refresh_default_assets 不会覆盖它（生产实证：数据根 registry 与任一 release
    原版都不同），仓内新增的 team 角色就进不了老部署。这里只在**数据根**副本
    缺 `team` 条目时追加（原文不重排，先备份 .pre-opc-team.bak），代码根副本
    永不改；team.md 缺失时从代码根拷入数据根（与 refresh 缺失即拷同语义）。"""
    import yaml

    from . import profile as profile_mod
    from .config import BUILTIN_SKILLS_DIR, CODE_ROOT, behavior_dirs

    out = {"appended": False, "team_md_copied": False, "budget_bumped": False}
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
        # 旧缺省预算（40/400 万/8；80/20M/16）一次性抬到 TEAM_BUDGET_DEFAULT：一轮三路只读审查就用尽，
        # 把完工门要求的评审派单也拒了（2026-12-17 实证）；用户改过的不动
        bumped = False
        cur_tb = (data["profiles"]["team"] or {}).get("team_budget")
        for legacy in profile_mod.TEAM_BUDGET_LEGACY_DEFAULTS:
            if cur_tb == legacy:
                old_block = profile_mod.team_budget_yaml(legacy)
                if old_block in text:
                    text = text.replace(old_block, profile_mod.team_budget_yaml())
                    bumped = True
                break
        # 旧 team 条目缺控制面键 → 文本级加性补齐（先备份 .pre-team-gate.bak）
        new_text, missing = _patch_team_entry(text, data)
        if missing or bumped:
            bak2 = target.with_name("registry.yaml.pre-team-gate.bak")
            if not bak2.exists():
                shutil.copy2(target, bak2)
            target.write_text(new_text, encoding="utf-8")
            profile_mod.reset_cache()
            out.update(patched=missing, budget_bumped=bumped, backup=str(bak2))
        return out
    backup = target.with_name("registry.yaml.pre-opc-team.bak")
    shutil.copy2(target, backup)
    target.write_text(text.rstrip("\n") + "\n\n" + TEAM_PROFILE_ENTRY, encoding="utf-8")
    profile_mod.reset_cache()
    out.update(appended=True, backup=str(backup))
    return out
