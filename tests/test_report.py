"""`disensor report`: the HTML that reads the declarations and never validates them.

Two invariants carry the suite. The report is a pure function of the
declarations: no timestamp, no local path, so two runs over the same directory
give identical bytes. And it loads nothing: no stylesheet, script, image or
font from anywhere, enforced by a Content-Security-Policy in the file itself,
because the first regulated user opens it on a machine without internet.

The numbers of the real corpus are compared two ways (what the report read
against what each declaration declares in `metrics.counts`), never fixed as
constants: every event adds a declaration and the suite has to keep passing.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pytest

from disensor.cli import build_parser
from disensor.report import (
    AGAINST_NAME,
    MAX_BUCKETS,
    CLASS_NAME,
    CONFINEMENT_NAME,
    FIX_TYPE_NAME,
    GAP_REASON_NAME,
    GATE_NAME,
    HARDENING_NAME,
    INDEPENDENCE_NAME,
    SEVERITY_LEVEL,
    SEVERITY_NAME,
    STATE_NAME,
    E,
    Source,
    report_mode,
    aggregate,
    build_html,
    group_repository,
    parse_created,
    read_directory,
    split_location,
    time_series,
    write_html,
)
from disensor.rules import CURRENT, load_schema

ROOT = Path(__file__).resolve().parents[1]
RESIDUE = ROOT / ".residue"
VECTORS = ROOT / "spec" / "vectors"
EXAMPLES = ROOT / "spec" / "examples"
CURRENT_TAG = CURRENT.split("/")[1]


def artifact(version: str, name: str) -> dict:
    return json.loads((VECTORS / version / f"{name}.json").read_text(encoding="utf-8"))["artifact"]


def example(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def write(directory: Path, name: str, data) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return path


def html_of(directory: Path) -> str:
    declarations, unreadable = read_directory(directory)
    return build_html(declarations, unreadable, Source(directory=".residue"))


def run(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


# --- the real corpus ----------------------------------------------------------

def test_reads_the_real_corpus_without_exceptions():
    declarations, unreadable = read_directory(RESIDUE)
    assert len(declarations) >= 44
    assert unreadable == []


def test_the_states_read_match_the_counts_each_declaration_declares():
    """The check the prototype ran on the side, as a test and not as render logic:
    the report shows `metrics.counts` as declared, and this is where read and
    declared are compared."""
    declarations, _ = read_directory(RESIDUE)
    read = Counter(f["state"] for d in declarations for f in d["findings"])
    declared = Counter()
    for d in declarations:
        c = d["counts"]
        declared["total"] += c["total_findings"]
        for key, n in c["valid"].items():
            declared[key] += n
        for key, n in c["false_positives"].items():
            declared[key] += n
        declared["escalated_open"] += c["escalated_open"]
    assert sum(read.values()) == declared["total"] >= 173
    for state in STATE_NAME:
        assert read[state] == declared[state], state


def test_residue_items_attention_and_absences_match_an_independent_walk():
    items = attention = absences = 0
    for path in RESIDUE.glob("*.json"):
        raw = json.loads(path.read_text(encoding="utf-8"))
        residue = raw["residue"]
        absences += 1 if residue.get("declared_absence") else 0
        for it in residue.get("items") or []:
            items += 1
            attention += 1 if it.get("requires_human_attention") else 0
    declarations, unreadable = read_directory(RESIDUE)
    model = aggregate(declarations, unreadable)
    assert sum(len(d["items"]) for d in declarations) == items
    # Every item marked for attention is in exactly one group of the open
    # view, whatever its class; the ones not marked are in none.
    in_queue = [r for _, _, _, rows in model.open_groups for r in rows if r["kind"] == "item"]
    assert len(in_queue) == attention
    assert sum(1 for d in declarations if d["absence"]) == absences


# --- profiles and versions -----------------------------------------------------

MINIMIZED = ("valid_minimized_profile", "valid_minimized_opaque_extensions", "valid_minimized_declared_absence")


@pytest.mark.parametrize("name", MINIMIZED)
def test_a_minimized_vector_renders_without_mute_blanks(tmp_path, name):
    """Every field the profile strips is named in the page, never left as a hole:
    the first regulated client will have nothing but states and severities."""
    write(tmp_path / ".residue", f"{name}.json", artifact("v0.4", name))
    page = html_of(tmp_path / ".residue")
    assert "perfil minimizado" in page
    assert "sha256:f1e2d3c4b5a69788" in page  # the hashed repository, as is
    assert "<dd></dd>" not in page
    assert not re.search(r"\b(None|null|undefined)\b", page)
    assert chr(0x2014) not in page  # no em dash anywhere in what the template writes


def test_minimized_cases_say_why_the_view_is_empty(tmp_path):
    write(tmp_path / ".residue", "a.json", artifact("v0.4", "valid_minimized_profile"))
    page = html_of(tmp_path / ".residue")
    assert "sin títulos ni descripciones: perfil minimizado" in page


def test_one_vector_per_schema_version_in_the_same_directory(tmp_path):
    residue = tmp_path / ".residue"
    write(residue, "a.json", artifact("v0.2", "valid_real_01_plan_gate"))
    write(residue, "b.json", artifact("v0.3", "valid_diff_gate"))
    write(residue, "c.json", artifact("v0.4", "valid_diff_gate"))
    declarations, unreadable = read_directory(residue)
    assert len(declarations) == 3 and unreadable == []
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    for version in ("residue/v0.2", "residue/v0.3", "residue/v0.4"):
        assert version in page
    assert "v0.2 no registra ubicaciones" in page
    assert "no declarada en v0.2" in page  # independence, a v0.4 field, read from an older version


# --- what cannot be read -------------------------------------------------------

def test_unreadable_files_are_listed_and_never_stop_the_report(tmp_path, monkeypatch, capsys):
    """Broken JSON, an empty object, and two files that have `schema` and `event`
    and nothing else of a declaration: one of them an `event` that is a list, the
    other a `findings` that is a string. All four go to the list; the valid one
    still renders."""
    residue = tmp_path / ".residue"
    write(residue, "valida.json", example("example_2_diff_gate.json"))
    write(residue, "roto.json", "{ esto no es JSON")
    write(residue, "vacio.json", "{}")
    write(residue, "evento-lista.json", {"schema": "residue/v0.4", "event": [1]})
    malformed = example("example_2_diff_gate.json")
    malformed["findings"] = "x"
    write(residue, "hallazgos-texto.json", malformed)
    monkeypatch.chdir(tmp_path)
    assert run(["report"]) == 0
    out = capsys.readouterr().out
    assert "4 files unreadable" in out
    lines = out.strip().splitlines()
    assert lines[-2].startswith("1 declaration,")
    assert lines[-1].startswith("the latest declaration (")  # the path is always the last line
    assert lines[-1].endswith(str(tmp_path / "informe-residuo.html"))
    page = (tmp_path / "informe-residuo.html").read_text(encoding="utf-8")
    for name in ("roto.json", "vacio.json", "evento-lista.json", "hallazgos-texto.json"):
        assert name in page
    assert "no se pudieron leer" in page


# --- the file loads nothing ----------------------------------------------------

def test_the_page_loads_nothing_from_outside(tmp_path):
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))
    page = html_of(residue)
    for forbidden in ("<link", "<script src", "<img", "<iframe", "@import", "url(", "file:"):
        assert forbidden not in page, forbidden
    assert "Content-Security-Policy" in page and "default-src 'none'" in page
    assert str(residue) not in page and str(tmp_path) not in page


# --- order and reproducibility -------------------------------------------------

def test_a_repeated_created_at_orders_by_event_id_and_the_bytes_are_reproducible(tmp_path):
    residue = tmp_path / ".residue"
    base = example("example_2_diff_gate.json")
    for event_id, name in (("bbbbbbbb-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "z.json"),
                           ("aaaaaaaa-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "y.json")):
        data = json.loads(json.dumps(base))
        data["event"]["event_id"] = event_id
        write(residue, name, data)
    declarations, _ = read_directory(residue)
    assert [d["event_id"][:8] for d in declarations] == ["bbbbbbbb", "aaaaaaaa"]
    assert html_of(residue) == html_of(residue)


def test_a_naive_date_reads_as_utc_and_orders_the_same_on_any_host(tmp_path):
    when, naive = parse_created("2026-09-01T10:00:00")
    assert naive and when == datetime(2026, 9, 1, 10, 0, tzinfo=timezone.utc)
    residue = tmp_path / ".residue"
    base = example("example_2_diff_gate.json")
    for event_id, created in (("aaaaaaaa-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "2026-09-01T10:00:00"),
                              ("bbbbbbbb-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "2026-09-01T08:00:00-03:00")):
        data = json.loads(json.dumps(base))
        data["event"]["event_id"] = event_id
        data["event"]["created_at"] = created
        write(residue, f"{event_id[:8]}.json", data)
    declarations, _ = read_directory(residue)
    # 08:00-03:00 is 11:00 UTC, later than the naive 10:00 read as UTC.
    assert [d["event_id"][:8] for d in declarations] == ["bbbbbbbb", "aaaaaaaa"]
    assert "sin zona horaria" in html_of(residue)


# --- vocabulary against the schema ----------------------------------------------

def test_the_vocabulary_covers_every_enum_of_the_current_schema():
    """Same guard as the PR comment: a value the schema adds cannot fall through
    as its raw identifier without the suite saying so."""
    s = load_schema()
    finding = s["$defs"]["finding"]["properties"]
    item = s["$defs"]["residue_item"]["properties"]
    reviewer = s["properties"]["actors"]["properties"]["reviewers"]["items"]["properties"]
    assert set(CLASS_NAME) == set(item["class"]["enum"])
    assert set(GAP_REASON_NAME) == set(item["gap_reason"]["enum"])
    assert set(STATE_NAME) == set(finding["final_state"]["enum"])
    assert set(SEVERITY_NAME) == set(SEVERITY_LEVEL) == set(finding["severity"]["enum"])
    assert set(AGAINST_NAME) == set(finding["verification"]["properties"]["against"]["enum"])
    assert set(FIX_TYPE_NAME) == set(finding["fix_verification"]["properties"]["type"]["enum"])
    assert set(INDEPENDENCE_NAME) == set(reviewer["independence"]["enum"])
    assert set(HARDENING_NAME) == set(reviewer["hardening"]["enum"])
    assert set(CONFINEMENT_NAME) == set(reviewer["confinement"]["properties"]["mode"]["enum"])
    assert set(GATE_NAME) == set(s["properties"]["event"]["properties"]["gate"]["enum"])


# --- normalisation -------------------------------------------------------------

def test_the_three_spellings_of_the_repository_group_as_one_and_the_original_stays(tmp_path):
    spellings = ("github.com/NicolasRocchia/disensor", "https://github.com/NicolasRocchia/disensor.git",
                 "https://github.com/NicolasRocchia/disensor")
    assert {group_repository(s) for s in spellings} == {"github.com/NicolasRocchia/disensor"}
    hashed = "sha256:" + "f" * 64
    assert group_repository(hashed) == hashed
    residue = tmp_path / ".residue"
    base = example("example_2_diff_gate.json")
    for i, spelling in enumerate(spellings):
        data = json.loads(json.dumps(base))
        data["event"]["event_id"] = f"{i:08d}-1a2b-4c3d-8e5f-6a7b8c9d0e1f"
        data["event"]["repository"] = spelling
        write(residue, f"{i}.json", data)
    declarations, unreadable = read_directory(residue)
    assert aggregate(declarations, unreadable).repositories == ["github.com/NicolasRocchia/disensor"]
    assert sorted(d["repository"] for d in declarations) == sorted(spellings)


def test_a_location_splits_only_when_every_part_looks_like_a_path():
    assert split_location("README.md, README.es.md") == ["README.md", "README.es.md"]
    assert split_location("src/disensor/gate.py") == ["src/disensor/gate.py"]
    assert split_location("gate.py, the part that posts the comment") == ["gate.py, the part that posts the comment"]
    assert split_location(None) == []


# --- the command ---------------------------------------------------------------

def test_since_filters_by_date_and_keeps_what_it_cannot_date(tmp_path, monkeypatch, capsys):
    residue = tmp_path / ".residue"
    base = example("example_2_diff_gate.json")
    for event_id, created in (("aaaaaaaa-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "2026-08-01T10:00:00-03:00"),
                              ("bbbbbbbb-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "2026-09-10T10:00:00-03:00"),
                              ("cccccccc-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "ayer a la tarde")):
        data = json.loads(json.dumps(base))
        data["event"]["event_id"] = event_id
        data["event"]["created_at"] = created
        write(residue, f"{event_id[:8]}.json", data)
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--since", "2026-09-01"]) == 0
    assert capsys.readouterr().out.startswith("2 declarations,")
    page = (tmp_path / "informe-residuo.html").read_text(encoding="utf-8")
    assert "bbbbbbbb" in page and "cccccccc" in page and "aaaaaaaa" not in page
    assert "fecha ilegible" in page
    assert "sólo declaraciones desde el 01/09/2026 (2 de 3)" in page


def test_exit_codes_for_a_missing_and_an_empty_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert run(["report"]) == 2
    (tmp_path / ".residue").mkdir()
    assert run(["report"]) == 1
    assert not (tmp_path / "informe-residuo.html").exists()
    err = capsys.readouterr().err
    assert "is not a directory" in err and "has no declarations" in err


@pytest.mark.parametrize("out", [".residue/informe.html", ".residue/../.residue/informe.html"])
def test_an_output_inside_the_evidence_directory_is_refused(tmp_path, monkeypatch, capsys, out):
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--out", out]) == 3
    assert "inside the evidence directory" in capsys.readouterr().err
    assert list((tmp_path / ".residue").glob("*.html")) == []


def test_an_absolute_alias_of_the_evidence_directory_is_refused_too(tmp_path, monkeypatch):
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--out", str((tmp_path / ".residue" / "x.html").resolve())]) == 3


def test_a_symlink_to_the_evidence_directory_counts_as_the_evidence_directory(tmp_path, monkeypatch):
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    link = tmp_path / "alias"
    try:
        os.symlink(tmp_path / ".residue", link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the suite create symlinks")
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--out", "alias/informe.html"]) == 3


def test_the_summary_line_and_quiet(tmp_path, monkeypatch, capsys):
    """The terminal answers what the page opens with: the digest of the open
    view, then what the latest declaration left open, and the path last."""
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    monkeypatch.chdir(tmp_path)
    assert run(["report"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out == [
        "1 declaration, 2 declared open: 1 awaits a decision (oldest 2026-07-15), "
        "1 execution gap with human attention",
        f"the latest declaration (7c8d9e0f) left 2 items open -> {tmp_path / 'informe-residuo.html'}",
    ]
    write(tmp_path / "quiet", "a.json", nothing_open())
    assert run(["report", "--residue", "quiet", "--out", "quiet.html"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out == [
        "1 declaration, nothing declared open",
        f"the latest declaration (0e0e0e0e) left nothing open -> {tmp_path / 'quiet.html'}",
    ]
    assert run(["report", "--quiet"]) == 0
    assert capsys.readouterr().out == ""


def nothing_open() -> dict:
    """A declaration newer than the two examples that leaves nothing open: its
    findings closed by the cycle, its one item not marked for attention."""
    data = example("example_1_plan_gate.json")
    data["event"]["event_id"] = "0e0e0e0e-0000-4000-8000-000000000000"
    data["event"]["created_at"] = "2026-08-01T10:00:00-03:00"
    for f in data["findings"]:
        if f["final_state"] == "owner_decision":
            f["final_state"] = "incorporated"
    assert all(not it["requires_human_attention"] for it in data["residue"]["items"])
    return data


def test_the_open_view_groups_rows_by_what_they_ask_and_the_digest_sums_the_groups(tmp_path):
    """The escalation item r1 points at the escalated finding h2: one decision,
    one row, carrying the finding's title. The accepted risk is folded; the
    items not marked for attention stay out; the digest says the numbers of
    the groups and the oldest date of each."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_1_plan_gate.json"))
    write(residue, "b.json", example("example_2_diff_gate.json"))
    declarations, unreadable = read_directory(residue)
    model = aggregate(declarations, unreadable)
    groups = {key: rows for key, _, _, rows in model.open_groups}
    assert [(r["kind"], r["id"]) for r in groups["decision"]] == [("item", "r1")]
    assert [r["id"] for r in groups["gap:environment_not_reproducible"]] == ["r3"]
    assert [r["id"] for r in groups["accepted"]] == ["h6"]
    assert not groups["debt"] and not groups["judgement"] and not groups["reviewer"]
    assert model.open_total == 3
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    assert '<div class="txt origen"><b>Escalado abierto</b> ' in page
    assert "<b>3</b> ítems declarados abiertos, sin evidencia posterior de cierre." in page
    assert "<b>1</b> espera una decisión, la más vieja declarada el 15/07/2026" in page
    assert "<b>1</b> hueco de ejecución que pide atención humana: 1 entorno no reproducible." in page
    assert "<b>1</b> riesgo aceptado por el dueño, plegado al final: no pide acción." in page
    assert '<details class="grupo plegado" data-grupo="accepted">' in page
    assert 'data-grupo="debt"' not in page
    # The switch orders each group by its own index: one row zero per group shown.
    assert page.count('data-orden="0"') == 3


def test_a_finding_ref_from_an_item_that_asks_something_else_hides_nothing(tmp_path):
    """The schema lets any residue item point at any finding, and the rules
    only tie class to state for three states. An attention-marked
    reviewer_correlation item pointing at an owner_decision finding is valid,
    and the accepted risk has to stay in its group and in the digest: the row
    folds into the item only when both ask the same thing. Found by the
    reviewer of the round that declared this change."""
    data = example("example_1_plan_gate.json")
    accepted = next(f for f in data["findings"] if f["final_state"] == "owner_decision")
    data["residue"]["items"].append({
        "id": "r99", "class": "reviewer_correlation",
        "reviewer_ref": data["actors"]["reviewers"][0]["reviewer_id"],
        "finding_ref": accepted["id"], "requires_human_attention": True,
        "description": "the reviewer shares the generator's family, for this event only",
    })
    from disensor.rules import validate_artifact
    assert not validate_artifact(data)
    residue = tmp_path / ".residue"
    write(residue, "a.json", data)
    declarations, unreadable = read_directory(residue)
    model = aggregate(declarations, unreadable)
    groups = {key: [(r["kind"], r["id"]) for r in rows] for key, _, _, rows in model.open_groups}
    assert groups["reviewer"] == [("item", "r99")]
    assert groups["accepted"] == [("finding", accepted["id"])]
    assert model.open_total == 2
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    assert "<b>1</b> riesgo aceptado por el dueño" in page
    assert E(accepted["risk_record"]) in page


# --- the board ------------------------------------------------------------------

def board_of(page: str) -> str:
    return page[page.index('id="v-tablero"'):page.index("</main>")]


def test_the_board_sums_what_its_panels_list_and_opens_with_the_limit(tmp_path):
    """The board is for whoever coordinates: each figure on top is the length
    of the panel under it, the note that nothing records a closure comes
    before the first panel, the decisions carry the date the age cuts are
    counted from, and the tab and its anchor exist."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_1_plan_gate.json"))
    write(residue, "b.json", example("example_2_diff_gate.json"))
    write(residue, "c.json", nothing_open())
    declarations, unreadable = read_directory(residue)
    model = aggregate(declarations, unreadable)
    groups = {key: rows for key, _, _, rows in model.open_groups}
    assert (len(groups["decision"]), len(groups["debt"]), len(groups["accepted"])) == (1, 0, 1)
    assert (model.gaps_total, model.gaps_attention) == (1, 1)
    board = board_of(build_html(declarations, unreadable, Source(directory=".residue")))
    assert '<span class="rotulo">Esperan una decisión</span><span class="valor">1</span>' in board
    assert '<span class="rotulo">Deudas anotadas</span><span class="valor">0</span>' in board
    assert '<span class="rotulo">Huecos de ejecución</span><span class="valor">1</span>' in board
    assert board.index("El artefacto no registra cierres") < board.index('<section class="panel')
    assert board.count("data-desde=") == 1
    assert "Ninguna deuda registrada." in board
    assert '<span class="n">entorno no reproducible</span>' in board
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    assert 'data-v="tablero">Tablero</button>' in page
    assert 'location.hash === "#tablero"' in page


def test_the_board_counts_process_health_over_the_events_that_declare_the_field(tmp_path):
    """Independence and hardening did not exist before v0.4: a v0.3
    declaration is not a failed one but one that does not declare the field,
    and each meter says how many do not."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))   # cross_family, no hardening, confinement verified
    write(residue, "b.json", artifact("v0.3", "valid_diff_gate"))   # neither independence nor hardening
    declarations, unreadable = read_directory(residue)
    h = aggregate(declarations, unreadable).health
    assert h["events"] == 2
    assert (h["cross_family"], h["independence_declared"]) == (1, 1)
    assert (h["hardening_verified"], h["hardening_declared"]) == (0, 0)
    assert (h["confinement_verified"], h["arbiter"], h["absence"]) == (2, 2, 0)
    board = board_of(build_html(declarations, unreadable, Source(directory=".residue")))
    assert "1 declaración no trae el campo (v0.3)" in board
    assert f"2 declaraciones no traen el campo (v0.3 y {CURRENT_TAG})" in board
    assert '<div class="v">1 de 1</div>' in board
    assert '<div class="v">0 de 0</div>' in board


def test_a_corpus_of_the_current_version_alone_is_not_told_about_older_versions(tmp_path):
    """Las dos notas nombraban v0.2 y v0.3 sin mirar el corpus: en un
    repositorio que solo tiene la versión vigente afirmaban algo falso de sus declaraciones (#183)."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))   # vigente, hallazgos sin ubicacion, sin hardening
    page = html_of(residue)
    assert "3 hallazgos no registran ubicación." in page
    assert f"1 declaración no trae el campo ({CURRENT_TAG})" in page
    assert "v0.2" not in page and "v0.3" not in page and "v0.4" not in page


def test_the_location_note_counts_the_findings_that_come_from_v02(tmp_path):
    residue = tmp_path / ".residue"
    viejo = artifact("v0.2", "valid_real_01_plan_gate")
    write(residue, "a.json", viejo)
    write(residue, "b.json", example("example_2_diff_gate.json"))
    page = html_of(residue)
    de_v02 = sum(1 for f in viejo["findings"] if not f.get("location"))
    assert de_v02
    assert f"{de_v02 + 3} hallazgos no registran ubicación ({de_v02} de v0.2, que no la traía)." in page


def test_every_issue_of_disensor_is_cited_with_its_full_address(tmp_path):
    """Un `#66` suelto, leido dentro de otro repositorio, nombra el issue que
    ese repositorio tenga con ese numero; y las dos vistas citaban numeros
    distintos para el mismo hueco (#183)."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))
    page = html_of(residue)
    cierres = '<a href="https://github.com/NicolasRocchia/disensor/issues/66" rel="noopener">#66</a>'
    plana = " ".join(page.split())
    assert plana.count(f"Es un hueco conocido del esquema (issue {cierres} de disensor)") == 2
    prosa = re.sub("<(script|style)[ >].*?</(script|style)>", "", page, flags=re.S)
    assert re.findall("issues? #[0-9]+", prosa) == []
    assert 'issues/6"' not in page


def test_the_board_counts_declarations_per_week_and_names_the_bucket(tmp_path):
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_1_plan_gate.json"))   # 2026-06-28, ISO week 26
    write(residue, "b.json", example("example_2_diff_gate.json"))   # 2026-07-15, week 29
    write(residue, "c.json", nothing_open())                        # 2026-08-01, week 31
    declarations, unreadable = read_directory(residue)
    model = aggregate(declarations, unreadable)
    assert model.week_unit == "week"
    assert [s["declarations"] for s in model.by_week] == [1, 0, 0, 1, 0, 1]
    board = board_of(build_html(declarations, unreadable, Source(directory=".residue")))
    assert "Declaraciones por semana" in board
    assert 'title="semana 26, desde el 22/06/2026: 1 declaración"' in board
    assert board.count("<span>S") == 6


def test_the_block_of_the_latest_declaration_shows_what_it_left_open_and_says_when_nothing(tmp_path):
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_1_plan_gate.json"))
    write(residue, "b.json", example("example_2_diff_gate.json"))
    latest_id = example("example_2_diff_gate.json")["event"]["event_id"]
    declarations, unreadable = read_directory(residue)
    model = aggregate(declarations, unreadable)
    assert [(r["kind"], r["id"]) for r in model.now_rows] == [("item", "r1"), ("item", "r3")]
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    block = page[page.index('<section class="ahora">'):page.index("</section>", page.index('<section class="ahora">'))]
    assert "Lo que dejó abierto la última declaración" in block
    assert f'<span class="c">2</span><span class="d"><a href="#d-{latest_id}">' in block
    # Rows of the block carry no order index and no tag: the heading says whose they are.
    assert "data-orden" not in block and "etq ultima" not in block
    assert block.count('<div class="fila ') == 2
    # A newer declaration that left nothing open still gets the block, saying so.
    write(residue, "c.json", nothing_open())
    page = html_of(residue)
    assert "No dejó ítems abiertos" in page
    # No row of the queue is hers, so none carries the tag (her card in the
    # other view still does: that view names the latest whatever it left).
    open_view = page[page.index('id="v-abierto"'):page.index('id="v-declaraciones"')]
    assert "etq ultima" not in open_view
    assert page.count('data-orden="0"') == 3


def test_a_title_holding_every_marker_reaches_the_page_intact(tmp_path):
    """The template is filled in one pass: what a declaration says is never
    rescanned for markers, so a title made of them survives."""
    data = example("example_2_diff_gate.json")
    title = ("@@REPO@@ @@PERIODO@@ @@PESTANAS@@ @@ABIERTO@@ @@DECLARACIONES@@ @@CORPUS@@ @@CASOS@@ @@TABLERO@@ "
             "@@ILEGIBLES@@ @@PIE@@")
    data["findings"][0]["title"] = title
    write(tmp_path / ".residue", "a.json", data)
    page = html_of(tmp_path / ".residue")
    # A second pass would have replaced the markers inside the title with the
    # footer, the tabs and the views; the literal survives only if there is one.
    assert title in page
    assert "Generado desde" in page


def test_the_footer_names_the_commit_and_what_is_not_committed(tmp_path, monkeypatch, capsys):
    git = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, capture_output=True, text=True, check=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "report@test")
    git("config", "user.name", "report")
    git("config", "commit.gpgsign", "false")
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    git("add", "-A")
    git("commit", "-q", "-m", "una declaracion")
    sha = git("rev-parse", "--short", "HEAD").stdout.strip()
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--quiet"]) == 0
    page = (tmp_path / "informe-residuo.html").read_text(encoding="utf-8")
    assert f"en el commit <code>{sha}</code>" in page
    assert "sin commitear" not in page
    write(tmp_path / ".residue", "b.json", example("example_1_plan_gate.json"))
    assert run(["report", "--quiet"]) == 0
    page = (tmp_path / "informe-residuo.html").read_text(encoding="utf-8")
    assert "más 1 archivo sin commitear en <code>.residue/</code>" in page


def test_the_open_view_names_the_absence_of_closure_and_the_latest_declaration(tmp_path):
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))
    page = html_of(residue)
    assert "El artefacto no registra cierres" in page
    assert "sin evidencia posterior de cierre" in page
    assert "última declaración" in page
    assert 'data-orden="0"' in page


def git_repo(path: Path) -> None:
    git = lambda *a: subprocess.run(["git", *a], cwd=path, capture_output=True, text=True, check=True)
    path.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "report@test")
    git("config", "user.name", "report")
    git("config", "commit.gpgsign", "false")


def commit_all(path: Path, message: str) -> str:
    git = lambda *a: subprocess.run(["git", *a], cwd=path, capture_output=True, text=True, check=True)
    git("add", "-A")
    git("commit", "-q", "-m", message)
    return git("rev-parse", "--short", "HEAD").stdout.strip()


def test_the_footer_names_the_repository_of_the_directory_not_the_one_the_command_runs_in(
        tmp_path, monkeypatch):
    """Ronda de diff: con --residue absoluto hacia otro checkout, el pie decia el
    commit del repositorio actual, o sea una procedencia falsa. La procedencia
    es la del repositorio donde vive el directorio, y sin repositorio no hay
    commit que nombrar."""
    here, there = tmp_path / "aca", tmp_path / "alla"
    git_repo(here)
    write(here, "README.md", "aca")
    sha_here = commit_all(here, "aca")
    git_repo(there)
    write(there / ".residue", "a.json", example("example_2_diff_gate.json"))
    sha_there = commit_all(there, "alla")
    assert sha_here != sha_there
    monkeypatch.chdir(here)
    assert run(["report", "--quiet", "--residue", str(there / ".residue")]) == 0
    page = (here / "informe-residuo.html").read_text(encoding="utf-8")
    assert f"en el commit <code>{sha_there}</code>" in page
    assert sha_here not in page
    loose = tmp_path / "suelto"
    write(loose, "b.json", example("example_2_diff_gate.json"))
    assert run(["report", "--quiet", "--residue", str(loose)]) == 0
    page = (here / "informe-residuo.html").read_text(encoding="utf-8")
    assert "Generado desde <code>suelto</code> " in page and "en el commit" not in page


def test_the_footer_counts_a_submodule_moved_under_the_directory_even_with_ignore_all(tmp_path):
    from disensor.report import describe_source

    git = lambda cwd, *a: subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True)
    sub, repo = tmp_path / "sub", tmp_path / "repo"
    git_repo(sub)
    write(sub, "lib.py", "ok")
    commit_all(sub, "base")
    git_repo(repo)
    write(repo / ".residue", "a.json", example("example_2_diff_gate.json"))
    commit_all(repo, "base")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub.as_posix(), ".residue/lib")
    git(repo, "config", "-f", ".gitmodules", "submodule..residue/lib.ignore", "all")
    commit_all(repo, "submodule")
    write(repo / ".residue" / "lib", "moved.py", "x")
    git(repo / ".residue" / "lib", "add", "-A")
    git(repo / ".residue" / "lib", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "move")
    assert describe_source(repo / ".residue").uncommitted == 1


def test_a_destination_git_tracks_is_never_overwritten(tmp_path, monkeypatch, capsys):
    """El informe es derivado y nunca versionado: un --out equivocado no se
    lleva un archivo trackeado."""
    git_repo(tmp_path)
    write(tmp_path, "README.md", "intacto")
    write(tmp_path / ".residue", "a.json", example("example_2_diff_gate.json"))
    commit_all(tmp_path, "base")
    monkeypatch.chdir(tmp_path)
    assert run(["report", "--out", "README.md"]) == 3
    assert "git tracks" in capsys.readouterr().err
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "intacto"
    # un archivo que existe pero git no trackea se regenera, como el informe mismo
    write(tmp_path, "viejo.html", "x")
    assert run(["report", "--quiet", "--out", "viejo.html"]) == 0
    assert "Residuo declarado" in (tmp_path / "viejo.html").read_text(encoding="utf-8")


def dated(event_id: str, created: str) -> dict:
    data = example("example_2_diff_gate.json")
    data["event"]["event_id"] = event_id
    data["event"]["created_at"] = created
    return data


def test_the_time_series_is_bounded_whatever_the_span(tmp_path):
    """Segunda ronda de diff: un created_at del año 9999 (válido para el esquema,
    que no chequea formatos) hacía materializar millones de días después de
    un veredicto verde. La unidad crece con el rango y nunca hay más de
    MAX_BUCKETS cubetas; si ni los años alcanzan, la serie es dispersa."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", dated("aaaaaaaa-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "2026-08-13T00:15:00-03:00"))
    write(residue, "b.json", dated("bbbbbbbb-1a2b-4c3d-8e5f-6a7b8c9d0e1f", "9999-12-31T00:00:00Z"))
    declarations, unreadable = read_directory(residue)
    unit, series = time_series([d for d in declarations if d["date"]])
    assert unit == "sparse" and len(series) == 2
    page = build_html(declarations, unreadable, Source(directory=".residue"))
    assert "demasiado amplio para un eje continuo" in page
    # tres años caben en semanas, diez en meses, un mes en días; nunca más de MAX_BUCKETS
    three_years = [{"date": datetime(2023, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []},
                   {"date": datetime(2026, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []}]
    unit, series = time_series(three_years)
    assert unit == "week" and 156 <= len(series) <= 158
    ten_years = [{"date": datetime(2016, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []},
                 {"date": datetime(2026, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []}]
    unit, series = time_series(ten_years)
    assert unit == "month" and len(series) == 121
    one_month = [{"date": datetime(2026, 8, 1, tzinfo=timezone.utc), "findings": [], "items": []},
                 {"date": datetime(2026, 8, 31, tzinfo=timezone.utc), "findings": [], "items": []}]
    unit, series = time_series(one_month)
    assert unit == "day" and len(series) == 31
    wide = [{"date": datetime(1600, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []},
            {"date": datetime(1990, 1, 1, tzinfo=timezone.utc), "findings": [], "items": []}]
    unit, series = time_series(wide)
    assert unit == "year" and len(series) <= MAX_BUCKETS + 1


def test_a_failed_write_leaves_the_previous_report_intact(tmp_path, monkeypatch):
    """Escritura al lado y reemplazo atómico: un disco lleno a mitad de camino
    no deja un archivo truncado que no es ni el viejo ni el nuevo."""
    out = tmp_path / "informe.html"
    write_html(out, "<p>viejo</p>")
    original = os.fdopen

    class DiscoLleno:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

        def write(self, data):
            self.f.write(data[: len(data) // 2])
            raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fdopen", lambda fd, mode: DiscoLleno(original(fd, mode)))
    with pytest.raises(OSError):
        write_html(out, "<p>nuevo y mucho mas largo que el anterior</p>")
    assert out.read_text(encoding="utf-8") == "<p>viejo</p>"
    assert [p.name for p in tmp_path.iterdir()] == ["informe.html"]


@pytest.mark.parametrize("plantado", ["archivo", "enlace"])
def test_a_file_waiting_next_to_the_report_is_not_written_through(tmp_path, plantado):
    out = tmp_path / "informe.html"
    ajeno = tmp_path / "ajeno.txt"
    ajeno.write_text("ajeno", encoding="utf-8")
    al_lado = tmp_path / "informe.html.tmp"
    if plantado == "archivo":
        al_lado.write_text("ajeno", encoding="utf-8")
    else:
        try:
            al_lado.symlink_to(ajeno)
        except OSError:
            pytest.skip("this machine does not let the test create a symbolic link")
    write_html(out, "<p>nuevo</p>")
    assert out.read_text(encoding="utf-8") == "<p>nuevo</p>" and not out.is_symlink()
    assert al_lado.read_text(encoding="utf-8") == "ajeno"
    assert ajeno.read_text(encoding="utf-8") == "ajeno"


def test_a_report_written_again_keeps_the_mode_it_had(tmp_path):
    out = tmp_path / "informe.html"
    write_html(out, "<p>viejo</p>")
    os.chmod(out, 0o444)
    try:
        assert report_mode(out) == 0o444
    finally:
        os.chmod(out, 0o644)
    if os.name != "nt":
        os.chmod(out, 0o644)
        write_html(out, "<p>nuevo</p>")
        assert out.stat().st_mode & 0o777 == 0o644


def test_a_new_report_gets_the_mode_the_umask_leaves():
    mascara = os.umask(0)
    os.umask(mascara)
    assert report_mode(Path("no-existe") / "informe.html") == 0o666 & ~mascara


# --- the consent behind the round (#84) ----------------------------------------

@pytest.mark.parametrize("consent, shown", [
    ({"recorded": True, "given_at": "2026-10-15T12:00:00Z", "disensor_version": "0.15.0",
      "stdin_terminal": True, "stdout_terminal": True},
     "dado con terminal interactiva el 2026-10-15"),
    ({"recorded": True, "given_at": "2026-10-15T12:00:00Z", "disensor_version": "0.15.0",
      "stdin_terminal": False, "stdout_terminal": True},
     "dado <b>sin terminal interactiva</b> el 2026-10-15"),
    ({"recorded": True, "stdin_terminal": False, "stdout_terminal": False},
     "dado <b>sin terminal interactiva</b></dd>"),
    ({"recorded": False}, "procedencia no registrada"),
])
def test_the_card_says_how_the_consent_of_the_round_was_given(tmp_path, consent, shown):
    """A consent given without a terminal is visible to whoever reads the
    declaration, not only to whoever ran the round. The minimized profile
    carries the booleans alone, and the card says what it has."""
    declaration = example("example_2_diff_gate.json")
    declaration["extensions"] = {"dev.disensor.round": {"result_version": 4, "consent": consent}}
    write(tmp_path / ".residue", "a.json", declaration)
    page = html_of(tmp_path / ".residue")
    assert "<dt>Consentimiento de envío</dt>" in page
    assert shown in page


@pytest.mark.parametrize("extensions", [
    None,
    {"dev.disensor.round": {"result_version": 4}},
    {"dev.disensor.round": {"consent": "texto"}},
    {"dev.disensor.round": "texto"},
    ["no", "es", "un", "objeto"],
])
def test_without_a_consent_of_the_shape_new_writes_there_is_no_row(tmp_path, extensions):
    """The extension space is nobody's contract: a shape the report does not
    know is read as absent, and the declaration still renders."""
    declaration = example("example_2_diff_gate.json")
    if extensions is None:
        declaration.pop("extensions", None)
    else:
        declaration["extensions"] = extensions
    write(tmp_path / ".residue", "a.json", declaration)
    declarations, unreadable = read_directory(tmp_path / ".residue")
    assert len(declarations) == 1 and not unreadable
    assert "Consentimiento de envío" not in html_of(tmp_path / ".residue")


def test_a_link_to_a_declaration_clears_the_filter_that_hides_it(tmp_path):
    """El enlace abria un bloque que el filtro activo dejaba oculto: la pestaña
    cambiaba y la declaracion no aparecia (#184). Sin motor de JS en la suite,
    se fija la estructura de la que depende: las dos entradas (el clic y el
    `#d-<id>` de la URL) pasan por la misma funcion, que limpia el buscador y la
    casilla cuando el destino esta oculto, y los controles que nombra existen."""
    residue = tmp_path / ".residue"
    write(residue, "a.json", example("example_2_diff_gate.json"))
    page = html_of(residue)
    funcion = page.split("function mostrarDecl(el){", 1)[1].split("\n  }\n", 1)[0]
    oculto = funcion.split("if(el.hidden){", 1)[1].split("}", 1)[0]
    assert 'q.value = ""' in oculto and "soloAtencion = false" in oculto and "filtrarDecls()" in oculto
    assert "el.open = true" in funcion.split("if(el.hidden){", 1)[1].split("}", 1)[1]
    assert page.count(".open = true") == 1
    assert page.count("mostrarDecl(") == 3
    for control in ('id="q"', 'id="f-atencion"', 'id="lista"'):
        assert control in page


def test_an_absence_with_items_lists_them_in_its_card(tmp_path):
    a = example("example_2_diff_gate.json")
    a["residue"]["declared_absence"] = True
    write(tmp_path / ".residue", f"{a['event']['event_id']}.json", a)
    page = html_of(tmp_path / ".residue")
    tarjeta = page.split('<p class="ausencia">', 1)[1].split("</details>", 1)[0]
    for item in a["residue"]["items"]:
        assert E(item["description"]) in tarjeta


def test_the_report_and_the_pr_comment_agree_on_what_a_link_is(tmp_path):
    """El comentario del PR aceptaba el esquema sin distinguir mayusculas y el
    informe no: `HTTPS://...` salia como enlace en uno y como texto en el otro,
    y no contaba entre las deudas con enlace (#206). Los dos preguntan ahora a
    la misma funcion, y esto fija que sigan coincidiendo."""
    from disensor.render import _evidence_link
    from disensor.report import _link

    deuda = "HTTPS://Ejemplo.invalid/deuda/1"
    a = example("example_2_diff_gate.json")
    a["findings"][0].update(final_state="debt_recorded", debt_id=deuda)
    write(tmp_path / ".residue", f"{a['event']['event_id']}.json", a)
    page = html_of(tmp_path / ".residue")
    assert f'<a href="{deuda}" rel="noopener">' in page
    assert "1 con enlace, 0 con etiqueta a mano" in page

    for valor in (deuda, "http://ejemplo.invalid", "https://ejemplo.invalid/a\nb", "javascript:alert(1)",
                  "ftp://ejemplo.invalid", "deuda-12", " https://ejemplo.invalid"):
        assert _link(valor).startswith("<a ") == _evidence_link(valor).startswith("["), valor
