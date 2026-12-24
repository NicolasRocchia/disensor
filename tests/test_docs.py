"""The documented Action version has to be the version being shipped.

Between 0.2.0 and 0.3.0 the README kept pointing at `@v0.2.0` while `init` wrote
`@v0.3.0`, so anyone following the documentation ran a different gate than the
one the tool installs. That is cheap to catch and expensive to notice by hand.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from disensor import __version__

ROOT = Path(__file__).resolve().parents[1]
# Todo documento que publique el pin de la Action tiene que publicar el mismo.
# `README.es.md` entra acá desde que la documentación es bilingüe: si quedara
# afuera, el castellano se atrasaria en el pin sin que nada lo note, que es
# exactamente el fallo que este test existe para cazar.
#
# La guía NO entra: no documenta un pin ni deberia, y el test exige al menos uno
# por archivo.
DOCS = [
    ROOT / "README.md",
    ROOT / "README.es.md",
    ROOT / "docs" / "ejemplo-workflow.yml",
]

PIN = re.compile(r"NicolasRocchia/disensor@v([0-9]+\.[0-9]+\.[0-9]+)")


def test_documented_action_version_matches_the_package():
    for path in DOCS:
        pins = PIN.findall(path.read_text(encoding="utf-8"))
        assert pins, f"{path.name} documents no Action version"
        for pinned in pins:
            assert pinned == __version__, (
                f"{path.name} documents @v{pinned} while the package is {__version__}"
            )


def test_the_gitlab_example_installs_the_version_being_shipped():
    """Fuera de GitHub no hay Action que pinear: el ejemplo de GitLab fija el
    paquete por version exacta, y esa version tiene que ser la que se publica,
    igual que el pin de la Action en los otros documentos (#72)."""
    texto = (ROOT / "docs" / "ejemplo-gitlab-ci.yml").read_text(encoding="utf-8")
    versiones = re.findall(r"disensor==([0-9]+\.[0-9]+\.[0-9]+)", texto)
    assert versiones, "el ejemplo de GitLab no fija la version del paquete"
    assert set(versiones) == {__version__}, (
        f"el ejemplo de GitLab instala {versiones} y el paquete es {__version__}"
    )


NUL = chr(0)


def split_ls_files(output: str) -> list[str]:
    """Corta la salida de `git ls-files -z` por NUL.

    Separada del test para poder probarla con una salida armada. `git ls-files`
    sin `-z` separa por salto de linea y entrecomilla los nombres raros, y
    `.split()` ademas corta en los espacios: un archivo llamado `mi nota.md` se
    partia en dos rutas inexistentes, las dos se saltaban en silencio, y el
    archivo que si violaba la regla nunca se abria. El test pasaba justo cuando
    tenia que fallar.
    """
    return [name for name in output.split(NUL) if name]


def tracked_markdown() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return split_ls_files(out)


def test_a_name_with_spaces_stays_one_path():
    assert split_ls_files("README.md" + NUL + "docs/mi nota.md" + NUL) == [
        "README.md", "docs/mi nota.md",
    ]


EM_DASH = "\u2014"


def test_no_em_dashes_in_the_documents():
    """Regla editorial dura del proyecto: jamás guiones largos.

    Vivía en la cabeza de quien escribía y las rondas 0.4 a 0.6 metieron 38 sin
    que nadie los viera, tres de ellos en el README, que es la página de PyPI.
    Una regla que depende de recordarla no es una regla, es una intención: acá
    pasa al CI, la misma doctrina que el gate aplica a las declaraciones.

    `.residue/` queda afuera a propósito. Son declaraciones ya emitidas y la
    evidencia es de solo agregar (G8): corregirles el texto para satisfacer una
    regla de estilo sería reescribir un registro histórico, que es exactamente
    lo que la herramienta existe para impedir. Por la misma razón queda afuera
    `docs/notes/lectura-publica/corridas/`: son respuestas de otros modelos,
    guardadas tal cual para puntuarlas (#110), y sus guiones son dato, no estilo
    propio. La prosa de ese directorio que sí es nuestra (el README, los
    scripts) sigue adentro.
    """
    # -z y corte por NUL: `git ls-files` separa por salto de línea y entrecomilla
    # los nombres raros, y `.split()` además corta en los espacios. Un archivo
    # llamado `mi nota.md` se partía en dos rutas inexistentes, las dos se
    # saltaban en silencio, y el archivo que sí tenía el guión largo nunca se
    # abría: el test pasaba justo cuando tenía que fallar.
    tracked = tracked_markdown()
    offenders = {}
    for name in tracked:
        if name.startswith((".residue/", "docs/notes/lectura-publica/corridas/")):
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        if EM_DASH in text:
            offenders[name] = text.count(EM_DASH)
    assert not offenders, f"guiones largos encontrados: {offenders}"


def implemented_checks() -> list[int]:
    """Los chequeos G que gate.py implementa de verdad, no los que dice implementar."""
    src = (ROOT / "src" / "disensor" / "gate.py").read_text(encoding="utf-8")
    # \d+ y no \d: con un solo digito, un G10 quedaba invisible.
    return sorted({int(n) for n in re.findall(r"\[G(\d+)\]", src)})


def cli_help(*argv: str) -> str:
    """La ayuda que ve un usuario, ejercitando la interfaz y no leyendo el fuente.

    El test anterior leia cli.py como texto y por eso daba verde sobre una ayuda
    que el usuario nunca ve: `help=` solo aparece en el listado de
    `disensor --help`, mientras `disensor gate --help` muestra `description`.
    Corregir el primero y afirmar que se arreglo el segundo era falso, y el test
    lo confirmaba igual.
    """
    out = subprocess.run(
        [sys.executable, "-m", "disensor", *argv, "--help"],
        cwd=ROOT, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    return out.stdout


def test_the_gate_help_names_every_implemented_check():
    """G9 es el que exige residue/v0.3 a las declaraciones que un PR agrega.

    Una ayuda que no lo nombra esconde el chequeo que hace cumplir la version
    del contrato.
    """
    checks = implemented_checks()
    assert checks, "no se detecto ningun chequeo G en gate.py"
    assert checks == list(range(checks[0], checks[-1] + 1)), (
        f"los chequeos implementados no son contiguos: {checks}. Un rango en la ayuda "
        "no puede describirlos con honestidad"
    )
    for texto, donde in ((cli_help("gate"), "disensor gate --help"),
                         (cli_help(), "disensor --help")):
        rango = re.search(r"G(\d+)\s*(?:to|a)\s*G(\d+)", texto.replace("\n", " "))
        assert rango, f"{donde} no declara un rango de chequeos"
        assert [int(rango.group(1)), int(rango.group(2))] == [checks[0], checks[-1]], (
            f"{donde} dice G{rango.group(1)} a G{rango.group(2)} y gate.py implementa "
            f"G{checks[0]} a G{checks[-1]}"
        )


def test_the_schema_declares_the_version_the_tool_enforces():
    """El $id, la descripcion y lo que el gate exige tienen que decir lo mismo.

    El test anterior comparaba el $id contra la descripcion del mismo archivo, o
    sea derivaba la expectativa del valor que debia proteger: bajar los dos a
    v0.2 a la vez lo dejaba pasar. La referencia ahora es CURRENT_SCHEMA, que es
    lo que el gate exige de verdad a las declaraciones nuevas.
    """
    import json

    from disensor.gate import CURRENT_SCHEMA

    esperada = CURRENT_SCHEMA.split("/")[-1]
    for ruta in (ROOT / "spec" / "residue.schema.json",
                 ROOT / "src" / "disensor" / "residue.schema.json"):
        s = json.loads(ruta.read_text(encoding="utf-8"))
        assert f"/residue/{esperada}/" in s["$id"], (
            f"{ruta.name}: el $id es {s['$id']} y el gate exige {CURRENT_SCHEMA}"
        )
        provisional = re.search(r"Provisional version (v[0-9.]+)", s.get("description", ""))
        assert provisional, f"{ruta.name}: la descripcion no dice cual es la version provisional"
        assert provisional.group(1) == esperada, (
            f"{ruta.name}: la descripcion dice {provisional.group(1)} y el gate exige {esperada}"
        )
        # Desde v0.4 el discriminador es `const` y no `enum`: cada version
        # tiene su recurso y una declaracion se valida contra la suya, en vez
        # de contra una forma combinada que le dejaria pedir prestados campos
        # de una version que no existia cuando se escribio.
        assert s["properties"]["schema"].get("const") == CURRENT_SCHEMA, (
            f"{ruta.name}: el discriminador no fija {CURRENT_SCHEMA}"
        )


def test_every_action_this_repository_runs_is_pinned_to_a_commit():
    """Fijado por SHA, con la versión en un comentario (#154).

    El README pide fijar esta Action por SHA porque un tag se puede mover, y
    adentro usaba `actions/setup-python@v5`: quien la fijaba seguía dependiendo
    de adónde apuntara `v5`. Lo mismo valía para los workflows propios.
    """
    linea_uses = re.compile(r"^\s*(?:-\s*)?uses:")
    patron = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)(?:\s+#\s*(\S+))?\s*$")
    archivos = [
        ROOT / "action.yml",
        ROOT / ".github" / "workflows" / "ci.yml",
        ROOT / ".github" / "workflows" / "disensor.yml",
        ROOT / ".github" / "workflows" / "release.yml",
        ROOT / ".github" / "workflows" / "suite.yml",
    ]
    for archivo in archivos:
        lineas = [l for l in archivo.read_text(encoding="utf-8").splitlines() if linea_uses.match(l)]
        assert lineas, f"{archivo.name}: no hay ningún uses, y el test pasaría en vacío"
        for linea in lineas:
            m = patron.match(linea)
            assert m, f"{archivo.name}: no se entiende la línea {linea.strip()!r}"
            ref, version = m.group(1), m.group(2)
            if ref.startswith("./"):
                continue
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), (
                f"{archivo.name}: {ref} no está fijado a un commit"
            )
            assert version and version.startswith("v"), (
                f"{archivo.name}: {ref} no dice en un comentario qué versión es"
            )


def test_the_workflow_init_writes_runs_no_action_by_tag():
    """El checkout corre en el job del gate, antes que el gate (#169).

    `init` fijaba disensor por SHA y dejaba `actions/checkout@v4`. El SHA es el
    mismo que usan los workflows de este repositorio: cuando un bump lo mueve
    en ci.yml, este test obliga a moverlo en lo que `init` escribe.
    """
    from disensor.init import CHECKOUT, WORKFLOW

    usos = [l.split("uses:", 1)[1].strip() for l in WORKFLOW.splitlines() if "uses:" in l]
    assert usos == [CHECKOUT, f"NicolasRocchia/disensor@v{__version__}"]
    assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}  # v\d+\.\d+\.\d+", CHECKOUT)
    for ruta in (
        ROOT / ".github" / "workflows" / "ci.yml",
        ROOT / ".github" / "workflows" / "disensor.yml",
        ROOT / "docs" / "ejemplo-workflow.yml",
        ROOT / "README.md",
        ROOT / "README.es.md",
    ):
        texto = ruta.read_text(encoding="utf-8")
        assert f"uses: {CHECKOUT}\n" in texto, f"{ruta.name} no usa el checkout que escribe init"
        assert "actions/checkout@v" not in texto, f"{ruta.name} deja un checkout por tag"


def test_every_documented_gate_runs_again_when_the_base_of_a_pr_changes():
    """Sin `edited`, cambiar la base del PR no vuelve a correr el gate y el check
    queda verde desde la base vieja. El auto-gate vive fuera de ci.yml para que
    una edicion no repita la matriz ni deje tests salteados que cuenten como
    aprobados en el ultimo check suite."""
    from disensor.init import WORKFLOW, _gate_job_may_not_count, _reruns_on_base_change

    workflows = ROOT / ".github" / "workflows"
    for ruta in (workflows / "disensor.yml", ROOT / "docs" / "ejemplo-workflow.yml"):
        texto = ruta.read_text(encoding="utf-8")
        assert _reruns_on_base_change(texto), ruta.name
        assert not _gate_job_may_not_count(texto), f"{ruta.name} condiciona el job del gate"
    bloque = WORKFLOW[WORKFLOW.index("on:\n"):WORKFLOW.index("permissions:")]
    bloque = "\n".join(l for l in bloque.splitlines() if not l.lstrip().startswith("#")) + "\n"
    for ruta in (ROOT / "README.md", ROOT / "README.es.md"):
        assert bloque in ruta.read_text(encoding="utf-8"), f"{ruta.name} no documenta el disparador de init"
    assert "NicolasRocchia/disensor@" not in (workflows / "ci.yml").read_text(encoding="utf-8")


def pasos_run(texto):
    """Los `- run:` de un workflow, con los bloques plegados (`>-`) ya unidos.

    Sin PyYAML a propósito: los tests no suman dependencias para leer tres
    archivos. Alcanza con las dos formas que usan los workflows de este
    repositorio, una línea o un bloque plegado.
    """
    lineas = texto.splitlines()
    pasos = []
    for i, linea in enumerate(lineas):
        if not linea.strip().startswith("- run:"):
            continue
        valor = linea.split("run:", 1)[1].strip()
        if valor in (">-", ">"):
            sangria = len(linea) - len(linea.lstrip())
            cuerpo = []
            for siguiente in lineas[i + 1:]:
                if siguiente.strip() and len(siguiente) - len(siguiente.lstrip()) <= sangria:
                    break
                cuerpo.append(siguiente.strip())
            valor = " ".join(c for c in cuerpo if c)
        pasos.append(valor)
    return pasos


def problema_de_run_en_linea(valor):
    """Por qué un `run:` de una línea no dice lo que parece, o None.

    `valor` es lo que sigue a `run:` en la misma línea. Los bloques (`|`, `>`)
    y los escalares entre comillas no se miran: ahí `: ` y ` #` son texto.
    """
    if not valor or valor[0] in "|>'\"":
        return None
    if valor.startswith("#"):
        return "es solo un comentario y el paso queda sin comando"
    if ": " in valor or valor.endswith(":"):
        return "tiene ': ' y YAML lo lee como mapping; va en un bloque"
    if " #" in valor:
        return "se corta en ' #'"
    return None


def test_no_one_line_run_reads_as_a_mapping():
    """Un `run:` en una línea con `: ` adentro rompe el archivo entero.

    El release de #170 instalaba con `--only-binary :all: -r ...` en una sola
    línea. En un escalar plano, `: ` abre un mapping: GitHub rechazó el
    workflow antes de arrancar un job y los tests, que lo leían como texto,
    pasaban. Lo mismo vale para ` #`, que corta el comando en un comentario,
    y para un `run:` seguido solo de un comentario, que queda nulo.
    """
    archivos = [ROOT / "action.yml", *sorted((ROOT / ".github" / "workflows").glob("*.yml"))]
    vistos = 0
    for archivo in archivos:
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:-\s*)?run:\s*(.*)$", linea)
            if not m:
                continue
            valor = m.group(1)
            if valor and valor[0] not in "|>'\"":
                vistos += 1
            problema = problema_de_run_en_linea(valor)
            assert problema is None, f"{archivo.name}: {valor!r} {problema}"
    assert vistos, "no hay ningún run en una línea, y el test pasaría en vacío"


def test_the_one_line_run_guard_catches_what_it_claims():
    """El guardián, contra las líneas que tiene que rechazar y las que no.

    La primera es la que rompió el release. La de solo comentario la encontró
    el revisor de la ronda de #190: pasaba las dos aserciones de entonces y
    YAML la lee como `run: null`.
    """
    rechazadas = [
        "python -m pip install --only-binary :all: -r requirements-release.txt",
        "echo listo:",
        "python -m build # sin aislamiento",
        "# build release",
        "#",
    ]
    for valor in rechazadas:
        assert problema_de_run_en_linea(valor), f"{valor!r} pasa y no debería"
    aceptadas = [
        "python -m build --no-isolation",
        "pytest -q",
        "git config --global core.autocrlf false",
        "echo a:b",
        "echo a#b",
        ">-",
        "|",
        "'echo a: b'",
        '"echo a # b"',
        "",
    ]
    for valor in aceptadas:
        assert problema_de_run_en_linea(valor) is None, f"{valor!r} se rechaza y es válido"


def test_the_release_builds_from_a_hashed_lock():
    """El job que arma lo que va a PyPI no resuelve versiones al construir (#170).

    `pip install build` y `python -m build` bajaban el último build y, en un
    entorno aislado, el setuptools que hubiera ese día. Sin `--no-isolation`
    el lock no alcanza: build vuelve a bajar el backend por su cuenta.
    """
    from packaging.requirements import Requirement

    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    pasos = pasos_run(workflow)
    instalaciones = [p for p in pasos if "pip install" in p]
    assert len(instalaciones) == 1
    (instalacion,) = instalaciones
    assert instalacion.endswith("-r requirements-release.txt")
    for opcion in ("--require-hashes", "--no-deps", "--only-binary :all:"):
        assert opcion in instalacion, f"el release instala sin {opcion}"
    assert [p for p in pasos if "-m build" in p] == ["python -m build --no-isolation"]

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^requires = \["([^"]+)"\]$', pyproject, re.M)
    assert m, "pyproject.toml no declara un solo requisito de build en una línea"
    backend = Requirement(m.group(1))

    entrada = [
        Requirement(l) for l in (ROOT / "requirements-release.in").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert sorted(r.name for r in entrada) == ["build", backend.name]

    texto = (ROOT / "requirements-release.txt").read_text(encoding="utf-8")
    assert (
        "uv pip compile requirements-release.in --universal --generate-hashes "
        "--python-version 3.12 -o requirements-release.txt"
    ) in texto
    assert "python-version: '3.12'" in workflow

    fijados = {}
    for linea in requisitos_del_lock(texto):
        requisito, _, hashes = linea.partition(" --hash=")
        hashes = ("--hash=" + hashes).split()
        assert all(re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", h) for h in hashes), linea
        req = Requirement(requisito)
        (especificador,) = req.specifier
        assert especificador.operator == "==", f"{req.name} no está fijado"
        assert req.name not in fijados, f"dos versiones de {req.name}"
        fijados[req.name] = especificador.version
    for requerido in entrada + [backend]:
        assert requerido.specifier.contains(fijados[requerido.name]), (
            f"{requerido.name}=={fijados[requerido.name]} no cumple {requerido}"
        )


def jobs_de(nombre: str) -> dict[str, str]:
    """Cada job de un workflow, por nombre, con sus líneas sin comentarios."""
    texto = (ROOT / ".github" / "workflows" / nombre).read_text(encoding="utf-8")
    cuerpo = "\n".join(
        linea for linea in texto.split("\njobs:\n", 1)[1].splitlines() if not linea.lstrip().startswith("#")
    )
    partes = re.split(r"^  ([\w-]+):\n", cuerpo, flags=re.M)
    return dict(zip(partes[1::2], partes[2::2], strict=True))


def test_nothing_reaches_pypi_without_the_suite():
    """release.yml publicaba sin correr un solo test.

    La cadena es commit, suite, construir, publicar: un job cuyo `needs` falló
    se saltea, salvo que un `if` diga otra cosa. Y lo que se construye tiene
    que ser el commit que se probó, no lo que diga el tag un rato después.
    """
    release = jobs_de("release.yml")
    assert set(release) == {"commit", "suite", "construir", "publicar"}
    assert "    needs: commit\n    uses: ./.github/workflows/suite.yml\n" in release["suite"]
    assert "    needs: [commit, suite]\n" in release["construir"]
    assert "    needs: construir\n" in release["publicar"]
    for nombre, job in release.items():
        assert not re.search(r"^\s*(?:-\s*)?(?:if|continue-on-error):", job, re.M), (
            f"{nombre} puede seguir aunque la suite haya fallado"
        )
        if nombre in ("suite", "construir"):
            assert "ref: ${{ needs.commit.outputs.sha }}\n" in job, f"{nombre} no usa el commit resuelto"

    suite = jobs_de("suite.yml")
    assert set(suite) == {"tests", "conformidad-ts"}
    assert "- run: pytest -q -n auto" in suite["tests"]
    assert "- run: npm test" in suite["conformidad-ts"]
    for nombre, job in suite.items():
        assert "ref: ${{ inputs.ref }}\n" in job, f"{nombre} no prueba el commit que le pasan"
        assert "continue-on-error" not in job, f"{nombre} puede fallar sin frenar el release"
    assert "    uses: ./.github/workflows/suite.yml" in jobs_de("ci.yml")["suite"]


def test_ci_lints_and_types_with_the_versions_of_a_hashed_lock():
    """Sin versión fijada, una regla nueva de ruff o de mypy pone en rojo un PR ajeno."""
    lint = jobs_de("ci.yml")["lint"]
    (instalacion,) = [p for p in pasos_run(lint) if "pip install" in p]
    assert instalacion.endswith("-r requirements-lint.txt")
    for opcion in ("--require-hashes", "--no-deps", "--only-binary :all:"):
        assert opcion in instalacion, f"lint instala sin {opcion}"
    for paso in ("ruff check .", "mypy --platform linux", "mypy --platform win32"):
        assert f"- run: {paso}\n" in lint + "\n", f"ci.yml no corre {paso}"
    assert "continue-on-error" not in lint

    lock = (ROOT / "requirements-lint.txt").read_text(encoding="utf-8")
    assert (
        "uv pip compile requirements-lint.in --universal --generate-hashes "
        "--python-version 3.12 -o requirements-lint.txt"
    ) in lock
    for herramienta in ("ruff", "mypy"):
        assert re.search(rf"^{herramienta}==\S+ \\$", lock, re.M), f"{herramienta} no está fijado"


def run_scripts(texto: str) -> list[list[str]]:
    scripts, actual = [], None
    for linea in texto.splitlines():
        m = re.match(r"^(\s*)(?:-\s+)?run:(.*)$", linea)
        if m:
            actual = (len(m.group(1)), [m.group(2)])
            scripts.append(actual[1])
            continue
        if actual and (not linea.strip() or len(linea) - len(linea.lstrip()) > actual[0]):
            actual[1].append(linea)
        else:
            actual = None
    return scripts


@pytest.mark.parametrize("paso", [
    '      run: echo "${{ inputs.config }}"',
    "      run: >\n        echo ${{ inputs.directory }}",
    "      - run: |-\n          echo ${{ github.event.pull_request.title }}",
])
def test_the_scan_of_run_values_sees_every_form(paso):
    assert any("${{" in linea for script in run_scripts(f"steps:\n{paso}\n") for linea in script)


def test_no_run_of_the_action_pastes_an_expression_into_its_script():
    scripts = run_scripts((ROOT / "action.yml").read_text(encoding="utf-8"))
    assert len(scripts) >= 2, "action.yml no tiene los run que este test mira"
    for script in scripts:
        for linea in script:
            assert "${{" not in linea, f"una expresion pegada en el script: {linea.strip()!r}"


def test_the_action_installs_from_the_hashed_lock_into_its_own_venv():
    """La instalación de la Action no resuelve versiones al correr (#154).

    Antes `pip install` resolvía `jsonschema>=4.18` y el setuptools del
    build contra PyPI en cada corrida: fijar la Action por SHA no congelaba
    lo que instalaba.
    """
    texto = (ROOT / "action.yml").read_text(encoding="utf-8")
    llamadas = [l.strip() for l in texto.splitlines() if re.search(r"\s-m\s", l)]
    assert llamadas, "action.yml no corre ningún python -m, y el test pasaría en vacío"
    for llamada in llamadas:
        assert " -I -m " in llamada, f"python sin -I: {llamada!r}"

    assert 'python -I -m venv --clear "$VENV"' in llamadas
    assert re.search(r"^\s+VENV: \$\{\{ runner\.temp \}\}/", texto, re.M)
    instalaciones = [l for l in llamadas if " -m pip install " in l]
    assert len(instalaciones) == 2
    for linea in instalaciones:
        assert linea.startswith('"$VENV/$BIN" -I -m pip install '), (
            f"instala fuera del venv: {linea!r}"
        )
    deps, propio = instalaciones
    assert deps.endswith('-r "$ACTION_PATH/requirements-action.txt"')
    for opcion in ("--require-hashes", "--no-deps", "--only-binary :all:"):
        assert opcion in deps, f"las dependencias se instalan sin {opcion}"
    assert propio.endswith('"$ACTION_PATH"')
    for opcion in ("--no-deps", "--no-build-isolation", "--no-index"):
        assert opcion in propio, f"disensor se instala sin {opcion}"
    gate = [l for l in llamadas if l.startswith('"$DISENSOR_PYTHON" -I -m disensor gate ')]
    assert len(gate) == 1
    assert " --no-report " in gate[0], "la Action escribe un informe que nadie publica (#195)"


def requisitos_del_lock(texto: str) -> list[str]:
    entradas, actual = [], []
    for linea in texto.splitlines():
        s = linea.strip()
        if not actual and (not s or s.startswith("#")):
            continue
        actual.append(s.removesuffix("\\").strip())
        if not s.endswith("\\"):
            entradas.append(" ".join(actual))
            actual = []
    assert not actual, "el lock termina en una línea continuada"
    return entradas


def test_the_action_lock_is_hashed_universal_and_follows_pyproject():
    """El lock cubre todo Python que acepta pyproject, con hash en cada archivo.

    El input `python-version` deja elegir cualquier Python desde el mínimo, y
    la resolución cambia con la versión: rpds-py dejó de publicar para 3.10.
    Un lock compilado para un solo Python dejaría sin instalación a los demás.
    Lo que asegura que sea universal es el comando del encabezado: sin los
    metadatos de cada archivo, este test no sabe qué Python soporta una versión
    fijada. Eso lo prueba el job `accion` de ci.yml, que instala en 3.10 y 3.14.
    """
    from packaging.requirements import Requirement

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^dependencies = \[(.*)\]$', pyproject, re.M)
    assert m, "pyproject.toml no declara dependencies en una línea"
    dependencias = [Requirement(d) for d in re.findall(r'"([^"]+)"', m.group(1))]
    minimo = re.search(r'^requires-python = ">=3\.(\d+)"$', pyproject, re.M)
    assert minimo, "pyproject.toml no declara requires-python como >=3.N"
    menor = int(minimo.group(1))

    entrada = [
        Requirement(l) for l in (ROOT / "requirements-action.in").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert sorted(map(str, entrada)) == sorted(map(str, dependencias + [Requirement("setuptools>=70.1")]))

    texto = (ROOT / "requirements-action.txt").read_text(encoding="utf-8")
    assert (
        "uv pip compile requirements-action.in --universal --generate-hashes "
        f"--python-version 3.{menor} -o requirements-action.txt"
    ) in texto

    fijados = []
    for linea in requisitos_del_lock(texto):
        requisito, _, hashes = linea.partition(" --hash=")
        hashes = ("--hash=" + hashes).split()
        assert all(re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", h) for h in hashes), linea
        req = Requirement(requisito)
        (especificador,) = req.specifier
        assert especificador.operator == "==", f"{req.name} no está fijado"
        fijados.append(req)

    plataformas = [
        {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix"},
        {"sys_platform": "darwin", "platform_system": "Darwin", "os_name": "posix"},
        {"sys_platform": "win32", "platform_system": "Windows", "os_name": "nt"},
    ]
    for version in range(menor, 15):
        for plataforma in plataformas:
            entorno = {**plataforma, "python_version": f"3.{version}", "python_full_version": f"3.{version}.0"}
            aplican = [r for r in fijados if r.marker is None or r.marker.evaluate(entorno)]
            nombres = [r.name for r in aplican]
            assert len(nombres) == len(set(nombres)), f"dos versiones del mismo paquete en {entorno}"
            for requerido in dependencias + [Requirement("setuptools>=70.1")]:
                (fijado,) = [r for r in aplican if r.name == requerido.name]
                version_fijada = next(iter(fijado.specifier)).version
                assert requerido.specifier.contains(version_fijada), (
                    f"{fijado} no cumple {requerido} en {entorno}"
                )


def test_the_self_gate_pin_is_a_commit_not_a_tag_object():
    """El SHA pineado en el auto-gate tiene que ser un commit pelado.

    `git rev-parse v0.6.3` devuelve el OBJETO TAG cuando el tag es anotado, no
    el commit, y ese SHA es exactamente el que se pineo en una ronda: parecia
    inmutable y correcto, resolvia en varias superficies de GitHub, y ya hay
    antecedente documentado de que los tag-object SHA se rompieron por un cambio
    interno. Si el resolver vuelve a exigir commits, el required check falla
    antes de ejecutar el gate y bloquea todos los PR. La ironia quedo declarada:
    el propio gate resuelve `^{commit}` por este mismo motivo, y el pin se hizo
    a mano sin hacerlo.
    """
    import pytest

    ci = (ROOT / ".github" / "workflows" / "disensor.yml").read_text(encoding="utf-8")
    shas = re.findall(r"NicolasRocchia/disensor@([0-9a-f]{40})", ci)
    assert shas, "el auto-gate ya no esta pineado por SHA"

    # La superficialidad se pregunta, no se infiere de una falla. La version
    # anterior skipeaba ante CUALQUIER error de cat-file, asi que un SHA con un
    # typo en un clon COMPLETO tambien skipeaba y el pin roto llegaba verde a
    # main: el remedio escondia el incidente justo donde el chequeo importa
    # (hallazgo de la micro-ronda de Antigravity). Con la pregunta explicita,
    # en el clon superficial de un colaborador se skipea una sola vez y con el
    # motivo a la vista, y en un clon completo (el CI clona con fetch-depth 0)
    # un objeto ausente es lo que es: un pin roto, y el test falla. El skip vive
    # ANTES del bucle ademas para no abortar la verificacion de los pines
    # siguientes si algun dia hay mas de uno.
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip() == "true"
    if shallow:
        # En CI el skip seria un bypass, no una cortesia: la invariante "el CI
        # clona completo" vive en ci.yml, que es parte del codigo bajo prueba, y
        # un PR puede meter un pin roto Y borrar el fetch-depth 0 en el mismo
        # commit. El clon queda superficial, el test creeria que es la maquina
        # de un colaborador, y el pin roto llegaria verde a main (ataque
        # concreto de la micro-ronda de Antigravity). GitHub Actions define
        # CI=true siempre: aca superficial significa contrato del workflow roto
        # o intento de esquivar el chequeo, y las dos cosas son fallo.
        if os.environ.get("CI"):
            pytest.fail(
                "clon superficial dentro de CI: el job de tests tiene que clonar con "
                "fetch-depth 0 para que el chequeo del pin corra. Si esta linea "
                "desaparecio de ci.yml, eso es exactamente lo que hay que revisar"
            )
        pytest.skip("clon superficial: los objetos pineados pueden no estar; el CI clona completo")

    for sha in shas:
        r = subprocess.run(
            ["git", "cat-file", "-t", sha],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert r.returncode == 0, (
            f"el SHA pineado {sha[:12]} no existe en este repositorio completo: pin roto"
        )
        tipo = r.stdout.strip()
        assert tipo == "commit", (
            f"el pin {sha[:12]} es un objeto '{tipo}', no un commit: "
            "rev-parse sobre un tag anotado devuelve el tag, hace falta ^{commit}"
        )


def test_the_status_section_names_the_package_version():
    """La seccion de estado dice que version es esta.

    El test de al lado solo mira los pines `@vX` de la Action, asi que un bump
    podia dejar el encabezado de estado en la version anterior y pasar en verde:
    quien abriera la pagina del repositorio o el README que renderiza PyPI leia
    una version y el paquete instalado reportaba otra. Lo cazo el revisor
    de la ronda del propio bump, no esta suite.
    """
    import re

    # Los dos README, que son los que tienen seccion de estado; DOCS ademas
    # incluye el workflow de ejemplo, que solo lleva el pin de la Action.
    for path in [p for p in DOCS if p.name.startswith("README")]:
        texto = path.read_text(encoding="utf-8")
        m = re.search(r"^## (?:Status|Estado)\s*\n+v([0-9][0-9.]*)", texto, re.M)
        assert m, f"{path.name} no tiene una seccion de estado que empiece por su version"
        assert m.group(1) == __version__, (
            f"{path.name} dice estar en v{m.group(1)} y el paquete es {__version__}"
        )
def counted_realities() -> dict[str, int]:
    """Los numeros reales, contados de las cosas que la prosa afirma contar."""
    import json

    ordinal = json.loads((ROOT / "spec" / "version_ordinality.json").read_text(encoding="utf-8"))
    suites = {
        p.name: len([q for q in p.glob("*.json") if q.name != "index.json"])
        for p in sorted((ROOT / "spec" / "vectors").iterdir()) if p.is_dir()
    }
    reglas = set(re.findall(r'"(R\d+)"', (ROOT / "src" / "disensor" / "rules.py").read_text(encoding="utf-8")))
    return {
        "form": len(ordinal["form"]),
        "ordinality": len(ordinal["ordinality"]),
        "shared": len(ordinal["form"]) + len(ordinal["ordinality"]),
        "vectors": sum(suites.values()),
        "last_rule": max(int(r[1:]) for r in reglas),
        "last_check": max(implemented_checks()),
        **{f"suite_{k}": v for k, v in suites.items()},
    }


# Cada afirmacion numerica vigilada, como (archivo, patron, claves esperadas).
# Cardinalidad exacta: el patron tiene que aparecer UNA vez; la ausencia es rojo
# (una frase reescrita que ya no matchea tiene que fallar, no pasar en cero) y
# la duplicacion tambien. Los grupos se comparan como enteros contra lo contado.
CLAIMS = [
    ("plano-evidencia/README.md",
     r"los (\d+) casos de `spec/version_ordinality\.json` \((\d+) de forma del "
     r"identificador y (\d+) de ordinalidad\)",
     ("shared", "form", "ordinality")),
    ("plano-evidencia/README.md",
     r"los (\d+) vectores de v0\.2, v0\.3, v0\.4 y v0\.5",
     ("vectors",)),
    ("README.md",
     r"(\d+) artifacts for v0\.2, (\d+) for v0\.3, (\d+) for v0\.4 and (\d+) for v0\.5",
     ("suite_v0.2", "suite_v0.3", "suite_v0.4", "suite_v0.5")),
    ("README.es.md",
     r"(\d+) artefactos para v0\.2, (\d+) para v0\.3, (\d+) para v0\.4 y (\d+) para v0\.5",
     ("suite_v0.2", "suite_v0.3", "suite_v0.4", "suite_v0.5")),
    # La afirmacion de conformidad vive en "Conformance between implementations"
    # desde que el diario de releases se mudo al CHANGELOG (#68): es sobre el
    # estado de las suites, no sobre una release. La entrada 0.9.4 del CHANGELOG
    # la conserva como historia, y ahi no se vigila, porque describe esa version.
    ("README.md",
     r"In total, conformance runs (\d+) vectors across four suites\s+plus (\d+) shared cases",
     ("vectors", "shared")),
    ("README.es.md",
     r"En total, la conformidad corre (\d+) vectores en cuatro suites\s+más (\d+) casos compartidos",
     ("vectors", "shared")),
    # El rango de reglas escrito en la prosa de la fuente. Decia R0 a R10 con
    # trece implementadas: la misma clase de cifra que envejecio en el README
    # del plano, en tres docstrings a la vez y sin nada que la comparara.
    ("src/disensor/rules.py",
     r"Structural rules R0 to R(\d+): coherence a schema cannot express",
     ("last_rule",)),
    ("src/disensor/vectors.py",
     r"for shape errors, R0 to R(\d+) for structural rules",
     ("last_rule",)),
    ("tests/test_rules.py",
     r"Tests of rules R0 to R(\d+) and of the gate checks",
     ("last_rule",)),
    ("src/disensor/cli.py",
     r"against the schema and rules R0 to R(\d+)\.",
     ("last_rule",)),
    ("src/disensor/gate.py",
     r"Per artifact \(on top of R0 to R(\d+) of rules\.py\)",
     ("last_rule",)),
    ("README.md",
     r"the validator \(rules R0 to R(\d+)\), the CI gate \(checks G1 to G(\d+)\)",
     ("last_rule", "last_check")),
    ("README.es.md",
     r"el validador \(reglas R0 a R(\d+)\), el gate de CI \(chequeos G1 a G(\d+)\)",
     ("last_rule", "last_check")),
    ("README.md", r"# schema \+ rules R0 to R(\d+)", ("last_rule",)),
    ("README.es.md", r"# schema \+ reglas R0 a R(\d+)", ("last_rule",)),
    ("README.md", r"Per artifact \(rules R0 to R(\d+)\)", ("last_rule",)),
    ("README.es.md", r"Por artefacto \(reglas R0 a R(\d+)\)", ("last_rule",)),
    ("src/disensor/GUIDE.md", r"its own checks, G1 to G(\d+):", ("last_check",)),
    ("src/disensor/GUIDE.es.md", r"sus propios chequeos, G1 a G(\d+):", ("last_check",)),
]


def test_documented_counts_match_what_they_count():
    """Una cifra afirmada en prosa se compara contra la cosa que dice contar.

    El README del plano dijo "21 casos" durante siete casos y todas las corridas
    de CI: nada comparaba la prosa con el archivo, y lo vio un reproductor
    externo que corrio las dos implementaciones en frio contra el tag. Una cifra
    que nada chequea es exactamente una afirmacion sin verificar, que es la
    familia de defectos que esta herramienta existe para cazar.

    Limite del mecanismo, dicho con la doctrina de test_docs_sync: esta es una
    lista de afirmaciones CONOCIDAS, escritas con digitos. Vigila que lo
    registrado no envejezca; no descubre afirmaciones numericas nuevas ni
    cifras en palabras. Agregar una cifra a la prosa sin registrarla aca la
    deja sin vigilar, igual que antes: el inventario es manual a proposito,
    porque un descubridor automatico de numeros en prosa afirmaria vigilar mas
    de lo que puede.
    """
    real = counted_realities()
    for archivo, patron, claves in CLAIMS:
        texto = (ROOT / archivo).read_text(encoding="utf-8")
        hits = re.findall(patron, texto)
        assert len(hits) == 1, (
            f"{archivo}: el patron {patron!r} aparece {len(hits)} veces y tiene que "
            "aparecer exactamente una. Cero significa que la frase se reescribio y "
            "quedo sin vigilar; mas de una, que la afirmacion se duplico."
        )
        valores = hits[0] if isinstance(hits[0], tuple) else (hits[0],)
        for valor, clave in zip(valores, claves, strict=True):
            assert int(valor) == real[clave], (
                f"{archivo}: la prosa dice {valor} donde {clave} cuenta {real[clave]}. "
                "La cifra envejecio: actualizar la prosa (y el desglose si lo lleva)."
            )


# El ejemplo real del README: un recorte de una declaracion de `.residue/`.
# Un marcador HTML (invisible al renderizar) nombra el archivo de origen y el
# bloque json que le sigue tiene que ser recorte de ese archivo: cada clave
# presente existe en el origen con el mismo valor, y cada lista es subsecuencia
# de la lista de origen (sus elementos, en su orden). Un recorte que
# envejece sin vigilancia es la misma clase de error que el "21 casos" del plano
# (PR #49), con el agravante de que aca lo que envejeceria es la primera
# declaracion que ve quien llega.
EJEMPLO = re.compile(r"^<!-- example-from: (\.residue/[0-9a-f-]+\.json) -->$", re.M)
CERCA_JSON = re.compile(r"^```json\n(.*?)^```", re.M | re.S)


def _donde_no_es_recorte(parte, entero, ruta="$"):
    """La primera ruta en la que `parte` no es subconjunto de `entero`, o None."""
    if isinstance(parte, dict):
        if not isinstance(entero, dict):
            return ruta
        for clave, valor in parte.items():
            if clave not in entero:
                return f"{ruta}.{clave}"
            falla = _donde_no_es_recorte(valor, entero[clave], f"{ruta}.{clave}")
            if falla:
                return falla
        return None
    if isinstance(parte, list):
        if not isinstance(entero, list):
            return ruta
        # Subsecuencia, no conjunto: cada elemento del recorte consume un
        # elemento distinto del origen, y mas adelante que el anterior. Dos
        # copias del mismo hallazgo no son un recorte de un archivo que lo tiene
        # una vez (lo cazo la ronda adversarial del PR #118, que reprodujo un
        # duplicado pasando), y el orden invertido tampoco (lo cazo la ronda del
        # cambio equivalente en el sitio, disensor-web #13: la version anterior
        # trataba la lista como conjunto). El match es voraz, el primer libre
        # que encaja: para una subsecuencia, elegir el mas temprano nunca
        # cierra una opcion que otro orden abriria.
        desde = 0
        for i, elemento in enumerate(parte):
            j = desde
            while j < len(entero) and _donde_no_es_recorte(elemento, entero[j]) is not None:
                j += 1
            if j == len(entero):
                return f"{ruta}[{i}]"
            desde = j + 1
        return None
    return None if parte == entero else ruta


def test_el_comparador_del_recorte_consume_un_elemento_del_origen_por_elemento():
    """El comparador que vigila el ejemplo del README, probado solo.

    Un recorte con el mismo hallazgo dos veces no es un recorte: lo cazo la
    ronda adversarial del cambio que agrego el comparador, reproduciendolo con
    dos copias de h1 contra un origen con un solo h1, y la primera version
    devolvia None. Tampoco lo es el orden invertido: la segunda version lo
    aceptaba, y lo cazo la ronda del cambio equivalente en el sitio. Las otras
    aserciones fijan lo que ya hacia: subconjunto por clave, valor distinto es
    falla, clave ausente del origen es falla.
    """
    entero = {"findings": [{"id": "h1", "severity": "major"}, {"id": "h2"}]}
    assert _donde_no_es_recorte({"findings": [{"id": "h1"}]}, entero) is None
    assert _donde_no_es_recorte({"findings": [{"id": "h2"}]}, entero) is None
    assert _donde_no_es_recorte({"findings": [{"id": "h2"}, {"id": "h1"}]}, entero) == "$.findings[1]"
    assert _donde_no_es_recorte({"findings": [{"id": "h1"}, {"id": "h1"}]}, entero) == "$.findings[1]"
    assert _donde_no_es_recorte({"findings": [{"id": "h1", "severity": "minor"}]}, entero) == "$.findings[0]"
    assert _donde_no_es_recorte({"findings": [{"id": "h3"}]}, entero) == "$.findings[0]"
    assert _donde_no_es_recorte({"extra": 1}, entero) == "$.extra"
    assert _donde_no_es_recorte({"findings": {"id": "h1"}}, entero) == "$.findings"


def test_the_readme_example_is_a_verbatim_excerpt_of_the_declaration_it_names():
    """El bloque de ejemplo de cada README sale de una declaracion real y lo prueba.

    Lo que se vigila: que el marcador exista una vez, que nombre un archivo que
    esta en el repositorio, que el bloque json lo siga sin nada en medio, que
    cada valor del bloque este en el archivo con ese mismo valor y en su orden,
    y que el
    bloque muestre lo que la prosa promete: actores, hallazgos con su estado
    terminal, al menos uno con `fix_verification`, y residuo. Lo que NO vigila:
    que el recorte sea representativo, ni que la prosa alrededor describa bien
    lo que el bloque muestra. Eso queda en quien edita.
    """
    import json

    origenes = set()
    for path in [p for p in DOCS if p.name.startswith("README")]:
        texto = path.read_text(encoding="utf-8")
        marcas = list(EJEMPLO.finditer(texto))
        assert len(marcas) == 1, (
            f"{path.name}: el marcador example-from aparece {len(marcas)} veces y tiene que "
            "aparecer exactamente una."
        )
        origen = ROOT / marcas[0].group(1)
        assert origen.exists(), f"{path.name}: el ejemplo dice venir de {origen} y no existe"
        origenes.add(origen)
        cerca = CERCA_JSON.search(texto, marcas[0].end())
        assert cerca and texto[marcas[0].end():cerca.start()].strip() == "", (
            f"{path.name}: el bloque json tiene que seguir al marcador example-from"
        )
        recorte = json.loads(cerca.group(1))
        entero = json.loads(origen.read_text(encoding="utf-8"))
        falla = _donde_no_es_recorte(recorte, entero)
        assert falla is None, (
            f"{path.name}: {falla} no esta en {origen.name} con ese valor. El ejemplo del "
            "README dejo de ser un recorte textual de la declaracion que dice mostrar."
        )
        for clave in ("actors", "findings", "residue"):
            assert clave in recorte, f"{path.name}: el ejemplo no muestra {clave}"
        assert recorte["findings"], f"{path.name}: el ejemplo no muestra ningun hallazgo"
        assert all("final_state" in h for h in recorte["findings"])
        assert any("fix_verification" in h for h in recorte["findings"]), (
            f"{path.name}: el ejemplo no muestra ningun hallazgo con fix_verification"
        )
        assert recorte["residue"].get("items"), f"{path.name}: el ejemplo no muestra residuo"
    assert len(origenes) == 1, f"los dos README citan declaraciones distintas: {origenes}"


# El costo medido que publica cada README: cuantas declaraciones llevan el
# tiempo del revisor y el del ciclo, con minimo, mediana y maximo, y que
# ninguna lleva token_cost. A diferencia de CLAIMS, la afirmacion lleva fecha y
# se compara con las declaraciones HASTA esa fecha, no con el corpus de hoy: una
# cifra atada a HEAD se rompe con cada evento nuevo, y arreglarla en el mismo PR
# mueve HEAD y pide otra ronda. Lo que se vigila es que lo dicho sea cierto a la
# fecha que dice; que la fecha envejezca queda a la vista en la prosa y no lo
# detecta ninguna prueba (#114).
#
# La fecha de corte tiene que ser ANTERIOR al dia de la declaracion mas nueva
# del corpus, y en particular al dia en que se declara el PR que escribe la
# cifra: esa declaracion lleva reviewer_seconds y extra_time_sec, entra en el
# corpus del dia, y una prosa fechada ese mismo dia queda falsa en el commit
# siguiente al que la ronda reviso. Paso en el PR de #114: la ronda aprobo
# "15 hasta el 13/10", la declaracion de esa ronda hizo 16, y lo vio el
# generador al declarar, no el revisor, porque el archivo todavia no existia.
COSTO = {
    # La mediana puede llevar decimales (N par: el promedio de los dos del
    # medio), con punto en ingles y coma en castellano.
    "README.md": re.compile(
        r"up to (\d{4}-\d{2}-\d{2}), (\d+) declarations carry the\s+reviewer's time: "
        r"between (\d+) and (\d+) seconds, median (\d+(?:\.\d+)?),.*?(\d+) carry the cycle: "
        r"between (\d+) and (\d+) seconds, median (\d+(?:\.\d+)?)\. None carries\s+`token_cost`",
        re.S),
    "README.es.md": re.compile(
        r"hasta el (\d{4}-\d{2}-\d{2}), (\d+) declaraciones\s+llevan el tiempo del revisor: "
        r"entre (\d+) y (\d+) segundos, mediana (\d+(?:,\d+)?),.*?(\d+) llevan el ciclo: "
        r"entre (\d+) y (\d+) segundos, mediana (\d+(?:,\d+)?)\. Ninguna\s+lleva `token_cost`",
        re.S),
}


def costo_observado(hasta: str) -> dict[str, int]:
    """Lo contado en `.residue/` entre las declaraciones creadas hasta esa fecha.

    `reviewer_seconds` es lo que el runner midio del intento que produjo el
    informe declarado, en la extension; `extra_time_sec` es el ciclo a mano, en
    `metrics`. La mediana es la convencional (`statistics.median`): con N par,
    el promedio de los dos del medio, que puede no ser entero. La primera
    version usaba `median_low` y la prosa decia "mediana" a secas: con 12 y 6
    valores publicaba 193 y 540 donde la mediana es 196 y 662,5. Lo cazo la
    ronda 3 del PR de #114.
    """
    import json
    import statistics

    revisor: list[int] = []
    ciclo: list[int] = []
    tokens = 0
    mas_nueva = ""
    for ruta in sorted((ROOT / ".residue").glob("*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        mas_nueva = max(mas_nueva, d["event"]["created_at"][:10])
        if d["event"]["created_at"][:10] > hasta:
            continue
        ext = (d.get("extensions") or {}).get("dev.disensor.round") or {}
        if isinstance(ext.get("reviewer_seconds"), int):
            revisor.append(ext["reviewer_seconds"])
        m = d.get("metrics") or {}
        if isinstance(m.get("extra_time_sec"), int):
            ciclo.append(m["extra_time_sec"])
        if m.get("token_cost") is not None:
            tokens += 1
    assert revisor and ciclo, "la prosa afirma cifras sobre un corpus que no las tiene"
    assert hasta < mas_nueva, (
        f"la fecha de corte {hasta} no es anterior a la declaracion mas nueva del corpus "
        f"({mas_nueva}): la declaracion del PR que publica la cifra entra en ese dia y la "
        "vuelve falsa. Fechar el corte al dia anterior y contar hasta ahi."
    )
    return {
        "revisor_n": len(revisor), "revisor_min": min(revisor),
        "revisor_max": max(revisor), "revisor_mediana": statistics.median(revisor),
        "ciclo_n": len(ciclo), "ciclo_min": min(ciclo),
        "ciclo_max": max(ciclo), "ciclo_mediana": statistics.median(ciclo),
        "token_cost": tokens,
    }


def test_the_published_cost_matches_the_corpus_up_to_its_date():
    """La cifra de costo de cada README es lo contado en `.residue/` a su fecha.

    Misma doctrina que test_documented_counts_match_what_they_count: la frase
    tiene que aparecer exactamente una vez (cero es una reescritura que quedo
    sin vigilar, dos una duplicacion), los dos README tienen que nombrar la
    misma fecha, y cada numero se compara como entero con lo contado. No vigila
    la prosa alrededor ("todas con el mismo revisor") ni que la fecha sea
    reciente.
    """
    fechas = set()
    for nombre, patron in COSTO.items():
        texto = (ROOT / nombre).read_text(encoding="utf-8")
        hits = patron.findall(texto)
        assert len(hits) == 1, (
            f"{nombre}: la afirmacion de costo aparece {len(hits)} veces y tiene que "
            "aparecer exactamente una."
        )
        fecha, *valores = hits[0]
        fechas.add(fecha)
        real = costo_observado(fecha)
        claves = ("revisor_n", "revisor_min", "revisor_max", "revisor_mediana",
                  "ciclo_n", "ciclo_min", "ciclo_max", "ciclo_mediana")
        for valor, clave in zip(valores, claves, strict=True):
            # Enteros salvo las medianas, que se comparan como numero: "662,5"
            # en castellano y "662.5" en ingles son el mismo valor.
            assert float(valor.replace(",", ".")) == float(real[clave]), (
                f"{nombre}: la prosa dice {valor} donde {clave} cuenta {real[clave]} hasta "
                f"{fecha}. La cifra no corresponde a su fecha."
            )
        assert real["token_cost"] == 0, (
            f"{nombre}: la prosa dice que ninguna declaracion lleva token_cost y hasta "
            f"{fecha} hay {real['token_cost']}."
        )
    assert len(fechas) == 1, f"los dos README fechan el costo distinto: {fechas}"


def test_the_short_path_of_each_readme_ends_in_the_report():
    from disensor.guide import guide_text

    def comandos(bloque):
        return [c for c in (l.split("#")[0].strip() for l in bloque.splitlines()) if c]

    def bloques_bash(texto):
        return re.findall(r"^```bash\n(.*?)^```", texto, re.S | re.M)

    for path in [p for p in DOCS if p.name.startswith("README")]:
        texto = path.read_text(encoding="utf-8")
        inicio = re.search(r"^## (?:Quick start|Uso rápido)\s*$", texto, re.M)
        assert inicio, f"{path.name}: no tiene la sección del camino corto"
        fin = texto.index("\n## ", inicio.end())
        bloques = bloques_bash(texto[inicio.end():fin])
        del_dueno = comandos(bloques[0])
        camino = [c for b in bloques for c in comandos(b)]
        assert camino[0] == "pip install disensor" and camino[-1] == "disensor report --open", path.name
        orden = [
            "disensor init", "git add .claude", "disensor reviewer add", "disensor reviewer login",
            "disensor reviewer consent", "disensor round", "disensor new", "disensor validate",
            "git add .residue", "disensor gate",
        ]
        posiciones = [next(i for i, c in enumerate(camino) if c.startswith(paso)) for paso in orden]
        assert posiciones == sorted(posiciones), f"{path.name}: el camino corto está fuera de orden"
        assert any(c.startswith("disensor reviewer consent") for c in del_dueno), (
            f"{path.name}: el consentimiento no está entre los pasos del dueño"
        )
        ronda = ("disensor round", "disensor new", "disensor validate", "disensor gate")
        assert not any(c.startswith(ronda) for c in del_dueno), (
            f"{path.name}: los pasos del dueño corren la ronda, que es del agente"
        )
        assert not any(c.startswith(("disensor prompt", "disensor pack")) for c in camino), (
            f"{path.name}: el camino corto mezcla la ronda manual"
        )
        assert fin < texto.index("<!-- example-from:"), (
            f"{path.name}: el camino corto quedó debajo del ejemplo del registro"
        )
        assert any("--no-workflow" in b and "disensor report --open" in b for b in bloques_bash(texto[fin:])), (
            f"{path.name}: la sección de prueba sin CI no llega al informe"
        )

    for idioma in ("en", "es"):
        guia = guide_text(idioma)
        assert guia.index("disensor round") < guia.index("disensor prompt"), idioma
