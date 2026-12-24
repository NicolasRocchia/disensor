"""The batched reads of the report (#195) answer what the plain git calls answer.

The session exists to save processes and for nothing else, so every test here
compares it with the calls it replaces, on real repositories.
"""
from __future__ import annotations

import collections
import contextlib

import pytest

from disensor import gate, gitctx
from test_branch import Repo, coverage_of, repo  # noqa: F401


def outcome(call):
    try:
        return "ok", call()
    except gitctx.GitError as exc:
        return "error", str(exc)


@pytest.fixture
def spawned(monkeypatch):
    seen = collections.Counter()
    original = gitctx.run_git

    def counted(args, cwd, **kw):
        seen[next(a for a in args if not a.startswith("-") and "=" not in a)] += 1
        return original(args, cwd, **kw)

    monkeypatch.setattr(gitctx, "run_git", counted)
    return seen


@pytest.fixture
def history(tmp_path):
    r = Repo(tmp_path / "h")
    r.write("a.txt", "uno")
    r.write("dir/b.json", "{}")
    r.write("dir/sub/c.json", "[]")
    r.write("ñandú 1.txt", "x")
    first = r.commit("first")
    r.git("switch", "-q", "-c", "side")
    r.write("s.txt")
    side = r.commit("side")
    r.git("switch", "-q", "main")
    r.write("m.txt")
    main = r.commit("main")
    r.git("switch", "-q", "-c", "p")
    r.git("merge", "-q", "--no-ff", "-m", "p", side)
    p = r.git("rev-parse", "HEAD")
    r.git("switch", "-q", "-c", "q", side)
    r.git("merge", "-q", "--no-ff", "-m", "q", main)
    q = r.git("rev-parse", "HEAD")
    orphan = r.git("commit-tree", "-m", "orphan", r.git("rev-parse", f"{first}^{{tree}}"))
    r.git("tag", "orphan", orphan)
    r.git("switch", "-q", "main")
    r.git("update-index", "--add", "--cacheinfo", f"160000,{first},dir/link")
    r.git("commit", "-q", "-m", "gitlink")
    tip = r.git("rev-parse", "HEAD")
    return r, {
        "first": first, "side": side, "main": main, "p": p, "q": q, "orphan": orphan, "tip": tip,
        "blob": r.git("rev-parse", f"{tip}:a.txt"),
    }


def reads(path, c):
    tip, missing = c["tip"], "0" * 40
    calls = {}
    for name in ("a.txt", "dir/b.json", "ñandú 1.txt", "nope", "dir", "dir/link", "a.txt\n", "a.txt/x"):
        calls[f"show {name!r}"] = lambda name=name: gitctx.show_text(tip, name, path)
    calls["show by ref"] = lambda: gitctx.show_text("main", "a.txt", path)
    calls["show at a missing commit"] = lambda: gitctx.show_text(missing, "a.txt", path)
    for name in ("a.txt", "dir", "dir/sub/c.json", "dir/link", "nope", "a.txt/x", "dir/", "./a.txt", "", "dir//b.json"):
        calls[f"entry {name!r}"] = lambda name=name: gitctx.tree_entry(tip, name, path)
        calls[f"exists {name!r}"] = lambda name=name: gitctx.path_exists(tip, name, path)
    calls["entry at a missing commit"] = lambda: gitctx.tree_entry(missing, "a.txt", path)
    for name in ("dir", "a.txt", "nope", "dir/sub"):
        calls[f"files {name!r}"] = lambda name=name: gitctx.tree_files(tip, name, path)
    calls["files at a missing commit"] = lambda: gitctx.tree_files(missing, "dir", path)
    pairs = [("first", "tip"), ("tip", "first"), ("tip", "tip"), ("side", "tip"), ("side", "p"), ("orphan", "tip")]
    for a, b in pairs:
        calls[f"ancestor {a} {b}"] = lambda a=a, b=b: gitctx.is_ancestor(c[a], c[b], path)
    calls["ancestor by ref"] = lambda: gitctx.is_ancestor("main", tip, path)
    calls["ancestor of a missing commit"] = lambda: gitctx.is_ancestor(missing, tip, path)
    for a, b in [("main", "side"), ("first", "tip"), ("p", "q"), ("orphan", "tip"), ("tip", "tip")]:
        calls[f"merge base {a} {b}"] = lambda a=a, b=b: gitctx.merge_base(c[a], c[b], path)
    for declared in (tip, tip[:7], c["blob"], missing, "main"):
        calls[f"declared {declared}"] = lambda declared=declared: gitctx.resolve_declared_commit(declared, path)
    return calls


def test_every_read_answers_the_same_inside_a_session(history, spawned):
    r, commits = history
    calls = reads(r.path, commits)
    plain = {name: outcome(call) for name, call in calls.items()}
    processes_plain = sum(spawned.values())
    spawned.clear()
    with gitctx.reading_session(r.path):
        batched = {name: outcome(call) for name, call in calls.items()}
    assert batched == plain
    assert plain["merge base p q"][0] == "error" and "2 merge bases" in plain["merge base p q"][1]
    assert plain["entry 'dir/link'"] == ("ok", ("160000", "commit", commits["first"]))
    assert sum(spawned.values()) < processes_plain / 2, "the session answered almost nothing itself"


def test_the_session_closes_and_the_plain_calls_come_back(history, spawned):
    r, commits = history
    with gitctx.reading_session(r.path):
        with gitctx.reading_session(r.path):
            assert gitctx.show_text(commits["tip"], "a.txt", r.path) == "uno"
        assert gitctx._session is not None, "the inner block closed the session of the outer one"
        assert not spawned
    assert gitctx._session is None
    assert gitctx.show_text(commits["tip"], "a.txt", r.path) == "uno"
    assert spawned["show"] == 1


def test_another_repository_is_never_answered_by_the_session(history, tmp_path, spawned):
    r, commits = history
    other = Repo(tmp_path / "other")
    other.write("a.txt", "otro")
    tip = other.commit("only")
    with gitctx.reading_session(r.path):
        assert gitctx.show_text(tip, "a.txt", other.path) == "otro"
        assert spawned["show"] == 1


def test_a_batch_that_breaks_falls_back_to_the_plain_call(history, monkeypatch, spawned):
    r, commits = history

    def broken(self, name):
        raise gitctx._BatchUnusable("broken on purpose")

    monkeypatch.setattr(gitctx._Batch, "ask", broken)
    with gitctx.reading_session(r.path):
        assert gitctx.show_text(commits["tip"], "a.txt", r.path) == "uno"
        assert gitctx.tree_entry(commits["tip"], "dir/link", r.path) == ("160000", "commit", commits["first"])
    assert spawned["show"] == 1 and spawned["ls-tree"] == 1


def test_a_history_over_the_limit_is_left_to_git(history, monkeypatch, spawned):
    r, commits = history
    monkeypatch.setattr(gitctx, "GRAPH_LIMIT", 2)
    with gitctx.reading_session(r.path):
        assert gitctx.is_ancestor(commits["first"], commits["tip"], r.path)
        assert gitctx.merge_base(commits["main"], commits["side"], r.path) == commits["first"]
    assert spawned["merge-base"] == 2


def three_merges(repo):  # noqa: F811
    repo.write(".residue/.gitkeep", "")
    repo.commit("evidence directory")
    repo.branch_merge("uno", "Merge uno", files={"src/a.py": "a"}, declare="full")
    repo.branch_merge("dos", "Merge dos", files={"src/b.py": "b"}, declare="short")
    repo.branch_merge("tres", "Merge tres", files={"src/c.py": "c"})


def test_the_coverage_is_the_same_and_reads_no_object_in_a_process_of_its_own(repo, monkeypatch, spawned):  # noqa: F811
    three_merges(repo)
    batched = coverage_of(repo)
    processes = collections.Counter(spawned)
    assert batched.error is None and batched.merges == 3 and batched.covered == 2
    for command in ("show", "merge-base"):
        assert not processes[command], f"the coverage still runs git {command} {processes[command]} time(s)"
    monkeypatch.setattr(gitctx, "reading_session", lambda cwd: contextlib.nullcontext())
    assert coverage_of(repo) == batched


def test_the_verdict_never_runs_inside_a_session(repo, monkeypatch):  # noqa: F811
    repo.write(".residue/.gitkeep", "")
    base = repo.commit("evidence directory")
    repo.git("switch", "-q", "-c", "pr")
    repo.write("src/a.py", "a")
    code = repo.commit("code")
    repo.artifact(code)
    head = repo.commit("declaration")
    original = gitctx.run_git
    reported = []

    def outside(args, cwd, **kw):
        assert gitctx._session is None or reported, f"git {' '.join(args)} ran inside a session before the verdict"
        return original(args, cwd, **kw)

    def report_stub(*args, **kw):
        reported.append(gitctx._session)
        return "[gate] report: stub"

    monkeypatch.setattr(gitctx, "run_git", outside)
    monkeypatch.setattr(gate, "after_gate", report_stub)
    assert gate.run_gate(".residue", "disensor.config.json", base, head, repo_dir=repo.path, post=False) == 0
    assert reported == [None]
