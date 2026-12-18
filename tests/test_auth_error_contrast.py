"""登录门/首装向导错误提示对比度对赌（LB-015，2026-12-19 夜间视觉走查）：
TokenGate 的错误提示红字内联写死 #e5484d（暗色 --danger 的值），亮色主题压面板底
--panel/--bg2 纯白只有 3.91:1，14px 正文低于 WCAG AA 4.5:1；暗色同名值 4.54:1 达标。

修法：改走令牌 var(--danger)——亮色档 index.css 已是 #dc2626（白底 4.83:1），暗色档
不动。本用例直接读 index.css 两个令牌块（:root 暗色 / [data-theme="light"]）算 WCAG
相对亮度对比度，并钉住 TokenGate 错误提示不得再写死 hex（写死 = 跟随不了主题）。
零 token、毫秒级、不依赖浏览器；写法同 tests/test_theme_contrast.py（LB-002）。

否定路径：`test_ratio_rejects_old_hardcoded_red` 用同一把尺子量旧值 #e5484d，在亮色
面板底上必须判不达标——防止尺子本身坏成「永远通过」。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

UI_SRC = Path(__file__).resolve().parents[1] / "ui" / "src"
CSS = UI_SRC / "index.css"
GATE = UI_SRC / "components" / "TokenGate.tsx"
AA_NORMAL_TEXT = 4.5
OLD_HARD_CODED_RED = "#e5484d"


def _lum(hex_color: str) -> float:
    """WCAG 相对亮度（sRGB 8 位 hex）。"""
    h = hex_color.lstrip("#")
    assert len(h) == 6, f"只支持 6 位 hex：{hex_color!r}"
    vals = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in vals]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg: str, bg: str) -> float:
    """WCAG 对比度（1..21）。"""
    a, b = _lum(fg), _lum(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _token_block(selector_regex: str) -> dict[str, str]:
    """取 `selector { --k: v; ... }` 块里的自定义属性（值到分号为止，去掉行内注释）。"""
    src = CSS.read_text(encoding="utf-8")
    m = re.search(selector_regex + r"\s*\{", src)
    assert m, f"index.css 里找不到 {selector_regex!r}"
    body, depth, i = [], 1, m.end()
    while i < len(src) and depth:
        ch = src[i]
        depth += (ch == "{") - (ch == "}")
        if depth:
            body.append(ch)
        i += 1
    text = re.sub(r"/\*.*?\*/", "", "".join(body), flags=re.S)
    tokens = {}
    for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", text):
        v = v.strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            tokens[k] = v
    return tokens


@pytest.fixture(scope="module")
def themes() -> dict[str, dict[str, str]]:
    return {"dark": _token_block(r":root"),
            "light": _token_block(r'\[data-theme="light"\]')}


def test_ratio_rejects_old_hardcoded_red(themes):
    """否定路径：旧写死值 #e5484d 在亮色面板底（纯白）上 3.91:1——尺子必须判它不达标。"""
    light = themes["light"]
    assert contrast(OLD_HARD_CODED_RED, light["--bg2"]) < AA_NORMAL_TEXT
    # 参照：同一个值在暗色面板底上本来就是达标的（亮色是离群的那个）
    assert contrast(OLD_HARD_CODED_RED, themes["dark"]["--bg2"]) >= AA_NORMAL_TEXT


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("base", ["--bg2", "--bg"])   # 登录门卡片底 --panel=--bg2；--bg 为画布兜底
def test_danger_token_meets_aa_on_gate_base(themes, theme, base):
    """--danger 令牌（错误提示改走它之后）在登录门底色上 ≥ 4.5:1（14px 正文，无大字豁免）。"""
    t = themes[theme]
    for name in ("--danger", base):
        assert name in t, f"{theme} 主题缺令牌 {name}"
    ratio = contrast(t["--danger"], t[base])
    assert ratio >= AA_NORMAL_TEXT, f"{theme}: --danger({t['--danger']}) on {base}({t[base]}) = {ratio:.2f}:1"


def test_light_danger_token_is_on_the_tailwind_scale(themes):
    """修法约定：亮色 --danger 取 Tailwind red-600（白底 4.83:1）；被改回 #e5484d 或其他
    off-scale 值时此用例红。"""
    assert themes["light"]["--danger"].lower() == "#dc2626"


def test_gate_error_text_follows_danger_token():
    """判定门：登录门/首装向导的错误提示必须走 var(--danger)，不得再写死 #e5484d
    （写死 = 亮色主题跟随不了 --danger 亮色档，LB-015 原样复发）。"""
    src = GATE.read_text(encoding="utf-8")
    code = re.sub(r"\{?/\*.*?\*/\}?", "", src, flags=re.S)   # 注释里提及旧值不算
    assert OLD_HARD_CODED_RED.lower() not in code.lower(), "TokenGate 仍有写死的暗色红 #e5484d"
    m = re.search(r"\{err \? <div style=\{\{\s*color:\s*'([^']+)'", code)
    assert m, "TokenGate 里找不到错误提示 <div>（结构变了请同步本用例）"
    assert m.group(1) == "var(--danger)", f"错误提示色是 {m.group(1)!r}，应为 'var(--danger)'"
