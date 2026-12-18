"""改进清单 P0 小修对赌（2026-12-17，用户「开工呗」）。

P0-1 engine.py fire-and-forget 任务持引用（不持引用的 task 可能被 GC 中途回收——Python 文档明示；
     重启恢复三路径最不能丢）；P0-2 canary 检测失败 / 审批后 trust admit 失败不再静默（日志+审计）；
     P0-3 预览 iframe 带 sandbox。
"""
from __future__ import annotations

import asyncio
import re
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------------------------------------------------------------- P0-1
def test_engine_has_no_bare_create_task():
    """engine.py 里除 _spawn 自身与 _workers[sid]（已持引用）外不得有裸 asyncio.create_task。"""
    src = _read("helmopc_webui/engine.py")
    assert len(re.findall(r"asyncio\.create_task\(", src)) == 2
    assert "self._bg.add(task)" in src and "task.add_done_callback(self._on_bg_done)" in src
    # 重启恢复三路径都走 _spawn
    for name in ("_adopt_turn", "_replay_and_finish_async", "_salvage_interrupted"):
        assert f"self._spawn(self.{name}(" in src, name


def test_engine_spawn_holds_references_and_logs_failures(caplog):
    from helmopc_webui.engine import Engine
    fake = types.SimpleNamespace(_bg=set())
    fake._on_bg_done = Engine._on_bg_done.__get__(fake)

    async def ok():
        return 1

    async def boom():
        raise RuntimeError("后台任务炸了")

    async def main():
        t1 = Engine._spawn(fake, ok(), name="ok")
        t2 = Engine._spawn(fake, boom(), name="boom")
        t3 = Engine._spawn(fake, asyncio.sleep(10), name="sleep")
        assert {t1, t2, t3} <= fake._bg, "创建即在持引用集合里"
        t3.cancel()
        await asyncio.gather(t1, t2, t3, return_exceptions=True)
        await asyncio.sleep(0)
        assert fake._bg == set(), "完成/异常/取消都移出集合（不泄漏）"

    with caplog.at_level("WARNING"):
        asyncio.run(main())
    assert any("boom" in r.getMessage() and "炸了" in r.getMessage() for r in caplog.records), \
        [r.getMessage() for r in caplog.records]


# ---------------------------------------------------------------- P0-2
def test_canary_failure_is_fail_open_but_visible(monkeypatch, caplog, tmp_path):
    from helmopc_webui.config import CONFIG
    from helmopc_webui.security import canary, policy
    monkeypatch.setattr(CONFIG.security, "canary_enabled", True, raising=False)
    monkeypatch.chdir(tmp_path)

    def _boom(cmd):
        raise RuntimeError("蜜罐表坏了")
    monkeypatch.setattr(canary, "hit", _boom)
    seen: list[tuple] = []
    monkeypatch.setattr(policy, "audit", lambda *a, **k: seen.append((a, k)))
    monkeypatch.setattr(policy, "_canary_err_seen", False)
    import logging
    with caplog.at_level(logging.WARNING, logger="helmopc_webui.security.policy"):
        d1 = policy.check_command("ls", source="cli")
        d2 = policy.check_command("ls", source="cli")
    assert d1.matched != "canary" and d2.matched != "canary", "蜜罐面坏不能把 Bash 全拦（fail-open 保持）"
    warns = [r for r in caplog.records if "canary" in r.getMessage()]
    assert len(warns) == 1, "首次 warning，之后降 debug（不逐命令刷屏）"
    assert any(call[0] and call[0][0] == "canary_error" for call in seen), seen


def test_approval_admit_failure_is_logged():
    """approve.py：admit 失败分支不再 `pass`（静态断言：except 块里有 log.warning + 审计事件）。"""
    src = _read("helmopc_webui/security/approve.py")
    i = src.index("admit as _admit")
    block = src[i:i + 900]
    assert "except Exception as e" in block and "log.warning(" in block
    assert "approval_admit_failed" in block
    assert "approval_admit_failed" in _read("helmopc_webui/security/audit.py"), "审计事件类型已登记"


# ---------------------------------------------------------------- P0-3
def test_file_preview_iframes_are_sandboxed_or_pdf_blob():
    """代码质量审查点名 FilePreview iframe 无 sandbox——核实：HTML/md 预览 iframe 本就带 sandbox
    （且不给 allow-same-origin）；唯一无 sandbox 的是 PDF iframe，其 src 是前端自造的 blob:
    URL（Blob 类型 application/pdf，内容来自 /file?raw=1），浏览器按 PDF 渲染不会当 HTML 执行。
    对赌锁住这个不变量：以后新增 iframe 必须带 sandbox，或仍是 PDF blob。"""
    src = _read("ui/src/components/FilePreview.tsx")
    tags = re.findall(r"<iframe\b[^>]*>", src)
    assert len(tags) == 3, tags
    for tag in tags:
        if "sandbox" in tag:
            assert "allow-same-origin" not in tag, "allow-scripts 与 allow-same-origin 同开=沙箱形同虚设"
        else:
            assert "src={pdfUrl}" in tag, f"无 sandbox 的 iframe 只能是 PDF blob：{tag}"
    assert "new Blob([await resp.arrayBuffer()], { type: 'application/pdf' })" in src
