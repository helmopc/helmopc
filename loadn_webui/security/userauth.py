"""多用户账号密码认证（八轮）——pbkdf2（标准库，依赖红线内）+ 服务端会话。

通道语义（与 W0 token 并存）：
- **cookie 会话通道**：登录换 httpOnly cookie（auth_sessions 表）——
  request.state.user 有值，数据按属主隔离（owner_id）。
- **token/宽限通道**：原 W0 语义不变（CLI/API/SSE 与存量部署兼容）——
  request.state.user 为 None，属主检查放行（单用户时代语义；机生 token 的
  **匿名宽限只在尚未建账号时有效**，见 token_grace_active）。

安全形态：
- 密码 pbkdf2_hmac-sha256（260k 轮，自带随机盐；格式 pbkdf2$iter$salt$hash）
- 登录失败恒定耗时（无论用户不存在/密码错都走一次完整 pbkdf2）
- 会话 sid 32B urlsafe；过期 30 天滑动（last_seen 刷新）
- 越权 fail-closed：owner 检查不过=404（不暴露存在性）
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import secrets
import sqlite3
import time
from datetime import UTC

from ..config import PATHS
from ..util import get_logger, iso

log = get_logger(__name__)

# 当前请求的 cookie 用户（None=token/宽限通道）——中间件 set、属主
# 收口 helper get（sync 路由线程池的 context 复制由 anyio 保证）
_current_user: contextvars.ContextVar = contextvars.ContextVar(
    "loadn_user", default=None)


def set_current_user(user) -> None:
    _current_user.set(user)


def current_user():
    return _current_user.get()


def _iso_ts(ts: float) -> str:
    """epoch → iso() 同口径 UTC（util.iso() 无参版——这里要带时刻）。"""
    from datetime import datetime
    return datetime.fromtimestamp(ts, UTC).isoformat(
        timespec="seconds")


PBKDF2_ITERS = 260_000
SESSION_TTL_S = 30 * 86400
COOKIE_NAME = "loadn_session"


# ---------------------------------------------------------------- 密码
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERS)
    return f"pbkdf2${PBKDF2_ITERS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                 bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        # 坏行/空密码：仍跑一次 pbkdf2 保持恒定耗时，恒 False
        hashlib.pbkdf2_hmac("sha256", password.encode(), b"x" * 16, PBKDF2_ITERS)
        return False


# ---------------------------------------------------------------- 用户
def _conn() -> sqlite3.Connection:
    PATHS["db"].parent.mkdir(parents=True, exist_ok=True)   # fresh home
    c = sqlite3.connect(PATHS["db"], timeout=10)
    c.row_factory = sqlite3.Row
    return c


def ensure_tables() -> None:
    """users/auth_sessions 建表（auth 路由可能先于 db.conn() 的迁移跑）。"""
    with _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL,
          role TEXT CHECK(role IN ('admin','user')) DEFAULT 'user',
          display_name TEXT,
          disabled INTEGER DEFAULT 0,
          created_at TEXT, last_login_at TEXT
        );
        CREATE TABLE IF NOT EXISTS auth_sessions (
          id TEXT PRIMARY KEY,
          user_id INTEGER REFERENCES users(id),
          created_at TEXT, expires_at TEXT, last_seen_at TEXT,
          agent TEXT
        );
        """)


def user_count() -> int:
    ensure_tables()
    with _conn() as c:
        return c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]


def has_users() -> bool:
    """是否已建账号（宽限判定用；只探一行，不数全表）。

    读不出账号态（sqlite 错误）按「已建账号」处理——调用方据此决定要不要
    放行匿名请求，fail-closed 方向=不放。
    """
    try:
        ensure_tables()
        with _conn() as c:
            return c.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return True


def token_grace_active() -> bool:
    """机生 token 宽限是否仍放行匿名请求（中间件 / CLI / 设置页单一真源）。

    放行 = 时间窗未到（CONFIG.server.token_grace_until）**且** 尚未建立
    账号体系。宽限是「单人部署还没把 token 配进前端」的过渡窗；首个账号
    一建（安装向导 / 存量 setup），认证主体已换成账号密码——此后匿名请求
    不再放行：匿名通道=无属主=超管语义，宽限期内任何知道 URL 的人都能
    以它读到全部用户的数据（2026-12-12 盘点设计缺口②）。

    判定无状态（每次读实际账号态），不做「setup 时清零」的记号——token
    文件重新生成会重开 14 天时间窗，记号挡不住。
    """
    from ..config import CONFIG
    until = CONFIG.server.token_grace_until
    if not until or time.time() >= until:
        return False
    return not has_users()


def get_user(uid: int):
    with _conn() as c:
        return c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def get_user_by_name(username: str):
    with _conn() as c:
        return c.execute("SELECT * FROM users WHERE username=?",
                         (username,)).fetchone()


def create_user(username: str, password: str, role: str = "user") -> int:
    """建账号（唯一性由 UNIQUE 约束保证；调用方先做形态校验）。"""
    ensure_tables()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO users(username, password_hash, role, created_at) "
            "VALUES(?,?,?,?)",
            (username, hash_password(password), role, iso()))
        return cur.lastrowid


def claim_legacy_rows(uid: int) -> int:
    """存量归并：owner_id IS NULL 的行归属首个 admin（setup 时一次跑）。

    清单即安装向导承诺的「已有的任务/数据会自动归并到这个账号下」——
    分类是侧栏数据的一部分（此前漏列，2026-12-12 补）。"""
    n = 0
    with _conn() as c:
        for tbl in ("sessions", "projects", "scheduled_jobs", "webhooks",
                    "channel_bindings", "categories"):
            cur = c.execute(
                f"UPDATE {tbl} SET owner_id=? WHERE owner_id IS NULL", (uid,))
            n += cur.rowcount or 0
    return n


def verify_login(username: str, password: str):
    """返回 user row 或 None（恒定耗时）。"""
    row = get_user_by_name(username)
    stored = row["password_hash"] if row is not None else ""
    ok = verify_password(password, stored or "pbkdf2$1$00$00")
    if not ok or row is None or row["disabled"]:
        return None
    with _conn() as c:
        c.execute("UPDATE users SET last_login_at=? WHERE id=?",
                  (iso(), row["id"]))
    return row


# ---------------------------------------------------------------- 会话
def create_session(uid: int, agent: str = "") -> str:
    ensure_tables()
    sid = secrets.token_urlsafe(32)
    now = time.time()
    with _conn() as c:
        c.execute(
            "INSERT INTO auth_sessions(id, user_id, created_at, expires_at, "
            "last_seen_at, agent) VALUES(?,?,?,?,?,?)",
            (sid, uid, _iso_ts(now), _iso_ts(now + SESSION_TTL_S), _iso_ts(now),
             agent[:120]))
    return sid


def session_user(sid: str):
    """cookie sid → user row（过期/未知/禁用 → None；滑动续期）。"""
    if not sid:
        return None
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT u.*, s.expires_at FROM auth_sessions s "
                "JOIN users u ON u.id=s.user_id WHERE s.id=?",
                (sid,)).fetchone()
            if row is None:
                return None
            exp = row["expires_at"] or ""
            # iso() 带时区可直接比较（字典序）
            if exp < iso():
                c.execute("DELETE FROM auth_sessions WHERE id=?", (sid,))
                return None
            if row["disabled"]:
                return None
            now = time.time()
            # PERF-1 续期节流：每请求 UPDATE（前端轮询下持续放大写锁+WAL
            # checkpoint 压力）→ 剩余 TTL 不足半衰才续。last_seen_at 同步
            # 粗化（全仓无 UI 消费点，语义到「最近活跃日」粒度足够）；
            # 坏 expires_at（parse 失败）按 remain=0 处理→写回合法值，
            # fail-safe 方向正确。
            from datetime import datetime
            try:
                remain = datetime.fromisoformat(exp).timestamp() - now
            except (TypeError, ValueError):
                remain = 0.0
            if remain < SESSION_TTL_S / 2:
                c.execute("UPDATE auth_sessions SET last_seen_at=?, expires_at=? "
                          "WHERE id=?", (_iso_ts(now), _iso_ts(now + SESSION_TTL_S), sid))
            return row
    except sqlite3.Error:
        return None


def drop_session(sid: str) -> None:
    try:
        with _conn() as c:
            c.execute("DELETE FROM auth_sessions WHERE id=?", (sid,))
    except sqlite3.Error:
        pass


# ---------------------------------------------------------------- 属主判定
def owner_ok(row, user) -> bool:
    """属主检查（路由单点收口用）。

    user 为 None（token/宽限通道）→ 放行（单用户时代语义，CLI/存量兼容）；
    cookie 用户 → 行属主匹配或 admin 放行；row 无 owner_id 列（NULL）→
    仅 admin（legacy 归并前的窗口）。
    """
    if user is None:
        return True
    if user["role"] == "admin":
        return True
    owner = None
    try:
        owner = row["owner_id"]
    except (IndexError, KeyError):
        owner = None
    return owner is not None and owner == user["id"]


def filter_owned(rows: list, user, *, keep=None) -> list:
    """列表属主过滤——与详情/改删同一把尺（owner_ok），各列表共用。

    此前项目/分类/Webhook/定时/任务管理页五个列表各写一套
    `owner_id in (None, uid)`：无主行（多用户前的存量 / token 通道新建）
    对普通用户「看得见名字、点不进去」——标题、定时 prompt 乃至 Webhook
    触发 token 一并下发（2026-12-12 盘点设计缺口①）。收口后：

    - user 为 None（token/宽限通道）或 admin → 全见（admin 面的归并语义）
    - 普通用户 → 只见自己的；无主行不可见

    keep：额外放行谓词（内置心跳 job 对全员可见，且已被 403 守卫锁定）。
    行没有 owner_id 列时 owner_ok 判不可见——缺失≠无主，更≠全员可见。
    """
    if user is None:
        return rows
    return [r for r in rows if (keep is not None and keep(r))
            or owner_ok(r, user)]
