from __future__ import annotations

import json
from pathlib import Path

from disensor.commitments import commitments_of
from disensor.render import render_artifact
from disensor.report import Source, aggregate, build_html, read_declarations, render_declarations

EXAMPLES = Path(__file__).resolve().parents[1] / "spec" / "examples"
PLAN = json.loads((EXAMPLES / "example_1_plan_gate.json").read_text(encoding="utf-8"))
DIFF = json.loads((EXAMPLES / "example_2_diff_gate.json").read_text(encoding="utf-8"))
COMMITMENTS, _ = commitments_of(PLAN, "p.json")
WHY = "La ronda de diff no pudo saber si el cambio cumple el compromiso: depende de una migracion aparte."


def copy(data: dict) -> dict:
    return json.loads(json.dumps(data))


def diff_answering() -> dict:
    from disensor.rules import validate_artifact

    d = copy(DIFF)
    uno, dos, tres = COMMITMENTS[0], COMMITMENTS[1], COMMITMENTS[2]
    d["plan_followups"] = [
        {"plan_event": uno.plan_event, "finding": uno.finding, "commitment_hash": uno.commitment_hash,
         "outcome": "confirmed"},
        {"plan_event": dos.plan_event, "finding": dos.finding, "commitment_hash": dos.commitment_hash,
         "outcome": "unanswered", "cause": "not_answered"},
        {"plan_event": tres.plan_event, "finding": tres.finding, "commitment_hash": tres.commitment_hash,
         "outcome": "finding"},
    ]
    d["findings"][0]["plan_origin"] = [{"plan_event": tres.plan_event, "finding": tres.finding}]
    d["residue"]["items"].append({
        "id": f"r{len(d['residue']['items']) + 1}", "class": "execution_gap",
        "gap_reason": "commitment_unanswered", "requires_human_attention": True,
        "plan_origin": [{"plan_event": dos.plan_event, "finding": dos.finding}], "description": WHY,
    })
    assert validate_artifact(d) == []
    return d


def test_the_comment_says_a_plan_leaves_commitments_and_not_closed_findings():
    assert ("Leaves 4 commitment(s) for the diff of this pull request, not closed until it answers them: "
            "h1, h2, h3, h4.") in render_artifact(PLAN)
    v04 = json.loads((EXAMPLES / "v0.4" / "example_1_plan_gate.json").read_text(encoding="utf-8"))
    assert "commitment" not in render_artifact(v04)


def test_the_comment_lists_the_follow_up_by_outcome_and_the_origin_of_each_item():
    texto = render_artifact(diff_answering())
    assert ("Plan follow-up: confirmed: `3f2a9c1e h1`; finding: `3f2a9c1e h3`; "
            "unanswered: `3f2a9c1e h2` (not answered).") in texto
    assert "(commitment h2 of plan `3f2a9c1e`)" in texto


def _html(*declarations: dict) -> str:
    leidas, ilegibles = read_declarations(
        (f"{d['event']['event_id']}.json", json.dumps(d)) for d in declarations)
    assert ilegibles == []
    return render_declarations(aggregate(leidas, ilegibles))


def test_the_report_shows_each_commitment_with_what_the_diff_did_with_it():
    html = _html(PLAN, diff_answering())
    assert "Compromisos para el diff del mismo PR" in html
    assert "confirmado por la ronda de diff (7c8d9e0f)" in html
    assert "sin respuesta del diff: la ronda no lo contestó (7c8d9e0f)" in html
    assert "llevado a un hallazgo del diff (7c8d9e0f)" in html
    assert html.count("sin seguimiento en estas declaraciones") == 1
    assert "Seguimiento de los planes" in html
    assert "compromisos h2 del plan 3f2a9c1e" in html
    assert "compromiso de origen</b>h3 del plan 3f2a9c1e" in html


def test_a_plan_alone_says_its_commitments_have_no_follow_up_and_what_closed_in_the_plan():
    plan = copy(PLAN)
    plan["findings"][1]["fix_verification"] = {"type": "closed_in_plan", "reference": "Cerrado en el plan."}
    html = _html(plan)
    assert html.count("sin seguimiento en estas declaraciones") == 3
    assert "cerrados en el plan" in html


def test_the_whole_report_counts_an_unanswered_commitment_among_the_gaps():
    leidas, ilegibles = read_declarations(
        (f"{d['event']['event_id']}.json", json.dumps(d)) for d in (PLAN, diff_answering()))
    html = build_html(leidas, ilegibles, Source(directory=".residue"))
    assert "1 compromiso del plan sin respuesta" in html
