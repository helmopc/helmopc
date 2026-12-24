"""helmopc-web init：新用户安装向导（R9-1）。

三条命令起步：
    pip install "helmopc[webui]"
    helmopc-web init
    helmopc-web serve

init 做什么：
  1. 创建数据根（~/.helmopc-data/，含 var/workspace/config.yaml）
  2. 从 example 生成 config.yaml（引导用户填 LLM API key）
  3. 生成 server_token（API 认证）
  4. 检测可选依赖（bwrap/socat/node/claude CLI）并提示
  5. 输出 systemd unit 模板（填好 HELMOPC_WEBUI_HOME）
  6. 幂等：已初始化的目录跳过，不覆盖
"""
from __future__ import annotations

import getpass
import os
import secrets
import shutil
import sys
from pathlib import Path

SYSTEMD_TEMPLATE = """\
# HelmOPC systemd unit（由 `helmopc-web init` 生成）
# 安装：sudo cp /tmp/helmopc.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl start helmopc
[Unit]
Description=HelmOPC webui - AI workforce platform for one-person companies
After=network-online.target

[Service]
Type=simple
User={user}
WorkingDirectory={workdir}
ExecStart={python} -m helmopc_webui serve
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
KillMode=process
Environment=PATH={path}
Environment=HOME={home}
Environment=HELMOPC_WEBUI_HOME={data_root}

[Install]
WantedBy=multi-user.target
"""

def _default_egress_allow() -> list[str]:
    """出厂出口白名单（与 config.SecurityConfig 同源——不在模板里手抄第二份）。"""
    from .config import SecurityConfig
    return list(SecurityConfig().egress_allow)


def _config_template(sandbox: str, egress_allow: list[str]) -> str:
    """config.yaml 模板（v0.7.89 重写——2026-12-08 全新安装实证的四个坑）：
    ① 推荐写法 provider: openai_compat 此前不被 webui 注入引擎 → 按模板填必 404；
    ② 默认 sandbox: bwrap 而 Debian/Ubuntu 最小安装没有 bwrap → 每次启动 WARNING 降级；
    ③ 「完整字段见 config.yaml.example」——pip 用户拿不到这个文件；
    ④ egress enforce 的含义不说清 → agent 第一次抓网页就「三条路都不通」。"""
    allow = "\n".join(f"    - {d}" for d in egress_allow)
    return f"""
# HelmOPC 配置（helmopc-web init 生成）——编辑后重启服务生效
# 完整字段：https://github.com/helmopc/helmopc/blob/main/config.yaml.example
#          字段说明：docs/CONFIG.md（同仓库）

server:
  host: 127.0.0.1        # 监听地址；远程访问改 0.0.0.0——非回环地址强制要求 token
  port: 8792
  # 远程访问还必须把「访问时用的 IP/域名」加进白名单（防 DNS rebinding），否则 403 forbidden host：
  # extra_hosts:
  #   - 192.168.1.10
  #   - helmopc.example.com
  # token 已自动生成（var/server_token）；浏览器提示输入时：cat var/server_token
  # 轮换：helmopc-web token rotate

# 产物分享（可选）：配了才能在任务「产物」区点「分享」生成只读链接（/share/<token>）。
# 本机自用可填 http://127.0.0.1:8792/share；对外分享填你的公网地址（VPS 反代 → 本机 8792）。
# 留空 = 未启用（点「分享」会提示 share.base_url 为空）。
share:
  base_url: ""             # 如 https://your-domain.com/share

# LLM 引擎（必填——不填无法启动引擎 turn）
# provider 必须与端点形态匹配（写错=用错协议打端点，404/400）：
#   openai_compat → OpenAI 兼容端点（GLM /api/paas/v4、DeepSeek /v1、Moonshot /v1、本地 vLLM）
#   anthropic     → Anthropic 原生形态端点（api.anthropic.com、GLM /api/anthropic）
engines:
  default: helmopc
  helmopc:
    # —— 写法 A（OpenAI 兼容）———
    # provider: openai_compat
    # model: glm-4.6
    # base_url: https://open.bigmodel.cn/api/paas/v4
    # api_key: YOUR_KEY_HERE
    # —— 写法 B（Anthropic 形态）———
    # provider: anthropic
    # model: glm-5.4
    # base_url: https://open.bigmodel.cn/api/anthropic
    # api_key: YOUR_KEY_HERE

security:
  # 档位：bwrap（Linux 隔离，需 apt install bubblewrap）| off（直跑，本机文件不隔离）
  sandbox: {sandbox}
  # 出口管控：enforce=白名单外按 on_deny 处理（默认 ask=agent 访问白名单外的网站会弹
  # 审批卡，批准即放行；agent 侧 curl 直接被钩子拦）；warn=只记录放行；off=放开
  egress_mode: enforce
  # 白名单（后缀匹配）——把你的模型端点/常用站点追加进来，改后重启生效
  egress_allow:
{allow}
"""


def guess_provider(base_url: str) -> str:
    """按端点形态猜 provider：路径含 /anthropic → anthropic，否则 openai_compat
    （OpenAI 兼容端点形态更杂：/v1、/v4、/paas/v4……只能排除法）。显式 --provider 优先。"""
    u = (base_url or "").lower()
    return "anthropic" if "/anthropic" in u else "openai_compat"


def _render_engine_block(provider: str, model: str, base_url: str, api_key: str) -> str:
    lines = ["  helmopc:"]
    if provider:
        lines.append(f"    provider: {provider}")
    if model:
        lines.append(f"    model: {model}")
    if base_url:
        lines.append(f"    base_url: {base_url}")
    if api_key:
        lines.append(f"    api_key: {api_key}")
    return "\n".join(lines)


_ENGINE_PLACEHOLDER = (
    "  helmopc:\n"
    "    # —— 写法 A（OpenAI 兼容）———\n"
    "    # provider: openai_compat\n"
    "    # model: glm-4.6\n"
    "    # base_url: https://open.bigmodel.cn/api/paas/v4\n"
    "    # api_key: YOUR_KEY_HERE\n"
    "    # —— 写法 B（Anthropic 形态）———\n"
    "    # provider: anthropic\n"
    "    # model: glm-5.4\n"
    "    # base_url: https://open.bigmodel.cn/api/anthropic\n"
    "    # api_key: YOUR_KEY_HERE")


def _claude_settings_env() -> dict:
    """~/.claude/settings.json 的 env 块（Claude CLI 网关配置——引擎 provider_config
    会原样复用 ANTHROPIC_BASE_URL/AUTH_TOKEN）。读不到返回空。"""
    import json
    try:
        envs = json.loads((Path.home() / ".claude" / "settings.json").read_text()).get("env")
        return envs if isinstance(envs, dict) else {}
    except (OSError, ValueError):
        return {}


def cmd_init(data_root: str = "", *, force: bool = False,
              model: str = "", base_url: str = "", api_key: str = "",
              provider: str = "") -> int:
    """初始化数据根。data_root 缺省 ~/.helmopc-data（老装 ~/.loadn-data 不动）。

    端点参数（任一给出即渲染进 engines.helmopc 段）：--base-url/--api-key/--model，
    --provider 缺省按 base_url 形态猜（含 /anthropic → anthropic，否则 openai_compat）。
    sandbox 档位按环境写：有 bwrap → bwrap；没有 → off（避免每次启动 WARNING 降级）。
    """
    from helmopc import apply_env_aliases
    from helmopc import resolve_home as _rh
    apply_env_aliases()
    root = Path(data_root).expanduser().resolve() if data_root else _rh(
        os.environ, Path.home(), new_name=".helmopc-data", old_name=".loadn-data",
        env_key="HELMOPC_WEBUI_HOME", legacy_env_key="LOADN_WEBUI_HOME").resolve()
    has_params = bool(provider or model or base_url or api_key)
    if has_params and not provider:
        provider = guess_provider(base_url)

    print("helmopc-web init")
    print(f"  数据根: {root}")
    print()

    # 幂等检查
    marker = root / "var" / ".helmopc-init-done"          # 旧标记 .loadn-init-done 双认（升级不重跑向导）
    legacy_marker = root / "var" / ".loadn-init-done"
    if (marker.exists() or legacy_marker.exists()) and not force:
        print("✓ 已初始化（--force 重新生成 config/token）")
        if has_params:
            print("⚠ 已初始化——端点参数未写入（--force 重新生成 或手工编辑 engines.helmopc 段）")
        _print_next_steps(root)
        return 0

    # 1) 目录结构
    dirs = ["var", "var/logs", "var/run", "workspace", "skills", "profiles",
            "prompts"]
    for d in dirs:
        (root / d).mkdir(parents=True, exist_ok=True)
    print("✓ 目录结构")

    has_bwrap = bool(shutil.which("bwrap"))
    sandbox = "bwrap" if has_bwrap else "off"

    # 2) config.yaml
    cfg = root / "config.yaml"
    if not cfg.exists() or force:
        text = _config_template(sandbox, _default_egress_allow())
        if has_params:
            # 实值落在模板既有的 engines.helmopc 段内（不追加第二段——YAML 重复顶层键
            # 解析行为未定义）
            assert _ENGINE_PLACEHOLDER in text
            text = text.replace(_ENGINE_PLACEHOLDER,
                                _render_engine_block(provider, model, base_url, api_key))
        cfg.write_text(text)
        desc = ""
        if has_params:
            desc = f"（含 init 参数：provider={provider or '?'}"
            desc += f", model={model}" if model else ""
            desc += "）"
        print(f"✓ config.yaml{desc}")
        print(f"  sandbox: {sandbox}" + ("" if has_bwrap else
              "（未检测到 bwrap——引擎直跑，本机文件不隔离；装 bubblewrap 后改回 bwrap）"))
        if cfg.exists():
            print(f"  路径: {cfg}")
    else:
        if has_params:
            print("⚠ config.yaml 已存在——端点参数未写入（--force 重新生成"
                  " 或手工编辑 engines.helmopc 段）")
        else:
            print("✓ config.yaml 已存在（跳过）")

    # 2.1) 端点：init 参数 → 已写入；否则看 ~/.claude/settings.json 能否复用
    if not has_params and not (cfg.exists() and force is False and "api_key: YOUR_KEY_HERE" not in cfg.read_text()):
        envs = _claude_settings_env()
        if envs.get("ANTHROPIC_BASE_URL") and (envs.get("ANTHROPIC_AUTH_TOKEN") or envs.get("ANTHROPIC_API_KEY")):
            print("  端点：检测到 ~/.claude/settings.json 的 env 块（Claude CLI 网关配置）"
                  "——引擎会原样复用 ANTHROPIC_BASE_URL/AUTH_TOKEN，可不填 engines.helmopc")
        else:
            print("  端点：未配置——编辑 config.yaml engines.helmopc 段填 LLM API key，"
                  "或重跑 helmopc-web init --force --base-url … --api-key …")

    # 3) server_token
    token_file = root / "var" / "server_token"
    if not token_file.exists() or force:
        rotated = token_file.exists()
        token = secrets.token_urlsafe(32)
        token_file.write_text(token + "\n")
        os.chmod(token_file, 0o600)
        if rotated:
            # README 的补端点写法就是 init --force：顺手换了 token 而用户不知——
            # 浏览器里存的旧 token / 脚本里的旧 token 当场失效（2026-12-15 净室实证）
            print("⚠ API token 已轮换——浏览器/脚本里的旧 token 已失效，新值："
                  "cat var/server_token（只改端点不想换 token：直接编辑 config.yaml）")
        else:
            print("✓ API token 已生成（var/server_token；浏览器提示输入时 cat 它）")
    else:
        print("✓ server_token 已存在（跳过）")

    # 4) 可选依赖检测
    print()
    print("可选依赖检测：")
    checks = [
        ("bwrap", "文件系统沙箱（security.sandbox=bwrap 需要）", has_bwrap),
        ("socat", "网络隔离桥（unshare-net 需要）", shutil.which("socat")),
        ("node", "claude CLI / opencode 引擎需要", shutil.which("node")),
        ("claude", "claude CLI 引擎", shutil.which("claude")),
        ("opencode", "opencode 引擎", shutil.which("opencode")),
        ("git", "代码仓任务常用（可选）", shutil.which("git")),
        ("chromium|chrome", "分享/导出 mermaid 服务端预渲染（可选，缺失回退客户端脚本）",
         shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")),
    ]
    for name, desc, found in checks:
        status = "✓" if found else "—（可选）"
        print(f"  {name:16s} {status}  {desc}")
    if not has_bwrap:
        print("  提示：apt install bubblewrap  # 启用文件系统沙箱后 config.yaml sandbox 改 bwrap")

    # 4.1) 技能库
    skills_dir = root / "skills"
    has_skill = any((d / "SKILL.md").exists() for d in skills_dir.iterdir() if d.is_dir()) if skills_dir.exists() else False
    if not has_skill:
        print()
        print("技能库：空（本安装未随带 skill）。角色默认引用的平台技能（doc-export/file-parse 等）"
              "在首次发消息时会按「未挂载」跳过；要装技能：把含 SKILL.md 的目录放进 "
              f"{skills_dir}/ <name>/，会话属性面板补挂即可。")

    # 5) systemd unit 模板
    python = sys.executable
    try:
        user = os.environ.get("USER") or getpass.getuser()
    except Exception:   # noqa: BLE001 — 无登录名的环境（容器/服务账户）回落占位
        user = "user"
    unit = SYSTEMD_TEMPLATE.format(
        user=user,
        workdir=str(root), python=python,
        path=os.environ.get("PATH", "/usr/bin:/bin"),
        home=str(Path.home()), data_root=root)
    unit_file = root / "var" / "helmopc.service"
    unit_file.write_text(unit)
    print(f"\n✓ systemd unit 模板 → {unit_file}")

    # 6) 完成
    marker.write_text("ok\n")
    _print_next_steps(root, has_params=has_params, cfg=cfg)
    return 0


def _print_next_steps(root: Path, *, has_params: bool = False, cfg: Path | None = None) -> None:
    print()
    print("=" * 50)
    print("下一步：")
    if has_params and cfg and cfg.exists() and "api_key: YOUR_KEY_HERE" not in cfg.read_text():
        print("  1. ✓ 端点已写入 config.yaml（要改：编辑 engines.helmopc 段）")
    else:
        print(f"  1. 编辑配置：{cfg or Path(root) / 'config.yaml'}")
        print("     （engines.helmopc 段填 provider/model/base_url/api_key——两种写法的注释就在段内）")
    print(f"  2. 前台测试：HELMOPC_WEBUI_HOME={root} helmopc-web serve")
    print("     浏览器打开 http://127.0.0.1:8792（本机回环 14 天内免 token；"
          "提示输入时 cat var/server_token）")
    print("     首次打开会先让你创建管理员账号（多用户体系，密码≥8 位），之后点「新建任务」即可对话")
    print("     远程访问：server.host 改 0.0.0.0 + 访问用的 IP/域名加进 server.extra_hosts"
          "（否则 403 forbidden host）+ 浏览器输入 token")
    print(f"  3. 生产部署：sudo cp {root}/var/helmopc.service"
          " /etc/systemd/system/")
    print("     sudo systemctl daemon-reload && sudo systemctl enable --now helmopc")
    print("=" * 50)
