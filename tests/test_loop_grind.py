"""v0.7 死磕三件套单测：完工自检关卡 / 策略轮换注入 / 反思检查点。"""
from __future__ import annotations

import tests.helpers as H
from helmopc.core.loop import AgentCore, LoopSettings
from helmopc.core.session import SessionManager


def _core(tmp_path, rounds, **settings_kw):
    provider = H.ScriptedProvider(rounds)
    session = SessionManager.create(tmp_path, home=tmp_path)
    core = AgentCore(provider=provider, tools={"Echo": H.EchoTool()},
                     session=session, cwd=tmp_path,
                     settings=LoopSettings(max_turns=30, **settings_kw))
    return core, session


def _events(session, needle: str) -> int:
    n = 0
    for ev in session.transcript.read_events():
        content = str(ev.get("content") or "")
        if needle in content or needle in str(ev):
            n += 1
    return n


async def test_grind_gate_nudges_on_missing_artifact(tmp_path):
    """死磕模式：宣称完成但产物缺失 → 注入续战提示，最多 GRIND_MAX_NUDGES 次。"""
    claim = "完成：已生成 /app/out.step（8 轮工具铺垫后宣称）"
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)]
    rounds += [H.text_round(claim)] * 5      # 每次自检不过 → 再宣称
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("生成 /app/out.step 后结束")
    assert summary.subtype == "success"
    # v0.7.1：8 次续战注入（上限 8）
    assert _events(session, "完工自检") == 8  # v0.7.1：上限 3→8


async def test_grind_off_by_default(tmp_path):
    """默认不开 grind：纯文本直接收工，零自检事件（聊天体验不受影响）。"""
    rounds = [H.tool_round("tu_1", "Echo", {}), H.text_round("答完了 /app/x.py")]
    core, session = _core(tmp_path, rounds)
    summary = await core.run_turn("做 /app/x.py")
    assert summary.subtype == "success"
    assert _events(session, "完工自检") == 0


async def test_grind_gate_passes_when_artifact_exists(tmp_path):
    """产物真实存在：走「逐条自查」软关卡（仍注入一次自检确认）。"""
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("print(1)")
    rounds = [H.tool_round(f"tu_{i}", "Echo", {}) for i in range(7)]
    rounds += [H.text_round("done，产出 /app/x.py")] * 4
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("写 /app/x.py")
    # 产物真实存在（cwd/app/x.py 命中相对映射）→ 只走软自查，绝不误报缺失
    assert summary.subtype == "success"
    assert _events(session, "完工自检未通过") == 0
    assert _events(session, "完工自检") >= 1


async def test_grind_gate_ignores_venv_paths_and_punctuated_names(tmp_path):
    """产物路径核对的两类误判（2026-12-13 量化实跑）：

    - "/x/.venv/lib/a.py" 被 alternation 截成 "/x/.v"（永远不存在）→ 交付齐全也被判「未通过」；
    - "A / b.md"、"甲 / 乙.md" 里的斜杠被拼成 "/b.md" → 同样误判。
    真正的交付（含根目录文件、引号里的绝对路径）照常核对。
    """
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "report.md").write_text("ok")
    (tmp_path / "out.step").write_text("ok")
    engine_src = tmp_path / "x" / ".venv" / "lib" / "loop.py"      # 真实存在的绝对路径：引用它不该被判缺失
    engine_src.parent.mkdir(parents=True)
    engine_src.write_text("")
    text = (f"完成。研报在 artifacts/report.md；根产物 /out.step 也在。"
            f"另外我查过 {engine_src}，"
            "对比了 A / b.md 与 甲 / 乙.md 的说法，字节码 __pycache__/x.pyc 不算交付物。")
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)] + [H.text_round(text)] * 4
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("写 artifacts/report.md 与 /out.step 后结束")
    assert summary.subtype == "success"
    assert _events(session, "完工自检未通过") == 0, "标点与 .venv 路径不该被判成缺失产物"
    assert _events(session, "完工自检") >= 1, "产物存在仍走软自查"


async def test_grind_gate_still_flags_quoted_root_file(tmp_path):
    """引号里的根目录绝对路径仍是交付物：不存在照常拦截。"""
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)]
    rounds += [H.text_round("已产出 `/deliver.step`")] * 3
    core, session = _core(tmp_path, rounds, grind=True)
    await core.run_turn("生成 `/deliver.step` 后结束")
    assert _events(session, "完工自检未通过") >= 1


async def test_grind_gate_accepts_after_one_evidence_list(tmp_path):
    """产物齐全、每次自检后都动手验证：第 4 次（证据清单）之后就放行，不再续战到 8 次。"""
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("print(1)")
    rounds = [H.tool_round(f"tu_{i}", "Echo", {}) for i in range(7)]
    for k in range(8):  # 每次被续战后都先动手再收尾（不是口头重申）
        rounds += [H.tool_round(f"v{k}", "Echo", {"msg": "verify"}), H.text_round("done，产出 /app/x.py")]
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("写 /app/x.py")
    assert summary.subtype == "success"
    assert _events(session, "完工自检") == 4, "自查 → 动手验证 ×2 → 证据清单，然后放行"
    assert _events(session, "完工自检未通过") == 0


# ------------------------------------------------- 写法不同的同名文件（2026-12-15 实跑暴露）
async def test_grind_gate_resolves_bare_name_anywhere_in_workspace(tmp_path):
    """按裸文件名提到自己写在子目录里的脚本，不算产物缺失。

    2026-12-15 实跑：ma-signal-warmup 研报齐全、门禁五道全过，收尾写了「独立复核脚本
    review_check.py」——文件在 work/review_check.py。自检在工作区根下找不到就判缺失；下一轮
    它解释原因时又写出同一个名字，再判缺失……被咬到 101 轮撞顶。
    """
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "review_check.py").write_text("print(1)")
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "report.md").write_text("ok")
    text = "独立复核脚本 review_check.py 已跑过；研报在 artifacts/report.md。"
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)] + [H.text_round(text)] * 4
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("写 artifacts/report.md")
    assert summary.subtype == "success"
    assert _events(session, "完工自检未通过") == 0, "子目录里有同名文件就不该判缺失"
    assert _events(session, "完工自检") >= 1, "产物存在仍走软自查"


async def test_grind_gate_resolves_miswritten_relative_path(tmp_path):
    """目录写错但工作区里有同名文件（写成 reports/report.md，实际在 artifacts/）：交付物在，
    不判缺失——自检是启发式，宁可放过写法差异，也不把交付齐全的任务咬进循环。"""
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "report.md").write_text("ok")
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)] \
        + [H.text_round("研报已写到 reports/report.md。")] * 4
    core, session = _core(tmp_path, rounds, grind=True)
    summary = await core.run_turn("写一份研报")
    assert summary.subtype == "success"
    assert _events(session, "完工自检未通过") == 0


async def test_grind_gate_still_flags_name_absent_from_workspace(tmp_path):
    """反向：工作区任何位置都没有同名文件 → 照常判缺失（兜底不能把真缺失放过）。"""
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)] \
        + [H.text_round("已产出 ghost_deliverable.step")] * 3
    core, session = _core(tmp_path, rounds, grind=True)
    await core.run_turn("生成 ghost_deliverable.step 后结束")
    assert _events(session, "完工自检未通过") >= 1


async def test_grind_gate_ignores_dependency_dirs_for_same_name(tmp_path):
    """同名文件只出现在依赖目录（node_modules / .venv / .git）里不算交付物——那是别人的文件。"""
    for d in ("node_modules/pkg", ".venv/lib", ".git/objects"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "bundle.js").write_text("")
    rounds = [H.tool_round(f"tu_{i}", "Echo", {"msg": str(i)}) for i in range(7)] \
        + [H.text_round("已产出 bundle.js")] * 3
    core, session = _core(tmp_path, rounds, grind=True)
    await core.run_turn("生成 bundle.js 后结束")
    assert _events(session, "完工自检未通过") >= 1


def test_workspace_basenames_prunes_dependency_dirs(tmp_path):
    from helmopc.core.loop import _workspace_basenames
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "keep.py").write_text("")
    (tmp_path / "node_modules" / "p").mkdir(parents=True)
    (tmp_path / "node_modules" / "p" / "drop.js").write_text("")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("")
    assert _workspace_basenames(tmp_path) == {"keep.py"}


async def test_reflection_checkpoint_fires(tmp_path):
    """反思检查点：每 reflect_every 轮注入总结提示。"""
    rounds = [H.tool_round(f"tu_{i}", "Echo", {}) for i in range(5)]
    rounds += [H.text_round("ok")]
    core, session = _core(tmp_path, rounds, reflect_every=2)
    await core.run_turn("干活")
    assert _events(session, "反思检查点") >= 2   # 第 2、4 轮各一次


async def test_strategy_rotation_on_loop_break(tmp_path):
    """LoopGuard 硬打断 → 注入换思路清单。"""
    same = H.tool_round("tu_x", "Echo", {"msg": "same"})
    rounds = [same] * 8 + [H.text_round("fin")]
    core, session = _core(tmp_path, rounds)
    await core.run_turn("循环任务")
    assert _events(session, "换思路清单") >= 1
