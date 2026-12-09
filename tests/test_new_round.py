"""`disensor new --round`: la declaración nace de lo que el runner observó.

El valor de esto no es ahorrar tipeo. Es que la declaración quede anclada a los
commits que el revisor miró de verdad, y que se niegue a existir cuando eso ya
no describe lo que hay delante. La plantilla común resuelve HEAD en el momento
de crearse, y eso es incorrecto apenas se incorporó algo: el revisor miró A, un
hallazgo se arregló, HEAD pasó a B, y una declaración construida después diría
que se revisó B.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from disensor.cli import build_parser
from disensor.template import ROUND_RESULT_ORDINAL, ROUND_RESULT_VERSION, RoundMismatch, from_round


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    return tmp_path


@pytest.fixture()
def informe(tmp_path: Path) -> Path:
    ruta = tmp_path / "informe.md"
    ruta.write_text("# Findings\n\nNada que objetar.\n", encoding="utf-8")
    return ruta


def resultado_de(repo: Path, informe: Path, **cambios) -> dict:
    head = git(repo, "rev-parse", "HEAD")
    base = {
        "result_version": ROUND_RESULT_VERSION,
        "gate": "diff",
        "repository": "github.com/ejemplo/repo",
        "anchors": {"target_tip_oid": head, "merge_base_oid": head, "head_oid": head},
        "observed": {
            # El intento exitoso registra la politica de aislamiento que el
            # runner aplico (#108): sin ese dato, `verified` no se conserva.
            "attempts": [{"id": "codex", "outcome": "ok", "independence": "cross_family",
                          "isolation": "codex_home/1", "cli_version": "0.153.4",
                          "certified": True}],
            "report_path": str(informe),
            "report_hash": "sha256:" + hashlib.sha256(informe.read_bytes()).hexdigest(),
            "tree_unchanged": True,
        },
        "declared": {
            "reviewer_id": "codex",
            "family": "openai",
            "model": "gpt-5-codex",
            "independence": "cross_family",
            "hardening": "verified",
        },
        "hashes": {"prompt_hash": "sha256:" + "a" * 64, "pack_hash": "sha256:" + "b" * 64},
    }
    for clave, valor in cambios.items():
        if isinstance(valor, dict) and isinstance(base.get(clave), dict):
            base[clave].update(valor)
        else:
            base[clave] = valor
    return base


def test_the_anchors_come_from_the_round(repo: Path, informe: Path):
    r = resultado_de(repo, informe)
    a = from_round(r, "diff", "B", "full", repo)
    assert a["event"]["head_commit"] == r["anchors"]["head_oid"]
    assert a["event"]["base_commit"] == r["anchors"]["merge_base_oid"]
    assert a["event"]["repository"] == "github.com/ejemplo/repo"


def test_the_reviewer_is_prefilled_from_what_ran(repo: Path, informe: Path):
    a = from_round(resultado_de(repo, informe), "diff", "B", "full", repo)
    r = a["actors"]["reviewers"][0]
    assert r["family"] == "openai"
    assert r["model"] == "gpt-5-codex"
    assert r["independence"] == "cross_family"
    assert r["hardening"] == "verified"
    assert r["prompt_hash"].startswith("sha256:")


def test_confinement_verified_is_prefilled_false(repo: Path, informe: Path):
    """Prellenarlo en true seria declarar mas de lo que el runner observo.

    El esquema define `verified` como la verificacion de que el revisor no
    modifico el repositorio. Lo que el runner hizo fue mirar `git status` antes
    y despues, que no ve escrituras fuera del arbol, ni ignorados, ni `.git/`,
    ni la red.
    """
    a = from_round(resultado_de(repo, informe), "diff", "B", "full", repo)
    assert a["actors"]["reviewers"][0]["confinement"]["verified"] is False


def test_a_moved_head_is_refused(repo: Path, informe: Path):
    """La regla es la frescura del material, no el veredicto del informe.

    Aunque el revisor haya dicho que estaba todo bien, si se incorporo algo el
    head se movio y esa ronda ya no cubre lo que se va a mergear.
    """
    r = resultado_de(repo, informe)
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "otro")
    with pytest.raises(RoundMismatch, match="HEAD is now"):
        from_round(r, "diff", "B", "full", repo)


def test_a_changed_report_is_refused(repo: Path, informe: Path):
    """Lo que se declara tiene que ser lo que el revisor escribio."""
    r = resultado_de(repo, informe)
    informe.write_text("# Findings\n\nOtra cosa distinta.\n", encoding="utf-8")
    with pytest.raises(RoundMismatch, match="report changed"):
        from_round(r, "diff", "B", "full", repo)


def test_a_missing_report_is_refused(repo: Path, informe: Path):
    r = resultado_de(repo, informe)
    informe.unlink()
    with pytest.raises(RoundMismatch, match="not at"):
        from_round(r, "diff", "B", "full", repo)


def test_a_round_without_a_reviewer_has_nothing_to_declare(repo: Path, informe: Path):
    r = resultado_de(repo, informe, declared={"reviewer_id": None})
    with pytest.raises(RoundMismatch, match="no reviewer"):
        from_round(r, "diff", "B", "full", repo)


def test_an_unknown_result_version_is_refused(repo: Path, informe: Path):
    r = resultado_de(repo, informe, result_version="disensor/round-result/v99")
    with pytest.raises(RoundMismatch, match="this disensor reads"):
        from_round(r, "diff", "B", "full", repo)


def test_a_degraded_round_prefills_its_residue_and_reason(repo: Path, informe: Path):
    """El costo del modo degradado viene puesto: el que declara no tiene que
    acordarse de que existe, solo de completarlo con lo que paso."""
    r = resultado_de(
        repo, informe,
        declared={"family": "anthropic", "independence": "same_model_fresh_context"},
        observed={"attempts": [
            {"id": "codex", "outcome": "failed", "detail": "quota"},
            {"id": "propio", "outcome": "ok"},
        ]},
    )
    a = from_round(r, "diff", "B", "full", repo)
    revisor = a["actors"]["reviewers"][0]
    assert revisor["independence"] == "same_model_fresh_context"
    assert revisor["fallback_reason"]["code"]
    clases = [i["class"] for i in a["residue"]["items"]]
    assert "reviewer_correlation" in clases
    assert a["residue"]["items"][0]["reviewer_ref"] == revisor["reviewer_id"]


def test_unverified_hardening_prefills_its_own_item(repo: Path, informe: Path):
    r = resultado_de(repo, informe, declared={"hardening": "unverified"})
    a = from_round(r, "diff", "B", "full", repo)
    clases = [i["class"] for i in a["residue"]["items"]]
    assert clases == ["reviewer_hardening_gap"]


def test_both_degradations_get_one_item_each(repo: Path, informe: Path):
    r = resultado_de(
        repo, informe,
        declared={"family": "anthropic", "independence": "same_model_fresh_context",
                  "hardening": "unverified"},
    )
    a = from_round(r, "diff", "B", "full", repo)
    clases = sorted(i["class"] for i in a["residue"]["items"])
    assert clases == ["reviewer_correlation", "reviewer_hardening_gap"]
    assert len({i["id"] for i in a["residue"]["items"]}) == 2


def test_the_observed_data_travels_in_the_extension_space(repo: Path, informe: Path):
    """Lo que el runner midio queda registrado, pero fuera de los campos del
    protocolo: no es una prueba nueva, es metadato de la corrida.

    Solo lo que un tercero puede contrastar. `tree_unchanged` era un literal y
    ya viaja como `confinement.verified: false`; la cantidad de intentos no deja
    rastro en ningun lado. Se fueron con #73, y el ordinal de la version del
    resultado entro en su lugar, en numero para que el perfil minimizado lo
    admita: distingue un pack_hash v1, que nadie puede recomputar, de uno
    canonico.
    """
    a = from_round(resultado_de(repo, informe), "diff", "B", "full", repo)
    ext = a["extensions"]["dev.disensor.round"]
    assert set(ext) == {"result_version", "pack_hash", "report_hash"}
    assert ext["result_version"] == ROUND_RESULT_ORDINAL
    assert ext["pack_hash"].startswith("sha256:")
    assert ext["report_hash"].startswith("sha256:")


@pytest.mark.parametrize("version", [4, 5])
@pytest.mark.parametrize("gate", ["diff", "plan", "architecture"])
def test_an_older_result_is_still_read_as_it_was(version, gate, repo: Path, informe: Path):
    """Un resultado v4 o v5 se sigue leyendo, con su ordinal: es lo que dice con
    que forma del paquete se recomputa su `pack_hash`. El de plan o arquitectura
    conserva su `material_hash`, que en v4 ya existia."""
    extra = {} if gate == "diff" else {"material_hash": "sha256:" + "c" * 64}
    r = resultado_de(repo, informe, gate=gate, hashes=extra)
    r["result_version"] = f"disensor/round-result/v{version}"
    ext = from_round(r, gate, "B", "full", repo)["extensions"]["dev.disensor.round"]
    assert ext["result_version"] == version
    assert ("material_hash" in ext) is (gate != "diff")


def _binario(nombre: str) -> dict:
    return {"status": "A", "old_path": None, "new_path": nombre,
            "old_oid": None, "new_oid": "e" * 40, "binary_content": True}


def test_files_that_reached_the_reviewer_as_a_marker_prefill_an_execution_gap(repo: Path, informe: Path):
    r = resultado_de(repo, informe, observed={"binary_files": [_binario("logo.png")]})
    [item] = from_round(r, "diff", "B", "full", repo)["residue"]["items"]
    assert item["class"] == "execution_gap" and item["requires_human_attention"] is True
    assert item["description"].startswith("FILL_IN: 1 file(s)") and "logo.png" in item["description"]

    muchos = [_binario(f"img{n}.png") for n in range(7)]
    r = resultado_de(repo, informe, observed={"binary_files": muchos})
    [item] = from_round(r, "diff", "B", "full", repo)["residue"]["items"]
    assert "img4.png and 2 more" in item["description"] and "img5.png" not in item["description"]


def test_in_the_minimized_profile_the_gap_for_the_markers_names_no_file(repo: Path, informe: Path):
    r = resultado_de(repo, informe, observed={"binary_files": [_binario("clientes-2026.xlsx")]})
    [item] = from_round(r, "diff", "B", "minimized", repo)["residue"]["items"]
    assert item["class"] == "execution_gap" and item["requires_human_attention"] is True
    assert item["description"].startswith("FILL_IN: 1 file(s)")
    assert "clientes-2026" not in item["description"]


def test_a_round_without_markers_prefills_no_gap_for_them(repo: Path, informe: Path):
    r = resultado_de(repo, informe, observed={"binary_files": []})
    assert "items" not in from_round(r, "diff", "B", "full", repo)["residue"]


def test_an_inline_diff_round_carries_its_material_hash(repo: Path, informe: Path):
    """El diff que viajo adentro del paquete es material: su hash va a la
    extension, para que un tercero compare el diff que regenera (#152)."""
    r = resultado_de(repo, informe, hashes={"material_hash": "sha256:" + "d" * 64})
    ext = from_round(r, "diff", "B", "full", repo)["extensions"]["dev.disensor.round"]
    assert ext["result_version"] == ROUND_RESULT_ORDINAL
    assert ext["material_hash"] == "sha256:" + "d" * 64


def test_the_material_hash_travels_when_the_round_had_one(repo: Path, informe: Path):
    r = resultado_de(repo, informe, gate="plan", hashes={"material_hash": "sha256:" + "c" * 64})
    a = from_round(r, "plan", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["material_hash"] == "sha256:" + "c" * 64


def test_a_v1_result_is_refused_with_the_reason(repo: Path, informe: Path):
    """Un resultado guardado antes del cambio no se convierte: se corre de nuevo.

    Su pack_hash llevaba la ruta local del worktree, la rama y la ruta temporal
    del informe, y no hay forma de sacarselas despues.
    """
    r = resultado_de(repo, informe, result_version="disensor/round-result/v1")
    with pytest.raises(RoundMismatch, match="v1 round.*Run the round again"):
        from_round(r, "diff", "B", "full", repo)


def test_a_v2_result_is_refused_with_the_reason(repo: Path, informe: Path):
    """El preambulo del paquete cambio (#91): un resultado v2 lleva un pack_hash
    de una forma que este disensor ya no arma, y no se convierte: se corre de
    nuevo, como el v1."""
    r = resultado_de(repo, informe, result_version="disensor/round-result/v2")
    with pytest.raises(RoundMismatch, match="v2 round.*Run the round again"):
        from_round(r, "diff", "B", "full", repo)


def test_a_v3_result_is_refused_with_the_reason(repo: Path, informe: Path):
    """El confinamiento del paquete cambio (#88): dice como correr la suite sin
    dejar nada nuevo adentro del checkout. Un resultado v3 lleva un pack_hash
    de una forma que este disensor ya no arma, y no se convierte: se corre de
    nuevo, como el v1 y el v2."""
    r = resultado_de(repo, informe, result_version="disensor/round-result/v3")
    with pytest.raises(RoundMismatch, match="v3 round.*Run the round again"):
        from_round(r, "diff", "B", "full", repo)


def test_the_cli_reports_a_mismatch_without_a_traceback(repo: Path, informe: Path, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    archivo = tmp_path / "resultado.json"
    r = resultado_de(repo, informe)
    r["anchors"]["head_oid"] = "0" * 40
    archivo.write_text(json.dumps(r), encoding="utf-8")
    args = build_parser().parse_args(["new", "--gate", "diff", "--round", str(archivo)])
    assert args.func(args) == 1
    assert "new:" in capsys.readouterr().out


@pytest.mark.parametrize("con_ronda", [False, True], ids=["new", "new --round"])
def test_the_declaration_is_written_in_lf(con_ronda, repo: Path, informe: Path, tmp_path, monkeypatch):
    """template.py abria en modo texto: en Windows la declaracion salia en CRLF y,
    sin .gitattributes, se versionaba asi (#82).

    Solo muerde en Windows: en Linux, donde corre el CI, el modo texto no traduce.
    """
    monkeypatch.chdir(repo)
    argv = ["new", "--gate", "diff"]
    if con_ronda:
        archivo = tmp_path / "resultado.json"
        archivo.write_text(json.dumps(resultado_de(repo, informe)), encoding="utf-8")
        argv += ["--round", str(archivo)]
    args = build_parser().parse_args(argv)
    assert args.func(args) == 0
    [declaracion] = (repo / ".residue").iterdir()
    assert b"\r" not in declaracion.read_bytes()


def test_a_diff_round_cannot_be_declared_as_a_plan(repo: Path, informe: Path):
    """Reetiquetar la compuerta haria que la declaracion cubriera algo que
    nadie reviso: el artefacto identifica la revision que ocurrio."""
    r = resultado_de(repo, informe)
    assert r["gate"] == "diff"
    with pytest.raises(RoundMismatch, match="diff gate and this declaration says plan"):
        from_round(r, "plan", "B", "full", repo)


def test_a_result_from_another_repository_is_refused(repo: Path, informe: Path, monkeypatch):
    """Forks y clones comparten OID: que coincida el commit no alcanza."""
    git(repo, "remote", "add", "origin", "https://github.com/mio/repo.git")
    r = resultado_de(repo, informe)
    r["repository"] = "github.com/ajeno/repo"
    with pytest.raises(RoundMismatch, match="was run in"):
        from_round(r, "diff", "B", "full", repo)


def test_the_same_repository_written_differently_is_accepted(repo: Path, informe: Path):
    """ssh y https son la misma identidad escrita distinto."""
    git(repo, "remote", "add", "origin", "git@github.com:mio/repo.git")
    r = resultado_de(repo, informe)
    r["repository"] = "https://github.com/mio/repo"
    a = from_round(r, "diff", "B", "full", repo)
    assert a["event"]["repository"] == "https://github.com/mio/repo"


def test_the_declared_generator_travels_from_the_round(tmp_path, monkeypatch):
    """La familia y el modelo del generador salen de la ronda, no de un literal.

    `round` pide las dos por linea de comandos y despues no las usaba: el
    resultado no las registraba y la plantilla tenia escrito un modelo que ni
    siquiera es un modelo. R4 contrasta familia y modelo del generador contra
    los del revisor, asi que ahi un dato inventado le miente a la regla. Lo
    encontro la primera ronda que se corrio con el runner sobre este repositorio.
    """
    from disensor.template import from_round, template

    resultado = {
        "result_version": ROUND_RESULT_VERSION,
        "gate": "diff",
        "repository": None,
        "anchors": {},
        "observed": {},
        "declared": {
            "generator": {"family": "openai", "model": "un-modelo-concreto"},
            "reviewer_id": "x", "family": "anthropic", "model": "otro",
            "independence": "cross_family", "hardening": "verified",
        },
        "hashes": {},
    }
    monkeypatch.chdir(tmp_path)
    a = from_round(resultado, "diff", "B", "full", tmp_path)
    assert a["actors"]["generator"] == {"family": "openai", "model": "un-modelo-concreto"}

    # Y sin ronda el modelo se pide en vez de afirmarse.
    m = template("diff", "B", "full", tmp_path)
    assert m["actors"]["generator"]["model"].startswith("FILL_IN")


def test_the_reviewers_seconds_travel_when_the_runner_timed_them(repo: Path, informe: Path):
    """El tiempo de pared del revisor es lo unico del costo de la ronda que el
    runner ve, y viaja como numero en la extension. No es `extra_time_sec`:
    ese es el ciclo de punta a punta y solo la persona lo puede medir, asi que
    la plantilla no lo prellena ni con el piso (#98)."""
    r = resultado_de(repo, informe, observed={"attempts": [
        {"id": "gemini", "outcome": "failed", "seconds": 40, "independence": "cross_family"},
        {"id": "codex", "outcome": "ok", "seconds": 137, "independence": "cross_family"},
    ]})
    a = from_round(r, "diff", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["reviewer_seconds"] == 137
    assert "extra_time_sec" not in a["metrics"]


def test_a_result_timed_before_98_carries_no_seconds(repo: Path, informe: Path):
    """Un resultado v3 guardado antes del cambio no trae la medida, y la
    extension no la inventa: la clave no va."""
    a = from_round(resultado_de(repo, informe), "diff", "B", "full", repo)
    assert "reviewer_seconds" not in a["extensions"]["dev.disensor.round"]


def test_only_the_successful_attempts_seconds_count(repo: Path, informe: Path):
    r = resultado_de(repo, informe, observed={"attempts": [
        {"id": "codex", "outcome": "failed", "seconds": 40, "independence": "cross_family"},
        {"id": "codex", "outcome": "ok", "seconds": True, "independence": "cross_family"},
    ]})
    a = from_round(r, "diff", "B", "full", repo)
    assert "reviewer_seconds" not in a["extensions"]["dev.disensor.round"]


# --- La evidencia de la politica de aislamiento (#108) ---------------------------

def test_verified_needs_the_isolation_evidence_of_the_recipe(repo: Path, informe: Path):
    """Un resultado de un runner anterior declara `verified` sin haber aislado
    nada: no se convierte, se degrada, con su item diciendo por que."""
    from disensor.template import FILL_HARDENING_EVIDENCE

    sin_evidencia = resultado_de(repo, informe, observed={
        "attempts": [{"id": "codex", "outcome": "ok", "independence": "cross_family"}],
    })
    a = from_round(sin_evidencia, "diff", "B", "full", repo)
    r = a["actors"]["reviewers"][0]
    assert r["hardening"] == "unverified"
    items = a["residue"]["items"]
    assert [i["class"] for i in items] == ["reviewer_hardening_gap"]
    assert items[0]["description"] == FILL_HARDENING_EVIDENCE

    otra_politica = resultado_de(repo, informe, observed={
        "attempts": [{"id": "codex", "outcome": "ok", "independence": "cross_family",
                      "isolation": "codex_home/0"}],
    })
    r = from_round(otra_politica, "diff", "B", "full", repo)["actors"]["reviewers"][0]
    assert r["hardening"] == "unverified"


def test_a_verified_claim_for_a_reviewer_outside_the_catalogue_is_not_kept(repo: Path, informe: Path):
    ajeno = resultado_de(repo, informe, declared={"reviewer_id": "propio", "hardening": "verified"},
                         observed={"attempts": [{"id": "propio", "outcome": "ok",
                                                 "independence": "cross_family",
                                                 "isolation": "codex_home/1"}]})
    a = from_round(ajeno, "diff", "B", "full", repo)
    assert a["actors"]["reviewers"][0]["hardening"] == "unverified"
    assert [i["class"] for i in a["residue"]["items"]] == ["reviewer_hardening_gap"]


def test_the_reviewer_and_its_item_come_from_one_value(repo: Path, informe: Path):
    """Consultado dos veces, el revisor podia decir `verified` mientras el item
    se abria, o al reves (ronda 2 del plan de #108)."""
    for observado in (
        {"attempts": [{"id": "codex", "outcome": "ok", "independence": "cross_family",
                       "isolation": "codex_home/1", "certified": True}]},
        {"attempts": [{"id": "codex", "outcome": "ok", "independence": "cross_family"}]},
    ):
        a = from_round(resultado_de(repo, informe, observed=observado), "diff", "B", "full", repo)
        valor = a["actors"]["reviewers"][0]["hardening"]
        items = a.get("residue", {}).get("items", [])
        abierto = any(i["class"] == "reviewer_hardening_gap" for i in items)
        assert abierto == (valor == "unverified")


def test_the_fallback_keeps_every_failure_and_never_guesses_a_quota(repo: Path, informe: Path):
    """Antes se quedaba con el primer fallo y mandaba lo desconocido a
    `quota_exhausted`, que el runner nunca observa: un fallo de contexto en
    segundo lugar desaparecia de la declaracion."""
    degradado = resultado_de(
        repo, informe,
        declared={"independence": "same_family_distinct_model"},
        observed={"attempts": [
            {"id": "gemini", "outcome": "no_consent", "detail": "not authorised"},
            {"id": "codex", "outcome": "context_unverified",
             "detail": "managed codex configuration at C:/ProgramData/OpenAI/Codex"},
            {"id": "mio", "outcome": "ok", "independence": "same_family_distinct_model"},
        ]},
    )
    revisor = from_round(degradado, "diff", "B", "full", repo)["actors"]["reviewers"][0]
    razon = revisor["fallback_reason"]
    assert razon["code"] == "reviewer_unavailable"
    assert "gemini: no_consent" in razon["detail"]
    assert "codex: context_unverified (managed codex configuration" in razon["detail"]
    assert "quota" not in razon["detail"]


def test_verified_needs_a_certified_platform_and_cli_version(repo: Path, informe: Path):
    """La politica corrio, pero sobre una version del CLI que la prueba hostil
    no cubrio: `verified` no se extiende solo (ronda diff 3 de #108)."""
    from disensor.template import FILL_HARDENING_EVIDENCE

    for certificado in (False, None):
        intento = {"id": "codex", "outcome": "ok", "independence": "cross_family",
                   "isolation": "codex_home/1", "cli_version": "0.162.1"}
        if certificado is not None:
            intento["certified"] = certificado
        a = from_round(resultado_de(repo, informe, observed={"attempts": [intento]}),
                       "diff", "B", "full", repo)
        assert a["actors"]["reviewers"][0]["hardening"] == "unverified"
        assert a["residue"]["items"][0]["description"] == FILL_HARDENING_EVIDENCE


# --- La procedencia del consentimiento (#84) -------------------------------------

PROCEDENCIA = {"recorded": True, "given_at": "2026-10-15T12:00:00Z", "disensor_version": "0.15.0",
               "stdin_terminal": False, "stdout_terminal": True}


def _con_consentimiento(repo: Path, informe: Path, consentimiento) -> dict:
    return resultado_de(repo, informe, observed={"attempts": [
        {"id": "gemini", "outcome": "failed", "independence": "cross_family",
         "consent": {"recorded": True, "given_at": "2026-01-01T00:00:00Z",
                     "disensor_version": "0.15.0", "stdin_terminal": True,
                     "stdout_terminal": True}},
        {"id": "codex", "outcome": "ok", "independence": "cross_family",
         "isolation": "codex_home/1", "cli_version": "0.153.4", "certified": True,
         "consent": consentimiento},
    ]})


def test_the_consent_behind_the_report_travels_to_the_declaration(repo: Path, informe: Path):
    """El consentimiento del intento que escribio el informe, no el de otro."""
    a = from_round(_con_consentimiento(repo, informe, PROCEDENCIA), "diff", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["consent"] == PROCEDENCIA


def test_in_the_minimized_profile_the_consent_is_opaque(repo: Path, informe: Path):
    """La fecha y la version son texto: en el perfil minimizado la extension
    tiene que ser opaca, y van solo los booleanos."""
    import jsonschema

    from disensor.rules import load_schema

    a = from_round(_con_consentimiento(repo, informe, PROCEDENCIA), "diff", "B", "minimized", repo)
    consentimiento = a["extensions"]["dev.disensor.round"]["consent"]
    assert consentimiento == {"recorded": True, "stdin_terminal": False, "stdout_terminal": True}
    esquema = load_schema("residue/v0.4")
    opaco = {"$schema": esquema["$schema"], "$defs": esquema["$defs"], "$ref": "#/$defs/opaque_value"}
    jsonschema.validate(a["extensions"], opaco)


def test_a_consent_without_provenance_travels_as_such(repo: Path, informe: Path):
    a = from_round(_con_consentimiento(repo, informe, {"recorded": False}), "diff", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["consent"] == {"recorded": False}


def test_a_hand_edited_consent_cannot_park_text_in_the_extension(repo: Path, informe: Path):
    """Solo las claves y los tipos que esta version escribe."""
    editado = {**PROCEDENCIA, "nota": "texto libre", "stdin_terminal": "si"}
    a = from_round(_con_consentimiento(repo, informe, editado), "diff", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["consent"] == {"recorded": False}
    sin_forma = from_round(_con_consentimiento(repo, informe, "texto"), "diff", "B", "full", repo)
    assert "consent" not in sin_forma["extensions"]["dev.disensor.round"]


def commit(repo: Path, nombre: str) -> str:
    (repo / nombre).write_text("x = 1\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", nombre)
    return git(repo, "rev-parse", "HEAD")


def new_con(repo: Path, tmp_path: Path, resultados: list[dict], monkeypatch, *extra: str) -> int:
    monkeypatch.chdir(repo)
    argv = ["new", "--gate", resultados[-1].get("gate", "diff"), *extra]
    for n, resultado in enumerate(resultados):
        archivo = tmp_path / f"resultado-{n}.json"
        archivo.write_text(json.dumps(resultado), encoding="utf-8")
        argv += ["--round", str(archivo)]
    args = build_parser().parse_args(argv)
    return args.func(args)


def dos_rondas(repo: Path, informe: Path) -> list[dict]:
    primera = resultado_de(repo, informe, hashes={"pack_hash": "sha256:" + "1" * 64}, observed={
        "attempts": [{"id": "codex", "outcome": "ok", "seconds": 100, "independence": "cross_family"}],
        "report_path": str(informe.with_name("ya-no-esta.md")),
        "report_hash": "sha256:" + "c" * 64,
    })
    commit(repo, "b.py")
    segunda = resultado_de(repo, informe, observed={"attempts": [
        {"id": "gemini", "outcome": "failed", "seconds": 9, "independence": "cross_family"},
        {"id": "codex", "outcome": "ok", "seconds": 50, "independence": "cross_family"},
    ]})
    return [primera, segunda]


def declarada(repo: Path) -> dict:
    [archivo] = (repo / ".residue").iterdir()
    return json.loads(archivo.read_text(encoding="utf-8"))


def test_every_round_of_the_event_travels_oldest_first(repo: Path, informe: Path, tmp_path, monkeypatch):
    primera, segunda = dos_rondas(repo, informe)
    assert new_con(repo, tmp_path, [primera, segunda], monkeypatch) == 0
    a = declarada(repo)
    assert a["event"]["head_commit"] == segunda["anchors"]["head_oid"]
    assert a["extensions"]["dev.disensor.round"] == from_round(segunda, "diff", "B", "full", repo)["extensions"]["dev.disensor.round"]
    rondas = a["extensions"]["dev.disensor.rounds"]
    assert rondas["count"] == 2 and rondas["reviewer_seconds_total"] == 150
    assert [r["head_oid"] for r in rondas["results"]] == [primera["anchors"]["head_oid"], segunda["anchors"]["head_oid"]]
    assert [r["attempts"] for r in rondas["results"]] == [1, 2]
    assert rondas["results"][0]["report_hash"] == "sha256:" + "c" * 64


def test_one_round_declares_what_it_always_declared(repo: Path, informe: Path, tmp_path, monkeypatch):
    assert new_con(repo, tmp_path, [resultado_de(repo, informe)], monkeypatch) == 0
    assert list(declarada(repo)["extensions"]) == ["dev.disensor.round"]


def test_rounds_out_of_order_are_refused(repo: Path, informe: Path, tmp_path, monkeypatch, capsys):
    primera, segunda = dos_rondas(repo, informe)
    git(repo, "checkout", "-q", primera["anchors"]["head_oid"])
    informe_viejo = tmp_path / "viejo.md"
    informe_viejo.write_text("viejo", encoding="utf-8")
    primera["observed"]["report_path"] = str(informe_viejo)
    primera["observed"]["report_hash"] = "sha256:" + hashlib.sha256(informe_viejo.read_bytes()).hexdigest()
    assert new_con(repo, tmp_path, [segunda, primera], monkeypatch) == 1
    assert "oldest first" in capsys.readouterr().out
    assert not (repo / ".residue").exists() or not list((repo / ".residue").iterdir())


@pytest.mark.parametrize("cambio, mensaje", [
    ({"gate": "plan"}, "was a plan gate"),
    ({"repository": "github.com/otro/repo"}, "was run in github.com/otro/repo"),
    ({"result_version": "disensor/round-result/v1"}, "declares 'disensor/round-result/v1'"),
    ({"declared": {"reviewer_id": None}}, "records no reviewer"),
    ({"observed": {"attempts": "ninguno"}}, "malformed"),
], ids=["otra compuerta", "otro repositorio", "version vieja", "sin revisor", "mal formado"])
def test_an_earlier_round_that_is_not_of_this_event_is_refused(cambio, mensaje, repo: Path, informe: Path,
                                                               tmp_path, monkeypatch, capsys):
    primera, segunda = dos_rondas(repo, informe)
    for clave, valor in cambio.items():
        if isinstance(valor, dict):
            primera[clave].update(valor)
        else:
            primera[clave] = valor
    assert new_con(repo, tmp_path, [primera, segunda], monkeypatch) == 1
    assert mensaje in capsys.readouterr().out


def test_the_same_result_twice_is_refused(repo: Path, informe: Path, tmp_path, monkeypatch, capsys):
    unica = resultado_de(repo, informe)
    assert new_con(repo, tmp_path, [unica, unica], monkeypatch) == 1
    assert "already given" in capsys.readouterr().out


def test_two_results_cannot_both_come_from_standard_input(repo: Path, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    args = build_parser().parse_args(["new", "--gate", "diff", "--round", "-", "--round", "-"])
    assert args.func(args) == 1
    assert "only one --round can be -" in capsys.readouterr().out


def test_plan_rounds_carry_no_commit_and_keep_the_given_order(repo: Path, informe: Path, tmp_path, monkeypatch):
    sin_commit = {"target_tip_oid": "", "merge_base_oid": "", "head_oid": ""}
    primera = resultado_de(repo, informe, gate="plan", anchors=sin_commit, hashes={"pack_hash": "sha256:" + "1" * 64})
    segunda = resultado_de(repo, informe, gate="plan", anchors=sin_commit)
    assert new_con(repo, tmp_path, [primera, segunda], monkeypatch) == 0
    resultados = declarada(repo)["extensions"]["dev.disensor.rounds"]["results"]
    assert [r["pack_hash"][-1] for r in resultados] == ["1", "b"]
    assert all("head_oid" not in r for r in resultados)


def test_the_minimized_profile_admits_the_rounds_because_they_carry_no_commit(repo: Path, informe: Path, tmp_path,
                                                                             monkeypatch):
    from disensor.rules import validate_artifact

    primera, segunda = dos_rondas(repo, informe)
    assert new_con(repo, tmp_path, [primera, segunda], monkeypatch, "--profile", "minimized") == 0
    extensiones = declarada(repo)["extensions"]
    assert all("head_oid" not in r and "base_oid" not in r for r in extensiones["dev.disensor.rounds"]["results"])
    ejemplo = json.loads((Path(__file__).resolve().parents[1] / "spec" / "examples"
                          / "example_3_minimized_profile.json").read_text(encoding="utf-8"))
    ejemplo["extensions"] = extensiones
    assert validate_artifact(ejemplo) == []
    ejemplo["extensions"]["dev.disensor.rounds"]["results"][0]["head_oid"] = primera["anchors"]["head_oid"]
    assert validate_artifact(ejemplo), "un OID de git en la extension minimizada tendria que invalidar"


PLAN_DEL_PR = Path(__file__).resolve().parents[1] / "spec" / "examples" / "example_1_plan_gate.json"


def _commit(repo: Path, mensaje: str) -> str:
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", mensaje)
    return git(repo, "rev-parse", "HEAD")


def _declarar_plan(repo: Path, plan: dict | None = None) -> tuple[dict, str]:
    plan = plan or json.loads(PLAN_DEL_PR.read_text(encoding="utf-8"))
    relativa = f".residue/{plan['event']['event_id']}.json"
    (repo / ".residue").mkdir(exist_ok=True)
    (repo / relativa).write_text(json.dumps(plan), encoding="utf-8")
    return plan, relativa


def _resultado_del_pr(repo: Path, informe: Path, base: str, entregados=(), **cambios) -> dict:
    r = resultado_de(repo, informe, **cambios)
    r["anchors"].update(merge_base_oid=base, target_tip_oid=base)
    r["observed"].update(evidence_directory=".residue", commitment_diagnostics=[],
                         commitments=[c.anchor() for c in entregados])
    return r


@pytest.fixture()
def pr(repo: Path) -> str:
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "trabajo")
    return base


def _seguimiento(a: dict) -> list[tuple[str, str]]:
    return [(f["finding"], f["cause"]) for f in a.get("plan_followups", []) if f["outcome"] == "unanswered"]


def _items_de_compromisos(a: dict) -> list[dict]:
    return [i for i in a.get("residue", {}).get("items", []) if i.get("gap_reason") == "commitment_unanswered"]


def test_the_commitments_the_round_received_are_preloaded_as_unanswered(repo: Path, informe: Path, pr: str):
    from disensor.commitments import commitments_of

    plan, relativa = _declarar_plan(repo)
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "plan y codigo")
    entregados, _ = commitments_of(plan, relativa)
    a = from_round(_resultado_del_pr(repo, informe, pr, entregados), "diff", "B", "full", repo)

    assert _seguimiento(a) == [("h1", "not_answered"), ("h2", "not_answered"),
                               ("h3", "not_answered"), ("h4", "not_answered")]
    assert [f["commitment_hash"] for f in a["plan_followups"]] == [c.commitment_hash for c in entregados]
    item, = _items_de_compromisos(a)
    assert item["class"] == "execution_gap" and item["requires_human_attention"] is True
    assert item["plan_origin"] == [{"plan_event": plan["event"]["event_id"], "finding": f"h{n}"} for n in (1, 2, 3, 4)]
    assert item["description"].startswith("FILL_IN")
    assert list(a).index("plan_followups") == list(a).index("residue") + 1


def test_a_plan_declared_after_the_round_moves_head_and_its_commitments_were_not_delivered(
    repo: Path, informe: Path, pr: str,
):
    from disensor.template import FILL_COMMITMENTS

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    revisado = _commit(repo, "codigo")
    r = _resultado_del_pr(repo, informe, pr)
    _declarar_plan(repo)
    _commit(repo, "plan tardio")

    a = from_round(r, "diff", "B", "full", repo)
    assert a["event"]["head_commit"] == revisado
    assert _seguimiento(a) == [(f"h{n}", "not_delivered") for n in (1, 2, 3, 4)]
    item, = _items_de_compromisos(a)
    assert item["description"] == FILL_COMMITMENTS["not_delivered"]


def test_a_commitment_edited_after_the_round_is_not_the_one_it_received(repo: Path, informe: Path, pr: str):
    from disensor.commitments import commitments_of

    plan, relativa = _declarar_plan(repo)
    _commit(repo, "plan")
    entregados, _ = commitments_of(plan, relativa)
    r = _resultado_del_pr(repo, informe, pr, entregados)
    plan["findings"][0]["description"] += " Y algo mas."
    _declarar_plan(repo, plan)
    _commit(repo, "plan corregido")

    a = from_round(r, "diff", "B", "full", repo)
    assert _seguimiento(a) == [("h1", "changed_after_round"), ("h2", "not_answered"),
                               ("h3", "not_answered"), ("h4", "not_answered")]
    assert [len(i["plan_origin"]) for i in _items_de_compromisos(a)] == [3, 1]


@pytest.mark.parametrize("ruta, contenido", [
    ("c.py", "z = 3\n"),
    (".residue/notas.json", '{"no": "es una declaracion"}'),
    (".residue/sub/plan.json", PLAN_DEL_PR.read_text(encoding="utf-8")),
])
def test_head_moved_by_anything_but_a_declaration_of_the_pull_request_is_refused(
    repo: Path, informe: Path, pr: str, ruta: str, contenido: str,
):
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "codigo")
    r = _resultado_del_pr(repo, informe, pr)
    (repo / ruta).parent.mkdir(parents=True, exist_ok=True)
    (repo / ruta).write_text(contenido, encoding="utf-8")
    _commit(repo, "despues de la ronda")
    with pytest.raises(RoundMismatch, match=f"{ruta} is not a declaration of this pull request"):
        from_round(r, "diff", "B", "full", repo)


def test_a_declaration_that_was_already_on_the_target_does_not_move_head_quietly(
    repo: Path, informe: Path,
):
    _declarar_plan(repo)
    base = _commit(repo, "plan en main")
    git(repo, "checkout", "-q", "-b", "trabajo")
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "codigo")
    r = _resultado_del_pr(repo, informe, base)
    plan = json.loads(PLAN_DEL_PR.read_text(encoding="utf-8"))
    plan["findings"][0]["description"] += " Editado en el PR."
    _declarar_plan(repo, plan)
    _commit(repo, "edita una declaracion ajena")
    with pytest.raises(RoundMismatch, match="is not a declaration of this pull request"):
        from_round(r, "diff", "B", "full", repo)


def test_an_earlier_result_delivered_no_commitment(repo: Path, informe: Path, pr: str):
    _declarar_plan(repo)
    _commit(repo, "plan")
    r = _resultado_del_pr(repo, informe, pr, result_version="disensor/round-result/v6")
    for clave in ("evidence_directory", "commitments", "commitment_diagnostics"):
        del r["observed"][clave]
    a = from_round(r, "diff", "B", "full", repo, directory=".residue")
    assert _seguimiento(a) == [(f"h{n}", "not_delivered") for n in (1, 2, 3, 4)]


def test_the_minimized_profile_preloads_no_text_it_does_not_admit(repo: Path, informe: Path, pr: str):
    from disensor.commitments import commitments_of

    plan, relativa = _declarar_plan(repo)
    _commit(repo, "plan")
    entregados, _ = commitments_of(plan, relativa)
    r = _resultado_del_pr(repo, informe, pr, entregados[:2])
    a = from_round(r, "diff", "B", "minimized", repo)
    recibidos, tardios = _items_de_compromisos(a)
    assert recibidos["description"].startswith("FILL_IN") and "minimized profile does not admit" in recibidos["description"]
    assert "description" not in tardios


def test_without_plans_in_the_pull_request_nothing_is_preloaded(repo: Path, informe: Path, pr: str):
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "codigo")
    a = from_round(_resultado_del_pr(repo, informe, pr), "diff", "B", "full", repo)
    assert "plan_followups" not in a
    assert _items_de_compromisos(a) == []


def test_a_plan_that_does_not_validate_at_head_is_said(repo: Path, informe: Path, pr: str, capsys):
    (repo / ".residue").mkdir()
    (repo / ".residue" / "1a2b3c4d-0000-4000-8000-000000000000.json").write_text('{"schema": 1}', encoding="utf-8")
    _commit(repo, "algo bajo la evidencia")
    a = from_round(_resultado_del_pr(repo, informe, pr), "diff", "B", "full", repo)
    assert "plan_followups" not in a
    assert "no commitment of it is preloaded" in capsys.readouterr().out


def _sin_generador(a: dict) -> dict:
    a["actors"]["generator"]["model"] = "claude-opus-5-5"
    return a


def test_what_was_not_delivered_validates_as_preloaded_and_needs_a_lead_at_level_a(
    repo: Path, informe: Path, pr: str,
):
    from disensor.rules import validate_artifact

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "codigo")
    r = _resultado_del_pr(repo, informe, pr)
    _declarar_plan(repo)
    _commit(repo, "plan tardio")
    assert validate_artifact(_sin_generador(from_round(r, "diff", "B", "full", repo))) == []
    nivel_a = validate_artifact(_sin_generador(from_round(r, "diff", "A", "full", repo)))
    assert nivel_a and all(e.startswith("[R5]") for e in nivel_a), nivel_a


def test_a_received_commitment_has_to_be_answered_before_it_validates(repo: Path, informe: Path, pr: str):
    from disensor.commitments import commitments_of
    from disensor.rules import validate_artifact

    plan, relativa = _declarar_plan(repo)
    _commit(repo, "plan")
    entregados, _ = commitments_of(plan, relativa)
    a = _sin_generador(from_round(_resultado_del_pr(repo, informe, pr, entregados), "diff", "B", "full", repo))
    assert any(e.startswith("[R2]") for e in validate_artifact(a))

    for fila in a["plan_followups"]:
        fila["outcome"] = "confirmed"
        del fila["cause"]
    a["residue"] = {"declared_absence": True, "declaration": "La ronda confirmo los cuatro compromisos del plan."}
    assert validate_artifact(a) == []


def test_new_says_how_many_commitments_it_preloaded(
    repo: Path, informe: Path, pr: str, tmp_path_factory, monkeypatch, capsys,
):
    afuera = tmp_path_factory.mktemp("afuera")
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    _commit(repo, "codigo")
    resultado = afuera / "resultado.json"
    resultado.write_text(json.dumps(_resultado_del_pr(repo, informe, pr)), encoding="utf-8")
    _declarar_plan(repo)
    _commit(repo, "plan tardio")
    monkeypatch.chdir(repo)
    args = build_parser().parse_args(["new", "--round", str(resultado), "--gate", "diff",
                                      "--directory", str(afuera / "salida")])
    assert args.func(args) == 0
    assert "Preloaded 4 commitment(s) of the plans of this pull request" in capsys.readouterr().out
