from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from disensor.rules import validate_artifact

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "spec" / "examples"
PLAN_EVENT = "3f2a9c1e-8b4d-4e6a-9c7f-1a2b3c4d5e6f"


def load(name: str, version: str | None = None) -> dict:
    base = EXAMPLES / version if version else EXAMPLES
    return json.loads((base / name).read_text(encoding="utf-8"))


@pytest.fixture()
def plan():
    return load("example_1_plan_gate.json")


@pytest.fixture()
def diff():
    return load("example_2_diff_gate.json")


def rules_of(artifact: dict) -> set[str]:
    return {e[1:e.index("]")] for e in validate_artifact(artifact)}


def test_r14_does_not_reach_a_v04_plan_that_claims_a_verified_fix():
    a = load("example_1_plan_gate.json", "v0.4")
    a["findings"][0]["fix_verification"] = {"type": "diff_gate", "reference": "PR del SQL"}
    assert validate_artifact(a) == []


def test_v04_does_not_know_the_follow_up_fields():
    a = load("example_2_diff_gate.json", "v0.4")
    a["plan_followups"] = []
    assert rules_of(a) == {"schema"}


def test_closed_in_plan_does_not_exist_in_an_architecture_declaration(plan):
    plan["event"]["gate"] = "architecture"
    plan["findings"][0]["fix_verification"] = {"type": "closed_in_plan", "reference": "Cerrado en el plan."}
    errors = validate_artifact(plan)
    assert any(e.startswith("[R14]") and "closed_in_plan" in e for e in errors), errors


def test_plan_origin_does_not_exist_outside_the_diff(plan):
    plan["findings"][4]["plan_origin"] = [{"plan_event": PLAN_EVENT, "finding": "h1"}]
    errors = validate_artifact(plan)
    assert any(e.startswith("[R14]") and "plan_origin" in e for e in errors), errors


def test_a_minimized_plan_does_not_need_the_text_of_its_commitments(plan):
    plan["profile"] = "minimized"
    plan["event"]["repository"] = "sha256:" + "d" * 64
    for h in plan["findings"]:
        for field in ("title", "description", "location"):
            h.pop(field, None)
        h.get("evidence", {}).pop("text", None)
        h.get("evidence", {}).pop("link", None)
    for i in plan["residue"]["items"]:
        i.pop("description", None)
        i.get("evidence", {}).pop("text", None)
        i.get("evidence", {}).pop("link", None)
        i.setdefault("evidence", {})["hash"] = "sha256:" + "e" * 64
    for h in plan["findings"]:
        if h["final_state"] == "refuted_verifiable":
            h["evidence"] = {"hash": "sha256:" + "e" * 64}
    assert validate_artifact(plan) == []


def test_a_commitment_without_fix_verification_is_still_a_commitment(plan):
    del plan["findings"][0]["fix_verification"]
    assert validate_artifact(plan) == []
    del plan["findings"][0]["description"]
    assert rules_of(plan) == {"R14"}


def test_a_blank_description_does_not_answer_for_an_unanswered_commitment(diff):
    diff["residue"]["items"].append({
        "id": "r4", "class": "execution_gap", "requires_human_attention": True,
        "gap_reason": "commitment_unanswered", "description": "   ",
        "plan_origin": [{"plan_event": PLAN_EVENT, "finding": "h1"}],
    })
    diff["plan_followups"] = [{
        "plan_event": PLAN_EVENT, "finding": "h1", "commitment_hash": "sha256:" + "c" * 64,
        "outcome": "unanswered", "cause": "not_answered",
    }]
    assert rules_of(diff) == {"R14"}
    clean = copy.deepcopy(diff)
    clean["residue"]["items"][-1]["description"] = (
        "La ronda recibio el compromiso y no lo contesto: nadie verifico que el codigo lo cumpla.")
    assert validate_artifact(clean) == []


def test_r15_does_not_reach_an_other_gap_declared_under_v04():
    viejo = load("example_2_diff_gate.json", "v0.4")
    viejo["residue"]["items"].append({"id": "r9", "class": "execution_gap", "gap_reason": "other",
                                      "requires_human_attention": True})
    assert validate_artifact(viejo) == []


def test_whitespace_is_the_set_both_implementations_share():
    from disensor.rules import visible_chars

    assert visible_chars("\u00a0\u3000\u2009 \t\n") == 0
    assert visible_chars("\u0085\ufeff") == 2, "str.isspace y el \\s de JS los cuentan distinto"


def test_a_minimized_template_says_where_the_description_of_its_binaries_goes():
    from disensor.template import FILL_BINARIES_MINIMIZED

    assert "description_hash" in FILL_BINARIES_MINIMIZED


def test_the_report_shows_where_the_description_of_a_minimized_other_gap_is():
    from disensor.report import aggregate, read_declarations, render_declarations

    mini = load("example_3_minimized_profile.json")
    digest = "sha256:" + "d" * 64
    mini["residue"]["items"].append({"id": "r4", "class": "execution_gap", "gap_reason": "other",
                                     "requires_human_attention": True, "description_hash": digest})
    assert validate_artifact(mini) == []
    leidas, ilegibles = read_declarations([("m.json", json.dumps(mini))])
    html = render_declarations(aggregate(leidas, ilegibles))
    assert f'Descripción guardada aparte, por el perfil minimizado: <span class="ruta">{digest}</span>' in html


def test_v04_does_not_know_the_gap_reason_unobservable_before_release():
    viejo = load("example_2_diff_gate.json", "v0.4")
    viejo["residue"]["items"].append({"id": "r9", "class": "execution_gap", "gap_reason": "unobservable_before_release",
                                      "requires_human_attention": True, "description": "El wheel publicado y la pagina del indice recien existen con el tag."})
    assert any("[schema]" in e for e in validate_artifact(viejo))


def test_v04_does_not_know_the_gap_reason_reviewer_confinement():
    viejo = load("example_2_diff_gate.json", "v0.4")
    viejo["residue"]["items"].append({"id": "r9", "class": "execution_gap", "gap_reason": "reviewer_confinement",
                                      "requires_human_attention": True, "description": "El revisor no corrio la suite: su confinamiento no admite los temporales del runner."})
    assert any("[schema]" in e for e in validate_artifact(viejo))


FULLWIDTH_YEAR = "".join(chr(0xFF10 + int(d)) for d in "2026")
REFUSED_DATE_TIMES = [
    "ayer",
    "",
    "2026-07-15",
    "2026-07-15T18:40:00",
    "2026-07-15 18:40:00-03:00",
    "2026-07-15T18:40-03:00",
    "2026-07-15T18:40:00-0300",
    "2026-07-15T18:40:00-03",
    "2026-07-15T18:40:00-03:00\n",
    " 2026-07-15T18:40:00-03:00",
    "2026-07-15T18:40:00.-03:00",
    "2026-07-15T18:40:00,5-03:00",
    FULLWIDTH_YEAR + "-07-15T18:40:00-03:00",
    "2026-00-15T18:40:00Z",
    "2026-13-15T18:40:00Z",
    "2026-07-00T18:40:00Z",
    "2026-02-30T10:00:00Z",
    "2026-04-31T10:00:00Z",
    "2026-02-29T10:00:00Z",
    "1900-02-29T10:00:00Z",
    "2026-07-15T24:00:00Z",
    "2026-07-15T18:60:00Z",
    "2026-12-31T23:59:60Z",
    "2026-07-15T18:40:00+24:00",
    "2026-07-15T18:40:00+03:60",
    "0000-02-29T00:00:00Z",
    "0000-01-01T00:00:00-23:59",
]
ADMITTED_DATE_TIMES = [
    "2026-07-15T18:40:00-03:00",
    "2026-07-15T21:40:00Z",
    "2026-07-15t21:40:00.123456789z",
    "2026-07-15T21:40:00.5+00:00",
    "2026-07-15T18:40:00-00:00",
    "2028-02-29T23:59:59+05:30",
    "2000-02-29T00:00:00+23:59",
    "0001-01-01T00:00:00+23:59",
    "9999-12-31T23:59:59-23:59",
]


@pytest.mark.parametrize("value", REFUSED_DATE_TIMES)
def test_r16_refuses_a_created_at_that_is_not_an_rfc_3339_date_time_with_its_zone(diff, value):
    diff["event"]["created_at"] = value
    assert rules_of(diff) == {"R16"}


@pytest.mark.parametrize("value", ADMITTED_DATE_TIMES)
def test_r16_admits_a_date_time_and_the_report_can_date_it(diff, value):
    from disensor.report import parse_created

    diff["event"]["created_at"] = value
    assert validate_artifact(diff) == []
    when, naive = parse_created(value)
    assert when is not None and not naive


def test_r16_reaches_the_date_of_a_lead_acceptance(diff):
    diff["event"]["criticality_level"] = "A"
    gaps = [i for i in diff["residue"]["items"] if i["class"] == "execution_gap"]
    assert gaps
    for item in gaps:
        item["lead_acceptance"] = {"lead": "tech-lead-01", "date": "2026-07-15T19:00:00-03:00",
                                   "record": "minutes/2026-07-15-gap-acceptance.md"}
    assert validate_artifact(diff) == []
    gaps[0]["lead_acceptance"]["date"] = "2026-07-15T19:00:00"
    errors = validate_artifact(diff)
    assert rules_of(diff) == {"R16"}
    assert len(errors) == 1 and f"item {gaps[0]['id']}: lead_acceptance.date" in errors[0]


def test_r16_does_not_reach_a_date_written_under_v04():
    viejo = load("example_2_diff_gate.json", "v0.4")
    viejo["event"]["created_at"] = "ayer"
    assert validate_artifact(viejo) == []


@pytest.mark.parametrize("value, expected", [
    ("2026-07-15t21:40:00.123456789z", datetime(2026, 7, 15, 21, 40, 0, 123456, tzinfo=timezone.utc)),
    ("2026-07-15T21:40:00.5z", datetime(2026, 7, 15, 21, 40, 0, 500000, tzinfo=timezone.utc)),
    ("2026-07-15T18:40:00-03:00", datetime(2026, 7, 15, 21, 40, tzinfo=timezone.utc)),
    ("2026-07-15T18:40:00-00:00", datetime(2026, 7, 15, 18, 40, tzinfo=timezone.utc)),
    ("2028-02-29T23:59:59+05:30", datetime(2028, 2, 29, 18, 29, 59, tzinfo=timezone.utc)),
])
def test_the_report_reads_the_dates_r16_admits(value, expected):
    """`fromisoformat` alone leaves some of them undated, and which ones depends on the Python."""
    from disensor.report import parse_created
    from disensor.rules import date_time_problem, parse_date_time

    assert date_time_problem(value) is None
    assert parse_date_time(value) == expected
    when, naive = parse_created(value)
    assert when == expected and not naive


def test_the_report_still_calls_undated_what_r16_refuses():
    from disensor.report import parse_created

    assert parse_created("2026-02-30T10:00:00z") == (None, False)
    assert parse_created("ayer") == (None, False)


def test_new_writes_a_created_at_r16_admits(tmp_path):
    from disensor.rules import date_time_problem
    from disensor.template import template

    assert date_time_problem(template("diff", "B", "full", tmp_path)["event"]["created_at"]) is None
