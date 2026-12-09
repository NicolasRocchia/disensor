from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from disensor.commitments import commitments_of
from disensor.gate import Artifact, assess_followups, run_gate

EXAMPLES = Path(__file__).resolve().parents[1] / "spec" / "examples"
PLAN = json.loads((EXAMPLES / "example_1_plan_gate.json").read_text(encoding="utf-8"))
DIFF = json.loads((EXAMPLES / "example_2_diff_gate.json").read_text(encoding="utf-8"))
PLAN_EVENT = PLAN["event"]["event_id"]
PLAN_PATH = f".residue/{PLAN_EVENT}.json"
COMMITMENTS, _ = commitments_of(PLAN, PLAN_PATH)
WHY = "La ronda de diff no pudo saber si el cambio cumple el compromiso: depende de una migracion aparte."


def copy(data: dict) -> dict:
    return json.loads(json.dumps(data))


def row(c, outcome="confirmed", digest=None, cause=None) -> dict:
    out = {"plan_event": c.plan_event, "finding": c.finding,
           "commitment_hash": digest or c.commitment_hash, "outcome": outcome}
    if cause:
        out["cause"] = cause
    return out


def diff_with(rows: list[dict], event_id: str = "5a6b7c8d-1a2b-4c3d-8e5f-6a7b8c9d0e1f") -> dict:
    d = copy(DIFF)
    d["event"]["event_id"] = event_id
    if rows:
        d["plan_followups"] = rows
    unanswered = [{"plan_event": r["plan_event"], "finding": r["finding"]} for r in rows if r["outcome"] == "unanswered"]
    if unanswered:
        d["residue"]["items"].append({
            "id": f"r{len(d['residue']['items']) + 1}", "class": "execution_gap",
            "gap_reason": "commitment_unanswered", "requires_human_attention": True,
            "plan_origin": unanswered, "description": WHY,
        })
    return d


def artifact(data: dict, path: str | None = None) -> Artifact:
    from disensor.rules import validate_artifact

    errors = validate_artifact(data)
    assert errors == [], errors
    return Artifact(path=path or f".residue/{data['event']['event_id']}.json", data=data)


def test_without_plans_and_without_rows_it_does_nothing():
    d = artifact(copy(DIFF))
    f = assess_followups([d], [d])
    assert (f.errors_by_file, f.notes, f.outcomes, f.evaluated) == ({}, [], {}, False)


def test_every_commitment_answered_by_the_witness():
    plan, d = artifact(PLAN, PLAN_PATH), artifact(diff_with([row(c) for c in COMMITMENTS]))
    f = assess_followups([plan, d], [d])
    assert f.errors_by_file == {} and f.evaluated
    assert set(f.outcomes.values()) == {"confirmed"} and len(f.outcomes) == 4


def test_a_commitment_without_a_current_row_is_an_error_of_its_plan():
    plan = artifact(PLAN, PLAN_PATH)
    viejo = "sha256:" + "0" * 64
    d = artifact(diff_with([row(c) for c in COMMITMENTS[:2]] + [row(COMMITMENTS[2], digest=viejo)]))
    f = assess_followups([plan, d], [d])
    assert list(f.errors_by_file) == [PLAN_PATH]
    assert [e.split(" has no row")[0] for e in f.errors_by_file[PLAN_PATH]] == [
        "[G10] commitment h3", "[G10] commitment h4"]
    assert any("answers an earlier text" in n for n in f.notes)


def test_a_row_for_a_pair_that_is_not_a_commitment_of_this_pull_request():
    otro = row(COMMITMENTS[0])
    otro["finding"] = "h9"
    d = artifact(diff_with([row(c) for c in COMMITMENTS] + [otro]))
    f = assess_followups([artifact(PLAN, PLAN_PATH), d], [d])
    assert [e[:60] for e in f.errors_by_file[d.path]] == ["[G10] plan_followups answers h9 of plan 3f2a9c1e, which is n"]


def test_rows_without_a_plan_in_the_pull_request_are_errors_even_without_a_witness():
    d = artifact(diff_with([row(c) for c in COMMITMENTS]))
    f = assess_followups([d], [])
    assert len(f.errors_by_file[d.path]) == 4 and not f.evaluated


def test_between_witnesses_the_negative_answer_wins():
    plan = artifact(PLAN, PLAN_PATH)
    uno = artifact(diff_with([row(c) for c in COMMITMENTS]))
    otro = artifact(diff_with([row(COMMITMENTS[0], "unanswered", cause="not_answered")],
                              event_id="6b7c8d9e-1a2b-4c3d-8e5f-6a7b8c9d0e1f"))
    f = assess_followups([plan, uno, otro], [uno, otro])
    assert f.errors_by_file == {}
    assert f.outcomes[COMMITMENTS[0].pair] == "unanswered"
    assert f.outcomes[COMMITMENTS[1].pair] == "confirmed"


@pytest.mark.parametrize("witnesses", ["none", "plan"])
def test_without_a_diff_witness_it_says_it_did_not_evaluate(witnesses):
    plan = artifact(PLAN, PLAN_PATH)
    f = assess_followups([plan], [] if witnesses == "none" else [plan])
    assert f.errors_by_file == {} and not f.evaluated
    assert f.notes == ["the follow-up of 4 plan commitment(s) was not evaluated: no diff declaration "
                       "witnesses the tree of this pull request"]


def test_a_commitment_without_a_fingerprint_is_an_error_and_not_a_silence():
    plan = copy(PLAN)
    plan["findings"][0]["description"] = "texto " + chr(0xD800)
    d = artifact(diff_with([row(c) for c in COMMITMENTS[1:]]))
    f = assess_followups([Artifact(path=PLAN_PATH, data=plan), d], [d])
    assert [e[:30] for e in f.errors_by_file[PLAN_PATH]] == ["[G10] finding h1 carries text "]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


def write(repo: Path, relpath: str, data) -> None:
    path = repo / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")


def make_pr(tmp_path: Path, **config):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, "disensor.config.json", {"criticality_level": "B", "level_A_enabled": False, **config})
    write(repo, "README.md", "start")
    base = commit(repo, "base")
    git(repo, "checkout", "-q", "-b", "trabajo")
    plan = copy(PLAN)
    plan["event"]["head_commit"] = base
    plan["event"].pop("base_commit", None)
    write(repo, PLAN_PATH, plan)
    write(repo, "b.py", "y = 2\n")
    revisado = commit(repo, "plan y codigo")
    return repo, base, revisado


@pytest.fixture()
def pr(tmp_path: Path):
    return make_pr(tmp_path)


def declare_diff(repo: Path, base: str, revisado: str, rows: list[dict]) -> str:
    d = diff_with(rows)
    d["event"]["head_commit"] = revisado
    d["event"]["base_commit"] = base
    write(repo, f".residue/{d['event']['event_id']}.json", d)
    return commit(repo, "declaracion de diff")


def gate(repo: Path, base: str, head: str, capsys) -> tuple[int, str]:
    code = run_gate(directory=".residue", config_path="disensor.config.json", base=base, head=head,
                    repo_dir=repo, post=False, report=False)
    return code, capsys.readouterr().out


def test_the_gate_passes_and_lists_the_pairs_by_outcome(pr, capsys):
    repo, base, revisado = pr
    head = declare_diff(repo, base, revisado, [row(c) for c in COMMITMENTS])
    code, out = gate(repo, base, head, capsys)
    assert code == 0, out
    assert "Plan follow-up:\n- confirmed: `3f2a9c1e h1`, `3f2a9c1e h2`, `3f2a9c1e h3`, `3f2a9c1e h4`" in out


def test_the_gate_fails_on_an_unanswered_commitment_even_without_posting(pr, capsys):
    repo, base, revisado = pr
    head = declare_diff(repo, base, revisado, [row(c) for c in COMMITMENTS[:3]])
    code, out = gate(repo, base, head, capsys)
    assert code == 1
    assert f"`{PLAN_PATH}`: [G10] commitment h4 has no row with its current fingerprint" in out


def test_a_pull_request_without_plans_shows_no_follow_up(pr, capsys):
    repo, base, revisado = pr
    git(repo, "rm", "-q", PLAN_PATH)
    revisado = commit(repo, "sin plan")
    head = declare_diff(repo, base, revisado, [])
    code, out = gate(repo, base, head, capsys)
    assert code == 0, out
    assert "Plan follow-up" not in out


def test_with_coverage_off_the_follow_up_is_not_evaluated_and_says_so(tmp_path, capsys):
    repo, base, head = make_pr(tmp_path, gate={"required": False})
    code, out = gate(repo, base, head, capsys)
    assert code == 0, out
    assert "the follow-up of 4 plan commitment(s) was not evaluated" in out


@pytest.mark.parametrize("answered, covered", [(4, 1), (3, 0)])
def test_the_branch_judges_each_merge_by_g10_as_the_gate_did(pr, answered, covered):
    from disensor.branch import branch_coverage

    repo, base, revisado = pr
    declare_diff(repo, base, revisado, [row(c) for c in COMMITMENTS[:answered]])
    git(repo, "checkout", "-q", "main")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "merge", "-q", "--no-ff", "-m", "merge", "trabajo")
    c = branch_coverage("main", ".residue", "disensor.config.json", repo)
    assert c.error is None
    assert (c.merges, c.covered) == (1, covered)
    if not covered:
        assert "[G10] commitment h4 has no row" in c.uncovered[0]["reason"]
