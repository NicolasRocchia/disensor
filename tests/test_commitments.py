from __future__ import annotations

import copy
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from disensor.commitments import (
    canonical_bytes,
    commitment_hash,
    commitments_of,
    plan_commitments,
    project,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "spec" / "examples"


def load(name: str, version: str | None = None) -> dict:
    base = EXAMPLES / version if version else EXAMPLES
    return json.loads((base / name).read_text(encoding="utf-8"))


@pytest.fixture()
def plan():
    return load("example_1_plan_gate.json")


def test_the_projection_keeps_what_the_diff_has_to_carry_out(plan):
    h = plan["findings"][0]
    p = project(plan["event"]["event_id"], h)
    assert "remedy_adjustment" in h
    assert set(p) == {"plan_event", "finding"} | (set(h) & {"title", "description", "location", "remedy_adjustment"})
    assert p["finding"] == "h1"


def test_the_canonical_form_is_pinned():
    p = {"plan_event": "3f2a9c1e-8b4d-4e6a-9c7f-1a2b3c4d5e6f", "finding": "h1",
         "title": "Índice único por unidad", "description": "línea uno\nlínea dos \"citada\""}
    assert canonical_bytes(p) == (
        '{"description":"línea uno\\nlínea dos \\"citada\\"","finding":"h1",'
        '"plan_event":"3f2a9c1e-8b4d-4e6a-9c7f-1a2b3c4d5e6f","title":"Índice único por unidad"}'
    ).encode("utf-8")
    assert commitment_hash(p) == "sha256:" + hashlib.sha256(canonical_bytes(p)).hexdigest()


def test_what_the_diff_does_not_carry_out_does_not_move_the_fingerprint(plan):
    found, _ = commitments_of(plan, "p.json")
    before = {c.pair: c.commitment_hash for c in found}
    changed = copy.deepcopy(plan)
    h = changed["findings"][0]
    h["severity"] = "info"
    h["verification"]["detail"] = "Otro detalle de la verificacion, mas largo."
    del h["fix_verification"]
    found, _ = commitments_of(changed, "p.json")
    assert {c.pair: c.commitment_hash for c in found} == before


def test_what_the_diff_carries_out_moves_the_fingerprint(plan):
    found, _ = commitments_of(plan, "p.json")
    before = found[0].commitment_hash
    plan["findings"][0]["description"] += " Y algo mas."
    found, _ = commitments_of(plan, "p.json")
    assert found[0].commitment_hash != before


def test_only_incorporated_findings_that_did_not_close_in_the_plan_are_commitments(plan):
    plan["findings"][1]["fix_verification"] = {"type": "closed_in_plan", "reference": "Cerrado en el plan."}
    found, diagnostics = commitments_of(plan, "p.json")
    assert [c.finding for c in found] == ["h1", "h3", "h4"]
    assert diagnostics == []


def test_a_v04_plan_and_a_diff_leave_no_commitments():
    assert commitments_of(load("example_1_plan_gate.json", "v0.4"), "p.json") == ([], [])
    assert commitments_of(load("example_2_diff_gate.json"), "d.json") == ([], [])


def test_a_minimized_plan_says_why_it_leaves_none(plan):
    plan["profile"] = "minimized"
    found, diagnostics = commitments_of(plan, "p.json")
    assert found == []
    assert [d.reason for d in diagnostics] == ["minimized"]


def test_a_commitment_without_a_fingerprint_is_a_diagnostic_and_not_a_crash(plan):
    plan["findings"][0]["description"] = "texto con un surrogate " + chr(0xD800) + " aislado"
    found, diagnostics = commitments_of(plan, "p.json")
    assert [c.finding for c in found] == ["h2", "h3", "h4"]
    assert [(d.reason, d.path) for d in diagnostics] == [("unhashable", "p.json")]


def git(path: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, check=True).stdout.strip()


def test_the_plans_of_a_range_in_order_with_what_could_not_be_read(tmp_path, plan):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@t")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("x", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    for n in range(5, 11):
        plan["findings"].append({**copy.deepcopy(plan["findings"][0]), "id": f"h{n + 2}"})
    plan["metrics"]["counts"]["total_findings"] = len(plan["findings"])
    plan["metrics"]["counts"]["valid"]["incorporated"] += 6
    event = plan["event"]["event_id"]
    residue = tmp_path / ".residue"
    residue.mkdir()
    (residue / f"{event}.json").write_text(json.dumps(plan), encoding="utf-8")
    (residue / "roto.json").write_text("{", encoding="utf-8")
    (residue / "otro.json").write_text('{"auth": false}', encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "plan")
    paths = [f".residue/{event}.json", ".residue/roto.json", ".residue/otro.json"]
    found, diagnostics = plan_commitments(paths, git(tmp_path, "rev-parse", "HEAD"), tmp_path)
    assert [c.finding for c in found] == ["h1", "h2", "h3", "h4", "h7", "h8", "h9", "h10", "h11", "h12"]
    assert all(c.path == f".residue/{event}.json" for c in found)
    assert sorted((d.path, d.reason) for d in diagnostics) == [
        (".residue/otro.json", "invalid"), (".residue/roto.json", "unreadable")]
