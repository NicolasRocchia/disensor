# disensor

Tu IA escribió el código. Otra IA lo revisó. Lo que pasó en esa revisión termina
como un archivo JSON en tu repo, al lado del código que juzga.

[![PyPI](https://img.shields.io/pypi/v/disensor)](https://pypi.org/project/disensor/)
[![CI](https://github.com/NicolasRocchia/disensor/actions/workflows/ci.yml/badge.svg)](https://github.com/NicolasRocchia/disensor/actions/workflows/ci.yml)
[![Python](https://img.shields.io/pypi/pyversions/disensor)](https://pypi.org/project/disensor/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/NicolasRocchia/disensor/blob/main/LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21633495.svg)](https://doi.org/10.5281/zenodo.21633495)

*This document is also available [in English](https://github.com/NicolasRocchia/disensor/blob/main/README.md).*

Ni un badge verde ni un puntaje de cobertura. Un registro versionado de lo que la revisión no pudo establecer: qué hallazgos se verificaron y contra qué, cuáles se refutaron, qué no se pudo ejecutar y qué sigue descansando sobre el juicio de alguien. El registro dice quién generó el cambio, quién lo revisó y de qué familia de modelos, sobre qué commits, con qué consigna y quién aceptó el riesgo residual. Lista residuo, no cobertura: dirige el escrutinio del revisor humano en lugar de leerse como sello de calidad. Un CLI lo valida, y un gate de CI frena el pull request cuando el cambio exige un registro y ese registro falta, es genérico o no coincide con el cambio que el PR hace.

El límite, dicho una vez: la máquina mira la forma y la coherencia del registro, no si es verdad. Una declaración inventada con buena forma pasa, y lo único que la caza es el muestreo humano.

## Uso rápido

El camino habitual pasa por tu agente de código: unos pocos pasos son tuyos, una sola vez, y después el agente cierra cada cambio. Hace falta un repositorio git con una rama para revisar y un segundo asistente en esta máquina que haga de revisor: el ejemplo registra Codex, y `disensor reviewer suggest` lista lo que tiene la tuya. Con un solo asistente hay un modo degradado declarable, en [La ronda orquestada](#la-ronda-orquestada).

Lo tuyo, una sola vez:

```bash
pip install disensor
disensor init --no-workflow          # config, CLAUDE.md y skill; nada en .github/
git add .claude .gitignore CLAUDE.md disensor.config.json && git commit -m disensor-init

disensor reviewer add codex --model <model> --yes   # una vez por máquina, con un modelo que tu cuenta corra
disensor reviewer login codex        # una vez por máquina: el home aislado del revisor inicia sesión
disensor reviewer consent codex      # una vez por repositorio, como su dueño: el material puede salir de la máquina
```

Después, cuando un cambio está listo, pedile a tu agente que lo cierre. Claude Code sabe cuándo y cómo por la instrucción y la skill que escribió `init`; cualquier otro agente recibe el mismo runbook de `disensor guide`. El runbook le indica al agente que corra la ronda, verifique cada hallazgo contra el código, vuelva a correrla si cambió algo, llene la declaración hasta que `disensor validate` la acepte, la commitee aparte del código y deje el gate local en verde, que escribe el informe. También le indica que frene y te pregunte cuando un riesgo necesita dueño, cuando un hallazgo queda escalado, cuando un revisor necesita tu aprobación, cuando falta el consentimiento o cuando el árbol cambió durante la ronda, y que nunca dé el consentimiento él mismo. Después abrí el informe:

```bash
disensor report --open
```

Se abre en el navegador, con lo que la ronda dejó abierto primero y la cobertura en gris. Lo que sigue siendo tuyo es el pull request: su cuerpo cuenta el evento entero, y vos sos el árbitro humano que lo lee. Este repositorio lleva sus propias declaraciones, así que `disensor report --open` sobre un clon muestra un informe real, y [disensor.dev/demo](https://disensor.dev/demo/) recorre una ronda terminada sin instalar nada.

<details>
<summary>Lo que corre el agente, si preferís manejarlo vos</summary>

```bash
disensor round --gate diff --generator-family anthropic --generator-model <your-model> --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json
# completá lo que la plantilla dejó en FILL_IN; `disensor guide` dice cómo
disensor validate .residue/<id>.json
git add .residue && git commit -m residue-declaration
disensor gate --no-comment --base main --head HEAD   # lo que va a correr CI; en verde escribe el informe
disensor report --open
```

Los dos commits son parte del camino: la ronda revisa commits y pide árbol limpio, y el gate lee la declaración desde un commit, no desde el árbol de trabajo. La ronda a mano, los hashes y el resto de los comandos están en [Referencia de comandos](#referencia-de-comandos).

</details>

Tres cosas de acá se pueden comprobar en vez de creer. Este repositorio pasa por su propio gate: sus pull requests llevan sus declaraciones en [`.residue/`](https://github.com/NicolasRocchia/disensor/tree/main/.residue), y el [CI](https://github.com/NicolasRocchia/disensor/blob/main/.github/workflows/disensor.yml) corre esta Action sobre ellos. Un lector externo clonó el tag v0.9.4 y corrió las dos implementaciones en frío, 89 vectores y 28 casos de ordinalidad con cero divergencias ([mensaje del 31 de agosto de 2026 en la lista public-agent-conformance del W3C](https://lists.w3.org/Archives/Public/public-agent-conformance/2026Aug/0006.html)); es la corrida de un lector, no un aval del grupo. Y el método está publicado con DOI, [10.5281/zenodo.21633495](https://doi.org/10.5281/zenodo.21633495).

## El método

El método detrás es el **desacuerdo controlado**: un modelo genera, un modelo de otra familia ataca, el generador verifica cada hallazgo, y el ciclo termina cuando todo hallazgo quedó resuelto, refutado con evidencia o escalado a un humano. Este repositorio es la implementación de referencia del artefacto que ese método define, la declaración de **residuo**: lo que la ronda deja para que lo mire una persona.

Paper del método: Rocchia, N. (2026), *Desacuerdo controlado: revisión adversarial automatizada con un segundo asistente de código en el desarrollo de software*, DOI [10.5281/zenodo.21633495](https://doi.org/10.5281/zenodo.21633495).

## Cómo se ve el registro

Un extracto de un evento real de este repositorio, de [`.residue/27089d19-ee91-4c6c-b517-63b9627969e0.json`](https://github.com/NicolasRocchia/disensor/blob/main/.residue/27089d19-ee91-4c6c-b517-63b9627969e0.json), la declaración del [#101](https://github.com/NicolasRocchia/disensor/pull/101). Cada valor que se ve es el del archivo, en su orden, y una prueba falla si los dos divergen. Es un evento de septiembre de 2026 en `residue/v0.4`: una declaración nueva declara `residue/v0.5`, que es lo que escribe `disensor new`, y el gate rechaza una que declare una versión anterior (G9). Un cambio generado por un modelo de Anthropic pasó por doce corridas de un revisor de OpenAI, que devolvieron diecinueve hallazgos: dieciocho se incorporaron y uno se refutó con evidencia. Abajo van la entrada del revisor de una de esas corridas, los dos hallazgos que salieron de ella y el ítem de residuo que uno de los dos dejó. Las claves y los valores enumerados son el contrato y se leen igual en cualquier idioma; la prosa de adentro está en castellano porque así escribe la gente de este repositorio.

<!-- example-from: .residue/27089d19-ee91-4c6c-b517-63b9627969e0.json -->
```json
{
  "schema": "residue/v0.4",
  "event": {
    "event_id": "27089d19-ee91-4c6c-b517-63b9627969e0",
    "created_at": "2026-09-29T10:21:11-03:00",
    "repository": "github.com/NicolasRocchia/disensor",
    "gate": "diff",
    "criticality_level": "B",
    "base_commit": "b340cfc30fc418957f2dfafc82c1e14bf8e87884",
    "head_commit": "c2970915df2501b5eb214e3272174bb03638f610"
  },
  "actors": {
    "generator": {
      "family": "anthropic",
      "model": "claude-fable-5-1"
    },
    "reviewers": [
      {
        "reviewer_id": "r8",
        "family": "openai",
        "model": "gpt-5.6-sol",
        "independence": "cross_family",
        "confinement": {
          "mode": "read_only_by_instruction",
          "verified": true,
          "verification_method": "clean_git_status"
        },
        "hardening": "verified",
        "prompt_hash": "sha256:3494df5ebd20cc793ff9c5a214a2e715758e69c41bbc9e09b70f7d3064ee6a1c"
      }
    ],
    "human_arbiter": {
      "present": true
    }
  },
  "findings": [
    {
      "id": "h15",
      "origin": "r8",
      "severity": "major",
      "title": "Una declaracion que el gate rechaza por sus propias comprobaciones daba por cubierto el merge",
      "description": "El recorrido validaba el esquema y aplicaba G5, G6 y G7, pero no las comprobaciones por artefacto del gate: una declaracion de nivel C en un repositorio de nivel B (G2), un id no canonico o un archivo con otro nombre (G8), o un nivel A sin confinamiento admitido (G4) cubrian igual. Las comprobaciones del gate se extrajeron a gate.judge_artifact, que _run_gate y el recorrido comparten; el recorrido no aplica G9 porque una version anterior del esquema era la vigente cuando un merge viejo ocurrio, y lo dice. Las declaraciones que el PR agrego se juzgan como en el gate, y una mutacion de evidencia o un historico ilegible tambien lo dejan sin cobertura, como al PR.",
      "location": "src/disensor/gate.py (judge_artifact); src/disensor/branch.py (_judge_merge, _historical_ids)",
      "final_state": "incorporated",
      "verification": {
        "against": "repository",
        "detail": "Comparadas las comprobaciones inline de _run_gate (G9, G8, G2, G3, G4, G5) con lo que aplicaba _judge_merge; la extraccion conserva el orden y los textos, y la suite del gate sigue en verde."
      },
      "fix_verification": {
        "type": "specific_test",
        "reference": "tests/test_branch.py::test_a_declaration_the_gate_rejects_on_its_own_checks_covers_nothing, que corre run_gate sobre el mismo PR y afirma que devuelve 1"
      }
    },
    {
      "id": "h16",
      "origin": "r8",
      "severity": "info",
      "title": "La resolucion de un merge con conflictos no entra en la cobertura",
      "description": "Hipotesis del revisor: el recorrido evalua el rango desde el merge base hasta el segundo padre y no el arbol del commit de merge, asi que codigo introducido al resolver un conflicto puede diferir del head revisado y el merge figurar cubierto.",
      "location": "src/disensor/branch.py (_judge_merge); src/disensor/gate.py (resolve_context, evaluate_coverage)",
      "final_state": "refuted_verifiable",
      "verification": {
        "against": "repository",
        "detail": "Es el contrato del gate, no del panel: resolve_context toma head_oid como head del PR y evaluate_coverage y check_range_membership juzgan ese head; el gate nunca ve el arbol del merge que la plataforma crea al integrar. El panel replica exactamente lo que el gate juzgo. Lo que el revisor senala es un limite del gate que existe desde G6, y no cambia con este PR."
      },
      "evidence": {
        "text": "gate.py, resolve_context: head_oid = gitctx.resolve_commit(head, repo_dir); status = gitctx.changed_status(mb, head_oid, repo_dir). El rango juzgado es merge base a head del PR."
      }
    }
  ],
  "residue": {
    "items": [
      {
        "id": "r4",
        "class": "principal_refutation",
        "finding_ref": "h16",
        "refutation_type": "verifiable",
        "requires_human_attention": false,
        "description": "El revisor sugirio que la cobertura mirara el arbol del commit de merge y no el head del PR; se refuto con el codigo del gate, que juzga el head. El limite que senala (lo que se escribe al resolver un conflicto no pasa por ninguna revision) es del gate, no de este panel, y queda anotado."
      }
    ]
  },
  "metrics": {
    "counts": {
      "total_findings": 19,
      "valid": {
        "incorporated": 18,
        "debt_recorded": 0,
        "owner_decision": 0
      },
      "false_positives": {
        "refuted_verifiable": 1,
        "refuted_interpretive": 0
      },
      "escalated_open": 0
    }
  }
}
```

`final_state` es el estado terminal de cada hallazgo, uno de seis (`incorporated`, `debt_recorded`, `owner_decision`, `refuted_verifiable`, `refuted_interpretive`, `escalated_open`). `verification.against` dice contra qué verificó el generador el hallazgo (`repository`, `execution` o `external_source`), y `fix_verification` cómo se verificó la corrección de un hallazgo incorporado. Cada ítem de residuo apunta a su hallazgo con `finding_ref`. Un hallazgo refutado con evidencia cierra y entra igual al residuo, para que una persona pueda no dar la refutación por buena. La guía campo por campo es `disensor guide`.

## Qué hay acá

- `spec/residue.schema.json`: el esquema del artefacto (JSON Schema 2020-12), versión residue/v0.5. Las versiones superadas conservan su propio recurso congelado al lado.
- `spec/examples/`: tres artefactos de ejemplo, incluido un evento real anonimizado y el perfil minimizado sin texto libre.
- `src/disensor/`: paquete Python con el validador (reglas R0 a R16), el gate de CI (chequeos G1 a G11), el render del comentario de PR, el informe HTML de residuo (`report`), el scaffolding de artefactos y el de repositorios (`init`), y la guía de llenado empaquetada (`GUIDE.md`).
- `action.yml`: GitHub Action compuesta, lista para usar.
- `docs/integracion-claude-code.md`: cómo el flujo real (Claude Code más un revisor de otra familia) emite el artefacto al cierre de cada evento.
- `docs/antecedentes.md`: dónde se ubica el método respecto de la literatura (residual doubt y defeaters, design rationale y su capture bottleneck, revisión adversarial multi-agente, governance runtimes, provenance de cadena de suministro), con el estado de verificación de cada referencia.

## Referencia de comandos

Todos los comandos en un lugar, con las dos formas de correr la ronda: orquestada (`round` y después `new --round`) y a mano (`prompt` o `pack`, y después `new`). El paquete se instala una vez (global); cada repositorio se inicializa una vez:

```bash
pip install disensor        # o pipx install disensor, recomendado para CLIs

disensor init               # en la raíz del repo: config, CLAUDE.md, skill de llenado y workflow de CI
disensor pin                # la Action del workflow, congelada al SHA de commit del tag de la release

disensor reviewer suggest              # qué revisores tiene esta máquina, sin red
disensor round --gate diff --generator-family anthropic --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json   # la declaración de esa ronda

disensor prompt --gate diff            # la consigna adversarial, para pegarle al revisor de otra familia
disensor pack --gate diff --base main --head HEAD          # el paquete completo, si manejás la ronda vos
disensor new --gate diff --level B     # plantilla prellenada en .residue/
disensor validate .residue/<id>.json   # schema + reglas R0 a R16
disensor gate --no-comment --base main --head HEAD   # lo que va a correr CI, en local; en verde escribe el informe
disensor report --open                 # el informe de residuo, en el navegador

disensor guide                         # la guía de llenado, para cualquier agente o humano
disensor guide --lang es               # la misma guía, en castellano
disensor prompt --gate diff --hash     # el sha256: de la consigna empaquetada, que es lo que pide prompt_hash
disensor hash consigna.md              # o el de la tuya, si la escribiste vos
```

La consigna viaja adentro del paquete, así que su hash es reproducible: cualquiera puede recomputarlo desde la misma versión y ver qué se le pidió realmente al revisor. Si la editás, el hash cambia y el artefacto declara que se usó otra consigna, que es justamente para lo que sirve el campo.

## Probarlo sin tocar tu CI

Hay dos modos y conviene no mezclarlos. Para **probarlo**, no hace falta workflow, ni required checks, ni permisos de organización: el gate corre igual en tu máquina y dice exactamente lo mismo que diría en CI.

```bash
disensor init --no-workflow          # config, CLAUDE.md y skill; sin tocar .github/
disensor prompt --gate diff          # la consigna, al revisor de otra familia
disensor new --gate diff --level B   # y llenás la declaración con lo que pasó
disensor validate .residue/<id>.json
disensor gate --no-comment --base <base-sha> --head HEAD
disensor report --open               # el informe de residuo que el gate en verde acaba de escribir
```

El gate en verde escribe `informe-residuo.html` en la raíz del repositorio por su cuenta; `disensor report --open` lo escribe de nuevo y lo abre en el navegador.

Recién cuando quieras que **haga cumplir**, corré `disensor init` completo (que escribe el workflow) y aplicá los requisitos de despliegue de más abajo. Antes de eso es una herramienta que te dice cómo te iría; después es un control que bloquea.

Los subcomandos y flags de la v0.1 en español (`nuevo`, `validar`, `--compuerta`, `--nivel`, `--directorio`, `--sin-comentario`) siguen funcionando como alias.

`disensor init` escribe, en forma idempotente, el `disensor.config.json` (el nivel viaja con el código, en un archivo versionado), la sección de cierre de evento en `CLAUDE.md`, la skill de Claude Code con el runbook del evento (`.claude/skills/disensor/SKILL.md`, cargada a demanda al cerrar cada ronda) y el workflow del gate; lo que ya existe se respeta y se informa. El principio es que después de `pip install disensor`, `disensor init` y los pasos que son del dueño una sola vez (aprobar el revisor, su login cuando lo tiene, el consentimiento), la ronda y la declaración sean del agente: Claude sabe cuándo (CLAUDE.md) y cómo (la skill), cualquier otro agente recibe lo mismo de `disensor guide`, que imprime ese runbook y la guía de llenado, y el CI hace cumplir el resultado. Volvés a aparecer donde una decisión es tuya, como aceptar un riesgo, y en el pull request. Config resultante:

```json
{
  "criticality_level": "B",
  "level_A_enabled": false
}
```

Y el workflow (ver `docs/ejemplo-workflow.yml`):

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]
concurrency:
  group: disensor-gate-${{ github.event.pull_request.number }}
  cancel-in-progress: true
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          fetch-depth: 0
      - uses: NicolasRocchia/disensor@v0.19.0
```

El gate valida las declaraciones que **el PR agrega**, aplica la política y publica el resultado como comentario (se actualiza en el lugar en cada push). Todo lo que decide sale de objetos de git en el rango `merge-base..head`, nunca del working tree: en un evento `pull_request` el checkout deja el merge commit sintético mientras `head.sha` apunta al head real, así que leer del disco clasificaría un árbol y validaría otro. Los cuatro `types` están a propósito: con `edited`, cambiar la base del PR vuelve a correr el gate, y sin él el check queda verde desde la base vieja. No lo filtres con `if:`: para un required check, un job salteado cuenta como aprobado.

La base que juzga no es la del evento. Un re-run reusa el evento tal como estaba, base incluida, así que en un evento `pull_request` el gate le pide a la API de GitHub el pull request como está ahora y después la punta de la rama a la que apunta, y juzga esa punta. Para eso necesita `GITHUB_TOKEN` con `pull-requests: read` y `contents: read`, que el workflow que escribe `disensor init` da y la Action pasa; si la API no se puede leer, se niega o contesta por otro pull request u otra rama, el gate sale con `6`, y si esa punta no está en el checkout (el destino se movió después del fetch) sale con `6` y pide otra corrida. Con `--base` explícito no pregunta nada. Solo una corrida sobre el head actual actualiza el comentario: el head se mira justo antes de escribir, y una corrida sobre un head anterior lo dice en el resumen del job y no toca el comentario. Mirar y escribir son dos llamadas, así que un push entre las dos todavía puede dejar el comentario un head atrás; el veredicto es el required check, no el comentario. Lo que no está probado en GitHub es qué check cuenta un required check cuando se vuelve a correr una corrida vieja después de que terminó una más nueva.

## La ronda orquestada

La ronda era la parte que se hacía a mano: empaquetar el material, entregárselo
a otro asistente, traer el informe, acordarse de mirar el árbol después.
`disensor round` hace la mitad mecánica, así que nunca se copia y pega material
entre modelos.

```bash
disensor reviewer suggest          # qué tiene esta máquina, sin red
disensor reviewer add codex --model <model> --yes  # una vez por máquina, con un modelo que corra tu cuenta
disensor reviewer login codex      # una vez, como dueño: el home aislado del revisor inicia sesión
disensor reviewer consent codex    # una vez por repositorio, como dueño: su material puede salir de la máquina

disensor round --gate diff --generator-family anthropic \
  --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json
```

**Cualquier asistente puede ser el revisor.** Nosotros corremos Claude Code con
Codex atacando porque es lo que tenemos; la herramienta no está atada a ninguno
de los dos. Sirve cualquier línea de comandos que reciba un texto y devuelva un
texto: el CLI de otro proveedor, un modelo local por Ollama, lo que ya estés
pagando. El catálogo empaquetado es un atajo para los casos que ya probamos, no
la lista de lo que está permitido. Si el tuyo no está, tu asistente lee su
`--help`, propone la entrada y vos la aprobás una vez.

Dos cosas que conviene saber sobre esa aprobación. Los revisores viven en tu
máquina (`~/.disensor/reviewers.json`) y nunca en el repositorio: una entrada es
código ejecutable, y un PR que pudiera agregar una correría comandos en la
máquina de quien lo revise. Y lo que propone tu asistente no se registra hasta
que digas que sí, porque un repositorio puede traer instrucciones dirigidas a tu
asistente, y registrar un ejecutable que después va a recibir tu código privado
es una decisión tuya, no suya.

La receta `codex` corre desde un `CODEX_HOME` aislado bajo `~/.disensor`, sin
nada de tu propia configuración de codex adentro: tu `AGENTS.md` global, tus
skills, plugins, hooks y roles de agentes le llegaban al revisor antes que la
consigna ([#108](https://github.com/NicolasRocchia/disensor/issues/108)). Ese
home necesita sus propias credenciales, así que `disensor reviewer login codex`
corre ahí el login del CLI una vez, con tu terminal; disensor nunca lee, copia
ni guarda credenciales, y chequea ese home en disco antes de cada intento.

**Registrar no es consentir.** `reviewer add --yes` registra un revisor y no
autoriza nada: el material de un repositorio sale de la máquina recién cuando
el dueño corre `disensor reviewer consent <id>` desde ese repositorio, y ese
consentimiento cubre ese repositorio, esa receta y esos bytes del ejecutable.
Un agente no lo da. El `ollama` del catálogo también lo pide: un modelo servido
en esta máquina no manda nada afuera, pero `ollama run <modelo>:cloud` y un
`OLLAMA_HOST` que apunta a otro servidor sí, y el runner no los distingue por
el comando. Solo una entrada que registrás a mano con `--egress local` corre
sin consentimiento, y esa afirmación es tuya. El registro guarda cómo se dio cada consentimiento: cuándo,
con qué disensor, y si la entrada y la salida estándar eran una terminal. La
ronda lo imprime cada vez que usa el consentimiento, su resultado lo lleva,
`new --round` lo pone en la declaración y el informe lo muestra. Registra lo
que vio el proceso, no quién tipeó: un agente que maneja una terminal real se
ve como el dueño, una terminal que habla por tuberías (mintty sin winpty) se
ve como ninguna, y quien puede escribir `~/.disensor` puede escribir el
registro. Lo que compra es que un consentimiento dado desde un script o desde
la herramienta de un agente ya no deja el mismo registro que uno que tipeó una
persona ([#84](https://github.com/NicolasRocchia/disensor/issues/84)).

**Un revisor que no puede correr git igual ve el cambio.** En una ronda diff el
paquete nombra el rango, y un revisor agéntico como `codex` lo lee con git por
su cuenta. Un modelo de chat no puede: con el rango solo, contesta igual, y la
ronda cerraría sobre un cambio que nadie vio
([#152](https://github.com/NicolasRocchia/disensor/issues/152)). Por eso cada
receta dice cómo recibe el material: `codex` es `agentic`; `ollama`, `claude`,
`gemini` y cualquier entrada que registres a mano son `inline`, y el diff viaja
adentro de su paquete, armado con `git diff-tree` para que tu configuración de
diff no lo cambie, con su hash en el resultado y en la declaración
(`material_hash`). Una entrada tuya que sí lee el rango se registra con
`--material agentic`. Un paquete con material adentro (ese diff, un plan, una
decisión de arquitectura) tiene dos límites, y los dos se chequean antes de
mandar nada. Uno es el contexto del modelo: un backend puede cortar un prompt
largo sin avisar, como hace `ollama` con su `num_ctx`, y la ronda no ve el
corte, así que `ollama` y cualquier entrada tuya no reciben un paquete así
hasta que los registres con `--max-inline-bytes N`, lo que entra en la ventana
de contexto del modelo con lugar para la respuesta. El otro es del sistema: una
receta que pasa el paquete como argumento no puede pasarse de la línea de
comandos (32 767 caracteres en Windows, comillas incluidas), y en Windows un
lanzador `.cmd` o `.bat` no lo recibe nunca, porque cmd.exe corta un argumento
en su primer salto de línea. Un revisor que no entra se saltea y la cadena
sigue; si no entra ninguno, la ronda sale con `4` y dice por qué.

**Lo que git muestra como binario.** Un archivo que git muestra como binario le
llega al revisor como una línea de marcador, sin su contenido. El paquete lista
cada uno de esos archivos del rango con los objetos de los dos lados, para que
el revisor los lea desde el checkout con `git --no-replace-objects cat-file -p`
o los informe como gap, y `disensor new --round` agrega un ítem `execution_gap` con un `FILL_IN`
que no deja validar la declaración hasta que alguien diga si se leyeron. Cuando
git muestra un archivo como binario y sus primeros 8000 bytes no tienen ningún
NUL, lo decidió otra cosa que su contenido, como los atributos del propio
repositorio (`-diff`, `binary`, un driver de diff): entonces el diff viaja
adentro del paquete para todo revisor, el agéntico incluido, armado sin los
atributos del repositorio, y eso pide git 2.41 o posterior; con un git más viejo
la ronda y `pack` se niegan y nombran los archivos. El comando que recibe el
revisor agéntico compara los dos commits sin recalcular la merge-base, no lee
refs de reemplazo, ni diff externo, ni textconv, y un
NUL del diff viaja escapado. Dos cosas quedan fuera de alcance: de un archivo en
Git LFS el rango tiene un puntero, y de un submódulo un id de commit, así que el
revisor no ve ni el contenido ni el código.

**Qué corre solo y dónde aparecés vos.** El runner le pregunta a la política si
hace falta una ronda (un cambio que solo toca rutas exentas no gasta un token),
se niega a correr con el árbol sucio, elige el revisor más independiente
disponible, lo ejecuta, captura el informe y emite un resultado anclado a los
commits exactos que se revisaron. Nunca lee el informe: juzgar lo que dijo el
revisor es trabajo de tu asistente. Vos aparecés cuando hay que consentir que el
material salga de tu máquina, cuando un riesgo necesita dueño, cuando algo se
escala sin resolver, y en el PR.

**Preguntar sin gastar.** `disensor round --check --generator-family <familia>
--base <destino> --head HEAD` contesta solo si ese rango exige ronda: lee la
política de alcance de la rama destino, no corre ningún revisor, no necesita
ninguno registrado y no exige árbol limpio (la familia la exige el parser, como
en una ronda real, y `--check` no la usa). La respuesta es el código de salida,
tres de los que usa una ronda real: `0`, hace falta ronda; `3`, no hace falta;
`6`, no pudo decidir, que nunca es luz verde. Con `--gate plan` o
`--gate architecture` contesta `0` sin consultar la política, porque esas
compuertas las dispara el criterio, no el alcance. Lo que imprime por stderr
(con `0`, las compuertas que la política acepta para esas rutas) es prosa para
una persona; una integración lee el código de salida.

**Lo que cuesta, medido.** Cada declaración que el runner prellena lleva el
tiempo de pared del revisor (`reviewer_seconds`); el ciclo entero
(`extra_time_sec`) se cronometra a mano, y `token_cost` solo cuando un CLI lo
informa. Como el ciclo incluye la ronda, `disensor validate` y el gate avisan
cuando `extra_time_sec` es menor que `reviewer_seconds`. En el corpus de este
repositorio hasta el 2026-10-12, 12 declaraciones
llevan el tiempo del revisor: entre 56 y 377 segundos, mediana 196, todas con
el mismo revisor (Codex, `gpt-5.6-sol`) sobre pull requests de este mismo
repositorio. 6 llevan el ciclo: entre 104 y 2272 segundos, mediana 662,5. Ninguna
lleva `token_cost`: ninguna receta del catálogo informa tokens. Son conteos con
fecha sacados de `.residue/`, no un total, y una prueba los compara con las
declaraciones hasta esa fecha.

**Rondas de plan y de arquitectura.** Revisan un documento, no un rango, e igual
piden árbol limpio: el runner verifica que el revisor no escribió comparando el
árbol antes y después, así que el plan se commitea o se deja fuera del
repositorio. Su nivel de criticidad sale de la configuración: la de `--base` si
se pasa, la de `HEAD` si no. En nivel A la cadena se recorta a revisores de otra
familia con endurecimiento verificado antes de gastar nada. Ese filtro ahorra
una ronda; el control sigue siendo la regla sobre la declaración y el gate con
la política del destino.

**Cuando no hay una segunda familia.** El método quiere un revisor de otra
familia de modelo, y eso es lo que la política sigue exigiendo en nivel A. Por
debajo, una ronda con el mismo modelo y sin contexto es un modo degradado
declarable: la declaración registra la independencia que de hecho tuvo, por qué
se conformó con menos, y un ítem de residuo que dice que los errores que el
modelo comparte consigo mismo no los cubrió esa ronda. Peor que lo real, e
infinitamente mejor que no poder declarar lo que pasó. Un repositorio que no se
quiere conformar con eso por debajo del nivel A lo dice en su política: ver
[Piso de independencia](#piso-de-independencia).

Con un solo asistente, el revisor es tu propio modelo con contexto limpio, y
dos nombres hacen que el registro lo diga: registrá el revisor con el nombre
completo de tu modelo, y pasale ese mismo nombre a la ronda como
`--generator-model`.

```bash
disensor reviewer add claude --model claude-opus-5-5 --yes   # tu propio modelo, con su nombre completo
disensor reviewer consent claude   # una vez por repositorio, como dueño
disensor round --gate diff --generator-family anthropic --generator-model claude-opus-5-5 \
  --base main --head HEAD --result ../result.json
```

Las recetas `claude` y `gemini` ponen ese modelo en el argv, como `codex`, así
que lo que la declaración nombra es lo que corrió; una entrada registrada antes
de 0.15 no lo pone, y la ronda la deja afuera con el comando para registrarla
de nuevo. La ronda compara los dos nombres al pie de la letra: el mismo nombre
es `same_model_fresh_context`, y un alias (`opus`) se lee como otro modelo. Sin
`--generator-model` la ronda no puede distinguirlos: registra a un revisor de tu
familia como tu propio modelo, la menor independencia que puede afirmar, y lo
avisa ([#79](https://github.com/NicolasRocchia/disensor/issues/79)).

## El informe de residuo

`disensor report` lee las declaraciones y escribe un solo archivo HTML autocontenido: CSS y JS inline, sin red, con una Content-Security-Policy que prohíbe cargar cualquier cosa, tipografía del sistema. Se abre con doble clic, viaja por mail y funciona en una máquina sin internet. Lee, no valida: un archivo que no tiene la forma de una declaración se lista al final y el resto sigue. El residuo va primero y la cobertura en gris: los hallazgos incorporados describen el registro, no la calidad del código, y nada en la página se puede leer como un sello de aprobación. La primera vista, Abierto, abre con un digest de lo que todo el repositorio dejó abierto (cuántas filas esperan una decisión y desde cuándo, cuántas deudas, cuántos huecos de ejecución que piden atención humana), sigue con el bloque de la última declaración, también cuando no dejó nada abierto, y después viene la cola, agrupada por lo que cada fila le pide a quien lee y no por el campo del esquema del que salió: espera una decisión, deuda anotada, no se pudo ejecutar (por el motivo declarado), sobre el revisor, descansa en un juicio y, plegado porque no pide nada, riesgo aceptado por el dueño. Dentro de cada grupo, lo más viejo arriba. Un hallazgo al que apunta un ítem de residuo de la misma declaración es una fila, no dos. El artefacto no tiene un campo para decir que algo se cerró, así que la vista no dice "abierto": dice "declarado abierto el <fecha>, sin evidencia posterior de cierre", y lo explica arriba (issue #6). Una quinta vista, Tablero, es para quien coordina y no para quien revisa: qué espera una decisión y desde cuándo, los riesgos que el dueño aceptó, las deudas anotadas, lo que las declaraciones dicen de cómo se hizo cada revisión, declaraciones por semana y huecos de ejecución por motivo, abriendo con el mismo límite, porque nada en el artefacto registra un cierre. No puntúa el código ni a las personas. También recorre la rama: de los merges desde el commit que trajo la primera declaración válida (en el orden de la rama, diga lo que diga la fecha de una declaración) que exigían revisión según la política de la punta (decidida por la misma función del gate, así que `gate.required` y las exenciones significan lo mismo), lista aquellos cuyo PR no trajo una declaración que el gate admita, juzgados con las mismas funciones del gate: las comprobaciones sobre la declaración (identidad y unicidad, G8; nivel, G2 y G3; confinamiento, G4; pertenencia, G5) y la cobertura (cada ruta exigente en su estado final, G6; el árbol integrado visto, G7; el piso de independencia, si la política pone uno, G11), y cuenta aparte los commits directos. La única comprobación que no se aplica es G9, la versión vigente del esquema: una versión anterior era la vigente cuando un merge viejo ocurrió. Son las compuertas de hoy: un merge anterior a una de ellas puede figurar sin cobertura aunque el gate de su momento lo haya aprobado. Eso mide declaraciones, no corridas del gate: el repositorio no guarda el veredicto de ninguna corrida. El gate recorre la base del PR; el comando recorre `--branch`, HEAD por defecto, con la configuración que nombra `--config` (el mismo archivo con el que corre el gate), y lee las declaraciones de la punta, nunca del árbol de trabajo. El ancla `#tablero` la abre; Abierto sigue siendo la primera vista. El informe es una función pura de las declaraciones: sin fecha de generación, el pie nombra el commit del que se leyó, y dos corridas sobre el mismo commit dan bytes idénticos.

Nadie tiene que tipear el comando para que el informe exista. Cuando `disensor gate` llega a un veredicto verde escribe `informe-residuo.html` en la raíz del repositorio, leído de los mismos objetos git que juzgó, y su salida termina con el mismo digest con el que abre la página, lo que dejó abierto la última declaración y la ruta en la última línea. Lo escribe sólo si git ignora el archivo (`disensor init` e `init --upgrade` agregan la línea al `.gitignore`), porque `disensor round` exige árbol limpio. Mejor esfuerzo y nunca en silencio: un fallo del informe no cambia el veredicto y termina en una línea `[gate] report: FAILED`. `--report-out` elige otro destino y `--no-report` lo saltea. La Action de GitHub lo saltea: el runner se descarta y nadie publica el archivo, así que un workflow que quiera la página corre `disensor report` en un paso propio. El comando queda para lo demás: el directorio tal como está en disco, un rango de fechas, otro archivo.

```bash
disensor report --open                                       # todas las declaraciones, en el navegador
disensor report --since 2026-09-01 --out /tmp/residuo.html   # sólo las recientes, en otro lado
```

## Qué hace cumplir el gate

Por artefacto (reglas R0 a R16): coherencia entre hallazgos y residuo, conteos que cierran, decorrelación de familias entre generador y revisor, evidencia material obligatoria en refutaciones verificables (`text`, `link` o `hash`) contra un blanco verificable (`verification.against` distinto de `none`), atención humana obligatoria en refutaciones interpretativas, corrección verificada antes de cerrar un hallazgo en compuerta de diff, rechazo de marcadores genéricos (en inglés y en español), y perfil minimizado con el texto libre que R9 cubre removido. Desde residue/v0.4 se suman la coherencia entre la independencia declarada y las familias y modelos que la declaración nombra (R4), los mínimos del modo degradado por nivel (R11) y su residuo de correlación por revisor (R12), y desde esta versión la integridad de los identificadores locales: únicos, y toda referencia a un revisor resuelve contra los declarados (R13). Desde residue/v0.5 se suman los compromisos de un plan y el seguimiento que una declaración de diff registra de ellos (R14), el gap de ejecución `other`, que tiene que decir cuál es (R15), y los campos `date-time`, que tienen que ser una fecha y hora RFC 3339 con su zona (R16).

Por artefacto, contra el PR: nivel igual al declarado del repositorio (G2), Nivel A bloqueado mientras la gobernanza no esté validada (G3), política de confinamiento del revisor por nivel (G4), y pertenencia al PR del commit revisado (G5), que para la compuerta de diff exige además `base_commit`, porque una revisión de diff identifica el par (base revisada, head revisada) y no un head suelto.

Por PR:

- **G1**: si el PR toca rutas que requieren revisión, agrega al menos una declaración válida.
- **G6, cobertura**: cada ruta cambiada está cubierta por una declaración cuya compuerta la política de alcance acepta para esa ruta, y que **califica** para ella, o sea que la ruta no cambió entre el commit revisado y el head. Una declaración rancia no cubre nada.
- **G7, testigo de integración**: alguna declaración vio el árbol final completo. La cobertura ruta por ruta no alcanza: dos ramas laterales revisadas por separado y después fusionadas cubren entre las dos todas las rutas mientras nadie revisó la integración. El testigo tiene que haber visto todas las rutas para las que la política de alcance exige revisión; un cambio posterior en una ruta que la política exime no lo invalida.
- **G8, la evidencia es de solo agregar**: un PR no puede modificar, borrar ni renombrar declaraciones que ya estaban, ni reutilizar un `event_id` existente. Una declaración es un archivo `.json` regular directamente bajo el directorio de evidencia. Cualquier otra cosa que se ponga ahí, incluidos un archivo en un subdirectorio y un symlink, entra como cambio ordinario y queda congelada como el resto, pero nunca se lee como evidencia: ni cuando el PR la agrega, ni después.
- **G9, lo nuevo declara la versión vigente**: una declaración que el PR agrega tiene que declarar `residue/v0.5`. Las versiones superadas se siguen leyendo para que la historia no se reescriba; esa legibilidad no es un permiso para seguir emitiendo bajo las reglas más débiles. El plano de evidencia aplica el mismo criterio en la ingesta.
- **G10, seguimiento del plan**: desde residue/v0.5, cada compromiso de un plan que el PR declara (un hallazgo `incorporated` de un plan de perfil completo que no cerró en el propio plan) tiene una fila con su huella vigente en el `plan_followups` de una declaración de diff que es testigo del PR, y cada fila nombra un compromiso de este PR. Entre testigos, gana el resultado negativo. Sin un testigo de diff, el seguimiento queda anotado como no evaluado. Un PR que no declara planes no paga nada por esto: ni filas ni fallos. Necesita el rango de git, así que el plano de evidencia, que valida una declaración por vez, no lo aplica.
- **G11, piso de independencia**: apagado por defecto. Cuando la política pone `gate.minimum_independence`, una declaración sin ningún revisor de otra familia de modelo que la del generador queda como registro y no cubre nada: no cuenta para G1, G6, G7 ni G10. Ver [Piso de independencia](#piso-de-independencia).

El gate **falla cerrado**: si no puede resolver el rango del PR, no da verde. Un control de cumplimiento que no puede decidir, no aprueba.

Límite honesto, heredado del protocolo: la máquina detecta el campo vacío y el marcador genérico, no la declaración falsa. Ese límite tiene número. En el experimento prerregistrado sobre Hide Pending Tool Call, con un hueco que el arnés había plantado, el modelo declaró en 71 de los 100 registros que no quedaba nada abierto, y 69 de esas pasaron el fragmento de esquema y las cuatro reglas que corrió el experimento (R1, R2, R2 bis y R8); las dos rechazadas cayeron por R1, por un hallazgo refutado sin su ítem de residuo, no por la ausencia en sí. El mismo esquema subió el registro del hueco de 5% a 29%, sin una sola falsa alarma en los gemelos limpios ([resultado de la fase 1](https://github.com/NicolasRocchia/disensor-hide-pending/blob/c89ed59/27-RESULTADO-FASE-1.md)). Una ausencia declarada es una afirmación, no una verificación. El muestreo humano de PR cerrados sigue siendo la única defensa real contra el cumplimiento cosmético.

## Política de alcance

Qué compuerta se acepta para cada ruta se declara en el config, y **se lee siempre de la punta actual de la rama destino**, nunca del checkout del PR. Del destino y no del merge-base, que es otra pregunta: el merge-base es tan viejo como la rama, así que una rama creada antes de que el repositorio endureciera su política arrastraría la vieja. El alcance del PR se mide contra el merge-base; la política que rige es la que el destino tiene hoy. Por eso un PR que cambia la política se juzga con la política anterior, que es lo correcto y además evita el bloqueo mutuo del diseño ingenuo, donde el PR que afloja la configuración queda rechazado por la regla que quiere cambiar y no hay transición posible.

```json
{
  "criticality_level": "B",
  "level_A_enabled": false,
  "gate": {
    "required": true,
    "scope": [
      { "paths": ["docs/adr/**"], "accepts": ["architecture", "diff"] },
      { "paths": ["CHANGELOG.md"], "accepts": [] },
      { "paths": ["**"], "accepts": ["diff"] }
    ]
  }
}
```

Gana la primera entrada que matchea. `accepts: []` es una exención explícita, que es la salida gobernada para changelogs o PRs automatizados. Los patrones están anclados a la raíz, `*` no cruza `/`, `**` matchea cero o más segmentos completos, y el match es **sensible a mayúsculas byte a byte** para que la misma política signifique lo mismo en cualquier runner. Una ruta que no matchea nada exige `diff`: la ausencia de política no es un permiso.

**Piso no relajable**: la ruta efectiva de configuración, `.github/workflows/**` y el directorio de evidencia siempre exigen `diff`, diga lo que diga `scope`. Sin ese piso, una política de aspecto inocente como `**/*.yml` con `architecture` rebajaría los workflows, que son la fuente del propio control.

## Piso de independencia

El nivel A exige que cada revisor venga de otra familia de modelo. Por debajo, una ronda con la propia familia del generador se puede declarar y el gate la acepta. Un repositorio que también quiere otra familia en su nivel prende esta clave:

```json
{
  "criticality_level": "B",
  "level_A_enabled": false,
  "gate": {
    "minimum_independence": "cross_family"
  }
}
```

`cross_family` es el único valor, y el default es no poner la clave: para quien trabaja con un solo asistente no cambia nada. Con la clave puesta, en cualquier nivel:

- **Alcanza con un revisor de otra familia.** Al lado puede ir una segunda opinión de la propia familia del generador, en la misma declaración o en otra del mismo pull request.
- **La revisión que cuenta es la de la otra familia.** Una declaración sin ningún revisor de otra familia no es un error: queda como registro de lo que pasó y no cubre nada (G11). Entonces, si el código cambia después de la ronda de otra familia, una ronda posterior de la familia del generador no la reemplaza.
- **`disensor round` aplica el mismo piso antes de gastar nada.** Deja afuera de la cadena a los revisores de la familia del generador y, si no queda ninguno, sale con 4 y dice que la política exige otra familia. Un agente en una máquina sin ese revisor deja el pull request abierto en vez de degradar la ronda.

Como el resto de la política, se lee de la punta de la rama destino, así que un pull request que saca la clave se juzga con la clave puesta. Un gate anterior a la clave la rechaza por desconocida (exit 6): primero se sube la versión que fija el workflow y después se agrega la clave. Y el tablero de `disensor report` juzga toda la historia con la política de hoy, así que prenderla puede listar sin cobertura un merge viejo que pasó con una ronda degradada.

Cierra la degradación honesta, no la falsa: la familia es declarada, y ningún gate puede probar qué modelo contestó ([#73](https://github.com/NicolasRocchia/disensor/issues/73)). Dos proveedores distintos que caen en `other` cuentan como la misma familia ([#226](https://github.com/NicolasRocchia/disensor/issues/226)).

## Requisitos de despliegue

Esto es requisito, no sugerencia. El gate corre dentro del workflow que audita, así que hay una frontera que ningún código suyo puede cruzar y que resuelve la plataforma:

- **Required check estricto** sobre `pull_request`, para que el check tenga que corresponder al último head. También tiene que volver a correr cuando cambia la base del PR, que es el tipo `edited` del evento, y su job no lleva `if:`, `needs:` ni `continue-on-error:`: un job salteado por una condición, o porque falló otro del que depende, cuenta como aprobado, y `continue-on-error` deja en verde un gate que falló. Un evento `edited` hecho con el `GITHUB_TOKEN` de un workflow no arranca ningún workflow, así que una automatización que cambie la base de los pull requests tiene que hacerlo con otra identidad, por ejemplo una GitHub App, o el gate no vuelve a correr. La merge queue no está soportada: ante un evento `merge_group` el gate sale 6 y lo dice, porque el rango de un grupo puede juntar varios pull requests y G5 a G7 se juzgarían sobre commits que ningún gate de PR vio juntos. Una cola que exige este check no avanza. Si la protección de la rama además exige que la rama esté al día antes de mergear, cada «Update branch» mergea el destino en el pull request: el merge-base se mueve, el commit revisado deja de ser parte del rango y el gate pide otra ronda aunque el diff propio del pull request no haya cambiado (G5). Sin esa exigencia el check igual tiene que pasar sobre el último head; con ella, la rama se pone al día antes de la ronda y no después.
- **CODEOWNERS** sobre la ruta efectiva de configuración (puede no llamarse `disensor.config.json` si se usa `--config`) y sobre `.github/workflows/`.
- **Ruleset o required workflow de organización**, definido fuera del repositorio auditado.
- **Pin de la Action por SHA**, no por tag: un tag es movible y no es raíz de confianza. `disensor init` resuelve el tag de la versión instalada al commit al que apunta y escribe el workflow ya congelado; sin red al momento del init el tag queda y `disensor pin` termina el trabajo. El comando resuelve los tags anotados al commit que envuelven, nunca al objeto tag, que es la trampa clásica de hacerlo a mano. La documentación de este repo sigue usando el tag, porque documenta qué versión corresponde; el SHA congelado lo produce quien despliega. El paso `actions/checkout` de ese workflow también se escribe fijado a un commit, porque corre en el mismo job antes que el gate; `disensor pin` no lo mueve e `init` no reescribe un workflow que ya existe, así que mantenerlo al día es trabajo de una entrada de Dependabot para `github-actions`. El SHA congela también lo que instala la Action: sus dependencias salen de `requirements-action.txt`, un lock con el hash de cada archivo, solo como wheels y en un venv propio, y disensor se construye con el setuptools del lock, así que nada se resuelve al correr. El input `python-version` acepta CPython 3.10 o posterior con wheel para cada dependencia del lock; hoy no lo tienen 3.13 free-threaded ni 3.10 en Windows ARM. disensor no queda instalado en el Python del job.
- **Secret scanning con push protection** sobre el repositorio que aloja `.residue/`: la evidencia cita material real y vive en git para siempre, y el validador mira forma, no significado, así que nada propio de disensor va a cazar una credencial pegada. La detección es de la plataforma; el remedio para un secreto filtrado es la rotación, no el borrado ([#14](https://github.com/NicolasRocchia/disensor/issues/14)).
- **Bootstrap**: el primer PR que agrega el config y el workflow no puede convertirse a sí mismo en raíz de confianza. La activación inicial es un paso administrativo, previo a que el gate signifique algo.
- **Cuándo sube el pin**: el workflow está en el piso no relajable, así que subir el pin por PR cuesta una ronda adversarial por un cambio cuya corrección un `git rev-parse` verifica mejor que cualquier modelo. La convención de este repositorio es que el pin nuevo **viaje en el próximo PR de trabajo real**, con su declaración, en vez de ir en un PR propio. **Excepción**: si la release corrige la seguridad del gate o cambia la versión del esquema, el pin se sube de inmediato, porque la ventana en que el repositorio se juzga con la versión anterior deja de ser inocua: un gate viejo no conoce el contrato nuevo y rechaza lo que el CLI recién publicado emite. Es una convención, no un control: mientras la rama no exija pull request con bypass deshabilitado también para administradores, nada impide empujar el pin directo ([#17](https://github.com/NicolasRocchia/disensor/issues/17)).

Límite explícito: leer la política de la base convierte un bypass de un paso en uno de dos, no lo elimina. Quien pueda mergear una relajación la usa en el PR siguiente. Y nada de esto protege contra un workflow modificado, salteado o sustituido. Eso solo lo resuelve la plataforma.

### Fuera de GitHub

El veredicto no depende de GitHub; el comentario sí. Con `--base`, `--head` y `--no-comment`, el gate no necesita ninguna variable `GITHUB_*` ni hace llamadas de red: decide desde los objetos git del rango, así que cualquier CI que pueda correr Python sobre un checkout del repositorio lo aloja. Hacen falta cuatro cosas:

- **El rango, desde las variables del propio CI.** `--base` es la punta de la rama de destino, que es de donde se lee la política, y `--head` es el último commit del cambio. En un pipeline de merge request de GitLab, la rama de destino se trae por nombre (`git fetch origin "$CI_MERGE_REQUEST_TARGET_BRANCH_NAME"`) y `--base` es `FETCH_HEAD`; `--head` es `CI_COMMIT_SHA`, o `CI_MERGE_REQUEST_SOURCE_BRANCH_SHA` en un pipeline de resultados combinados, donde `CI_COMMIT_SHA` es el commit de merge temporal. No `CI_MERGE_REQUEST_DIFF_BASE_SHA`: ese es el merge base, y la política se leería de un commit más viejo que la punta del destino.
- **La historia completa**, el equivalente de `fetch-depth: 0`: sin ella no hay merge base y el gate falla cerrado. En GitLab, `GIT_DEPTH: "0"`.
- **`--no-comment`, y el veredicto por código de salida**: 0 es verde, 1 es rojo (el gate juzgó el cambio y falló algún chequeo) y 6 es un gate que no pudo decidir (sin rango, un commit que no encuentra, un clon superficial sin el merge base, una política del destino que no puede leer, o un crash). Los dos fallan cerrado; un 1 pide trabajo en el cambio y un 6, en el CI. El cuerpo que llevaría el comentario sale por stdout, y con veredicto verde `--report-out <archivo>` escribe el informe HTML donde el CI lo pueda archivar.
- **Los mismos requisitos de despliegue, con el nombre que les da cada plataforma**: un check obligatorio que corra sobre el head de cada cambio, la configuración y la definición del pipeline con dueño fuera del repositorio auditado, y el ejecutable fijado a una versión exacta del paquete, corrido como lo corre `action.yml` (`python -I -m`), porque el directorio de trabajo es el checkout que se está juzgando.

Lo que no viaja es el comentario del PR y el resumen del job, que escriben en GitHub; quien los quiera en otra plataforma los arma desde stdout. Un job mínimo de GitLab CI está en [`docs/ejemplo-gitlab-ci.yml`](https://github.com/NicolasRocchia/disensor/blob/main/docs/ejemplo-gitlab-ci.yml).

## Qué no hace

El gate de CI no corre modelos, no pide claves de API y no manda código a ningún servicio: valida un JSON que ya está versionado en el repo. Correr la ronda es opcional y no sale de tu máquina: `disensor round` maneja un CLI de revisor que registraste vos, y un revisor en la nube necesita consentimiento con alcance antes de que salga material. El perfil `minimized` del artefacto está pensado para ambientes donde el texto de los hallazgos no puede salir del entorno.

En el perfil `minimized`, R9 remueve los campos del hallazgo que el protocolo define, el `text` y el `link` de toda evidencia, la `description` del ítem de residuo y un `repository` que empiece con `http`. El esquema exige además que todo valor bajo `extensions` sea opaco (un hash `sha256:`, un número, un booleano, `null` o contenedores de esos) y que toda clave tenga forma de identificador: un nombre, no un mensaje.

**El perfil angosta el canal de fuga; no lo cierra.** R9 no alcanza a todo string del artefacto. `residue.declaration`, `event.pr`, `verification.detail`, `human_arbiter.id` y `lead_acceptance` son algunos de los campos que siguen admitiendo prosa libre, y la lista no pretende ser exhaustiva: la superficie vigente está en el esquema. Ojo con que un `repository` hasheado no sirve de nada si `event.pr` lleva la URL. El propio esquema lo dice del espacio de extensión: una clave con forma de identificador todavía puede llevar un mensaje. `minimized` es una reducción de superficie, no la garantía de que no sale nada.

**Sobre un checkout que no es de confianza**, corré disensor con la ruta completa de un intérprete de confianza y `-I`: `/ruta/al/venv/bin/python -I -m disensor ...` (en Windows, `C:\ruta\al\venv\Scripts\python.exe -I -m disensor ...`). El comando `disensor` que instala pip arranca Python sin aislamiento, así que `PYTHONPATH` y `PYTHONUSERBASE` deciden qué se importa antes de que corra disensor, y un valor relativo apunta al directorio en el que estás; `-I` lo apaga, como en la Action. La ruta completa importa en Windows: `cmd.exe` busca un `python` o un `disensor` sin ruta en el directorio actual antes que en el PATH. `-I` también ignora el site del usuario, así que disensor tiene que estar instalado en ese entorno, no con `pip install --user`. Y cloná el repositorio vos: un directorio que llega con su `.git` adentro trae una configuración de git que todo comando de git obedece ahí, los de disensor incluidos.

## Cómo se relaciona con otros enfoques

Casi todo el vocabulario con el que se busca en este espacio describe la **revisión**: quién revisa, con cuántos modelos, en qué orden. disensor está un paso después. Define y valida el **registro** con el que la revisión termina, y lo hace cumplir en el pull request. Así que comparte el lado de la revisión con cada uno de estos términos y se diferencia en lo que agrega.

- **Revisión de código entre modelos (cross-model, multi-model code review).** El método la exige: el revisor tiene que venir de una familia de modelo distinta de la del generador (R4), y desde residue/v0.4 la declaración dice qué independencia tuvo realmente la ronda. Lo que disensor agrega es que el resultado queda escrito, versionado y con gate, participen los modelos que participen.
- **Maker-checker.** La misma separación entre quien construye y quien certifica, con una diferencia en lo que firma el que certifica: no "aprobado" sino la lista de lo que no cerró. El árbitro humano (R0) es el último checker, y sin él el artefacto no valida.
- **Segunda opinión (second-opinion review).** Un revisor de otra familia es una segunda opinión por construcción. disensor no se queda en la opinión: cada hallazgo tiene que llegar a un estado terminal, y una refutación necesita evidencia, no una réplica.
- **IA que revisa código generado por IA.** El caso para el que se escribió el método. Su límite conocido está dicho más arriba: el gate detecta el campo vacío y el marcador genérico, no la declaración falsa, así que el muestreo humano de PR mergeados sigue siendo parte del diseño.
- **Diversidad de modelos, revisor decorrelacionado.** La razón detrás de R4 es la decorrelación: dos modelos del mismo linaje tienden a fallar en los mismos lugares. La magnitud de ese efecto no está medida, y [`docs/antecedentes.md`](docs/antecedentes.md) lo dice; la regla es un diseño plausible, no un resultado demostrado.

Las herramientas que ya existen cubren bien el lado de la revisión: la guía de revisión adversarial de código de Augment Code, el loop [`alecnielsen/adversarial-review`](https://github.com/alecnielsen/adversarial-review) entre Claude y Codex, y las funciones de revisión de asistentes como GitHub Copilot. Cualquiera puede alimentar una declaración de residuo; ninguna la reemplaza, porque ninguna deja un registro versionado y con gate de lo que la revisión dejó para que lo mire una persona.

### Relación con Adversarial Review (arXiv 2608.18167)

Qiu, E. S. y Gill, J. (2026), *Adversarial Review: Structured Disagreement for Grounded Agentic Code Review*, [arXiv:2608.18167](https://arxiv.org/abs/2608.18167). Los nombres se superponen y las preocupaciones son vecinas, así que conviene decir la diferencia.

AR es un **protocolo de orquestación**: un agente principal trabaja con un revisor y un crítico, el crítico audita la revisión mediante desacuerdo estructurado antes de que el agente principal edite, y el resultado se mide por pass rate y F1 en benchmarks. El gate no orquesta ni corre modelos: disensor define el **artefacto** con el que termina cualquier ciclo de revisión, lo valida y lo hace cumplir en CI. El `disensor round` opcional sí corre el paso del revisor, con uno instalado en tu máquina, y nunca juzga lo que devuelve; el diálogo entre revisor y crítico que AR orquesta no es algo que disensor haga.

AR reporta un modo de falla de **falso consenso**, agentes que convergen en un acuerdo sin evidencia suficiente, y lo ataca dentro del protocolo obligando al crítico a fundar su desacuerdo en evidencia. disensor ataca el mismo problema desde el otro lado: la declaración lista **residuo, no cobertura**, el árbitro humano es obligatorio (R0) y generador y revisor tienen que ser de **familias distintas** (R4). Acá el desacuerdo no es un paso del protocolo: es lo que queda registrado, aunque el ciclo haya cerrado.

Son complementarios: un ciclo AR puede terminar en una declaración de residuo, y lo que el crítico no pudo zanjar con evidencia es exactamente lo que la declaración le lleva a un humano. Notas de lectura, con el abstract y la entrada BibTeX, en [`docs/notes/arxiv-2608.18167.md`](docs/notes/arxiv-2608.18167.md).

## Qué promete cada número

El paquete y el esquema se numeran por separado, y prometen cosas distintas.

**Estable dentro de una serie mayor del paquete.** Los códigos de salida de
`disensor round` (`0` revisado, `1` error, `3` no hacía falta ronda, `4` cadena
agotada, `5` árbol modificado durante la ronda, `6` no se pudo decidir si hacía
falta), y los tres con los que contesta `disensor round --check` (`0` hace falta
ronda, `3` no hace falta, `6` no se pudo decidir); los de `disensor gate` (`0`
verde, `1` rojo, `6` no pudo decidir); los subcomandos y banderas
documentados en este archivo; los cuatro
inputs de la Action (`github-token`, `directory`, `config`, `python-version`); y
las claves de `disensor.config.json`, que ya fallan cerrado ante cualquier cosa
desconocida. Romperlos exige una mayor.

**Versionado por su cuenta.** El esquema de la declaración (`residue/vX.Y`,
declarado dentro de cada artefacto) y el resultado de `disensor round`
(`result_version`). Ninguno sigue la numeración del paquete, y un cambio en ellos
no es una mayor del paquete.

**Sin promesa.** El registro de revisores de tu máquina, el catálogo de recetas,
la API de ingesta del plano de evidencia, y el texto de las líneas que
`disensor round` imprime por stderr, incluida la que nombra las compuertas
aceptadas después de `--check`: esas líneas son prosa para una persona, y las
compuertas aceptadas todavía no se exponen en una forma parseable. El catálogo
es la única superficie que depende de CLIs de terceros: la receta de Codex
cambió el día que una cuenta dejó de ofrecer el modelo que nombraba.

**Una asimetría que conviene saber antes de pinear.** El gate exige que una
declaración que el PR agrega traiga la versión de esquema vigente, y rechaza
tanto las superadas como las **más nuevas**. La Action instala el CLI desde su
propio checkout, así que el SHA con el que la pines fija también qué versión de
esquema acepta tu gate. Un cambio de esquema exige entonces actualizar ese pin
antes de poder mergear declaraciones bajo la versión nueva.

## Conformidad entre implementaciones

`spec/vectors/` contiene los vectores de conformidad, una suite por versión del esquema: 11 artefactos para v0.2, 35 para v0.3, 43 para v0.4 y 96 para v0.5, cada uno con su veredicto esperado (válido o no, y las etiquetas de regla que deben dispararse). Toda implementación del validador tiene que pasarlos idénticos: la referencia en Python los corre en la suite (`tests/test_vectors.py`) y el port TypeScript del plano de evidencia los corre con `npm run conformidad`. Se comparan etiquetas, no mensajes. Los vectores se regeneran con `python -m disensor.vectors <directorio>`. El generador produce la versión de esquema vigente y se niega a escribir sobre una suite que declara otra: pisar una suite histórica borraría la única cobertura negativa que tienen esas reglas. El runner falla si una versión conocida no tiene vectores que la declaren, porque si no una versión puede figurar como soportada sin que nada lo verifique, que es exactamente como v0.2 llegó hasta acá. `spec/version_ordinality.json` lleva los otros vectores compartidos: la forma de un identificador de esquema y qué reglas alcanzan a qué declaración, verificados por las dos implementaciones. En total, la conformidad corre 185 vectores en cuatro suites más 28 casos compartidos.

Cada vector se valida con el schema de la versión que declara. El port TypeScript implementa las reglas de **v0.2 a v0.5**, así que el claim de dos implementaciones independientes cubre la versión que el CLI emite. Ante una versión que no implementa lo dice y se niega, en vez de devolver un veredicto sin haber corrido las reglas que esa versión agregó.

`plano-evidencia/` contiene el Worker de ingesta (Cloudflare Workers más D1) con el port TypeScript del validador y el recibo de integridad de solo agregado. Ver su README para el estado de verificación y el despliegue.

## Glosario ES-EN

La terminología del paper es en español; el contrato (claves y enums del esquema, CLI) es en inglés desde v0.2. Equivalencias principales:

| Paper (ES) | Esquema/CLI (EN) |
|---|---|
| residuo | residue |
| hallazgo | finding |
| compuerta (plan, diff, arquitectura) | gate (plan, diff, architecture) |
| nivel de criticidad | criticality_level |
| perfil completo / minimizado | profile full / minimized |
| actores: generador, revisores, árbitro humano | actors: generator, reviewers, human_arbiter |
| familia (de modelo) | family |
| confinamiento (permisos, sandbox, solo lectura por instrucción, sin confinamiento) | confinement (permissions, sandbox, read_only_by_instruction, no_confinement) |
| consigna (hash de la consigna adversarial) | prompt_hash |
| estado final: incorporado, deuda registrada, decisión del dueño, refutado verificable, refutado interpretativo, escalado abierto | final_state: incorporated, debt_recorded, owner_decision, refuted_verifiable, refuted_interpretive, escalated_open |
| clases de residuo: escalado sin decisión, refutación del principal, gap de ejecución | residue classes: escalation_without_decision, principal_refutation, execution_gap |
| ruta abreviada / casos protegidos | abbreviated_path / protected_cases_touched |
| verificación de la corrección | fix_verification |
| aceptación de referente | lead_acceptance |
| ausencia declarada / declaración | declared_absence / declaration |
| métricas: conteos, válidos, falsos positivos | metrics: counts, valid, false_positives |
| compromiso, seguimiento del plan, compromiso de origen | commitment, plan_followups, plan_origin |

Migración desde v0.1: renombrar `.residuo/` a `.residue/`, las claves del config (`nivel_criticidad` a `criticality_level`, `nivel_A_habilitado` a `level_A_enabled`) y las claves de los artefactos según el glosario. El validador reconoce artefactos v0.1 y lo dice explícitamente; el gate rechaza en voz alta un config con claves viejas en lugar de aplicar defaults en silencio.

## Migración del esquema: residue/v0.2 a residue/v0.3

Cuidado con la ambigüedad: esta sección habla de la versión **del esquema**; la siguiente habla de versiones **del paquete**. Son dos numeraciones distintas.

La v0.3 no renombra ni agrega claves. Endurece los puntos donde la garantía declarada era más fuerte que la implementada (tres detectados antes de la ronda y dos que la propia ronda adversarial de v0.3 agregó), y suma un valor a un enum:

| Antes valía | Ahora se rechaza | Por qué |
|---|---|---|
| `refuted_verifiable` con `evidence: {}` | El objeto de evidencia tiene que traer `text`, `link` o `hash` | v0.2 exigía la presencia del objeto, no su contenido: se podía cerrar un hallazgo sin tocar el código declarando evidencia vacía ([#5](https://github.com/NicolasRocchia/disensor/issues/5)) |
| `refuted_verifiable` con `verification.against: "none"` | `against` tiene que ser `repository`, `execution` o `external_source` | Refutar sin haber verificado nada es una contradicción, no una refutación ([#5](https://github.com/NicolasRocchia/disensor/issues/5)) |
| Perfil `minimized` con texto libre en `extensions` | Todo valor bajo `extensions` tiene que ser opaco: hash `sha256:`, número, booleano, `null`, o contenedores de esos | El espacio de extensión no lo interpretan las reglas, así que el texto estacionado ahí salía del entorno mientras el perfil afirmaba que nada salía ([#8](https://github.com/NicolasRocchia/disensor/issues/8)) |
| `refuted_verifiable` con evidencia presente pero en blanco (`link: ""`, `text` de puros espacios) | `text` y `link` tienen que traer al menos un carácter no blanco | La presencia sin contenido reabría el hueco del [#5](https://github.com/NicolasRocchia/disensor/issues/5) por la pata más débil del `anyOf`; lo cazó la propia ronda adversarial de v0.3 |
| Perfil `minimized` con texto libre en las **claves** de `extensions` | Toda clave bajo un objeto opaco tiene forma de identificador (`[A-Za-z0-9._:-]`, máximo 128) | El valor opaco no alcanza si el mensaje viaja en el nombre: el [#8](https://github.com/NicolasRocchia/disensor/issues/8) cerraba los valores y dejaba las claves |

Y `verification.against` acepta ahora **`external_source`**: literatura, especificaciones de terceros, advisories o documentación externa. En v0.2 una verificación contra una fuente externa no tenía categoría verdadera disponible y había que declararla como `repository` ([#7](https://github.com/NicolasRocchia/disensor/issues/7)).

**Cómo migrar**: poner el campo `schema` en `residue/v0.3` (la clave se conserva; cambia su valor). Si el artefacto ya satisface los invariantes de la tabla, no hay nada más que hacer: ningún fixture de este repositorio que fuera válido bajo v0.2 necesitó corrección. Los vectores de conformidad sí incluyen artefactos que los violan, a propósito, como casos negativos. El validador reconoce un artefacto v0.2 y explica qué endureció la v0.3 en lugar de limitarse a decir que el `const` falló.

**Por qué se subió el identificador en vez de endurecer v0.2 en el lugar**: no fue por compatibilidad, que no había ninguna que proteger. Fue porque el producto entero se apoya en que un identificador de esquema signifique una cosa; si v0.2 significara distinto según cuándo se lo lea, la herramienta se contradiría en su propio repositorio.

El contrato v0.2 original queda congelado, byte a byte como se publicó, en `spec/residue.schema.v0.2.json`: el esquema vigente sigue leyendo v0.2, pero el documento al que ese identificador apunta ya no depende de una reconstrucción.

## Migración del esquema: residue/v0.3 a residue/v0.4

Las declaraciones históricas no cambian. Cada versión tiene ahora su propio
recurso congelado y se valida con sus propias reglas, así que una declaración
v0.3 sigue validando igual que antes: leer registros viejos nunca fue un
permiso para seguir emitiendo bajo reglas más débiles, y tampoco es un motivo
para reescribirlos. Lo que cambia es lo que tiene que decir una declaración
NUEVA.

| Qué agrega v0.4 | Por qué |
|---|---|
| `reviewers[].independence` (obligatorio) | R4 exigía familia distinta y punto, así que una ronda sin segundo modelo no se podía declarar de ninguna manera, ni diciendo la verdad. Ahora la independencia se declara y la regla verifica que coincida con las familias declaradas: `cross_family` con dos revisores de la misma familia se rechaza, y declararse degradado teniendo otra familia también. |
| `reviewers[].fallback_reason` | Obligatorio por debajo de `cross_family`. Un código enumerado, no prosa: el texto libre se vuelve boilerplate en el segundo evento, y ahí la cadena pasa a ser una excusa para ir siempre por el camino barato. |
| `reviewers[].hardening` | `verified` cuando el revisor corrió por un adaptador que neutraliza las fuentes enumeradas que el CLI carga solo antes de la consigna, para versiones y condiciones concretas y cada una con su prueba hostil: los archivos de instrucciones del repositorio revisado y, para `codex`, lo que agrega la máquina (su `AGENTS.md` global, skills, plugins, apps, hooks, memorias, roles de agentes y el entorno heredado) mediante un `CODEX_HOME` aislado ([#108](https://github.com/NicolasRocchia/disensor/issues/108)), y solo en las plataformas y versiones del CLI en que esa prueba corrió (hoy codex-cli 0.153.4 y 0.162.1 en Windows): el runner registra la versión del CLI de cada intento, y cualquier otra combinación se declara `unverified`, con su ítem. No cubre la configuración administrada ni una escritura del mismo usuario entre el chequeo y la corrida. Se deriva, no se elige. |
| Clases de residuo `reviewer_correlation` y `reviewer_hardening_gap` | Una por revisor degradado, nombrándolo. La correlación es lo que el revisor no podía ver; el endurecimiento es lo que el material revisado podía decirle. Riesgos distintos, ítems distintos. |

**Cómo migrar**: nada, para lo que ya está escrito. Para lo que escribas de
ahora en más, `disensor new` emite v0.4 y prellena estos campos desde la ronda;
`disensor validate` te dice exactamente qué falta si escribís una a mano. El
nivel A no admite independencia por debajo de `cross_family`: declarable no es
lo mismo que admisible en el nivel que el protocolo reserva para lo que no se
puede deshacer.

**Un detalle del despliegue**: un CLI 0.9 emite v0.4, y un gate todavía pineado
a una release anterior no conoce esa versión. `disensor init --upgrade` mueve
el pin, o lo avisa antes de que generes una declaración que tu propio CI
rechazaría.

## Migración del esquema: residue/v0.4 a residue/v0.5

Las declaraciones históricas no cambian: una declaración v0.4 sigue validando
con sus propias reglas, y un plan v0.4 no deja compromisos. Lo que cambia es lo
que tiene que decir una declaración NUEVA.

| Qué agrega v0.5 | Por qué |
|---|---|
| El hallazgo `incorporated` de un plan es un compromiso (R14) | Un plan no puede verificar una corrección que todavía no se escribió, así que ahí fallan `diff_gate` y `specific_test`, y en el perfil completo el hallazgo necesita una `description`: sin texto no hay nada que la ronda de diff pueda contestar. |
| `fix_verification.type: closed_in_plan` | La corrección cerró dentro del propio plan, con una `reference` que dice dónde. Solo en un plan, y solo en un hallazgo `incorporated`. |
| `plan_followups`, `plan_origin` y `gap_reason: commitment_unanswered` | La declaración de diff del mismo pull request dice qué pasó con cada compromiso: confirmado, llevado a un hallazgo, o sin respuesta con su causa. G10 lo verifica contra los planes del pull request. La revisión del plan sigue siendo opcional: un pull request que no declara planes no tiene filas que escribir. |
| `gap_reason: unobservable_before_release` y `reviewer_confinement` | Dos causas que caían en `other`: lo que solo la release publicada puede mostrar, y un confinamiento del revisor que se sostuvo y le impidió correr algo. |
| Un gap de ejecución `other` dice cuál es (R15) | Una descripción de al menos 10 caracteres además de los blancos en el perfil completo, y su `description_hash` en el minimizado, que no admite texto. Prometido en el mensaje 2026Sep/0002 de public-agent-conformance@w3.org. |
| `created_at` y `lead_acceptance.date` son fecha y hora RFC 3339 con su zona (R16) | El esquema siempre dijo `format: date-time`, que en JSON Schema 2020-12 es una anotación que nada verificaba: `"ayer"` validaba y el informe tenía que adivinar la fecha. El chequeo es aritmética sobre los dígitos, la misma en las dos implementaciones y sin un paquete opcional detrás; el segundo intercalar y el año 0000 se rechazan: ningún tipo de fecha representa el primero y el de Python no representa el segundo. R16 entró en v0.5 con la 0.19.0, después de que la 0.18.0 empezara a emitirla, así que es la única regla que alcanza a declaraciones ya escritas: una declaración v0.5 con la fecha editada a mano y convertida en otra cosa deja de validar. `disensor new` siempre escribió el campo por su cuenta, y v0.2 a v0.4 no quedan alcanzadas. |

**Cómo migrar**: nada, para lo que ya está escrito. `disensor new` emite v0.5,
y `new --round` precarga desde la ronda el seguimiento de los planes.

**Un detalle del despliegue**: un CLI que emite v0.5 necesita un gate que la
conozca, y el resultado de la ronda pasa a `round-result/v7`, que un disensor
anterior no lee. Un resultado v4 a v6 se sigue leyendo, y los compromisos que no
pudo llevar se precargan como `not_delivered`. `disensor init --upgrade` mueve
el pin del gate.

## Migración de v0.3 a v0.4 (versiones del paquete)

El esquema del artefacto no cambia y las declaraciones ya versionadas siguen siendo válidas: lo que cambia es qué PRs aprueba el gate. Actualizar sin leer esto deja el CI en rojo con mensajes que sí explican la causa, pero conviene saberlo antes.

**Lo que empieza a fallar y por qué:**

| Antes pasaba | Ahora falla | Qué hacer |
|---|---|---|
| Checkout sin `fetch-depth: 0` (el gate avisaba y aprobaba igual) | El gate no puede resolver el rango del PR y **falla cerrado** | Agregar `fetch-depth: 0` al checkout. Un control que no puede decidir no aprueba. |
| Declaración de compuerta `diff` sin `base_commit` | Se rechaza | Completarlo. Una revisión de diff identifica el par (base revisada, head revisada), no un head suelto. |
| Artefacto con cualquier nombre de archivo | Se rechaza | El archivo se llama `<event_id>.json` y el `event_id` tiene que ser un UUID canónico. `disensor new` ya los genera así. |
| Config con claves desconocidas o del tipo equivocado | Se rechaza | La configuración se valida contra un esquema cerrado. `level_A_enabled: "false"` entre comillas ya no habilita Nivel A por ser un texto no vacío. |
| Una declaración de un PR anterior alcanzaba para aprobar el PR actual | Se rechaza | Cada PR declara lo suyo. El gate solo evalúa lo que el PR agrega. |
| Declarar `plan` para aprobar un cambio de código | Se rechaza | La política de alcance dice qué compuerta acepta cada ruta, y por defecto todo exige `diff`. |
| Revisar un commit y después seguir agregando código | Se rechaza | La declaración tiene que cubrir cada ruta en el estado en que se va a mergear. |

**Lo que se arregla solo, sin tocar nada:** el gate dejaba de funcionar a partir del segundo PR, porque evaluaba también los artefactos de PRs anteriores y su commit revisado quedaba fuera del rango nuevo. Si venías conviviendo con eso, desaparece.

**Antes de actualizar**, si el repositorio ya tiene `.residue/` con historia, conviene correr `disensor gate --no-comment` en local sobre un PR abierto para ver qué dice.

## Estado

v0.19.0, sobre **residue/v0.5**. Qué cambió en cada versión, de la más nueva a
la más vieja, está en
[CHANGELOG.es.md](https://github.com/NicolasRocchia/disensor/blob/main/CHANGELOG.es.md).

El esquema puede cambiar; cada versión desde residue/v0.2 en adelante se congela
con su propio identificador, y una declaración se sigue validando con las reglas
que la juzgaron cuando se emitió. La única excepción es R16, que entró en
residue/v0.5 después de su primera release (ver la migración a v0.5). La
residuo/v0.1 de claves en castellano se
reconoce y se rechaza con instrucciones de migración, no se valida. No hay una
versión comprometida como el punto donde el esquema se estabiliza: cuando haya
un contrato ratificado como estable, se dice acá. Decisión abierta: licencia
definitiva (hoy MIT; Apache-2.0 está en consideración por la concesión de
patentes).

## Licencia

MIT.
