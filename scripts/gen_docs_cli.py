#!/usr/bin/env python3
"""生成 CLI 参考 docs/reference/cli.md（从 argparse --help 原文，杜绝手抄漂移）。

用法：python scripts/gen_docs_cli.py            # 写入
      python scripts/gen_docs_cli.py --check    # 与仓库现文件比对，漂移则 exit 1（CI docs job）
读者：新用户 / 高级用户。入口：helmopc（引擎 CLI，别名 helm/opc）、helmopc-web（平台 webui，别名 helm-web/opc-web）。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "reference" / "cli.md"
ENTRIES = [
    ("helmopc", "引擎 CLI：一次性运行 / 无头事件流 / 交互式 REPL（别名 `helm`、`opc`）", ["helmopc", "--help"]),
    ("helmopc-web", "平台 webui：serve / upgrade / release / token / ops 等子命令（别名 `helm-web`、`opc-web`）",
     ["helmopc-web", "--help"]),
]


def _help(argv: list[str]) -> tuple[int, str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT), "HELMOPC_WEBUI_HOME": "/tmp/helmopc-docs-gen-home"}
    Path(env["HELMOPC_WEBUI_HOME"]).mkdir(parents=True, exist_ok=True)
    mod = "helmopc" if argv[0] == "helmopc" else "helmopc_webui.cli"
    args = [sys.executable, "-m", mod, *argv[1:]]
    r = subprocess.run(args, capture_output=True, text=True, env=env, cwd="/", timeout=120)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def render() -> str:
    parts = ["<!-- 本文件由 scripts/gen_docs_cli.py 从 --help 生成，勿手改；CI 校验漂移 -->",
             "# 命令行参考", "",
             "> 读者：新用户 / 高级用户 ｜ 前置：已按[安装指南](../getting-started/install.md)装好 `helmopc`。",
             "> 每个命令的参数以本页为准（由 `--help` 原文生成）；退出码：`0` 正常、非 `0` 见各命令说明与"
             "[故障排查](../troubleshooting.md)。", ""]
    for name, desc, argv in ENTRIES:
        rc, text = _help(argv)
        parts += [f"## `{name}`", "", desc, "", f"<!-- gen:{name} rc={rc} -->", "```text", text.rstrip(), "```", ""]
    parts += ["## 常用示例", "",
              "```bash",
              "# 一次性运行（人类可读输出）",
              "helmopc -p \"把当前目录的 README 翻译成英文\" --output-format text",
              "",
              "# 无头事件流（Claude Code stream-json 方言，供 supervisor 消费）",
              "helmopc -p \"跑测试并汇总失败\" --output-format stream-json --verbose",
              "",
              "# 续上一个会话（会话 id 见输出或 ~/.helmopc-data/sessions/）",
              "helmopc -p \"继续\" --resume <session-id>",
              "",
              "# 起平台 webui（默认 http://127.0.0.1:8792）",
              "helmopc-web serve",
              "```", "",
              "占位符统一用 `<...>` 尖括号：`<session-id>`、`<your-api-key>`；替换后再执行。", ""]
    return "\n".join(parts)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if cur != text:
            print(f"DRIFT: {OUT.relative_to(ROOT)} 与 --help 输出不一致，请运行 python scripts/gen_docs_cli.py")
            return 1
        print("OK cli.md")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print("written", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
