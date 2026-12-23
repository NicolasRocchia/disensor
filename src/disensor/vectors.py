"""Conformance vectors of the current schema version.

The vectors are the shared source of truth across implementations of the
validator (the Python reference, the TypeScript one of the evidence plane,
and those to come). Each vector is an artifact plus the expected verdict:
valid or not, and the set of rule labels that must fire (the label "schema"
for shape errors, R0 to R16 for structural rules).

Labels are compared, not messages: messages are free per implementation;
labels cannot diverge.

Usage: python -m disensor.vectors <suites_root>
Each schema version gets its own subdirectory, so a suite is never overwritten
with another version's: the historical ones are the only negative coverage the
rules of their contract have.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from .rules import CURRENT, applies_from, validate_artifact

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "spec" / "examples"


def _load(name: str) -> dict:
    with open(EXAMPLES / name, encoding="utf-8") as f:
        return json.load(f)


def rule_labels(errors: list[str]) -> list[str]:
    """Los labels de regla que dispararon, extraidos de los mensajes.

    Publica: las implementaciones del validador comparan labels entre si,
    no mensajes, y este es el punto por el que los leen.
    """
    tags = set()
    for e in errors:
        if e.startswith("[") and "]" in e:
            tags.add(e[1:e.index("]")])
    return sorted(tags)


def cases() -> list[tuple[str, dict, bool, set[str]]]:
    """(name, artifact, expected_valid, rules_that_must_fire)."""
    plan = _load("example_1_plan_gate.json")
    diff = _load("example_2_diff_gate.json")
    mini = _load("example_3_minimized_profile.json")
    out: list[tuple[str, dict, bool, set[str]]] = []

    # Valid
    out.append(("valid_plan_gate", copy.deepcopy(plan), True, set()))
    out.append(("valid_diff_gate", copy.deepcopy(diff), True, set()))
    out.append(("valid_minimized_profile", copy.deepcopy(mini), True, set()))

    m = copy.deepcopy(diff)
    m["event"]["criticality_level"] = "A"
    for i in m["residue"]["items"]:
        if i["class"] == "execution_gap":
            i["lead_acceptance"] = {
                "lead": "tech-lead-01",
                "date": "2026-07-15T19:00:00-03:00",
                "record": "minutes/2026-07-15-gap-acceptance.md",
            }
    out.append(("valid_level_a_gap_with_lead", m, True, set()))

    m = copy.deepcopy(mini)
    m["findings"] = []
    m["residue"] = {
        "declared_absence": True,
        "declaration": "El ciclo corrio completo sobre el diff y no quedo nada sin resolver: "
                       "todo hallazgo se incorporo y sus correcciones pasaron pruebas especificas.",
    }
    m["metrics"]["counts"] = {
        "total_findings": 0,
        "valid": {"incorporated": 0, "debt_recorded": 0, "owner_decision": 0},
        "false_positives": {"refuted_verifiable": 0, "refuted_interpretive": 0},
        "escalated_open": 0,
    }
    out.append(("valid_minimized_declared_absence", m, True, set()))

    # Invalid: structural rules
    m = copy.deepcopy(diff)
    m["actors"]["human_arbiter"]["present"] = False
    out.append(("r0_no_human_arbiter", m, False, {"R0"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"] = [i for i in m["residue"]["items"] if i["id"] != "r1"]
    out.append(("r1_escalation_without_item", m, False, {"R1"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"][0]["finding_ref"] = "h99"
    out.append(("r1_nonexistent_reference", m, False, {"R1"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"][0]["description"] = "none"
    out.append(("r2_generic_marker", m, False, {"R2"}))

    m = copy.deepcopy(diff)
    m["actors"]["reviewers"][0]["model"] = "FILL_IN_reviewer_model"
    out.append(("r2_template_marker", m, False, {"R2"}))

    m = copy.deepcopy(diff)
    m["actors"]["reviewers"][0]["family"] = "anthropic"
    out.append(("r4_no_decorrelation", m, False, {"R4"}))

    m = copy.deepcopy(diff)
    m["event"]["criticality_level"] = "A"
    out.append(("r5_level_a_gap_without_lead", m, False, {"R5"}))

    m = copy.deepcopy(diff)
    m["metrics"]["counts"]["valid"]["incorporated"] = 3
    out.append(("r6_inflated_count", m, False, {"R6"}))

    # R13: la atribucion y las referencias tienen que resolver, y los
    # identificadores nombrar una sola cosa.
    m = copy.deepcopy(diff)
    m["findings"][0]["fix_verification"] = {"type": "pending_in_diff_gate"}
    out.append(("r7_fix_pending_in_diff", m, False, {"R7"}))

    m = copy.deepcopy(mini)
    m["findings"][0]["title"] = "titulo que no deberia estar"
    out.append(("r9_text_leak_in_minimized", m, False, {"R9"}))

    m = copy.deepcopy(mini)
    m["event"]["repository"] = "https://github.com/ejemplo/repo"
    out.append(("r9_clear_url_in_minimized", m, False, {"R9"}))

    # R10 caza la AUSENCIA de la lista, no que este vacia: una ronda que no
    # encontro nada es un resultado valido y el contrato lo dice.
    m = copy.deepcopy(diff)
    del m["findings"]
    out.append(("r10_full_without_findings", m, False, {"R10"}))

    # Cero hallazgos declarados con conteos en cero y ausencia expresa: la forma
    # de cinco declaraciones del corpus, que el port rechazaba mientras la
    # referencia la aceptaba. La divergencia que rompia el claim de conformidad.
    m = copy.deepcopy(diff)
    m["findings"] = []
    m["metrics"]["counts"] = {
        "total_findings": 0,
        "valid": {"incorporated": 0, "debt_recorded": 0, "owner_decision": 0},
        "false_positives": {"refuted_verifiable": 0, "refuted_interpretive": 0},
        "escalated_open": 0,
    }
    m["residue"] = {
        "declared_absence": True,
        "declaration": (
            "La ronda no encontro hallazgos y el revisor no declaro hipotesis sin verificar "
            "ni brechas de ejecucion sobre el rango revisado."
        ),
    }
    out.append(("valid_full_empty_findings", m, True, set()))

    # Y el reverso: la lista vacia no puede tapar conteos que dicen otra cosa.
    # Las dos implementaciones aceptaban esto porque R6 corria solo con lista no
    # vacia y R10 solo miraba el total.
    vacio = copy.deepcopy(m)

    m = copy.deepcopy(vacio)
    m["metrics"]["counts"]["valid"]["incorporated"] = 3
    out.append(("r6_counts_without_findings", m, False, {"R6"}))

    # El borde donde las dos implementaciones se separaban: la lista vacia con
    # un total que dice otra cosa dispara las dos reglas, y el contrato es que
    # coincidan las etiquetas y no solo el veredicto.
    m = copy.deepcopy(vacio)
    m["metrics"]["counts"]["total_findings"] = 1
    out.append(("r10_empty_list_with_nonzero_total", m, False, {"R10", "R6"}))

    # Y la referencia colgada, que la lista vacia volvio alcanzable: sin
    # hallazgos no hay estados que unir al residuo, pero una referencia sigue
    # apuntando a algo que no esta.
    m = copy.deepcopy(vacio)
    m["residue"] = {"items": [{
        "id": "r1", "class": "escalation_without_decision", "finding_ref": "h9",
        "requires_human_attention": True,
        "description": ("Un item que referencia un hallazgo que la lista no contiene: con la "
                        "lista vacia declarada como resultado valido, la referencia apunta a la nada."),
    }]}
    out.append(("r1_reference_with_empty_findings", m, False, {"R1"}))

    # --- Casos que solo existen desde residue/v0.4 -------------------------
    #
    # Antes de esto, la unica version que agrego reglas no tenia un vector suyo:
    # la coherencia de la independencia declarada, los minimos del modo degradado
    # y la integridad de los identificadores vivian solo en tests.
    if applies_from(CURRENT, "residue/v0.4"):
        def degradado(base):
            """Una ronda de la misma familia, bien declarada."""
            m = copy.deepcopy(base)
            gen = m["actors"]["generator"]
            r = m["actors"]["reviewers"][0]
            r["family"] = gen["family"]
            r["model"] = "otro-modelo-de-la-misma-familia"
            r["independence"] = "same_family_distinct_model"
            r["fallback_reason"] = {"code": "no_other_family_available"}
            m["residue"] = {"items": [{
                "id": "r1", "class": "reviewer_correlation", "reviewer_ref": r["reviewer_id"],
                "requires_human_attention": True,
                "description": ("El revisor comparte familia con el generador, asi que los errores "
                                "que comparten no quedaron cubiertos por esta ronda."),
            }]}
            m["metrics"]["counts"] = {
                "total_findings": 0,
                "valid": {"incorporated": 0, "debt_recorded": 0, "owner_decision": 0},
                "false_positives": {"refuted_verifiable": 0, "refuted_interpretive": 0},
                "escalated_open": 0,
            }
            m["findings"] = []
            return m

        m = degradado(diff)
        out.append(("valid_declared_degraded_round", m, True, set()))

        # En nivel A el modo degradado es declarable pero no admisible.
        m = degradado(diff)
        m["event"]["criticality_level"] = "A"
        out.append(("r4_degraded_round_in_level_a", m, False, {"R4"}))

        # R11: el modo degradado sin el residuo de correlacion que lo nombra.
        m = degradado(diff)
        m["residue"] = {"declared_absence": True,
                        "declaration": ("La ronda no dejo residuo declarable sobre el rango "
                                        "revisado, dicho de forma concreta.")}
        out.append(("r11_degraded_round_without_correlation", m, False, {"R11"}))

        # R12: endurecimiento sin verificar y sin el residuo que lo declara.
        m = copy.deepcopy(diff)
        m["actors"]["reviewers"][0]["hardening"] = "unverified"
        out.append(("r12_unverified_hardening_without_its_item", m, False, {"R12"}))

        # R4 contrasta el modelo, no solo la familia.
        m = degradado(diff)
        m["actors"]["reviewers"][0]["model"] = m["actors"]["generator"]["model"]
        out.append(("r4_same_model_declared_as_distinct", m, False, {"R4"}))

        # R13: la atribucion y las referencias resuelven.
        m = copy.deepcopy(diff)
        m["findings"][0]["origin"] = "r9"
        out.append(("r13_finding_attributed_to_nobody", m, False, {"R13"}))

        m = degradado(diff)
        m["residue"]["items"][0]["reviewer_ref"] = "r9"
        out.append(("r13_item_references_missing_reviewer", m, False, {"R13"}))

        m = copy.deepcopy(diff)
        m["residue"]["items"][1]["id"] = m["residue"]["items"][0]["id"]
        out.append(("r13_duplicate_residue_id", m, False, {"R13"}))

    # Invalid: schema only (rules are not evaluated when the shape fails)
    m = copy.deepcopy(diff)
    m["event"]["abbreviated_path"] = {
        "used": True,
        "justification": "cambio trivial de una linea en un helper",
        "protected_cases_touched": ["data_migration"],
    }
    out.append(("schema_abbreviated_path_on_protected_case", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    m["findings"][0]["final_state"] = "debt_recorded"
    out.append(("schema_debt_without_id", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"][1]["refutation_type"] = "interpretive"
    m["residue"]["items"][1]["requires_human_attention"] = False
    out.append(("schema_interpretive_without_human_attention", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    m["event"]["head_commit"] = "ZZZZ"
    out.append(("schema_invalid_commit", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    del m["residue"]["items"]
    out.append(("schema_empty_residue", m, False, {"schema"}))

    # v0.3 hardening: a verifiable refutation closes a finding without touching
    # the code, so it demands material evidence and a verifiable target. In v0.2
    # the presence of the evidence object was enough and `none` was admitted.
    def _refuted(artifact: dict) -> dict:
        return next(h for h in artifact["findings"] if h["final_state"] == "refuted_verifiable")

    m = copy.deepcopy(diff)
    _refuted(m)["evidence"] = {}
    out.append(("schema_refuted_verifiable_empty_evidence", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    _refuted(m)["verification"] = {"against": "none"}
    out.append(("schema_refuted_verifiable_against_none", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    _refuted(m)["verification"]["against"] = "external_source"
    out.append(("valid_refuted_verifiable_external_source", m, True, set()))

    # The anyOf demands presence of text, link or hash; without a content floor
    # its weakest member accepts a blank string, and presence without material
    # reopens the hole of #5 through another door.
    m = copy.deepcopy(diff)
    _refuted(m)["evidence"] = {"link": ""}
    out.append(("schema_refuted_verifiable_blank_link", m, False, {"schema"}))

    m = copy.deepcopy(diff)
    _refuted(m)["evidence"] = {"text": " " * 10}
    out.append(("schema_refuted_verifiable_blank_text", m, False, {"schema"}))

    # v0.3 hardening: the minimized profile keeps free text out of the extension
    # space too, which the rules deliberately do not interpret.
    m = copy.deepcopy(mini)
    m["extensions"] = {"com.example.note": "texto libre que no deberia salir del entorno"}
    out.append(("schema_minimized_extensions_clear_text", m, False, {"schema"}))

    # Opaque values are not enough if the key itself carries the message: keys
    # must be identifier-shaped, a name and not a sentence.
    m = copy.deepcopy(mini)
    m["extensions"] = {"nota del incidente en claro": True}
    out.append(("schema_minimized_extensions_prose_key", m, False, {"schema"}))

    m = copy.deepcopy(mini)
    m["extensions"] = {
        "com.example.digest": "sha256:" + "a" * 64,
        "com.example.count": 3,
        "com.example.nested": {"flag": True, "digests": ["sha256:" + "b" * 64]},
    }
    out.append(("valid_minimized_opaque_extensions", m, True, set()))

    m = copy.deepcopy(diff)
    m["extensions"] = {"com.example.note": "texto libre, legitimo en el perfil completo"}
    out.append(("valid_full_extensions_free_text", m, True, set()))

    if applies_from(CURRENT, "residue/v0.5"):
        out.extend(_plan_followup_cases(plan, diff, mini))
        out.extend(_other_gap_cases(diff, mini))
        m = copy.deepcopy(diff)
        m["residue"]["items"].append({"id": "r4", "class": "execution_gap", "requires_human_attention": True,
                                      "gap_reason": "reviewer_confinement",
                                      "description": "El revisor no corrio la suite: su confinamiento no admite los temporales del runner."})
        out.append(("valid_gap_reviewer_confinement", m, True, set()))
        m = copy.deepcopy(diff)
        m["residue"]["items"].append({"id": "r4", "class": "execution_gap", "requires_human_attention": True,
                                      "gap_reason": "unobservable_before_release",
                                      "description": "El wheel publicado y la pagina del indice recien existen con el tag."})
        out.append(("valid_gap_unobservable_before_release", m, True, set()))
        out.extend(_date_time_cases(diff))

    return out


def _date_time_cases(diff: dict) -> list[tuple[str, dict, bool, set[str]]]:
    """R16 at the places where two date parsers usually part ways."""
    out: list[tuple[str, dict, bool, set[str]]] = []
    fullwidth = "".join(chr(0xFF10 + int(d)) for d in "2026")
    refused = {
        "free_text": "ayer",
        "without_zone": "2026-07-15T18:40:00",
        "date_only": "2026-07-15",
        "space_for_the_t": "2026-07-15 18:40:00-03:00",
        "offset_without_colon": "2026-07-15T18:40:00-0300",
        "trailing_line_break": "2026-07-15T18:40:00-03:00\n",
        "fullwidth_digits": fullwidth + "-07-15T18:40:00-03:00",
        "30_february": "2026-02-30T10:00:00Z",
        "29_february_of_1900": "1900-02-29T10:00:00Z",
        "hour_24": "2026-07-15T24:00:00Z",
        "leap_second": "2026-12-31T23:59:60Z",
        "offset_of_24_hours": "2026-07-15T18:40:00+24:00",
        "year_0000": "0000-02-29T00:00:00Z",
    }
    for name, value in refused.items():
        m = copy.deepcopy(diff)
        m["event"]["created_at"] = value
        out.append((f"r16_created_at_{name}", m, False, {"R16"}))

    m = copy.deepcopy(diff)
    m["event"]["criticality_level"] = "A"
    for i in m["residue"]["items"]:
        if i["class"] == "execution_gap":
            i["lead_acceptance"] = {
                "lead": "tech-lead-01",
                "date": "2026-07-15T19:00:00",
                "record": "minutes/2026-07-15-gap-acceptance.md",
            }
    out.append(("r16_lead_acceptance_date_without_zone", m, False, {"R16"}))

    admitted = {
        "lowercase_with_a_long_fraction": "2026-07-15t21:40:00.123456789z",
        "leap_day_with_offset": "2028-02-29T23:59:59+05:30",
        "unknown_offset_at_the_first_instant": "0001-01-01T00:00:00-00:00",
    }
    for name, value in admitted.items():
        m = copy.deepcopy(diff)
        m["event"]["created_at"] = value
        out.append((f"valid_date_time_{name}", m, True, set()))
    return out


def _other_gap(item_id: str, **extra) -> dict:
    return {"id": item_id, "class": "execution_gap", "requires_human_attention": True,
            "gap_reason": "other", **extra}


def _other_gap_cases(diff: dict, mini: dict) -> list[tuple[str, dict, bool, set[str]]]:
    out: list[tuple[str, dict, bool, set[str]]] = []
    digest = "sha256:" + "d" * 64

    m = copy.deepcopy(diff)
    m["residue"]["items"].append(_other_gap("r4", description="El revisor no pudo correr la migracion."))
    out.append(("valid_full_other_gap_described", m, True, set()))

    m = copy.deepcopy(diff)
    m["residue"]["items"].append(_other_gap("r4"))
    out.append(("r15_full_other_gap_without_description", m, False, {"R15"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"].append(_other_gap("r4", description=" sin  log\n\t "))
    out.append(("r15_full_other_gap_short_description", m, False, {"R15"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"].append(_other_gap("r4", description="\u00a0" * 12 + "\u3000" * 3))
    out.append(("r15_full_other_gap_only_unicode_spaces", m, False, {"R15"}))

    m = copy.deepcopy(diff)
    m["residue"]["items"].append(_other_gap("r4", description="El revisor no pudo correr la migracion.",
                                            description_hash=digest))
    out.append(("r15_description_hash_in_full", m, False, {"R15"}))

    m = copy.deepcopy(mini)
    m["residue"]["items"].append(_other_gap("r4", description_hash=digest))
    out.append(("valid_minimized_other_gap_hashed", m, True, set()))

    m = copy.deepcopy(mini)
    m["residue"]["items"].append(_other_gap("r4"))
    out.append(("r15_minimized_other_gap_without_hash", m, False, {"R15"}))

    m = copy.deepcopy(mini)
    m["residue"]["items"][2]["description_hash"] = digest
    out.append(("r15_description_hash_on_another_reason", m, False, {"R15"}))

    m = copy.deepcopy(mini)
    m["residue"]["items"].append(_other_gap("r4", description_hash="sha256:" + "d" * 63))
    out.append(("schema_description_hash_short", m, False, {"schema"}))
    return out


PLAN_EVENT = "3f2a9c1e-8b4d-4e6a-9c7f-1a2b3c4d5e6f"


def _row(finding: str, outcome: str, cause: str | None = None) -> dict:
    row = {"plan_event": PLAN_EVENT, "finding": finding,
           "commitment_hash": "sha256:" + "c" * 64, "outcome": outcome}
    if cause:
        row["cause"] = cause
    return row


def _pair(finding: str) -> dict:
    return {"plan_event": PLAN_EVENT, "finding": finding}


def _unanswered(item_id: str, *findings: str, description: str | None = None) -> dict:
    item = {"id": item_id, "class": "execution_gap", "requires_human_attention": True,
            "gap_reason": "commitment_unanswered", "plan_origin": [_pair(f) for f in findings]}
    if description:
        item["description"] = description
    return item


WHY = ("La ronda de diff recibio estos compromisos del plan y no dijo nada sobre ellos: "
       "nadie verifico que el codigo los cumpla.")


def _with_followups(diff: dict) -> dict:
    m = copy.deepcopy(diff)
    m["findings"][0]["plan_origin"] = [_pair("h2")]
    m["residue"]["items"].append(_unanswered("r4", "h3", "h4", description=WHY))
    m["plan_followups"] = [
        _row("h1", "confirmed"), _row("h2", "finding"),
        _row("h3", "unanswered", "not_answered"), _row("h4", "unanswered", "not_answered"),
    ]
    return m


def _plan_followup_cases(plan: dict, diff: dict, mini: dict) -> list[tuple[str, dict, bool, set[str]]]:
    out: list[tuple[str, dict, bool, set[str]]] = []

    out.append(("valid_diff_plan_followups", _with_followups(diff), True, set()))

    m = copy.deepcopy(mini)
    m["residue"]["items"].append(_unanswered("r4", "h1"))
    m["plan_followups"] = [_row("h1", "unanswered", "not_delivered")]
    out.append(("valid_minimized_plan_followups", m, True, set()))

    m = copy.deepcopy(plan)
    m["findings"][0]["fix_verification"] = {
        "type": "closed_in_plan", "reference": "El plan corregido ya no propone la consulta sin indice."}
    out.append(("valid_plan_closed_in_plan", m, True, set()))

    m = copy.deepcopy(plan)
    m["findings"][0]["fix_verification"] = {"type": "diff_gate", "reference": "PR del SQL"}
    out.append(("r14_plan_claims_verified_fix", m, False, {"R14"}))

    m = copy.deepcopy(plan)
    del m["findings"][0]["description"]
    out.append(("r14_commitment_without_description", m, False, {"R14"}))

    m = copy.deepcopy(plan)
    m["findings"][0]["fix_verification"] = {"type": "closed_in_plan", "reference": "   "}
    out.append(("r14_closed_in_plan_without_reference", m, False, {"R14"}))

    m = copy.deepcopy(plan)
    m["findings"][5]["fix_verification"] = {"type": "closed_in_plan", "reference": "Cerrado en el plan."}
    out.append(("r14_closed_in_plan_not_incorporated", m, False, {"R14"}))

    m = copy.deepcopy(diff)
    m["findings"][0]["fix_verification"] = {"type": "closed_in_plan", "reference": "Cerrado en el plan."}
    out.append(("r14_closed_in_plan_in_diff", m, False, {"R14"}))

    m = copy.deepcopy(plan)
    m["plan_followups"] = [_row("h1", "confirmed")]
    out.append(("r14_followups_outside_diff", m, False, {"R14"}))

    m = _with_followups(diff)
    m["plan_followups"].append(_row("h1", "confirmed"))
    out.append(("r14_duplicate_row", m, False, {"R14"}))

    m = _with_followups(diff)
    del m["findings"][0]["plan_origin"]
    out.append(("r14_finding_outcome_without_finding", m, False, {"R14"}))

    m = _with_followups(diff)
    m["plan_followups"].append(_row("h5", "unanswered", "not_answered"))
    out.append(("r14_unanswered_without_item", m, False, {"R14"}))

    m = _with_followups(diff)
    m["plan_followups"] = [r for r in m["plan_followups"] if r["finding"] != "h2"]
    out.append(("r14_claimed_without_row", m, False, {"R14"}))

    m = _with_followups(diff)
    m["findings"][0]["plan_origin"].append(_pair("h1"))
    out.append(("r14_confirmed_but_claimed", m, False, {"R14"}))

    m = _with_followups(diff)
    del m["residue"]["items"][-1]["description"]
    out.append(("r14_unanswered_without_description", m, False, {"R14"}))

    m = _with_followups(diff)
    m["plan_followups"][3]["cause"] = "changed_after_round"
    out.append(("r14_item_mixes_causes", m, False, {"R14"}))

    m = _with_followups(diff)
    m["residue"]["items"].append(_unanswered("r5", "h4", description=WHY))
    out.append(("r14_commitment_in_two_items", m, False, {"R14"}))

    m = _with_followups(diff)
    m["event"]["criticality_level"] = "A"
    for item in m["residue"]["items"]:
        if item["class"] == "execution_gap" and item["gap_reason"] != "commitment_unanswered":
            item["lead_acceptance"] = {"lead": "lider-tecnico", "date": "2026-12-09T12:00:00Z",
                                       "record": "acta-0042"}
    out.append(("r5_level_a_unanswered_commitment_without_lead", m, False, {"R5"}))

    m = _with_followups(diff)
    del m["plan_followups"][2]["cause"]
    out.append(("schema_unanswered_without_cause", m, False, {"schema"}))

    m = _with_followups(diff)
    m["plan_followups"][0]["cause"] = "not_answered"
    out.append(("schema_cause_without_unanswered", m, False, {"schema"}))

    m = _with_followups(diff)
    m["residue"]["items"][2]["plan_origin"] = [_pair("h5")]
    out.append(("schema_plan_origin_on_another_gap", m, False, {"schema"}))

    m = _with_followups(diff)
    del m["residue"]["items"][-1]["plan_origin"]
    out.append(("schema_commitment_unanswered_without_plan_origin", m, False, {"schema"}))

    m = _with_followups(diff)
    m["residue"]["items"][-1]["requires_human_attention"] = False
    out.append(("schema_commitment_unanswered_without_human_attention", m, False, {"schema"}))

    m = _with_followups(diff)
    m["plan_followups"][0]["plan_event"] = PLAN_EVENT.upper()
    out.append(("schema_followup_noncanonical_event", m, False, {"schema"}))

    m = _with_followups(diff)
    m["plan_followups"][0]["commitment_hash"] = "sha256:" + "c" * 63
    out.append(("schema_followup_short_hash", m, False, {"schema"}))

    return out


def _refuse_version_mixing(target: Path) -> None:
    """Una suite de una version no se pisa con otra.

    El generador produce la version vigente. Si el destino ya tiene vectores de
    otra, escribir encima borra la unica cobertura negativa que tienen las reglas
    de esa version y deja a las implementaciones validando contra un contrato que
    no es el que declaran. Hasta que haya suites por version, esto se rechaza en
    voz alta en vez de convertir el corpus en silencio.
    """
    indice = target / "index.json"
    if not indice.exists():
        return
    with open(indice, encoding="utf-8") as f:
        declarada = json.load(f).get("schema")
    if declarada and declarada != CURRENT:
        raise SystemExit(
            f"vectors: {target} holds a {declarada} suite and this generator produces "
            f"{CURRENT}. Writing here would replace the only negative coverage those rules "
            "have. Point it at the subdirectory of its own version instead."
        )


def generate(target: Path) -> int:
    """Write the vectors with the verdict of the reference implementation.

    The verdict is recorded from the implementation, but each case carries a
    minimum expectation (valid or not, and which rules must appear) that is
    checked before writing: the generator cannot bless its own bug.
    """
    target.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    _refuse_version_mixing(target)
    index = []
    for name, artifact, expected_valid, minimum_rules in cases():
        errors = validate_artifact(artifact)
        valid = not errors
        labels = rule_labels(errors)
        assert valid == expected_valid, f"{name}: expected valid={expected_valid}, got {valid}: {errors}"
        missing = minimum_rules - set(labels)
        assert not missing, f"{name}: missing rules {missing} in {labels}"
        vector = {
            "name": name,
            "expected": {"valid": valid, "rules": labels},
            "artifact": artifact,
        }
        with open(target / f"{name}.json", "w", encoding="utf-8") as f:
            json.dump(vector, f, ensure_ascii=False, indent=2)
            f.write("\n")
        index.append(name)
    with open(target / "index.json", "w", encoding="utf-8") as f:
        # La version sale de lo que se acaba de generar, no de una constante:
        # escrita a mano quedo diciendo v0.3 mientras el generador ya producia
        # v0.4, y un indice que miente sobre su propia suite es peor que ninguno.
        json.dump({"schema": CURRENT, "vectors": index}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{len(index)} vectors written to {target}")
    return 0


if __name__ == "__main__":
    # Cada version en su subdirectorio: el destino que se recibe es la raiz de
    # las suites, y la version vigente elige la suya.
    raiz = Path(sys.argv[1] if len(sys.argv) > 1 else "spec/vectors")
    sys.exit(generate(raiz / CURRENT.split("/")[-1]))
