"""无主行可见性收口（多用户设计缺口①，2026-12-12 盘点）。

此前五个列表各写一套 `owner_id in (None, uid)`：无主行（多用户前的存量 /
token 通道新建）对普通用户「看得见名字、点不进去」——详情/改删走
owner_ok 一律 404，列表却把标题、定时 prompt、**Webhook 触发 token**一并
下发（拿到 token 即可 POST /hooks/{token} 触发 agent）。收口：列表与
详情同一把尺（userauth.filter_owned → owner_ok）。

对赌矩阵（项目/分类/Webhook/定时 + 任务管理页数据面，每面四通道）：
- 普通用户：只见自己的；无主行隐藏；他人行隐藏（不是「只显示别人的」）
- admin / token 通道：全见（admin 面的归并语义，CLI/存量兼容）
- 内置系统 job（is_system）：对全员可见（403 守卫保证不可编辑）
"""
from __future__ import annotations

from helmopc_webui import db as db_mod

_TPL = "处理 {{payload}}"
U7 = {"id": 707, "role": "user", "username": "ov-u7"}
U8 = {"id": 808, "role": "user", "username": "ov-u8"}
ADMIN = {"id": 701, "role": "admin", "username": "ov-admin"}
_KINDS = ("project", "category", "hook", "job")


def _as(monkeypatch, user) -> None:
    """切换请求通道：None=token/宽限通道（无属主语义），dict=cookie 用户。"""
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "session_user", lambda _c: user)


async def _mk_all(client, tag: str) -> dict:
    """当前通道建一套四类行 + 一个会话（属主随通道：token 通道=无主）。"""
    out: dict = {}
    r = await client.post("/api/projects", json={"title": f"ov-{tag}-项目"})
    assert r.status_code == 200, r.text
    out["project"] = r.json()["project"]["id"]
    r = await client.post("/api/categories", json={"name": f"ov-{tag}-分类"})
    assert r.status_code == 200, r.text
    out["category"] = r.json()["category"]["id"]
    r = await client.post("/api/hooks", json={"name": f"ov-{tag}-钩",
                                              "prompt_template": _TPL})
    assert r.status_code == 200, r.text
    out["hook"] = r.json()["hook"]
    r = await client.post("/api/schedules", json={
        "kind": "new_session", "title": f"ov-{tag}-定时",
        "prompt": f"ov-{tag} 的 prompt", "cron": "0 3 * * *",
        "label": f"ov-{tag}-定时"})
    assert r.status_code == 200, r.text
    out["job"] = r.json()["job"]
    r = await client.post("/api/sessions", json={"title": f"ov-{tag}-会话"})
    assert r.status_code == 200, r.text
    out["session"] = r.json()["session"]["id"]
    return out


async def _rm_all(client, rows: dict) -> None:
    for path in (f"/api/schedules/{rows['job']['id']}",
                 f"/api/hooks/{rows['hook']['id']}",
                 f"/api/categories/{rows['category']}",
                 f"/api/projects/{rows['project']}?purge=true",
                 f"/api/sessions/{rows['session']}"):
        await client.delete(path)


async def _lists(client) -> dict[str, list]:
    return {
        "project": (await client.get("/api/projects")).json()["projects"],
        "category": (await client.get("/api/categories")).json()["categories"],
        "hook": (await client.get("/api/hooks")).json()["hooks"],
        "job": (await client.get("/api/schedules")).json()["schedules"],
    }


def _id(kind: str, rows: dict):
    return rows[kind]["id"] if isinstance(rows[kind], dict) else rows[kind]


async def test_ownerless_rows_hidden_from_normal_users(client, monkeypatch):
    """>>> 否定路径对赌：普通用户的项目/分类/Webhook/定时列表里，无主行
    与他人行都不得出现（修前无主行可见、Webhook 整行含触发 token）；admin
    与 token 通道全见——列表规则与详情/改删的属主门同一把尺。"""
    legacy = await _mk_all(client, "legacy")            # token 通道 → 无主
    _as(monkeypatch, U7)
    u7 = await _mk_all(client, "u7")
    _as(monkeypatch, U8)
    u8 = await _mk_all(client, "u8")
    try:
        seen = await _lists(client)                      # 当前通道 = U8
        for kind in _KINDS:
            ids = [r["id"] for r in seen[kind]]
            assert _id(kind, u8) in ids, f"{kind}：自己的行必须可见"
            assert _id(kind, legacy) not in ids, f"{kind}：无主行不得对普通用户可见"
            assert _id(kind, u7) not in ids, f"{kind}：他人行泄漏"
        # 守卫反转对赌（不是「只显示别人的」/「只隐藏自己的」）：
        # 分类与 Webhook 全局唯一归本用例三行——普通用户的列表恰为自己的那一条
        assert [c["id"] for c in seen["category"]] == [u8["category"]]
        assert [h["id"] for h in seen["hook"]] == [u8["hook"]["id"]]
        # 触发 token 是凭证：无主/他人 Webhook 的 token 不得出现在响应里
        tokens = {h["token"] for h in seen["hook"]}
        assert legacy["hook"]["token"] not in tokens
        assert u7["hook"]["token"] not in tokens
        # 定时列表里凡非内置行，属主必须是本人
        assert all(j.get("is_system") or j["owner_id"] == U8["id"]
                   for j in seen["job"])
        for who in (ADMIN, None):                        # admin / token 通道全见
            _as(monkeypatch, who)
            seen = await _lists(client)
            for kind in _KINDS:
                ids = {r["id"] for r in seen[kind]}
                assert {_id(kind, legacy), _id(kind, u7), _id(kind, u8)} <= ids, \
                    f"{kind}：admin/token 通道须全见（who={who}）"
    finally:
        _as(monkeypatch, None)
        for rows in (legacy, u7, u8):
            await _rm_all(client, rows)


async def test_admin_tasks_hides_ownerless_for_normal_users(client, monkeypatch):
    """>>> 任务管理页数据面同尺：此前下推 `owner_id IS NULL OR owner_id=?`，
    无主会话的标题/指标对普通用户可见（同一类泄露的第五处）。"""
    s_legacy = (await client.post("/api/sessions",
                                  json={"title": "ov-tasks-无主"})).json()["session"]["id"]
    _as(monkeypatch, U7)
    s7 = (await client.post("/api/sessions",
                            json={"title": "ov-tasks-u7"})).json()["session"]["id"]
    _as(monkeypatch, U8)
    s8 = (await client.post("/api/sessions",
                            json={"title": "ov-tasks-u8"})).json()["session"]["id"]
    try:
        ids = {t["id"] for t in (await client.get("/api/admin/tasks")).json()["tasks"]}
        assert s8 in ids, "自己的任务须可见"
        assert s_legacy not in ids, "无主任务不得对普通用户可见"
        assert s7 not in ids, "他人任务泄漏"
        for who in (ADMIN, None):
            _as(monkeypatch, who)
            ids = {t["id"] for t in
                   (await client.get("/api/admin/tasks")).json()["tasks"]}
            assert {s_legacy, s7, s8} <= ids, f"admin/token 通道须全见（who={who}）"
    finally:
        _as(monkeypatch, None)
        for sid in (s_legacy, s7, s8):
            await client.delete(f"/api/sessions/{sid}")


async def test_system_job_still_visible_to_normal_users(client, monkeypatch):
    """>>> 防误伤对赌：内置 job（is_system，如 🫀 心跳巡检）对全员可见——
    它已被 403 守卫锁定不可编辑，全员可见才有「停用走暂停」的入口。
    属主是别人也无妨（内置行不属任何人）。"""
    with db_mod.conn() as c:
        jid = db_mod.create_job(
            c, kind="new_session", label="ov-sys-probe", prompt="p",
            cron="0 3 * * *", due_at="2126-01-01T03:00:00+00:00",
            is_system=1, max_fires=5, owner_id=U7["id"])
    try:
        _as(monkeypatch, U8)
        ids = {j["id"] for j in (await client.get("/api/schedules")).json()["schedules"]}
        assert jid in ids, "内置 job 对全员可见（keep 谓词被反转/丢失）"
    finally:
        with db_mod.conn() as c:
            db_mod.delete_job(c, jid)


async def test_cannot_move_into_invisible_category(client, monkeypatch):
    """>>> 防自伤对赌：分类列表收口后，**看不见的分类不能落位**——若仍可把
    任务/项目移进无主/他人分类，行会从侧栏消失（分到看不见的桶）。四处
    落位点（会话新建/会话 PATCH/项目新建/项目 PATCH）同一道门；越权=404
    不暴露存在性；自己的分类、admin、token 通道照常。"""
    legacy_cat = (await client.post("/api/categories",
                                    json={"name": "ov-move-无主"})).json()["category"]["id"]
    _as(monkeypatch, U7)
    u7_cat = (await client.post("/api/categories",
                                json={"name": "ov-move-u7"})).json()["category"]["id"]
    _as(monkeypatch, U8)
    cat8 = (await client.post("/api/categories",
                              json={"name": "ov-move-u8"})).json()["category"]["id"]
    s8 = (await client.post("/api/sessions",
                            json={"title": "ov-move-s8"})).json()["session"]["id"]
    p8 = (await client.post("/api/projects",
                            json={"title": "ov-move-p8"})).json()["project"]["id"]
    try:
        for bad in (legacy_cat, u7_cat):
            r = await client.patch(f"/api/sessions/{s8}", json={"category_id": bad})
            assert r.status_code == 404, f"移进看不见的分类须 404（cid={bad}）"
            r = await client.post("/api/sessions", json={"title": "ov-move-x",
                                                         "category_id": bad})
            assert r.status_code == 404, f"分类内新建须 404（cid={bad}）"
            r = await client.post("/api/projects", json={"title": "ov-move-x",
                                                         "category_id": bad})
            assert r.status_code == 404, f"项目落位须 404（cid={bad}）"
            r = await client.patch(f"/api/projects/{p8}", json={"category_id": bad})
            assert r.status_code == 404, f"项目移动须 404（cid={bad}）"
        # 自己的分类照常（不是「一律 404」）
        assert (await client.patch(
            f"/api/sessions/{s8}", json={"category_id": cat8})).status_code == 200
        assert (await client.patch(
            f"/api/projects/{p8}", json={"category_id": cat8})).status_code == 200
        # admin / token 通道全见 → 可落位任何分类
        for who in (ADMIN, None):
            _as(monkeypatch, who)
            r = await client.post("/api/sessions", json={"title": "ov-move-admin",
                                                         "category_id": legacy_cat})
            assert r.status_code == 200, r.text
            await client.delete(f"/api/sessions/{r.json()['session']['id']}")
    finally:
        _as(monkeypatch, None)
        await client.delete(f"/api/sessions/{s8}")
        await client.delete(f"/api/projects/{p8}?purge=true")
        for cid in (legacy_cat, u7_cat, cat8):
            await client.delete(f"/api/categories/{cid}")


def test_filter_owned_fail_closed_on_missing_owner_column(tmp_path):
    """filter_owned 直测：行没有 owner_id 列（缺失≠无主，更≠全员可见）对
    普通用户按不可见处理（fail-closed）；admin / token 通道不受影响。"""
    from helmopc_webui.security.userauth import filter_owned
    rows = [{"id": 1, "owner_id": None}, {"id": 2, "owner_id": 808},
            {"id": 3, "owner_id": 707}, {"id": 4}]
    assert [r["id"] for r in filter_owned(rows, U8)] == [2]
    assert [r["id"] for r in filter_owned(rows, ADMIN)] == [1, 2, 3, 4]
    assert [r["id"] for r in filter_owned(rows, None)] == [1, 2, 3, 4]
    # keep 谓词只额外放行（or 而非 and）：被 keep 的行无视属主
    assert [r["id"] for r in filter_owned(rows, U8, keep=lambda r: r["id"] == 3)] == [2, 3]
    assert [r["id"] for r in filter_owned(rows, U8, keep=lambda r: False)] == [2]


def test_claim_legacy_rows_includes_categories(tmp_path, monkeypatch):
    """安装向导承诺「已有的任务/数据会自动归并到这个账号下」——分类是
    侧栏数据的一部分，此前归并清单漏了它（会话/项目/定时/Webhook/渠道
    绑定在列）。隔离库直测：只动无主行，有主行原样。"""
    from helmopc_webui.security import userauth as ua
    monkeypatch.setattr(ua, "PATHS", {**ua.PATHS, "db": tmp_path / "loadn.db"})
    with ua._conn() as c:
        for tbl in ("sessions", "projects", "scheduled_jobs", "webhooks",
                    "channel_bindings", "categories"):
            c.execute(f"CREATE TABLE {tbl}(id INTEGER PRIMARY KEY, owner_id INTEGER)")
        c.execute("INSERT INTO categories(id, owner_id) VALUES(1, NULL)")
        c.execute("INSERT INTO categories(id, owner_id) VALUES(2, 9)")
        c.execute("INSERT INTO webhooks(id, owner_id) VALUES(1, NULL)")
    assert ua.claim_legacy_rows(5) == 2, "无主分类 + 无主 Webhook 各归并一行"
    with ua._conn() as c:
        got = {r["id"]: r["owner_id"]
               for r in c.execute("SELECT id, owner_id FROM categories")}
    assert got == {1: 5, 2: 9}
