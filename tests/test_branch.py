"""What the branch shows: merges that demanded a review and carry no declaration.

Real git repositories, real merges, dated on purpose: the period starts at the
oldest declaration's `created_at`, so commits are dated around it. Everything
the module reads comes from git objects at the tip, never from the working
tree, and the tests for the untracked file and the shallow clone exist to
keep it that way.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from disensor.branch import Coverage, branch_coverage
from disensor.report import branch_of_directory, build_html, read_directory, read_tree, Source

EXAMPLES = Path(__file__).resolve().parents[1] / "spec" / "examples"
DIFF = json.loads((EXAMPLES / "example_2_diff_gate.json").read_text(encoding="utf-8"))  # created 2026-07-15
PLAN = json.loads((EXAMPLES / "example_1_plan_gate.json").read_text(encoding="utf-8"))
BEFORE, AFTER = "2026-06-01T12:00:00+00:00", "2026-08-01T12:00:00+00:00"


class Repo:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "branch@test")
        self.git("config", "user.name", "branch")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str, date: str | None = None) -> str:
        env = dict(os.environ)
        if date:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        r = subprocess.run(["git", *args], cwd=self.path, capture_output=True, text=True, check=False, env=env)
        if r.returncode != 0:
            raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
        return r.stdout.strip()

    def write(self, relpath: str, content: str = "x") -> None:
        p = self.path / relpath
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def commit(self, message: str, date: str = AFTER) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, date=date)
        return self.git("rev-parse", "HEAD")

    def artifact(self, head: str, name: str = "decl", gate: str = "diff", level: str = "B",
                 event_id: str | None = None) -> str:
        """A valid declaration of `head`, named after its event id as G8 demands. Returns its path."""
        data = json.loads(json.dumps(DIFF if gate == "diff" else PLAN))
        data["event"]["event_id"] = event_id or f"{abs(hash((head, name))) % 10**8:08d}-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
        data["event"]["gate"] = gate
        data["event"]["head_commit"] = head
        data["event"]["criticality_level"] = level
        if gate == "diff":
            data["event"]["base_commit"] = self.git("rev-parse", "main")
        else:
            data["event"].pop("base_commit", None)
        path = f".residue/{data['event']['event_id']}.json"
        self.write(path, json.dumps(data, ensure_ascii=False))
        return path

    def branch_merge(self, name: str, message: str, date: str = AFTER, *, files: dict[str, str],
                     declare: str | None = None) -> str:
        """A side branch with `files`, optionally a declaration anchored to its
        code commit (`declare` says how: 'full' or 'short' head of a diff
        declaration, 'plan' for a plan declaration), merged into main with a
        merge commit. Returns the merge oid."""
        self.git("switch", "-q", "-c", name)
        for path, content in files.items():
            self.write(path, content)
        code = self.commit(f"{name}: code", date)
        if declare:
            self.artifact(code[:7] if declare == "short" else code, name=name,
                          gate="plan" if declare == "plan" else "diff")
            self.commit(f"{name}: declaration", date)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", message, name, date=date)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path) -> Repo:
    r = Repo(tmp_path / "repo")
    r.write("disensor.config.json", json.dumps({
        "criticality_level": "B", "level_A_enabled": False,
        "gate": {"required": True, "scope": [{"paths": ["docs/**"], "accepts": []}]},
    }))
    r.write("src/app.py", "print(1)")
    r.commit("start", BEFORE)
    return r


def coverage_of(repo: Repo, ref: str = "main", **kw) -> Coverage:
    return branch_coverage(ref, ".residue", "disensor.config.json", repo.path, **kw)


def test_each_kind_of_merge_lands_where_the_policy_and_the_declarations_put_it(repo):
    early = repo.branch_merge("early", "merge before any declaration", BEFORE, files={"src/a.py": "a"})
    covered = repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    short = repo.branch_merge("short", "merge with an abbreviated head", files={"src/c.py": "c"}, declare="short")
    uncovered = repo.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    repo.branch_merge("exempt", "merge of docs only", files={"docs/x.md": "x"})
    repo.write("src/direct.py", "direct")
    direct = repo.commit("direct push", AFTER)
    c = coverage_of(repo)
    assert c.error is None and c.tip == repo.git("rev-parse", "main")
    # The period opens at the merge that brought the first valid declaration,
    # in the order of the branch: the date the declaration claims decides nothing.
    assert c.since_oid == covered and c.since.isoformat() == "2026-08-01"
    assert c.required and c.declarations == 2
    assert (c.merges, c.covered, c.exempt, c.before) == (3, 2, 1, 1)
    assert [row["oid"] for row in c.uncovered] == [uncovered]
    assert c.uncovered[0]["demanding"] == 1 and c.uncovered[0]["code"] == "scope_demands"
    assert (c.direct_demanding, c.direct_with_declaration, c.direct_exempt) == (1, 0, 0)
    assert [row["oid"] for row in c.direct_recent] == [direct]
    assert early not in {row["oid"] for row in c.uncovered} and covered != short


def test_the_independence_floor_of_today_judges_the_merges_of_before(repo):
    path = repo.path / "disensor.config.json"
    repo.branch_merge("other", "merge reviewed by another family", files={"src/b.py": "b"}, declare="full")
    repo.git("switch", "-q", "-c", "own")
    repo.write("src/c.py", "c")
    declared = repo.path / repo.artifact(repo.commit("own: code"), name="own")
    data = json.loads(declared.read_text(encoding="utf-8"))
    generator = data["actors"]["generator"]
    data["actors"]["reviewers"][0] |= {
        "family": generator["family"], "model": generator["model"],
        "independence": "same_model_fresh_context", "fallback_reason": {"code": "no_other_family_available"},
    }
    data["residue"]["items"].append({
        "id": "r9", "class": "reviewer_correlation", "reviewer_ref": "r1", "requires_human_attention": True,
        "description": "El revisor comparte modelo con el generador y sus errores sistematicos no se cubrieron.",
    })
    declared.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    repo.commit("own: declaration")
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge reviewed by its own family", "own", date=AFTER)
    own = repo.git("rev-parse", "HEAD")
    assert (coverage_of(repo).covered, coverage_of(repo).uncovered) == (2, [])

    config = json.loads(path.read_text(encoding="utf-8"))
    config["gate"]["minimum_independence"] = "cross_family"
    path.write_text(json.dumps(config), encoding="utf-8")
    repo.commit("raise the floor")
    after = coverage_of(repo)
    assert after.covered == 1
    assert [row["oid"] for row in after.uncovered] == [own]


def test_a_merge_that_rewrites_evidence_is_counted_and_marked(repo):
    repo.branch_merge("first", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    decl = next((repo.path / ".residue").glob("*.json"))
    rewritten = repo.branch_merge("rewrite", "merge that edits the record", files={
        str(decl.relative_to(repo.path)).replace("\\", "/"): decl.read_text(encoding="utf-8") + "\n",
        "src/e.py": "e",
    })
    c = coverage_of(repo)
    assert c.mutated == 1
    assert [row["oid"] for row in c.uncovered] == [rewritten]
    assert c.uncovered[0]["mutations"] == 1


def test_an_untracked_declaration_in_the_working_tree_covers_nothing(repo):
    """The command displays the directory as it is on disk; the walk reads the
    tip. A shape-valid file dropped in the directory, anchored to the side
    commit of an uncovered merge, changes nothing in the panel."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    uncovered = repo.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    side = repo.git("rev-parse", f"{uncovered}^2")
    repo.artifact(side, name="untracked-and-uncommitted")
    assert repo.git("status", "--porcelain").startswith("??")
    c = coverage_of(repo)
    assert c.error is None and c.declarations == 1
    assert [row["oid"] for row in c.uncovered] == [uncovered]


def test_a_committed_file_that_does_not_validate_covers_nothing(repo):
    """The report admits any file with the shape of a declaration, on purpose;
    coverage does not. A committed JSON with a head_commit and nothing else
    of a declaration, anchored to the side commit of an uncovered merge,
    leaves the merge uncovered and is counted as a file that does not
    validate. Found by the reviewer of the round that declared this change."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    uncovered = repo.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    side = repo.git("rev-parse", f"{uncovered}^2")
    repo.write(".residue/bogus.json", json.dumps({
        "schema": "bogus", "event": {"created_at": "2026-01-01T00:00:00Z", "head_commit": side},
    }))
    repo.write("src/z.py", "z")   # an ordinary path too, so the commit demands a review
    bogus = repo.commit("direct push of code and a file that is not a declaration", AFTER)
    c = coverage_of(repo)
    assert c.error is None
    assert (c.declarations, c.invalid) == (1, 1)
    assert c.since.isoformat() == "2026-08-01"          # the bogus file opens no period
    assert [row["oid"] for row in c.uncovered] == [uncovered]
    # The direct commit demanded a review and added a file under the evidence
    # directory that is not a declaration: neither the row nor the count says
    # it declared anything.
    assert [(row["oid"], row["declares"]) for row in c.direct_recent] == [(bogus, False)]
    assert (c.direct_demanding, c.direct_with_declaration, c.direct_exempt) == (1, 0, 0)


def test_a_declaration_the_gate_would_reject_covers_nothing(repo):
    """Anchoring is not admissibility. A plan declaration anchored to a PR
    whose paths accept only a diff review is one the gate rejects under G6
    and G7, and the board judges the merge the way the gate judged the PR.
    Found by the reviewer of the round that declared this change."""
    repo.branch_merge("covered", "merge with a diff declaration", files={"src/b.py": "b"}, declare="full")
    rejected = repo.branch_merge("plan-only", "merge with a plan declaration on diff-only paths",
                                 files={"src/change.py": "c"}, declare="plan")
    c = coverage_of(repo)
    assert c.error is None and c.declarations == 2
    assert (c.merges, c.covered) == (2, 1)
    assert [row["oid"] for row in c.uncovered] == [rejected]
    assert c.uncovered[0]["declares"] and "[G6]" in c.uncovered[0]["reason"]
    # A stale declaration is rejected the same way: the code changed after the review.
    repo.git("switch", "-q", "-c", "stale")
    repo.write("src/s.py", "s")
    code = repo.commit("stale: code", AFTER)
    repo.artifact(code, name="stale")
    repo.commit("stale: declaration", AFTER)
    repo.write("src/s.py", "changed after the review")
    repo.commit("stale: change after the review", AFTER)
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge with a stale declaration", "stale", date=AFTER)
    stale = repo.git("rev-parse", "HEAD")
    c = coverage_of(repo)
    assert {row["oid"] for row in c.uncovered} == {rejected, stale}
    assert any("[G6]" in row["reason"] and "stale" in row["reason"] for row in c.uncovered)


def test_a_declaration_the_gate_rejects_on_its_own_checks_covers_nothing(repo):
    """Schema validity and coverage are not the whole gate: a declaration at
    level C in a level B repository is rejected by G2 before coverage is even
    looked at. The walk applies the gate's own per-artifact checks, and the
    row names the error the gate would have printed. Found by the reviewer of
    the round that declared this change."""
    from disensor.gate import run_gate
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    base = repo.git("rev-parse", "main")
    repo.git("switch", "-q", "-c", "level-c")
    repo.write("src/c.py", "c")
    code = repo.commit("level-c: code", AFTER)
    repo.artifact(code, name="level-c", level="C")
    head = repo.commit("level-c: declaration at another level", AFTER)
    assert run_gate(".residue", "disensor.config.json", base, head, repo.path, post=False, report=False) == 1
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge with a declaration at level C", "level-c", date=AFTER)
    wrong_level = repo.git("rev-parse", "HEAD")
    c = coverage_of(repo)
    assert (c.merges, c.covered) == (2, 1)
    assert [row["oid"] for row in c.uncovered] == [wrong_level]
    assert c.uncovered[0]["declares"] and "[G2]" in c.uncovered[0]["reason"]


def test_an_exempt_merge_is_still_judged_on_the_declarations_it_adds(repo):
    """Que todas las rutas esten exentas no exime a la declaracion que el PR
    agrega: el gate la valida igual y rechaza el PR si no pasa, y el recorrido
    contaba ese merge como exento sin leerla (#205)."""
    from disensor.gate import run_gate
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")

    def docs_only(name: str, declaration) -> tuple[str, int]:
        base = repo.git("rev-parse", "main")
        repo.git("switch", "-q", "-c", name)
        repo.write(f"docs/{name}.md", name)
        code = repo.commit(f"{name}: docs", AFTER)
        declaration(code)
        head = repo.commit(f"{name}: declaration", AFTER)
        verdict = run_gate(".residue", "disensor.config.json", base, head, repo.path, post=False, report=False)
        repo.git("switch", "-q", "main")
        repo.git("merge", "-q", "--no-ff", "-m", f"merge {name}", name, date=AFTER)
        return repo.git("rev-parse", "HEAD"), verdict

    _valid, verdict = docs_only("exempt-declared", lambda code: repo.artifact(code, name="ok"))
    assert verdict == 0
    wrong_level, verdict = docs_only("exempt-level-c", lambda code: repo.artifact(code, name="c", level="C"))
    assert verdict == 1
    not_json, verdict = docs_only("exempt-not-json", lambda code: repo.write(
        ".residue/99999999-1a2b-4c3d-8e5f-6a7b8c9d0e1f.json", "{ this is not valid json"))
    assert verdict == 1

    c = coverage_of(repo)
    assert c.error is None
    assert (c.covered, c.exempt) == (1, 1)
    assert [row["oid"] for row in c.uncovered] == [not_json, wrong_level]
    by_oid = {row["oid"]: row for row in c.uncovered}
    assert by_oid[wrong_level]["code"] == "all_exempt" and "[G2]" in by_oid[wrong_level]["reason"]
    assert by_oid[wrong_level]["declares"] and by_oid[wrong_level]["demanding"] == 0
    assert "invalid JSON" in by_oid[not_json]["reason"]


def test_a_declaration_the_gate_rejects_fails_the_merge_even_next_to_one_that_covers_it(repo):
    """El gate rechaza el PR por cualquier declaracion que no admite, no solo
    cuando falta cobertura: con otra declaracion valida que cubria el cambio,
    el recorrido contaba el merge como cubierto (#205)."""
    from disensor.gate import run_gate
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    base = repo.git("rev-parse", "main")
    repo.git("switch", "-q", "-c", "two")
    repo.write("src/two.py", "two")
    code = repo.commit("two: code", AFTER)
    repo.artifact(code, name="good")
    repo.artifact(code, name="level-c", level="C")
    head = repo.commit("two: a declaration that covers and one at another level", AFTER)
    assert run_gate(".residue", "disensor.config.json", base, head, repo.path, post=False, report=False) == 1
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge two", "two", date=AFTER)
    merged = repo.git("rev-parse", "HEAD")
    c = coverage_of(repo)
    assert (c.merges, c.covered) == (2, 1)
    assert [row["oid"] for row in c.uncovered] == [merged]
    assert "[G2]" in c.uncovered[0]["reason"]


def test_a_file_in_a_subdirectory_of_the_evidence_is_not_a_record_the_walk_has_to_read(repo):
    """La misma lectura que el gate: un `.json` en un subdirectorio de la
    evidencia entro como cambio ordinario y no es historia. Si no parsea, no
    deja sin cobertura a los merges que vienen despues (#204)."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    repo.write(".residue/sub/notes.json", "{ this is not valid json")
    repo.commit("a file under a subdirectory of the evidence", AFTER)
    repo.branch_merge("after", "merge with a declaration, after the file", files={"src/c.py": "c"}, declare="full")
    c = coverage_of(repo)
    assert c.error is None
    assert (c.merges, c.covered, c.uncovered) == (2, 2, [])


def test_an_exempt_merge_without_a_declaration_is_still_judged_on_the_history_it_lands_on(repo):
    """El gate lee la historia de la punta del destino en todos los PR, tambien
    en el que solo toca rutas exentas y no agrega declaraciones, y lo rechaza si
    un archivo no se puede leer. El recorrido lo contaba como exento (#230)."""
    from disensor.gate import run_gate
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    clean = repo.branch_merge("docs-before", "merge of docs only", files={"docs/a.md": "a"})
    repo.write(".residue/legacy.json", "{ this is not valid json")
    base = repo.commit("a file that does not parse, straight under the evidence", AFTER)
    repo.git("switch", "-q", "-c", "docs-after")
    repo.write("docs/b.md", "b")
    head = repo.commit("docs-after: docs", AFTER)
    assert run_gate(".residue", "disensor.config.json", base, head, repo.path, post=False, report=False) == 1
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge of docs only, after the file", "docs-after", date=AFTER)
    after = repo.git("rev-parse", "HEAD")
    c = coverage_of(repo)
    assert c.error is None
    assert (c.covered, c.exempt) == (1, 1)
    assert [row["oid"] for row in c.uncovered] == [after] and clean != after
    row = c.uncovered[0]
    assert row["code"] == "all_exempt" and not row["declares"]
    assert "[G8]" in row["reason"] and "legacy.json" in row["reason"]


def test_a_symlink_named_like_a_declaration_is_not_a_record_the_walk_has_to_read(repo):
    """La misma lectura que el gate, lugar y tipo: un symlink bajo la evidencia
    entro como cambio ordinario y no es historia. No deja sin cobertura a los
    merges que vienen despues (#231)."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    target = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo.path, input=b"../src/app.py",
                            capture_output=True, check=True).stdout.decode("ascii").strip()
    repo.git("update-index", "--add", "--cacheinfo", f"120000,{target},.residue/link.json")
    repo.git("commit", "-q", "-m", "a symlink named like a declaration", date=AFTER)
    repo.git("checkout", "-q", "--", ".residue/link.json")
    repo.branch_merge("after", "merge with a declaration, after the symlink", files={"src/c.py": "c"}, declare="full")
    assert repo.git("ls-tree", "main", "--", ".residue/link.json").split()[0] == "120000"
    c = coverage_of(repo)
    assert c.error is None
    assert (c.merges, c.covered, c.uncovered) == (2, 2, [])


def symlink_holding_a_declaration(repo: Repo) -> str:
    """Commits on main a symlink under the evidence whose blob is a valid declaration. Returns its path."""
    path = repo.artifact(repo.git("rev-parse", "main"), name="linked")
    blob = repo.git("hash-object", "-w", "--", path)
    (repo.path / path).unlink()
    repo.git("update-index", "--add", "--cacheinfo", f"120000,{blob},{path}")
    repo.git("commit", "-q", "-m", "a symlink whose target text is a declaration", date=AFTER)
    assert repo.git("ls-tree", "main", "--", path).split()[0] == "120000"
    return path


def test_a_symlink_holding_a_declaration_is_evidence_for_neither_the_panel_nor_the_report(repo):
    """Git entrega el blob de un symlink como cualquier otro, y el texto de su
    destino puede ser una declaracion valida. El gate no lo admite como
    evidencia, asi que ni el panel lo cuenta ni el informe lo muestra."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    symlink_holding_a_declaration(repo)
    c = coverage_of(repo)
    assert c.error is None
    assert (c.declarations, c.invalid) == (1, 0)
    declarations, unreadable = read_tree(repo.git("rev-parse", "main"), ".residue", repo.path)
    assert len(declarations) == 1 and unreadable == []


def test_a_symlink_holding_a_declaration_is_no_declaration_at_the_tip(repo):
    symlink_holding_a_declaration(repo)
    c = coverage_of(repo)
    assert c.error is not None and "no valid declaration at the tip" in c.error


def test_an_event_id_recorded_on_the_target_after_the_branch_was_created_is_taken(repo):
    """G8 reads the ids from the target as it was when the PR merged, its
    first parent, not from the merge base: a long-lived branch that reuses an
    id another PR recorded meanwhile is rejected by the gate, and the walk
    says the same. Found by the reviewer of the round that declared this
    change."""
    from disensor.gate import run_gate
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    repo.git("switch", "-q", "-c", "feature")
    repo.write("src/f.py", "f")
    repo.commit("feature: code", AFTER)
    repo.git("switch", "-q", "main")
    repo.git("switch", "-q", "-c", "other")
    repo.write("src/o.py", "o")
    other_code = repo.commit("other: code", AFTER)
    taken = Path(repo.artifact(other_code, name="other")).stem
    repo.commit("other: declaration", AFTER)
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge other, recording the id", "other", date=AFTER)
    target = repo.git("rev-parse", "main")
    repo.git("switch", "-q", "feature")
    # The same file, byte for byte, so git merges the two adds without a
    # conflict and the reuse reaches the gate and the walk: a different
    # content under the same name would stop at a git conflict instead.
    repo.write(f".residue/{taken}.json", repo.git("show", f"main:.residue/{taken}.json"))
    head = repo.commit("feature: declaration reusing the id", AFTER)
    assert run_gate(".residue", "disensor.config.json", target, head, repo.path, post=False, report=False) == 1
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge feature with a reused id", "feature", date=AFTER)
    reused = repo.git("rev-parse", "HEAD")
    c = coverage_of(repo)
    assert (c.merges, c.covered) == (3, 2)
    assert [row["oid"] for row in c.uncovered] == [reused]
    assert "[G8]" in c.uncovered[0]["reason"] and "already exists" in c.uncovered[0]["reason"]


def test_an_octopus_merge_is_listed_as_uncovered_instead_of_judged_by_one_parent(repo):
    """A merge with more than two parents closes several branches at once; the
    gate judges one PR of one branch. Judging only the second parent would
    leave the others out of G6 and G7 and call the merge covered, so the
    board fails closed and lists it. Found by the reviewer of the round that
    declared this change."""
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    repo.git("switch", "-q", "-c", "reviewed")
    repo.write("src/reviewed.py", "r")
    code = repo.commit("reviewed: code", AFTER)
    repo.artifact(code, name="reviewed")
    repo.commit("reviewed: declaration", AFTER)
    repo.git("switch", "-q", "main")
    repo.git("switch", "-q", "-c", "unreviewed")
    repo.write("src/unreviewed.py", "u")
    repo.commit("unreviewed: code", AFTER)
    repo.git("switch", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "octopus of both", "reviewed", "unreviewed", date=AFTER)
    octopus = repo.git("rev-parse", "HEAD")
    assert len(repo.git("rev-list", "--parents", "-n1", "HEAD").split()) == 4  # itself plus three parents
    c = coverage_of(repo)
    assert (c.merges, c.covered) == (2, 1)
    assert [(row["oid"], row["code"]) for row in c.uncovered] == [(octopus, "octopus")]
    assert "3 padres" in c.uncovered[0]["reason"]


def test_a_declaration_dated_in_the_future_moves_no_merge_out_of_the_period(repo):
    """The schema accepts any RFC 3339 date-time, so a valid declaration can
    claim a date after every merge of the branch. The period is opened by the
    commit that brought the first valid declaration, in the order of the
    branch, so that date hides nothing. Found by the reviewer of the round
    that declared this change."""
    covered = repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    uncovered = repo.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    data = json.loads(json.dumps(DIFF))
    data["event"]["event_id"] = "f0f0f0f0-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
    data["event"]["created_at"] = "2027-01-01T00:00:00Z"
    data["event"]["head_commit"] = repo.git("rev-parse", f"{covered}^2")
    data["event"]["base_commit"] = repo.git("rev-parse", "main")
    repo.write(f".residue/{data['event']['event_id']}.json", json.dumps(data, ensure_ascii=False))
    repo.commit("a valid declaration that claims a future date", AFTER)
    c = coverage_of(repo)
    assert c.error is None and c.declarations == 2
    assert c.since_oid == covered and c.since.isoformat() == "2026-08-01"
    assert [row["oid"] for row in c.uncovered] == [uncovered]
    assert c.before == 0


def test_the_command_judges_the_merges_by_the_configuration_the_gate_runs_with(tmp_path, monkeypatch):
    """A repository that runs the gate with --config names the same file to the
    report, or the board would apply a policy the gate never read: here the
    root file relaxes the gate and the real policy, elsewhere, requires it.
    Found by the reviewer of the round that declared this change."""
    from disensor.cli import build_parser
    r = Repo(tmp_path / "custom")
    r.write("disensor.config.json", json.dumps({"criticality_level": "B", "level_A_enabled": False,
                                                "gate": {"required": False}}))
    r.write("policy/disensor.json", json.dumps({"criticality_level": "B", "level_A_enabled": False,
                                                "gate": {"required": True}}))
    r.commit("start", BEFORE)
    r.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    uncovered = r.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    monkeypatch.chdir(r.path)
    args = build_parser().parse_args(["report", "--quiet", "--branch", "main", "--config", "policy/disensor.json"])
    assert args.func(args) == 0
    page = (r.path / "informe-residuo.html").read_text(encoding="utf-8")
    assert uncovered[:8] in page and "policy/disensor.json" in page
    args = build_parser().parse_args(["report", "--quiet", "--branch", "main", "--out", "relaxed.html"])
    assert args.func(args) == 0
    relaxed = (r.path / "relaxed.html").read_text(encoding="utf-8")
    assert "no exigida" in relaxed and uncovered[:8] not in relaxed
    # The same spelling rules as the gate's --config: a Windows-spelled relative
    # path is canonicalised, an absolute one is refused with the gate's message
    # and the panel says so, never a made-up zero.
    args = build_parser().parse_args(["report", "--quiet", "--branch", "main", "--out", "spelled.html",
                                      "--config", "policy\\disensor.json"])
    assert args.func(args) == 0
    page = (r.path / "spelled.html").read_text(encoding="utf-8")
    assert uncovered[:8] in page and "policy/disensor.json" in page and "sin calcular" not in page
    args = build_parser().parse_args(["report", "--quiet", "--branch", "main", "--out", "absolute.html",
                                      "--config", str(r.path / "policy" / "disensor.json")])
    assert args.func(args) == 0
    board = (r.path / "absolute.html").read_text(encoding="utf-8")
    board = board[board.index('id="v-tablero"'):]
    assert "sin calcular" in board and "repository" in board


def test_gate_not_required_lists_no_merge_as_missing(tmp_path):
    r = Repo(tmp_path / "relaxed")
    r.write("disensor.config.json", json.dumps({"criticality_level": "B", "level_A_enabled": False,
                                                "gate": {"required": False}}))
    r.commit("start", BEFORE)
    r.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    r.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    c = coverage_of(r)
    assert c.error is None and not c.required
    assert (c.merges, c.covered, c.uncovered) == (2, 1, [])


def test_a_range_with_no_common_gate_is_listed_with_its_code(tmp_path):
    r = Repo(tmp_path / "split")
    r.write("disensor.config.json", json.dumps({"criticality_level": "B", "level_A_enabled": False, "gate": {
        "required": True,
        "scope": [{"paths": ["plans/**"], "accepts": ["plan"]}, {"paths": ["src/**"], "accepts": ["diff"]}],
    }}))
    r.commit("start", BEFORE)
    r.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    split = r.branch_merge("split", "merge across two gates", files={"plans/p.md": "p", "src/s.py": "s"})
    c = coverage_of(r)
    assert [(row["oid"], row["code"]) for row in c.uncovered] == [(split, "no_common_gate")]


def test_the_walk_asks_for_one_more_commit_than_it_keeps(repo):
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    total = int(repo.git("rev-list", "--first-parent", "--count", "main"))
    assert total == 2
    assert coverage_of(repo, limit=2).truncated is False
    assert coverage_of(repo, limit=1).truncated is True


def test_what_cannot_be_computed_says_why_and_never_fakes_a_zero(repo, tmp_path):
    assert "no valid declaration" in coverage_of(repo).error         # no declaration yet: no period
    assert coverage_of(repo, ref="no-such-branch").error             # a ref git cannot resolve
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", repo.path.as_uri(), str(shallow)], check=True)
    c = branch_coverage("HEAD", ".residue", "disensor.config.json", shallow)
    assert c.error and "shallow" in c.error
    assert branch_of_directory(tmp_path / "nowhere", "HEAD") is None


def test_the_board_shows_the_panel_and_the_fourth_figure(repo):
    repo.branch_merge("covered", "merge with a declaration", files={"src/b.py": "b"}, declare="full")
    uncovered = repo.branch_merge("uncovered", "merge without a declaration", files={"src/d.py": "d"})
    declarations, unreadable = read_directory(repo.path / ".residue")
    c = coverage_of(repo)
    page = build_html(declarations, unreadable, Source(directory=".residue"), c)
    board = page[page.index('id="v-tablero"'):page.index("</main>")]
    assert '<span class="rotulo">Merges sin declaración</span><span class="valor">1<small>de 2</small></span>' in board
    assert "Merges sin declaración en main" in board
    assert uncovered[:8] in board and "merge without a declaration" in board
    assert "Mide declaraciones, no corridas del gate" in board
    without = build_html(declarations, unreadable, Source(directory=".residue"))
    assert "sin calcular" in without[without.index('id="v-tablero"'):]
