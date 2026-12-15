#!/usr/bin/env python3
"""交接契约确定性校验（岗位主 Skill 共用脚本，每岗一份同源拷贝）。

用法：python3 scripts/check_handoff.py <交接文档.md> [--artifacts-root DIR]
退出码：0=通过；1=结构缺节或交付物路径不存在；2=用法错误。

校验（MAST「验证太浅」的机器层对策——不让模型自评代替）：
  1. 必含五节：## 结论 / ## 交付物 / ## 证据 / ## 未完成与原因 / ## 建议下一步
  2. 「## 交付物」下每行 `- <路径>：<说明>` 或 `- <路径>: <说明>` 的路径须真实存在
     （相对路径按 --artifacts-root 或文档所在目录解析；非路径条目跳过）
  3. 「阻塞：」只能出现在首行（与引擎 SUBAGENT_PROMPT 对齐）
  4. 禁用词：「已完成」「已测试」若出现在「未完成」节 → 报错（状态混写）
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED = ("## 结论", "## 交付物", "## 证据", "## 未完成与原因", "## 建议下一步")
PATH_RE = re.compile(r"^\s*[-*]\s+`?([^`：:]+?)`?\s*[：:]\s*(.+)$")


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("usage: check_handoff.py <handoff.md> [--artifacts-root DIR]")
        return 2
    doc = Path(args[0])
    if not doc.is_file():
        print(f"FAIL 文档不存在: {doc}")
        return 1
    root = doc.parent
    if "--artifacts-root" in argv:
        root = Path(argv[argv.index("--artifacts-root") + 1])
    text = doc.read_text(encoding="utf-8", errors="replace")
    errs: list[str] = []

    # 1) 必含节
    pos = {}
    for sec in REQUIRED:
        i = text.find(sec)
        if i < 0:
            errs.append(f"缺节: {sec}")
        else:
            pos[sec] = i
    if len(pos) == len(REQUIRED) and list(pos.values()) != sorted(pos.values()):
        errs.append("节顺序应为: " + " → ".join(REQUIRED))

    # 2) 交付物路径存在
    if "## 交付物" in pos:
        start = pos["## 交付物"] + len("## 交付物")
        end = min((v for v in pos.values() if v > pos["## 交付物"]), default=len(text))
        body = text[start:end]
        n_items = 0
        for line in body.splitlines():
            if not line.strip().startswith(("-", "*")):
                continue
            n_items += 1
            m = PATH_RE.match(line)
            if not m:
                continue
            p = m.group(1).strip().strip("`\"'")
            # 含空格/中文的短句视为文本交付而非路径
            if not p or " " in p or re.search(r"[\u4e00-\u9fff]", p):
                continue
            cand = (root / p) if not Path(p).is_absolute() else Path(p)
            if not cand.exists():
                errs.append(f"交付物路径不存在: {p}")
        if n_items == 0:
            errs.append("「## 交付物」下无条目")

    # 3) 阻塞只能在首行
    for i, line in enumerate(text.splitlines()):
        if line.strip().startswith("阻塞：") and i != 0 and not line.strip().startswith("-"):
            errs.append(f"「阻塞：」出现在第 {i + 1} 行（只允许首行）")
            break

    # 4) 状态混写
    if "## 未完成与原因" in pos:
        start = pos["## 未完成与原因"] + len("## 未完成与原因")
        end = min((v for v in pos.values() if v > pos["## 未完成与原因"]), default=len(text))
        seg = text[start:end]
        if re.search(r"已完成|已测试|已验证", seg) and "无" not in seg[:20]:
            errs.append("「未完成」节出现「已完成/已测试/已验证」——状态混写")

    if errs:
        print("FAIL")
        for e in errs:
            print("  -", e)
        return 1
    print("OK 交接契约结构完整，交付物路径存在")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
