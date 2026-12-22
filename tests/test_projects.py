"""项目 → 子任务（v0.6 独立任务目录语义）。

核心断言：① 子任务 workspace=<项目根>/tasks/<NN>-<slug>/ 私有目录
（PROGRESS/state/notes/artifacts/settings 全任务级；项目共享文件不被触碰，
任务目录不落宪法——祖先链到项目根读）；② 对话历史/turn 按 sid 隔离；
③ steer 文件带 sid 段不串台；④ purge 任务目录私有可独删、项目根引用计数；
⑤ 归档连坐与恢复；⑥ API 守卫（PATCH 禁移动指路 / 宪法不变）；⑦ v0.9.22 移动到项目：搬目录 / 守卫 / 档案跟迁。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from helmopc_webui import db as db_mod
from helmopc_webui.workspace import ws_of


def _digest(p):
    """存在则 sha256，不存在记 None（如无 MCP 配置时不落 .mcp.json）。"""
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


async def _mk_project(client, title="打比赛") -> tuple[str, str]:
    r = await client.post("/api/projects", json={"title": title})
    assert r.status_code == 200
    pid = r.json()["project"]["id"]
    return pid, str(ws_of(pid))


async def _mk_subtask(client, pid: str, title: str, first: str | None = None) -> str:
    body: dict = {"project_id": pid, "title": title}
    if first is not None:
        body["first_message"] = first
    r = await client.post("/api/sessions", json=body)
    assert r.status_code == 200
    return r.json()["session"]["id"]


async def test_subtask_private_task_dir(client, ws_root):
    """子任务建在 <项目根>/tasks/<NN>-<slug>/：私有台账/settings 齐备、
    不落宪法（祖先链读项目根）、无 inputs 目录（共享在项目根）、
    项目共享文件逐字节不变。"""
    pid, pws = await _mk_project(client)
    before = {name: _digest(ws_root / pid / name) for name in
              ("CLAUDE.md", "AGENTS.md", "state.json", "PROGRESS.md",
               ".mcp.json", ".claude/settings.json", ".agent/settings.json")}
    sid = await _mk_subtask(client, pid, "子任务A")
    with db_mod.conn() as c:
        row = db_mod.get_session(c, sid)
        assert row["project_id"] == pid
        assert row["workspace"].startswith(pws + "/tasks/"), row["workspace"]
    tws = ws_of(sid)
    assert tws.parent == ws_root / pid / "tasks"
    # 任务级私有物
    assert (tws / "state.json").exists() and (tws / "PROGRESS.md").exists()
    assert (tws / ".claude/settings.json").exists()
    for d in ("artifacts", "work", "notes", "logs"):
        assert (tws / d).is_dir()
    # 宪法不落任务目录（祖先链到项目根读）；inputs 共享在项目根
    assert not (tws / "CLAUDE.md").exists() and not (tws / "inputs").exists()
    assert (ws_root / pid / "inputs").is_dir()
    # 项目共享文件零触碰
    after = {name: _digest(ws_root / pid / name) for name in before}
    assert after == before, "子任务创建覆盖了项目共享文件！"
    # 第二个子任务：不同目录（序号递增）
    sid2 = await _mk_subtask(client, pid, "子任务B")
    assert ws_of(sid2) != tws and ws_of(sid2).parent == tws.parent


async def test_subtasks_isolated_history(client):
    """两子任务各自 turn/消息按 sid 隔离（fake claude 秒回）。"""
    pid, _ = await _mk_project(client)
    sids = [await _mk_subtask(client, pid, f"子{i}", first=f"任务{i}")
            for i in range(2)]
    for i, sid in enumerate(sids):
        t0 = asyncio.get_running_loop().time()
        while asyncio.get_running_loop().time() - t0 < 15:
            d = (await client.get(f"/api/sessions/{sid}")).json()
            if d["turns"] and d["turns"][-1]["status"] in ("done", "error"):
                break
            await asyncio.sleep(0.2)
        msgs = [m["content"] for m in d["messages"] if m["role"] == "user"]
        assert msgs == [f"任务{i}"], (sid, msgs)   # 各自只看到自己的消息


async def test_subtask_engine_env_and_steer_no_crosstalk(
        client, ws_root, tmp_path, monkeypatch):
    """并发 loadn 子任务插话各归各（.steer.<sid>.jsonl 落各自任务目录）。"""
    from helmopc_webui.config import CONFIG
    from helmopc_webui.engine import ENGINE
    monkeypatch.setattr(CONFIG.engines, "default", "helmopc")
    monkeypatch.setenv("HELMOPC_HOME", str(tmp_path / "hh"))
    monkeypatch.setenv("HELMOPC_PROVIDER", "fake")
    pid, pws = await _mk_project(client)
    sids = [await _mk_subtask(client, pid, f"并发{i}") for i in range(2)]
    # fake 控制文件落各自任务目录（cwd=任务目录，.fake 就近读取）
    for sid in sids:
        fake = ws_of(sid) / ".fake"
        fake.mkdir(parents=True, exist_ok=True)
        (fake / "tools").write_text(json.dumps(
            {"name": "Bash", "input": {"command": "sleep 4"}}))
        await client.post(f"/api/sessions/{sid}/messages",
                          json={"text": f"跑{sids.index(sid)}"})
    # 等 turn 都 running 且过了首轮
    for sid in sids:
        t0 = asyncio.get_running_loop().time()
        while asyncio.get_running_loop().time() - t0 < 15:
            if any(t.session_id == sid for t in ENGINE.active.values()):
                break
            await asyncio.sleep(0.05)
    # 各自插话
    for i, sid in enumerate(sids):
        r = await client.post(f"/api/sessions/{sid}/steer",
                              json={"text": f"给{i}的专属指令"})
        assert r.json()["steered"] is True
    for i, sid in enumerate(sids):
        f = ws_of(sid) / f".steer.{sid}.jsonl"
        content = f.read_text()
        assert f"给{i}的专属指令" in content
        assert f"给{1 - i}的专属指令" not in content   # 不串台
    # 收尾：停掉两 turn 防测试残留
    for sid in sids:
        for t in list(ENGINE.active.values()):
            if t.session_id == sid:
                await ENGINE.stop_turn(t.turn_id)


async def test_purge_refcount(client, ws_root):
    """purge：子任务目录私有可独删（项目根保留）；项目 purge 连坐删根。"""
    pid, pws = await _mk_project(client)
    r1 = await _mk_subtask(client, pid, "A")
    r2 = await _mk_subtask(client, pid, "B")
    # 删 A：其任务目录独属 → 直接删；项目根与 B 不受影响
    await client.delete(f"/api/sessions/{r1}?purge=true")
    assert not ws_of(r1).exists()
    assert (ws_root / pid).exists() and ws_of(r2).exists()
    with db_mod.conn() as c:
        assert db_mod.get_session(c, r1) is None
        assert db_mod.get_session(c, r2) is not None
    # 删项目（连坐 B）→ 项目根整树删除
    r = await client.delete(f"/api/projects/{pid}?purge=true")
    assert r.status_code == 200
    assert not ws_root.joinpath(pid).exists()
    with db_mod.conn() as c:
        assert db_mod.get_session(c, r2) is None
        assert db_mod.get_project(c, pid) is None


async def test_archive_cascade(client):
    """项目归档连坐子任务；恢复反向连坐。"""
    pid, _ = await _mk_project(client)
    sid = await _mk_subtask(client, pid, "S")
    await client.delete(f"/api/projects/{pid}")
    with db_mod.conn() as c:
        assert db_mod.get_project(c, pid)["status"] == "archived"
        assert db_mod.get_session(c, sid)["status"] == "archived"
    await client.patch(f"/api/projects/{pid}/restore")
    with db_mod.conn() as c:
        assert db_mod.get_project(c, pid)["status"] == "active"
        assert db_mod.get_session(c, sid)["status"] == "active"


async def test_api_guards(client, ws_root):
    """API 守卫：project_id 404 / 禁移动 / 子任务改 profile 不动宪法
    （但任务级 settings 随 profile 刷新）。"""
    pid, _ = await _mk_project(client)
    r = await client.post("/api/sessions",
                          json={"project_id": "no-such", "title": "x"})
    assert r.status_code == 404
    sid = await _mk_subtask(client, pid, "S")
    r = await client.patch(f"/api/sessions/{sid}", json={"project_id": pid})
    assert r.status_code == 400
    # 子任务改 profile：DB 更新但项目宪法不变
    before = _digest(ws_root / pid / "CLAUDE.md")
    r = await client.patch(f"/api/sessions/{sid}", json={"profile": "coder"})
    assert r.status_code == 200
    assert _digest(ws_root / pid / "CLAUDE.md") == before
    assert not (ws_of(sid) / "CLAUDE.md").exists()   # 任务目录仍无宪法
    # GET /api/sessions 带 project 字段
    rows = (await client.get("/api/sessions")).json()["sessions"]
    me = next(x for x in rows if x["id"] == sid)
    assert me["project_id"] == pid and me["project_title"] == "打比赛"
    projs = (await client.get("/api/projects")).json()["projects"]
    assert any(p["id"] == pid and p["n_sessions"] == 1 for p in projs)
    # 项目改名 → 宪法重渲染（项目自己有权）
    await client.patch(f"/api/projects/{pid}", json={"title": "打比赛v2"})
    assert _digest(ws_root / pid / "CLAUDE.md") != before


async def test_promote_session_to_project(client, ws_root):
    """现有任务一键升级为项目：workspace 零迁移、原任务成首个子任务、
    settings env 翻 PROJECT_ID；之后新建子任务落 tasks/ 子目录。"""
    import json as j
    r = await client.post("/api/sessions", json={"title": "旧任务"})
    sid = r.json()["session"]["id"]
    old_ws = str(ws_root / sid)
    # 带分类/置顶标记的任务升级（实测坑：标记位不清→侧栏分桶把首任务
    # 抽出分类空间，项目组显示 0 子任务+空态，像坏了）
    with db_mod.conn() as c:
        cat_id = db_mod.create_category(c, "标记分类")
        db_mod.update_session(c, sid, touch=False,
                              category_id=cat_id, pinned=1, starred=1)
    r = await client.post(f"/api/sessions/{sid}/promote")
    assert r.status_code == 200 and r.json()["project_id"] == sid
    with db_mod.conn() as c:
        sess = db_mod.get_session(c, sid)
        proj = db_mod.get_project(c, sid)
    assert sess["project_id"] == sid and proj["workspace"] == old_ws   # 目录没搬
    assert sess["category_id"] is None and not sess["pinned"] and not sess["starred"], \
        "升级即归组：三标记必须清零（否则首任务被侧栏抽出，项目组显示空）"
    env = j.load(open(ws_root / sid / ".claude/settings.json"))["env"]
    assert "HELMOPC_SESSION_ID" not in env and env["HELMOPC_PROJECT_ID"] == sid
    # 升级后 + 子任务：落项目根 tasks/ 下（v0.6 独立任务目录）
    kid = await _mk_subtask(client, sid, "新子任务")
    with db_mod.conn() as c:
        kid_ws = db_mod.get_session(c, kid)["workspace"]
    assert kid_ws.startswith(old_ws + "/tasks/") and kid_ws != old_ws
    # 重复升级 → 400
    assert (await client.post(f"/api/sessions/{sid}/promote")).status_code == 400


# ---------------------------------------------------------------- rev11 代码仓绑定
async def test_project_repo_binding(client, ws_root, tmp_path):
    """rev11 项目规则遵循端到端：绑定仓→任务目录落 <repo>/tasks/、仓内
    CLAUDE.md 经宪法祖先链真进任务上下文、绑定=admit（gate 放行）、
    .gitignore 缺 tasks/ 给提示；解绑回落项目工作区；非法路径 400。"""
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "CLAUDE.md").write_text("# 仓规则：commit 用 feat/fix(模块) 前缀")
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").write_text("{}")   # 资源标记→admit 才放行

    pid, pws = await _mk_project(client)
    r = await client.patch(f"/api/projects/{pid}", json={"repo": str(repo)})
    assert r.status_code == 200, r.text
    assert r.json()["project"]["repo"] == str(repo.resolve())
    assert "tasks/" in (r.json().get("repo_hint") or "")   # gitignore 建议

    from helmopc.truststore import gate
    ok, _why = gate(repo)
    assert ok, _why                                           # 绑定即 admit

    sid = await _mk_subtask(client, pid, "改登录")
    assert ws_of(sid).parent == repo / "tasks"                # 任务目录在仓内
    assert (ws_root / pid / "CLAUDE.md").exists()             # 项目宪法仍住自建区
    assert not (repo / "PROGRESS.md").exists()                # scaffold 不污染仓根
    # 宪法祖先链端到端：仓规则真进任务上下文（引擎同一装配器）
    from helmopc.core.context import ContextAssembler
    assert "feat/fix(模块)" in ContextAssembler(ws_of(sid)).build()

    # 解绑：新任务回落项目工作区；守卫：非法路径 400
    r2 = await client.patch(f"/api/projects/{pid}", json={"repo": ""})
    assert r2.status_code == 200 and r2.json()["project"]["repo"] is None
    sid2 = await _mk_subtask(client, pid, "解绑后任务")
    assert ws_of(sid2).parent == ws_root / pid / "tasks"
    assert (await client.patch(
        f"/api/projects/{pid}", json={"repo": "relative/x"})).status_code == 400
    assert (await client.patch(
        f"/api/projects/{pid}",
        json={"repo": str(tmp_path / "nope")})).status_code == 400


async def test_project_create_with_repo(client, ws_root, tmp_path):
    """POST 建项目直带仓：repo 落列、提示回传、admit 生效。"""
    repo = tmp_path / "repo2"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / ".gitignore").write_text("tasks/\n")              # 已配置→无提示
    r = await client.post("/api/projects",
                          json={"title": "带仓项目", "repo": str(repo)})
    assert r.status_code == 200, r.text
    proj = r.json()["project"]
    assert proj["repo"] == str(repo.resolve())
    assert not r.json().get("repo_hint")
    from helmopc.truststore import gate
    assert gate(repo)[0]


# --------------------------------------------- 任务列表批：项目组活动序
async def test_project_touch_on_subtask_queue_and_finish(client, ws_root):
    """对赌：子任务排队与完成都 bump 父项目 updated_at（左侧项目组按
    最近活动序——此前子任务从不碰它，执行中靠前端置顶、完成后回落
    创建序=「回到原位」bug）；纯标记（starred）不扰动。"""
    import time as _t

    r = await client.post("/api/sessions", json={"title": "项目排序"})
    pid = r.json()["session"]["id"]
    await client.post(f"/api/sessions/{pid}/promote")
    kid = await _mk_subtask(client, pid, "排序子任务")

    with db_mod.conn() as c:
        # 基线拨回过去：iso() 秒粒度下「完成后同秒 bump」会让 t1>t0 误判
        # 为未 bump（时序 flaky）——远过去基线使任何真 bump 必然可见
        c.execute("UPDATE projects SET updated_at='2000-01-01T00:00:00+00:00'"
                  " WHERE id=?", (pid,))
        t0 = db_mod.get_project(c, pid)["updated_at"]
    assert (await client.patch(f"/api/projects/{pid}",
                               json={"starred": 1})).status_code == 200
    with db_mod.conn() as c:
        assert db_mod.get_project(c, pid)["updated_at"] == t0, \
            "纯标记位（starred）不得扰动项目活动序"

    # 排队联动：发消息（fake 引擎立即拾取）→ updated_at 前移
    r = await client.post(f"/api/sessions/{kid}/messages", json={"text": "跑一步"})
    assert r.status_code == 200
    tid = r.json()["turn"]["id"]
    from tests.conftest import wait_turn
    await wait_turn(client, kid, tid, timeout_s=30)
    with db_mod.conn() as c:
        t1 = db_mod.get_project(c, pid)["updated_at"]
    assert t1 > t0, "子任务排队/完成必须顶起父项目（活动序修复失效）"

    # 完成联动（第二轮 turn 收尾再 bump）：同秒粒度下用 sleep 保序
    _t.sleep(1.1)
    r = await client.post(f"/api/sessions/{kid}/messages", json={"text": "再跑一步"})
    tid2 = r.json()["turn"]["id"]
    await wait_turn(client, kid, tid2, timeout_s=30)
    with db_mod.conn() as c:
        t2 = db_mod.get_project(c, pid)["updated_at"]
    assert t2 > t1, "子任务完成必须再次 bump（最近完成的组排最上）"


async def test_project_not_touched_on_no_bump_wake_turn(client, ws_root):
    """对赌（2026-12-22）：定时唤醒轮（文本前缀【定时唤醒 + 会话 no_bump_wake=1）
    不顶起父项目——与会话同受 no_bump 门控。此前排队/收尾两处无条件触碰
    projects.updated_at：会话不置顶、项目却被顶起，刷新页面后项目组跳到最上，
    违背「定时任务不置顶」（v0.9.15 用户 12-21）。同会话的用户手动消息照常顶起。"""
    pid, _ = await _mk_project(client, "不置顶项目")
    kid = await _mk_subtask(client, pid, "唤醒子任务")
    r = await client.patch(f"/api/sessions/{kid}", json={"no_bump_wake": 1})
    assert r.status_code == 200, r.text
    with db_mod.conn() as c:
        c.execute("UPDATE projects SET updated_at='2000-01-01T00:00:00+00:00'"
                  " WHERE id=?", (pid,))
        t0 = db_mod.get_project(c, pid)["updated_at"]
        s0 = db_mod.get_session(c, kid)["updated_at"]
    from tests.conftest import wait_turn

    r = await client.post(f"/api/sessions/{kid}/messages",
                          json={"text": "【定时唤醒 #1】巡检一轮"})
    assert r.status_code == 200, r.text
    await wait_turn(client, kid, r.json()["turn"]["id"], timeout_s=30)
    with db_mod.conn() as c:
        s1 = db_mod.get_session(c, kid)["updated_at"]
        t1 = db_mod.get_project(c, pid)["updated_at"]
    assert s1 == s0, "前提失效：no_bump_wake 会话的唤醒轮不该触碰会话（门没生效）"
    assert t1 == t0, "定时唤醒轮不得顶起父项目（与 no_bump_wake 会话语义同尺）"

    # 用户手动消息（非唤醒前缀）照常顶起：会话与父项目都被触碰（秒粒度下保序）
    await asyncio.sleep(1.1)
    r = await client.post(f"/api/sessions/{kid}/messages", json={"text": "手动再跑一步"})
    assert r.status_code == 200, r.text
    await wait_turn(client, kid, r.json()["turn"]["id"], timeout_s=30)
    with db_mod.conn() as c:
        assert db_mod.get_session(c, kid)["updated_at"] > s1
        assert db_mod.get_project(c, pid)["updated_at"] > t1, "手动消息必须顶起父项目"


# ------------------------------------------- v0.9.22 移动到项目：任务换容器
async def _move(client, sid, pid=None):
    body = {"project_id": pid} if pid else {}
    return await client.post(f"/api/sessions/{sid}/move", json=body)


async def test_move_standalone_into_project(client, ws_root):
    """独立任务移入已有项目：目录整体迁到 <项目根>/tasks/<NN>-<slug>/、自带
    inputs 并进项目根（同名按 -N 改名、子目录不并）、任务级 settings 指向项目
    inputs/项目根、自带宪法保留；项目共享文件零触碰；列表带 project_title。"""
    import json as j
    pid, pws = await _mk_project(client)
    before = _digest(ws_root / pid / "CLAUDE.md")
    r = await client.post("/api/sessions", json={"title": "搬家的任务"})
    sid = r.json()["session"]["id"]
    src = ws_of(sid)
    (src / "notes" / "n.md").write_text("笔记跟任务走")
    (src / "inputs" / "a.txt").write_text("mine")
    (src / "inputs" / "sub").mkdir()
    (src / "inputs" / "sub" / "keep.txt").write_text("dir-stays")
    (ws_root / pid / "inputs" / "a.txt").write_text("project's")   # 同名冲突
    assert (src / "CLAUDE.md").exists()                            # 独立任务自带宪法

    r = await _move(client, sid, pid)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["project_id"] == pid and d["inputs_merged"] == 1
    dest = Path(d["workspace"])
    with db_mod.conn() as c:
        row = db_mod.get_session(c, sid)
    assert row["project_id"] == pid and row["workspace"] == str(dest)
    assert dest.parent == ws_root / pid / "tasks" and not src.exists()
    assert (dest / "notes" / "n.md").read_text() == "笔记跟任务走"
    # inputs 并入项目根：同名改 a-1.txt；子目录留在任务目录（inputs/ 不摘）
    assert (ws_root / pid / "inputs" / "a.txt").read_text() == "project's"
    assert (ws_root / pid / "inputs" / "a-1.txt").read_text() == "mine"
    assert (dest / "inputs" / "sub" / "keep.txt").exists()
    for d_ in ("artifacts", "work", "notes", "logs"):
        assert (dest / d_).is_dir()
    # settings：INPUTS/PROJECT_ROOT 指项目根；任务级宪法保留；项目宪法零触碰
    env = j.load(open(dest / ".claude/settings.json"))["env"]
    assert env["HELMOPC_INPUTS"] == str(ws_root / pid / "inputs")
    assert env["HELMOPC_PROJECT_ROOT"] == pws
    assert env["HELMOPC_SESSION_ID"] == sid
    assert (dest / "CLAUDE.md").exists()
    assert _digest(ws_root / pid / "CLAUDE.md") == before
    rows = (await client.get("/api/sessions")).json()["sessions"]
    me = next(x for x in rows if x["id"] == sid)
    assert me["project_id"] == pid and me["project_title"] == "打比赛"
    # 项目组活动序：移入即顶起父项目
    with db_mod.conn() as c:
        assert db_mod.get_project(c, pid)["updated_at"] >= row["updated_at"]


async def test_move_between_projects_and_out(client, ws_root):
    """项目间迁移落目标 tasks/、旧项目 tasks/ 不再有该目录；移出为独立任务：
    目录回 workspace/<sid>/、补 inputs/、写任务级宪法、settings 不再指项目根。"""
    import json as j
    p1, _ = await _mk_project(client, "源项目")
    p2, pws2 = await _mk_project(client, "目标项目")
    sid = await _mk_subtask(client, p1, "游牧任务")
    old_dir = ws_of(sid)
    (old_dir / "work" / "w.txt").write_text("产出")
    (ws_root / p1 / "inputs" / "shared.txt").write_text("属源项目")

    r = await _move(client, sid, p2)
    assert r.status_code == 200, r.text
    d2 = Path(r.json()["workspace"])
    assert d2.parent == ws_root / p2 / "tasks" and not old_dir.exists()
    assert (d2 / "work" / "w.txt").read_text() == "产出"
    assert (ws_root / p1 / "inputs" / "shared.txt").read_text() == "属源项目"   # 不随迁
    env = j.load(open(d2 / ".claude/settings.json"))["env"]
    assert env["HELMOPC_PROJECT_ROOT"] == pws2
    assert not (d2 / "CLAUDE.md").exists()                  # 项目间：仍靠祖先链

    r = await _move(client, sid)                            # 移出为独立任务
    assert r.status_code == 200 and r.json()["project_id"] is None
    d3 = Path(r.json()["workspace"])
    assert d3 == ws_root / sid and not d2.exists()
    assert (d3 / "inputs").is_dir() and (d3 / "CLAUDE.md").exists()
    assert (d3 / "work" / "w.txt").read_text() == "产出"
    env = j.load(open(d3 / ".claude/settings.json"))["env"]
    assert "HELMOPC_PROJECT_ROOT" not in env and env["HELMOPC_INPUTS"] == str(d3 / "inputs")
    with db_mod.conn() as c:
        assert db_mod.get_session(c, sid)["project_id"] is None
    # 再移回源项目（独立→项目，目录名接续序号）
    r = await _move(client, sid, p1)
    assert r.status_code == 200 and Path(r.json()["workspace"]).parent == ws_root / p1 / "tasks"


async def test_move_guards(client, ws_root):
    """守卫：目标不存在/归档 404；已在目标 400；项目首任务（目录即项目根）移出
    400 且目录不动；活跃 turn 409 且目录不动；PATCH 带 project_id 仍 400 指路。"""
    p1, _ = await _mk_project(client)
    p2, _ = await _mk_project(client, "待归档")
    sid = await _mk_subtask(client, p1, "守卫任务")
    assert (await _move(client, sid, "no-such")).status_code == 404
    assert (await _move(client, sid, p1)).status_code == 400
    await client.delete(f"/api/projects/{p2}")              # 归档
    assert (await _move(client, sid, p2)).status_code == 404
    # 活跃 turn：DB 排队/运行行即拒（目录原地）
    with db_mod.conn() as c:
        tid = db_mod.create_turn(c, session_id=sid, status="running")
    r = await _move(client, sid, p2)
    assert r.status_code == 409, r.text
    assert ws_of(sid).parent == ws_root / p1 / "tasks"
    with db_mod.conn() as c:
        db_mod.update_turn(c, tid, status="done")
    # 首任务：目录即项目根 → 不能移出
    r = await client.post("/api/sessions", json={"title": "老任务"})
    owner = r.json()["session"]["id"]
    await client.post(f"/api/sessions/{owner}/promote")
    r = await _move(client, owner)
    assert r.status_code == 400 and "首任务" in r.text
    assert ws_of(owner) == ws_root / owner
    # PATCH 换容器仍拒，但指路新端点
    r = await client.patch(f"/api/sessions/{sid}", json={"project_id": p2})
    assert r.status_code == 400 and "/move" in r.text


async def test_move_engine_archives_follow(tmp_path):
    """引擎档案跟迁：claude 转录目录（~/.claude/projects/<cwd slug>/）与 loadn
    项目域记忆目录（memory/<域键>/）随 cwd 迁走；目标域已存在则不并（不覆盖）。"""
    import uuid as _u

    from helmopc import memorystore as _ms
    from helmopc_webui import workspace as _ws

    src = tmp_path / "ws" / "s-arc"
    for d in ("artifacts", "notes"):
        (src / d).mkdir(parents=True)
    cp, mr = tmp_path / "cp", tmp_path / "mem"
    old_slug, old_key = _ws.archive_keys(src)
    tid = str(_u.uuid4())
    (cp / old_slug).mkdir(parents=True)
    (cp / old_slug / f"{tid}.jsonl").write_text("{}")
    (mr / old_key).mkdir(parents=True)
    (mr / old_key / "MEMORY.md").write_text("# 旧域")
    # 目标（项目 tasks/ 槽位）尚不存在：键从最近存在的祖先探测
    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    (proj_dir / "CLAUDE.md").write_text("# p")
    new_slug = str((proj_dir / "tasks" / "01-x").resolve()).replace("/", "-")
    (cp / new_slug).mkdir(parents=True)                      # claude 目标已存在 → 不并
    (cp / new_slug / "other.jsonl").write_text("{}")

    dest = proj_dir / "tasks" / "01-x"
    moved = _ws._move_engine_archives((old_slug, old_key),
                                      _ws.archive_keys(dest) if dest.exists()
                                      else (new_slug, _ws.memory_domain_key(dest)),
                                      claude_projects=cp, memory_root=mr)
    assert moved == ["memory"]                                # claude 目标已存在不动
    assert (cp / old_slug / f"{tid}.jsonl").exists()         # 源转录原地保留
    assert (mr / old_key).exists() is False
    new_key = _ws.memory_domain_key(dest)
    assert (mr / new_key / "MEMORY.md").read_text() == "# 旧域"
    # 与引擎同口径：目录存在后 project_key 必须给出同一个键（否则跟迁等于搬丢）
    dest.mkdir(parents=True)
    assert _ms.project_key(dest) == new_key


# ------------------------------- v0.9.22 突变分诊补测：move_session / delete_session 行段「由活转杀」
# 突变窄集 reports/ci-mutation-move-0922.json 在这两段留下 15 个存活：状态码常量与
# ok/archived/deleted 布尔没被精确断言；ENGINE.active 第二道守卫 / 目录缺失 / 搬迁异常分支 /
# touch=False / purge 缺省 / 共享目录引用计数 / 分页 limit 下限 没有对赌。逐条补齐。
# 白名单（tests/TEST-PLAN.md §七）：L529 rmtree(ignore_errors=True→False) 实践等价（仅在 rmtree
# 出错时差异，无法稳定构造）；L540 上限 500→501 需 501 条消息才可区分，价值不抵成本。
async def test_move_residual_branches(client, ws_root, monkeypatch):
    """ENGINE.active 守卫 409（DB 无活跃行时）；任务目录缺失 400；relocate 抛 KeyError→404、
    OSError→503；异常路径源目录不动。"""
    import shutil
    from types import SimpleNamespace

    from helmopc_webui.api.routes import sessions as routes_sess
    from helmopc_webui.engine import ENGINE

    pid, _ = await _mk_project(client, "残余分支项目")
    sid = (await client.post("/api/sessions", json={"title": "残余分支任务"})).json()["session"]["id"]
    # 引擎活跃表有本会话、DB 无 running/queued 行 → 第二道守卫 409（目录原地）
    monkeypatch.setattr(ENGINE, "active", {999_999: SimpleNamespace(session_id=sid)})
    r = await _move(client, sid, pid)
    assert r.status_code == 409, r.text
    assert "运行" in r.text
    monkeypatch.undo()
    assert ws_of(sid) == ws_root / sid
    # 任务目录缺失 → 400
    shutil.rmtree(ws_of(sid))
    r = await _move(client, sid, pid)
    assert r.status_code == 400 and "目录不存在" in r.text
    # relocate_session_dir：KeyError → 404；OSError → 503
    sid2 = (await client.post("/api/sessions", json={"title": "搬迁异常任务"})).json()["session"]["id"]

    def _boom_key(*_a, **_k):
        raise KeyError("目标槽位不存在")

    def _boom_os(*_a, **_k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(routes_sess.ws_mod, "relocate_session_dir", _boom_key)
    r = await _move(client, sid2, pid)
    assert r.status_code == 404, r.text
    monkeypatch.setattr(routes_sess.ws_mod, "relocate_session_dir", _boom_os)
    r = await _move(client, sid2, pid)
    assert r.status_code == 503 and "目录迁移失败" in r.text
    assert ws_of(sid2).is_dir(), "搬迁异常路径不得动源目录"


async def test_move_response_shape_and_session_untouched(client, ws_root):
    """move 响应形状（ok / session / project_id / workspace / inputs_merged）；换容器不触碰
    会话自身 updated_at（touch=False：任务活动序不变，父项目另被顶起）。"""
    pid, _ = await _mk_project(client, "响应形状项目")
    sid = (await client.post("/api/sessions", json={"title": "响应形状任务"})).json()["session"]["id"]
    with db_mod.conn() as c:
        c.execute("UPDATE sessions SET updated_at='2000-01-01T00:00:00+00:00' WHERE id=?", (sid,))
    r = await _move(client, sid, pid)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True
    assert d["session"]["id"] == sid and d["project_id"] == pid
    assert d["workspace"] == str(ws_of(sid)) and Path(d["workspace"]).parent == ws_root / pid / "tasks"
    assert d["inputs_merged"] == 0
    with db_mod.conn() as c:
        assert db_mod.get_session(c, sid)["updated_at"] == "2000-01-01T00:00:00+00:00", \
            "移动不得触碰会话自身 updated_at（touch=False）"


async def test_delete_default_archive_purge_guard_and_shared_dir(client, ws_root, monkeypatch):
    """DELETE 缺省 purge=False → 归档（ok / archived、目录保留）；purge 遇引擎活跃表 → 409；
    共享目录（项目行仍指向该目录）只删 DB 行不 rmtree；purge 响应 ok / deleted。"""
    from types import SimpleNamespace

    from helmopc_webui.engine import ENGINE

    sid = (await client.post("/api/sessions", json={"title": "归档缺省任务"})).json()["session"]["id"]
    r = await client.delete(f"/api/sessions/{sid}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["archived"] == sid
    with db_mod.conn() as c:
        assert db_mod.get_session(c, sid)["status"] == "archived"
    assert ws_of(sid).is_dir(), "缺省 DELETE 是归档，目录必须保留"
    # purge 遇引擎活跃表有本会话（DB 无活跃行）→ 409
    monkeypatch.setattr(ENGINE, "active", {999_999: SimpleNamespace(session_id=sid)})
    r = await client.delete(f"/api/sessions/{sid}?purge=true")
    assert r.status_code == 409, r.text
    monkeypatch.undo()
    # 共享目录：项目首任务目录即项目根（项目行指着）→ purge 只删 DB 行
    owner = (await client.post("/api/sessions", json={"title": "共享目录项目"})).json()["session"]["id"]
    await client.post(f"/api/sessions/{owner}/promote")
    assert ws_of(owner) == ws_root / owner
    r = await client.delete(f"/api/sessions/{owner}?purge=true")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["deleted"] == owner
    with db_mod.conn() as c:
        assert db_mod.get_session(c, owner) is None
    assert (ws_root / owner).is_dir(), "共享目录（项目行仍指向）不得 rmtree"


async def test_messages_page_limit_floor(client, ws_root):
    """messages/page 的 limit 下限 max(1, …)：limit=0 仍返回最新 1 条。"""
    from tests.conftest import wait_turn
    sid = (await client.post("/api/sessions", json={"title": "分页下限"})).json()["session"]["id"]
    for txt in ("第一轮", "第二轮"):
        r = await client.post(f"/api/sessions/{sid}/messages", json={"text": txt})
        await wait_turn(client, sid, r.json()["turn"]["id"], timeout_s=30)
    d = (await client.get(f"/api/sessions/{sid}/messages/page?before_id=1000000&limit=0")).json()
    assert len(d["messages"]) == 1, d
    assert d["messages"][0]["role"] == "assistant" and d["earlier"] >= 1


# ------------------------------- v0.9.22 突变分诊补测：workspace.py 新函数段「由活转杀」
# reports/ci-mutation-move-0922.json 在 memory_domain_key / _move_engine_archives / relocate_session_dir /
# refresh_task_dir 行段留下 27 个存活；下列用例逐条钉住（复验见 logs/reverify_move_0922w.out）。
# 白名单（实践等价，见 artifacts/mutation-move-0922-triage.md）：idx43/79/125/128/130/155/157/181。
def test_memory_domain_key_walks_up_to_git_root(tmp_path):
    """cwd 尚不存在时从最近存在的祖先探测 git 根：落在仓内 → 键=sha1(仓根)[:12]；
    非仓路径 → 键=sha1(cwd)[:12]（上溯到 / 也不认仓根）。"""
    import hashlib
    import subprocess

    from helmopc_webui import workspace as _ws

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True, check=True).stdout.strip()
    inside = repo / "tasks" / "01-x"                     # 尚不存在
    assert _ws.memory_domain_key(inside) == hashlib.sha1(top.encode()).hexdigest()[:12]
    assert _ws.memory_domain_key(repo) == hashlib.sha1(top.encode()).hexdigest()[:12]
    outside = tmp_path / "no-repo" / "deep" / "leaf"
    assert _ws.memory_domain_key(outside) == hashlib.sha1(str(outside).encode()).hexdigest()[:12]


def test_move_engine_archives_moves_claude_when_target_absent(tmp_path):
    """claude 转录目标不存在且键不同 → 一并跟迁（与 memory 同列），源目录消失、目标有文件。"""
    import uuid as _u

    from helmopc_webui import workspace as _ws

    src = tmp_path / "ws" / "s-arc2"
    (src / "artifacts").mkdir(parents=True)
    cp, mr = tmp_path / "cp", tmp_path / "mem"
    old_slug, old_key = _ws.archive_keys(src)
    tid = str(_u.uuid4())
    (cp / old_slug).mkdir(parents=True)
    (cp / old_slug / f"{tid}.jsonl").write_text("{}")
    (mr / old_key).mkdir(parents=True)
    (mr / old_key / "MEMORY.md").write_text("# 旧域")
    dest = tmp_path / "ws2" / "s-arc2"
    dest.mkdir(parents=True)
    new_key = _ws.memory_domain_key(dest)
    moved = _ws._move_engine_archives((old_slug, old_key), _ws.archive_keys(dest),
                                      claude_projects=cp, memory_root=mr)
    assert moved == ["claude", "memory"], moved
    new_slug = str(dest.resolve()).replace("/", "-")
    assert (cp / new_slug / f"{tid}.jsonl").exists() and not (cp / old_slug).exists()
    assert (mr / new_key / "MEMORY.md").read_text() == "# 旧域"


async def test_relocate_uses_title_for_slot_and_constitution(client, ws_root):
    """槽位目录名由任务标题 slug 决定（不是 sid）；独立任务宪法标题用传入标题。"""
    from helmopc_webui import workspace as _ws

    pid, _ = await _mk_project(client, "标题槽位项目")
    title = "标题决定目录名"
    sid = (await client.post("/api/sessions", json={"title": title})).json()["session"]["id"]
    r = await _move(client, sid, pid)
    assert r.status_code == 200, r.text
    dest = Path(r.json()["workspace"])
    base = "-".join(_ws.slugify(title).split("-")[:4])[:40] or "task"
    assert dest.name[3:] == base and dest.name[:2].isdigit(), dest.name
    # 移出为独立任务 → 写宪法：标题来自 title 参数（会话宪法头「— <标题>」，不是 sid）
    r = await _move(client, sid, None)
    assert r.status_code == 200, r.text
    md = (ws_of(sid) / "CLAUDE.md").read_text(encoding="utf-8")
    assert f"— {title}" in md and f"— {sid}" not in md, md[:120]


async def test_refresh_task_dir_profile_and_skill_discovery(client, ws_root, monkeypatch):
    """refresh_task_dir 按行 profile 取配置（不是恒 assistant）；skills 发现同时收真目录与符号链接。"""
    from helmopc_webui import workspace as _ws

    r = await client.post("/api/sessions", json={"title": "刷新任务", "profile": "researcher"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["id"]
    real_prof = _ws.profile_mod.get
    seen: list[str] = []

    def spy_get(name, *a, **k):
        seen.append(name)
        return real_prof(name, *a, **k)

    monkeypatch.setattr(_ws.profile_mod, "get", spy_get)
    ws = ws_of(sid)
    sk = ws / ".claude" / "skills"
    sk.mkdir(parents=True, exist_ok=True)
    (sk / "real-skill").mkdir()
    (ws / "link-target").mkdir()
    (sk / "linked-skill").symlink_to(ws / "link-target", target_is_directory=True)
    real_mount = _ws.skills_mod.mount
    seen_skills: list[list[str]] = []

    def spy_mount(w, names):
        seen_skills.append(list(names))
        return real_mount(w, names)

    monkeypatch.setattr(_ws.skills_mod, "mount", spy_mount)
    _ws.refresh_task_dir(sid)
    assert "researcher" in seen and "assistant" not in seen, seen
    assert seen_skills and {"real-skill", "linked-skill"} <= set(seen_skills[0]), seen_skills


async def test_relocate_respects_bound_repo(client, ws_root, tmp_path):
    """项目绑定代码仓 → 任务目录落 <repo>/tasks/，不是项目根/tasks/。"""
    pid, pws = await _mk_project(client, "绑定仓项目")
    repo = tmp_path / "bound-repo"
    repo.mkdir()
    r = await client.patch(f"/api/projects/{pid}", json={"repo": str(repo)})
    assert r.status_code == 200, r.text
    sid = (await client.post("/api/sessions", json={"title": "进仓任务"})).json()["session"]["id"]
    r = await _move(client, sid, pid)
    assert r.status_code == 200, r.text
    assert Path(r.json()["workspace"]).parent == repo / "tasks"


async def test_relocate_independent_same_dir_noop_and_dedupe_suffix(client, ws_root):
    """已是独立目录的任务再 relocate(None) 是空操作（不改名不搬）；目标被残留目录占住时
    才以 <sid>-4hex 去重。"""
    import re as _re

    from helmopc_webui import workspace as _ws

    r = await client.post("/api/sessions", json={"title": "独立空操作"})
    sid = r.json()["session"]["id"]
    assert ws_of(sid) == ws_root / sid
    dest, merged, archives = _ws.relocate_session_dir(sid, None)
    assert dest == ws_root / sid and merged == 0 and archives == []
    assert not [p for p in ws_root.iterdir() if p.name.startswith(sid + "-")]
    r = await client.post("/api/projects", json={"title": "去重项目"})
    pid = r.json()["project"]["id"]
    r = await client.post("/api/sessions", json={"project_id": pid, "title": "去重子任务"})
    kid = r.json()["session"]["id"]
    (ws_root / kid).mkdir()                                # 残留目录占住独立槽位
    dest, _, _ = _ws.relocate_session_dir(kid, None)
    assert _re.fullmatch(rf"{_re.escape(kid)}-[0-9a-f]{{4}}", dest.name), dest.name


async def test_move_rebuilds_hand_deleted_project_dir(client, ws_root):
    """项目目录被手删 → 迁入时按项目配置整套重建（skills/mcp 为 NULL 也不炸）；项目级
    settings 以项目形态写（HELMOPC_PROJECT_ID=pid，不是会话形态）。"""
    import json as j
    import shutil

    pid, pws = await _mk_project(client, "手删重建项目")
    pws = Path(pws)
    r = await client.post("/api/sessions", json={"title": "迁入重建项目"})
    sid = r.json()["session"]["id"]
    shutil.rmtree(pws)
    with db_mod.conn() as c:
        c.execute("UPDATE projects SET skills_json=NULL, mcp_json=NULL WHERE id=?", (pid,))
    r = await _move(client, sid, pid)
    assert r.status_code == 200, r.text
    assert (pws / "CLAUDE.md").exists() and (pws / "inputs").is_dir()
    env = j.load(open(pws / ".claude" / "settings.json"))["env"]
    assert env.get("HELMOPC_PROJECT_ID") == pid and env.get("HELMOPC_SESSION_ID") != pid, env
    assert Path(r.json()["workspace"]).parent == pws / "tasks"
