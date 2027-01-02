"""El runner de la ronda, con revisores falsos que reproducen los casos malos.

El caso que da nombre a este archivo es el primero: un informe compartido entre
los intentos de la cadena se atribuye al revisor equivocado. Lo encontró la
propia ronda de esta versión, y es exactamente la clase de defecto que la
herramienta existe para hacer imposible, porque la evidencia terminaba firmada
por alguien que no la escribió.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from disensor import round as ronda
from disensor.round import CHAIN_EXHAUSTED, OK, chain_for, fill_argv, independence_of, run_reviewer


def revisor_falso(tmp_path: Path, nombre: str, cuerpo: str) -> list[str]:
    """Un adaptador de mentira, escrito en Python: argv real, sin red, sin costo."""
    script = tmp_path / f"{nombre}.py"
    script.write_text(cuerpo, encoding="utf-8")
    return [sys.executable, str(script), "{report}"]


ESCRIBE_Y_FALLA = """import sys
from pathlib import Path
Path(sys.argv[1]).write_text("informe del que despues fallo", encoding="utf-8")
sys.exit(1)
"""

SALE_BIEN_SIN_ESCRIBIR = """import sys
sys.exit(0)
"""

ESCRIBE_Y_SALE_BIEN = """import sys
from pathlib import Path
Path(sys.argv[1]).write_text("informe legitimo", encoding="utf-8")
sys.exit(0)
"""


def entrada(nombre: str, familia: str, command: list[str], **extra) -> dict:
    base = {
        "id": nombre,
        "family": familia,
        "model": nombre,
        "command": command,
        "executable": command[0],
        "hardening": "unverified",
    }
    if extra.get("source") != "catalog":
        # Un revisor de mentira no lee nada: agentico y con un tope holgado,
        # para que lo que no es de #152 siga probando lo suyo.
        base.update(material="agentic", max_inline_bytes=10**9)
    base.update(extra)
    return base



def entrada_catalogada(nombre: str) -> dict:
    """Una entrada como la que produce el registro desde el catalogo.

    El endurecimiento heredado exige la receta ENTERA, no solo el argv: copiar
    el comando y declarar otra familia no hereda la prueba hostil.
    """
    from disensor.reviewers import CATALOG

    receta = CATALOG[nombre]
    import sys as _sys

    from disensor.reviewers import executable_fingerprint

    # El binario tambien tiene que estar atado: se usa el interprete actual como
    # ejecutable de mentira, con su hash real, porque el endurecimiento heredado
    # exige que lo que va a correr sea lo que se aprobo.
    extra = {}
    if receta.get("isolation"):
        # La politica de aislamiento es parte de la identidad de la receta
        # (#108): una entrada registrada sin ella no gano el endurecimiento.
        extra["isolation"] = receta["isolation"]
    return entrada(
        nombre, receta["family"], list(receta["command"]),
        source="catalog", stdin=receta.get("stdin"), egress=receta["egress"],
        model=receta["model"], executable=_sys.executable,
        executable_hash=executable_fingerprint(_sys.executable),
        **extra,
    )


# --- La atribución del informe -------------------------------------------------

def test_a_failed_reviewers_report_is_not_attributed_to_the_next_one(tmp_path: Path):
    """El hallazgo de la ronda de la 0.9.0, fijado.

    A escribe su informe y sale con error; B sale bien sin escribir nada. Con un
    archivo compartido, el runner veia el texto de A, decia que B habia andado,
    y hasheaba lo de A firmandolo con la familia de B. Un informe de la misma
    familia podia terminar figurando como una revision cross-family.
    """
    a = entrada("a", "openai", revisor_falso(tmp_path, "a", ESCRIBE_Y_FALLA))
    b = entrada("b", "google", revisor_falso(tmp_path, "b", SALE_BIEN_SIN_ESCRIBIR))

    informe_a = tmp_path / "report-1-a.md"
    informe_b = tmp_path / "report-2-b.md"
    assert run_reviewer(a, "paquete", informe_a, 60)["outcome"] == "failed"
    assert informe_a.exists(), "A escribio, y su archivo queda para el registro"

    resultado_b = run_reviewer(b, "paquete", informe_b, 60)
    assert resultado_b["outcome"] == "no_report", (
        "B no escribio nada: no puede heredar el informe de A"
    )


def test_exit_zero_without_a_report_is_a_failure(tmp_path: Path):
    e = entrada("x", "openai", revisor_falso(tmp_path, "x", SALE_BIEN_SIN_ESCRIBIR))
    assert run_reviewer(e, "p", tmp_path / "no-existe.md", 60)["outcome"] == "no_report"


def test_a_reviewer_that_writes_and_exits_zero_is_ok(tmp_path: Path):
    e = entrada("x", "openai", revisor_falso(tmp_path, "x", ESCRIBE_Y_SALE_BIEN))
    destino = tmp_path / "informe.md"
    assert run_reviewer(e, "p", destino, 60)["outcome"] == "ok"
    assert destino.read_text(encoding="utf-8") == "informe legitimo"


def test_an_empty_report_is_a_failure(tmp_path: Path):
    vacio = """import sys
from pathlib import Path
Path(sys.argv[1]).write_text("", encoding="utf-8")
sys.exit(0)
"""
    e = entrada("x", "openai", revisor_falso(tmp_path, "x", vacio))
    assert run_reviewer(e, "p", tmp_path / "i.md", 60)["outcome"] == "empty_report"


def test_a_missing_executable_is_reported_not_crashed(tmp_path: Path):
    e = entrada("x", "openai", ["no-existe-este-binario"])
    e["executable"] = None
    assert run_reviewer(e, "p", tmp_path / "i.md", 60)["outcome"] == "not_found"


def test_a_changed_executable_is_refused(tmp_path: Path):
    """El binario que corre tiene que ser el que el dueño aprobo."""
    e = entrada("x", "openai", revisor_falso(tmp_path, "x", ESCRIBE_Y_SALE_BIEN))
    e["executable_hash"] = "sha256:" + "0" * 64
    assert run_reviewer(e, "p", tmp_path / "i.md", 60)["outcome"] == "executable_changed"


def test_the_package_travels_as_utf8_bytes(tmp_path: Path):
    """text=True codifica en la pagina local y el revisor recibe basura.

    Ya paso contra un CLI real: contesto que la entrada no era UTF-8 valido y la
    corrida parecia un fallo del revisor.
    """
    eco = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
sys.exit(0)
"""
    e = entrada("x", "openai", revisor_falso(tmp_path, "x", eco), stdin="pack")
    destino = tmp_path / "i.md"
    run_reviewer(e, "consigna con acentos: revisión adversarial", destino, 60)
    assert destino.read_bytes().decode("utf-8") == "consigna con acentos: revisión adversarial"


def test_fill_argv_fills_each_placeholder_as_a_whole_argument(tmp_path: Path):
    """La misma funcion llena el argv del runner y el de la prueba hostil.

    Hasta #92 la prueba hostil armaba el suyo a mano y le mandaba al CLI el
    literal `{model}`: lo que la prueba ejercita tiene que ser lo que el runner
    corre, y eso se garantiza compartiendo la funcion, no copiandola.
    """
    informe = tmp_path / "informe.md"
    argv = fill_argv(
        ["tool", "--prompt", "{pack}", "-m", "{model}", "--out", "{report}", "-c", "k=v"],
        "/abs/tool", package="el paquete", report=informe, model="m-1",
    )
    assert argv == [
        "/abs/tool", "--prompt", "el paquete", "-m", "m-1", "--out", str(informe), "-c", "k=v",
    ]


# --- La cadena -----------------------------------------------------------------

def test_the_chain_puts_independence_first_then_hardening():
    """Agotar lo mejor antes de degradar: si no, el modo degradado se vuelve el
    camino por defecto y el registro mostraria una degradacion que nunca hizo falta."""
    # El endurecimiento se deriva del catalogo, asi que el unico que puede
    # salir verified es una entrada que coincide con una receta catalogada.
    registro = {"reviewers": [
        entrada("propio", "anthropic", ["x"], model="claude-opus-5"),
        entrada("otro-sin-verificar", "google", ["x"]),
        entrada_catalogada("codex"),
    ]}
    orden = [e["id"] for e, _ in chain_for(registro, "anthropic", "claude-opus-5")]
    assert orden[0] == "codex", "cross-family y verificado va primero"
    assert orden[1] == "otro-sin-verificar"
    assert orden[2] == "propio", "el de la misma familia va ultimo"


def test_independence_is_what_the_reviewer_is():
    gen, modelo = "anthropic", "claude-opus-5"
    assert independence_of(entrada("x", "openai", ["x"]), gen, modelo) == "cross_family"
    otro = entrada("x", "anthropic", ["x"], model="claude-sonnet-4")
    assert independence_of(otro, gen, modelo) == "same_family_distinct_model"
    mismo = entrada("x", "anthropic", ["x"], model=modelo)
    assert independence_of(mismo, gen, modelo) == "same_model_fresh_context"
    # Sin el modelo del generador no hay con que afirmar que son distintos: se
    # registra la menor independencia, nunca una que nadie puede mostrar.
    assert independence_of(otro, gen, "") == "same_model_fresh_context"
    assert independence_of(otro, gen, None) == "same_model_fresh_context"
    assert independence_of(entrada("x", "openai", ["x"]), gen, "") == "cross_family"


def test_an_empty_registry_is_an_exhausted_chain():
    assert chain_for({"reviewers": []}, "anthropic", "m") == []


# --- Precondiciones del runner -------------------------------------------------

def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    d = tmp_path / "repo"
    d.mkdir()
    git(d, "init", "-q", "-b", "main")
    (d / "disensor.config.json").write_text('{"criticality_level": "B"}', encoding="utf-8")
    (d / "a.py").write_text("x = 1\n", encoding="utf-8")
    git(d, "add", "-A")
    git(d, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    # Una rama de trabajo, como un PR real: commitear sobre main dejaria el
    # rango vacio y el paso cero contestaria, con razon, que no hace falta ronda.
    git(d, "checkout", "-q", "-b", "trabajo")
    return d


def correr(repo: Path, registro: dict, monkeypatch, tmp_path: Path, **extra):
    from disensor.cli import build_parser

    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    argv = ["round", "--gate", "diff", "--generator-family", "anthropic",
            "--base", "main", "--head", "HEAD", "--repository", str(repo),
            "--result", str(tmp_path / "resultado.json"),
            "--report", str(tmp_path / "informe.md")]
    for clave, valor in extra.items():
        argv += [f"--{clave}", str(valor)]
    args = build_parser().parse_args(argv)
    monkeypatch.chdir(repo)
    return args.func(args)


def test_tree_state_does_not_rewrite_the_index(repo: Path):
    """Mirar el árbol no escribe el índice (#77).

    Con la entrada del índice desactualizada, un `git status` común la refresca
    y reescribe el índice, y reescribirlo dispara post-index-change desde donde
    diga core.hooksPath. Verificado: sin `--no-optional-locks` esta prueba falla.
    """
    indice = repo / ".git" / "index"
    st = (repo / "a.py").stat()
    os.utime(repo / "a.py", ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    antes = indice.read_bytes()
    assert ronda.tree_state(repo) == ""
    assert indice.read_bytes() == antes


def test_tree_state_does_not_consult_the_filesystem_monitor(repo: Path, tmp_path: Path):
    """El monitor del sistema de archivos es un programa que nombra la configuración (#77).

    El monitor de esta prueba solo deja una marca al lado suyo, fuera del repo.
    Verificado: sin `core.fsmonitor=` vacío, la marca aparece.
    """
    monitor = tmp_path / "monitor.py"
    monitor.write_text(
        'import pathlib, sys\npathlib.Path(sys.argv[0]).with_name("consultado").write_text("x")\n',
        encoding="utf-8",
    )
    python = sys.executable.replace("\\", "/")
    git(repo, "config", "core.fsmonitor", f"'{python}' '{monitor.as_posix()}'")
    assert ronda.tree_state(repo) == ""
    assert not (tmp_path / "consultado").exists()


def test_a_relative_executable_from_an_old_registry_does_not_run(tmp_path):
    """Antes de #75, `reviewer add` podía guardar `.\\codex.CMD`: eso no se corre."""
    comando = revisor_falso(tmp_path, "viejo", ESCRIBE_Y_SALE_BIEN)
    vieja = entrada("viejo", "openai", comando, executable=str(Path(".") / "viejo.cmd"))
    informe = tmp_path / "informe.md"
    intento = run_reviewer(vieja, "paquete", informe, timeout=30)
    assert intento["outcome"] == "not_runnable"
    assert "relative path" in intento["detail"]
    assert not informe.exists()


def test_a_relative_executable_has_no_verified_hardening(tmp_path, monkeypatch):
    """Una ruta relativa no ata ningún binario, aunque el que encuentre hoy coincida.

    El archivo existe y su hash es el registrado: sin el rechazo de la ruta
    relativa, la entrada saldría `verified` y esta prueba fallaría.
    """
    from disensor.reviewers import executable_fingerprint
    from disensor.round import effective_hardening

    monkeypatch.chdir(tmp_path)
    (tmp_path / "binario-de-prueba").write_bytes(b"bytes que coinciden")
    vieja = entrada_catalogada("codex")
    vieja["executable"] = str(Path(".") / "binario-de-prueba")
    vieja["executable_hash"] = executable_fingerprint(vieja["executable"])
    assert vieja["executable_hash"] is not None
    assert effective_hardening(vieja) == "unverified"


def test_a_dirty_tree_stops_the_round(repo: Path, monkeypatch, tmp_path, capsys):
    """La ronda de diff revisa commits que ya existen."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    (repo / "sucio.txt").write_text("sin commitear", encoding="utf-8")
    code = correr(repo, {"reviewers": []}, monkeypatch, tmp_path)
    assert code == 1
    assert "not clean" in capsys.readouterr().err


def test_without_reviewers_the_chain_is_exhausted(repo: Path, monkeypatch, tmp_path, capsys):
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    code = correr(repo, {"reviewers": []}, monkeypatch, tmp_path)
    assert code == CHAIN_EXHAUSTED
    assert "no reviewer registered" in capsys.readouterr().err


def test_a_report_inside_the_repository_is_refused(repo: Path, monkeypatch, tmp_path, capsys):
    """Un informe adentro ensucia justo el arbol que la ronda esta midiendo."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    from disensor.cli import build_parser

    monkeypatch.setattr(ronda, "load_registry", lambda: {"reviewers": [dict(
        entrada("x", "openai", revisor_falso(tmp_path, "x", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]})
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(repo),
        "--report", str(repo / "adentro.md"),
        "--result", str(tmp_path / "r.json"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) == 1
    assert "inside the repository" in capsys.readouterr().err


def test_a_full_round_leaves_the_tree_clean_and_anchors_the_result(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """El circuito entero con un revisor falso: sin red, sin costo, y verificable."""
    from disensor import __version__, gitctx
    from disensor.pack import canonical_pack_hash

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    head = git(repo, "rev-parse", "HEAD")
    # Con remoto, para que el paquete lleve la identidad canonica y no el
    # directorio de esta maquina.
    git(repo, "remote", "add", "origin", "https://github.com/mio/repo.git")
    # egress local: un script de prueba no manda nada a ningun lado, y un
    # egreso desconocido exigiria consentimiento, que es lo correcto.
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    assert git(repo, "status", "--porcelain") == "", "el arbol tiene que quedar como estaba"

    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["anchors"]["head_oid"] == head
    assert r["declared"]["reviewer_id"] == "falso"
    assert r["declared"]["independence"] == "cross_family"
    assert r["observed"]["report_hash"].startswith("sha256:")
    assert (tmp_path / "informe.md").read_text(encoding="utf-8") == "informe legitimo"

    # El resultado lleva la forma vigente del paquete y dice con que version
    # de disensor se armo.
    assert r["result_version"] == "disensor/round-result/v7"
    assert r["disensor_version"] == __version__
    assert r["observed"]["evidence_directory"] == ".residue"
    assert r["observed"]["commitments"] == [] and r["observed"]["commitment_diagnostics"] == []
    assert r["repository"] == gitctx.normalize_repository("https://github.com/mio/repo.git")
    # Y su pack_hash se recomputa desde el propio resultado: sin la ruta local
    # del worktree, sin la rama y sin la ruta temporal del informe (#73).
    assert r["hashes"]["pack_hash"] == canonical_pack_hash(
        "diff", repository=r["repository"],
        base=r["anchors"]["merge_base_oid"], head=r["anchors"]["head_oid"],
    )
    assert "material_hash" not in r["hashes"], "una ronda de diff no tiene material propio"


def test_hardening_is_derived_from_the_catalog_not_read_from_the_file():
    """El registro es un JSON editable a mano: un `verified` escrito ahi
    convertiria una afirmacion sobre una prueba hostil en un campo que
    cualquiera se pone."""
    from disensor.round import effective_hardening

    assert effective_hardening(entrada_catalogada("codex")) == "verified"

    falsificado = entrada("codex", "openai", ["codex", "exec"], hardening="verified")
    assert effective_hardening(falsificado) == "unverified", "el comando ya no es la receta probada"

    inventado = entrada("propio", "openai", ["x"], hardening="verified")
    assert effective_hardening(inventado) == "unverified", "no viene de ninguna receta"


def test_level_a_refuses_a_reviewer_that_does_not_meet_the_floor(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """Declarable no es admisible en el nivel reservado para lo irreversible."""
    # El nivel se escribe en MAIN, que es de donde el runner lee la politica: si
    # lo tomara del checkout, una rama podria bajarse el nivel a si misma para
    # pasar su propio filtro, que es el bypass que la politica del destino evita.
    git(repo, "checkout", "-q", "main")
    (repo / "disensor.config.json").write_text('{"criticality_level": "A"}', encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "nivel A")
    git(repo, "checkout", "-q", "trabajo")
    git(repo, "merge", "-q", "main", "-m", "traer politica")
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {"reviewers": [
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN))
    ]}
    assert correr(repo, registro, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    assert "Level A demands" in capsys.readouterr().err


def test_a_cloud_reviewer_without_consent_for_this_repository_is_skipped(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """El material de un repositorio privado no sale por una autorizacion dada
    en otro proyecto. Una funcion de seguridad que existe y no se invoca es peor
    que no tenerla: se lee como si estuviera cubriendo algo."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {
        "reviewers": [dict(
            entrada("nube", "openai", revisor_falso(tmp_path, "nube", ESCRIBE_Y_SALE_BIEN)),
            egress="cloud", provider="AlgunProveedor",
        )],
        "consents": [],
    }
    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    assert correr(repo, registro, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    salida = capsys.readouterr().err
    assert "was not authorised" in salida
    assert "disensor reviewer consent" in salida
    # El que corre la ronda suele ser un agente: el texto le dice que la
    # decision es del dueño, no que corra el comando (#84).
    assert "owner's decision" in salida and "An agent stops here" in salida


def test_a_local_reviewer_needs_no_consent(repo: Path, monkeypatch, tmp_path):
    """Si nada sale de la maquina, no hay nada que autorizar."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {"reviewers": [dict(
        entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    assert correr(repo, registro, monkeypatch, tmp_path) == OK


def _registro_consentido(repo: Path, tmp_path: Path, monkeypatch, entry: dict, procedencia=None) -> dict:
    """Un registro en disco con el consentimiento para este repositorio, como lo
    dejaria `reviewer consent`, con o sin procedencia. En disco y no solo en
    `ronda.load_registry`: el consentimiento se lee del registro de reviewers."""
    from disensor import gitctx, reviewers

    monkeypatch.setattr(reviewers, "REGISTRY_DIR", tmp_path / ".disensor")
    monkeypatch.setattr(reviewers, "REGISTRY", tmp_path / ".disensor" / "reviewers.json")
    raiz = gitctx.repo_root(repo)
    clave = reviewers.consent_key(entry, gitctx.canonical_repository(raiz) or str(raiz))
    data = {"reviewers": [entry], "consents": [clave]}
    if procedencia is not None:
        data["consent_provenance"] = {clave: procedencia}
    reviewers.save_registry(data)
    return data


@pytest.mark.parametrize("terminal, texto", [
    (True, "from an interactive terminal"),
    (False, "without an interactive terminal"),
])
def test_the_round_shows_how_the_consent_it_uses_was_given(
    terminal, texto, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Una ronda destrabada por un consentimiento que nadie tipeo en una terminal
    queda a la vista de quien la corre, y en el resultado, bajo `observed` (#84)."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    entry = dict(
        entrada("nube", "openai", revisor_falso(tmp_path, "nube", ESCRIBE_Y_SALE_BIEN)),
        egress="cloud", provider="AlgunProveedor",
    )
    procedencia = {"given_at": "2026-10-15T12:00:00Z", "disensor_version": "0.15.0",
                   "stdin_terminal": terminal, "stdout_terminal": True}
    registro = _registro_consentido(repo, tmp_path, monkeypatch, entry, procedencia)
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    err = capsys.readouterr().err
    assert "consent for nube to receive the material of" in err
    assert f"given 2026-10-15T12:00:00Z {texto} (disensor 0.15.0)" in err
    [intento] = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["observed"]["attempts"]
    assert intento["consent"] == {"recorded": True, **procedencia}


def test_a_consent_without_provenance_runs_and_says_so(repo: Path, monkeypatch, tmp_path, capsys):
    """Un consentimiento anterior a 0.15 sigue valiendo: lo que cubre no cambio.
    Lo que cambia es que la ronda dice que no sabe como se dio."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    entry = dict(
        entrada("nube", "openai", revisor_falso(tmp_path, "nube", ESCRIBE_Y_SALE_BIEN)),
        egress="cloud",
    )
    registro = _registro_consentido(repo, tmp_path, monkeypatch, entry)
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    assert "provenance not recorded" in capsys.readouterr().err
    [intento] = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["observed"]["attempts"]
    assert intento["consent"] == {"recorded": False}


def test_an_ollama_entry_registered_as_local_is_skipped_without_consent(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """Una entrada anterior a #120 guardo `egress: local` y pasaba sin consentimiento."""
    (repo / "b.py").write_text("y = 2" + chr(10), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    vieja = dict(entrada_catalogada("ollama"), egress="local", provider="local", model="m",
                 max_inline_bytes=10**9)
    assert correr(repo, {"reviewers": [vieja]}, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    [intento] = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["observed"]["attempts"]
    assert intento["outcome"] == "no_consent"
    assert "to Ollama was not authorised" in intento["detail"]
    assert "disensor reviewer consent ollama" in intento["detail"]


def test_a_local_reviewers_attempt_carries_no_consent(repo: Path, monkeypatch, tmp_path, capsys):
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {"reviewers": [dict(
        entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    assert "consent for" not in capsys.readouterr().err
    [intento] = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["observed"]["attempts"]
    assert "consent" not in intento


def test_a_consent_given_from_a_subdirectory_serves_the_round_from_the_root(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """En un repositorio sin remoto la identidad es la ruta: `reviewer consent`
    tomaba la del directorio de trabajo y `round` la de la raiz, asi que el
    consentimiento dado desde un subdirectorio no servia y la ronda salia con 4
    (#79). Los dos comandos resuelven ahora la identidad con las mismas
    funciones."""
    from disensor import reviewers
    from disensor.cli import build_parser

    monkeypatch.setattr(reviewers, "REGISTRY_DIR", tmp_path / ".disensor")
    monkeypatch.setattr(reviewers, "REGISTRY", tmp_path / ".disensor" / "reviewers.json")
    (repo / "sub").mkdir()
    (repo / "sub" / "c.py").write_text("z = 3" + chr(10), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")

    def cli(*argv: str) -> int:
        args = build_parser().parse_args(list(argv))
        return args.func(args)

    comando = revisor_falso(tmp_path, "nube", ESCRIBE_Y_SALE_BIEN)
    assert cli("reviewer", "add", "nube", "--family", "openai", "--model", "m", "--egress", "cloud",
               "--stdin", "pack", "--material", "agentic", "--yes", "--command", *comando) == 0
    monkeypatch.chdir(repo / "sub")
    assert cli("reviewer", "consent", "nube") == 0
    capsys.readouterr()
    registro = reviewers.load_registry()
    assert correr(repo, registro, monkeypatch, tmp_path) == OK, capsys.readouterr().err


@pytest.mark.parametrize("familia, modelo_generador, avisa", [
    ("anthropic", None, True),
    ("anthropic", "anthropic-modelo", False),
    ("openai", None, False),
])
def test_a_same_family_reviewer_without_the_generator_model_is_warned(
    familia, modelo_generador, avisa, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Sin --generator-model la ronda no puede separar el mismo modelo de otro de
    la familia: registra la menor independencia, que no afirma de mas, y avisa.
    Antes comparaba contra un modelo vacio y un revisor de la familia salia
    `same_family_distinct_model` aunque hubiera corrido el mismo modelo (#79,
    ronda 1 de su evento)."""
    (repo / "b.py").write_text("y = 2" + chr(10), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {"reviewers": [dict(
        entrada("mismo", familia, revisor_falso(tmp_path, "mismo", ESCRIBE_Y_SALE_BIEN)),
        egress="local", model="anthropic-modelo",
    )]}
    extra = {"generator-model": modelo_generador} if modelo_generador else {}
    assert correr(repo, registro, monkeypatch, tmp_path, **extra) == OK
    err = capsys.readouterr().err
    assert ("--generator-model was not given" in err) == avisa
    if avisa:
        assert "it recorded same_model_fresh_context, the least independence" in err
    declarado = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["declared"]
    esperado = "cross_family" if familia == "openai" else "same_model_fresh_context"
    assert declarado["independence"] == esperado


def test_an_assistant_entry_cannot_forge_catalogued_hardening():
    """Copiar el argv de una receta no hereda su prueba hostil.

    La entrada del asistente podia usar el comando catalogado, declarar
    cualquier familia, y quedar cross_family Y verified: con eso pasaba el piso
    de nivel A sin haber venido nunca del catalogo. El endurecimiento ganado se
    ata a la identidad completa que se probo, no al argv suelto.
    """
    from disensor.reviewers import CATALOG
    from disensor.round import effective_hardening

    forjada = entrada(
        "codex", "google", list(CATALOG["codex"]["command"]),
        source="assistant", stdin=CATALOG["codex"].get("stdin"),
        egress=CATALOG["codex"]["egress"],
    )
    assert effective_hardening(forjada) == "unverified"

    otra_familia = entrada(
        "codex", "google", list(CATALOG["codex"]["command"]),
        source="catalog", stdin=CATALOG["codex"].get("stdin"),
        egress=CATALOG["codex"]["egress"],
    )
    assert effective_hardening(otra_familia) == "unverified", "la familia es parte de la identidad"

    assert effective_hardening(entrada_catalogada("codex")) == "verified"


def test_catalog_hardening_needs_the_binary_bound_and_matching(tmp_path: Path):
    """Sin hash guardado no hay con que comparar, y el runner ejecutaria lo que
    diga `executable`: alcanzaba con editar el registro a mano dejando la
    identidad de la receta intacta."""
    from disensor.round import effective_hardening
    from disensor.reviewers import executable_fingerprint

    base = entrada_catalogada("codex")

    sin_hash = dict(base, executable=sys.executable)
    sin_hash.pop("executable_hash", None)
    assert effective_hardening(sin_hash) == "unverified", "sin hash no hay atadura"

    otro_binario = dict(base, executable=sys.executable,
                        executable_hash="sha256:" + "0" * 64)
    assert effective_hardening(otro_binario) == "unverified", "el hash no coincide"

    atado = dict(base, executable=sys.executable,
                 executable_hash=executable_fingerprint(sys.executable))
    assert effective_hardening(atado) == "verified"


def test_a_plan_round_from_stdin_reaches_every_reviewer(repo: Path, monkeypatch, tmp_path, capsys):
    """El paquete se arma una vez por intento, y stdin se lee una sola vez.

    Sin leerlo por adelantado, del segundo intento en adelante el revisor
    recibia un paquete sin material y podia devolver un informe perfectamente
    formado sobre nada: una ronda de plan quedaba registrada como exitosa sin
    que el revisor hubiera visto el plan.
    """
    from disensor.cli import build_parser

    ECO_DEL_PAQUETE = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
sys.exit(0)
"""
    primero = dict(
        entrada("cae", "openai", revisor_falso(tmp_path, "cae", SALE_BIEN_SIN_ESCRIBIR)),
        egress="local",
    )
    segundo = dict(
        entrada("eco", "google", revisor_falso(tmp_path, "eco", ECO_DEL_PAQUETE), stdin="pack"),
        egress="local",
    )
    monkeypatch.setattr(ronda, "load_registry", lambda: {"reviewers": [primero, segundo]})

    material = "# Mi plan\n\nEl contenido que el revisor tiene que ver.\n"
    monkeypatch.setattr("sys.stdin", type("E", (), {"read": staticmethod(lambda: material)})())

    informe = tmp_path / "informe-plan.md"
    args = build_parser().parse_args([
        "round", "--gate", "plan", "--generator-family", "anthropic",
        "--material", "-", "--repository", str(repo),
        "--report", str(informe), "--result", str(tmp_path / "r.json"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) == OK
    assert "El contenido que el revisor tiene que ver." in informe.read_text(encoding="utf-8"), (
        "el segundo revisor de la cadena tiene que recibir el material igual que el primero"
    )

    # El material no vive en git: viaja su hash, y el del paquete se recomputa
    # con el material en la mano (#73).
    from disensor.pack import canonical_pack_hash, material_hash

    r = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert r["hashes"]["material_hash"] == material_hash(material)
    assert r["hashes"]["pack_hash"] == canonical_pack_hash(
        "plan", repository=r["repository"], material_text=material,
    )


def correr_plan(repo: Path, registro: dict, monkeypatch, tmp_path: Path, *extra: str) -> int:
    from disensor.cli import build_parser

    material = tmp_path / "plan.md"
    material.write_text("# un plan" + chr(10), encoding="utf-8")
    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    args = build_parser().parse_args([
        "round", "--gate", "plan", "--generator-family", "anthropic",
        "--material", str(material), "--repository", str(repo),
        "--report", str(tmp_path / "informe-plan.md"), "--result", str(tmp_path / "r.json"),
        *extra,
    ])
    monkeypatch.chdir(repo)
    return args.func(args)


def commit(repo: Path, mensaje: str) -> None:
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", mensaje)


def test_a_plan_round_on_a_dirty_tree_says_why_in_its_own_words(repo: Path, monkeypatch, tmp_path, capsys):
    """El mensaje hablaba de la ronda de diff y de commits ya hechos (#181)."""
    (repo / "a.py").write_text("x = 2" + chr(10), encoding="utf-8")
    registro = {"reviewers": [
        dict(entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)), egress="local")
    ]}
    assert correr_plan(repo, registro, monkeypatch, tmp_path) == ronda.ERROR
    err = capsys.readouterr().err
    assert "A plan round checks that the reviewer wrote nothing" in err
    assert "diff round" not in err
    assert not (tmp_path / "informe-plan.md").exists(), "el revisor no llego a correr"


def test_a_plan_round_takes_level_a_from_the_configuration(repo: Path, monkeypatch, tmp_path, capsys):
    """Corria como nivel B y la declaracion de nivel A la rechazaba despues de pagar (#181)."""
    (repo / "disensor.config.json").write_text('{"criticality_level": "A"}', encoding="utf-8")
    commit(repo, "nivel A")
    registro = {"reviewers": [
        dict(entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)), egress="local")
    ]}
    assert correr_plan(repo, registro, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    assert "Level A demands" in capsys.readouterr().err
    assert not (tmp_path / "informe-plan.md").exists()


def test_a_plan_round_with_a_base_takes_the_level_from_that_commit(repo: Path, monkeypatch, tmp_path, capsys):
    git(repo, "checkout", "-q", "main")
    (repo / "disensor.config.json").write_text('{"criticality_level": "A"}', encoding="utf-8")
    commit(repo, "nivel A en el destino")
    git(repo, "checkout", "-q", "trabajo")
    registro = {"reviewers": [
        dict(entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)), egress="local")
    ]}
    assert correr_plan(repo, registro, monkeypatch, tmp_path, "--base", "main") == CHAIN_EXHAUSTED
    assert "Level A demands" in capsys.readouterr().err


def test_a_plan_round_at_level_b_still_runs(repo: Path, monkeypatch, tmp_path, capsys):
    registro = {"reviewers": [
        dict(entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)), egress="local")
    ]}
    assert correr_plan(repo, registro, monkeypatch, tmp_path) == OK


def test_a_plan_round_does_not_guess_the_level_of_a_broken_configuration(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    (repo / "disensor.config.json").write_text("{not json", encoding="utf-8")
    commit(repo, "config rota")
    registro = {"reviewers": [
        dict(entrada("local", "openai", revisor_falso(tmp_path, "local", ESCRIBE_Y_SALE_BIEN)), egress="local")
    ]}
    assert correr_plan(repo, registro, monkeypatch, tmp_path) == ronda.ERROR
    assert "cannot read the criticality level" in capsys.readouterr().err
    assert not (tmp_path / "informe-plan.md").exists()


def test_an_existing_report_destination_is_not_overwritten(repo: Path, monkeypatch, tmp_path, capsys):
    """Lo que haya en ese archivo es de otro: perderlo en silencio para dejar un
    informe es lo que una herramienta que promete no tocar nada no puede hacer."""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    ocupado = tmp_path / "informe.md"
    ocupado.write_text("algo importante que ya estaba", encoding="utf-8")
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == 1
    assert "already exists" in capsys.readouterr().err
    assert ocupado.read_text(encoding="utf-8") == "algo importante que ya estaba"


def test_without_result_stdout_is_json_and_nothing_else(repo: Path, monkeypatch, tmp_path, capsys):
    """La ayuda del CLI ofrece el pipe: `round ... | disensor new --round -`.

    Cualquier prosa en el mismo canal cae despues del JSON y `json.load` la
    rechaza como extra data, asi que el camino que anunciamos no parsea.
    """
    (repo / "c.py").write_text("z = 3\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    from disensor.cli import build_parser

    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(repo),
        "--report", str(tmp_path / "informe.md"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) == 0
    salida = capsys.readouterr()
    resultado = json.loads(salida.out)
    assert resultado["declared"]["reviewer_id"] == "falso"
    assert "round:" in salida.err


def test_a_nested_repository_argument_still_protects_the_whole_worktree(repo: Path, monkeypatch, tmp_path, capsys):
    """`--repository <subdir>` no achica el arbol que hay que cuidar.

    El resultado se escribe despues del ultimo git status: si cae dentro del
    repo, el JSON sale afirmando tree_unchanged sobre un arbol que el propio
    runner acaba de ensuciar.
    """
    from disensor.cli import build_parser

    sub = repo / "sub"
    sub.mkdir()
    monkeypatch.setattr(ronda, "load_registry", lambda: {"reviewers": []})
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(sub),
        "--result", str(repo / "resultado.json"),
        "--report", str(tmp_path / "informe.md"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) != 0
    assert not (repo / "resultado.json").exists()


def test_outside_a_git_repository_the_round_fails_without_blowing_up(monkeypatch, tmp_path, capsys):
    """Normalizar a la raiz no puede convertir 'esto no es un repo' en un crash."""
    from disensor.cli import build_parser

    afuera = tmp_path / "no-es-repo"
    afuera.mkdir()
    monkeypatch.setattr(ronda, "load_registry", lambda: {"reviewers": []})
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(afuera),
        "--result", str(tmp_path / "r.json"), "--report", str(tmp_path / "i.md"),
    ])
    monkeypatch.chdir(afuera)
    assert args.func(args) != 0
    assert "round:" in capsys.readouterr().err


def test_an_entry_registered_before_the_fix_is_not_used(repo: Path, monkeypatch, tmp_path, capsys):
    """Declara un modelo que su comando no fija: correria el default y declararia otro.

    Degradar el endurecimiento no alcanza, porque el modelo falso viaja igual a
    la declaracion. La entrada se excluye y el runner dice por que.
    """
    from disensor.reviewers import CATALOG

    (repo / "d.py").write_text("w = 4\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    vieja = {
        "id": "codex", "family": "openai", "model": "gpt-5-codex", "source": "catalog",
        "stdin": "pack", "egress": "cloud", "executable": "x", "executable_hash": "sha256:0",
        "command": [c for c in CATALOG["codex"]["command"] if c not in ("-m", "{model}")],
    }
    assert correr(repo, {"reviewers": [vieja]}, monkeypatch, tmp_path) == 4
    salida = capsys.readouterr().err
    assert "does not pass it" in salida
    assert "reviewer add codex --model" in salida


def test_the_suggested_command_includes_the_model_when_the_recipe_needs_it(capsys, monkeypatch):
    """Lo primero que hace quien llega es copiar esa linea.

    El ejecutable se simula presente: suggest solo muestra el comando de las
    recetas que encuentra, y en CI no hay ningun CLI de revisor instalado.
    """
    from disensor import reviewers as revs
    from disensor.cli import build_parser

    monkeypatch.setattr(revs, "resolve_executable", lambda cmd: "/usr/bin/" + cmd[0])
    args = build_parser().parse_args(["reviewer", "suggest"])
    args.func(args)
    salida = capsys.readouterr().out
    # Todas las recetas del catalogo fijan hoy el modelo en el argv, claude y
    # gemini desde #79: el comando sugerido lo pide en todas.
    for receta in ("codex", "gemini", "claude", "ollama"):
        assert f"disensor reviewer add {receta} --model" in salida


def test_an_entry_registered_before_the_recipe_changed_is_not_used(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """La receta de claude paso a --safe-mode; una entrada registrada antes corre sin el.

    El registro copia el argv al registrar, `reviewer add` rechaza la repetida, y
    actualizar el paquete no toca el archivo: sin esto, el endurecimiento queda
    instalado y nunca corre. La entrada se excluye y el runner dice como
    registrarla de nuevo. La entrada ya pasa el modelo por `{model}`, para que
    lo que se pruebe sea el cambio de la receta y no el del modelo (#79).
    """
    (repo / "e.py").write_text("w = 5\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    vieja = {
        "id": "claude", "family": "anthropic", "model": "claude-opus-5-5", "source": "catalog",
        "egress": "cloud", "executable": "x", "executable_hash": "sha256:0",
        "command": ["claude", "-p", "{pack}", "--model", "{model}"],
    }
    assert correr(repo, {"reviewers": [vieja]}, monkeypatch, tmp_path) == 4
    salida = capsys.readouterr().err
    assert "has since changed" in salida
    assert "reviewer remove claude && disensor reviewer add claude --model" in salida


@pytest.mark.parametrize("vieja", [
    {"id": "claude", "family": "anthropic", "model": "claude-code",
     "command": ["claude", "-p", "{pack}", "--safe-mode"]},
    {"id": "claude", "family": "anthropic", "model": "claude-code",
     "command": ["claude", "-p", "{pack}"]},
    {"id": "gemini", "family": "google", "model": "gemini",
     "command": ["gemini", "--prompt", "{pack}"]},
], ids=["claude-0.13", "claude-anterior", "gemini"])
def test_a_claude_or_gemini_entry_that_does_not_pass_its_model_is_not_used(
    vieja, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Las recetas `claude` y `gemini` declaraban un modelo que no ponian en el
    argv (#79): el CLI corria el suyo por defecto y la declaracion afirmaba
    otro. Una entrada registrada asi queda fuera de la cadena, con el comando
    para registrarla de nuevo, como las de codex antes del arreglo."""
    (repo / "e.py").write_text("w = 5\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    entrada_vieja = {**vieja, "source": "catalog", "egress": "cloud", "executable": "x",
                     "executable_hash": "sha256:0"}
    assert correr(repo, {"reviewers": [entrada_vieja]}, monkeypatch, tmp_path) == 4
    salida = capsys.readouterr().err
    assert "does not pass it" in salida
    assert f"reviewer remove {vieja['id']} && disensor reviewer add {vieja['id']} --model" in salida


def test_the_claude_recipe_with_the_generators_model_is_the_same_model():
    """Lo declarado es lo que corre, asi que la comparacion con el generador dice
    la verdad: el mismo nombre es `same_model_fresh_context`. La comparacion es
    literal, y un alias no es el nombre: registrada como `opus` contra un
    generador `claude-opus-5-5`, la ronda la toma por otro modelo, y por eso la
    nota de la receta pide el nombre completo."""
    claude = dict(entrada_catalogada("claude"), model="claude-opus-5-5")
    assert ronda.stale_entry(claude) is None
    assert independence_of(claude, "anthropic", "claude-opus-5-5") == "same_model_fresh_context"
    assert independence_of(claude, "anthropic", "claude-fable-5-1") == "same_family_distinct_model"
    assert independence_of(claude, "openai", "gpt-5.6-sol") == "cross_family"
    alias = dict(claude, model="opus")
    assert independence_of(alias, "anthropic", "claude-opus-5-5") == "same_family_distinct_model"
    argv = fill_argv(claude["command"], "/usr/bin/claude", package="p", report=Path("r"),
                     model=claude["model"])
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert "--safe-mode" in argv


def test_a_custom_reviewer_named_like_a_recipe_stays_in_the_chain():
    """Un revisor propio puede llamarse igual que una receta y no le debe nada a su forma."""
    from disensor.round import stale_entry, stale_model_entry

    propio = {"id": "codex", "source": "assistant", "model": "m", "command": ["mio", "{pack}"]}
    assert stale_model_entry(propio) is None
    assert stale_entry(propio) is None
    # Y la que coincide con la receta de hoy tampoco esta vieja.
    assert stale_entry(entrada_catalogada("claude")) is None


def test_the_reviewer_is_told_where_the_checkout_is(repo: Path, monkeypatch, tmp_path, capsys):
    """El revisor corre desde un directorio temporal y solo sabe donde esta el
    codigo por el paquete. La identidad canonica reemplazo a la ruta local en
    el hash (#73), pero la ruta tiene que seguir viajando, como entrega; y lo
    que se hashea es exactamente lo entregado menos esas lineas, sin una
    segunda lectura del brief despues de la revision."""
    import re

    from disensor import gitctx
    from disensor.pack import canonical_pack_text, deliver, pack_hash

    ECO_DEL_PAQUETE = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
sys.exit(0)
"""
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    git(repo, "remote", "add", "origin", "git@github.com:mio/repo.git")
    registro = {"reviewers": [dict(
        entrada("eco", "openai", revisor_falso(tmp_path, "eco", ECO_DEL_PAQUETE), stdin="pack"),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK

    paquete = (tmp_path / "informe.md").read_text(encoding="utf-8")
    raiz = str(gitctx.repo_root(repo))
    assert f"Local checkout: {raiz}" in paquete
    assert f"Repository: {gitctx.normalize_repository('git@github.com:mio/repo.git')}" in paquete
    assert "Branch:" not in paquete, "la rama local no identifica nada"
    # La linea entera despues de la sangria: una ruta temporal puede llevar
    # espacios (un usuario llamado "Juan Perez") y seguir siendo una ruta.
    informe = re.search(r"^ {4}(.+report-1-eco\.md)$", paquete, re.M)
    assert informe, "el paquete le dice al revisor donde escribir"

    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    canonico = canonical_pack_text(
        "diff", repository=r["repository"],
        base=r["anchors"]["merge_base_oid"], head=r["anchors"]["head_oid"],
    )
    assert paquete == deliver(canonico, checkout=raiz, report=informe.group(1))
    assert r["hashes"]["pack_hash"] == pack_hash(canonico)


def test_a_diff_round_refuses_a_material_document(repo: Path, monkeypatch, tmp_path, capsys):
    """El material de una compuerta diff es el rango. Un documento pasado ademas
    no entra al paquete, y hashearlo dejaria en la declaracion un
    `material_hash` de algo que el revisor nunca vio."""
    material = tmp_path / "plan.md"
    material.write_text("# un plan que nadie va a ver\n", encoding="utf-8")
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path, material=str(material)) == ronda.ERROR
    assert "material" in capsys.readouterr().err
    assert not (tmp_path / "resultado.json").exists()


@pytest.mark.parametrize("contenido", [None, "# un plan\n".encode("utf-16")], ids=["ausente", "utf-16"])
def test_a_material_that_cannot_be_read_is_not_a_traceback(repo: Path, monkeypatch, tmp_path, capsys, contenido):
    """`pack` atrapaba el error de lectura del material y `round` no (#180)."""
    from disensor.cli import build_parser

    material = tmp_path / "plan.md"
    if contenido is not None:
        material.write_bytes(contenido)
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    monkeypatch.setattr(ronda, "load_registry", lambda: registro)
    args = build_parser().parse_args([
        "round", "--gate", "plan", "--generator-family", "anthropic",
        "--material", str(material), "--repository", str(repo),
        "--report", str(tmp_path / "informe.md"), "--result", str(tmp_path / "resultado.json"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) == ronda.ERROR
    assert "cannot read the material" in capsys.readouterr().err
    assert not (tmp_path / "informe.md").exists(), "ningun revisor corre sin el material"


# --- Los destinos, antes de correr a nadie (#80) --------------------------------

def anota_y_escribe(antes: str = "") -> str:
    """Un revisor que deja una marca por invocacion al lado de su script.

    `antes` es codigo que corre durante la ronda, para simular lo que pasa
    mientras el revisor trabaja.
    """
    return (
        "import sys\n"
        "from pathlib import Path\n"
        "with open(Path(__file__).with_name('llamadas.txt'), 'a', encoding='utf-8') as f:\n"
        "    f.write('x')\n"
        f"{antes}"
        "Path(sys.argv[1]).write_text('informe legitimo', encoding='utf-8')\n"
    )


def llamadas(tmp_path: Path) -> int:
    marca = tmp_path / "llamadas.txt"
    return len(marca.read_text(encoding="utf-8")) if marca.exists() else 0


def un_cambio(repo: Path) -> None:
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")


def que_anota(tmp_path: Path, antes: str = "") -> dict:
    return {"reviewers": [dict(
        entrada("anota", "openai", revisor_falso(tmp_path, "anota", anota_y_escribe(antes))),
        egress="local",
    )]}


PISO = '{"criticality_level": "%s", "gate": {"minimum_independence": "cross_family"}}'


def _con_piso(repo: Path, nivel: str = "B") -> None:
    git(repo, "checkout", "-q", "main")
    (repo / "disensor.config.json").write_text(PISO % nivel, encoding="utf-8")
    commit(repo, "piso de independencia")
    git(repo, "checkout", "-q", "trabajo")
    git(repo, "merge", "-q", "main", "-m", "traer politica")
    un_cambio(repo)


def _local(tmp_path: Path, nombre: str, familia: str) -> dict:
    return dict(entrada(nombre, familia, revisor_falso(tmp_path, nombre, anota_y_escribe())), egress="local")


@pytest.mark.parametrize("gate", ["diff", "plan"])
@pytest.mark.parametrize("nivel", ["B", "C"])
def test_with_the_floor_a_same_family_reviewer_never_runs(
    gate, nivel, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Correrla seria pagar una ronda que el gate no va a contar (#237)."""
    _con_piso(repo, nivel)
    registro = {"reviewers": [_local(tmp_path, "pariente", "anthropic")]}
    corre = correr if gate == "diff" else correr_plan
    assert corre(repo, registro, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    err = capsys.readouterr().err
    assert "left out of the chain, same family as the generator: pariente" in err
    assert "leave the pull request open" in err
    assert llamadas(tmp_path) == 0


def test_with_the_floor_and_nobody_registered_the_round_says_what_is_missing(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    _con_piso(repo)
    assert correr(repo, {"reviewers": []}, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    err = capsys.readouterr().err
    assert "the policy demands a reviewer from another family" in err
    assert "left out of the chain" not in err


def test_with_the_floor_a_failed_cross_family_reviewer_has_no_same_family_relief(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    _con_piso(repo)
    ajeno = dict(entrada("ajeno", "openai", revisor_falso(tmp_path, "ajeno", ESCRIBE_Y_FALLA)), egress="local")
    registro = {"reviewers": [ajeno, _local(tmp_path, "pariente", "anthropic")]}
    assert correr(repo, registro, monkeypatch, tmp_path) == CHAIN_EXHAUSTED
    assert llamadas(tmp_path) == 0


def test_with_the_floor_the_reviewer_from_another_family_runs(repo: Path, monkeypatch, tmp_path, capsys):
    _con_piso(repo)
    registro = {"reviewers": [_local(tmp_path, "pariente", "anthropic"), _local(tmp_path, "ajeno", "openai")]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    resultado = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert resultado["declared"]["family"] == "openai"


def test_without_the_floor_the_same_family_reviewer_still_runs(repo: Path, monkeypatch, tmp_path):
    un_cambio(repo)
    registro = {"reviewers": [_local(tmp_path, "pariente", "anthropic")]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    assert llamadas(tmp_path) == 1


def _ocupado(repo: Path, tmp: Path) -> dict:
    (tmp / "ocupado.md").write_text("de otro", encoding="utf-8")
    return {"report": tmp / "ocupado.md"}


def _bajo_un_archivo(repo: Path, tmp: Path) -> dict:
    (tmp / "archivo.txt").write_text("x", encoding="utf-8")
    return {"report": tmp / "archivo.txt" / "sub" / "informe.md"}


DESTINOS_INVALIDOS = {
    "el informe ya existe": (_ocupado, "already exists"),
    "el informe adentro del repositorio": (
        lambda repo, tmp: {"report": repo / "adentro.md"}, "inside the repository"),
    "el informe por la salida estandar": (lambda repo, tmp: {"report": "-"}, "--report -"),
    "el informe bajo un archivo": (_bajo_un_archivo, "is not a directory"),
    "el resultado adentro del repositorio": (
        lambda repo, tmp: {"result": repo / "resultado.json"}, "inside the repository"),
    "el resultado en un directorio que no existe": (
        lambda repo, tmp: {"result": tmp / "no-existe" / "r.json"}, "does not exist"),
    "el resultado es un directorio": (lambda repo, tmp: {"result": tmp}, "is a directory"),
    "informe y resultado en el mismo archivo": (
        lambda repo, tmp: {"report": tmp / "mismo.json", "result": tmp / "mismo.json"},
        "the same file"),
}


@pytest.mark.parametrize("caso", list(DESTINOS_INVALIDOS))
def test_an_invalid_destination_fails_before_the_reviewer_runs(
    caso, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Los chequeos corrian despues del bucle de revisores: la corrida se pagaba,
    el material salia, y el informe se borraba con el temporal (#80)."""
    un_cambio(repo)
    armar, motivo = DESTINOS_INVALIDOS[caso]
    extra = armar(repo, tmp_path)
    assert correr(repo, que_anota(tmp_path), monkeypatch, tmp_path, **extra) == ronda.ERROR
    assert motivo in capsys.readouterr().err
    assert llamadas(tmp_path) == 0, "el revisor no se invoca si su informe o el resultado no tienen donde ir"
    assert git(repo, "status", "--porcelain") == ""
    if caso == "el informe ya existe":
        assert (tmp_path / "ocupado.md").read_text(encoding="utf-8") == "de otro"


@pytest.mark.parametrize("afuera", [False, True], ids=["parado adentro", "parado afuera"])
def test_result_dash_is_standard_output(afuera, repo: Path, monkeypatch, tmp_path, capsys):
    """`--result -` es la salida estandar, igual que omitir el flag.

    Parado adentro fallaba despues de la ronda; parado afuera, con --repository,
    creaba un archivo llamado `-` en el directorio de trabajo (#80).
    """
    from disensor.cli import build_parser

    un_cambio(repo)
    monkeypatch.setattr(ronda, "load_registry", lambda: que_anota(tmp_path))
    donde = tmp_path / "afuera" if afuera else repo
    donde.mkdir(exist_ok=True)
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(repo),
        "--report", str(tmp_path / "informe.md"), "--result", "-",
    ])
    monkeypatch.chdir(donde)
    assert args.func(args) == OK
    assert json.loads(capsys.readouterr().out)["declared"]["reviewer_id"] == "anota"
    assert not (donde / "-").exists()
    assert llamadas(tmp_path) == 1
    assert git(repo, "status", "--porcelain") == ""


def _informe_nombrado(err: str) -> Path:
    """La ruta que el mensaje da como el lugar donde quedo el informe."""
    import re

    hallado = re.search(r"its report is at (.+?)\s*$", err, re.M)
    assert hallado, err
    return Path(hallado.group(1))


def _conservado(err: str) -> str:
    """El informe que la ronda conservo en su directorio privado, que la prueba borra."""
    import shutil

    nombrado = _informe_nombrado(err)
    assert nombrado.parent.name.startswith("disensor-round-"), nombrado
    contenido = nombrado.read_text(encoding="utf-8")
    shutil.rmtree(nombrado.parent)
    return contenido


def test_a_report_destination_that_appears_during_the_round_is_not_overwritten(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """El destino se valida antes y se crea en exclusiva despues: lo que aparecio
    en el medio es de otro. El informe no se pierde: queda donde lo dejo el
    revisor, y el mensaje dice donde."""
    un_cambio(repo)
    ocupa = tmp_path / "informe.md"
    antes = f"Path({str(ocupa)!r}).write_text('de otro', encoding='utf-8')\n"
    assert correr(repo, que_anota(tmp_path, antes), monkeypatch, tmp_path) == ronda.ERROR
    err = capsys.readouterr().err
    assert "appeared during the round" in err
    assert ocupa.read_text(encoding="utf-8") == "de otro"
    assert _conservado(err) == "informe legitimo"


def test_when_the_report_cannot_be_copied_the_only_copy_is_kept(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """Una copia de rescate podia fallar igual que la primera, y entonces el
    directorio privado se borraba con la unica copia adentro."""
    import tempfile

    un_cambio(repo)
    original = tempfile.mkdtemp

    def sin_lugar(*args, **kwargs):
        if kwargs.get("prefix") == "disensor-report-":
            raise OSError(28, "No space left on device")
        return original(*args, **kwargs)

    monkeypatch.setattr(ronda.tempfile, "mkdtemp", sin_lugar)
    from disensor.cli import build_parser

    monkeypatch.setattr(ronda, "load_registry", lambda: que_anota(tmp_path))
    args = build_parser().parse_args([
        "round", "--gate", "diff", "--generator-family", "anthropic",
        "--base", "main", "--head", "HEAD", "--repository", str(repo),
        "--result", str(tmp_path / "r.json"),
    ])
    monkeypatch.chdir(repo)
    assert args.func(args) == ronda.ERROR
    err = capsys.readouterr().err
    assert "could not be copied out of the round" in err
    assert _conservado(err) == "informe legitimo"
    assert not (tmp_path / "r.json").exists()


def test_the_result_does_not_write_through_a_link(repo: Path, monkeypatch, tmp_path, capsys):
    """El resultado se escribe en un temporal y reemplaza el nombre: si el destino
    es un enlace a otro archivo, el enlace se reemplaza y el otro queda como estaba."""
    import os

    un_cambio(repo)
    ajeno = tmp_path / "ajeno.txt"
    ajeno.write_text("de otro", encoding="utf-8")
    resultado = tmp_path / "r.json"
    os.link(ajeno, resultado)
    assert correr(repo, que_anota(tmp_path), monkeypatch, tmp_path, result=resultado) == OK
    assert ajeno.read_text(encoding="utf-8") == "de otro"
    assert json.loads(resultado.read_text(encoding="utf-8"))["declared"]["reviewer_id"] == "anota"


def test_a_result_turned_into_a_link_to_the_report_leaves_the_report_alone(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """Durante la ronda, el destino del resultado pasa a ser un enlace simbolico al
    destino del informe: escribir a traves de el truncaba el informe ya hasheado."""
    import os

    try:
        os.symlink(tmp_path / "prueba-destino", tmp_path / "prueba-enlace")
    except (OSError, NotImplementedError):
        pytest.skip("esta maquina no crea enlaces simbolicos sin privilegios")
    un_cambio(repo)
    informe, resultado = tmp_path / "informe.md", tmp_path / "r.json"
    antes = f"import os\nos.symlink({str(informe)!r}, {str(resultado)!r})\n"
    code = correr(repo, que_anota(tmp_path, antes), monkeypatch, tmp_path, result=resultado)
    assert code == OK, capsys.readouterr().err
    assert informe.read_text(encoding="utf-8") == "informe legitimo"
    assert not resultado.is_symlink()
    r = json.loads(resultado.read_text(encoding="utf-8"))
    assert r["observed"]["report_hash"] == ronda.file_hash(informe)


def test_a_result_that_lands_in_the_tree_is_seen_by_the_last_check(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    """h1 de la ronda de este PR: el resultado se escribia por ruta despues del
    ultimo git status. Si entre los chequeos y la escritura el destino pasaba a
    caer adentro del repositorio (su directorio cambiado por un enlace), el
    runner ensuciaba el arbol con un resultado que decia tree_unchanged.

    La carrera se simula haciendo que los chequeos crean que el destino esta
    afuera: la escritura cae adentro, y ahora pasa antes del ultimo chequeo, que
    la ve y retira el resultado.
    """
    un_cambio(repo)
    real = ronda._inside
    monkeypatch.setattr(
        ronda, "_inside", lambda path, r: False if Path(path).name == "r.json" else real(path, r),
    )
    code = correr(repo, que_anota(tmp_path), monkeypatch, tmp_path, result=repo / "r.json")
    assert code == ronda.TREE_MODIFIED
    assert not (repo / "r.json").exists(), "un resultado que afirma un arbol intacto se retira"
    assert git(repo, "status", "--porcelain") == ""
    assert _informe_nombrado(capsys.readouterr().err) == tmp_path / "informe.md"


def test_a_closed_pipe_names_the_report(repo: Path, monkeypatch, tmp_path, capsys):
    """Con el resultado por stdout, un pipe cerrado del otro lado terminaba en un
    traceback, sin decir donde quedo el informe de una corrida ya pagada."""
    un_cambio(repo)

    class PipeCerrado:
        def write(self, _):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            pass

    class Salida:
        buffer = PipeCerrado()

    monkeypatch.setattr(ronda.sys, "stdout", Salida())
    assert correr(repo, que_anota(tmp_path), monkeypatch, tmp_path, result="-") == ronda.ERROR
    err = capsys.readouterr().err
    assert "standard output" in err
    assert _informe_nombrado(err) == tmp_path / "informe.md"


def test_a_result_that_cannot_be_written_names_the_report(repo: Path, monkeypatch, tmp_path, capsys):
    """Validado antes, el destino del resultado se vuelve un directorio durante la
    ronda: la corrida ya se pago, y el mensaje dice donde quedo el informe."""
    un_cambio(repo)
    resultado = tmp_path / "r.json"
    antes = f"Path({str(resultado)!r}).mkdir()\n"
    code = correr(repo, que_anota(tmp_path, antes), monkeypatch, tmp_path, result=resultado)
    assert code == ronda.ERROR
    err = capsys.readouterr().err
    assert "could not be written" in err
    assert _informe_nombrado(err).read_text(encoding="utf-8") == "informe legitimo"


def test_a_tree_changed_by_the_reviewer_names_the_report(repo: Path, monkeypatch, tmp_path, capsys):
    """Sin declaracion, pero con el informe a mano: hay que leer que toco."""
    un_cambio(repo)
    antes = f"Path({str(repo / 'tocado.txt')!r}).write_text('x', encoding='utf-8')\n"
    assert correr(repo, que_anota(tmp_path, antes), monkeypatch, tmp_path) == ronda.TREE_MODIFIED
    err = capsys.readouterr().err
    assert "working tree changed" in err
    assert _informe_nombrado(err) == tmp_path / "informe.md"
    assert not (tmp_path / "resultado.json").exists()


def test_the_note_about_instruction_files_travels_only_with_earned_hardening(repo: Path, monkeypatch, tmp_path):
    """La entrega dice que la receta no carga los archivos de instrucciones del
    checkout SOLO con el endurecimiento ganado (#91): para una entrada que copio
    el argv sin venir del catalogo la nota seria falsa, y viaja a un revisor que
    la va a tomar como un hecho."""
    from disensor.pack import INSTRUCTIONS_NOT_LOADED
    from disensor.reviewers import executable_fingerprint

    ECO = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
sys.exit(0)
"""
    (repo / "b.py").write_text("y = 2" + chr(10), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    argv = revisor_falso(tmp_path, "eco", ECO)
    receta = {"family": "openai", "model": "eco", "command": argv, "stdin": "pack",
              "material": "agentic", "hardening": "verified", "egress": "local", "provider": "test"}
    from disensor import reviewers

    monkeypatch.setattr(ronda, "CATALOG", {"eco": receta})
    monkeypatch.setattr(reviewers, "CATALOG", {"eco": receta})
    ganada = entrada("eco", "openai", argv, source="catalog", stdin="pack", egress="local",
                     executable_hash=executable_fingerprint(sys.executable))

    uno = tmp_path / "uno"
    uno.mkdir()
    assert correr(repo, {"reviewers": [ganada]}, monkeypatch, uno) == OK
    assert INSTRUCTIONS_NOT_LOADED in (uno / "informe.md").read_text(encoding="utf-8")

    # Mismo argv, mismo binario, pero armada por el asistente: no la gano.
    dos = tmp_path / "dos"
    dos.mkdir()
    copiada = dict(ganada, source="assistant", material="agentic")
    assert correr(repo, {"reviewers": [copiada]}, monkeypatch, dos) == OK
    assert INSTRUCTIONS_NOT_LOADED not in (dos / "informe.md").read_text(encoding="utf-8")


DUERME_Y_ESCRIBE = """import sys, time
from pathlib import Path
time.sleep(5)
Path(sys.argv[1]).write_text("tarde", encoding="utf-8")
"""


def test_a_run_is_timed_whatever_its_outcome(tmp_path: Path):
    """El runner mide el tiempo de pared del subproceso del revisor, y lo mide
    igual cuando el revisor falla: ese costo se pago de todos modos (#98). Es
    lo unico del costo de la ronda que el runner ve; el ciclo entero no."""
    bien = entrada("bien", "openai", revisor_falso(tmp_path, "bien", ESCRIBE_Y_SALE_BIEN))
    r = run_reviewer(bien, "p", tmp_path / "ok.md", 60)
    assert r["outcome"] == "ok"
    assert isinstance(r["seconds"], int) and r["seconds"] >= 0
    assert len(r["started_at"]) == 20 and r["started_at"].endswith("Z")
    assert r["started_at"] <= r["finished_at"]

    mal = entrada("mal", "openai", revisor_falso(tmp_path, "mal", ESCRIBE_Y_FALLA))
    f = run_reviewer(mal, "p", tmp_path / "mal.md", 60)
    assert f["outcome"] == "failed"
    assert isinstance(f["seconds"], int) and f["seconds"] >= 0


def test_a_timeout_is_timed_too(tmp_path: Path):
    lento = entrada("lento", "openai", revisor_falso(tmp_path, "lento", DUERME_Y_ESCRIBE))
    r = run_reviewer(lento, "p", tmp_path / "lento.md", 1)
    assert r["outcome"] == "timeout"
    assert r["seconds"] >= 1


def test_a_reviewer_that_never_ran_has_no_time(tmp_path: Path):
    """Sin subproceso no hay medida: un cero inventado se leeria como un
    revisor instantaneo."""
    e = entrada("nada", "openai", ["programa-que-no-existe-8f3a", "{report}"])
    e["executable"] = None
    r = run_reviewer(e, "p", tmp_path / "i.md", 60)
    assert r["outcome"] == "not_found"
    assert "seconds" not in r and "started_at" not in r


def test_the_result_carries_the_reviewers_time_and_the_declaration_takes_it(
    repo: Path, monkeypatch, tmp_path: Path,
):
    """De punta a punta por el CLI: la ronda mide al revisor, el resultado lo
    lleva en el intento, y `new --round` lo pone en la extension (#98)."""
    from disensor.template import from_round

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    git(repo, "remote", "add", "origin", "https://github.com/mio/repo.git")
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK

    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    intento = r["observed"]["attempts"][0]
    assert intento["outcome"] == "ok"
    assert isinstance(intento["seconds"], int) and intento["seconds"] >= 0
    assert intento["started_at"] <= intento["finished_at"]

    a = from_round(r, "diff", "B", "full", repo)
    assert a["extensions"]["dev.disensor.round"]["reviewer_seconds"] == intento["seconds"]
    assert "extra_time_sec" not in a["metrics"]


def test_the_seconds_are_truncated_never_rounded_up(monkeypatch):
    """Un piso no puede pasarse: 1,9 segundos son 1, no 2. Con redondeo al
    entero mas cercano el numero podia decir mas que el reloj (hipotesis de la
    primera ronda del evento, incorporada)."""
    from disensor.round import _Stopwatch

    reloj = [100.0]
    monkeypatch.setattr(ronda.time, "monotonic", lambda: reloj[0])
    s = _Stopwatch()
    reloj[0] = 101.9
    assert s.stamp({})["seconds"] == 1
    reloj[0] = 100.4
    assert s.stamp({})["seconds"] == 0


def test_the_finish_is_derived_from_the_start_never_read_again(monkeypatch):
    """Una correccion del reloj de pared durante la corrida no puede dejar el
    fin antes que el inicio: el fin es el inicio mas el reloj monotonico, y los
    tres numeros cierran entre si (hallazgo de la tercera ronda, incorporado)."""
    from datetime import datetime, timezone

    from disensor.round import _Stopwatch

    reloj = [500.0]
    monkeypatch.setattr(ronda.time, "monotonic", lambda: reloj[0])
    s = _Stopwatch()
    s._started = datetime(2026, 9, 28, 12, 0, 10, tzinfo=timezone.utc)
    s.started_at = "2026-09-28T12:00:10Z"
    # Aunque el reloj de pared retroceda, nadie lo vuelve a leer.
    monkeypatch.setattr(ronda, "datetime", None)
    reloj[0] = 500.0 + 3661.9
    a = s.stamp({})
    assert a["started_at"] == "2026-09-28T12:00:10Z"
    assert a["finished_at"] == "2026-09-28T13:01:11Z"
    assert a["seconds"] == 3661


# --- La politica de aislamiento en la cadena (#108) ------------------------------

def test_a_context_failure_moves_the_chain_to_the_next_reviewer(repo: Path, monkeypatch, tmp_path, capsys):
    """Si el chequeo de contexto falla, el intento se corta y la cadena sigue:
    no se corre degradado (decision del dueño). El resultado conserva el
    motivo en el intento, y la declaracion lo ve en el fallback."""
    import tempfile

    from disensor import codex_home, reviewers

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    monkeypatch.setattr(reviewers, "REGISTRY_DIR", tmp_path / ".disensor")
    (tmp_path / "temporal").mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "temporal"))
    monkeypatch.setattr(codex_home, "system_config_dir", lambda: tmp_path / "sistema")
    monkeypatch.setattr(codex_home, "profile_dir", lambda: tmp_path / "perfil")
    home = codex_home.home_dir("aislado")
    home.mkdir(parents=True)
    (home / "AGENTS.md").write_text("hostil", encoding="utf-8")
    aislado = dict(
        entrada("aislado", "openai", revisor_falso(tmp_path, "aislado", ESCRIBE_Y_SALE_BIEN)),
        egress="local", isolation=codex_home.POLICY,
    )
    otro = dict(
        entrada("otro", "google", revisor_falso(tmp_path, "otro", ESCRIBE_Y_SALE_BIEN)),
        egress="local",
    )
    assert correr(repo, {"reviewers": [aislado, otro]}, monkeypatch, tmp_path) == OK
    resultado = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    intentos = resultado["observed"]["attempts"]
    assert [i["outcome"] for i in intentos] == ["context_unverified", "ok"]
    assert "AGENTS.md" in intentos[0]["detail"]
    assert resultado["declared"]["reviewer_id"] == "otro"
    assert resultado["declared"]["isolation"] is None
    assert not (tmp_path / "informe.md").read_text(encoding="utf-8").startswith("hostil")


def test_the_result_declares_the_policy_and_the_attempt_records_it(repo: Path, monkeypatch, tmp_path):
    import tempfile

    from disensor import codex_home, reviewers

    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")
    monkeypatch.setattr(reviewers, "REGISTRY_DIR", tmp_path / ".disensor")
    (tmp_path / "temporal").mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "temporal"))
    monkeypatch.setattr(codex_home, "system_config_dir", lambda: tmp_path / "sistema")
    monkeypatch.setattr(codex_home, "profile_dir", lambda: tmp_path / "perfil")
    # Con la forma de la receta de codex, `exec -m {model}`: el chequeo de
    # credenciales corre lo que precede a `exec` con `login status`, y el
    # informe es el argumento que sigue al modelo (el runner agrega
    # `-c skills.config=...` al final, asi que no es el ultimo).
    CONTESTA_STATUS = """import sys
from pathlib import Path
if sys.argv[1:3] == ["login", "status"]:
    sys.exit(0)
Path(sys.argv[4]).write_text("informe", encoding="utf-8")
sys.exit(0)
"""
    script = tmp_path / "aislado.py"
    script.write_text(CONTESTA_STATUS, encoding="utf-8")
    aislado = dict(
        entrada("aislado", "openai", [sys.executable, str(script), "exec", "-m", "{model}", "{report}"]),
        egress="local", isolation=codex_home.POLICY,
    )
    assert correr(repo, {"reviewers": [aislado]}, monkeypatch, tmp_path) == OK
    resultado = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert resultado["declared"]["isolation"] == codex_home.POLICY
    intento = resultado["observed"]["attempts"][0]
    assert intento["outcome"] == "ok" and intento["isolation"] == codex_home.POLICY
    # Un numero, no cero: el cwd privado cuelga del perfil real de quien corre
    # la suite, y la caminata por ancestros encuentra sus skills (a proposito).
    assert isinstance(intento["skills_disabled"], int) and intento["skills_disabled"] >= 0


def test_an_entry_without_the_policy_of_its_recipe_has_not_earned_the_hardening():
    """La politica es parte de la identidad de la receta, como el argv."""
    from disensor import codex_home
    from disensor.round import effective_hardening, stale_entry

    base = entrada_catalogada("codex")
    assert effective_hardening(base) == "verified"

    sin_politica = {k: v for k, v in base.items() if k != "isolation"}
    assert effective_hardening(sin_politica) == "unverified"
    assert "isolation policy" in (stale_entry(sin_politica) or "")

    otra = dict(base, isolation="codex_home/0")
    assert effective_hardening(otra) == "unverified"

    lanzador = dict(base, executable="C:/npm/codex.CMD")
    assert effective_hardening(lanzador) == "unverified", "el hash de un lanzador no cubre lo que corre"
    assert codex_home.LAUNCHER_SUFFIXES >= {".cmd", ".bat", ".ps1", ".js", ".sh"}


# --- El material de un revisor que no puede correr git (#152) ------------------

ECO_PAQUETE = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
"""

NO_DEBE_CORRER = """import sys
from pathlib import Path
Path(sys.argv[2]).write_text("corrio", encoding="utf-8")
Path(sys.argv[1]).write_text("informe", encoding="utf-8")
"""


def con_cambio(repo: Path) -> None:
    (repo / "b.py").write_text("y = 'cambio revisado'" + chr(10), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio")


def entrada_de_chat(tmp_path: Path, nombre: str, cuerpo: str, **extra) -> dict:
    """Un revisor de chat registrado a mano: recibe el paquete por stdin y nada mas."""
    return entrada(
        nombre, "openai", revisor_falso(tmp_path, nombre, cuerpo), stdin="pack",
        egress="local", **{"material": "inline", "max_inline_bytes": 10**6, **extra},
    )


def test_an_inline_reviewer_gets_the_diff_inside_its_package(repo: Path, monkeypatch, tmp_path):
    """El caso del issue: un revisor que no puede correr `git diff` ya no recibe
    un paquete que solo nombra el rango. Recibe el diff, y el resultado dice que
    viajo adentro y con que hash."""
    from disensor import gitctx
    from disensor.pack import material_hash

    con_cambio(repo)
    chat = entrada_de_chat(tmp_path, "chat", ECO_PAQUETE)
    assert correr(repo, {"reviewers": [chat]}, monkeypatch, tmp_path) == OK

    paquete = (tmp_path / "informe.md").read_text(encoding="utf-8")
    assert "## The diff under review" in paquete
    assert "+y = 'cambio revisado'" in paquete
    assert "Read it from git yourself" not in paquete
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["observed"]["attempts"][-1]["material"] == "inline"
    base, head = r["anchors"]["merge_base_oid"], r["anchors"]["head_oid"]
    assert r["hashes"]["material_hash"] == material_hash(gitctx.diff_bytes(base, head, repo))


def test_an_agentic_reviewer_gets_the_range_as_before(repo: Path, monkeypatch, tmp_path):
    con_cambio(repo)
    agente = entrada_de_chat(tmp_path, "agente", ECO_PAQUETE, material="agentic")
    assert correr(repo, {"reviewers": [agente]}, monkeypatch, tmp_path) == OK

    paquete = (tmp_path / "informe.md").read_text(encoding="utf-8")
    assert "Read it from git yourself" in paquete
    assert "## The diff under review" not in paquete
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["observed"]["attempts"][-1]["material"] == "reference"
    assert "material_hash" not in r["hashes"]


def test_an_inline_reviewer_over_its_cap_sends_nothing_and_the_chain_moves_on(
    repo: Path, monkeypatch, tmp_path,
):
    con_cambio(repo)
    marca = tmp_path / "corrio.txt"
    chico = entrada_de_chat(tmp_path, "chico", NO_DEBE_CORRER, max_inline_bytes=100)
    chico["command"] = [*chico["command"], str(marca)]
    agente = entrada_de_chat(tmp_path, "agente", ECO_PAQUETE, material="agentic")
    assert correr(repo, {"reviewers": [chico, agente]}, monkeypatch, tmp_path) == OK

    assert not marca.exists(), "el revisor con el tope chico corrio igual"
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    primero, segundo = r["observed"]["attempts"]
    assert primero["outcome"] == "material_too_large"
    assert "100" in primero["detail"]
    assert segundo["id"] == "agente" and segundo["outcome"] == "ok"
    assert r["declared"]["reviewer_id"] == "agente"


@pytest.mark.parametrize("gate", ["diff", "plan"])
def test_without_a_cap_ollama_and_a_hand_registered_reviewer_get_nothing(
    gate, repo: Path, monkeypatch, tmp_path, capsys,
):
    """Ningun valor por defecto afirma conocer una ventana de contexto: ollama y
    una entrada a mano no reciben material adentro hasta que el dueño diga
    cuanto entra. Vale tambien para un plan, que siempre viaja adentro."""
    con_cambio(repo)
    marca = tmp_path / "corrio.txt"
    a_mano = entrada_de_chat(tmp_path, "propio", NO_DEBE_CORRER)
    a_mano["command"] = [*a_mano["command"], str(marca)]
    del a_mano["max_inline_bytes"]
    ollama = entrada_catalogada("ollama")
    extra = {}
    if gate == "plan":
        plan = tmp_path / "plan.md"
        plan.write_text("# Plan" + chr(10), encoding="utf-8")
        extra = {"gate": "plan", "material": plan}

    # Con el consentimiento dado: sin el, a ollama lo frena antes eso y no el tope (#120).
    _registro_consentido(repo, tmp_path, monkeypatch, ollama)
    codigo = correr(repo, {"reviewers": [ollama, a_mano]}, monkeypatch, tmp_path, **extra)

    assert codigo == CHAIN_EXHAUSTED
    assert not marca.exists()
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert {a["outcome"] for a in r["observed"]["attempts"]} == {"inline_limit_unset"}
    err = capsys.readouterr().err
    assert "skipped before receiving anything" in err
    assert "--max-inline-bytes" in err


def test_the_catalogue_decides_the_material_not_the_registry():
    from disensor.reviewers import effective_material, inline_limit_required

    assert effective_material(entrada_catalogada("codex")) == "agentic"
    assert effective_material(dict(entrada_catalogada("ollama"), material="agentic")) == "inline"
    assert inline_limit_required(dict(entrada_catalogada("ollama"), max_inline_bytes=5))
    assert not inline_limit_required(entrada_catalogada("claude"))
    sin_campo = {"id": "x", "source": "assistant"}
    assert effective_material(sin_campo) == "inline"
    assert inline_limit_required(sin_campo)
    assert effective_material(dict(sin_campo, material="agentic")) == "agentic"


def test_a_launcher_that_cuts_the_package_never_runs():
    """cmd.exe corta un argumento en el primer salto de linea: un .cmd con el
    paquete en el argv le daria al revisor la primera linea (#152)."""
    receta = {"id": "c", "command": ["claude", "-p", "{pack}"]}
    for lanzador in ("C:/npm/claude.cmd", "C:/npm/claude.BAT"):
        r = ronda.argv_refusal(receta, [lanzador, "-p", "uno\ndos"], None, windows=True)
        assert r is not None and r["outcome"] == "not_runnable"
    assert ronda.argv_refusal(receta, ["C:/bin/claude.exe", "-p", "uno\ndos"], None, windows=True) is None
    por_stdin = {"id": "o", "command": ["ollama", "run", "{model}"]}
    assert ronda.argv_refusal(por_stdin, ["C:/npm/ollama.cmd", "run", "m"], None, windows=True) is None


def test_the_windows_limit_is_measured_on_the_command_line():
    """Un paquete de 20 000 comillas pesa 20 000 bytes y ocupa el doble en la
    linea que recibe CreateProcess: list2cmdline escapa cada una."""
    receta = {"id": "c", "command": ["claude", "-p", "{pack}"]}
    comillas = '"' * 20_000
    assert len(comillas.encode("utf-8")) < 24_000
    r = ronda.argv_refusal(receta, ["C:/bin/claude.exe", "-p", comillas], None, windows=True)
    assert r is not None and r["outcome"] == "material_too_large"
    assert "32767" in r["detail"]
    assert ronda.argv_refusal(receta, ["C:/bin/claude.exe", "-p", "x" * 20_000], None, windows=True) is None


def test_the_posix_limits_are_one_argument_and_the_whole_exec():
    receta = {"id": "g", "command": ["gemini", "--prompt", "{pack}"]}
    largo = ["/bin/gemini", "--prompt", "x" * 140_000]
    r = ronda.argv_refusal(receta, largo, {}, windows=False, linux=True, arg_max=10**9)
    assert r is not None and "one argument" in r["detail"]
    assert ronda.argv_refusal(receta, largo, {}, windows=False, linux=False, arg_max=10**9) is None
    r = ronda.argv_refusal(
        receta, ["/bin/gemini", "--prompt", "x" * 2_000], {"A": "b"},
        windows=False, linux=False, arg_max=1_000,
    )
    assert r is not None and "1000" in r["detail"]


def test_the_inline_diff_does_not_depend_on_the_users_git(repo: Path, monkeypatch):
    """`diff-tree` no lee la configuracion de diff del usuario, salvo
    core.quotepath, que va fijo; GIT_DIFF_OPTS le gana hasta a un --unified
    explicito, asi que no se hereda (#152)."""
    from disensor import gitctx

    nl = chr(10)
    lineas = [f"v{i} = {i}" for i in range(30)]
    (repo / "año.py").write_text(nl.join(lineas) + nl, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base larga")
    base = git(repo, "rev-parse", "HEAD")
    lineas[15] = "v15 = 'cambiada'"
    (repo / "año.py").write_text(nl.join(lineas) + nl, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "cambio en el medio")
    head = git(repo, "rev-parse", "HEAD")
    limpio = gitctx.diff_bytes(base, head, repo).decode("utf-8")
    assert '"a/a\\303\\261o.py"' in limpio, "la ruta no ASCII va citada, como con quotepath por defecto"
    contexto = [linea for linea in limpio.splitlines() if linea.startswith(" v")]
    assert contexto == [" v12 = 12", " v13 = 13", " v14 = 14", " v16 = 16", " v17 = 17", " v18 = 18"]

    for clave, valor in [("diff.noprefix", "true"), ("core.quotepath", "false"),
                         ("diff.context", "9"), ("diff.renames", "false")]:
        git(repo, "config", clave, valor)
    monkeypatch.setenv("GIT_DIFF_OPTS", "--unified=9")
    assert gitctx.diff_bytes(base, head, repo).decode("utf-8") == limpio


ESCRIBE_SU_CWD = """import os
import sys
from pathlib import Path
Path(sys.argv[1]).write_text(os.getcwd(), encoding="utf-8")
"""


def test_each_attempt_runs_from_a_private_directory_that_is_gone_after(tmp_path, monkeypatch):
    import tempfile

    temporal = tmp_path / "temporal"
    temporal.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(temporal))
    revisor = entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_SU_CWD))
    cwds = []
    for n in range(2):
        informe = tmp_path / f"informe-{n}.md"
        assert run_reviewer(revisor, "paquete", informe, 30)["outcome"] == "ok"
        cwds.append(Path(informe.read_text(encoding="utf-8")).resolve())
    assert cwds[0] != cwds[1]
    for cwd in cwds:
        assert cwd.parent == temporal.resolve() and cwd.name.startswith("disensor-reviewer-")
        assert not cwd.exists()


def test_a_package_with_a_nul_never_travels_as_an_argument(tmp_path):
    informe = tmp_path / "informe.md"
    con_nul = entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN) + ["{pack}"])
    r = run_reviewer(con_nul, "antes" + chr(0) + "despues", informe, 30)
    assert r["outcome"] == "not_runnable" and "standard input" in r["detail"]
    assert not informe.exists()


COPIA_EL_PAQUETE = """import sys
from pathlib import Path
Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())
"""


def _tapa_a_py(repo: Path) -> None:
    (repo / ".gitattributes").write_text("a.py -diff\n", encoding="utf-8")
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "logo.png").write_bytes(b"PNG" + bytes([0]) + b"imagen" * 50)
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "tapa a.py")
    git(repo, "remote", "add", "origin", "https://github.com/mio/repo.git")


def _copiador(tmp_path: Path) -> dict:
    return {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", COPIA_EL_PAQUETE), stdin="pack"),
        egress="local",
    )]}


def test_an_agentic_reviewer_gets_the_diff_when_attributes_hide_text(repo: Path, monkeypatch, tmp_path):
    from disensor import gitctx

    if gitctx.git_version(repo) < gitctx.ATTRIBUTES_IGNORED_SINCE:
        pytest.skip("ignoring the repository's attributes needs git 2.41")
    _tapa_a_py(repo)
    assert correr(repo, _copiador(tmp_path), monkeypatch, tmp_path) == OK

    paquete = (tmp_path / "informe.md").read_text(encoding="utf-8")
    assert "## The diff under review" in paquete and "+x = 2" in paquete
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["hashes"]["material_hash"].startswith("sha256:")
    assert r["observed"]["binary_files"] == [{
        "status": "A", "old_path": None, "new_path": "logo.png",
        "old_oid": None, "new_oid": git(repo, "rev-parse", "HEAD:logo.png"), "binary_content": True,
    }]


def test_a_round_with_a_git_that_cannot_ignore_the_attributes_runs_no_one(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    from disensor import gitctx

    _tapa_a_py(repo)
    monkeypatch.setattr(gitctx, "git_version", lambda cwd: (2, 39))
    assert correr(repo, _copiador(tmp_path), monkeypatch, tmp_path) == ronda.ERROR
    assert "2.41 or later" in capsys.readouterr().err
    assert not (tmp_path / "informe.md").exists()


PLAN_DEL_PR = Path(__file__).resolve().parents[1] / "spec" / "examples" / "example_1_plan_gate.json"


def _con_plan(repo: Path, *, roto: bool = False) -> dict:
    plan = json.loads(PLAN_DEL_PR.read_text(encoding="utf-8"))
    evento = plan["event"]["event_id"]
    (repo / ".residue").mkdir(exist_ok=True)
    (repo / ".residue" / f"{evento}.json").write_text(json.dumps(plan), encoding="utf-8")
    if roto:
        (repo / ".residue" / "1a2b3c4d-0000-4000-8000-000000000000.json").write_text("{", encoding="utf-8")
    (repo / "b.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "plan y codigo")
    return plan


def test_a_diff_round_delivers_the_commitments_of_the_plans_of_the_pull_request(
    repo: Path, monkeypatch, tmp_path, capsys,
):
    from disensor.commitments import commitments_of
    from disensor.pack import canonical_pack_hash

    plan = _con_plan(repo)
    evento = plan["event"]["event_id"]
    esperados, _ = commitments_of(plan, f".residue/{evento}.json")
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)), egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["observed"]["commitments"] == [c.anchor() for c in esperados]
    assert [c["finding"] for c in r["observed"]["commitments"]] == ["h1", "h2", "h3", "h4"]
    assert r["hashes"]["pack_hash"] == canonical_pack_hash(
        "diff", repository=r["repository"], base=r["anchors"]["merge_base_oid"],
        head=r["anchors"]["head_oid"], commitments=tuple(esperados),
    )
    assert "4 commitment(s) of the plans of this pull request reach the reviewer" in capsys.readouterr().err


def test_a_candidate_that_does_not_read_is_said_and_the_round_goes_on(repo: Path, monkeypatch, tmp_path, capsys):
    _con_plan(repo, roto=True)
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)), egress="local",
    )]}
    assert correr(repo, registro, monkeypatch, tmp_path) == OK
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert len(r["observed"]["commitments"]) == 4
    assert r["observed"]["commitment_diagnostics"] == [{
        "path": ".residue/1a2b3c4d-0000-4000-8000-000000000000.json", "reason": "unreadable",
        "detail": "not a JSON document at the reviewed head",
    }]
    assert "its commitments do not reach the reviewer" in capsys.readouterr().err


def test_commitments_count_against_the_limit_of_a_reviewer_that_reads_the_range(
    repo: Path, monkeypatch, tmp_path,
):
    registro = {"reviewers": [dict(
        entrada("falso", "openai", revisor_falso(tmp_path, "falso", ESCRIBE_Y_SALE_BIEN)),
        egress="local", max_inline_bytes=4000,
    )]}
    (repo / "c.py").write_text("z = 3\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "sin plan")
    assert correr(repo, registro, monkeypatch, tmp_path) == OK, "sin compromisos no se mide nada nuevo"

    (tmp_path / "resultado.json").unlink()
    (tmp_path / "informe.md").unlink()
    _con_plan(repo)
    assert correr(repo, registro, monkeypatch, tmp_path) != OK
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert r["observed"]["attempts"][0]["outcome"] == "material_too_large"
