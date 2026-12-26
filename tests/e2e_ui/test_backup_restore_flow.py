"""跨模块集成链路第三条（B 模式）：备份 → 验证 → 恢复（独立数据根的真服务子进程）。

恢复（helmopc_webui.backup.cmd_backup_restore）按设计只有 CLI 入口：交互确认、
要求服务停机（WAL 为空）、整库回滚并 rsync --delete workspace——在 e2e 共享库里
做会波及其他用例。故本链路自起**独立数据根**（HELMOPC_WEBUI_HOME /
HELMOPC_BACKUP_ROOT / HELMOPC_HOME 均指向临时目录）的 `serve` 子进程，零 token
（fake 引擎）：

  建会话 A + 产物 + 跑一轮 → POST /api/admin/system/backup → 轮询 rc、清单「完整」、
  备份件含 workspace 产物 → POST …/backup/verify → 轮询 → 备份后新建会话 B →
  UI 系统 tab（点 tab 进入：admin.system hash 直达 LB-008 未修）列出该备份 →
  停服务 → CLI `backup restore`：缺 manifest 的半成品 rc=1 且不动数据根、真备份 rc=0 →
  重启服务 → A 的消息/产物同备份前快照、B 消失（DB 回滚 + workspace --delete）→
  UI 会话页消息/产物上屏。

链路一次跑完落进模块级夹具 `chain`，四个用例分别断言各段——其中两段曾因 LB-025
（备份模块主 DB 路径写死 var/loadn.db；v0.9.2 起库文件名已是 helmopc.db，主 DB 静默
不进备份 → verify「缺主 DB」、restore 不回滚 DB）以 xfail(strict=True) 钉住。
v0.9.11 合入夜间批的 LB-025 修复后逐段摘标：restore 段直接翻绿；备份段修好后又暴露
第二层——全新数据根没有 config.yaml / vault.enc，verify 把「备份时就不存在」的关键
文件当「缺」报（备份本身完整却永远红）→ run 把缺失清单记进 manifest.absent_files、
verify 据此放行（test_backup.py 两条对赌），本文件两段钉均已摘。

UI 断言在 chromium 不可用时降级为等价的 API 断言（打印 UI_DOWNGRADED 行）。
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from .test_integration_flows_2 import (
    _chromium_ready,
    _detail,
    _open_session_page,
    _shot,
    _wait_turn_terminal,
)

pytestmark = [pytest.mark.coverage("e2e.ui")]

PREFIX = "sub-integration-"
REPO = Path(__file__).resolve().parent.parent.parent
ADMIN = {"username": "admin", "password": "admin-pass-123"}


# ---------------------------------------------------------------- 子进程服务
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _spawn(port: int, env: dict, log: Path) -> subprocess.Popen:
    with log.open("ab") as fh:
        return subprocess.Popen(
            [sys.executable, "-m", "helmopc_webui", "serve",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(REPO), env=env, stdout=fh, stderr=subprocess.STDOUT)


def _stop(proc: subprocess.Popen) -> tuple[float, bool]:
    """SIGTERM → 等优雅退出；返回 (耗时, 是否超时被 kill)。

    慢 runner 上优雅停机可能超过 20s（CI 2026-12-26 v0.9.27 首切偶红定因需要这组数）；
    被 kill 的进程不会 checkpoint WAL，下一步 CLI restore 的「WAL 非空」门会拒——
    所以耐心放到 60s，且把结果记进链路供断言文案带出。"""
    t0 = time.monotonic()
    killed = False
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            killed = True
            proc.kill()
            proc.wait(timeout=10)
    return round(time.monotonic() - t0, 2), killed


def _tail(log: Path, n: int = 1500) -> str:
    try:
        return log.read_text(errors="replace")[-n:]
    except OSError:
        return ""


async def _wait_up(url: str, proc, log: Path, timeout_s: float = 60) -> None:
    t0 = time.monotonic()
    async with httpx.AsyncClient(base_url=url, timeout=3) as c:
        while time.monotonic() - t0 < timeout_s:
            if proc.poll() is not None:
                raise RuntimeError(f"serve 子进程退出 rc={proc.returncode}\n{_tail(log)}")
            try:
                if (await c.get("/api/health")).status_code in (200, 401):
                    return
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.3)
    raise TimeoutError(f"serve {url} {timeout_s}s 未就绪\n{_tail(log)}")


async def _login(url: str, home: Path) -> httpx.AsyncClient:
    """登录态 + W0 双头（管理面写）；独立数据根首启无账号 → setup。"""
    tok = (home / "var" / "server_token").read_text().strip()
    c = httpx.AsyncClient(base_url=url, timeout=30,
                          headers={"X-Workdaddy-Token": tok,
                                   "X-Workdaddy-Admin": tok})
    r = await c.post("/api/auth/login", json=ADMIN)
    if r.status_code == 401:
        r = await c.post("/api/auth/setup", json=ADMIN)
        assert r.status_code == 200, r.text
        r = await c.post("/api/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    return c


async def _wait_backup_job(c, kind: str, timeout_s: float = 90) -> dict:
    """轮询 GET /api/admin/system 的 backup 状态到指定类型后台任务结束。"""
    t0 = time.monotonic()
    b: dict = {}
    while time.monotonic() - t0 < timeout_s:
        b = (await c.get("/api/admin/system")).json()["backup"]
        if not b["running"] and b["kind"] == kind and b["rc"] is not None:
            return b
        await asyncio.sleep(0.3)
    raise TimeoutError(f"后台任务 {kind} 未在 {timeout_s}s 内结束：{b}")


def _ctx_factory(url: str):
    """同 conftest.logged_context，但对着独立数据根的服务登录。"""
    async def _make(browser):
        async with httpx.AsyncClient(base_url=url, timeout=10) as c:
            r = await c.post("/api/auth/login", json=ADMIN)
        assert r.status_code == 200, r.text
        name, _, val = r.headers["set-cookie"].split(";")[0].partition("=")
        ctx = await browser.new_context()
        await ctx.add_cookies([{"name": name, "value": val, "url": url}])
        return ctx

    return _make


def _restore_cli(env: dict, date: str) -> subprocess.CompletedProcess:
    """CLI 恢复入口（stdin 喂 yes 过交互确认）。"""
    return subprocess.run(
        [sys.executable, "-m", "helmopc_webui", "backup", "restore", date],
        cwd=str(REPO), env=env, input="yes\n", capture_output=True,
        text=True, timeout=300)


# ---------------------------------------------------------------- 链路一次跑完
async def _run_chain(tmp: Path) -> dict:
    home, eng, bk = tmp / "home", tmp / "engine-home", tmp / "backups"
    for d in (home, eng, bk):
        d.mkdir()
    for name in ("profiles", "prompts"):
        if (REPO / name).exists():
            (home / name).symlink_to(REPO / name, target_is_directory=True)
    env = dict(os.environ)
    env.update({"HELMOPC_WEBUI_HOME": str(home), "HELMOPC_BACKUP_ROOT": str(bk),
                "HELMOPC_HOME": str(eng), "HELMOPC_PROVIDER": "fake",
                "HELMOPC_FAKE_LOG": str(home / "fake_argv.jsonl"),
                "HELMOPC_CLAUDE_BIN": os.environ.get(
                    "HELMOPC_CLAUDE_BIN", str(REPO / "tests" / "fake_claude.py"))})
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    log = tmp / "serve.log"
    out: dict = {"home": home, "url": url}
    proc = _spawn(port, env, log)
    c = None
    pw = browser = None
    ui = _chromium_ready()
    out["ui"] = ui
    try:
        await _wait_up(url, proc, log)
        c = await _login(url, home)
        out["db_name"] = next(p.name for p in (home / "var").glob("*.db")
                              if p.name != "audit.db")

        # ① 备份前：会话 A + 产物 + 一轮（fake 回显）→ 消息/产物快照
        title_a, user_a = PREFIX + "备份前会话", PREFIX + "备份前消息"
        echo_a = PREFIX + "回显：备份前已产出报告"
        r = await c.post("/api/sessions", json={"title": title_a})
        assert r.status_code == 200, r.text
        sid_a = r.json()["session"]["id"]
        ws = home / "workspace"
        assert (ws / sid_a).is_dir(), "会话工作区须在数据根 workspace/ 下"
        (ws / sid_a / ".fake").mkdir(exist_ok=True)
        (ws / sid_a / ".fake" / "reply").write_text(echo_a, encoding="utf-8")
        (ws / sid_a / "artifacts").mkdir(exist_ok=True)
        (ws / sid_a / "artifacts" / "report.md").write_text(
            f"# 备份报告\n\n{PREFIX}正文\n", encoding="utf-8")
        r = await c.post(f"/api/sessions/{sid_a}/messages",
                         json={"text": user_a, "mode": "background"})
        assert r.status_code == 200, r.text
        assert (await _wait_turn_terminal(c, sid_a, None))["status"] == "done"
        before = await _detail(c, sid_a)
        out.update(sid_a=sid_a, title_a=title_a, user_a=user_a, echo_a=echo_a,
                   msgs_before=[json.dumps(m, ensure_ascii=False)
                                for m in before["messages"]],
                   arts_before=sorted(a["path"] for a in before["artifacts"]))
        assert "artifacts/report.md" in out["arts_before"], out["arts_before"]

        # ② 立即备份（后台线程）→ 轮询到终态；清单取自 GET /api/admin/system
        r = await c.post("/api/admin/system/backup", json={})
        assert r.status_code == 200 and r.json()["started"], r.text
        out["backup"] = await _wait_backup_job(c, "backup")
        name = out["backup"]["recent"][0]["name"]
        out["bdir"] = Path(out["backup"]["root"]) / name

        # ③ 验证最近备份（后台线程）
        r = await c.post("/api/admin/system/backup/verify")
        assert r.status_code == 200, r.text
        out["verify"] = await _wait_backup_job(c, "verify")

        # ④ 备份后新增会话 B——恢复后应随 DB 回滚消失
        r = await c.post("/api/sessions", json={"title": PREFIX + "备份后新增"})
        assert r.status_code == 200, r.text
        out["sid_b"] = r.json()["session"]["id"]
        lst = (await c.get("/api/sessions")).json()["sessions"]
        assert out["sid_b"] in [s["id"] for s in lst], lst

        # ⑤ UI：系统 tab（点 tab 进入——admin.system hash 直达 LB-008 未修）
        if ui:
            from playwright.async_api import async_playwright
            pw = await async_playwright().start()
            browser = await pw.chromium.launch()
            factory = _ctx_factory(url)
            ctx = await factory(browser)
            page = await ctx.new_page()
            page.set_default_timeout(20000)
            await page.goto(f"{url}/#/admin/webhooks")
            await page.locator(".admin-tabs button", has_text="系统").click()
            await page.get_by_text("立即备份").wait_for()
            row = page.locator("tr", has_text=name)
            await row.first.wait_for()
            out["ui_backup_row"] = await row.first.inner_text()
            out["ui_backup_chip"] = await page.locator(
                ".chip", has_text="成功").all_inner_texts()
            await row.first.scroll_into_view_if_needed()
            await _shot(page, "flow3-backup-system-tab")
            await ctx.close()

        # ⑥ 停服务 → CLI 恢复：缺 manifest 的半成品 rc=1 不动数据根；真备份 rc=0
        await c.aclose()
        c = None
        out["stop_s"], out["stop_killed"] = _stop(proc)
        proc = None
        wal = Path(str(home / "var" / out["db_name"]) + "-wal")
        out["wal_after_stop"] = wal.stat().st_size if wal.exists() else 0
        half = bk / "20990101-000000"
        (half / "var").mkdir(parents=True)
        out["restore_half"] = _restore_cli(env, half.name)
        out["restore"] = _restore_cli(env, name)

        # ⑦ 重启服务（账号随数据根恢复）→ 真态
        proc = _spawn(port, env, log)
        await _wait_up(url, proc, log)
        c = await _login(url, home)
        ids = [s["id"] for s in (await c.get("/api/sessions")).json()["sessions"]]
        out["ids_after"] = ids
        out["sid_b_status"] = (await c.get(
            f"/api/sessions/{out['sid_b']}")).status_code
        after = await _detail(c, sid_a)
        out["msgs_after"] = [json.dumps(m, ensure_ascii=False)
                             for m in after["messages"]]
        out["arts_after"] = sorted(a["path"] for a in after["artifacts"])
        out["ws_after"] = {
            "report": (ws / sid_a / "artifacts" / "report.md").read_text(
                encoding="utf-8").strip(),
            "reply": (ws / sid_a / ".fake" / "reply").read_text(encoding="utf-8"),
            "b_dir_exists": (ws / out["sid_b"]).exists(),
        }

        # ⑧ UI：恢复后的会话页——消息与产物上屏、侧栏无「备份后新增」
        if ui:
            page = await _open_session_page(url, factory, browser, sid_a)
            await page.wait_for_selector(f"text={echo_a}")
            await page.wait_for_selector(f"text={user_a}")
            out["ui_files"] = await page.evaluate(
                "() => [...document.querySelectorAll('.art-file')]"
                ".map(e => e.textContent)")
            out["ui_titles"] = await page.locator(".row-title").all_inner_texts()
            await _shot(page, "flow3-restored-session")
    finally:
        if c is not None:
            await c.aclose()
        if proc is not None:
            _stop(proc)
        if browser is not None and browser.is_connected():
            await browser.close()
        if pw is not None:
            await pw.stop()
    return out


@pytest.fixture(scope="module")
def chain(tmp_path_factory) -> dict:
    tmp = tmp_path_factory.mktemp("sub-integration-backup-restore")
    return asyncio.run(_run_chain(tmp))


# ---------------------------------------------------------------- 断言各段
def test_backup_run_copies_workspace_and_lists_complete(chain):
    b = chain["backup"]
    assert b["rc"] == 0, b
    top = b["recent"][0]
    assert top["name"] == chain["bdir"].name and top["complete"], top
    assert top["errors"] == [] and not top["full_workspace"], top
    manifest = json.loads((chain["bdir"] / "manifest.json").read_text())
    assert manifest["errors"] == [] and not manifest["full_workspace"], manifest
    rel = Path("workspace") / chain["sid_a"]
    assert (chain["bdir"] / rel / "artifacts" / "report.md").is_file()
    assert (chain["bdir"] / rel / ".fake" / "reply").read_text(
        encoding="utf-8") == chain["echo_a"]
    if not chain["ui"]:
        print("UI_DOWNGRADED flow3-backup-tab: chromium 不可用，UI 断言已降级为 API 断言")
        return
    assert "完整" in chain["ui_backup_row"] and "选择性" in chain["ui_backup_row"], \
        chain["ui_backup_row"]


def test_backup_contains_main_db_and_verify_passes(chain):
    assert (chain["bdir"] / "var" / chain["db_name"]).is_file(), \
        f"备份件缺主 DB var/{chain['db_name']}"
    assert chain["verify"]["rc"] == 0, chain["verify"].get("detail") or chain["verify"]
    if chain["ui"]:
        assert any("verify 成功" in x for x in chain["ui_backup_chip"]), \
            chain["ui_backup_chip"]


def test_restore_rejects_incomplete_backup(chain):
    """半成品（备份中断、缺 manifest）不可恢复——不得覆盖数据根。"""
    r = chain["restore_half"]
    assert r.returncode == 1, r.stdout + r.stderr
    assert "不是完成品" in r.stdout + r.stderr


def test_restore_rolls_back_db_and_keeps_workspace_intact(chain):
    r = chain["restore"]
    # 失败文案首段必须是分支判据（CI annotation 只留前 240 字符）：rc / 是否被 kill /
    # 停服耗时 / 停后 WAL 大小 + CLI 输出末行——一次红就能定因，不用再猜
    lines = [x for x in (r.stderr + r.stdout).splitlines() if x.strip()]
    assert r.returncode == 0 and "恢复完成" in r.stdout, (
        f"rc={r.returncode} killed={int(chain['stop_killed'])} "
        f"stop={chain['stop_s']}s wal={chain['wal_after_stop']} | "
        + (lines[-1][-90:] if lines else ""))
    assert chain["sid_a"] in chain["ids_after"], chain["ids_after"]
    assert chain["sid_b"] not in chain["ids_after"], \
        "恢复到备份时点：备份后新建的会话须随 DB 回滚消失"
    assert chain["sid_b_status"] == 404, chain["sid_b_status"]
    assert chain["msgs_after"] == chain["msgs_before"]
    assert chain["arts_after"] == chain["arts_before"]
    assert chain["ws_after"]["report"] == f"# 备份报告\n\n{PREFIX}正文"
    assert chain["ws_after"]["reply"] == chain["echo_a"]
    assert not chain["ws_after"]["b_dir_exists"], \
        "workspace rsync --delete 须清掉备份后新增的会话目录"
    if not chain["ui"]:
        print("UI_DOWNGRADED flow3-restored: chromium 不可用，UI 断言已降级为 API 断言")
        return
    assert any("report.md" in f for f in chain["ui_files"]), chain["ui_files"]
    assert any(chain["title_a"] in t for t in chain["ui_titles"]), chain["ui_titles"]
    assert not any("备份后新增" in t for t in chain["ui_titles"]), chain["ui_titles"]
