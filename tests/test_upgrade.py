"""`disensor init --upgrade`: llevar el procedimiento nuevo sin pisar lo ajeno.

`init` conserva byte por byte lo que ya existe, y esa promesa está bien. Pero
significa que actualizar el paquete no cambia nada de lo que el agente lee: un
repositorio inicializado con una versión anterior se queda con su
procedimiento para siempre y nunca invoca lo nuevo. El upgrade migra solo lo
que sigue siendo idéntico a algo que una versión conocida escribió, y ante
cualquier divergencia no toca nada, porque ahí adentro puede haber una línea
que el usuario escribió.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from disensor import __version__
from disensor.cli import build_parser
from disensor.guide import guide_text
from disensor.init import (
    BLOCK_VERSION,
    CLAUDE_HEADING,
    GLOBAL_GUARD,
    KNOWN_BLOCKS,
    RUNBOOK,
    SKILL_FRONTMATTER,
    UPGRADE_CONFLICT,
    _block_hash,
)
from disensor.pin import PinError

# Lo que escribia init con la marca v0.9, exacto, sacado de los tags: la seccion
# de 0.9.0 y 0.9.1, la de 0.9.2 a 0.10.0 y la skill de 0.9.0 a 0.10.0.
BLOQUES = Path(__file__).resolve().parent / "bloques"

# La seccion que escribia la version anterior, EXACTA. El reconocimiento es
# por hash del bloque entero, asi que una version abreviada no serviria: el
# test estaria probando otra cosa que la que el upgrade va a encontrar.
CLAUDE_0_7 = """## disensor: residue declaration at event close

Before closing a plan, a diff or an architecture decision, run the round and
then declare it:

1. `disensor prompt --gate <plan|diff|architecture>` prints the adversarial
   brief. Hand it, with the material under review, to a reviewer from ANOTHER
   model family (Codex, Gemini, whatever is at hand: a free tier is enough). Same family as the
   generator does not count, and rule R4 rejects the declaration if you try.
2. Verify every finding against the actual code before accepting it. The
   reviewer is decorrelated, not right.
3. `disensor new --gate <plan|diff|architecture> --level <A|B|C>` creates the
   template under `.residue/`. Its `prompt_hash` is
   `disensor prompt --gate <plan|diff|architecture> --hash`.
4. Fill it following the disensor skill (`.claude/skills/disensor/SKILL.md`;
   the same guide is available as `disensor guide`). Do not invent findings
   or states: the artifact declares what happened, not what should have
   happened.
5. Run `disensor validate` on the file until it prints VALID; the CI gate
   rejects exactly the same.
6. The artifact goes in its own commit (`docs(residue): declare event
   <short-id>`), never mixed with code.
"""


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    def offline(version, runner=None):
        raise PinError("offline test environment.")

    monkeypatch.setattr("disensor.init.resolve_tag_commit", offline)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def correr(repo: Path, monkeypatch, *extra: str) -> int:
    monkeypatch.chdir(repo)
    args = build_parser().parse_args(["init", *extra])
    return args.func(args)


def instalacion_vieja(repo: Path) -> None:
    """Un repositorio como lo dejaba la version anterior."""
    (repo / "CLAUDE.md").write_text(
        "# Mi proyecto\n\nReglas de la casa.\n\n" + CLAUDE_0_7, encoding="utf-8"
    )
    skill = repo / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(SKILL_FRONTMATTER + guide_text(), encoding="utf-8")


def test_an_old_installation_is_migrated(repo: Path, monkeypatch, capsys):
    instalacion_vieja(repo)
    assert correr(repo, monkeypatch, "--upgrade") == 0
    claude = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert "disensor round" in claude
    assert f"disensor:block v{BLOCK_VERSION}" in claude
    skill = (repo / ".claude" / "skills" / "disensor" / "SKILL.md").read_text(encoding="utf-8")
    assert "exit code" in skill, "la skill tiene que ser el runbook, no el formulario"
    assert "upgraded" in capsys.readouterr().out


def test_what_the_user_wrote_around_the_block_survives(repo: Path, monkeypatch):
    instalacion_vieja(repo)
    correr(repo, monkeypatch, "--upgrade")
    claude = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# Mi proyecto"), "lo de arriba de la seccion es del usuario"
    assert "Reglas de la casa." in claude


def test_an_edited_block_is_left_alone(repo: Path, monkeypatch, capsys):
    """Ante la duda, no se toca. Adentro puede haber algo que el usuario escribió,
    y pisarlo por migrar seria exactamente lo que init promete no hacer."""
    instalacion_vieja(repo)
    ruta = repo / "CLAUDE.md"
    ruta.write_text(
        ruta.read_text(encoding="utf-8").replace(
            "2. Verify every finding", "2. OJO: aca agregamos lo nuestro. Verify every finding"
        ),
        encoding="utf-8",
    )
    antes = ruta.read_text(encoding="utf-8")
    code = correr(repo, monkeypatch, "--upgrade")
    assert code == UPGRADE_CONFLICT
    assert ruta.read_text(encoding="utf-8") == antes, "no se toca lo que no se reconoce"
    salida = capsys.readouterr().out
    assert "CONFLICT" in salida and "Nothing was touched" in salida


def test_running_it_twice_is_a_no_op(repo: Path, monkeypatch, capsys):
    instalacion_vieja(repo)
    correr(repo, monkeypatch, "--upgrade")
    despues = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    capsys.readouterr()
    assert correr(repo, monkeypatch, "--upgrade") == 0
    assert (repo / "CLAUDE.md").read_text(encoding="utf-8") == despues
    assert "current" in capsys.readouterr().out


def test_show_prints_the_new_text_without_touching_anything(repo: Path, monkeypatch, capsys):
    """El conflicto tiene salida: se puede ver que iba a escribirse y resolverlo a mano."""
    instalacion_vieja(repo)
    antes = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade", "--show") == 0
    salida = capsys.readouterr().out
    assert "disensor round" in salida and "exit code" in salida
    assert (repo / "CLAUDE.md").read_text(encoding="utf-8") == antes


def test_a_repository_without_disensor_is_reported_not_created(repo: Path, monkeypatch, capsys):
    assert correr(repo, monkeypatch, "--upgrade") == 0
    assert not (repo / "CLAUDE.md").exists()
    assert "absent" in capsys.readouterr().out


def test_the_pinned_gate_is_warned_about_when_it_is_older(repo: Path, monkeypatch, capsys):
    """Un CLI que emite un esquema nuevo contra una Action vieja produce una
    declaracion que el propio CI rechaza, y la persona se entera al final."""
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("jobs:\n  gate:\n    steps:\n      - uses: NicolasRocchia/disensor@v0.7.0\n",
                  encoding="utf-8")
    correr(repo, monkeypatch, "--upgrade")
    salida = capsys.readouterr().out
    assert "WARNING" in salida and "disensor pin" in salida


PINNED_SHA = "693f9f5b" + "0" * 32
WORKFLOW_REL = str(Path(".github") / "workflows" / "disensor.yml")


def test_a_workflow_left_on_the_current_tag_is_pinned_once_there_is_network(repo: Path, monkeypatch, capsys):
    """init sin red deja el workflow en el tag de esta version. --upgrade lo
    encontraba, informaba `current` y volvia sin resolver el SHA, asi que la
    instalacion seguia en el tag con red disponible y sin el aviso que manda
    a `disensor pin` (#121). Un tag se puede mover; el README exige el SHA.
    """
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    en_tag = f"jobs:\n  gate:\n    steps:\n      - uses: NicolasRocchia/disensor@v{__version__}\n"
    wf.write_bytes(en_tag.encode("utf-8"))

    # Sin red (la fixture): queda en el tag, y el aviso lo dice y manda a pin.
    assert correr(repo, monkeypatch, "--upgrade") == 0
    salida = capsys.readouterr().out
    assert f"WARNING {WORKFLOW_REL}: still on tag v{__version__}" in salida
    assert "disensor pin" in salida and f"current {WORKFLOW_REL}" not in salida
    assert wf.read_bytes().decode("utf-8") == en_tag

    # Con red: se fija al commit del tag, como lo habria hecho init.
    monkeypatch.setattr("disensor.init.resolve_tag_commit", lambda v, runner=None: PINNED_SHA)
    assert correr(repo, monkeypatch, "--upgrade") == 0
    salida = capsys.readouterr().out
    assert f"upgraded {WORKFLOW_REL} (pinned to {PINNED_SHA}, the commit of tag v{__version__})" in salida
    texto = wf.read_bytes().decode("utf-8")
    assert f"NicolasRocchia/disensor@{PINNED_SHA}  # v{__version__}" in texto
    assert f"@v{__version__}\n" not in texto

    # Y ya pineado, la siguiente corrida lo dice sin tocarlo.
    assert correr(repo, monkeypatch, "--upgrade") == 0
    assert f"current {WORKFLOW_REL} (pinned to {PINNED_SHA}" in capsys.readouterr().out
    assert wf.read_bytes().decode("utf-8") == texto


def test_a_workflow_already_pinned_to_the_current_version_is_not_called_older_offline(repo: Path, monkeypatch, capsys):
    """Sin red, todo lo que no estuviera literalmente en el tag tomaba la rama del
    gate mas viejo que el CLI: un workflow pineado al commit de esta misma version,
    que es el estado final que init y pin producen, recibia el aviso de que el gate
    iba a rechazar el esquema (ronda 1 de #121). Pero el comentario de la version
    lo edita cualquiera y un SHA copiado a mano puede estar mal, asi que sin red
    tampoco se puede decir `current`: se avisa que esta sin verificar y se manda a
    pin (ronda 2 de #121). Un SHA con el comentario de otra version sigue siendo el
    gate viejo."""
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    pineado = f"jobs:\n  gate:\n    steps:\n      - uses: NicolasRocchia/disensor@{PINNED_SHA}  # v{__version__}\n"
    wf.write_bytes(pineado.encode("utf-8"))
    assert correr(repo, monkeypatch, "--upgrade") == 0  # la fixture deja la resolucion sin red
    salida = capsys.readouterr().out
    assert f"WARNING {WORKFLOW_REL}" in salida and "disensor pin" in salida
    assert "nothing offline confirms" in salida
    assert "older than this CLI" not in salida and "current" not in salida
    assert wf.read_bytes().decode("utf-8") == pineado
    # Un SHA inventado con el comentario de esta version recibe el mismo aviso: el
    # comentario no prueba nada, y la salida no puede decir que el gate esta al dia.
    wf.write_bytes(pineado.replace(PINNED_SHA, "0" * 40).encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    salida = capsys.readouterr().out
    assert "WARNING" in salida and "disensor pin" in salida and "current" not in salida
    # Y con el comentario de otra version, el aviso sigue siendo el del gate viejo.
    wf.write_bytes(pineado.replace(f"# v{__version__}", "# v0.7.0").encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    assert "older than this CLI" in capsys.readouterr().out


def test_upgrade_with_only_skill_leaves_claude_md_untouched(repo: Path, monkeypatch, capsys):
    """El camino de migracion es el que usa quien ya tenia una instalacion vieja.

    Si ahi se toca CLAUDE.md, la bandera no cumple justo donde hace falta: el
    repositorio que migra para operar con un agente que no es Claude Code.
    """
    instalacion_vieja(repo)
    antes = (repo / "CLAUDE.md").read_bytes()
    correr(repo, monkeypatch, "--upgrade", "--only-skill", "--no-workflow")
    assert (repo / "CLAUDE.md").read_bytes() == antes
    assert "skipped CLAUDE.md" in capsys.readouterr().out


@pytest.fixture
def home(monkeypatch, tmp_path_factory) -> Path:
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # Path.home() en Windows
    return home


def instalacion_global_013(home: Path) -> tuple[Path, Path]:
    """El home como lo dejaba `init --claude-global` de 0.13.0 a 0.14.0."""
    bloque = (BLOQUES / "claude-0.13.txt").read_bytes().decode("utf-8")
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_bytes(("# Mis reglas\n\nLo mio.\n\n" + GLOBAL_GUARD + bloque).encode("utf-8"))
    skill = home / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes((BLOQUES / "skill-0.13.txt").read_bytes())
    return claude, skill


def test_upgrade_with_claude_global_upgrades_the_installation_in_the_home(repo: Path, home: Path, monkeypatch, capsys):
    """`upgrade` no leia --claude-global: actualizaba el repositorio, que quien
    instalo en global no usa, y el home quedaba con el texto viejo detras de
    una salida normal (#202)."""
    claude, skill = instalacion_global_013(home)
    assert correr(repo, monkeypatch, "--upgrade", "--claude-global", "--no-workflow") == 0
    salida = capsys.readouterr().out
    assert f"upgraded ~/.claude/CLAUDE.md (global) (v0.13 -> v{BLOCK_VERSION})" in salida
    assert f"upgraded ~/.claude/skills/disensor/SKILL.md (global) (runbook v0.13 -> runbook v{BLOCK_VERSION})" in salida
    texto = claude.read_bytes().decode("utf-8")
    assert texto.startswith("# Mis reglas\n\nLo mio.\n\n" + GLOBAL_GUARD + CLAUDE_HEADING), \
        "lo ajeno y la guarda global quedan como estaban, antes del bloque"
    assert texto.count(GLOBAL_GUARD) == 1 and f"disensor:block v{BLOCK_VERSION}" in texto
    assert skill.read_bytes().decode("utf-8") == SKILL_FRONTMATTER + RUNBOOK
    assert not (repo / "CLAUDE.md").exists() and not (repo / ".claude").exists(), \
        "como en init, --claude-global escribe en el home en vez de en el repositorio"
    assert correr(repo, monkeypatch, "--upgrade", "--claude-global", "--no-workflow") == 0
    assert "upgraded" not in capsys.readouterr().out, "la segunda corrida no tiene nada que hacer"


def test_upgrade_with_claude_global_leaves_the_section_of_the_repository_alone(repo: Path, home: Path, monkeypatch):
    instalacion_global_013(home)
    instalacion_vieja(repo)
    antes = (repo / "CLAUDE.md").read_bytes()
    skill_antes = (repo / ".claude" / "skills" / "disensor" / "SKILL.md").read_bytes()
    assert correr(repo, monkeypatch, "--upgrade", "--claude-global", "--no-workflow") == 0
    assert (repo / "CLAUDE.md").read_bytes() == antes
    assert (repo / ".claude" / "skills" / "disensor" / "SKILL.md").read_bytes() == skill_antes


def test_upgrade_without_claude_global_leaves_the_home_alone(repo: Path, home: Path, monkeypatch):
    claude, skill = instalacion_global_013(home)
    antes, skill_antes = claude.read_bytes(), skill.read_bytes()
    instalacion_vieja(repo)
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    assert (claude.read_bytes(), skill.read_bytes()) == (antes, skill_antes)


def test_an_edited_global_block_is_left_alone(repo: Path, home: Path, monkeypatch, capsys):
    claude, skill = instalacion_global_013(home)
    claude.write_bytes(claude.read_bytes().replace(b"disensor round", b"disensor round (ojo)", 1))
    skill.write_bytes(skill.read_bytes() + b"\nUna linea mia.\n")
    antes, skill_antes = claude.read_bytes(), skill.read_bytes()
    assert correr(repo, monkeypatch, "--upgrade", "--claude-global", "--no-workflow") == UPGRADE_CONFLICT
    salida = capsys.readouterr().out
    assert "CONFLICT ~/.claude/CLAUDE.md (global)" in salida
    assert "CONFLICT ~/.claude/skills/disensor/SKILL.md (global)" in salida
    assert (claude.read_bytes(), skill.read_bytes()) == (antes, skill_antes)


def test_a_rejected_invocation_writes_nothing(tmp_path, monkeypatch, capsys):
    """Un comando rechazado por contradictorio no puede dejar estado.

    La validacion estaba despues de escribir el config: quien trata el exit 1
    como 'no hizo nada' se encontraba con un archivo versionado nuevo.
    """
    limpio = tmp_path / "limpio"
    limpio.mkdir()
    monkeypatch.chdir(limpio)
    args = build_parser().parse_args(["init", "--claude-global", "--only-skill", "--no-workflow"])
    assert args.func(args) == 1
    assert list(limpio.iterdir()) == [], "una invocacion rechazada dejo archivos"
    assert "Pick one" in capsys.readouterr().out


def instalacion_vieja_en_bytes(repo: Path, fin: bytes) -> None:
    """La misma instalacion, escrita en bytes y con el final de linea pedido."""
    def con(texto: str) -> bytes:
        return texto.encode("utf-8").replace(b"\n", fin)

    (repo / "CLAUDE.md").write_bytes(con("# Mi proyecto\n\nReglas de la casa.\n\n" + CLAUDE_0_7))
    skill = repo / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(con(SKILL_FRONTMATTER + guide_text()))


REESCRITOS = ("CLAUDE.md", ".claude/skills/disensor/SKILL.md")


def test_upgrade_leaves_lf_files_in_lf(repo: Path, monkeypatch):
    """`_upgrade_claude` y `_upgrade_skill` reescribian con write_text: en Windows,
    CLAUDE.md y la skill volvian en CRLF en cada actualizacion (#82).

    Solo muerde en Windows: en Linux, donde corre el CI, el modo texto no traduce.
    """
    instalacion_vieja_en_bytes(repo, b"\n")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    for ruta in REESCRITOS:
        datos = (repo / ruta).read_bytes()
        assert f"disensor:block v{BLOCK_VERSION}".encode("utf-8") in datos, "no se actualizo"
        assert b"\r" not in datos, f"{ruta} salio con retornos de carro"
    assert (repo / "CLAUDE.md").read_bytes().startswith(b"# Mi proyecto\n\nReglas de la casa.\n")


def test_upgrade_leaves_crlf_files_in_crlf(repo: Path, monkeypatch):
    """Muerde en cualquier sistema: el modo texto leia CRLF como LF y, en Linux,
    reescribia el archivo entero en LF."""
    import re

    instalacion_vieja_en_bytes(repo, b"\r\n")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    for ruta in REESCRITOS:
        datos = (repo / ruta).read_bytes()
        assert f"disensor:block v{BLOCK_VERSION}".encode("utf-8") in datos, "no se actualizo"
        assert re.search(rb"(?<!\r)\n", datos) is None, f"{ruta}: un salto sin su retorno de carro"
    assert (repo / "CLAUDE.md").read_bytes().startswith(b"# Mi proyecto\r\n\r\nReglas de la casa.\r\n")


def instalacion_09(repo: Path, seccion: str) -> Path:
    """Un repositorio como lo dejaba init con la marca v0.9."""
    bloque = (BLOQUES / seccion).read_bytes().decode("utf-8")
    (repo / "CLAUDE.md").write_bytes(("# Mi proyecto\n\nReglas de la casa.\n\n" + bloque).encode("utf-8"))
    skill = repo / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes((BLOQUES / "skill-0.9.txt").read_bytes())
    return skill


@pytest.mark.parametrize("seccion", ["claude-0.9.0.txt", "claude-0.9.2.txt"])
def test_a_0_9_installation_is_upgraded(seccion, repo: Path, monkeypatch, capsys):
    """El runbook y la seccion dicen ahora quien da el consentimiento de envio
    (#84), y eso tiene que llegar a las instalaciones que ya existen.

    La marca no alcanza para reconocer el bloque: la seccion cambio en la 0.9.2
    sin que la marca dejara de decir v0.9, y hasta esta version una instalacion
    de 0.9.0 se reportaba "current" con el texto viejo. Se reconocen por hash.
    """
    for texto, tipo in (((BLOQUES / seccion).read_bytes(), "claude"),
                        ((BLOQUES / "skill-0.9.txt").read_bytes(), "skill")):
        assert _block_hash(texto.decode("utf-8")) in KNOWN_BLOCKS[tipo]
    skill = instalacion_09(repo, seccion)
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    salida = capsys.readouterr().out
    assert f"upgraded CLAUDE.md (v0.9 -> v{BLOCK_VERSION})" in salida
    assert f"(runbook v0.9 -> runbook v{BLOCK_VERSION})" in salida
    claude = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# Mi proyecto\n\nReglas de la casa.\n\n")
    assert f"disensor:block v{BLOCK_VERSION}" in claude and "reviewer consent" in claude
    assert skill.read_text(encoding="utf-8") == SKILL_FRONTMATTER + RUNBOOK
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    assert "upgraded" not in capsys.readouterr().out, "la segunda corrida no tiene nada que hacer"


@pytest.mark.parametrize("cual", ["seccion", "skill"])
def test_an_edited_0_9_block_is_left_alone(cual, repo: Path, monkeypatch, capsys):
    """Con la marca v0.9 y una linea del usuario adentro, no se reconoce y no se toca."""
    skill = instalacion_09(repo, "claude-0.9.2.txt")
    ruta, marca = (repo / "CLAUDE.md", b"Two rules") if cual == "seccion" else (skill, b"Never paste")
    original = ruta.read_bytes()
    assert marca in original
    ruta.write_bytes(original.replace(marca, b"OJO, lo nuestro. " + marca, 1))
    antes = ruta.read_bytes()
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == UPGRADE_CONFLICT
    assert ruta.read_bytes() == antes
    assert "CONFLICT" in capsys.readouterr().out


def instalacion_011(repo: Path, skill_de: str) -> Path:
    """Un repositorio como lo dejaba init de 0.11.0 a 0.12.1, con la marca v0.11.

    La seccion de CLAUDE.md fue una sola en ese tramo; la skill tuvo dos textos
    con la misma marca, el de 0.11.0 y el de 0.12.0 a 0.12.1.
    """
    bloque = (BLOQUES / "claude-0.11.txt").read_bytes().decode("utf-8")
    (repo / "CLAUDE.md").write_bytes(("# Mi proyecto\n\nReglas de la casa.\n\n" + bloque).encode("utf-8"))
    skill = repo / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes((BLOQUES / skill_de).read_bytes())
    return skill


@pytest.mark.parametrize("skill_de", ["skill-0.11.0.txt", "skill-0.12.0.txt"])
def test_a_0_11_installation_is_upgraded(skill_de, repo: Path, monkeypatch, capsys):
    """El runbook pide ahora el cronometro del ciclo (#114), y eso tiene que
    llegar a las instalaciones que escribieron de 0.11.0 a 0.12.1, cuya marca
    dice v0.11. Se reconocen por hash, como las de 0.9, y hay dos skills con
    esa marca: la 0.12.0 sumo el parrafo de reviewer_seconds sin cambiarla.
    La primera version de esta prueba instalaba solo la segunda y decia cubrir
    el tramo entero; lo cazo la ronda adversarial del cambio.
    """
    for nombre, tipo in (("claude-0.11.txt", "claude"), (skill_de, "skill")):
        assert _block_hash((BLOQUES / nombre).read_bytes().decode("utf-8")) in KNOWN_BLOCKS[tipo]
    skill = instalacion_011(repo, skill_de)
    assert "Note the clock" not in skill.read_text(encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    salida = capsys.readouterr().out
    assert f"upgraded CLAUDE.md (v0.11 -> v{BLOCK_VERSION})" in salida
    assert f"(runbook v0.11 -> runbook v{BLOCK_VERSION})" in salida
    claude = (repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# Mi proyecto\n\nReglas de la casa.\n\n")
    assert f"disensor:block v{BLOCK_VERSION}" in claude
    assert skill.read_text(encoding="utf-8") == SKILL_FRONTMATTER + RUNBOOK
    assert "Note the clock" in skill.read_text(encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    assert "upgraded" not in capsys.readouterr().out, "la segunda corrida no tiene nada que hacer"


def test_a_0_13_installation_is_upgraded(repo: Path, monkeypatch, capsys):
    """El runbook pide ahora --generator-model (#79) y dice que hacer con la
    procedencia del consentimiento que la ronda imprime (#84), y eso tiene que
    llegar a las instalaciones que escribieron 0.13.0 y 0.14.0, cuya marca dice
    v0.13. En ese tramo hubo un solo texto de cada bloque: init.py no cambio
    entre los dos tags, y los dos estan en tests/bloques/ tal como salieron.
    """
    for nombre, tipo in (("claude-0.13.txt", "claude"), ("skill-0.13.txt", "skill")):
        assert _block_hash((BLOQUES / nombre).read_bytes().decode("utf-8")) in KNOWN_BLOCKS[tipo]
    bloque = (BLOQUES / "claude-0.13.txt").read_bytes().decode("utf-8")
    (repo / "CLAUDE.md").write_bytes(("# Mi proyecto\n\nReglas de la casa.\n\n" + bloque).encode("utf-8"))
    skill = repo / ".claude" / "skills" / "disensor" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes((BLOQUES / "skill-0.13.txt").read_bytes())
    assert "--generator-model" not in skill.read_text(encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    salida = capsys.readouterr().out
    assert f"upgraded CLAUDE.md (v0.13 -> v{BLOCK_VERSION})" in salida
    assert f"(runbook v0.13 -> runbook v{BLOCK_VERSION})" in salida
    assert skill.read_text(encoding="utf-8") == SKILL_FRONTMATTER + RUNBOOK
    assert "--generator-model" in skill.read_text(encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade", "--no-workflow") == 0
    assert "upgraded" not in capsys.readouterr().out, "la segunda corrida no tiene nada que hacer"


def test_upgrade_adds_the_gitignore_entry_once(repo: Path, monkeypatch, capsys):
    """Una instalacion anterior no ignoraba el informe; el upgrade agrega la
    linea y la segunda corrida la deja como esta."""
    instalacion_vieja(repo)
    (repo / ".gitignore").write_text("dist/\n", encoding="utf-8")
    assert correr(repo, monkeypatch, "--upgrade") == 0
    assert "updated .gitignore (informe-residuo.html)" in capsys.readouterr().out
    assert correr(repo, monkeypatch, "--upgrade") == 0
    assert "kept    .gitignore" in capsys.readouterr().out
    assert (repo / ".gitignore").read_text(encoding="utf-8").count("informe-residuo.html") == 1


GATE_STEPS = "jobs:\n  gate:\n    steps:\n      - uses: NicolasRocchia/disensor@v0.15.0\n"
FOUR_TYPES = "on:\n  pull_request:\n    types: [opened, synchronize, reopened, edited]\n"


@pytest.mark.parametrize("trigger", [
    "on:\n  pull_request:\n",
    "on: pull_request\n",
    "on:\n  pull_request:\n    types: [opened, synchronize, reopened]\n# edited\n",
    "on:\n  pull_request:\n    types: [edited]\n",
    "on:\n  pull_request: {types: [opened, synchronize, reopened, edited]}\n",
    "on:\n  pull_request_target:\n    types: [opened, synchronize, reopened, edited]\n  pull_request:\n",
])
def test_upgrade_warns_when_the_gate_would_not_run_again_on_a_base_change(
        repo: Path, monkeypatch, capsys, trigger):
    """Sin `edited`, cambiar la base del PR no vuelve a correr el gate y el check
    queda verde desde la base vieja. La palabra en un comentario o una lista
    que reemplaza los defaults sin `synchronize` no cuentan, y lo que no se sabe
    leer tampoco. Se avisa sin reescribir: el archivo puede tener jobs ajenos."""
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    wf.write_bytes((trigger + GATE_STEPS).encode("utf-8"))
    assert correr(repo, monkeypatch, "--upgrade") == 0
    salida = capsys.readouterr().out
    assert f"WARNING {WORKFLOW_REL}: the gate does not run again when the base" in salida
    assert "types: [opened, synchronize, reopened, edited]" in salida
    assert wf.read_bytes().decode("utf-8") == trigger + GATE_STEPS


@pytest.mark.parametrize("trigger", [
    FOUR_TYPES,
    FOUR_TYPES.replace("\n", "\r\n"),
    "on:\n  push:\n  pull_request:\n    types:\n      - opened\n      - 'synchronize'\n"
    "      - reopened\n      - edited\n    branches: [main]\n",
])
def test_upgrade_says_nothing_about_a_trigger_that_already_runs_on_a_base_change(
        repo: Path, monkeypatch, capsys, trigger):
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    wf.write_bytes((trigger + GATE_STEPS).encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    assert "does not run again" not in capsys.readouterr().out


def test_the_trigger_warning_does_not_depend_on_the_pin(repo: Path, monkeypatch, capsys):
    """El pin vuelve temprano sin red, sin referencias y ya al dia; el aviso del
    disparador tiene que salir en los tres casos."""
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    pineado = f"on:\n  pull_request:\njobs:\n  gate:\n    steps:\n      - uses: NicolasRocchia/disensor@{PINNED_SHA}  # v{__version__}\n"
    wf.write_bytes(pineado.encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    assert "does not run again" in capsys.readouterr().out
    monkeypatch.setattr("disensor.init.resolve_tag_commit", lambda v, runner=None: PINNED_SHA)
    correr(repo, monkeypatch, "--upgrade")
    salida = capsys.readouterr().out
    assert f"current {WORKFLOW_REL} (pinned to {PINNED_SHA}" in salida and "does not run again" in salida
    wf.write_bytes(b"on:\n  pull_request:\njobs:\n  test:\n    steps:\n      - run: pytest\n")
    correr(repo, monkeypatch, "--upgrade")
    assert "does not run again" in capsys.readouterr().out


def test_init_warns_about_the_trigger_of_a_workflow_it_keeps(repo: Path, monkeypatch, capsys):
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    wf.write_bytes(("on:\n  pull_request:\n" + GATE_STEPS).encode("utf-8"))
    correr(repo, monkeypatch, "--no-claude")
    salida = capsys.readouterr().out
    assert f"kept    {WORKFLOW_REL} (already exists)" in salida
    assert f"WARNING {WORKFLOW_REL}: the gate does not run again" in salida


def test_the_workflow_init_writes_runs_again_on_a_base_change():
    from disensor.init import WORKFLOW, _gate_job_may_not_count, _reruns_on_base_change

    assert _reruns_on_base_change(WORKFLOW)
    assert not _gate_job_may_not_count(WORKFLOW)
    assert "group: disensor-gate-${{ github.event.pull_request.number }}" in WORKFLOW


GATE_JOB = "jobs:\n  gate:\n    runs-on: ubuntu-latest\n    steps:\n"


@pytest.mark.parametrize("job", [
    GATE_JOB.replace("    runs-on", "    if: github.event.action != 'edited'\n    runs-on")
    + "      - uses: NicolasRocchia/disensor@v0.15.0\n",
    GATE_JOB + "      - if: github.event.action != 'edited'\n        uses: NicolasRocchia/disensor@v0.15.0\n",
    GATE_JOB.replace("    runs-on", "    needs: [lint]\n    runs-on") + "      - uses: NicolasRocchia/disensor@v0.15.0\n",
    GATE_JOB + "      - uses: NicolasRocchia/disensor@v0.15.0\n        continue-on-error: true\n",
])
def test_upgrade_warns_when_the_check_of_the_gate_job_may_not_mean_it_ran_and_passed(
        repo: Path, monkeypatch, capsys, job):
    """Con los cuatro `types`, un `if:` en el job o en el paso todavia saltea el
    gate en un `edited`, y salteado cuenta como aprobado; lo mismo un `needs:`
    cuyo job falla, y `continue-on-error` deja en verde un gate que fallo."""
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    wf.write_bytes((FOUR_TYPES + job).encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    salida = capsys.readouterr().out
    assert f"WARNING {WORKFLOW_REL}: the job that runs the gate has an `if:`" in salida
    assert "does not run again" not in salida


def test_a_condition_on_another_job_does_not_warn(repo: Path, monkeypatch, capsys):
    wf = repo / ".github" / "workflows" / "disensor.yml"
    wf.parent.mkdir(parents=True)
    otro = "  lint:\n    if: always()\n    runs-on: ubuntu-latest\n    steps:\n      - run: ruff check\n"
    wf.write_bytes((FOUR_TYPES + GATE_JOB + "      - uses: NicolasRocchia/disensor@v0.15.0\n" + otro).encode("utf-8"))
    correr(repo, monkeypatch, "--upgrade")
    assert "the job that runs the gate" not in capsys.readouterr().out
