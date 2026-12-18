"""release build 脏树门禁（KNOWN-ISSUES「绕过中」条根治，2026-12-14）。

此前 `git status --porcelain` 全量判，未跟踪目录也算脏——本机工作树里他人留下
的未跟踪目录直接拒发（v0.7.83 发版实证，绕过=stash -u）。build 内容来自
`git archive <tag>`，未跟踪文件本就不进产物 → 门禁只看已跟踪文件的改动。
"""
from __future__ import annotations

import subprocess

import pytest

from helmopc_webui import ops

pytestmark = [pytest.mark.coverage("ops.release-gate")]


class _ReachedArchive(Exception):
    """假 subprocess 走到 git archive = 已过门禁（后续构建步骤不在本测试范围）。"""


def _mk_repo(tmp_path) -> None:
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (tmp_path / "a.txt").write_text("1\n")
    git("add", "a.txt")
    git("commit", "-q", "-m", "init")
    git("tag", "v0.0.1")


def _fake_run(calls: list, status_stdout: str):
    def run(argv, *a, **kw):
        calls.append(list(argv))
        if argv[:3] == ["git", "tag", "-l"]:
            return subprocess.CompletedProcess(argv, 0, stdout="v0.0.1\n", stderr="")
        if argv[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(argv, 0, stdout=status_stdout, stderr="")
        if argv[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(argv, 0, stdout="deadbeef\n", stderr="")
        raise _ReachedArchive(argv)
    return run


def test_untracked_dir_does_not_block_build(tmp_path, monkeypatch):
    _mk_repo(tmp_path)
    junk = tmp_path / "scratch-left-by-other-session"
    junk.mkdir()
    (junk / "x.bin").write_bytes(b"\0" * 10)
    calls: list = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ops.subprocess, "run", _fake_run(calls, ""))
    with pytest.raises(_ReachedArchive):
        ops.cmd_release_build("v0.0.1")            # 过门禁，停在 git archive
    status_calls = [c for c in calls if c[:2] == ["git", "status"]]
    assert status_calls and "--untracked-files=no" in status_calls[0]
    assert any(c[:2] == ["git", "rev-parse"] for c in calls)   # 门禁之后才取 sha


def test_tracked_modification_still_blocks(tmp_path, monkeypatch, capsys):
    _mk_repo(tmp_path)
    (tmp_path / "a.txt").write_text("2\n")
    calls: list = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ops.subprocess, "run", _fake_run(calls, " M a.txt\n"))
    assert ops.cmd_release_build("v0.0.1") == ops.EXIT_PRECONDITION
    err = capsys.readouterr().err
    assert "a.txt" in err and "已跟踪文件" in err
    assert not any(c[:2] == ["git", "rev-parse"] for c in calls)


def test_real_git_status_flag_semantics(tmp_path):
    """真调 git：未跟踪目录在 --untracked-files=no 下不可见；改已跟踪文件可见。"""
    _mk_repo(tmp_path)
    (tmp_path / "junk").mkdir()
    (tmp_path / "junk" / "y").write_text("y")
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                         cwd=tmp_path, capture_output=True, text=True).stdout
    assert out.strip() == ""
    (tmp_path / "a.txt").write_text("2\n")
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                         cwd=tmp_path, capture_output=True, text=True).stdout
    assert "a.txt" in out
