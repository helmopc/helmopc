"""主题令牌对比度对赌（LB-002，2026-12-19 夜间视觉走查）：亮色 `--text-dim` 在凹陷底
`--bg3`(slate-100) 上只有 4.34:1，低于 WCAG AA 正文 4.5:1——11–13px 的次级文字（技能卡
时间戳、台账状态列、设置页分区导航、组织页标签…）成片不达标；暗色同名令牌 6.26:1。

本用例直接读 ui/src/index.css 的两个令牌块（:root 暗色 / [data-theme="light"]）算
WCAG 相对亮度对比度，钉住「正文/次级文字 × 三档底色」全部 ≥ 4.5:1。零 token、毫秒级，
不依赖浏览器；真实渲染面的同款断言见 tests/e2e_ui/test_theme_contrast_live.py。

否定路径：`test_ratio_rejects_old_light_dim` 用同一把尺子量旧值 #64748b，必须判不达标
——防止尺子本身坏成「永远通过」。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

CSS = Path(__file__).resolve().parents[1] / "ui" / "src" / "index.css"
AA_NORMAL_TEXT = 4.5
BASES = ("--bg", "--bg2", "--bg3")
TEXTS = ("--text", "--text-dim")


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


def test_ratio_rejects_old_light_dim():
    """否定路径：旧值 #64748b 在 slate-100 上 4.34:1 —— 尺子必须判它不达标。"""
    assert contrast("#64748b", "#f1f5f9") < AA_NORMAL_TEXT
    # 参照：暗色同名令牌本来就是达标的（亮色是离群的那个）
    assert contrast("#9aa1ac", "#1d2027") >= AA_NORMAL_TEXT


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("fg", TEXTS)
@pytest.mark.parametrize("bg", BASES)
def test_text_tokens_meet_aa_on_every_base(themes, theme, fg, bg):
    """正文 / 次级文字 在三档底色上全部 ≥ 4.5:1（11–13px 正文档，无大字豁免）。"""
    t = themes[theme]
    for name in (fg, bg):
        assert name in t, f"{theme} 主题缺令牌 {name}"
    ratio = contrast(t[fg], t[bg])
    assert ratio >= AA_NORMAL_TEXT, f"{theme}: {fg}({t[fg]}) on {bg}({t[bg]}) = {ratio:.2f}:1"


def test_light_dim_token_is_on_the_slate_scale(themes):
    """修法约定：亮色 --text-dim 取 Tailwind slate-600（与画布 slate-50/100/900 同一色阶，
    不引入自定义色）；被改回 slate-500 或其他 off-scale 值时此用例红。"""
    assert themes["light"]["--text-dim"].lower() == "#475569"
