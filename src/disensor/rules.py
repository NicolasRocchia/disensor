"""Validation rules for the residue artifact, per declared schema version.

Two layers, in the spirit of section 12.2 of the protocol:
  1. JSON Schema: shape and conditional fields.
  2. Structural rules R0 to R16: coherence a schema cannot express.

Honest limit, declared in the protocol: the machine detects the empty field
and the generic marker, not the false declaration. Human sampling remains
the only real defense against cosmetic compliance.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from importlib import resources

from jsonschema import Draft202012Validator

GENERIC_MARKERS = {
    # English
    "n/a", "na", "none", "all resolved", "applied", "ok", "no residue",
    "-", "not applicable", "done", "resolved",
    # Spanish (teams write in their own language; laziness has no border)
    "ninguno", "ninguna", "todo resuelto", "aplicado", "sin residuo", "no aplica",
}

RESIDUE_STATES = {"escalated_open", "refuted_verifiable", "refuted_interpretive"}

EXPECTED_CLASS = {
    "escalated_open": "escalation_without_decision",
    "refuted_verifiable": "principal_refutation",
    "refuted_interpretive": "principal_refutation",
}

MINIMIZED_FORBIDDEN_TEXT_FIELDS = {"title", "description", "location"}

TEMPLATE_MARKER = "FILL_IN"


CURRENT = "residue/v0.5"

# Un recurso por version, inmutable. Un solo archivo con todas las versiones en
# un enum alcanzaba para dos y deja de alcanzar para tres: una declaracion vieja
# terminaba validandose contra la forma combinada, aceptando campos de una
# version que no existia cuando se escribio (issue #13). El discriminador se lee
# primero y elige forma Y reglas juntas; una version ausente o desconocida falla.
SCHEMA_FILES = {
    "residue/v0.2": "residue.schema.v0.2.json",
    "residue/v0.3": "residue.schema.v0.3.json",
    "residue/v0.4": "residue.schema.v0.4.json",
    "residue/v0.5": "residue.schema.v0.5.json",
}


# La forma de un identificador de version, para que las dos implementaciones
# parseen lo mismo: `residue/v<mayor>.<menor>`, dos componentes numericos y nada
# mas. Sin esto, el port aceptaba `residue/v0.` como (0, 0) y `residue/v0.1e1`
# como (0, 10), que aca revientan: dos parsers que difieren difieren en que
# reglas aplican. Sin ceros a la izquierda: `v0.04` y `v0.4` serian dos
# escrituras de la misma version, y un identificador congelado tiene una.
# Digitos ASCII explicitos y fullmatch, no `\d` ni `match`: el primero acepta
# cualquier digito Unicode y el segundo deja pasar un salto de linea final,
# dos bordes donde este parser aceptaba lo que el del port rechaza.
VERSION_FORM = re.compile(r"residue/v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def _version_key(identificador: str) -> tuple[int, int]:
    """Los numeros del identificador, para compararlo con otro.

    Ni el orden de escritura ni el alfabetico sirven como orden de versiones: el
    primero convierte el formato del archivo en semantica, y el segundo pone
    v0.10 antes que v0.2.
    """
    m = VERSION_FORM.fullmatch(identificador)
    if m is None:
        raise ValueError(
            f"{identificador!r} is not a schema identifier: the form is "
            "residue/v<major>.<minor>"
        )
    return int(m.group(1)), int(m.group(2))


# Las versiones conocidas en orden, para los mensajes y para quien lo necesite.
# La ordinalidad NO se resuelve buscando posiciones aca: un orden derivado es un
# lugar donde equivocarse, y una prueba sobre el pasa igual con la derivacion
# rota mientras el diccionario este escrito en orden. Se comparan las claves.
ORDER = tuple(sorted(SCHEMA_FILES, key=_version_key))


def applies_from(declared: str, introduced: str) -> bool:
    """Si una regla introducida en `introduced` alcanza a `declared`.

    El despacho por version elige el esquema; esto es su otra mitad. Sin esto,
    endurecer una regla reescribe el contrato de los identificadores congelados
    y una declaracion emitida bajo el suyo pasa de valida a invalida al
    actualizar el paquete, que es justo lo que el README promete que no ocurre.

    `declared` viene del artefacto, o sea de afuera: desconocido es False, y el
    despacho lo rechaza por su lado. `introduced` lo escribe quien programa la
    regla: equivocarlo apagaria la regla para todas las versiones sin que nada
    avise, asi que grita.
    """
    if introduced not in SCHEMA_FILES:
        raise ValueError(
            f"rule introduced in {introduced!r}, which is not a known schema "
            f"version ({', '.join(ORDER)}). A typo here would silently disable "
            "the rule for every version."
        )
    if declared not in SCHEMA_FILES:
        return False
    return _version_key(declared) >= _version_key(introduced)


def load_schema(version: str | None = None) -> dict:
    """Load the schema of a version (the current one by default)."""
    name = SCHEMA_FILES[version or CURRENT]
    with resources.files("disensor").joinpath(name).open(encoding="utf-8") as f:
        return json.load(f)


def schema_errors(artifact: dict, schema: dict) -> list[str]:
    validator = Draft202012Validator(schema)
    return [
        f"[schema] {'/'.join(str(p) for p in err.path) or '(root)'}: {err.message}"
        for err in sorted(validator.iter_errors(artifact), key=lambda x: list(x.path))
    ]


def _independence_errors(a: dict, gen_family: str, error) -> None:
    """R4 in v0.4: declared independence has to match the declared families.

    A string nobody checks is worth nothing: `cross_family` would become the
    value everyone writes, degraded rounds included, and the whole point of
    recording the degradation is that it stays visible. The identity of the
    models themselves is still declared and unverifiable; what this closes is
    the cheapest lie, the one where the artifact contradicts itself.

    Every reviewer below cross_family carries a residue item naming it, and an
    unverified hardening carries its own: they are different risks. Correlation
    is about what the reviewer could not see; hardening is about what the
    reviewed material could tell the reviewer.
    """
    items = a["residue"].get("items", [])
    refs = {
        (i.get("class"), i.get("reviewer_ref"))
        for i in items
        if i.get("class") in ("reviewer_correlation", "reviewer_hardening_gap")
    }
    level = a["event"]["criticality_level"]

    for r in a["actors"]["reviewers"]:
        rid = r["reviewer_id"]
        independence = r["independence"]
        distinta = r["family"] != gen_family

        if independence == "cross_family" and not distinta:
            error("R4", f"reviewer {rid} declares cross_family and shares family ({gen_family}) with the generator")
        # El modelo, no solo la familia: declararse distinto del generador
        # siendo exactamente el mismo modelo falsea el registro que v0.4 dice
        # estructurar.
        gen_model = a["actors"]["generator"].get("model")
        if independence == "same_family_distinct_model" and r.get("model") == gen_model:
            error(
                "R4",
                f"reviewer {rid} declares same_family_distinct_model with the same model as the "
                "generator: that is same_model_fresh_context",
            )
        if independence == "same_model_fresh_context" and r.get("model") != gen_model:
            error(
                "R4",
                f"reviewer {rid} declares same_model_fresh_context with model "
                f"{r.get('model')!r} while the generator declares {gen_model!r}",
            )
        if independence != "cross_family" and distinta:
            error(
                "R4",
                f"reviewer {rid} declares {independence} and comes from a different family "
                f"({r['family']} vs {gen_family}): declared independence has to match the families declared",
            )
        if independence != "cross_family":
            if level == "A":
                error(
                    "R4",
                    f"reviewer {rid}: Level A demands cross_family. A degraded mode is declarable, "
                    "not admissible at the level the protocol reserves for what cannot be undone",
                )
            if "fallback_reason" not in r:
                error(
                    "R4",
                    f"reviewer {rid}: independence below cross_family without fallback_reason. "
                    "Why the round settled for less is part of what happened",
                )
            if ("reviewer_correlation", rid) not in refs:
                error(
                    "R11",
                    f"reviewer {rid}: independence {independence} without a reviewer_correlation "
                    "residue item naming it. The errors the reviewer shares with the generator "
                    "were not covered by this round, and that is residue",
                )
        if r.get("hardening") == "unverified" and ("reviewer_hardening_gap", rid) not in refs:
            error(
                "R12",
                f"reviewer {rid}: unverified hardening without a reviewer_hardening_gap residue "
                "item naming it. The reviewed material could have addressed the reviewer before "
                "the brief did",
            )


def _plan_followup_errors(a: dict, error) -> None:
    gate = a["event"]["gate"]
    full = a["profile"] == "full"
    findings = a.get("findings", [])
    items = a["residue"].get("items", [])
    rows = a.get("plan_followups", [])

    for h in findings:
        kind = (h.get("fix_verification") or {}).get("type")
        if kind == "closed_in_plan":
            if gate != "plan":
                error("R14", f"finding {h['id']}: closed_in_plan only exists in a plan gate declaration")
            elif h["final_state"] != "incorporated":
                error("R14", f"finding {h['id']}: closed_in_plan on a finding that was not incorporated")
            elif not h["fix_verification"].get("reference", "").strip():
                error("R14", f"finding {h['id']}: closed_in_plan without a reference saying where it closed")
        if gate == "plan" and h["final_state"] == "incorporated":
            if kind in ("diff_gate", "specific_test"):
                error("R14", f"finding {h['id']}: a plan cannot claim a verified fix ({kind}). The fix does "
                             "not exist yet: the diff round of the same pull request answers it, or it "
                             "closes in the plan itself with closed_in_plan")
            elif kind != "closed_in_plan" and full and not h.get("description", "").strip():
                error("R14", f"finding {h['id']}: an incorporated finding of a plan is a commitment, and "
                             "without a description there is nothing for the diff round to answer")

    if gate != "diff":
        if rows:
            error("R14", "plan_followups only exists in a diff gate declaration")
        for h in findings:
            if "plan_origin" in h:
                error("R14", f"finding {h['id']}: plan_origin only exists in a diff gate declaration")
        for i in items:
            if "plan_origin" in i:
                error("R14", f"item {i['id']}: plan_origin only exists in a diff gate declaration")
        return

    def key(p: dict) -> tuple[str, str]:
        return p["plan_event"], p["finding"]

    def show(pair: tuple[str, str]) -> str:
        return f"{pair[0][:8]}/{pair[1]}"

    by_pair: dict[tuple[str, str], dict] = {}
    for r in rows:
        if key(r) in by_pair:
            error("R14", f"commitment {show(key(r))} has more than one row in plan_followups")
        else:
            by_pair[key(r)] = r

    claimed_by_findings: dict[tuple[str, str], list[str]] = {}
    for h in findings:
        for p in h.get("plan_origin", []):
            claimed_by_findings.setdefault(key(p), []).append(h["id"])
    claimed_by_items: dict[tuple[str, str], list[str]] = {}
    for i in items:
        for p in i.get("plan_origin", []):
            claimed_by_items.setdefault(key(p), []).append(i["id"])

    for pair, ids in sorted(claimed_by_items.items()):
        if len(ids) > 1:
            error("R14", f"commitment {show(pair)} is left unanswered by more than one item "
                         f"({', '.join(ids)}): one item says why")

    for pair, r in sorted(by_pair.items()):
        outcome = r["outcome"]
        if outcome == "finding" and pair not in claimed_by_findings:
            error("R14", f"commitment {show(pair)}: outcome finding, and no finding carries it in plan_origin")
        if outcome == "unanswered" and pair not in claimed_by_items:
            error("R14", f"commitment {show(pair)}: outcome unanswered, and no commitment_unanswered "
                         "item carries it in plan_origin")
        if outcome != "finding" and pair in claimed_by_findings:
            error("R14", f"commitment {show(pair)}: findings {', '.join(claimed_by_findings[pair])} "
                         f"answer it and its row says {outcome}")
        if outcome != "unanswered" and pair in claimed_by_items:
            error("R14", f"commitment {show(pair)}: item {', '.join(claimed_by_items[pair])} leaves it "
                         f"unanswered and its row says {outcome}")

    for pair in sorted((claimed_by_findings.keys() | claimed_by_items.keys()) - by_pair.keys()):
        error("R14", f"commitment {show(pair)} is claimed in plan_origin and has no row in plan_followups")

    for i in items:
        if i.get("gap_reason") != "commitment_unanswered":
            continue
        causes = {by_pair[key(p)].get("cause") for p in i["plan_origin"] if key(p) in by_pair}
        if len(causes) > 1:
            error("R14", f"item {i['id']} groups commitments with different causes "
                         f"({', '.join(sorted(c for c in causes if c))}): one item per cause")
        if full and not i.get("description", "").strip():
            error("R14", f"item {i['id']}: an unanswered commitment without a description of why")


OTHER_GAP_MIN_CHARS = 10
# El mismo conjunto que el port TS: str.isspace y el \s de JS no coinciden
# (U+0085, U+FEFF), y una regla que mide lo blanco distinto en cada lado diverge.
WHITESPACE = frozenset(" \t\n\v\f\r\u00a0\u1680\u2028\u2029\u202f\u205f\u3000"
                       + "".join(chr(c) for c in range(0x2000, 0x200B)))


def visible_chars(text: str) -> int:
    return sum(ch not in WHITESPACE for ch in text)


def _other_gap_errors(a: dict, error) -> None:
    minimized = a["profile"] == "minimized"
    for i in a["residue"].get("items", []):
        other = i["class"] == "execution_gap" and i.get("gap_reason") == "other"
        if "description_hash" in i and not (minimized and other):
            error("R15", f"item {i['id']}: description_hash stands only for the description of an "
                         "'other' execution gap in the minimized profile")
        if not other:
            continue
        if minimized:
            if "description_hash" not in i:
                error("R15", f"item {i['id']}: an 'other' execution gap in the minimized profile carries "
                             "description_hash, the sha256 of its description kept aside")
        elif visible_chars(i.get("description", "")) < OTHER_GAP_MIN_CHARS:
            error("R15", f"item {i['id']}: an 'other' execution gap needs a description of at least "
                         f"{OTHER_GAP_MIN_CHARS} characters besides whitespace: 'other' does not say which gap")


# ASCII digits and fullmatch, for the reasons VERSION_FORM gives: `\d` takes any
# Unicode digit and `match` lets a trailing line break through.
DATE_TIME_FORM = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?"
    r"(?:[Zz]|([+-])([0-9]{2}):([0-9]{2}))"
)


def date_time_problem(value: str) -> str | None:
    """Why `value` is not an RFC 3339 date-time with its zone, or None when it is.

    Arithmetic over the digits and no date library: both implementations have to
    accept the same strings, and `datetime` and the `Date` of JS disagree at the
    edges, where one refuses year 0000 and the other rolls 30 February into
    March. A leap second and year 0000 are refused, though RFC 3339 has both:
    neither type can hold 23:59:60, `datetime` cannot hold year 0000, and a
    value its readers cannot represent is not one to hand them as valid.
    """
    m = DATE_TIME_FORM.fullmatch(value)
    if m is None:
        return "is not an RFC 3339 date-time with its zone, as in 2026-07-15T18:40:00-03:00"
    year, month, day, hour, minute, second = (int(m.group(k)) for k in range(1, 7))
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if year == 0:
        return "names year 0000, which the readers of this field cannot hold"
    if not 1 <= month <= 12 or not 1 <= day <= days[month - 1]:
        return "names a date that does not exist"
    if hour > 23 or minute > 59 or second > 59:
        return "names a time that does not exist"
    if m.group(8) is not None and (int(m.group(9)) > 23 or int(m.group(10)) > 59):
        return "names a zone offset that does not exist"
    return None


def parse_date_time(value: str) -> datetime | None:
    """The instant a date-time that passes `date_time_problem` names.

    For the readers: `datetime.fromisoformat` does not read everything the rule
    admits (a lowercase `z`, a fraction that is not three or six digits before
    Python 3.11), and a declaration the validator accepted is not one the report
    gets to call undated. None for what the rule refuses.
    """
    m = DATE_TIME_FORM.fullmatch(value)
    if m is None or date_time_problem(value) is not None:
        return None
    year, month, day, hour, minute, second = (int(m.group(k)) for k in range(1, 7))
    micro = int((m.group(7) or "")[:6].ljust(6, "0"))
    offset = timedelta(0)
    if m.group(8) is not None:
        offset = timedelta(hours=int(m.group(9)), minutes=int(m.group(10)))
        if m.group(8) == "-":
            offset = -offset
    return datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone(offset))


def _date_time_errors(a: dict, error) -> None:
    """R16: what the schema calls `format: date-time` is a date-time.

    In Draft 2020-12 `format` is an annotation, so the schema layer let "ayer"
    through and the report had to guess the date. The format checker of
    jsonschema would not close it: it checks date-time only when an optional
    package is installed and passes everything in silence when it is not, so
    the verdict would follow whatever pip resolved.
    """
    dated = [("event.created_at", a["event"]["created_at"])]
    dated += [(f"item {i['id']}: lead_acceptance.date", i["lead_acceptance"]["date"])
              for i in a["residue"].get("items", []) if "lead_acceptance" in i]
    for where, value in dated:
        problem = date_time_problem(value)
        if problem is not None:
            error("R16", f"{where} {problem}: got {value!r}")


def rule_errors(a: dict) -> list[str]:
    """Structural rules over an artifact already valid against the schema."""
    e: list[str] = []

    def error(rule: str, msg: str) -> None:
        e.append(f"[{rule}] {msg}")

    profile = a["profile"]
    findings = a.get("findings", [])
    residue = a["residue"]
    items = residue.get("items", [])
    by_id = {h["id"]: h for h in findings}
    gate = a["event"]["gate"]
    level = a["event"]["criticality_level"]

    # R0: without a human arbiter the event does not comply with the protocol (section 6).
    if not a["actors"]["human_arbiter"]["present"]:
        error("R0", "event without a human arbiter present")

    # R10: in the full profile, the findings list IS the declaration of what was
    # found. An absent list means nothing was declared; a present empty list is
    # the explicit statement that the round found nothing, which is valid data
    # and has to stay possible: otherwise the guide promises a clean round can be
    # declared and the validator refuses it, which is where a first-time user
    # gets stuck with no way out.
    if profile == "full":
        declared = a["metrics"]["counts"]["total_findings"]
        if "findings" not in a:
            error(
                "R10",
                "full profile without a findings list: list every finding of the round. If "
                "the round found nothing, declare it with an empty list and total_findings=0",
            )
        elif not findings and declared != 0:
            error(
                "R10",
                f"full profile lists no findings but metrics declare {declared}: either list "
                "them or set the counts to zero. A count without its findings is not a record",
            )

    # R1: every finding whose state joins the residue has its item, and every
    # item with a reference points to an existing finding of the right state.
    #
    # Presencia y no truthiness, por lo mismo que R6: desde que la lista vacia
    # es un resultado valido, un item que referencia un hallazgo inexistente
    # quedaba sin que nadie lo mirara. Con la lista vacia no hay estados que
    # unir al residuo, pero cualquier referencia sigue apuntando a la nada.
    if a.get("findings") is not None:
        refs = {i.get("finding_ref") for i in items if i.get("finding_ref")}
        for h in findings:
            if h["final_state"] in RESIDUE_STATES and h["id"] not in refs:
                error("R1", f"finding {h['id']} ({h['final_state']}) without a residue item")
        for i in items:
            ref = i.get("finding_ref")
            if ref:
                if ref not in by_id:
                    error("R1", f"item {i['id']} references nonexistent finding {ref}")
                else:
                    st = by_id[ref]["final_state"]
                    if st in EXPECTED_CLASS and i["class"] != EXPECTED_CLASS[st]:
                        error("R1", f"item {i['id']} class {i['class']} does not match state {st} of {ref}")

    # R2: no generic markers in text declarations.
    texts = []
    if residue.get("declared_absence"):
        texts.append(("residue.declaration", residue.get("declaration", "")))
    for i in items:
        if "description" in i:
            texts.append((f"residue.items[{i['id']}].description", i["description"]))
    for where, t in texts:
        if t.strip().lower() in GENERIC_MARKERS:
            error("R2", f"generic marker in {where}: '{t}'")

    # R2 bis: unfilled template markers, in any field.
    # Without this, a minimized-profile template would validate straight from the factory.
    def find_template_marker(value, path: str) -> None:
        if isinstance(value, str) and value.startswith(TEMPLATE_MARKER):
            error("R2", f"unfilled template marker in {path}")
        elif isinstance(value, dict):
            for k, v in value.items():
                find_template_marker(v, f"{path}.{k}")
        elif isinstance(value, list):
            for n, v in enumerate(value):
                find_template_marker(v, f"{path}[{n}]")

    find_template_marker(a, "artifact")

    # R3: the abbreviated path is incompatible with the five protected cases (3.2).
    ap = a["event"]["abbreviated_path"]
    if ap.get("used") and ap.get("protected_cases_touched"):
        error("R3", "abbreviated path used on a change that touches protected cases of 3.2")

    # R4: decorrelation. Hasta v0.3 la regla era absoluta: familia distinta o la
    # declaracion se rechaza. Eso dejaba sin poder declarar nada a quien no tiene
    # un segundo modelo, aunque dijera la verdad sobre lo que hizo, y empujaba la
    # unica salida honesta fuera del registro. Desde v0.4 la independencia se
    # DECLARA siempre y la regla verifica que lo declarado coincida con las
    # familias declaradas; el minimo exigible por nivel lo fija la politica, y
    # cualquier cosa por debajo de cross_family arrastra su propio residuo.
    gen_family = a["actors"]["generator"]["family"]
    if applies_from(a["schema"], "residue/v0.4"):
        _independence_errors(a, gen_family, error)
    else:
        for r in a["actors"]["reviewers"]:
            if r["family"] == gen_family:
                error("R4", f"reviewer {r['reviewer_id']} shares family ({gen_family}) with the generator: no decorrelation")

    # R5: Level A + execution gap demands written acceptance by a lead (section 7).
    if level == "A":
        for i in items:
            if i["class"] == "execution_gap" and "lead_acceptance" not in i:
                error("R5", f"item {i['id']}: execution gap in Level A without lead acceptance (blocks the merge)")

    # R6: counts coherent with the findings list (when present).
    #
    # Presencia y no truthiness: con la lista vacia, la guarda anterior salteaba
    # toda la coherencia, y un artefacto que declaraba cero hallazgos podia
    # contar tres incorporados y un escalado en los subconteos sin que nada lo
    # mirara. Cero hallazgos es un resultado valido; cero hallazgos con conteos
    # que dicen otra cosa no lo es.
    if a.get("findings") is not None:
        c = a["metrics"]["counts"]

        def count(state: str) -> int:
            return sum(1 for h in findings if h["final_state"] == state)

        expected = {
            ("valid", "incorporated"): count("incorporated"),
            ("valid", "debt_recorded"): count("debt_recorded"),
            ("valid", "owner_decision"): count("owner_decision"),
            ("false_positives", "refuted_verifiable"): count("refuted_verifiable"),
            ("false_positives", "refuted_interpretive"): count("refuted_interpretive"),
        }
        for (group, field), v in expected.items():
            if c[group][field] != v:
                error("R6", f"count {group}.{field}={c[group][field]} but the list has {v}")
        if c["escalated_open"] != count("escalated_open"):
            error("R6", f"escalated_open={c['escalated_open']} but the list has {count('escalated_open')}")
        if c["total_findings"] != len(findings):
            error("R6", f"total_findings={c['total_findings']} but the list has {len(findings)}")

    # R13: local identifiers are unique, and every reference resolves.
    #
    # Desde v0.4, que es la version vigente cuando se introdujo: una declaracion
    # emitida bajo un identificador anterior se sigue juzgando con las reglas de
    # su contrato.
    if applies_from(a["schema"], "residue/v0.4"):
        #
        # El esquema ya declara que `origin` es un reviewer_id y que un item de
        # correlacion cubre UN revisor degradado. Sin esto, un hallazgo podia quedar
        # atribuido a alguien que no esta en la declaracion, que es exactamente lo
        # que un registro de auditoria no puede permitirse.
        ids_revisores = [r["reviewer_id"] for r in a["actors"]["reviewers"]]
        for etiqueta, valores in (
            ("reviewer_id", ids_revisores),
            ("finding id", [h["id"] for h in findings]),
            ("residue item id", [i["id"] for i in items]),
        ):
            repetidos = sorted({v for v in valores if valores.count(v) > 1})
            for v in repetidos:
                error("R13", f"{etiqueta} {v!r} is declared more than once: an identifier that names "
                             "two things cannot anchor a reference")
        conocidos = set(ids_revisores)
        for h in findings:
            if h["origin"] not in conocidos:
                error("R13", f"finding {h['id']} is attributed to reviewer {h['origin']!r}, which is "
                             "not among the declared reviewers")
        for i in items:
            ref = i.get("reviewer_ref")
            if ref is not None and ref not in conocidos:
                error("R13", f"item {i['id']} references reviewer {ref!r}, which is not among the "
                             "declared reviewers")

    # R7: in the diff gate, every incorporated finding closes with its fix verified.
    if gate == "diff":
        for h in findings:
            if h["final_state"] == "incorporated":
                v = h.get("fix_verification")
                if not v:
                    error("R7", f"finding {h['id']} incorporated in the diff gate without fix verification")
                elif v["type"] == "pending_in_diff_gate":
                    error("R7", f"finding {h['id']}: fix verification cannot stay pending in the diff gate itself")

    # R8: an interpretive refutation always asks for human attention (section 6).
    for i in items:
        if i.get("refutation_type") == "interpretive" and not i.get("requires_human_attention"):
            error("R8", f"item {i['id']}: interpretive refutation with requires_human_attention=false")

    # R9: the minimized profile strips the free text listed below. It narrows
    # the leak channel; it does not close it: the fields this rule does not
    # reach still admit free prose. The documents say so; this comment used to
    # claim the opposite.
    if profile == "minimized":
        for h in findings:
            for field in MINIMIZED_FORBIDDEN_TEXT_FIELDS & h.keys():
                error("R9", f"finding {h['id']}: field '{field}' forbidden in the minimized profile")
            ev = h.get("evidence", {})
            if "text" in ev or "link" in ev:
                error("R9", f"finding {h['id']}: evidence with text or link in the minimized profile (hash only)")
        for i in items:
            if "description" in i:
                error("R9", f"item {i['id']}: description forbidden in the minimized profile")
            ev = i.get("evidence", {})
            if "text" in ev or "link" in ev:
                error("R9", f"item {i['id']}: evidence with text or link in the minimized profile (hash only)")
        if a["event"]["repository"].startswith("http"):
            error("R9", "minimized profile with a clear repository URL (use a hash or opaque identifier)")

    if applies_from(a["schema"], "residue/v0.5"):
        _plan_followup_errors(a, error)
        _other_gap_errors(a, error)
        _date_time_errors(a, error)

    return e


def validate_artifact(artifact: dict, schema: dict | None = None) -> list[str]:
    """Validate a complete artifact. Returns the list of errors (empty if valid).

    The declared version is read FIRST and selects shape and rules together. A
    single combined shape let a v0.2 declaration borrow fields from v0.3, which
    is the opposite of what versioning is for: a record is validated under the
    rules of the version it was written under, and nothing else.

    An explicit `schema` argument still wins, for callers that need to check an
    artifact against a specific version on purpose.
    """
    if isinstance(artifact, dict) and isinstance(artifact.get("esquema"), str) \
            and artifact["esquema"].startswith("residuo/"):
        return [
            "[schema] artifact declares 'esquema: residuo/v0.1' (Spanish keys). "
            f"This disensor validates {CURRENT}, which renamed every key and enum "
            "to English. See the ES-EN glossary in the repository README to migrate."
        ]
    if schema is None:
        declared = artifact.get("schema") if isinstance(artifact, dict) else None
        # El discriminador viene de afuera y puede ser cualquier cosa: una lista
        # o un objeto reventaban la busqueda con TypeError, y ni el CLI ni el
        # gate lo atrapan. Un artefacto de tres bytes tumbaba el proceso en vez
        # de recibir el error que le corresponde.
        if not isinstance(declared, str) or declared not in SCHEMA_FILES:
            conocidas = ", ".join(sorted(SCHEMA_FILES))
            return [
                f"[schema] the artifact declares schema {declared!r}, which this disensor does "
                f"not know how to validate (it reads {conocidas}). A declaration is validated "
                "under the version it declares; guessing one would validate it under rules it "
                "was never written for."
            ]
        schema = load_schema(declared)
    errors = schema_errors(artifact, schema)
    if errors:
        return errors
    return rule_errors(artifact)
