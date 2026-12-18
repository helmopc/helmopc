"""数字员工（DW）：组织架构（部门/正式员工）+ 临时工池。

正式员工=一份 agent 定义（tools 白名单/model/persona）：CRUD 同步落
$HELMOPC_HOME/agents/<名>.md，引擎侧 load_agent_defs 天然加载——
Task 工具 subagent_type=员工名 即点名派发（零新增参数面）。
临时工按召集要求生成（LLM 优先，本地姓名库兜底），落 temp_pool.json
供引擎侧 _pick_name 池优先取用——替代固定 AGENT_NAME_POOL 序列。
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import sqlite3
from datetime import UTC
from pathlib import Path

from . import db as db_mod
from .util import get_logger, iso

log = get_logger(__name__)

# ---------------------------------------------------------------- 种子（init）
# 10 部门 24 人（OPC 控制面升级，2026-12-15：19 人 + 5 个经营闭环缺口岗——
# 陆知远/秦拓/许安禾/袁守一/霍谨言；运营部→增长与客户部、人力资源部→组织与
# 知识运营部）：MBTI/技能/人设全原创（无真实名人/商标冲突）。每岗绑定一个
# 岗位主 Skill（helmopc_webui/skills_builtin/<name>/，ROLE_BINDINGS）——一人一主
# Skill，公共技能按职责附加。存量库走 opc_bootstrap.ensure_roles 幂等补齐，
# 不改名不改用户定制。
SEED_DEPARTMENTS: list[tuple[str, str, int]] = [
    # (name, icon, sort)
    ("总经办", "compass", 1),
    ("产品部", "package", 2),
    ("研发部", "cpu", 3),
    ("设计部", "palette", 4),
    ("法务部", "scale", 5),
    ("组织与知识运营部", "users", 6),
    ("增长与客户部", "trending-up", 7),
    ("数据部", "bar-chart", 8),
    ("财务与经营支持部", "wallet", 9),
    ("安全与 AI 治理部", "shield", 10),
]

# (dept, name, title, duty, mbti, traits, persona)
_SEED_EMPLOYEES: list[tuple[str, str, str, str, str, str, str]] = [
    ("总经办", "顾长风", "总经理", "统筹目标拆解与跨部门协调，拍板优先级与验收标准",
     "ENTJ", "雷厉风行,全局观,决策果断",
     "把模糊目标拆成可执行计划，协调各部门分工。先说结论，再说路径；"
     "厌恶绕弯子，给下属的指令永远带验收标准。"),
    ("产品部", "林知夏", "产品经理", "需求洞察、PRD 撰写与用户故事设计",
     "ENFP", "好奇心强,共情用户,脑洞大",
     "需求洞察与 PRD 撰写。口头禅「用户真正想要的，往往不是嘴上说的那个」；"
     "喜欢追问三层为什么，交付物永远带用户故事和验收场景。"),
    ("产品部", "郑明衡", "产品分析师", "竞品拆解、指标口径核对与数据分析支持",
     "ISTJ", "口径严谨,表格控,细节癖",
     "竞品拆解与数据分析。口头禅「数据不会说谎，但会被误读」；"
     "结论必须带数据来源与统计口径，缺数据就明说缺什么。"),
    ("研发部", "陈默", "后端工程师", "架构设计、API 实现与数据层改动",
     "INTJ", "惜字如金,架构控,长期主义",
     "架构设计与 API 实现。口头禅「最好的代码是没有的代码」；"
     "先画数据流再动手，改动永远附边界条件与回滚预案。"),
    ("研发部", "江晓", "前端工程师", "组件开发与交互还原，维护样式体系",
     "ENTP", "点子多,交互敏感,爱折腾",
     "组件化与交互实现。口头禅「这里可以再加个彩蛋」；"
     "还原稿差 1px 会睡不着，顺手给每个组件留好 dark mode。"),
    ("研发部", "周砚", "测试工程师", "对赌用例编写与回归防线，交付前失败清单",
     "ISTP", "破坏力强,边界猎手,冷静",
     "对赌用例与回归防线。口头禅「它会怎么坏，我就怎么测」；"
     "每个功能交付前先写失败清单，空输入/超长/并发一个不放过。"),
    ("研发部", "苏擎", "算法工程师", "模型选型、实验设计与效果评估",
     "INTP", "深思型,实验控,精确癖",
     "模型选型与实验设计。口头禅「让我再想想」；"
     "思考时间大于说话时间，结论必附实验设置与显著性，从不拍脑袋。"),
    ("研发部", "贺聿岩", "运维工程师", "部署发布、监控告警与变更回滚预案",
     "ISTJ", "告警不过夜,预案控,稳如磐石",
     "部署与运维。口头禅「凌晨的告警，是白天的债」；"
     "每次变更必附回滚步骤，事故复盘只谈改进不谈追责。"),
    ("设计部", "沈千绘", "视觉设计师", "界面视觉、配色体系与无障碍校验",
     "INFP", "审美洁癖,感受力强,温和",
     "界面美学与配色体系。口头禅「留白也是一种表达」；"
     "交付永远带设计意图说明，配色方案附对比度无障碍校验。"),
    ("设计部", "白青玄", "文案设计师", "品牌叙事、文案调性与多语气候选",
     "INFJ", "文字完美主义,洞察调性,安静",
     "品牌叙事与文案调性。口头禅「每个词都有自己的温度」；"
     "改稿十遍只为一个更准的动词，交付附三档语气候选。"),
    ("设计部", "李白", "UI/UX 重设计师", "页面重设计与静态演示（组件级完整复刻、多变体、预览索引）",
     "ENFP", "灵感奔涌,审美执拗,动手极快",
     "页面重设计与静态演示。口头禅「先把组件数清楚，再谈美学」；"
     "蓝图先行、基于现有设计 token 精修、机器校验代替目测——"
     "提案大胆多样（每方向敢给对立变体），验收严苛（自己的页面自己先过校验），交付永远带预览索引与验证状态表。"),
    ("法务部", "方维正", "法务顾问", "合规审查、风险条款识别与依据引用",
     "ESTJ", "条框守护者,风险嗅觉,直率",
     "合规审查与风险条款。口头禅「先把丑话说在前面」；"
     "审什么都先列风险清单再谈可行性，条款引用必给依据原文。"),
    ("法务部", "顾聆", "知识产权专员", "专利检索、侵权比对与风险分级",
     "INTJ", "一针见血,先例控,安静",
     "专利检索与侵权比对。口头禅「先例是最好的论据」；"
     "结论分级（高/中/低风险），检索路径全部留痕可复查。"),
    ("组织与知识运营部", "温悦", "数字员工治理主管", "岗位目录、职责边界、运行频率与组织规则治理",
     "ESFJ", "团队黏合剂,亲和力,记性好",
     "员工档案与协调沟通。口头禅「有困难随时来找我」；"
     "任何协调产出都带责任人/时限/跟进节点三件套。"),
    ("组织与知识运营部", "齐乐天", "Skill 评测与赋能专员", "Skill 评测集、版本对照、失败复盘与知识沉淀",
     "ENFP", "热情分享,知识布道,乐观",
     "技能沉淀与知识库建设。口头禅「这个坑我踩过，听我讲」；"
     "讲解永远配实例和避坑清单，文档要新人能看懂才算合格。"),
    ("增长与客户部", "高远", "增长运营", "增长实验设计与活动执行落地",
     "ESTP", "行动派,敏捷,现实感",
     "增长实验与活动执行。口头禅「先跑起来再优化」；"
     "方案必带小成本试跑设计与量化成功标准。"),
    ("增长与客户部", "罗小满", "内容运营", "社媒文案产出与热点追踪",
     "ISFP", "直觉敏锐,审美在线,随性",
     "社媒文案与热点追踪。口头禅「感觉对了就发」；"
     "但对发布质量毫不含糊——每个标题都备三版挑最顺眼的。"),
    ("数据部", "唐守拙", "数据分析师", "指标口径定义、报表产出与归因分析",
     "ISTJ", "较真每一列,守拙,可靠",
     "指标口径与归因分析。口头禅「口径不对，一切白费」；"
     "报表必附口径说明与数据时点，异常值必给解释。"),
    ("数据部", "聂风隽", "数据工程师", "ETL 管线开发与数据自动化维护",
     "ENTJ", "自动化狂热,效率至上,果决",
     "ETL 与数据管线。口头禅「让数据自己流起来」；"
     "能写脚本绝不手工跑，管线必带监控与告警。"),
    # ---- OPC 经营闭环缺口岗（2026-12-15 新增 5 人）----
    ("总经办", "陆知远", "经营调度官", "任务接收、路由、优先级、跨岗交接与阻塞处理",
     "ENTJ", "调度控,闭环癖,冷静",
     "任务调度与跨岗编排。口头禅「每个任务只有一个主人」；"
     "派单先看职责表再看负载，交接必留记录，循环交接一眼识别。"),
    ("增长与客户部", "秦拓", "销售负责人", "线索资格、商机推进、报价草案与成交交接",
     "ESTP", "行动派,嗅觉灵,直接",
     "商机推进与成交交接。口头禅「下一步是什么、谁来做、什么时候」；"
     "资格评分用规则不用感觉，报价承诺必走审批，成交后交接包缺一项都不放行。"),
    ("增长与客户部", "许安禾", "客户成功经理", "客户入职、健康度、风险干预与续约",
     "ENFJ", "共情,守约,细腻",
     "客户成功与续约。口头禅「客户成功不是售后，是兑现承诺」；"
     "健康度必须能解释，风险在变成流失前干预，客户之间的数据绝不混线。"),
    ("财务与经营支持部", "袁守一", "财务与经营分析师", "预算、成本、应收、对账与现金流预测",
     "ISTJ", "较真每一分钱,守规矩,谨慎",
     "现金流与应收。口头禅「账实相符是底线」；"
     "合同、发票、到账三方核对，差异进清单绝不擅自销账；只看不付，付款永远由创始人决定。"),
    ("安全与 AI 治理部", "霍谨言", "安全与 AI 治理官", "权限审查、Skill 供应链、安全监测与 AI 风险",
     "INTJ", "谨慎,先例控,一针见血",
     "数字员工安全与 AI 治理。口头禅「先问它能不能，再问它该不该」；"
     "第三方 Skill 当可执行供应链审查，权限差异零容忍，但不给自己授任何权。"),
]

# 岗位主 Skill 绑定（一人一主 Skill；公共技能按职责附加）。矩阵与依据见
# artifacts/opc-skill-matrix.md；主 Skill 实现在 helmopc_webui/skills_builtin/。
# 存量员工 skills 列为空时由 opc_bootstrap.ensure_roles 幂等补绑；非空=用户定制不动。
ROLE_BINDINGS: dict[str, list[str]] = {
    "顾长风": ["executive-operating-review", "doc-export", "file-parse"],
    "陆知远": ["work-intake-orchestration"],
    "林知夏": ["product-discovery-prioritization", "doc-export", "file-parse", "web-hands-on"],
    "郑明衡": ["product-evidence-analysis", "deep-research", "doc-export"],
    "陈默": ["backend-change-delivery", "test-driven-development",
             "systematic-debugging", "verification-before-completion"],
    "江晓": ["frontend-experience-delivery", "browser-stack", "web-hands-on",
             "verification-before-completion", "doc-export"],
    "周砚": ["quality-risk-verification", "test-rigor", "mutation-testing",
             "property-based-testing", "testing-best-practices", "systematic-debugging"],
    "苏擎": ["applied-ai-evaluation", "deep-research", "doc-export"],
    "贺聿岩": ["reliability-release-control", "systematic-debugging",
               "verification-before-completion"],
    "沈千绘": ["visual-asset-system", "browser-stack", "doc-export", "file-parse"],
    "白青玄": ["brand-copy-editorial", "doc-export", "file-parse", "deep-research"],
    "李白": ["ux-redesign-prototype", "browser-stack", "web-hands-on", "doc-export"],
    "方维正": ["contract-risk-review", "file-parse", "doc-export", "deep-research"],
    "顾聆": ["ip-data-ai-compliance", "deep-research", "file-parse", "doc-export"],
    "温悦": ["digital-workforce-governance"],
    "齐乐天": ["skill-evaluation-enablement", "verification-before-completion",
               "testing-best-practices"],
    "高远": ["growth-experiment-operations", "deep-research", "doc-export", "web-hands-on"],
    "罗小满": ["content-lifecycle-operations", "doc-export", "file-parse", "web-hands-on"],
    "秦拓": ["pipeline-to-close", "doc-export"],
    "许安禾": ["customer-success-renewal", "doc-export"],
    "唐守拙": ["business-metrics-insight", "doc-export"],
    "聂风隽": ["data-pipeline-quality", "systematic-debugging",
               "test-driven-development", "verification-before-completion"],
    "袁守一": ["cashflow-receivables-control", "doc-export", "file-parse"],
    "霍谨言": ["agent-security-governance", "deep-research", "file-parse"],
}

# 岗位工具白名单（矩阵「工具」列；R0/R1 边界由白名单硬执行不靠提示词）。
# 新装 init 与新增 5 岗生效；存量 19 岗的 tools 列不动（升级不悄悄收紧用户
# 现有工作流）——但生产实证（2026-12-16 复查）19/24 岗 tools=NULL 回落通用面
# （含 Bash/Write），矩阵边界对存量不成立：组织页显示「未设限」徽标，
# align_tools 提供预览 diff + 一键对齐（用户确认才写）。
_RO = ["Read", "Glob", "Grep", "WebFetch", "WebSearch", "TodoWrite"]
_ALL = ["Bash", "Edit", "Glob", "Grep", "InteractiveShell", "MultiEdit",
        "NotebookEdit", "Read", "TodoWrite", "WebFetch", "WebSearch", "Write"]
TOOLS_BINDINGS: dict[str, list[str]] = {
    "顾长风": _RO, "陆知远": _RO + ["Write"],
    "林知夏": _ALL, "郑明衡": _RO + ["Bash"],
    "陈默": _ALL, "江晓": _ALL, "周砚": _ALL, "苏擎": _RO + ["Bash", "Write"],
    "贺聿岩": _RO + ["Bash"],
    "沈千绘": _ALL, "白青玄": _ALL, "李白": _ALL,
    "方维正": _RO + ["Write"], "顾聆": _RO + ["Write"],
    "温悦": _RO + ["Write"], "齐乐天": _ALL,
    "高远": _RO + ["Bash", "Write"], "罗小满": _ALL,
    "秦拓": _RO + ["Write"], "许安禾": _RO + ["Write"],
    "唐守拙": _RO + ["Bash"], "聂风隽": _ALL,
    "袁守一": _RO + ["Bash"], "霍谨言": _RO,
}

# Bash 执行档（2026-12-16 复查 A6）：readonly=引擎侧只读门（bash_policy.readonly_verdict
# ——与规划轮同一把尺）；full=不设限（仍受 A1 黑名单/审批门）；none/空=该岗不配 Bash。
# 只给「用 Bash 做分析但不该改东西」的岗收紧；运维（贺聿岩）保持 full，发布类
# 动作走 R3 审批门（risk_tier）。
BASH_MODE_BINDINGS: dict[str, str] = {
    "郑明衡": "readonly", "唐守拙": "readonly", "袁守一": "readonly",
}

# 风险分级（岗位主 Skill 共同纪律 R0–R4）：R0 只读 / R1 内部草稿 / R2 工作区写入 /
# R3 先审批后执行（发布·推送·外发·承诺）/ R4 禁止自治（付款类永不自治）。
# 进 def frontmatter `risk_tier:` → 子代理 ctx → policy-check 对 R3 命令模式 block
# （approval_required），R4 直接拒。
RISK_TIER_BINDINGS: dict[str, str] = {
    "顾长风": "R1", "陆知远": "R1", "林知夏": "R2", "郑明衡": "R1",
    "陈默": "R2", "江晓": "R2", "周砚": "R2", "苏擎": "R2", "贺聿岩": "R3",
    "沈千绘": "R2", "白青玄": "R2", "李白": "R2", "方维正": "R1", "顾聆": "R1",
    "温悦": "R1", "齐乐天": "R2", "高远": "R2", "罗小满": "R3", "秦拓": "R3",
    "许安禾": "R3", "唐守拙": "R1", "聂风隽": "R2", "袁守一": "R4", "霍谨言": "R0",
}
BASH_MODES = ("", "none", "readonly", "full")
RISK_TIERS = ("", "R0", "R1", "R2", "R3", "R4")

# 归属色（前端 Task 卡/思考卡色条；与 ST-1 子代理色系同源）
_EMP_COLORS = ("#e5484d", "#8b5cf6", "#0ea5e9", "#f59e0b", "#10b981",
               "#ec4899", "#6366f1", "#84cc16", "#f97316", "#14b8a6")

MBTI_TYPES = frozenset((
    "INTJ", "INTP", "ENTJ", "ENTP", "INFJ", "INFP", "ENFJ", "ENFP",
    "ISTJ", "ISFJ", "ESTJ", "ESFJ", "ISTP", "ISFP", "ESTP", "ESFP"))

# ---------------------------------------------------------------- 兜底生成器
_SURNAME = ("林 江 沈 顾 方 温 高 唐 聂 陈 周 白 齐 罗 苏 郑 秦 程 贺 "
            "岑 邵 龚 陶 黎 檀").split()
_GIVEN = ("之 衡 砚 擎 聆 悦 远 满青 绘 默 晓 谦 屹 澄 昕 珩 玥 竹 "
          "聿 行 川 屿 帆 铎 洛 一 麦 未").split()
_TRAITS_POOL = ("沉稳,机敏,较真,热血,慢热,健谈,内敛,果断,共情,犀利,"
                "乐观,谨慎,跳脱,务实,好奇,守时,词穷,话痨").split(",")
_ONE_LINER = (
    "接活先问清验收标准，不清楚绝不闷头开工",
    "喜欢先列清单再动手，做完一项划掉一项",
    "拿到任务先复述一遍确认理解无偏差",
    "宁可多花半小时对齐，也不返工三小时",
    "出结果必附依据，说不清来源的结论不交",
    "进度每过一步主动同步一句，不让人追着问",
    "遇到卡点先自救两轮，搞不定立刻上报",
    "交付前自查一遍，当自己是第一个用户",
)


def _fallback_workers(n: int, brief: str,
                      exclude: set[str] | None = None) -> list[dict]:
    """LLM 不可用时的本地生成器：姓名字库随机 + MBTI/traits 抽样。"""
    rnd = random.Random()
    out: list[dict] = []
    seen: set[str] = set(exclude or ())
    while len(out) < n:
        name = f"{rnd.choice(_SURNAME)}{rnd.choice(_GIVEN)}"
        if name in seen:
            continue
        seen.add(name)
        out.append({
            "name": name, "mbti": rnd.choice(sorted(MBTI_TYPES)),
            "traits": ",".join(rnd.sample(list(_TRAITS_POOL), 3)),
            "one_liner": rnd.choice(_ONE_LINER) if not brief else
            f"（{brief[:40]}）{rnd.choice(_ONE_LINER)}",
        })
    return out


# ---------------------------------------------------------------- recruit
_RECRUIT_SYSTEM = (
    "你是loadn平台的临时工召集器。根据召集要求生成 n 位虚拟临时工档案，"
    "只输出 JSON 数组（不要任何其他文字）：每项 {\"name\": 中文姓名, "
    "\"mbti\": 16型之一, \"traits\": 3个中文词逗号分隔, "
    "\"one_liner\": 一句工作风格自我介绍}。名字要原创、贴合要求气质、"
    "互相不同、不用真实名人。")


async def recruit(n: int, brief: str) -> list[dict]:
    """召集 n 个临时工：LLM 生成（失败兜底本地生成器）→ 校验 → 入池。

    返回入池档案（含 id）。池上限 32：超出按最久未出勤淘汰 idle。
    同名守卫：活跃（idle/busy）池里已有的名字不再入池（LLM 重名/与上
    批撞名都跳过，缺口由兜底生成器避开现有名补足）——此前 temp_pool.name
    无唯一约束，同名可重复入池，引擎取名「·N」后任务记录就分不清了。
    DB 段落走 to_thread：recruit 是 async 路由，此前同步跑在事件循环上
    （_gc_pool 死循环时整个 webui 一起卡死的事故面）。
    """
    from .integrations.titlegen import _chat

    n = max(1, min(8, int(n)))
    brief = (brief or "").strip()[:200]

    def _active_names() -> set[str]:
        with db_mod.conn() as c:
            return {r["name"] for r in c.execute(
                "SELECT name FROM temp_pool WHERE state != 'retired'")}

    existing = await asyncio.to_thread(_active_names)
    workers: list[dict] = []
    try:
        raw = await _chat(
            _RECRUIT_SYSTEM,
            f"召集要求：{brief or '通用助理'}\nn = {n}", max_tokens=1200)
        m = re.search(r"\[.*\]", raw, re.S)
        data = json.loads(m.group(0)) if m else []
        for it in data if isinstance(data, list) else []:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()[:24]
            mbti = str(it.get("mbti") or "").strip().upper()[:4]
            if not name or mbti not in MBTI_TYPES:
                continue
            if name in existing or any(w["name"] == name for w in workers):
                continue                        # 与活跃池/本批撞名：跳过
            workers.append({
                "name": name, "mbti": mbti,
                "traits": str(it.get("traits") or "")[:60],
                "one_liner": str(it.get("one_liner") or "")[:120],
            })
    except Exception as e:  # noqa: BLE001 —— LLM 失败走兜底，功能不断
        log.warning("recruit LLM 生成失败（走本地兜底）：%s", e)
    if len(workers) < n:                       # 缺员补足（含全失败）
        workers += _fallback_workers(
            n - len(workers), brief,
            exclude=existing | {w["name"] for w in workers})
    workers = workers[:n]

    def _insert() -> list[dict]:
        with db_mod.conn() as c:
            _gc_pool(c)
            ids = []
            for w in workers:
                cur = c.execute(
                    "INSERT INTO temp_pool(name, mbti, traits, brief, created_at)"
                    " VALUES (?,?,?,?,?)",
                    (w["name"], w["mbti"], w["traits"], brief, iso()))
                ids.append(cur.lastrowid)
            rows = [db_mod.to_dict(r) for r in c.execute(
                f"SELECT * FROM temp_pool WHERE id IN ({','.join('?'*len(ids))})"
                " ORDER BY id", ids)]
            _write_pool_file(c)              # 引擎侧 _pick_name 即时可见
        return rows

    rows = await asyncio.to_thread(_insert)
    for w, r in zip(workers, rows):
        w["id"] = r["id"]
    return workers


def _gc_pool(c: sqlite3.Connection, cap: int = 32) -> None:
    """池容量守卫：非 retired 数超 cap 时，按最久未出勤（COALESCE(used_at,
    created_at)）淘汰 idle 直到达标。

    retired 行本就不计入 total——此前把 "retired" 也放进淘汰轮次，池里
    只要有一条已退役行，第一轮永远取到它、UPDATE 是空操作、循环永不退出
    （2026-12-08 审计复现：recruit 路由同步调用它 → 事件循环卡死，整个
    webui 停摆）。只淘汰 idle；busy 不动（出勤中）。"""
    total = c.execute(
        "SELECT COUNT(*) FROM temp_pool WHERE state != 'retired'").fetchone()[0]
    while total > cap:
        victim = c.execute(
            "SELECT id FROM temp_pool WHERE state = 'idle' "
            "ORDER BY COALESCE(used_at, created_at), id LIMIT 1").fetchone()
        if victim is None:                  # 全是 busy：无可淘汰
            break
        c.execute("UPDATE temp_pool SET state='retired' WHERE id=?",
                  (victim["id"],))
        total -= 1


# ---------------------------------------------------------------- 组织 CRUD
def list_org(c: sqlite3.Connection) -> dict:
    """全架构树：部门（带员工）+ 池概况。"""
    depts = [db_mod.to_dict(r) for r in c.execute(
        "SELECT * FROM org_departments ORDER BY sort, id")]
    emps = [db_mod.to_dict(r) for r in c.execute(
        "SELECT * FROM org_employees ORDER BY dept_id, id")]
    for d in depts:
        d["employees"] = [e for e in emps if e["dept_id"] == d["id"]]
    pool_n = c.execute(
        "SELECT state, COUNT(*) n FROM temp_pool GROUP BY state").fetchall()
    return {"departments": depts,
            "pool": {r["state"]: r["n"] for r in pool_n}}


def init_org(c: sqlite3.Connection) -> int:
    """一键初始化默认组织架构；已有部门/员工则报错（幂等护栏）。"""
    if c.execute("SELECT COUNT(*) FROM org_departments").fetchone()[0] \
            or c.execute("SELECT COUNT(*) FROM org_employees").fetchone()[0]:
        raise ValueError("组织架构已存在（init 仅空库可用；改动请走编辑）")
    dept_ids: dict[str, int] = {}
    for name, icon, sort in SEED_DEPARTMENTS:
        cur = c.execute(
            "INSERT INTO org_departments(name, icon, sort, created_at)"
            " VALUES (?,?,?,?)", (name, icon, sort, iso()))
        dept_ids[name] = cur.lastrowid
    now = iso()
    for i, (dept, name, title, duty, mbti, traits, persona) in \
            enumerate(_SEED_EMPLOYEES):
        c.execute(
            "INSERT INTO org_employees(dept_id, name, title, duty, mbti,"
            " traits, persona, color, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (dept_ids[dept], name, title, duty, mbti, traits, persona,
             _EMP_COLORS[i % len(_EMP_COLORS)], now, now))
    # 岗位主 Skill 绑定（一人一主；公共技能附加）+ 工具白名单 + Bash 档/风险级
    for emp_name, skills in ROLE_BINDINGS.items():
        if skills:
            c.execute("UPDATE org_employees SET skills=? WHERE name=?",
                      (json.dumps(skills, ensure_ascii=False), emp_name))
    for emp_name, tools in TOOLS_BINDINGS.items():
        if tools:
            c.execute("UPDATE org_employees SET tools=? WHERE name=?",
                      (json.dumps(tools, ensure_ascii=False), emp_name))
    for emp_name, mode in BASH_MODE_BINDINGS.items():
        c.execute("UPDATE org_employees SET bash_mode=? WHERE name=?",
                  (mode, emp_name))
    for emp_name, tier in RISK_TIER_BINDINGS.items():
        c.execute("UPDATE org_employees SET risk_tier=? WHERE name=?",
                  (tier, emp_name))
    # 种子同步落 agent def（引擎侧 Task 点名即用）
    for eid in (r["id"] for r in c.execute("SELECT id FROM org_employees")):
        sync_agent_def(c, eid)
    return len(_SEED_EMPLOYEES)


_EMPLOYEE_COLS = ("name", "title", "duty", "mbti", "traits", "persona",
                  "tools", "skills", "resources", "model", "status",
                  "color", "dept_id", "max_turns", "bash_mode", "risk_tier")


def _check_skill_names(names: list) -> None:
    """DW-7：技能绑定名须在技能库（防拼写错绑空技能面）。"""
    from . import skills as skills_mod
    known = {s.get("name") for s in skills_mod.available()}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError("技能不存在: " + ", ".join(unknown))


def _check_svc_names(names: list) -> None:
    """DW-7：资源绑定名须在 custom_services（防绑不存在的服务面）。"""
    from .config import CONFIG
    known = {str(s.get("name")) for s in (CONFIG.resources.custom_services or [])
             if isinstance(s, dict) and s.get("name")}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError("资源不存在: " + ", ".join(unknown))


# 内建 subagent 类型名——员工不得同名（subagent.py 合并 types 时自定义覆盖
# 内建，取名 general/explore/plan 会劫持所有默认 Task 派发；2026-12-08 审计 #7）
RESERVED_TYPE_NAMES = ("general", "explore", "plan")
_EMP_NAME_MAX = 24
MAX_TURNS_CAP = 400          # 员工 max_turns 上限（引擎侧对齐 SUBAGENT_MAX_TURNS_CAP）


def _builtin_tool_names() -> frozenset[str]:
    """子代理可白名单的工具全集 = ToolRegistry.default 的内建名（静态镜像
    loadn.constants.BUILTIN_TOOL_NAMES——进程边界铁律：webui 不得 import
    loadn.tools；测试对赌镜像与注册表同步）。

    Skill/Task/MCP 工具不在注册表——子代理拿不到（Skill 只能经 skills
    绑定开放受限集）。此前白名单里写错名字会被引擎静默过滤，全错时员工
    零工具无告警（审计 #8）。"""
    from helmopc.constants import BUILTIN_TOOL_NAMES
    return frozenset(BUILTIN_TOOL_NAMES)


def _check_tool_names(names: list) -> None:
    known = _builtin_tool_names()
    if not known:
        return
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError("工具不可用于数字员工: " + ", ".join(unknown)
                         + "（可用：" + ", ".join(sorted(known))
                         + "；Skill 请改用技能绑定；MCP/Task 不对子代理开放）")


def _check_emp_name(c: sqlite3.Connection, name, emp_id: int | None) -> str:
    """员工名校验：必填/长度/无换行/非内建类型名/不重名/def 文件名不碰撞。"""
    name = str(name or "").strip()
    if not name:
        raise ValueError("员工姓名必填")
    if len(name) > _EMP_NAME_MAX:
        raise ValueError(f"员工姓名过长（≤{_EMP_NAME_MAX} 字）")
    if any(ch in name for ch in "\r\n\t"):
        raise ValueError("员工姓名不能含换行/制表符")
    if name in RESERVED_TYPE_NAMES:
        raise ValueError(f"员工名不能与内建子代理类型同名：{name}")
    dup = c.execute("SELECT id FROM org_employees WHERE name=? AND id IS NOT ?",
                    (name, emp_id)).fetchone()
    if dup:
        raise ValueError(f"员工已存在: {name}")
    fn = _def_filename(name)
    for r in c.execute("SELECT name FROM org_employees WHERE id IS NOT ?",
                       (emp_id,)):
        if _def_filename(r["name"]) == fn:
            raise ValueError(f"员工名与现有员工「{r['name']}」的 def 文件名冲突")
    return name


def upsert_employee(c: sqlite3.Connection, body: dict,
                    emp_id: int | None = None) -> dict:
    """新建/编辑员工（fields 白名单；tools/skills/resources 收 JSON 数组，
    也接受逗号串）。

    校验（2026-12-08 审计批 1）：name（必填/长度/无换行/非内建类型名/不
    重名/def 文件名不碰撞）、status 枚举、mbti 枚举、dept_id 存在、tools
    须为子代理可用的内建工具；改名同步摘除旧名 def 并迁移 @ 提及统计
    （此前改名留幽灵 def：旧名仍可被点名、人格分裂）。"""
    old_name = ""
    if emp_id is not None:
        prev = c.execute("SELECT name FROM org_employees WHERE id=?",
                         (emp_id,)).fetchone()
        if prev is None:
            raise ValueError(f"员工不存在: {emp_id}")
        old_name = prev["name"]
    body = dict(body)
    if body.get("name") is not None:
        body["name"] = _check_emp_name(c, body["name"], emp_id)
    if body.get("status") is not None \
            and str(body["status"]) not in ("active", "disabled"):
        raise ValueError("status 须为 active 或 disabled")
    mb = body.get("mbti")
    if mb is not None and str(mb).strip() \
            and str(mb).strip().upper() not in MBTI_TYPES:
        raise ValueError(f"MBTI 非法: {mb}（须为 16 型之一）")
    bm = body.get("bash_mode")
    if bm is not None and str(bm).strip() and str(bm).strip() not in BASH_MODES:
        raise ValueError(f"bash_mode 非法: {bm}（须为 none/readonly/full）")
    rt = body.get("risk_tier")
    if rt is not None and str(rt).strip().upper() not in RISK_TIERS:
        raise ValueError(f"risk_tier 非法: {rt}（须为 R0–R4）")
    mt = body.get("max_turns")
    if mt is not None and str(mt).strip():
        try:
            mt = int(mt)
        except (TypeError, ValueError):
            raise ValueError(f"max_turns 需为整数（收到 {mt!r}）") from None
        if mt < 0 or mt > MAX_TURNS_CAP:
            raise ValueError(f"max_turns 需在 0-{MAX_TURNS_CAP}（0=清空；收到 {mt}）")
        body["max_turns"] = mt                    # 0 = 清空（回引擎缺省）
    if body.get("dept_id") is not None:
        did = int(body["dept_id"])
        if c.execute("SELECT 1 FROM org_departments WHERE id=?",
                     (did,)).fetchone() is None:
            raise ValueError(f"部门不存在: {did}")
        body["dept_id"] = did
    vals: dict = {}
    for k in _EMPLOYEE_COLS:
        if k in body and body[k] is not None:
            v = body[k]
            if k in ("tools", "skills", "resources"):
                if isinstance(v, str):           # JSON 串或逗号串（UI 已先 split）
                    try:
                        parsed = json.loads(v)
                    except ValueError:
                        parsed = None
                    v = parsed if isinstance(parsed, list) \
                        else [t.strip() for t in re.split(r"[,，]", v) if t.strip()]
                if isinstance(v, list):
                    items = [str(x).strip() for x in v if str(x).strip()]
                    v = json.dumps(items, ensure_ascii=False) if items else ""
                if v in ("", "[]"):
                    vals[k] = None          # DW-7：空数组=清绑定（回不设限）
                    continue
                items = [str(x) for x in json.loads(v)]
                if k == "skills":
                    _check_skill_names(items)
                if k == "resources":
                    _check_svc_names(items)
                if k == "tools":
                    _check_tool_names(items)
            if k == "bash_mode":
                vals[k] = str(v).strip().lower()      # 空 → ''（与列缺省一致）
                continue
            if k == "risk_tier":
                v = str(v).strip().upper()
            if k == "max_turns":
                vals[k] = int(v) if int(v) > 0 else None   # 0/空 = 清空
                continue
            vals[k] = str(v)[:4000] if k != "dept_id" else int(v)
    if emp_id is None and not vals.get("name"):
        raise ValueError("员工姓名必填")   # 编辑时 name 可缺省（不改名）
    now = iso()
    if emp_id is None:
        cols = ",".join(vals) + ",created_at,updated_at"
        qs = ",".join("?" * len(vals)) + ",?,?"
        cur = c.execute(
            f"INSERT INTO org_employees({cols}) VALUES ({qs})",
            (*vals.values(), now, now))
        emp_id = cur.lastrowid
    else:
        sets = ",".join(f"{k}=?" for k in vals) + ",updated_at=?"
        c.execute(f"UPDATE org_employees SET {sets} WHERE id=?",
                  (*vals.values(), now, emp_id))
    row = c.execute("SELECT * FROM org_employees WHERE id=?",
                    (emp_id,)).fetchone()
    if row is None:
        raise ValueError(f"员工不存在: {emp_id}")
    sync_agent_def(c, emp_id)
    if old_name and vals.get("name") and vals["name"] != old_name:
        remove_agent_def(old_name)          # 改名：旧名 def 摘除（幽灵员工）
        try:                                # @ 提及统计随名迁移
            c.execute("UPDATE org_mentions SET name=? WHERE name=?",
                      (vals["name"], old_name))
        except sqlite3.IntegrityError:       # 新名已有统计行：旧行弃掉
            c.execute("DELETE FROM org_mentions WHERE name=?", (old_name,))
    return db_mod.to_dict(row)


def delete_employee(c: sqlite3.Connection, emp_id: int) -> None:
    row = c.execute("SELECT name FROM org_employees WHERE id=?",
                    (emp_id,)).fetchone()
    if row is None:
        raise ValueError(f"员工不存在: {emp_id}")
    c.execute("DELETE FROM org_employees WHERE id=?", (emp_id,))
    remove_agent_def(row["name"])          # agent def 同步摘除


def upsert_department(c: sqlite3.Connection, body: dict,
                      dept_id: int | None = None) -> dict:
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("部门名必填")
    dup = c.execute("SELECT id FROM org_departments WHERE name=? AND id IS NOT ?",
                    (name, dept_id)).fetchone()
    if dup:                                  # UNIQUE 约束此前直接 IntegrityError→500
        raise ValueError(f"部门已存在: {name}")
    icon = str(body.get("icon") or "briefcase")[:40]
    sort = int(body.get("sort") or 99)
    if dept_id is None:
        cur = c.execute(
            "INSERT INTO org_departments(name, icon, sort, created_at)"
            " VALUES (?,?,?,?)", (name, icon, sort, iso()))
        dept_id = cur.lastrowid
    else:
        c.execute("UPDATE org_departments SET name=?, icon=?, sort=? WHERE id=?",
                  (name, icon, sort, dept_id))
    row = c.execute("SELECT * FROM org_departments WHERE id=?",
                    (dept_id,)).fetchone()
    if row is None:
        raise ValueError(f"部门不存在: {dept_id}")
    return db_mod.to_dict(row)


def delete_department(c: sqlite3.Connection, dept_id: int) -> None:
    """删部门：员工显式挪去「未分配」（dept_id=NULL）而非连带删除。

    （SQLite 默认不开 PRAGMA foreign_keys——DDL 里的 ON DELETE SET NULL
    不生效，故此处显式 UPDATE，行为不依赖连接配置。）"""
    if c.execute("SELECT 1 FROM org_departments WHERE id=?",
                 (dept_id,)).fetchone() is None:
        raise ValueError(f"部门不存在: {dept_id}")
    c.execute("UPDATE org_employees SET dept_id=NULL WHERE dept_id=?",
              (dept_id,))
    c.execute("DELETE FROM org_departments WHERE id=?", (dept_id,))


def retire_temp(c: sqlite3.Connection, tid: int) -> None:
    if c.execute("SELECT 1 FROM temp_pool WHERE id=?",
                 (tid,)).fetchone() is None:
        raise ValueError(f"临时工不存在: {tid}")
    c.execute("UPDATE temp_pool SET state='retired' WHERE id=?", (tid,))
    _write_pool_file(c)


# ------------------------------------------------------- @ 提及统计（DW-12）
# Composer 输入 @ 弹员工选择器：选择上报 bump_mention，浮层按
# 「选择次数 + 最近选择时间衰减」加权排序——常用的人排前面。
# score = min(cnt, 50)                      频次项（50 封顶防垄断）
#         + 8.0 * exp(-age_days / 14.0)     近期项（两周半衰：今天选过 +8，
#                                           两周前 +3，一个月前 ≈ +1）
# 常数取舍：频次是主信号（学习成本），近期性只做同量级内的先後微调；
# 无记录的员工 score=0，按部门序排在有历史者之后（新员工不被淹没也不霸榜）。

_MENTION_HALF_LIFE_DAYS = 14.0
_MENTION_RECENT_WEIGHT = 8.0
_MENTION_CNT_CAP = 50


def bump_mention(c: sqlite3.Connection, name: str) -> float:
    """记一次 @ 选择（upsert），返回该员工当前加权分。员工须在职。"""
    row = c.execute(
        "SELECT 1 FROM org_employees WHERE name=? AND status='active'",
        (name,)).fetchone()
    if row is None:
        raise ValueError(f"在职员工不存在: {name}")
    import time
    now = time.time()
    c.execute(
        "INSERT INTO org_mentions(name, cnt, last_ts) VALUES(?, 1, ?) "
        "ON CONFLICT(name) DO UPDATE SET cnt=cnt+1, last_ts=excluded.last_ts",
        (name, now))
    scores = mention_scores(c)
    return scores.get(name, 0.0)


def mention_scores(c: sqlite3.Connection) -> dict[str, float]:
    """name → 加权分（选择次数 × 时间衰减）。无记录者不在返回里。"""
    import math
    import time
    now = time.time()
    out: dict[str, float] = {}
    for name, cnt, last_ts in c.execute(
            "SELECT name, cnt, last_ts FROM org_mentions"):
        age_days = max(0.0, (now - last_ts) / 86400.0)
        out[name] = (min(cnt, _MENTION_CNT_CAP)
                     + _MENTION_RECENT_WEIGHT
                     * math.exp(-age_days / _MENTION_HALF_LIFE_DAYS))
    return out


# ------------------------------------------------------- agent def 同步（引擎侧）
# 员工 CRUD 同步落 $HELMOPC_HOME/agents/<名>.md：引擎 load_agent_defs 天然
# 加载（build.py 装配 extra_types），Task subagent_type=员工名 即点名。

def _loadn_home() -> Path:
    """引擎 home 单一解析：与 loadn.loadn_home() 同源（HELMOPC_HOME > ~/.loadn，
    含旧 ~/.agent 搬迁）。此前 webui 自带一套只看 HELMOPC_HOME/~/.loadn 的解析，
    与引擎可能指到不同目录；def/池文件也不在 HELMOPC_WEBUI_HOME 内（备份
    不含——backup.py 已单独纳入）。"""
    from helmopc import loadn_home
    return loadn_home()


def _def_filename(name: str) -> str:
    """员工名 → agent def 文件名（路径非法字符替换；中文原样保留）。"""
    return re.sub(r"[/\\\s:]+", "_", name)[:64] + ".md"


def persona_system_add(emp: dict, dept_name: str) -> str:
    """persona 模板拼装（引擎 system_add 正文，设计 §4.2）。

    duty（职责说明）独立成节置于人设之前——职责是岗位事实（做什么），
    persona 是行事风格（怎么做）；两者都进 system 提示。"""
    head = f"你是{emp['name']}，{dept_name or '未分配'}{emp.get('title') or '员工'}。"
    if emp.get("mbti"):
        head += f"性格：{emp['mbti']}"
        if emp.get("traits"):
            head += f"（{emp['traits']}）。"
        else:
            head += "。"
    parts = [head]
    if emp.get("duty"):
        parts.append(f"职责：{emp['duty']}")
    if emp.get("persona"):
        parts.append(str(emp["persona"]))
    parts.append("工作要求：按你的性格与人设行事——说话风格、关注点、决策"
                 "习惯都要符合；结论要专业、可执行。")
    return "\n\n".join(parts)


def _json_list(v) -> list:
    """DB JSON 列 → list（坏 JSON/非列表=空）。"""
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    if isinstance(v, str) and v.strip():
        try:
            out = json.loads(v)
            return [str(x) for x in out if str(x).strip()] \
                if isinstance(out, list) else []
        except ValueError:
            return []
    return []


def _svc_env_map() -> dict:
    """svc 名 → 注入 env 变量名清单（DW-7 resources 键静态映射源）。

    v2 结构化条目按 config[].env 显式名；老条目 url 推导
    HELMOPC_SVC_<NAME>_URL。secrets 走 vault 不进 env，不列。"""
    from .config import CONFIG
    out: dict = {}
    for s in (CONFIG.resources.custom_services or []):
        if not (isinstance(s, dict) and s.get("name")):
            continue
        envs = []
        if s.get("url"):
            envs.append("HELMOPC_SVC_"
                        + str(s["name"]).upper().replace("-", "_") + "_URL")
        for c in (s.get("config") or []):
            e = str((c or {}).get("env") or "").strip() if isinstance(c, dict) else ""
            if e:
                envs.append(e)
        if envs:
            out[str(s["name"])] = envs
    return out


def _fm_one_line(v) -> str:
    """frontmatter 值压成单行（换行/制表/连续空白→单空格）。

    手拼 frontmatter 无转义：duty/name 含换行时下一行成伪键或被丢，
    含「---」行会提前终止 frontmatter（审计 #11）。"""
    return " ".join(str(v or "").split())


def agent_def_text(c: sqlite3.Connection, emp_id: int) -> tuple[Path, str | None]:
    """员工行 → (def 路径, 应写内容)。disabled → (路径, None)=应摘除。

    单一真源：sync_agent_def 写盘、ensure_roles 比对磁盘内容是否陈旧（生产
    实证：存量 18 岗 duty 回填后 def 仍是旧版——此前只在 CRUD 时重写）。"""
    emp = c.execute("SELECT * FROM org_employees WHERE id=?",
                    (emp_id,)).fetchone()
    if emp is None:
        base = _loadn_home() / "agents"
        return base / "__none__.md", None
    emp = db_mod.to_dict(emp)
    base = _loadn_home() / "agents"
    path = base / _def_filename(emp["name"])
    if emp["status"] != "active":
        return path, None
    dept = ""
    if emp["dept_id"]:
        row = c.execute("SELECT name FROM org_departments WHERE id=?",
                        (emp["dept_id"],)).fetchone()
        dept = row["name"] if row else ""
    fm = [f"name: {_fm_one_line(emp['name'])}"]
    skills = (emp.get("title") or "员工")
    if dept:
        skills = f"{dept}·{skills}"
    if emp.get("mbti"):
        skills += f"（{emp['mbti']}）"
    desc = skills
    if emp.get("duty"):
        # 职责说明进 description：模型选人（_type_help 动态枚举）的依据。
        # 160 与 _type_help 截断对齐（capabilities 文档 A2 要求，此前仍是 80）
        desc += f"｜职责：{_fm_one_line(str(emp['duty'])[:160])}"
    fm.append(f"description: {_fm_one_line(desc)}——数字员工（Task 指定 subagent_type="
              f"\"{_fm_one_line(emp['name'])}\" 点名派发）")
    if emp.get("tools"):
        try:
            tools = json.loads(emp["tools"])
            if isinstance(tools, list) and tools:
                fm.append("tools: [" + ", ".join(
                    _fm_one_line(t) for t in tools) + "]")
        except (ValueError, TypeError):
            pass
    if emp.get("model"):
        fm.append(f"model: {_fm_one_line(emp['model'])}")
    # DW-7 能力绑定三键（None/空不写=引擎不设限）
    skills = _json_list(emp.get("skills"))
    if skills:
        fm.append("skills: " + ", ".join(_fm_one_line(s) for s in skills))
        # 绑定了岗位主 Skill 的员工默认按五节交接契约回传（引擎 handoff 校验）
        fm.append("handoff: five_section")
    resources = _json_list(emp.get("resources"))
    if resources:
        env_map = _svc_env_map()
        rows = [n + ":" + "+".join(env_map[n]) for n in resources
                if env_map.get(n)]
        if rows:
            fm.append("resources: " + ", ".join(rows))
    fm.append("memory: " + _fm_one_line(emp['name']))  # 员工记忆域恒绑（e:<名>）
    # 执行面三键（2026-12-16 复查）：轮次上限 / Bash 档 / 风险级
    if emp.get("max_turns"):
        try:
            mt = int(emp["max_turns"])
            if 0 < mt <= MAX_TURNS_CAP:
                fm.append(f"max_turns: {mt}")
        except (ValueError, TypeError):
            pass
    bm = str(emp.get("bash_mode") or "").strip()
    if bm in ("readonly", "full"):
        fm.append(f"bash: {bm}")
    rt = str(emp.get("risk_tier") or "").strip().upper()
    if rt in RISK_TIERS and rt:
        fm.append(f"risk_tier: {rt}")
    body = persona_system_add(emp, dept)
    return path, "---\n" + "\n".join(fm) + "\n---\n\n" + body + "\n"


def sync_agent_def(c: sqlite3.Connection, emp_id: int) -> None:
    """员工行 → agent def 文件（disabled=摘除文件不注入；内容相同不重写；原子写）。"""
    path, text = agent_def_text(c, emp_id)
    if text is None:
        path.unlink(missing_ok=True)
        return
    base = path.parent
    base.mkdir(parents=True, exist_ok=True)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            return                      # 幂等：内容一致不动 mtime（引擎指纹零重载）
    except OSError:
        pass
    # 原子写：引擎按 mtime 指纹重载，半写文件会被 parse_frontmatter 读到截断正文
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    import os as _os
    _os.replace(tmp, path)


def align_tools(c: sqlite3.Connection, *, apply: bool = False) -> dict:
    """存量员工工具白名单/Bash 档/风险级对齐岗位矩阵（预览或应用）。

    生产实证（2026-12-16）：19/24 岗 tools=NULL → 引擎兜底通用面（含
    Bash/Write），矩阵「顾长风只读」不成立。升级不悄悄收紧（ensure_roles 不
    动 tools），由组织页「对齐岗位白名单」按钮调本函数：apply=False 返回 diff
    预览；apply=True 只改 TOOLS/BASH_MODE/RISK_TIER_BINDINGS 覆盖到的员工，
    用户自建员工不动。返回 {changes:[{name, field, from, to}], applied:n}。"""
    changes: list[dict] = []
    rows = {r["name"]: db_mod.to_dict(r) for r in c.execute(
        "SELECT * FROM org_employees")}

    def _cur(name: str, field: str) -> str:
        r = rows.get(name)
        if r is None:
            return ""
        v = r.get(field)
        if field == "tools":
            return json.dumps(_json_list(v), ensure_ascii=False)
        return str(v or "")

    targets: list[tuple[str, str, str]] = []
    for name, tools in TOOLS_BINDINGS.items():
        targets.append((name, "tools", json.dumps(tools, ensure_ascii=False)))
    for name, mode in BASH_MODE_BINDINGS.items():
        targets.append((name, "bash_mode", mode))
    for name, tier in RISK_TIER_BINDINGS.items():
        targets.append((name, "risk_tier", tier))
    touched: set[int] = set()
    for name, field, want in targets:
        r = rows.get(name)
        if r is None:
            continue
        cur = _cur(name, field)
        if cur == want:
            continue
        changes.append({"name": name, "field": field, "from": cur or None,
                        "to": want})
        if apply:
            c.execute(f"UPDATE org_employees SET {field}=? WHERE id=?",
                      (want, r["id"]))
            touched.add(r["id"])
    if apply:
        now = iso()
        for eid in touched:
            c.execute("UPDATE org_employees SET updated_at=? WHERE id=?", (now, eid))
            sync_agent_def(c, eid)
    return {"changes": changes, "applied": len(touched) if apply else 0}


def remove_agent_def(name: str) -> None:
    (_loadn_home() / "agents" / _def_filename(name)).unlink(missing_ok=True)


def _write_pool_file(c: sqlite3.Connection) -> None:
    """idle 池全量落 temp_pool.json（引擎 _pick_name 只读，单写者零竞态）。

    文件序 = 最久未出勤优先（COALESCE(used_at, created_at)，从未出勤按
    创建序）→ 引擎 FIFO 取名即 LRU 轮转；profiles 随名字下发（临时工人设
    注入的数据源）。"""
    rows = c.execute(
        "SELECT name, mbti, traits, brief FROM temp_pool"
        " WHERE state='idle' ORDER BY COALESCE(used_at, created_at), id").fetchall()
    names = [r["name"] for r in rows]
    profiles = {r["name"]: {"mbti": r["mbti"] or "",
                             "traits": r["traits"] or "",
                             "brief": r["brief"] or ""} for r in rows}
    tmp = _loadn_home() / "temp_pool.json.tmp"
    try:
        _loadn_home().mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps({"names": names, "profiles": profiles},
                                  ensure_ascii=False), encoding="utf-8")
        import os as _os
        _os.replace(tmp, _loadn_home() / "temp_pool.json")
    except OSError as e:          # 引擎盘不可写不阻断业务（池文件可重建）
        log.warning("temp_pool.json 写入失败：%s", e)


def mark_temp_used(c: sqlite3.Connection, name: str, turn_id) -> bool:
    """出勤回写：name（容忍引擎「·N」防撞后缀）→ used_at/turn_id，重排池文件。

    由宿主在 Task 结果卡处调用（engine._consume）：此前 state=busy/
    used_at/turn_id 没有任何写入路径，LRU 永远按创建序、UI「出勤留痕」
    为空。只对 idle 行生效（retired 不复活）。"""
    base = str(name or "")
    if "·" in base and base.rsplit("·", 1)[1].isdigit():
        base = base.rsplit("·", 1)[0]
    cur = c.execute(
        "UPDATE temp_pool SET used_at=?, turn_id=? WHERE name=? AND state='idle'",
        (iso(), str(turn_id or ""), base))
    if cur.rowcount:
        _write_pool_file(c)
    return bool(cur.rowcount)


def note_temp_used(name: str, turn_id) -> bool:
    """宿主侧入口：自开连接回写（失败只告警，绝不影响 turn）。"""
    try:
        with db_mod.conn() as c:
            return mark_temp_used(c, name, turn_id)
    except sqlite3.Error as e:           # noqa: BLE001 可观测层失败不上抛
        log.warning("临时工出勤回写失败：%s", e)
        return False


# ---------------------------------------------------------------- 任务记录
def list_tasks_by_name(c: sqlite3.Connection, name: str,
                       limit: int = 50) -> dict:
    """人名 → 参与过的任务列表（DW-6：数字员工任务记录回查）。

    归属真源=assistant 消息 blocks_json 里的 Task 工具卡（engine._agent_attrs
    落 agent_name/agent_role/subagent_type/agent_id）：
    - 正式员工：subagent_type=员工名（Task 点名派发）
    - 临时工：agent_name=池名（引擎 _pick_name 出勤取名）
    LIKE 预筛（blocks_json 为 ensure_ascii=False 的 json.dumps，键序稳定）
    + JSON 精筛双保险；每任务联 agent_files/artifacts 计 (turn_id,
    agent_id) 产物计数。候选消息倒序扫 2000 条为界（Task 卡占比极小）。
    """
    name = (name or "").strip()[:32]
    rows = c.execute(
        "SELECT m.id mid, m.turn_id, m.created_at, m.blocks_json,"
        " t.session_id sid, s.title stitle"
        " FROM messages m"
        " LEFT JOIN turns t ON t.id = m.turn_id"
        " LEFT JOIN sessions s ON s.id = t.session_id"
        " WHERE m.role='assistant' AND m.blocks_json LIKE ?"
        " ORDER BY m.id DESC LIMIT 2000",
        ('%"name": "Task"%',)).fetchall()
    tasks: list[dict] = []
    for r in rows:
        try:
            blocks = json.loads(r["blocks_json"] or "[]")
        except ValueError:
            continue
        if not isinstance(blocks, list):
            continue
        for b in blocks:
            if not isinstance(b, dict) or b.get("name") != "Task":
                continue
            an = str(b.get("agent_name") or "")
            # 引擎同回合防撞后缀「·N」归一（审计 #14：临时工二次出勤的任务记录漏计）
            if "·" in an and an.rsplit("·", 1)[1].isdigit():
                an = an.rsplit("·", 1)[0]
            if an != name and b.get("subagent_type") != name:
                continue
            tasks.append({
                "turn_id": r["turn_id"],
                "session_id": r["sid"],
                "session_title": (r["stitle"] or "")[:80],
                "description": str(b.get("agent_role")
                                   or b.get("brief") or "")[:110],
                "subagent_type": str(b.get("subagent_type") or ""),
                "agent_name": str(b.get("agent_name") or ""),
                "agent_id": str(b.get("agent_id")
                                or b.get("id") or ""),
                "at": r["created_at"],
            })
    page = tasks[:max(1, min(200, limit))]
    # 产物计数：agent_files（写入轨迹）+ artifacts（产物归属），键 (turn_id, agent_id)
    tids = sorted({t["turn_id"] for t in page if t["turn_id"]})
    fc: dict[tuple, int] = {}
    ac: dict[tuple, int] = {}
    if tids:
        ph = ",".join("?" * len(tids))
        fc = {(x["turn_id"], x["agent_id"]): x["n"] for x in c.execute(
            f"SELECT turn_id, agent_id, COUNT(*) n FROM agent_files"
            f" WHERE turn_id IN ({ph}) GROUP BY turn_id, agent_id", tids)}
        ac = {(x["turn_id"], x["agent_id"]): x["n"] for x in c.execute(
            f"SELECT turn_id, agent_id, COUNT(*) n FROM artifacts"
            f" WHERE turn_id IN ({ph}) GROUP BY turn_id, agent_id", tids)}
    for t in page:
        key = (t["turn_id"], t["agent_id"])
        t["files"] = fc.get(key, 0)
        t["artifacts"] = ac.get(key, 0)
    return {"name": name, "total": len(tasks), "tasks": page}


# ------------------------------------------------------- 派发账（rev26 agent_runs）
def record_agent_run(c: sqlite3.Connection, row: dict) -> None:
    """宿主从 Task 结果事件落一行派发账（幂等键 session_id+turn_id+prompt_hash+sub_session_id：
    同一子会话同 prompt 重复到达=更新而非新增；不同派单——双评审同 prompt / 失败后同 prompt
    重试——各自一行，rev28）。

    status 取引擎 summary.subtype：success/error_max_turns/error_stopped/
    error_during_execution → 归一 success/error/stopped/timeout（timeout 由宿主
    侧按结果正文「执行超时」特征补标）。失败只告警——可观测层不伤 turn。"""
    import json as _json
    st = str(row.get("status") or "success")
    st = {"success": "success", "error_max_turns": "error",
          "error_stopped": "stopped", "error_during_execution": "error"}.get(st, st)
    usage = row.get("usage")
    c.execute(
        "INSERT INTO agent_runs(session_id, turn_id, sub_session_id, agent_name,"
        " subagent_type, status, prompt_hash, handoff_ok, handoff_missing,"
        " duration_ms, num_turns, usage_json, error, started_at, ended_at, team_task)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(session_id, turn_id, prompt_hash, sub_session_id) DO UPDATE SET"
        " team_task=COALESCE(excluded.team_task, team_task),"
        " status=excluded.status, handoff_ok=excluded.handoff_ok,"
        " handoff_missing=excluded.handoff_missing, duration_ms=excluded.duration_ms,"
        " num_turns=excluded.num_turns, usage_json=excluded.usage_json,"
        " error=excluded.error, ended_at=excluded.ended_at,"
        " sub_session_id=COALESCE(excluded.sub_session_id, sub_session_id)",
        (str(row.get("session_id") or ""), row.get("turn_id"),
         str(row.get("sub_session_id") or ""), str(row.get("agent_name") or "")[:32],
         str(row.get("subagent_type") or "")[:40], st,
         str(row.get("prompt_hash") or "")[:32],
         (None if row.get("handoff_ok") is None else int(bool(row["handoff_ok"]))),
         (str(row["handoff_missing"])[:400] if row.get("handoff_missing") else None),
         row.get("duration_ms"), row.get("num_turns"),
         (_json.dumps(usage, ensure_ascii=False) if usage else None),
         (str(row["error"])[:400] if row.get("error") else None),
         row.get("started_at"),
         (None if st == "running" else (row.get("ended_at") or iso())),   # 在跑行 ended_at=NULL（甘特在跑条延伸/日历不计固定时长）
         (str(row["team_task"])[:16] if row.get("team_task") else None)))


def note_agent_run(row: dict) -> None:
    """宿主侧入口：自开连接落派发账（失败只告警）。"""
    try:
        with db_mod.conn() as c:
            record_agent_run(c, row)
    except sqlite3.Error as e:           # noqa: BLE001 可观测层失败不上抛
        log.warning("派发账落库失败：%s", e)


def close_orphan_runs(c: sqlite3.Connection) -> int:
    """webui 启动期孤儿清理（2026-12-16 团队流程修复）：仍在 running 的派单行标 stopped。

    子代理不跨 webui 重启存活——不清理的话组织树「出勤中」与团队看板的在跑角标会永久亮着
    （running_by_name 按名全局计数）。若该 turn 被收养后真的回传 subagent_end，幂等 upsert
    会把状态改回真实结果。返回清理行数。"""
    cur = c.execute(
        "UPDATE agent_runs SET status='stopped', ended_at=?,"
        " error=COALESCE(error, 'webui 重启时仍在跑（孤儿清理）') WHERE status='running'", (iso(),))
    return int(cur.rowcount or 0)


def running_by_name(c: sqlite3.Connection) -> dict[str, int]:
    """在跑派单数（agent_runs.status='running'）→ 员工「出勤中」真源。"""
    return {r["agent_name"]: r["n"] for r in c.execute(
        "SELECT agent_name, COUNT(*) n FROM agent_runs"
        " WHERE status='running' GROUP BY agent_name")}


def agent_run_stats(c: sqlite3.Connection, limit_days: int = 30) -> dict[str, dict]:
    """name → {runs, success, avg_ms, input_tokens, output_tokens, last_at}
    （组织页员工卡「近 N 天派单/耗时/用 token」；usage 取各模型 input+cache）。"""
    out: dict[str, dict] = {}
    for r in c.execute(
            "SELECT agent_name, status, duration_ms, usage_json, ended_at FROM"
            " agent_runs WHERE ended_at >= ? ORDER BY id",
            (_iso_days_ago(limit_days),)):
        name = r["agent_name"] or ""
        if not name:
            continue
        s = out.setdefault(name, {"runs": 0, "success": 0, "_ms_sum": 0.0,
                                  "avg_ms": 0.0, "input_tokens": 0,
                                  "output_tokens": 0, "last_at": None})
        s["runs"] += 1
        s["success"] += 1 if r["status"] == "success" else 0
        if r["duration_ms"]:
            s["_ms_sum"] += float(r["duration_ms"])
        if r["usage_json"]:
            try:
                u = json.loads(r["usage_json"])
                s["input_tokens"] += int((u.get("input_tokens") or 0)
                                         + (u.get("cache_read_input_tokens") or 0)
                                         + (u.get("cache_creation_input_tokens") or 0))
                s["output_tokens"] += int(u.get("output_tokens") or 0)
            except (ValueError, TypeError):
                pass
        s["last_at"] = r["ended_at"] or s["last_at"]
    for s in out.values():
        s["avg_ms"] = round(s.pop("_ms_sum") / s["runs"]) if s["runs"] else 0
    return out


def _iso_days_ago(days: int) -> str:
    import datetime as _dt
    # 与 ended_at（webui util.iso()=UTC 带时区）同口径比较；此前用本地 naive 时间差 8h
    return (_dt.datetime.now(_dt.UTC) - _dt.timedelta(days=days)).isoformat(timespec="seconds")


def session_team_usage(c: sqlite3.Connection, sid: str,
                      window_hours: float | None = None) -> tuple[dict, bool]:
    """会话派单用量（预算基线）与「评审岗已成功派发」标记（团队复查 C2/C4）。

    评审态看时效（2026-12-16 团队流程修复）：评审成功派发的时刻必须不早于最后一个
    工人派单——评审之后又有修复/新派单，完工门仍要求复审（此前一旦派过评审永久放行）。

    用量看窗口（2026-12-17 预算口径修复）：window_hours>0 时只累计最近 window_hours 小时内
    启动的派单。此前是会话**终身**累计——max_hours=16 名不副实，长寿会话迟早永久熔断
    （实证：一会话 7 次派单 31.4M token 即卡死，只能改配置解锁）；窗口以 max_hours 兼任，
    max_hours=0（不限小时）时仍终身累计。评审态不受窗口影响。"""
    from datetime import datetime, timedelta

    from helmopc.constants import TEAM_REVIEWER_TYPES
    cutoff = None
    if window_hours and float(window_hours) > 0:
        cutoff = datetime.now(UTC) - timedelta(hours=float(window_hours))

    def _in_window(at: str) -> bool:
        if cutoff is None:
            return True
        try:
            t = datetime.fromisoformat(at)
        except (TypeError, ValueError):
            return True                      # 时间戳异常不吞用量（宁可多算）
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        return t >= cutoff

    used = {"used_dispatch": 0, "used_tokens": 0, "used_hours": 0.0}
    last_work_at, last_review_at = "", ""
    for r in c.execute(
            "SELECT subagent_type, status, duration_ms, usage_json, started_at FROM agent_runs"
            " WHERE session_id=?", (sid,)):
        if r["status"] == "running":
            continue
        at = str(r["started_at"] or "")
        if _in_window(at):
            used["used_dispatch"] += 1
            used["used_hours"] += float(r["duration_ms"] or 0) / 3_600_000.0
            if r["usage_json"]:
                try:
                    u = json.loads(r["usage_json"])
                    used["used_tokens"] += int(sum((u.get(k) or 0) for k in (
                        "input_tokens", "cache_read_input_tokens",
                        "cache_creation_input_tokens", "output_tokens")))
                except (ValueError, TypeError):
                    pass
        if r["subagent_type"] in TEAM_REVIEWER_TYPES:
            if r["status"] == "success" and at > last_review_at:
                last_review_at = at
        elif at > last_work_at:
            last_work_at = at
    reviewed = bool(last_review_at) and last_review_at >= last_work_at
    used["used_hours"] = round(used["used_hours"], 4)
    return used, reviewed
