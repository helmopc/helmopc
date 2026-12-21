#!/usr/bin/env python3
"""生成配置参考 docs/reference/config.md（从 Config dataclass 的**代码默认值**：段 / 键 / 类型 / 默认值）。

用 `Config()` 直接实例化而不是 `config.CONFIG`：后者是 load_config() 合并了数据根 config.yaml / 环境变量后的
运行时值（沙箱探测等随机器变），生成结果会因环境漂移、漂移门必红。

用法：python scripts/gen_docs_config.py [--check]
读者：高级用户 / 运维。说明列见 docs/CONFIG.md 的分段表（人写）；本页保证键名 / 类型 / 默认值与代码零漂移。
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "reference" / "config.md"


def _walk(obj, prefix=""):
    for f in dataclasses.fields(obj):
        v = getattr(obj, f.name)
        key = f"{prefix}{f.name}"
        if dataclasses.is_dataclass(v) and not isinstance(v, type):
            yield from _walk(v, key + ".")
        else:
            yield key, v


def _fmt(v) -> str:
    s = repr(v)
    if len(s) > 80:
        s = s[:77] + "…"
    if "`" in s:
        s = s.replace("`", "\\`")
    return f"`{s}`" if s else "（空）"


def render() -> str:
    from helmopc_webui.config import Config
    CONFIG = Config()                                   # 纯代码默认值（不读 config.yaml / 环境变量）
    lines = ["<!-- 本文件由 scripts/gen_docs_config.py 从 Config 代码默认值生成，勿手改；CI 校验漂移 -->",
             "# 配置参考（键 / 类型 / 默认值）", "",
             "> 读者：高级用户 / 运维 ｜ 前置：知道配置文件位置——`$HELMOPC_WEBUI_HOME/config.yaml`（默认 `~/.helmopc-data/config.yaml`），"
             "环境变量 `HELMOPC_*` 覆盖见各键说明。", "",
             "本页由代码默认值生成，保证键名 / 类型 / 默认值零漂移；**每段的语义、可选范围与示例**见 [CONFIG.md](../CONFIG.md) 的分段表。"
             "默认值 `None` 表示「跟随自动探测 / 不启用」；含密钥的键一律留空，请通过环境变量或保险库注入，不要写进版本库。", ""]
    cur = None
    rows = []
    for key, val in _walk(CONFIG):
        sec = key.rsplit(".", 1)[0] if "." in key else "(根)"
        if sec != cur:
            if rows:
                lines += rows + [""]
            rows = []
            cur = sec
            lines += [f"## `{sec}`", "", "| 键 | 类型 | 默认值 |", "|---|---|---|"]
        rows.append(f"| `{key}` | {type(val).__name__} | {_fmt(val)} |")
    lines += rows + [""]
    lines += ["## 改配置的三种方式", "",
              "1. 配置文件：`$HELMOPC_WEBUI_HOME/config.yaml`（YAML，键路径用点分层级写嵌套），改后重启 webui 生效。",
              "2. 环境变量：`HELMOPC_<SECTION>_<KEY>`（见 [CONFIG.md](../CONFIG.md) 的环境变量表）。",
              "3. 管理面「设置」页（仅 admin）：改的是运行时值，部分键仍需重启。", ""]
    return "\n".join(lines)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if cur != text:
            print(f"DRIFT: {OUT.relative_to(ROOT)} 与 CONFIG 默认值不一致，请运行 python scripts/gen_docs_config.py")
            return 1
        print("OK config.md")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print("written", OUT.relative_to(ROOT), len(text.splitlines()), "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
