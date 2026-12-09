from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from disensor.rules import CURRENT
from test_gate import repo  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "transicion-de-version.py"
SUPERSEDED = "residue/v0.4"

_spec = importlib.util.spec_from_file_location("transicion_de_version", SCRIPT)
transicion = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(transicion)


@pytest.fixture()
def superseded_output(repo, capsys):  # noqa: F811
    base = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", "code")
    code = repo.commit("feat")
    path = repo.artifact("diff", head=code, base=base)
    data = json.loads((repo.path / path).read_text(encoding="utf-8"))
    data["schema"] = SUPERSEDED
    repo.write(path, json.dumps(data, ensure_ascii=False))
    head = repo.commit("docs(residue)")
    exit_code = repo.run(base, head)
    return capsys.readouterr().out, exit_code


def test_the_real_rejection_of_a_superseded_declaration_is_only_the_transition(superseded_output):
    output, code = superseded_output
    assert code == 1
    assert "[G9]" in output and "[G1]" in output
    assert transicion.judge(SUPERSEDED, CURRENT, output, code) == []


def test_another_rejection_next_to_the_transition_fails(superseded_output):
    output, code = superseded_output
    extra = output.replace(transicion.HEADER + " The PR does not declare residue in a valid form:\n",
                           transicion.HEADER + " The PR does not declare residue in a valid form:\n"
                           "- `.residue/x.json`: [G5] the reviewed commit is not in this PR\n", 1)
    assert extra != output
    problems = transicion.judge(SUPERSEDED, CURRENT, extra, code)
    assert len(problems) == 1 and "[G5]" in problems[0]


def test_a_g9_of_another_transition_fails(superseded_output):
    output, code = superseded_output
    problems = transicion.judge("residue/v0.3", CURRENT, output, code)
    assert len(problems) == 1 and "otra transición" in problems[0]


def test_g1_without_the_transition_that_explains_it_fails():
    output = transicion.HEADER + " The PR does not declare residue in a valid form:\n- [G1] no valid declaration\n"
    problems = transicion.judge(SUPERSEDED, CURRENT, output, 1)
    assert any("[G1]" in p for p in problems)
    assert any("sin ningún G9" in p for p in problems)


def run_script(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *args],
                          capture_output=True, text=True, encoding="utf-8")


@pytest.mark.parametrize("code, expected", [(0, 0), (6, 1), (2, 1)])
def test_only_a_verdict_is_judged(tmp_path, code, expected):
    salida = tmp_path / "gate.txt"
    salida.write_text("[gate] FAILED: unexpected error, no verdict\n", encoding="utf-8")
    r = run_script(SUPERSEDED, CURRENT, "failure", str(salida), str(code))
    assert r.returncode == expected, r.stdout


@pytest.mark.parametrize("outcome, expected", [("success", 0), ("failure", 1), ("skipped", 1)])
def test_without_a_change_of_version_the_job_keeps_the_verdict_of_the_action(tmp_path, outcome, expected):
    r = run_script(CURRENT, CURRENT, outcome, str(tmp_path / "no-existe.txt"), "0")
    assert r.returncode == expected, r.stdout
    assert transicion.verdict(CURRENT, CURRENT, outcome, "", 0) == ([] if expected == 0 else [
        f"la Action terminó en {outcome} con el gate fijado y este árbol en la misma versión ({CURRENT})"])


def test_with_a_change_of_version_the_outcome_of_the_action_does_not_decide(superseded_output):
    output, code = superseded_output
    assert transicion.verdict(SUPERSEDED, CURRENT, "failure", output, code) == []
    assert transicion.verdict(SUPERSEDED, CURRENT, "success", output, 6) != []


def test_exit_1_without_the_list_of_rejections_fails():
    assert transicion.judge(SUPERSEDED, CURRENT, "[gate] FAILED\n", 1) == ["exit 1 sin la lista de rechazos"]


def test_the_workflow_reads_current_and_the_venv_the_action_builds():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    rules = (ROOT / "src" / "disensor" / "rules.py").read_text(encoding="utf-8")

    assert r"""current='s/^CURRENT = "\(residue\/v[0-9][0-9.]*\)"$/\1/p'""" in ci
    assert re.findall(r'^CURRENT = "(residue/v[0-9][0-9.]*)"$', rules, re.M) == [CURRENT]
    assert "VENV: ${{ runner.temp }}/disensor-venv" in action
    assert "${{ runner.temp }}/disensor-venv/${{ runner.os == 'Windows' && 'Scripts/python.exe' || 'bin/python' }}" in ci
    assert "BIN: ${{ runner.os == 'Windows' && 'Scripts/python.exe' || 'bin/python' }}" in action
    assert ".github/scripts/transicion-de-version.py" in ci
    assert "continue-on-error: ${{" not in ci
    assert "        continue-on-error: true\n        with:\n          python-version: ${{ matrix.python-version }}" in ci
    assert "OUTCOME: ${{ steps.gate.outcome }}" in ci
    assert '"$FROM" "$TO" "$OUTCOME" "$OUTPUT" "$code"' in ci


PIN_SED = r"""sed -n 's/^ *- uses: NicolasRocchia\/disensor@\([0-9a-f]\{40\}\) .*$/\1/p' .github/workflows/disensor.yml"""
PIN = re.compile(r"^ *- uses: NicolasRocchia/disensor@([0-9a-f]{40}) .*$", re.M)


def test_the_transition_is_measured_against_the_version_of_the_pinned_gate():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert PIN_SED in ci
    assert 'git show "$pin:src/disensor/rules.py"' in ci
    assert '-z "$pin"' in ci, "un pin vacio haria que git show leyera el indice"
    assert "merge-base" not in ci.split("- id: version", 1)[1].split("- id: gate", 1)[0]

    pins = PIN.findall((ROOT / ".github" / "workflows" / "disensor.yml").read_text(encoding="utf-8"))
    assert len(pins) == 1, f"disensor.yml tiene que fijar el gate una sola vez por SHA: {pins}"

    shown = subprocess.run(["git", "show", f"{pins[0]}:src/disensor/rules.py"],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if shown.returncode != 0:
        pytest.skip("el commit fijado no esta en este clon (superficial)")
    assert len(re.findall(r'^CURRENT = "residue/v[0-9][0-9.]*"$', shown.stdout, re.M)) == 1
