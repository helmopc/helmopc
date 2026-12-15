"""WebFetch 补强（rigor）：此前 test_tools_search 只覆盖主路径 + 无 trafilatura 兜底 + 非 200/网络错/截断
（2026-12-15 变异探针：24 个变异体杀 11 个，存活 13）。逐条对赌存活点：
- 参数守卫的三种缺参形态（空串 / None / 非字符串）都报「缺少必填参数 url」而不是走到协议前缀检查
- HTML 判定是 content-type **或** 正文以 < 开头：json 头 + html 体要走抽取；html 头 + 非 < 开头体也要走抽取；
  纯文本/json 原样返回（含 `<` 字符也不抽取）
- trafilatura 主抽取：调用参数（include_comments=False / include_tables=True）、空白结果回退、抛异常回退
- stdlib 兜底提取器：head/script/style/svg 剥除、嵌套 skip 深度、块级标签首尾换行、行内标签不加换行、
  实体解码、连续空行压一层
- 空正文（纯空白 / 只有 script）→ ToolError；超时与 UA 常量透传
"""
from __future__ import annotations

import types

import pytest

import loadn.tools.webfetch as webfetch_mod
from loadn.constants import WEBFETCH_MAX_CHARS, WEBFETCH_TIMEOUT_S
from loadn.tools.base import ToolContext, ToolError
from loadn.tools.webfetch import WebFetchTool, _extract_fallback


@pytest.fixture
def ctx(tmp_path):
    return ToolContext(cwd=tmp_path)


def _serve(monkeypatch, body: str, ctype: str = "text/html", status: int = 200):
    calls: list[dict] = []

    class _Resp:
        status_code = status
        text = body
        headers = {"content-type": ctype}

    class _Client:
        def __init__(self, **kw):
            self.kw = kw

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url):
            calls.append({"url": url, **self.kw})
            return _Resp()

    monkeypatch.setattr(webfetch_mod, "httpx", types.SimpleNamespace(
        AsyncClient=lambda **kw: _Client(**kw), HTTPError=RuntimeError))
    return calls


# ---------- 参数守卫 ----------

@pytest.mark.parametrize("url", ["", None, 123, ["https://x"]])
async def test_missing_or_non_string_url_reports_missing_param(ctx, monkeypatch, url):
    """原守卫 `not url or not isinstance(url, str)`：非空非字符串（如 123）也必须报缺参，
    不能放行到 startswith 再炸 AttributeError / 报成协议前缀错。"""
    calls = _serve(monkeypatch, "<p>x</p>")
    with pytest.raises(ToolError, match="缺少必填参数 url"):
        await WebFetchTool().execute({"url": url}, ctx)
    assert calls == []                                            # 缺参不发请求


@pytest.mark.parametrize("url", ["ftp://x", "https:/oops", "javascript:alert(1)"])
async def test_non_http_scheme_rejected_before_request(ctx, monkeypatch, url):
    calls = _serve(monkeypatch, "<p>x</p>")
    with pytest.raises(ToolError, match="需以 http:// 或 https:// 开头"):
        await WebFetchTool().execute({"url": url}, ctx)
    assert calls == []


async def test_timeout_and_ua_constants_pass_through(ctx, monkeypatch):
    calls = _serve(monkeypatch, "plain", ctype="text/plain")
    await WebFetchTool().execute({"url": "https://ex.com/"}, ctx)
    assert calls[0]["timeout"] == WEBFETCH_TIMEOUT_S
    assert calls[0]["follow_redirects"] is True and "Mozilla/5.0" in calls[0]["headers"]["User-Agent"]


# ---------- HTML 判定：content-type 或 正文以 < 开头 ----------

async def test_json_content_type_with_html_body_is_extracted(ctx, monkeypatch):
    monkeypatch.setattr(webfetch_mod, "trafilatura", None)
    _serve(monkeypatch, "<p>甲段落</p><script>evil()</script>", ctype="application/json")
    out = await WebFetchTool().execute({"url": "https://ex.com/a"}, ctx)
    assert out == "甲段落"                                       # 按 html 抽取：标签与 script 都没了


async def test_html_content_type_with_non_lt_body_is_extracted(ctx, monkeypatch):
    monkeypatch.setattr(webfetch_mod, "trafilatura", None)
    _serve(monkeypatch, "甲 乙 <b>丙</b> 丁", ctype="text/html; charset=utf-8")
    out = await WebFetchTool().execute({"url": "https://ex.com/b"}, ctx)
    assert out == "甲 乙 丙 丁"                                   # 标签剥掉，而不是原样返回


@pytest.mark.parametrize("ctype", ["text/plain", "application/json", ""])
async def test_non_html_body_returned_verbatim(ctx, monkeypatch, ctype):
    monkeypatch.setattr(webfetch_mod, "trafilatura", None)
    body = 'a < b && c\n{"k": "<p>不是标签</p>"}'
    _serve(monkeypatch, body, ctype=ctype)
    out = await WebFetchTool().execute({"url": "https://ex.com/c"}, ctx)
    assert out == body                                           # 不以 < 开头 → 原样


# ---------- trafilatura 主抽取 ----------

def _fake_trafilatura(result=None, raise_exc=None):
    seen: list[dict] = []

    def extract(html, **kw):
        seen.append({"html": html, **kw})
        if raise_exc is not None:
            raise raise_exc
        return result
    return types.SimpleNamespace(extract=extract), seen


async def test_trafilatura_main_extract_called_with_documented_flags(ctx, monkeypatch):
    fake, seen = _fake_trafilatura(result="MAIN-CONTENT")
    monkeypatch.setattr(webfetch_mod, "trafilatura", fake)
    html = "<html><body><p>ignored</p></body></html>"
    _serve(monkeypatch, html)
    out = await WebFetchTool().execute({"url": "https://ex.com/d"}, ctx)
    assert out == "MAIN-CONTENT"
    assert seen == [{"html": html, "include_comments": False, "include_tables": True}]


@pytest.mark.parametrize("fake_result", [None, "", "   \n\t"])
async def test_blank_trafilatura_result_falls_back_to_parser(ctx, monkeypatch, fake_result):
    """原 `if extracted and extracted.strip()`：空白结果不能当正文返回（否则下游报「无可见正文」）。"""
    fake, _ = _fake_trafilatura(result=fake_result)
    monkeypatch.setattr(webfetch_mod, "trafilatura", fake)
    _serve(monkeypatch, "<html><body><p>兜底正文</p></body></html>")
    out = await WebFetchTool().execute({"url": "https://ex.com/e"}, ctx)
    assert out == "兜底正文"


async def test_trafilatura_exception_falls_back_to_parser(ctx, monkeypatch):
    fake, _ = _fake_trafilatura(raise_exc=RuntimeError("lxml boom"))
    monkeypatch.setattr(webfetch_mod, "trafilatura", fake)
    _serve(monkeypatch, "<html><body><p>异常后兜底</p></body></html>")
    out = await WebFetchTool().execute({"url": "https://ex.com/f"}, ctx)
    assert out == "异常后兜底"


# ---------- 空正文 ----------

@pytest.mark.parametrize("body,ctype", [("   \n", "text/plain"), ("<script>x()</script>", "text/html")])
async def test_blank_visible_text_is_toolerror(ctx, monkeypatch, body, ctype):
    monkeypatch.setattr(webfetch_mod, "trafilatura", None)
    _serve(monkeypatch, body, ctype=ctype)
    with pytest.raises(ToolError, match="页面无可见正文"):
        await WebFetchTool().execute({"url": "https://ex.com/g"}, ctx)


async def test_long_text_clipped_to_constant(ctx, monkeypatch):
    monkeypatch.setattr(webfetch_mod, "trafilatura", None)
    _serve(monkeypatch, "x" * (WEBFETCH_MAX_CHARS + 500), ctype="text/plain")
    out = await WebFetchTool().execute({"url": "https://ex.com/h"}, ctx)
    assert out.startswith("x" * 100) and len(out) < WEBFETCH_MAX_CHARS + 500


# ---------- stdlib 兜底提取器细节 ----------

def test_fallback_strips_head_style_svg_and_nested_skip():
    html = ("<html><head><title>标题不进正文</title><meta charset='utf-8'></head>"
            "<body><style>.x{color:red}</style><svg><text>图形字</text></svg>"
            "<template><style>嵌套跳过</style>y()</template>"
            "<p>正文甲</p></body></html>")
    out = _extract_fallback(html)
    assert out == "正文甲"
    for leak in ("标题不进正文", "color:red", "图形字", "嵌套跳过", "y()"):
        assert leak not in out


def test_fallback_unclosed_skip_region_stays_skipped_till_end():
    assert _extract_fallback("<p>前</p><script>never ends <p>也不算正文</p>") == "前"


def test_fallback_block_tags_break_lines_inline_tags_do_not():
    assert _extract_fallback("<p>甲</p><p>乙</p>") == "甲\n\n乙"           # 相邻块级之间恰好一个空行
    assert _extract_fallback("<div>甲</div>乙") == "甲\n乙"                # 结束标签也换行
    assert _extract_fallback("<ul><li>a<li>b</ul>") == "a\nb"             # 省略 li 结束标签
    assert _extract_fallback("<span>甲</span><span>乙</span>") == "甲乙"   # 行内标签不换行
    assert _extract_fallback("<h1>题</h1><br>后") == "题\n\n后"


def test_fallback_decodes_entities_and_collapses_blank_lines():
    assert _extract_fallback("<p>a &amp; b &lt;tag&gt; &#20013;</p>") == "a & b <tag> 中"
    assert _extract_fallback("<p>甲</p><div></div><p>乙</p>") == "甲\n\n乙"   # 多个空行只留一层
    assert _extract_fallback("\n\n  <p>  丙  </p>  \n\n") == "丙"


def test_fallback_unclosed_skip_region_stays_skipped_till_end():
    assert _extract_fallback("<p>前</p><script>never ends <p>也不算正文</p>") == "前"
