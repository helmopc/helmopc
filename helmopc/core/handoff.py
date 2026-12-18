"""交接契约确定性校验（团队功能复查 B1，2026-12-16）。

五节契约是岗位主 Skill 与团队 lead 之间的交接协议；此前只有 24 份同源的
`scripts/check_handoff.py`（零运行时调用）。本模块是引擎侧单一真源：
Task 工具在 handoff=five_section 时对子代理最终文本调用 `check()`，把结论
前置成一行机器头（`[handoff ok]` / `[handoff 缺节: …｜路径不存在: …`），
lead 据此退回——「缺节退回」从模型自觉变成系统标红。24 份脚本保留为
人在终端跑的薄壳（规则以本模块为准，测试对账两边一致）。

校验（MAST「验证太浅」的机器层对策——不让模型自评代替）：
  1. 必含五节且有序：## 结论 / ## 交付物 / ## 证据 / ## 未完成与原因 / ## 建议下一步
  2. 「## 交付物」下每行 `- <路径>：<说明>` 的路径须真实存在（相对 root；非路径条目跳过）
  3. 「阻塞：」只能出现在首行（与引擎 SUBAGENT_PROMPT 对齐；引擎加的前缀行
     ——「（子代理未正常结束…）」「【部分成果…】」「[团队预算]…」——不计）
  4. 「未完成」节禁用「已完成」「已测试」（状态混写）
  5. 「结论」节非空
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED = ("## 结论", "## 交付物", "## 证据", "## 未完成与原因", "## 建议下一步")
PATH_RE = re.compile(r"^\s*[-*]\s+`?([^`：:]+?)`?\s*[：:]\s*(.+)$")
_ENGINE_PREFIX_RE = re.compile(
    r"^(（子代理未正常结束|【部分成果|\[团队预算\]|\[handoff )")
# 像路径的条目：含 / 或 . 扩展名（排除「无」「见上文」等纯说明）
_PATHY_RE = re.compile(r"[\w\-./]+\.[A-Za-z0-9]{1,8}$|/")


@dataclass
class HandoffResult:
    ok: bool
    missing: list[str] = field(default_factory=list)      # 缺节/顺序问题
    bad_paths: list[str] = field(default_factory=list)    # 交付物路径不存在
    mixed_status: bool = False
    blocked_not_first: bool = False
    empty_conclusion: bool = False

    @property
    def header(self) -> str:
        if self.ok:
            return "[handoff ok]"
        parts = []
        if self.missing:
            parts.append("缺节/顺序: " + ", ".join(self.missing))
        if self.bad_paths:
            parts.append("路径不存在: " + ", ".join(self.bad_paths[:8]))
        if self.mixed_status:
            parts.append("状态混写（未完成节含「已完成/已测试」）")
        if self.blocked_not_first:
            parts.append("「阻塞：」只能在首行")
        if self.empty_conclusion:
            parts.append("结论节为空")
        return "[handoff 未过｜" + "｜".join(parts) + "｜请按五节契约补齐后重交]"

    @property
    def missing_text(self) -> str:
        return "" if self.ok else self.header[1:-1][:400]


def _strip_engine_prefix(text: str) -> tuple[str, str]:
    """剥离引擎加的前缀行（返回 前缀, 正文）。"""
    lines = text.splitlines()
    i = 0
    while i < len(lines) and (not lines[i].strip()
                              or _ENGINE_PREFIX_RE.match(lines[i].strip())):
        i += 1
    return "\n".join(lines[:i]), "\n".join(lines[i:])


def check(text: str, root: Path | str | None = None) -> HandoffResult:
    """五节契约校验（纯函数）。root=None → 路径存在性按 cwd 解析（相对路径）。"""
    prefix, body = _strip_engine_prefix(text or "")
    res = HandoffResult(ok=True)
    pos: dict[str, int] = {}
    for sec in REQUIRED:
        i = body.find(sec)
        if i < 0:
            res.missing.append(sec)
        else:
            pos[sec] = i
    if len(pos) == len(REQUIRED) and list(pos.values()) != sorted(pos.values()):
        res.missing.append("顺序应为 " + " → ".join(REQUIRED))

    def _section(sec: str) -> str:
        if sec not in pos:
            return ""
        start = pos[sec] + len(sec)
        end = min((v for v in pos.values() if v > pos[sec]), default=len(body))
        return body[start:end]

    root_p = Path(root) if root is not None else Path.cwd()
    if "## 交付物" in pos:
        for line in _section("## 交付物").splitlines():
            if not line.strip().startswith(("-", "*")):
                continue
            m = PATH_RE.match(line)
            if not m:
                continue
            cand = m.group(1).strip().strip("`\"' ")
            if not _PATHY_RE.search(cand) or cand.startswith(("http://", "https://")):
                continue                      # 非路径条目（说明/名称）跳过
            p = Path(cand)
            if not p.is_absolute():
                p = root_p / p
            if not p.exists():
                res.bad_paths.append(cand)

    if "## 未完成与原因" in pos:
        if re.search(r"已完成|已测试", _section("## 未完成与原因")):
            res.mixed_status = True
    if "## 结论" in pos and not _section("## 结论").strip():
        res.empty_conclusion = True
    for ln in body.splitlines()[1:]:          # 首行之后出现「阻塞：」即违规
        if "阻塞：" in ln:
            res.blocked_not_first = True
            break
    res.ok = not (res.missing or res.bad_paths or res.mixed_status
                  or res.blocked_not_first or res.empty_conclusion)
    return res
