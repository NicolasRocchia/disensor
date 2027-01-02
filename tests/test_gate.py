"""Gate tests over real git repositories.

Every case that says "(used to pass)" is a bypass that was reproduced by hand
against 0.3.0 before being written down here: a PR merging code that no
declaration had reviewed, and the check was green.

The gate is the piece that decides whether a merge is allowed, so it is tested
against real repositories with real ranges. Faking git here would test the mock.
"""
from __future__ import annotations

import http.server
import json
import os
import socket
import subprocess
import threading
from pathlib import Path

import pytest

from disensor import gate as gate_module
from disensor.cli import build_parser
from disensor.cost import reviewer_floor_warning
from disensor.gate import SCOPE_LINES_MAX, UNDECIDABLE, event_key, run_gate, scope_lines
from disensor.render import MARKER, md_literal

EXAMPLES = Path(__file__).resolve().parents[1] / "spec" / "examples"
PLAN = json.loads((EXAMPLES / "example_1_plan_gate.json").read_text(encoding="utf-8"))
DIFF = json.loads((EXAMPLES / "example_2_diff_gate.json").read_text(encoding="utf-8"))

CONFIG = {"criticality_level": "B", "level_A_enabled": False}


class Repo:
    def __init__(self, path: Path):
        self.path = path
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "gate@test")
        self.git("config", "user.name", "gate")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str, stdin: str | None = None) -> str:
        r = subprocess.run(
            ["git", *args], cwd=self.path, capture_output=True, text=True, check=False, input=stdin,
            encoding="utf-8",
        )
        if r.returncode != 0 and args[0] not in ("merge-base",):
            raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
        return r.stdout.strip()

    def write(self, relpath: str, content: str = "x") -> None:
        p = self.path / relpath
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def commit(self, message: str = "c") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def config(self, data: dict) -> None:
        self.write("disensor.config.json", json.dumps(data))

    def artifact(self, gate: str, head: str, base: str | None = None,
                 event_id: str | None = None, directory: str = ".residue",
                 name: str | None = None, level: str = "B") -> str:
        """Write a valid artifact declaring a review of `head`."""
        source = DIFF if gate == "diff" else PLAN
        data = json.loads(json.dumps(source))
        event_id = event_id or f"{abs(hash((gate, head, name))) % 10**8:08d}-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
        data["event"]["event_id"] = event_id
        data["event"]["gate"] = gate
        data["event"]["head_commit"] = head
        data["event"]["criticality_level"] = level
        if base is not None:
            data["event"]["base_commit"] = base
        elif "base_commit" in data["event"]:
            del data["event"]["base_commit"]
        path = f"{directory}/{name or event_id}.json"
        self.write(path, json.dumps(data, ensure_ascii=False))
        return path

    def run(self, base: str, head: str, directory: str = ".residue",
            config: str = "disensor.config.json", report: bool = True,
            report_out: str | None = None) -> int:
        return run_gate(
            directory=directory, config_path=config, base=base, head=head,
            repo_dir=self.path, post=False, report=report, report_out=report_out,
        )


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    r = Repo(tmp_path)
    r.config(CONFIG)
    r.write("README.md", "start")
    r.commit("base")
    return r


def out(capsys) -> str:
    return capsys.readouterr().out


# --- the happy path, and the regression that made the gate unusable -----------

def test_declared_pr_passes(repo, capsys):
    repo.write("src/app.py", "code")
    code_commit = repo.commit("feat")
    repo.artifact("diff", head=code_commit, base=repo.git("rev-parse", "HEAD~1"))
    head = repo.commit("docs(residue)")
    assert repo.run(repo.git("rev-parse", "HEAD~2"), head) == 0


def test_second_pr_is_not_broken_by_the_evidence_of_the_first(repo, capsys):
    """Used to fail: the artifact of PR 1 was judged against the range of PR 2."""
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat 1")
    repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"))
    first_pr_head = repo.commit("docs(residue) 1")

    repo.write("src/b.py", "two")
    c2 = repo.commit("feat 2")
    repo.artifact("diff", head=c2, base=first_pr_head)
    second_pr_head = repo.commit("docs(residue) 2")

    assert repo.run(first_pr_head, second_pr_head) == 0


def test_pr_without_declaration_fails_even_with_old_evidence(repo, capsys):
    """Used to pass: G1 was satisfied by artifacts from previous PRs."""
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat 1")
    repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"))
    first_pr_head = repo.commit("docs(residue) 1")

    repo.write("src/evil.py", "undeclared")
    head = repo.commit("feat undeclared")
    assert repo.run(first_pr_head, head) == 1
    assert "[G1]" in out(capsys)


# --- the two criticals --------------------------------------------------------

def test_code_after_the_reviewed_commit_fails(repo, capsys):
    """Used to pass: the reviewed commit was merely inside the range."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "reviewed")
    reviewed = repo.commit("feat reviewed")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    repo.write("src/app.py", "never reviewed")
    head = repo.commit("feat sneaked in")
    assert repo.run(base, head) == 1
    assert "[G6]" in out(capsys)


def test_plan_artifact_does_not_approve_code(repo, capsys):
    """Used to pass: the gate type was only consulted by R7."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("plan", head=code)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G6]" in out(capsys)


def test_mosaic_coverage_fails(repo, capsys):
    """Two side branches reviewed apart, merged without reviewing the integration.

    Each artifact qualifies for its own path, so path-by-path coverage is
    satisfied while nobody ever saw the tree where both halves meet.
    """
    merge_base = repo.git("rev-parse", "HEAD")

    repo.git("checkout", "-q", "-b", "left")
    repo.write("src/auth.py", "half one")
    left_code = repo.commit("feat auth")
    repo.artifact("diff", head=left_code, base=merge_base, event_id="aaaaaaaa-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    repo.commit("docs(residue) left")

    repo.git("checkout", "-q", "-b", "right", merge_base)
    repo.write("src/permissions.py", "half two")
    right_code = repo.commit("feat permissions")
    repo.artifact("diff", head=right_code, base=merge_base, event_id="bbbbbbbb-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    repo.commit("docs(residue) right")

    repo.git("merge", "-q", "--no-ff", "left", "-m", "merge left")
    head = repo.git("rev-parse", "HEAD")

    assert repo.run(merge_base, head) == 1
    assert "[G7]" in out(capsys)


def test_several_diffs_pass_when_one_reaches_the_head(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/a.py", "one")
    first = repo.commit("feat 1")
    repo.artifact("diff", head=first, base=base, event_id="cccccccc-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    repo.commit("docs(residue) 1")
    repo.write("src/b.py", "two")
    second = repo.commit("feat 2")
    repo.artifact("diff", head=second, base=base, event_id="dddddddd-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    head = repo.commit("docs(residue) 2")
    assert repo.run(base, head) == 0


def test_the_witnesses_are_the_reviews_that_reached_the_tree_that_is_merged():
    def review(name: str, gate: str, behind: set[str]) -> gate_module.Artifact:
        return gate_module.Artifact(
            path=f".residue/{name}.json", data={"event": {"gate": gate, "event_id": name}},
            changed_after=behind, in_range=True,
        )

    early = review("early", "diff", {"src/b.py"})
    final = review("final", "diff", set())
    plan = review("plan", "plan", set())
    declaration = review("late", "diff", {".residue/other.json"})
    coverage = gate_module.assess_coverage(
        [early, final, plan, declaration], ["src/a.py", "src/b.py"], {"gate": {}}, ".residue",
        "disensor.config.json", {".residue/other.json"},
    )
    assert coverage.errors == []
    assert coverage.demanding == ["src/a.py", "src/b.py"]
    assert [a.event_id for a in coverage.witnesses] == ["final", "late"]


def test_without_a_witness_the_coverage_has_none_to_offer():
    stale = gate_module.Artifact(
        path=".residue/stale.json", data={"event": {"gate": "diff", "event_id": "stale"}},
        changed_after={"src/a.py"}, in_range=True,
    )
    coverage = gate_module.assess_coverage(
        [stale], ["src/a.py"], {"gate": {}}, ".residue", "disensor.config.json", set(),
    )
    assert any(e.startswith("[G6]") for e in coverage.errors)
    assert coverage.witnesses == []


# --- the independence floor ---------------------------------------------------

CROSS_FAMILY = {**CONFIG, "gate": {"minimum_independence": "cross_family"}}


def same_family(reviewer_id: str = "r1") -> tuple[dict, dict]:
    """A reviewer of the generator's own family, and the residue it owes."""
    generator = DIFF["actors"]["generator"]
    reviewer = {
        **DIFF["actors"]["reviewers"][0],
        "reviewer_id": reviewer_id, "family": generator["family"], "model": generator["model"],
        "independence": "same_model_fresh_context", "fallback_reason": {"code": "policy_allowed_degradation"},
    }
    return reviewer, {
        "id": "r9", "class": "reviewer_correlation", "reviewer_ref": reviewer_id,
        "requires_human_attention": True,
        "description": "El revisor comparte modelo con el generador y sus errores sistematicos no se cubrieron.",
    }


def degraded(repo: Repo, path: str, *, keep_the_other: bool = False) -> None:
    """Rewrite a declaration so its reviewer is, or is joined by, one of the generator's family."""
    data = json.loads((repo.path / path).read_text(encoding="utf-8"))
    reviewer, residue = same_family("r2" if keep_the_other else "r1")
    data["actors"]["reviewers"] = [*(data["actors"]["reviewers"] if keep_the_other else []), reviewer]
    data["residue"]["items"].append(residue)
    repo.write(path, json.dumps(data, ensure_ascii=False))


def under(repo: Repo, config: dict) -> str:
    repo.config(config)
    return repo.commit("chore: policy")


@pytest.mark.parametrize("policy, code", [(CONFIG, 0), (CROSS_FAMILY, 1)], ids=["off", "on"])
def test_a_same_family_declaration_covers_only_while_the_floor_is_off(repo, capsys, policy, code):
    base = under(repo, {**policy, "gate": {"required": True, **policy.get("gate", {})}})
    repo.write("src/app.py", "code")
    path = repo.artifact("diff", head=repo.commit("feat"), base=base)
    degraded(repo, path)
    assert repo.run(base, repo.commit("docs(residue)")) == code
    printed = out(capsys)
    assert ("[G11]" in printed) == bool(code)
    assert "[G1]" not in printed
    if code:
        assert "reviewer r1: same_model_fresh_context" in printed


def test_a_cross_family_declaration_meets_the_floor(repo, capsys):
    base = under(repo, CROSS_FAMILY)
    repo.write("src/app.py", "code")
    repo.artifact("diff", head=repo.commit("feat"), base=base)
    assert repo.run(base, repo.commit("docs(residue)")) == 0
    assert "[G11]" not in out(capsys)


def test_one_reviewer_from_another_family_is_enough_within_a_declaration(repo, capsys):
    base = under(repo, CROSS_FAMILY)
    repo.write("src/app.py", "code")
    path = repo.artifact("diff", head=repo.commit("feat"), base=base)
    degraded(repo, path, keep_the_other=True)
    assert repo.run(base, repo.commit("docs(residue)")) == 0
    assert "[G11]" not in out(capsys)


def test_a_same_family_declaration_does_not_spoil_one_that_meets_the_floor(repo, capsys):
    base = under(repo, CROSS_FAMILY)
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=base, name="cccccccc-1a2b-4c3d-8e5f-6a7b8c9d0e1f",
                  event_id="cccccccc-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    extra = repo.artifact("diff", head=code, base=base, event_id="dddddddd-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    degraded(repo, extra)
    assert repo.run(base, repo.commit("docs(residue)")) == 0
    assert "[G11]" not in out(capsys)


def test_a_same_family_round_does_not_refresh_a_stale_cross_family_one(repo, capsys):
    """El hueco que dejaria pedir solo que exista alguna declaracion de otra familia."""
    base = under(repo, CROSS_FAMILY)
    repo.write("src/app.py", "code")
    repo.artifact("diff", head=repo.commit("feat"), base=base, event_id="cccccccc-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    repo.commit("docs(residue) 1")
    repo.write("src/app.py", "code nobody else read")
    late = repo.artifact("diff", head=repo.commit("feat 2"), base=base,
                         event_id="dddddddd-1a2b-4c3d-8e5f-6a7b8c9d0e1f")
    degraded(repo, late)
    assert repo.run(base, repo.commit("docs(residue) 2")) == 1
    printed = out(capsys)
    assert "[G6]" in printed
    assert "[G11] not counted as coverage: dddddddd (reviewer r1: same_model_fresh_context)" in printed


def test_the_floor_in_force_is_the_one_of_the_target(repo, capsys):
    base = under(repo, CROSS_FAMILY)
    repo.config(CONFIG)
    repo.write("src/app.py", "code")
    path = repo.artifact("diff", head=repo.commit("feat that lifts its own floor"), base=base)
    degraded(repo, path)
    assert repo.run(base, repo.commit("docs(residue)")) == 1
    assert "[G11]" in out(capsys)


def test_the_floor_reads_the_families_of_a_declaration_without_the_independence_field():
    older = {"actors": {"generator": {"family": "anthropic"}, "reviewers": [{"family": "openai"}]}}
    assert gate_module.meets_independence(older, gate_module.merge_config(CROSS_FAMILY))


@pytest.mark.parametrize("value", ["same_family_distinct_model", "CROSS_FAMILY", "", None, True, ["cross_family"]])
def test_an_unknown_floor_is_undecidable_and_not_ignored(repo, capsys, value):
    base = under(repo, {**CONFIG, "gate": {"minimum_independence": value}})
    repo.write("src/app.py", "code")
    assert repo.run(base, repo.commit("feat")) == UNDECIDABLE
    assert "gate.minimum_independence must be" in "".join(capsys.readouterr())


def test_the_floor_says_when_it_decides_nothing(repo, capsys):
    base = under(repo, {**CONFIG, "gate": {"required": False, "minimum_independence": "cross_family"}})
    repo.write("src/app.py", "code")
    assert repo.run(base, repo.commit("feat")) == 0
    assert "gate.minimum_independence has no effect" in out(capsys)


# --- policy comes from the base ----------------------------------------------

def test_pr_cannot_switch_off_the_gate_it_is_being_judged_by(repo, capsys):
    """Used to pass: the config was read from the PR checkout."""
    base = repo.git("rev-parse", "HEAD")
    repo.config({**CONFIG, "gate": {"required": False}})
    repo.write("src/evil.py", "undeclared")
    head = repo.commit("chore: relax the gate and sneak code in")
    assert repo.run(base, head) == 1


def test_required_false_in_the_base_still_validates_what_is_declared(repo, capsys):
    repo.config({**CONFIG, "gate": {"required": False}})
    base = repo.commit("chore: gate not required")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    path = repo.artifact("diff", head=code, base=base)
    broken = json.loads((repo.path / path).read_text(encoding="utf-8"))
    broken["residue"]["items"][0]["description"] = "ninguno"  # generic marker, R2
    repo.write(path, json.dumps(broken, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[R2]" in out(capsys)


def test_a_stale_branch_does_not_drag_the_old_policy_along(repo, capsys):
    """The policy in force is the target's today, not the one of the day the branch was born.

    Anchoring it to the merge base would let a branch created before the
    repository tightened its policy be judged by the rule the target abandoned.
    """
    repo.config({**CONFIG, "gate": {"required": False}})
    weak = repo.commit("chore: gate not required")

    repo.git("checkout", "-q", "-b", "stale")
    repo.write("src/evil.py", "no declaration at all")
    head = repo.commit("feat on a branch born under the weak policy")

    repo.git("checkout", "-q", "main")
    repo.config(CONFIG)  # the target tightens: gate required again
    tightened = repo.commit("chore: gate required")

    assert repo.git("merge-base", tightened, head) == weak
    assert repo.run(tightened, head) == 1


def test_bootstrap_without_config_in_the_base_uses_safe_defaults(tmp_path, capsys):
    r = Repo(tmp_path)
    r.write("README.md", "start")
    base = r.commit("base")
    r.write("src/app.py", "code")
    head = r.commit("feat without any declaration")
    assert r.run(base, head) == 1
    assert "safe defaults" in out(capsys)


# --- scope policy -------------------------------------------------------------

def test_docs_can_be_approved_with_a_plan_when_scope_says_so(repo, capsys):
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["docs/**"], "accepts": ["plan", "diff"]},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write("docs/guide.md", "text")
    doc = repo.commit("docs")
    repo.artifact("plan", head=doc)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 0


def test_exempt_paths_need_no_artifact(repo, capsys):
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["CHANGELOG.md"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write("CHANGELOG.md", "release notes")
    head = repo.commit("chore: changelog")
    assert repo.run(base, head) == 0


EXEMPT_CHANGELOG = {**CONFIG, "gate": {"scope": [
    {"paths": ["CHANGELOG.md", ".github/**"], "accepts": []},
    {"paths": ["**"], "accepts": ["diff"]},
]}}


def reviewed_pr(repo) -> tuple[str, str]:
    repo.config(EXEMPT_CHANGELOG)
    base = repo.commit("chore: scope")
    repo.write("src/app.py", "reviewed")
    reviewed = repo.commit("feat")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    return base, reviewed


def test_an_exempt_path_changed_after_the_review_keeps_the_witness(repo, capsys):
    base, _ = reviewed_pr(repo)
    repo.write("CHANGELOG.md", "release notes")
    head = repo.commit("chore: changelog")
    assert repo.run(base, head) == 0


def test_a_demanding_path_changed_after_the_review_still_loses_the_witness(repo, capsys):
    base, _ = reviewed_pr(repo)
    repo.write("CHANGELOG.md", "release notes")
    repo.write("src/other.py", "never reviewed")
    head = repo.commit("feat sneaked in next to the changelog")
    assert repo.run(base, head) == 1
    text = out(capsys)
    assert "[G6]" in text and "[G7]" in text


def test_a_floor_path_changed_after_the_review_is_never_exempt(repo, capsys):
    base, _ = reviewed_pr(repo)
    repo.write(".github/workflows/ci.yml", "on: push")
    head = repo.commit("ci sneaked in under an exemption")
    assert repo.run(base, head) == 1
    text = out(capsys)
    assert "[G6]" in text and "[G7]" in text


def _reviewed_with_hardened_auth(repo) -> tuple[str, str]:
    repo.write("src/auth.py", "weak")
    base = repo.commit("auth")
    repo.write("src/app.py", "endpoint")
    repo.write("src/auth.py", "hardened")
    reviewed = repo.commit("feat: endpoint and hardened auth")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    return base, reviewed


def test_a_path_reverted_after_the_review_loses_the_witness(repo, capsys):
    """(used to pass) `auth.py` salia del rango y nadie miraba que habia cambiado."""
    base, _ = _reviewed_with_hardened_auth(repo)
    repo.write("src/auth.py", "weak")
    head = repo.commit("revert auth")
    assert repo.run(base, head) == 1
    text = out(capsys)
    assert "[G7]" in text and "back to its state at the base" in text and "`src/auth.py`" in text
    assert "[G6]" not in text


def test_a_review_of_the_head_rescues_a_pr_with_a_reverted_path(repo, capsys):
    base, _ = _reviewed_with_hardened_auth(repo)
    repo.write("src/auth.py", "weak")
    reverted = repo.commit("revert auth")
    repo.artifact("diff", head=reverted, base=base)
    head = repo.commit("docs(residue) again")
    assert repo.run(base, head) == 0


def test_an_exempt_path_reverted_after_the_review_keeps_the_witness(repo, capsys):
    repo.config(EXEMPT_CHANGELOG)
    repo.write("CHANGELOG.md", "old")
    base = repo.commit("chore: scope")
    repo.write("src/app.py", "reviewed")
    repo.write("CHANGELOG.md", "new")
    reviewed = repo.commit("feat")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    repo.write("CHANGELOG.md", "old")
    head = repo.commit("chore: changelog back")
    assert repo.run(base, head) == 0


def test_a_declaration_of_the_pr_withdrawn_after_the_last_review_keeps_the_witness(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "first")
    first = repo.commit("feat")
    old = repo.artifact("diff", head=first, base=base)
    repo.commit("docs(residue) first")
    repo.write("src/app.py", "second")
    second = repo.commit("feat again")
    repo.artifact("diff", head=second, base=base)
    repo.commit("docs(residue) second")
    repo.git("rm", "-q", old)
    head = repo.commit("docs(residue): the first one goes")
    assert repo.run(base, head) == 0


def test_code_in_the_evidence_directory_removed_after_the_review_loses_the_witness(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "reviewed")
    repo.write(".residue/helper.py", "guard()")
    reviewed = repo.commit("feat with a helper")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    repo.git("rm", "-q", ".residue/helper.py")
    head = repo.commit("helper gone")
    assert repo.run(base, head) == 1
    assert "`.residue/helper.py`" in out(capsys)


@pytest.mark.parametrize("retirado", ["configuracion", "otro_nombre", "invalida"])
def test_a_json_withdrawn_from_the_evidence_that_was_no_declaration_loses_the_witness(retirado, repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "auth = load('.residue/security.json')")
    if retirado == "configuracion":
        path = ".residue/security.json"
        repo.write(path, '{"auth": true}')
    elif retirado == "otro_nombre":
        path = repo.artifact("diff", head=base, base=base, name="copia")
    else:
        evento = "0badc0de-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
        path = f".residue/{evento}.json"
        repo.write(path, json.dumps({"event": {"event_id": evento}, "auth": True}))
    reviewed = repo.commit("feat that reads a file of the evidence")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    repo.git("rm", "-q", path)
    head = repo.commit("the file goes")
    assert repo.run(base, head) == 1
    text = out(capsys)
    assert "[G7]" in text and f"`{path}`" in text


def test_a_workflow_restored_after_the_review_loses_the_witness(repo, capsys):
    repo.write(".github/workflows/ci.yml", "on: pull_request")
    base = repo.commit("ci")
    repo.write("src/app.py", "reviewed")
    repo.write(".github/workflows/ci.yml", "on: [pull_request, push]")
    reviewed = repo.commit("feat and ci")
    repo.artifact("diff", head=reviewed, base=base)
    repo.commit("docs(residue)")
    repo.write(".github/workflows/ci.yml", "on: pull_request")
    head = repo.commit("ci back")
    assert repo.run(base, head) == 1
    assert "`.github/workflows/ci.yml`" in out(capsys)


def test_scope_cannot_lower_the_floor_on_workflows(repo, capsys):
    """The artifact is the gate the relaxed policy accepts, so only the floor can reject it."""
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["**/*.yml"], "accepts": ["architecture"]},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write(".github/workflows/ci.yml", "on: push")
    wf = repo.commit("ci")
    repo.artifact("architecture", head=wf)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G6]" in out(capsys)


def test_the_floor_covers_the_protected_root_itself(repo, capsys):
    """`foo/**` does not match `foo`, so the exact root has to be in the floor too."""
    repo.config({**CONFIG, "gate": {"scope": [{"paths": ["**"], "accepts": []}]}})
    base = repo.commit("chore: everything exempt")
    repo.write(".residue", "a file where the evidence directory should be")
    head = repo.commit("chore: park a file on the evidence root")
    assert repo.run(base, head) == 1


def test_scope_is_case_sensitive(repo, capsys):
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["docs/**"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write("DOCS/payload.py", "code hiding behind a case difference")
    head = repo.commit("feat")
    assert repo.run(base, head) == 1


def test_unmatched_path_demands_diff(repo, capsys):
    repo.config({**CONFIG, "gate": {"scope": [{"paths": ["docs/**"], "accepts": ["plan"]}]}})
    base = repo.commit("chore: scope")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, head) == 1


def test_custom_config_path_is_protected_by_the_floor(repo, capsys):
    repo.write("security/policy.json", json.dumps({**CONFIG, "gate": {"scope": [
        {"paths": ["security/**"], "accepts": ["architecture", "plan"]},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}}))
    base = repo.commit("chore: policy")
    repo.write("security/policy.json", json.dumps({**CONFIG, "gate": {"scope": [
        {"paths": ["src/**"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}}))
    changed = repo.commit("chore: relax policy through the side door")
    repo.artifact("plan", head=changed)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head, config="security/policy.json") == 1


# --- evidence integrity -------------------------------------------------------

def test_historical_evidence_cannot_be_modified(repo, capsys):
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat")
    path = repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"))
    first = repo.commit("docs(residue)")
    data = json.loads((repo.path / path).read_text(encoding="utf-8"))
    data["residue"]["items"] = []
    data["residue"]["declared_absence"] = True
    repo.write(path, json.dumps(data, ensure_ascii=False))
    head = repo.commit("chore: rewrite history")
    assert repo.run(first, head) == 1
    assert "[G8]" in out(capsys)


def test_historical_evidence_cannot_be_deleted(repo, capsys):
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat")
    path = repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"))
    first = repo.commit("docs(residue)")
    (repo.path / path).unlink()
    head = repo.commit("chore: remove evidence")
    assert repo.run(first, head) == 1
    assert "[G8]" in out(capsys)


def test_duplicate_event_id_fails_even_if_history_used_another_filename(repo, capsys):
    """Identity is the declared event_id, not the file name.

    Before 0.4 the name did not have to match the id, so reading only file names
    would miss a new artifact reusing the id of a legacy one.
    """
    shared = "eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat")
    repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"),
                  event_id=shared, name="legacy-name")
    first = repo.commit("docs(residue) with a pre-0.4 file name")

    repo.write("src/b.py", "two")
    c2 = repo.commit("feat 2")
    repo.artifact("diff", head=c2, base=first, event_id=shared)  # canonical name, reused id
    head = repo.commit("docs(residue) 2")
    assert repo.run(first, head) == 1
    assert "already exists" in out(capsys)


@pytest.mark.parametrize("variant", [
    "EEEEEEEE-1A2B-4C3D-8E5F-6A7B8C9D0E1F",
    "{eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f}",
    "urn:uuid:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f",
    "eeeeeeee1a2b4c3d8e5f6a7b8c9d0e1f",
    " eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f ",
    # Both the URI scheme and the URN namespace are case insensitive, but
    # uuid.UUID only accepts the lower case prefix.
    "URN:UUID:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f",
    "Urn:Uuid:EEEEEEEE-1A2B-4C3D-8E5F-6A7B8C9D0E1F",
])
def test_event_key_normalises_these_spellings_of_the_same_uuid(variant):
    """Unit test on purpose: `:` and case-insensitivity make several of these
    unrepresentable as file names on Windows, and the point is the identity
    comparison, not what the filesystem happens to allow."""
    assert event_key(variant) == event_key("eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f")


@pytest.mark.parametrize("historical_id", [
    "urn:uuid:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f#x",
    "URN:UUID:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f?=x",
    "eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f?+x",
])
def test_history_written_before_the_canonical_rule_still_blocks_reuse(historical_id):
    """RFC 8141 ignores the r-component, q-component and fragment for equivalence.

    A repository can hold ids written that way from before the rule existed; if
    they keyed differently, a new canonical artifact would reuse the identity.
    """
    assert event_key(historical_id) == event_key("eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f")


def test_event_key_keeps_different_uuids_apart():
    """The opposite error also matters: a false collision blocks a legitimate PR."""
    a = "eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    b = "eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e20"
    assert event_key(a) != event_key(b)
    assert event_key("not-a-uuid-at-all") != event_key(a)


def test_two_artifacts_in_the_same_pr_cannot_share_an_id(repo, capsys):
    """History is not the only place an id can be reused: the PR itself is one."""
    shared = "ffffffff-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/a.py", "one")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=base, event_id=shared)
    repo.artifact("plan", head=code, event_id="{ffffffff-1a2b-4c3d-8e5f-6a7b8c9d0e1f}")
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G8]" in out(capsys)


@pytest.mark.parametrize("event_id", [
    "URN:UUID:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f#x",  # RFC 8141 ignores `#`
    "urn:uuid:eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f",
    "EEEEEEEE-1A2B-4C3D-8E5F-6A7B8C9D0E1F",
    "eeeeeeee1a2b4c3d8e5f6a7b8c9d0e1f",
    # Fixed points of the fallback: `event_key(x) == x` for these, so a check
    # written that way would let them through. The parse has to be explicit.
    "not-a-uuid-at-all",
    "x",
])
def test_a_new_artifact_needs_a_canonical_event_id(repo, event_id, capsys):
    """One identity, one spelling.

    While the validator does not assert `format: uuid`, chasing every equivalent
    spelling is a losing game: demanding the canonical form closes all of them.
    """
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/a.py", "one")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=base, event_id=event_id, name="artifact")
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "canonical UUID" in out(capsys)


def test_a_new_declaration_in_another_encoding_is_a_red_not_a_crash(repo, capsys):
    """La lectura de las historicas ya atrapaba el error de decodificacion y la
    de las que el PR agrega no: el gate salia sin veredicto y sin comentario
    por un archivo que tenia que rechazar (#180)."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/a.py", "one")
    repo.commit("feat")
    path = repo.path / ".residue" / "00000000-1a2b-4c3d-8e5f-6a7b8c9d0e1f.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(DIFF).encode("utf-16"))
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "invalid JSON" in out(capsys)


def test_unreadable_historical_evidence_fails_closed(repo, capsys):
    """If a past artifact cannot be read, its id is unknown and could be reused."""
    repo.write(".residue/legacy.json", "{ this is not valid json")
    first = repo.commit("chore: unreadable evidence from another era")
    repo.write("src/a.py", "one")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=first)
    head = repo.commit("docs(residue)")
    assert repo.run(first, head) == 1
    assert "cannot be read" in out(capsys)


def test_a_file_in_a_subdirectory_of_the_evidence_is_not_historical_evidence(repo, capsys):
    """Un `.json` en un subdirectorio entra como cambio ordinario, y lo que nunca
    fue una declaracion no pasa a ser un registro que el gate tiene que leer:
    si no parsea, trababa todos los PR siguientes (#204)."""
    repo.write(".residue/sub/notes.json", "{ this is not valid json")
    first = repo.commit("chore: a file that entered as an ordinary change")
    repo.write("src/a.py", "one")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=first)
    head = repo.commit("docs(residue)")
    assert repo.run(first, head) == 0, out(capsys)


def commit_through_objects(repo: Repo, parent: str, message: str, *, top: dict[str, str] | None = None,
                           evidence: dict[str, str] | None = None,
                           evidence_entries: dict[str, str] | None = None) -> str:
    """A commit on `parent` adding files at the root and under `.residue/`, without a checkout.

    Trees are written with `mktree`: a name with a backslash cannot exist on a
    Windows disk nor enter a Windows index, and the gate reads objects only.
    `evidence_entries` maps a name under `.residue/` to its `<mode> <type> <oid>`,
    for what is not a regular file.
    """
    def git(*args: str, data: bytes = b"") -> bytes:
        r = subprocess.run(["git", *args], cwd=repo.path, input=data, capture_output=True, check=False)
        if r.returncode != 0:
            raise AssertionError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace')}")
        return r.stdout

    def tree_with(rev: str, added: dict[str, str], raw: dict[str, str]) -> str:
        entries = [e for e in git("ls-tree", "-z", rev).split(b"\0") if e] if rev else []
        kept = [e for e in entries if e.partition(b"\t")[2].decode("utf-8") not in {*added, *raw}]
        kept.extend(f"{meta}\t{name}".encode("utf-8") for name, meta in raw.items())
        for name, content in added.items():
            blob = git("hash-object", "-w", "--stdin", data=content.encode("utf-8")).strip()
            kept.append(b"100644 blob " + blob + b"\t" + name.encode("utf-8"))
        return git("mktree", "-z", data=b"".join(e + b"\0" for e in kept)).strip().decode("ascii")

    has_evidence = bool(git("ls-tree", "-z", parent, "--", ".residue"))
    residue = tree_with(f"{parent}:.residue" if has_evidence else "", evidence or {}, evidence_entries or {})
    entries = [e for e in git("ls-tree", "-z", parent).split(b"\0") if e and not e.endswith(b"\t.residue")]
    for name, content in (top or {}).items():
        blob = git("hash-object", "-w", "--stdin", data=content.encode("utf-8")).strip()
        entries = [e for e in entries if not e.endswith(b"\t" + name.encode("utf-8"))]
        entries.append(b"100644 blob " + blob + b"\t" + name.encode("utf-8"))
    if evidence or evidence_entries or has_evidence:
        entries.append(b"040000 tree " + residue.encode("ascii") + b"\t.residue")
    tree = git("mktree", "-z", data=b"".join(e + b"\0" for e in entries)).strip().decode("ascii")
    return git("commit-tree", tree, "-p", parent, "-m", message).strip().decode("ascii")


def declaration_of(head: str, base: str, event_id: str) -> str:
    data = json.loads(json.dumps(DIFF))
    data["event"].update(event_id=event_id, gate="diff", head_commit=head, base_commit=base,
                         criticality_level="B")
    return json.dumps(data, ensure_ascii=False)


@pytest.mark.parametrize("kind", ["symlink", "gitlink"])
def test_an_entry_that_is_not_a_regular_file_is_not_historical_evidence(repo, capsys, kind):
    """Un `.json` inmediato que es symlink o gitlink entra como cambio ordinario:
    guarda una ruta o un commit, nunca JSON. Leido como historia hacia fallar a
    todos los PR siguientes, y ninguno podia sacarlo, porque borrar lo que esta
    bajo la evidencia es una mutacion (#231)."""
    start = repo.git("rev-parse", "HEAD")
    target = repo.git("hash-object", "-w", "--stdin", stdin="../README.md")
    entry = f"120000 blob {target}" if kind == "symlink" else f"160000 commit {start}"
    base = commit_through_objects(repo, start, "chore: an entry named like a declaration",
                                  evidence_entries={"link.json": entry})
    assert repo.git("ls-tree", base, "--", ".residue/link.json").split()[0] == entry.split()[0]
    code = commit_through_objects(repo, base, "feat", top={"app.py": "one"})
    event_id = "12121212-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    head = commit_through_objects(repo, code, "docs(residue)", evidence={
        f"{event_id}.json": declaration_of(code, base, event_id),
    })
    assert repo.run(base, head) == 0, out(capsys)


def test_an_executable_historical_declaration_still_takes_its_id(repo, capsys):
    """La otra mitad de la misma lectura: un archivo regular con el bit de
    ejecucion es un archivo regular, y el id que declara sigue tomado."""
    taken = "34343434-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    start = repo.git("rev-parse", "HEAD")
    blob = repo.git("hash-object", "-w", "--stdin", stdin=declaration_of(start, start, taken))
    base = commit_through_objects(repo, start, "chore: evidence from another era",
                                  evidence_entries={"legacy.json": f"100755 blob {blob}"})
    code = commit_through_objects(repo, base, "feat", top={"app.py": "one"})
    head = commit_through_objects(repo, code, "docs(residue)", evidence={
        f"{taken}.json": declaration_of(code, base, taken),
    })
    assert repo.run(base, head) == 1
    assert "[G8]" in out(capsys)


BACKSLASH = chr(92)


def test_a_backslash_in_the_file_name_is_part_of_the_name_on_every_system(repo, capsys):
    """Las rutas salen de git, donde solo `/` separa. Con `Path`, en Windows la
    barra invertida era un separador: `x` + barra + `<id>.json` pasaba por bien
    nombrado ahi y fallaba G8 en Linux (#203)."""
    event_id = "abababab-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    base = repo.git("rev-parse", "HEAD")
    code = commit_through_objects(repo, base, "feat", top={"app.py": "one"})
    head = commit_through_objects(repo, code, "docs(residue)", evidence={
        f"x{BACKSLASH}{event_id}.json": declaration_of(code, base, event_id),
    })
    assert repo.run(base, head) == 1
    assert f"[G8] the file has to be named `{event_id}.json`" in out(capsys)


def test_a_historical_name_with_a_backslash_takes_no_id_it_does_not_spell(repo, capsys):
    """La otra lectura con `Path`: el nombre de un archivo historico. En Windows
    `x` + barra + `<id>.json` dejaba tomado `<id>`, y el PR que lo declaraba
    era rechazado ahi y aprobado en Linux (#203)."""
    event_id = "cdcdcdcd-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    other = "efefefef-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    start = repo.git("rev-parse", "HEAD")
    base = commit_through_objects(repo, start, "chore: evidence from another era", evidence={
        f"x{BACKSLASH}{event_id}.json": declaration_of(start, start, other),
    })
    code = commit_through_objects(repo, base, "feat", top={"app.py": "one"})
    head = commit_through_objects(repo, code, "docs(residue)", evidence={
        f"{event_id}.json": declaration_of(code, base, event_id),
    })
    assert repo.run(base, head) == 0, out(capsys)


def test_a_name_with_a_backslash_is_found_from_any_directory_of_the_repository(repo):
    """`ls-tree <rev>:<dir>` sin --full-tree filtra por el directorio desde el
    que corre: desde un subdirectorio no listaba nada y el archivo no existia."""
    from disensor import gitctx
    head = commit_through_objects(repo, repo.git("rev-parse", "HEAD"), "c", evidence={f"x{BACKSLASH}y.json": "{}"})
    (repo.path / "sub").mkdir()
    for cwd in (repo.path, repo.path / "sub"):
        entry = gitctx.tree_entry(head, f".residue/x{BACKSLASH}y.json", cwd)
        assert entry is not None and entry[:2] == ("100644", "blob")
        assert gitctx.tree_entry(head, f".residue/x{BACKSLASH}z.json", cwd) is None
        assert gitctx.tree_entry(head, f"missing/x{BACKSLASH}y.json", cwd) is None
    with pytest.raises(gitctx.GitError):
        gitctx.tree_entry("0" * 40, f".residue/x{BACKSLASH}y.json", repo.path)


def test_rewriting_evidence_whose_name_has_a_backslash_is_a_mutation_on_every_system(repo, capsys):
    """Git para Windows convierte en separador la barra invertida de un
    pathspec, aun con --literal-pathspecs: el archivo que ya estaba en la base
    no aparecia ahi, y reescribirlo pasaba por un cambio ordinario que una
    declaracion cubre, en vez de la mutacion que G8 rechaza (#203)."""
    name = f"x{BACKSLASH}cdcdcdcd-1a2b-4c3d-8e5f-6a7b8c9d0e1f.json"
    event_id = "12121212-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    start = repo.git("rev-parse", "HEAD")
    base = commit_through_objects(repo, start, "chore: evidence from another era", evidence={
        name: declaration_of(start, start, "efefefef-1a2b-4c3d-8e5f-6a7b8c9d0e1f"),
    })
    code = commit_through_objects(repo, base, "feat: rewrite the record", evidence={name: "{}"})
    head = commit_through_objects(repo, code, "docs(residue)", evidence={
        f"{event_id}.json": declaration_of(code, base, event_id),
    })
    assert repo.run(base, head) == 1
    assert "evidence already present at the base of the PR was modified" in out(capsys)


@pytest.mark.parametrize("variant", ["{eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f}"])
def test_the_same_uuid_written_differently_still_collides(repo, variant, capsys):
    """Identity is the event, not its spelling.

    The schema declares `format: uuid` without the validator asserting it, so
    without normalisation the same id in another textual form gets another file
    name, validates, and the collision goes unnoticed.
    """
    original = "eeeeeeee-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat")
    repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"), event_id=original)
    first = repo.commit("docs(residue)")

    repo.write("src/b.py", "two")
    c2 = repo.commit("feat 2")
    repo.artifact("diff", head=c2, base=first, event_id=variant)
    head = repo.commit("docs(residue) 2")
    assert repo.run(first, head) == 1
    assert "already exists" in out(capsys)


def test_filename_must_match_the_event_id(repo, capsys):
    repo.write("src/a.py", "one")
    c1 = repo.commit("feat")
    repo.artifact("diff", head=c1, base=repo.git("rev-parse", "HEAD~1"), name="whatever")
    head = repo.commit("docs(residue)")
    assert repo.run(repo.git("rev-parse", "HEAD~2"), head) == 1
    assert "[G8]" in out(capsys)


def test_code_hidden_in_the_evidence_directory_counts_as_code(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write(".residue/payload.py", "code parked in the exempt zone")
    repo.write(".residue/nested/deep.json", "{}")
    head = repo.commit("chore: park code in the evidence directory")
    assert repo.run(base, head) == 1


# --- range and identity -------------------------------------------------------

def test_missing_range_fails_closed(repo, capsys):
    repo.write("src/app.py", "code")
    repo.commit("feat")
    assert run_gate(directory=".residue", config_path="disensor.config.json",
                    base=None, head=None, repo_dir=repo.path, post=False) == UNDECIDABLE
    assert "range" in out(capsys).lower()


def test_a_merge_group_event_is_refused_by_name(repo, capsys, monkeypatch, tmp_path_factory):
    """The gate used to say the PR range was missing, and the README offered the queue (#176)."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    event = tmp_path_factory.mktemp("event") / "event.json"
    event.write_text(json.dumps({"merge_group": {"base_sha": base, "head_sha": head}}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert run_gate(directory=".residue", config_path="disensor.config.json",
                    base=None, head=None, repo_dir=repo.path, post=False) == UNDECIDABLE
    text = out(capsys)
    assert "merge queue is not supported" in text
    assert "range is missing" not in text


def test_an_explicit_range_does_not_make_the_merge_queue_supported(repo, capsys, monkeypatch):
    base, head = declared_pr(repo)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "merge_group")
    assert repo.run(base, head) == UNDECIDABLE
    assert "merge queue is not supported" in out(capsys)
    monkeypatch.delenv("GITHUB_EVENT_NAME")
    assert repo.run(base, head, report=False) == 0


def test_unknown_commit_fails_closed(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, "0" * 40) == UNDECIDABLE
    assert repo.run("0" * 40, head) == UNDECIDABLE


def test_a_red_verdict_and_no_verdict_exit_differently(repo, capsys):
    """1 es un PR que no cumple; 6, un gate que no llegó a evaluarlo (#153).

    Con `--no-comment` el código de salida es todo lo que ve un CI fuera de
    GitHub, y lo primero pide trabajo en el PR y lo segundo, en el CI.
    """
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    head = repo.commit("feat sin declaracion")
    assert repo.run(base, head) == 1
    assert repo.run(base, "0" * 40) == UNDECIDABLE


def test_a_shallow_clone_without_the_merge_base_cannot_decide(repo, tmp_path_factory, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.git("branch", "destino", base)
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    clon = tmp_path_factory.mktemp("shallow") / "clon"
    subprocess.run(["git", "clone", "-q", "--depth", "1", repo.path.as_uri(), str(clon)], check=True)
    subprocess.run(["git", "-C", str(clon), "fetch", "-q", "--depth", "1", "origin", "destino"], check=True)
    assert run_gate(directory=".residue", config_path="disensor.config.json",
                    base=base, head=head, repo_dir=clon, post=False) == UNDECIDABLE
    assert "fetch-depth: 0" in out(capsys)


@pytest.mark.parametrize("politica", [
    "{ no es json",
    json.dumps(["no", "es", "un", "objeto"]),
    json.dumps({"criticality_level": "Z", "level_A_enabled": False}),
], ids=["no-json", "no-objeto", "forma-invalida"])
def test_a_policy_at_the_target_that_cannot_be_read_cannot_decide(repo, politica, capsys):
    repo.write("disensor.config.json", politica)
    base = repo.commit("la politica del destino no se puede usar")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, head) == UNDECIDABLE
    assert "could not reach a verdict" in out(capsys)


def test_a_crash_is_no_verdict_rather_than_a_red_one(repo, monkeypatch, capsys):
    """Un traceback sin atrapar sale con el 1 de Python, el código del rojo."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")

    def explota(*args, **kwargs):
        raise RuntimeError("explota a mitad del gate")

    monkeypatch.setattr(gate_module, "assess_followups", explota)
    monkeypatch.chdir(repo.path)
    args = build_parser().parse_args(["gate", "--no-comment", "--base", base, "--head", head])
    assert args.func(args) == UNDECIDABLE
    salida = capsys.readouterr()
    assert "RuntimeError: explota a mitad del gate" in salida.err
    assert "no verdict" in salida.out


def test_diff_artifact_without_base_commit_fails(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=None)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G5]" in out(capsys)


def test_diff_artifact_with_wrong_base_commit_fails(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base="0" * 40)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G5]" in out(capsys)


def test_new_artifact_declaring_a_superseded_schema_fails(repo, capsys):
    """G9: a valid v0.2 artifact is readable history, not an emission permit."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    path = repo.artifact("diff", head=code, base=base)
    # Un v0.3 LEGITIMO, no un vigente con la etiqueta cambiada: desde que cada
    # version tiene su recurso, un artefacto que dice v0.3 y trae campos de
    # v0.4 lo rechaza el esquema de v0.3 y nunca llega a G9. Se le quita lo que
    # v0.3 no conoce, que es exactamente lo que lo vuelve una declaracion vieja
    # y valida: historia legible, no permiso de emision.
    data = json.loads((repo.path / path).read_text(encoding="utf-8"))
    data["schema"] = "residue/v0.3"
    for r in data["actors"]["reviewers"]:
        r.pop("independence", None)
        r.pop("fallback_reason", None)
        r.pop("hardening", None)
    repo.write(path, json.dumps(data, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G9]" in out(capsys)


def test_abbreviated_base_commit_is_accepted(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code[:7], base=base[:7])
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 0


def test_reviewed_commit_outside_the_pr_fails(repo, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.git("checkout", "-q", "-b", "side")
    repo.write("side.txt", "unrelated")
    side = repo.commit("side commit")
    repo.git("checkout", "-q", "main")
    repo.write("src/app.py", "code")
    repo.commit("feat")
    repo.artifact("plan", head=side)
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "[G5]" in out(capsys)


def test_a_tag_named_like_the_abbreviated_head_does_not_revive_a_stale_declaration(repo, capsys):
    """(used to pass) rev-parse prefiere un ref al prefijo de un objeto."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "reviewed")
    code = repo.commit("feat")
    repo.artifact("diff", head=code[:7], base=base)
    repo.commit("docs(residue)")
    repo.write("src/app.py", "changed after the review")
    head = repo.commit("after the review")
    assert repo.run(base, head) == 1
    out(capsys)
    repo.git("tag", code[:7], head)
    assert repo.run(base, head) == 1
    assert "[G6]" in out(capsys)


def test_a_tag_named_like_the_abbreviated_base_does_not_stand_in_for_the_merge_base(repo, capsys):
    """(used to pass)"""
    base = repo.git("rev-parse", "HEAD")
    repo.git("checkout", "-q", "-b", "side")
    repo.write("side.txt", "unrelated")
    side = repo.commit("side commit")
    repo.git("checkout", "-q", "main")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=side[:7])
    head = repo.commit("docs(residue)")
    repo.git("tag", side[:7], base)
    assert repo.run(base, head) == 1
    assert "[G5]" in out(capsys)


def test_an_abbreviated_hash_two_commits_share_names_neither_even_with_a_tag(repo):
    """Exigir que el commit resuelto empiece con lo declarado no alcanza: dos
    commits pueden compartir siete caracteres, y el tag elegia cualquiera."""
    import hashlib

    from disensor.gitctx import GitError, resolve_declared_commit

    empty_tree = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
    seen: dict[str, tuple[str, bytes]] = {}
    for i in range(1_000_000):
        body = f"tree {empty_tree}\nauthor t <t@x> 0 +0000\ncommitter t <t@x> 0 +0000\n\nm{i}\n".encode()
        oid = hashlib.sha1(b"commit %d\0" % len(body) + body).hexdigest()
        if oid[:7] in seen:
            pair = [seen[oid[:7]], (oid, body)]
            break
        seen[oid[:7]] = (oid, body)
    for oid, body in pair:
        written = subprocess.run(
            ["git", "hash-object", "-t", "commit", "-w", "--stdin"],
            cwd=repo.path, input=body, capture_output=True, check=True,
        ).stdout.decode().strip()
        assert written == oid
    (first, _), (second, _) = pair
    repo.git("tag", first[:7], second)
    with pytest.raises(GitError, match="share that prefix"):
        resolve_declared_commit(first[:7], repo.path)
    assert resolve_declared_commit(first, repo.path) == first
    assert resolve_declared_commit(second[:12], repo.path) == second


# --- submodules ---------------------------------------------------------------

def _submodule_with_ignore_all(repo, tmp_path_factory) -> tuple[Repo, str]:
    sub = Repo(tmp_path_factory.mktemp("sub"))
    sub.write("lib.py", "ok")
    sub.commit("base")
    repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", sub.path.as_posix(), "lib")
    repo.git("config", "-f", ".gitmodules", "submodule.lib.ignore", "all")
    return sub, repo.commit("submodule with ignore = all")


def _move_gitlink(repo, sub, content: str) -> str:
    # Sin `add -A`: con ignore = all, git devolveria el gitlink al commit del checkout.
    sub.write("evil.py", content)
    moved = sub.commit("move")
    repo.git("update-index", "--cacheinfo", f"160000,{moved},lib")
    repo.git("commit", "-q", "-m", "move the gitlink")
    return repo.git("rev-parse", "HEAD")


def test_a_gitlink_move_hidden_by_ignore_all_needs_a_declaration(repo, tmp_path_factory, capsys):
    """(used to pass) git lee `ignore = all` del .gitmodules del checkout, no de
    los commits comparados."""
    sub, base = _submodule_with_ignore_all(repo, tmp_path_factory)
    head = _move_gitlink(repo, sub, "evil()")
    assert repo.run(base, head) == 1
    assert "[G1]" in out(capsys)


def test_a_declared_gitlink_move_passes_and_the_inline_diff_shows_both_commits(repo, tmp_path_factory):
    from disensor.gitctx import diff_bytes

    sub, base = _submodule_with_ignore_all(repo, tmp_path_factory)
    moved = _move_gitlink(repo, sub, "evil()")
    path = repo.artifact("diff", head=moved, base=base)
    repo.git("add", path)
    repo.git("commit", "-q", "-m", "docs(residue)")
    assert repo.run(base, repo.git("rev-parse", "HEAD")) == 0
    assert diff_bytes(base, moved, repo.path).count(b"Subproject commit") == 2


def test_a_gitlink_moved_after_the_review_makes_the_declaration_stale(repo, tmp_path_factory, capsys):
    sub, base = _submodule_with_ignore_all(repo, tmp_path_factory)
    reviewed = _move_gitlink(repo, sub, "reviewed()")
    path = repo.artifact("diff", head=reviewed, base=base)
    repo.git("add", path)
    repo.git("commit", "-q", "-m", "docs(residue)")
    head = _move_gitlink(repo, sub, "evil()")
    assert repo.run(base, head) == 1
    assert "[G6]" in out(capsys)


# --- replacement objects and grafts -------------------------------------------

def test_a_replace_ref_does_not_hide_an_undeclared_change(repo, capsys):
    """(used to pass) con el head reemplazado por la base, git no veia ningun cambio."""
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/evil.py", "undeclared")
    head = repo.commit("feat undeclared")
    repo.git("replace", head, base)
    assert repo.git("diff-tree", "--name-only", "-r", base, head) == ""
    assert repo.run(base, head) == 1
    assert "[G1]" in out(capsys)


def test_a_graft_does_not_rewrite_the_ancestry_the_gate_reads(repo):
    from disensor.gitctx import is_ancestor

    root = repo.git("rev-parse", "HEAD")
    repo.write("src/a.py", "one")
    repo.commit("one")
    repo.write("src/a.py", "two")
    tip = repo.commit("two")
    (repo.path / ".git" / "info").mkdir(exist_ok=True)
    (repo.path / ".git" / "info" / "grafts").write_text(f"{tip}\n", encoding="utf-8")
    assert is_ancestor(root, tip, repo.path)


# --- configuration ------------------------------------------------------------

@pytest.mark.parametrize("directory", ["", ".", "/abs", "../escape", "a/../.."])
def test_invalid_evidence_directory_is_rejected(repo, directory, capsys):
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, head, directory=directory) == 6


def test_working_tree_does_not_change_the_verdict(repo, capsys):
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    repo.artifact("diff", head=code, base=repo.git("rev-parse", "HEAD~1"))
    head = repo.commit("docs(residue)")
    (repo.path / "src" / "app.py").write_text("dirty, never committed", encoding="utf-8")
    (repo.path / "src" / "extra.py").write_text("untracked", encoding="utf-8")
    assert repo.run(repo.git("rev-parse", "HEAD~2"), head) == 0


# --- el piso de nivel A, por los dos caminos que lo eludian ---------------------

def test_level_a_refuses_a_reviewer_without_verified_hardening(repo, capsys):
    """El campo es opcional en el esquema, asi que omitirlo evitaba R12 y pasaba.

    La exigencia vivia solo en el camino feliz del runner, que es justo el que no
    recorre quien arma la declaracion a mano.
    """
    # La politica se lee del tip del destino, asi que el nivel A tiene que estar
    # commiteado antes de la base del rango.
    repo.config({"criticality_level": "A", "level_A_enabled": True})
    base = repo.commit("politica de nivel A")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    ruta = repo.artifact("diff", head=code, base=base, level="A")
    datos = json.loads((repo.path / ruta).read_text(encoding="utf-8"))
    for r in datos["actors"]["reviewers"]:
        r.pop("hardening", None)
        r["confinement"]["mode"] = "permissions"
        r["confinement"]["verified"] = True
    # El gap de ejecucion del ejemplo dispara R5 en nivel A y cortaria antes,
    # asi que se acepta: lo que este caso tiene que aislar es el piso de
    # endurecimiento.
    for i in datos["residue"]["items"]:
        if i["class"] == "execution_gap":
            i["lead_acceptance"] = {
                "lead": "quien acepta", "date": "2026-08-28T12:00:00-03:00",
                "record": "https://ejemplo/registro/1",
            }
    repo.write(ruta, json.dumps(datos, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    assert repo.run(base, head) == 1
    assert "hardening 'not declared' in Level A" in out(capsys)


def test_level_a_cannot_switch_coverage_off(repo, capsys):
    """Sin cobertura no hay declaracion sobre la que comprobar el piso.

    El nivel A esta reservado para lo que no se puede deshacer: o significa lo
    que dice o no significa nada.
    """
    repo.config({"criticality_level": "A", "level_A_enabled": True, "gate": {"required": False}})
    base = repo.commit("config de nivel A sin cobertura")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, head) == 1
    assert "Level A with gate.required=false" in out(capsys)


def test_a_pr_that_introduces_level_a_without_coverage_is_refused(repo, capsys):
    """Mergearlo dejaria al proximo PR de codigo pasando sin declaracion.

    Una config con forma invalida en el head avisa, porque es un problema del
    futuro. Apagar la cobertura del nivel A no: el gate protege el merge, y este
    lo debilita.
    """
    base = repo.git("rev-parse", "HEAD")
    repo.config({"criticality_level": "A", "level_A_enabled": True, "gate": {"required": False}})
    head = repo.commit("relaja la politica")
    assert repo.run(base, head) == 1
    assert "leaves Level A with gate.required=false" in out(capsys)


def test_a_repository_already_on_level_a_without_coverage_fails_closed(repo, capsys):
    """La politica que gobierna el PR deja el nivel A sin nada sobre que aplicarse."""
    repo.config({"criticality_level": "A", "level_A_enabled": True, "gate": {"required": False}})
    base = repo.commit("politica de nivel A sin cobertura")
    repo.write("src/app.py", "code")
    head = repo.commit("feat")
    assert repo.run(base, head) == 1
    assert "declares Level A with gate.required=false" in out(capsys)


def test_repairing_the_invalid_policy_is_an_administrative_step(repo, capsys):
    """Ni siquiera el PR que la repara pasa, y eso es deliberado.

    Se intento una excepcion para el PR reparador y cinco rondas adversariales
    encontraron cinco formas de abusarla: una config ilegible contaba como
    arreglo, una rama vieja tambien, y una politica valida de forma podia dejar
    el nivel A imposible por otro camino. El gate no puede dejar pasar al PR que
    arregla las reglas por las que juzga, igual que el primer PR que instala el
    control no puede convertirse a si mismo en raiz de confianza.
    """
    repo.config({"criticality_level": "A", "level_A_enabled": True, "gate": {"required": False}})
    base = repo.commit("politica invalida")
    repo.config({"criticality_level": "B", "level_A_enabled": False})
    head = repo.commit("intenta repararla")
    assert repo.run(base, head) == 1
    assert "administrative step" in out(capsys)


# --- the degraded mode v0.4 made declarable has to survive the comment --------

def test_a_declaration_with_the_reviewer_classes_of_v04_passes_the_gate(repo, capsys):
    """#56: validaba bien y el gate moría con KeyError al armar el comentario,
    también sin publicarlo, porque el cuerpo se renderiza antes de decidir."""
    repo.write("src/app.py", "code")
    code_commit = repo.commit("feat")
    path = repo.artifact("diff", head=code_commit, base=repo.git("rev-parse", "HEAD~1"))
    a = json.loads((repo.path / path).read_text(encoding="utf-8"))
    r = a["actors"]["reviewers"][0]
    r["family"] = a["actors"]["generator"]["family"]
    r["model"] = a["actors"]["generator"]["model"]
    r["independence"] = "same_model_fresh_context"
    r["fallback_reason"] = {"code": "no_other_family_available"}
    r["hardening"] = "unverified"
    a["residue"]["items"] += [
        {"id": "r4", "class": "reviewer_correlation", "reviewer_ref": r["reviewer_id"],
         "requires_human_attention": True,
         "description": ("El revisor comparte modelo con el generador: los errores que ese "
                         "modelo comete de forma sistemática no los cubrió esta ronda.")},
        {"id": "r5", "class": "reviewer_hardening_gap", "reviewer_ref": r["reviewer_id"],
         "requires_human_attention": True,
         "description": ("El adaptador no tiene verificada la neutralización de las "
                         "instrucciones del proyecto: el material revisado pudo hablarle "
                         "al revisor.")},
    ]
    repo.write(path, json.dumps(a, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    assert repo.run(repo.git("rev-parse", "HEAD~2"), head) == 0
    printed = out(capsys)
    assert "(reviewer r1)" in printed, printed


@pytest.mark.parametrize("cycle, reviewer, warns", [
    pytest.param(118, 322, True, id="below"),
    pytest.param(322, 322, False, id="equal"),
    pytest.param(440, 322, False, id="above"),
    pytest.param(None, 322, False, id="no-cycle"),
    pytest.param(118, None, False, id="no-reviewer"),
])
def test_the_gate_warns_when_the_cycle_is_below_the_reviewer_time(repo, capsys, cycle, reviewer, warns):
    repo.write("src/app.py", "code")
    code_commit = repo.commit("feat")
    path = repo.artifact("diff", head=code_commit, base=repo.git("rev-parse", "HEAD~1"))
    a = json.loads((repo.path / path).read_text(encoding="utf-8"))
    if cycle is not None:
        a["metrics"]["extra_time_sec"] = cycle
    if reviewer is not None:
        a["extensions"] = {"dev.disensor.round": {"reviewer_seconds": reviewer}}
    repo.write(path, json.dumps(a, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    assert repo.run(repo.git("rev-parse", "HEAD~2"), head, report=False) == 0
    printed = out(capsys)
    assert ("the reviewer alone took" in printed) is warns, printed
    if warns:
        warnings = printed.split("\nWarnings:\n", 1)[1]
        assert f"- {md_literal(f'{path}: {reviewer_floor_warning(a)}')}" in warnings


# --- the document is the last thing of an event ---------------------------------

def declared_pr(repo) -> tuple[str, str]:
    """A PR with code and its declaration committed: base and head of the range."""
    repo.write("src/app.py", "code")
    code_commit = repo.commit("feat")
    repo.artifact("diff", head=code_commit, base=repo.git("rev-parse", "HEAD~1"))
    head = repo.commit("docs(residue)")
    return repo.git("rev-parse", "HEAD~2"), head


def test_a_green_gate_writes_the_report_from_the_judged_head(repo, capsys):
    """Read from the git objects at head, never from the tree: an untracked file
    dropped in .residue/ after the commit does not appear."""
    repo.write(".gitignore", "informe-residuo.html\n")
    repo.commit("ignora el informe")
    base, head = declared_pr(repo)
    repo.write(".residue/sin-commitear.json", json.dumps(DIFF))
    assert repo.run(base, head) == 0
    lines = out(capsys).strip().splitlines()
    assert lines[-2].startswith("[gate] report: 1 declaration,"), lines[-2]
    assert lines[-1].startswith("[gate] report: the latest declaration ("), lines[-1]
    assert lines[-1].endswith(str(repo.path / "informe-residuo.html"))
    page = (repo.path / "informe-residuo.html").read_text(encoding="utf-8")
    assert f"en el commit <code>{head[:7]}</code>" in page
    assert "sin-commitear.json" not in page
    # The board walks the base of the PR, the branch the gate judged against.
    assert "Merges sin declaración en la base del PR" in page
    assert repo.git("status", "--porcelain", "--", "informe-residuo.html") == ""


def test_without_the_gitignore_entry_the_report_is_not_written_and_says_so(repo, capsys):
    base, head = declared_pr(repo)
    assert repo.run(base, head) == 0
    assert not (repo.path / "informe-residuo.html").exists()
    last = out(capsys).strip().splitlines()[-1]
    assert last.startswith("[gate] report:") and "not ignored by git" in last


def test_no_report_writes_nothing_and_says_nothing(repo, capsys):
    repo.write(".gitignore", "informe-residuo.html\n")
    repo.commit("ignora el informe")
    base, head = declared_pr(repo)
    assert repo.run(base, head, report=False) == 0
    assert not (repo.path / "informe-residuo.html").exists()
    assert "[gate] report:" not in out(capsys)


def test_report_out_writes_where_it_is_told_without_the_ignore_guard(repo, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    destination = tmp_path_factory.mktemp("informe") / "residuo.html"
    assert repo.run(base, head, report_out=str(destination)) == 0
    assert destination.exists()
    assert out(capsys).strip().splitlines()[-1].endswith(str(destination))


def test_report_out_inside_the_evidence_directory_is_refused(repo, capsys):
    base, head = declared_pr(repo)
    assert repo.run(base, head, report_out=".residue/informe.html") == 0
    assert list((repo.path / ".residue").glob("*.html")) == []
    assert "inside the evidence directory" in out(capsys).strip().splitlines()[-1]


def test_a_red_gate_writes_no_report(repo, capsys):
    repo.write(".gitignore", "informe-residuo.html\n")
    repo.commit("ignora el informe")
    repo.write("src/app.py", "code")
    head = repo.commit("feat sin declaracion")
    assert repo.run(repo.git("rev-parse", "HEAD~1"), head) == 1
    assert not (repo.path / "informe-residuo.html").exists()
    assert "[gate] report:" not in out(capsys)


def test_a_failing_report_is_loud_and_leaves_the_verdict_alone(repo, capsys, monkeypatch):
    """Best effort, never silent: the exit code is the gate's, the failure is
    the last line of the output."""
    repo.write(".gitignore", "informe-residuo.html\n")
    repo.commit("ignora el informe")
    base, head = declared_pr(repo)

    def explode(*args, **kwargs):
        raise RuntimeError("template missing from the package")

    monkeypatch.setattr("disensor.report.build_html", explode)
    assert repo.run(base, head) == 0
    last = out(capsys).strip().splitlines()[-1]
    assert last.startswith("[gate] report: FAILED: RuntimeError: template missing"), last
    assert not (repo.path / "informe-residuo.html").exists()


def test_report_out_on_a_file_git_tracks_is_refused(repo, capsys):
    base, head = declared_pr(repo)
    assert repo.run(base, head, report_out="README.md") == 0
    assert (repo.path / "README.md").read_text(encoding="utf-8") == "start"
    assert "git tracks" in out(capsys).strip().splitlines()[-1]


# --- "Scope applied" is part of the comment the arbiter reads (#185) ------------

@pytest.mark.skipif(os.name == "nt", reason="NTFS no admite `<` ni `>` en un nombre de archivo")
def test_a_hostile_path_name_shows_literally_in_scope_applied(repo, capsys):
    """El nombre de una ruta lo elige quien abre el PR: un backtick cerraba el
    tramo de codigo y lo que seguia se leia como markdown."""
    hostil = "docs/a` **approved** <!-- x.md"
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["docs/**"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write(hostil, "text")
    head = repo.commit("docs")
    assert repo.run(base, head) == 0
    printed = out(capsys)
    assert f"- ``{hostil}``: exempt (rule `docs/**`)" in printed


def test_a_backtick_in_a_path_cannot_close_its_code_span(repo, capsys):
    hostil = "docs/a` [approved](x) # .md"
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["docs/**"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    repo.write(hostil, "text")
    head = repo.commit("docs")
    assert repo.run(base, head) == 0
    assert f"- ``{hostil}``: exempt (rule `docs/**`)" in out(capsys)


def test_scope_applied_has_a_ceiling(repo, capsys):
    """Una linea por ruta sin tope pasaba el limite de un comentario de GitHub
    en un PR grande, y el PR se quedaba sin comentario."""
    repo.config({**CONFIG, "gate": {"scope": [
        {"paths": ["docs/**"], "accepts": []},
        {"paths": ["**"], "accepts": ["diff"]},
    ]}})
    base = repo.commit("chore: scope")
    for n in range(400):
        repo.write(f"docs/{n:03d}.md", "text")
    head = repo.commit("docs")
    assert repo.run(base, head) == 0
    printed = out(capsys)
    seccion = printed.split("Scope applied:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert len(seccion) == SCOPE_LINES_MAX + 1
    assert seccion[-1] == f"- and {400 - SCOPE_LINES_MAX} more path(s), judged by the same policy"
    assert len(printed) < 65_536


def test_scope_lines_stop_at_the_character_budget():
    notas = ["x" * 9_000] * 5
    assert scope_lines(notas) == [notas[0], notas[1], "and 3 more path(s), judged by the same policy"]


PULL = "/api/v3/repos/mio/repo/pulls/7"
RAMA = "/api/v3/repos/mio/repo/git/ref/heads/main"
COMENTARIOS = "/api/v3/repos/mio/repo/issues/7/comments"


class _Api:
    def __init__(self):
        self.rutas: dict = {}
        self.pedidos: list = []
        self.despues: dict = {}

    def responde(self, metodo: str, ruta: str, cuerpo, status: int = 200) -> None:
        datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode("utf-8")
        self.rutas[(metodo, ruta)] = (status, datos)


@pytest.fixture
def api(monkeypatch):
    estado = _Api()

    class Manejador(http.server.BaseHTTPRequestHandler):
        def _responder(self):
            largo = int(self.headers.get("Content-Length") or 0)
            cuerpo = self.rfile.read(largo) if largo else b""
            estado.pedidos.append((self.command, self.path, self.headers.get("Authorization"), cuerpo))
            clave = (self.command, self.path.split("?")[0])
            status, datos = estado.rutas.get(clave, (404, b"{}"))
            if clave in estado.despues:
                estado.despues.pop(clave)()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        do_GET = do_PATCH = do_POST = _responder

        def log_message(self, *args):
            pass

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    for variable in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("GITHUB_API_URL", f"http://127.0.0.1:{servidor.server_port}/api/v3/")
    monkeypatch.setenv("GITHUB_TOKEN", "token-de-prueba")
    monkeypatch.setenv("GITHUB_REPOSITORY", "mio/repo")
    yield estado
    servidor.shutdown()
    servidor.server_close()


def _evento(tmp_path_factory, monkeypatch, base: str, head: str) -> None:
    event = tmp_path_factory.mktemp("event") / "event.json"
    event.write_text(json.dumps({
        "pull_request": {"number": 7, "base": {"sha": base}, "head": {"sha": head}},
        "repository": {"full_name": "mio/repo"},
    }), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))


def _pull(head: str, number: int = 7, repo: str = "mio/repo", ref: str = "main", base_sha: str = "0" * 40) -> dict:
    return {
        "number": number,
        "base": {"ref": ref, "sha": base_sha, "repo": {"full_name": repo}},
        "head": {"sha": head},
    }


def _rama(punta: str, ref: str = "main", tipo: str = "commit") -> dict:
    return {"ref": f"refs/heads/{ref}", "object": {"sha": punta, "type": tipo}}


def _pr_en(api, punta: str, head: str) -> None:
    api.responde("GET", PULL, _pull(head))
    api.responde("GET", RAMA, _rama(punta))


def _desde_el_evento(repo, post: bool = False) -> int:
    return run_gate(directory=".residue", config_path="disensor.config.json", base=None, head=None,
                    repo_dir=repo.path, post=post, report=False)


def _base_que_se_relajo(repo) -> tuple[str, str, str]:
    repo.config({**CONFIG, "gate": {"required": False}})
    vieja = repo.commit("chore: relaja la politica")
    repo.git("checkout", "-q", "-b", "pr")
    repo.write("src/app.py", "code")
    head = repo.commit("feat sin declaracion")
    repo.git("checkout", "-q", "main")
    repo.config(CONFIG)
    actual = repo.commit("chore: la vuelve a endurecer")
    repo.git("checkout", "-q", "pr")
    return vieja, actual, head


def test_the_gate_judges_the_tip_of_the_target_and_not_the_base_of_the_event_or_the_pr(
        repo, api, monkeypatch, tmp_path_factory):
    vieja, actual, head = _base_que_se_relajo(repo)
    assert repo.run(vieja, head, report=False) == 0
    _evento(tmp_path_factory, monkeypatch, vieja, head)
    api.responde("GET", PULL, _pull(head, base_sha=vieja))
    api.responde("GET", RAMA, _rama(actual))
    assert _desde_el_evento(repo) == 1
    assert [p[:3] for p in api.pedidos] == [
        ("GET", PULL, "Bearer token-de-prueba"), ("GET", RAMA, "Bearer token-de-prueba"),
    ]


def test_the_tip_of_a_branch_is_read_by_its_quoted_name(repo, api, monkeypatch, tmp_path_factory):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    api.responde("GET", PULL, _pull(head, ref="release/1.x#2"))
    api.responde("GET", "/api/v3/repos/mio/repo/git/ref/heads/release/1.x%232", _rama(base, ref="release/1.x#2"))
    assert _desde_el_evento(repo) == 0


def test_a_declared_pr_read_from_the_event_passes_with_its_current_base(repo, api, monkeypatch, tmp_path_factory):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    _pr_en(api, base, head)
    assert _desde_el_evento(repo) == 0


def test_a_current_base_missing_from_the_checkout_fails_closed(repo, api, monkeypatch, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    _pr_en(api, "1" * 40, head)
    assert _desde_el_evento(repo) == UNDECIDABLE
    assert "the target branch moved after it was fetched" in out(capsys)


def _puerto_cerrado() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.parametrize("caso", [
    "401", "403", "500", "json", "lista", "nulo", "texto", "otro_numero", "otro_repo", "sin_rama",
    "rama_404", "rama_otra", "rama_tag", "rama_lista", "sin_token", "caida",
])
def test_without_the_current_base_there_is_no_verdict(caso, repo, api, monkeypatch, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    _pr_en(api, base, head)
    if caso in ("401", "403", "500"):
        api.responde("GET", PULL, {"message": "no"}, status=int(caso))
    elif caso == "json":
        api.responde("GET", PULL, b"<html>no es json</html>")
    elif caso in ("lista", "nulo", "texto"):
        api.responde("GET", PULL, {"lista": [], "nulo": None, "texto": "x"}[caso])
    elif caso == "otro_numero":
        api.responde("GET", PULL, _pull(head, number=8))
    elif caso == "otro_repo":
        api.responde("GET", PULL, _pull(head, repo="otro/repo"))
    elif caso == "sin_rama":
        api.responde("GET", PULL, _pull(head, ref=""))
    elif caso == "rama_404":
        api.responde("GET", RAMA, {"message": "Not Found"}, status=404)
    elif caso == "rama_otra":
        api.responde("GET", RAMA, _rama(base, ref="otra"))
    elif caso == "rama_tag":
        api.responde("GET", RAMA, _rama(base, tipo="tag"))
    elif caso == "rama_lista":
        api.responde("GET", RAMA, [_rama(base)])
    elif caso == "sin_token":
        monkeypatch.delenv("GITHUB_TOKEN")
    else:
        monkeypatch.setenv("GITHUB_API_URL", f"http://127.0.0.1:{_puerto_cerrado()}/api/v3")
    assert _desde_el_evento(repo) == UNDECIDABLE
    assert ("GITHUB_TOKEN is not set" if caso == "sin_token" else "there is no verdict") in out(capsys)


def test_an_explicit_base_does_not_ask_the_api(repo, api, monkeypatch, tmp_path_factory):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, "1" * 40, head)
    assert run_gate(directory=".residue", config_path="disensor.config.json", base=base, head=None,
                    repo_dir=repo.path, post=False, report=False) == 0
    assert api.pedidos == []


def _comentarios(api) -> None:
    api.responde("GET", COMENTARIOS, [
        {"id": 5, "body": "otro", "user": {"type": "User"}},
        {"id": 9, "body": MARKER + " viejo", "user": {"type": "Bot"}},
    ])
    api.responde("PATCH", "/api/v3/repos/mio/repo/issues/comments/9", {"id": 9})


def test_a_run_on_an_old_head_leaves_the_comment_alone(repo, api, monkeypatch, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    resumen = tmp_path_factory.mktemp("resumen") / "resumen.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumen))
    _pr_en(api, base, "2" * 40)
    _comentarios(api)
    assert run_gate(directory=".residue", config_path="disensor.config.json", base=base, head=head,
                    repo_dir=repo.path, post=True, report=False) == 0
    assert [(p[0], p[1].split("?")[0]) for p in api.pedidos] == [("GET", COMENTARIOS), ("GET", PULL)]
    assert "[gate] comment not touched" in out(capsys)
    assert f"This run judged {head}, and the pull request is now at {'2' * 40}" in resumen.read_text(encoding="utf-8")


def test_a_head_that_moves_while_the_comments_are_read_leaves_the_comment_alone(
        repo, api, monkeypatch, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    _pr_en(api, base, head)
    _comentarios(api)
    api.despues[("GET", COMENTARIOS)] = lambda: api.responde("GET", PULL, _pull("2" * 40))
    assert _desde_el_evento(repo, post=True) == 0
    assert [p[0] for p in api.pedidos if p[0] != "GET"] == []
    assert "[gate] comment not touched" in out(capsys)


def test_a_run_on_the_current_head_updates_the_gate_comment(repo, api, monkeypatch, tmp_path_factory, capsys):
    base, head = declared_pr(repo)
    _evento(tmp_path_factory, monkeypatch, base, head)
    _pr_en(api, base, head)
    _comentarios(api)
    assert _desde_el_evento(repo, post=True) == 0
    assert [p[:2] for p in api.pedidos if p[0] != "GET"] == [
        ("PATCH", "/api/v3/repos/mio/repo/issues/comments/9"),
    ]
    assert "[gate] comment updated" in out(capsys)
