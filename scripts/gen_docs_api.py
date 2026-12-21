#!/usr/bin/env python3
"""生成 API 参考 docs/reference/api.md（从 FastAPI openapi()，含认证面/属主口径注记）。

用法：python scripts/gen_docs_api.py [--check]
读者：高级用户 / 集成方。端点集与 tests/contract/test_api_surface.py 的快照同源。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "reference" / "api.md"


def plane(path: str) -> str:
    from helmopc_webui.api.app import _ADMIN_PREFIXES, _ADMIN_READ_PREFIXES, _SESSION_ADMIN_SUFFIXES
    if path.startswith(_ADMIN_PREFIXES):
        return "管理面（admin）"
    if path.startswith(_ADMIN_READ_PREFIXES):
        return "管理读面（GET 需 admin；写面按路由）"
    if path.rstrip("/").split("/")[-1] in _SESSION_ADMIN_SUFFIXES:
        return "会话级破坏性端点（token 双头）"
    return "普通面（登录即可；按属主隔离）"


def render() -> str:
    from helmopc_webui.api.app import app
    spec = app.openapi()
    rows = []
    for p in sorted(spec["paths"]):
        if not p.startswith("/api"):
            continue
        for m, d in sorted(spec["paths"][p].items()):
            if m not in ("get", "post", "put", "patch", "delete"):
                continue
            summary = (d.get("summary") or "").strip()
            rows.append((m.upper(), f"`{p}`", plane(p), summary))
    lines = ["<!-- 本文件由 scripts/gen_docs_api.py 从 openapi() 生成，勿手改；CI 校验漂移 -->",
             "# HTTP API 参考", "",
             "> 读者：高级用户 / 集成方 ｜ 前置：平台 webui 已启动（`helmopc-web serve`），默认 `http://127.0.0.1:8792`。",
             "> 本页由 OpenAPI 导出（端点集与 `tests/contract/test_api_surface.py` 快照同源）；参数/返回体细节看"
             "各端点的 `GET /docs`（Swagger UI，token 通道）或源码 docstring。", "",
             "## 认证", "",
             "- **token 通道**：请求头 `Authorization: Bearer <server-token>`（兼容 `X-Helmopc-Token` / 旧名 `X-Loadn-Token`；"
             "SSE 可用 `?token=`）。token 是超级用户通道（绕过属主，CLI / 存量部署语义）。",
             "- **cookie 会话通道**：`POST /api/auth/login` 后的 httpOnly cookie（`/api/auth/*`）；admin / user 两角色，"
             "普通用户只见自己拥有的资源（会话 / 项目 / 产物 / 定时 / Webhook / 记忆 / 待确认等），越权一律 404 不暴露存在性。",
             "- **宽限期**：机生 token 后 14 天内匿名可访问（仅当尚未建账号）；建首个 admin 账号即结束。",
             "- **写面的不可逆动作**（邮件 / 短信 / 支付 / 凭证写入等）走审批：`/api/admin/approvals` + 一次性确认码。", "",
             "## 端点表", "",
             "| 方法 | 路径 | 面 | 说明 |", "|---|---|---|---|"]
    for m, p, pl, s in rows:
        lines.append(f"| {m} | {p} | {pl} | {s} |")
    lines += ["", "## 约定", "",
              "- 错误体：FastAPI 风格 `{\"detail\": \"...\"}`（422 的 detail 为数组）；401 触发前端登录门；403 `admin required` 表示 cookie 用户碰了管理面。",
              "- 时间：ISO-8601 UTC（如 `2026-12-21T01:13:31+00:00`）；列表按 `updated_at` 倒序（任务列表 = 「最近动作」倒序，运行中的 turn 会按活动心跳刷新）。",
              "- 分页：`limit` ≤ 上限（列表类 200–500 不等），`offset`；SSE 事件流用 `GET /api/sessions/{sid}/events`（Last-Event-ID 续传）。", ""]
    return "\n".join(lines)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if cur != text:
            print(f"DRIFT: {OUT.relative_to(ROOT)} 与 openapi() 不一致，请运行 python scripts/gen_docs_api.py")
            return 1
        print("OK api.md")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print("written", OUT.relative_to(ROOT), len(text.splitlines()), "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
