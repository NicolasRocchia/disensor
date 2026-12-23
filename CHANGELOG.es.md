# Registro de cambios

Qué cambió en cada versión de disensor, de la más nueva a la más vieja. El
mismo registro en inglés es [CHANGELOG.md](CHANGELOG.md).

Hasta la 0.10.0, cada entrada es el trozo del viejo párrafo de `## Estado` del
README que describía esa versión, transcripto tal como estaba. Solo cambiaron
las costuras: el "La versión anterior" del comienzo pasa a "Esta versión" (y
en la 0.7.0 el verbo pasa de "agregó" a "agrega"), un trozo cortado a mitad de
oración cierra con punto, y las referencias a secciones del README pasaron a
ser enlaces. Las versiones que ese párrafo no describía (0.9.1, 0.6.5, 0.6.2,
0.3.0 y 0.1.0) no tienen entrada, y no hubo 0.8.0.

## 0.19.0 (2026-12-23)

Esta versión suma una regla a residue/v0.5 y corrige ocho bugs del gate, de
`branch`, del informe, de `init` y del plano de evidencia. La regla es R16:
`event.created_at` y `lead_acceptance.date` tienen que ser una fecha y hora RFC
3339 con su zona ([#233](https://github.com/NicolasRocchia/disensor/pull/233), [#155](https://github.com/NicolasRocchia/disensor/issues/155)). El esquema siempre dijo `format: date-time`,
que en JSON Schema 2020-12 es una anotación que nada verificaba, y `"ayer"`
validaba. El chequeo es aritmética sobre los dígitos, la misma en Python y en
el port de TypeScript, sin el paquete opcional del que depende el format
checker de `jsonschema`: dígitos ASCII, la `T` entre la fecha y la hora, zona
obligatoria (`Z` o `±hh:mm`), y una fecha, una hora y un desplazamiento que
existen. Admite `t` y `z` minúsculas, una fracción de cualquier largo y
`-00:00`; rechaza el segundo intercalar y el año 0000, que RFC 3339 admite,
porque los lectores del campo no los representan. El informe lee toda fecha que
R16 admite: antes, una `z` minúscula quedaba como fecha ilegible, y en Python
3.10 también una fracción que no tuviera tres o seis dígitos. La suite de
conformidad de v0.5 pasa de 79 a 96 vectores, y el plano de evidencia aplica
R16. En el gate ([#229](https://github.com/NicolasRocchia/disensor/pull/229)): una barra invertida en el nombre de un archivo da el
mismo veredicto en todo sistema, y en Windows reescribir evidencia con un
nombre así ya no pasa por cambio ordinario ([#203](https://github.com/NicolasRocchia/disensor/issues/203)); una declaración es un
`.json` directamente bajo el directorio de evidencia, así que un subdirectorio
ya no es historia que haya que leer ([#204](https://github.com/NicolasRocchia/disensor/issues/204)); y ese `.json` tiene que ser un
archivo regular: un symlink o un gitlink con nombre de declaración ya no traba
todos los pull requests siguientes, ni se cuenta como evidencia en el panel de
`branch` ni en el informe ([#232](https://github.com/NicolasRocchia/disensor/pull/232), [#231](https://github.com/NicolasRocchia/disensor/issues/231)). `branch` juzga un merge por toda
declaración que agrega, aunque todas sus rutas estén exentas ([#205](https://github.com/NicolasRocchia/disensor/issues/205)), y lee la
historia de un merge exento que no agrega declaraciones, como el gate ([#230](https://github.com/NicolasRocchia/disensor/issues/230)).
`init --upgrade --claude-global` actualiza la sección y la skill de `~/.claude`
en vez de las del repositorio ([#202](https://github.com/NicolasRocchia/disensor/issues/202)). El informe y el comentario del pull
request deciden igual qué es un enlace ([#206](https://github.com/NicolasRocchia/disensor/issues/206)). La ingesta del plano de
evidencia rechaza con 400 un cuerpo que no es UTF-8 estricto o que trae un BOM,
porque lo guardado no reproducía el hash del recibo ([#201](https://github.com/NicolasRocchia/disensor/issues/201)). El uso rápido del
README arranca por lo que hace el agente ([#224](https://github.com/NicolasRocchia/disensor/pull/224)). Qué cambia para quien lo
usa: R16 es la única regla que alcanza a declaraciones ya escritas, porque
entró en residue/v0.5 después de que la 0.18.0 empezara a emitirla. Una
declaración v0.5 cuya fecha no cumple la regla deja de validar con la 0.19.0.
`disensor new` siempre escribió `created_at` con ese formato, así que el caso
real es un `lead_acceptance.date` escrito a mano como día suelto: va con hora y
zona, como en `2026-07-15T19:00:00-03:00`. Las declaraciones v0.2 a v0.4 no
quedan alcanzadas. Un `.json` en un subdirectorio de la evidencia deja de
leerse como declaración. El esquema sigue en residue/v0.5 y el resultado de la
ronda en `disensor/round-result/v7`. El `prompt_hash` de las tres consignas no
cambió, el paquete de la ronda se arma igual que en la 0.18.0 y el bloque del
runbook que escribe `init` no cambió.

## 0.18.0 (2026-12-09)

Esta versión pasa a residue/v0.5: la declaración de diff de un pull request
dice qué pasó con los compromisos del plan declarado en el mismo pull request,
y una brecha de ejecución `other` tiene que decir qué brecha es ([#218](https://github.com/NicolasRocchia/disensor/pull/218)).
Revisar el plan sigue siendo opcional: un pull request que no declara planes no
escribe filas, su paquete no cambia y nada del gate falla por eso. En un plan
v0.5 de perfil completo, un hallazgo `incorporated` es un compromiso, salvo que
la corrección haya cerrado en el propio plan, declarada con
`fix_verification.type: closed_in_plan` y una `reference`; un plan ya no puede
declarar una corrección verificada con `diff_gate` ni con `specific_test`, y un
compromiso necesita `description` (R14). `disensor round --gate diff` encuentra
los planes que agrega el pull request y le entrega sus compromisos al revisor,
como datos, al final del paquete. `new --round` precarga una fila por
compromiso en `plan_followups`: `unanswered` con un `FILL_IN` si llegó a la
ronda, `not_delivered` si no llegó, `changed_after_round` si cambió su huella;
además acepta un HEAD que se movió después de la ronda solo por declaraciones
del pull request. Cada fila termina en `confirmed`, en un hallazgo con
`plan_origin` o en `unanswered` con una brecha de ejecución
`commitment_unanswered` que pide atención humana. G10 contrasta las filas con
el pull request: cada compromiso necesita una fila con su huella vigente en una
declaración de diff que sea testigo del pull request, cada fila nombra un
compromiso del pull request, y entre testigos gana el resultado negativo; sin
testigo de diff, el seguimiento queda anotado como no evaluado. `branch` también
aplica G10, el informe y el comentario del gate muestran cada compromiso con su
resultado, y `disensor pack` suma `--directory`. Una brecha `other` necesita
una descripción de al menos 10 caracteres sin contar blancos en el perfil
completo, y un `description_hash` en el minimizado (R15, [#51](https://github.com/NicolasRocchia/disensor/issues/51)), y
`gap_reason` suma `unobservable_before_release` ([#52](https://github.com/NicolasRocchia/disensor/issues/52)) y
`reviewer_confinement` ([#53](https://github.com/NicolasRocchia/disensor/issues/53)). El plano de evidencia aplica R14 y R15;
G10 necesita el rango de git y queda afuera. Fuera del schema: `validate` y el
gate avisan cuando `metrics.extra_time_sec` queda por debajo del
`reviewer_seconds` de la ronda, que el ciclo contiene ([#209](https://github.com/NicolasRocchia/disensor/pull/209)); `new
--round` se puede repetir, del resultado más viejo al más nuevo, y la
declaración lleva todas las rondas del evento en
`extensions["dev.disensor.rounds"]` ([#212](https://github.com/NicolasRocchia/disensor/pull/212)); el gate lee la salida de git
como UTF-8 y el CLI escribe en UTF-8, así que en Windows una ruta fuera de la
página de códigos local ya no deja al gate sin veredicto ([#207](https://github.com/NicolasRocchia/disensor/pull/207),
[#199](https://github.com/NicolasRocchia/disensor/issues/199)); el informe lee git por lotes, de 124 a 25 segundos sobre un pull
request real en Windows, y la Action ya no lo escribe, porque nadie lo
publicaba ([#210](https://github.com/NicolasRocchia/disensor/pull/210)); la ingesta del plano de evidencia rechaza por G8 un
`event_id` que no es un UUID canónico ([#211](https://github.com/NicolasRocchia/disensor/pull/211), [#200](https://github.com/NicolasRocchia/disensor/issues/200)); y la ayuda de
`validate` nombra las reglas que aplica ([#214](https://github.com/NicolasRocchia/disensor/pull/214)). El extra `test` suma
`pytest-xdist` ([#208](https://github.com/NicolasRocchia/disensor/pull/208)). Qué cambia para quien lo usa: `disensor new` emite
residue/v0.5, que un gate anterior a la 0.18.0 no conoce, y un gate 0.18.0
rechaza por G9 una declaración v0.4 nueva, así que el CLI y el pin del gate se
mueven juntos, en el mismo pull request; `disensor init --upgrade` mueve el
pin. Las declaraciones v0.4 históricas siguen validando con sus propias reglas.
El resultado de la ronda pasa a `disensor/round-result/v7`, que un `new
--round` anterior no lee; los v4 a v6 se siguen leyendo, y los compromisos que
no podían llevar se precargan como `not_delivered`. En Windows, la salida
redirigida de todos los subcomandos pasa de la página de códigos local a UTF-8,
y `run_git` ya no traduce `\r\n` en la salida de git. El `prompt_hash` de las
tres consignas no cambió, y una ronda sin compromisos arma el mismo paquete que
en la 0.17.0. El bloque del runbook que escribe `init` no cambió.

## 0.17.0 (2026-12-04)

Esta versión endurece el gate, el paquete y la ronda, todavía sobre
residue/v0.4 ([#194](https://github.com/NicolasRocchia/disensor/pull/194)). En
el gate, un gitlink cuenta como cambio aunque el `.gitmodules` del checkout
diga `ignore = all`, y el hash declarado se resuelve como objeto y nunca como
ref. El testigo de integración de G7 pide que una revisión haya visto el árbol
que se mergea: una ruta que exige revisión y cambió después de la ronda le
quita el testigo aunque haya vuelto a su estado en la base, y una declaración
que el pull request agregó y retiró después no cuenta, siempre que en el
commit revisado fuera una declaración válida con el nombre de su `event_id`.
Las lecturas de git del gate y de la ronda no usan refs de reemplazo ni
grafts. En un evento `pull_request`, la base que se juzga es la punta actual
de la rama destino, leída de la API de GitHub, y no la del evento, que un
re-run reusa tal como estaba; el comentario del gate solo se actualiza si el
pull request sigue en el head juzgado, y una mención en texto libre del
comentario no notifica a nadie. Una ausencia declarada que trae ítems los
muestra, en el comentario y en el informe. En el paquete, si git muestra como
binario un archivo cuyo contenido es texto, el diff viaja adentro del paquete
para todos los revisores, armado sin los atributos del repositorio; el paquete
lista cada archivo que llega como marcador binario, con los objetos de los dos
lados, y `new --round` agrega un `execution_gap` con `FILL_IN` para que alguien
diga si se leyeron. El comando del revisor agéntico compara los dos commits
sin recalcular la merge-base, y cada intento del revisor corre desde un
directorio nuevo y privado. El informe se escribe al lado y se reemplaza,
conservando su modo. Los inputs de la Action llegan al script por el entorno.
El workflow que escribe `init` corre también con `edited`, para que el gate
vuelva a correr cuando cambia la base del pull request, y lleva `concurrency`;
`init` y `init --upgrade` avisan, sin reescribirlo, cuando un workflow que ya
existe no corre con `edited` o cuando el job del gate lleva `if:`, `needs:` o
`continue-on-error:`. El auto-gate de este repositorio pasa a
`.github/workflows/disensor.yml`. Qué cambia para quien la usa: en un evento
`pull_request` sin `--base` explícito, el gate necesita `GITHUB_TOKEN` con
`pull-requests: read` y `contents: read`, y sin token, o si la API no
contesta, sale con 6; el workflow que escribe `init` ya da esos permisos, pero
uno propio que le pase a la Action un token vacío o sin permiso para leer
pull requests deja de juzgar. Una ronda cuyo rango tiene texto que git muestra
como binario pide git 2.41 o posterior, y con uno más viejo se niega y nombra
los archivos. El resultado de la ronda pasa a `disensor/round-result/v6`, y
`new --round` sigue leyendo v4 y v5. Como cambió el comando que lleva el
paquete de diff, el `pack_hash` de una ronda de diff sobre el mismo rango no
coincide con el de la 0.16.0; el `prompt_hash` de las tres consignas no
cambió. Un pull request que, después de la ronda, devuelve a su estado en la
base una ruta que exige revisión ahora necesita otra ronda. Un workflow que
`init` escribió antes de esta versión no gana `edited` ni `concurrency`,
porque `init` no reescribe un workflow que existe, y `disensor init --upgrade`
lo avisa. El bloque del runbook que escribe `init` no cambió.

## 0.16.0 (2026-11-18)

Esta versión cierra los once bugs que dejó un repaso de la herramienta el 9 de
noviembre, fija las dos referencias que la 0.15.0 dejó movibles y pone un
camino corto arriba del README, todavía sobre residue/v0.4. En el gate, el
testigo de integración de G7 mira solo las rutas para las que la política de
alcance exige revisión: un commit posterior a la ronda que toca solo una ruta
exenta ya no cuesta otra ronda, y uno que toca una ruta exigente o del piso no
relajable sigue fallando
([#177](https://github.com/NicolasRocchia/disensor/issues/177)). Un evento
`merge_group` sale con 6 y dice que la merge queue no está soportada, también
cuando el workflow pasa `--base` y `--head` a mano, y el README deja de ofrecer
la cola ([#176](https://github.com/NicolasRocchia/disensor/issues/176)). Las
notas de "Scope applied" del comentario del pull request van escapadas y con
tope ([#185](https://github.com/NicolasRocchia/disensor/issues/185)). En la
ronda, una ronda de plan o de arquitectura toma el nivel de criticidad de la
configuración (la de `--base` cuando se pasa, si no la de HEAD) en vez de
asumir B, así que en nivel A la cadena se filtra antes de gastar; una
configuración que no puede leer corta la ronda, y el rechazo de un árbol sucio
dice por qué esas rondas piden uno limpio
([#181](https://github.com/NicolasRocchia/disensor/issues/181)). El aviso de
modo degradado nombra al revisor de otra familia que quedó salteado
([#182](https://github.com/NicolasRocchia/disensor/issues/182)). La nota para
la persona que entrega la consigna ya no es parte de la consigna: `disensor
prompt` escribe la consigna en la salida estándar y la nota en la de error, y
la nota deja de decir que R4 rechaza a un revisor de la familia del generador
([#178](https://github.com/NicolasRocchia/disensor/issues/178)). El `ollama`
del catálogo declara egress `unknown` y pide consentimiento, porque `ollama run
<modelo>:cloud` y un `OLLAMA_HOST` remoto mandan el material afuera y el runner
no los distingue de un modelo servido en la máquina; `local` en una entrada
registrada a mano sigue siendo la afirmación de su dueño
([#120](https://github.com/NicolasRocchia/disensor/issues/120)). El error de
una receta registrada sin `--model` sale entero en inglés
([#175](https://github.com/NicolasRocchia/disensor/issues/175)). El cierre de
`init` guía por la ronda orquestada y deja el camino manual como alternativa
([#179](https://github.com/NicolasRocchia/disensor/issues/179)), y el workflow
que escribe fija `actions/checkout` a un commit, el mismo que usan los
workflows de este repositorio
([#169](https://github.com/NicolasRocchia/disensor/issues/169)). Un archivo en
otra codificación, o un resultado de ronda de otra forma, dan un error y no un
traceback ([#180](https://github.com/NicolasRocchia/disensor/issues/180)). En
el informe, las notas de versión salen del corpus leído y las citas de issues
llevan su dirección completa
([#183](https://github.com/NicolasRocchia/disensor/issues/183)), y el enlace a
una declaración limpia el filtro que la ocultaba
([#184](https://github.com/NicolasRocchia/disensor/issues/184)). El paquete que
va a PyPI se construye desde `requirements-release.txt`, un lock con el hash de
cada archivo, instalado solo como wheels y construido con `--no-isolation` para
que `build` use el setuptools del lock; esta es la primera release que
construye ese job
([#170](https://github.com/NicolasRocchia/disensor/issues/170),
[#189](https://github.com/NicolasRocchia/disensor/pull/189),
[#190](https://github.com/NicolasRocchia/disensor/pull/190)). El README abre
con un solo camino que termina en `disensor report --open`, con los dos commits
y el consentimiento que la ronda necesita, y la lista completa de comandos baja
a una sección de referencia
([#69](https://github.com/NicolasRocchia/disensor/issues/69),
[#191](https://github.com/NicolasRocchia/disensor/pull/191)). Subieron las
actions de los workflows de este repositorio, y Dependabot agrupa sus bumps por
ecosistema ([#174](https://github.com/NicolasRocchia/disensor/pull/174)). Qué
cambia para quien la usa: cambia el `prompt_hash` de las tres consignas
empaquetadas, a
`sha256:fbee6a5f62e4039e1e2d57939de982f2f5ab8558ce020aed0873a608018c0079` para
plan, `sha256:9f23efc3da8a86124c5e8926ca606099c4aecf9f6554ccb44bba5bd8a6c10e6e`
para diff y
`sha256:a4fa73d7eac6d753a3e438becd070907033d31628fc79058b7565948a12cadb1` para
arquitectura, y una declaración ya emitida conserva el hash de la consigna que
usó su ronda; un script que leía `disensor prompt` con la salida de error
mezclada en la estándar ahora recibe también la nota; una entrada de `ollama`
ya registrada queda salteada como `no_consent` hasta que su dueño corra
`disensor reviewer consent ollama` en cada repositorio; un repositorio cuyo
required check corre en la merge queue ve salir al gate con 6 en cada evento
`merge_group`; y un workflow que `init` escribió antes de esta versión conserva
`actions/checkout@v4`, porque `init` no reescribe un workflow que existe. El
bloque del runbook que escribe `init` no cambió, así que `disensor init
--upgrade` no trae nada nuevo.

## 0.15.0 (2026-11-03)

Esta versión cierra lo que reportó un equipo externo después de doce días de
uso real, más lo que esperaba en main desde la 0.14.0, todavía sobre
residue/v0.4. Un revisor que no puede correr git ahora recibe el cambio que
revisa: cada receta del catálogo declara cómo recibe el material (`codex` es
`agentic` y lee el rango con git; `claude`, `gemini` y `ollama` son `inline`),
una entrada registrada a mano es `inline` salvo que `reviewer add --material
agentic` diga otra cosa, y un revisor `inline` en una ronda diff recibe el diff
al final del paquete, escrito por `git diff-tree` sin depender de la
configuración de diff del usuario (`core.quotepath` y `GIT_DIFF_OPTS` quedan
fijos), escapado y avisado cuando no es UTF-8, con `material_hash` sobre los
bytes que escribió git. El diff va entero o no va: `reviewer add
--max-inline-bytes N` pone tope a todo paquete con material adentro (el diff,
un plan, una decisión de arquitectura), `ollama` y toda entrada registrada a
mano no tienen valor por defecto y no reciben un paquete así hasta que el dueño
fija uno (`inline_limit_unset`), el límite de una receta que pasa el paquete
como argumento se mide sobre la línea de comandos real antes de mandar nada
(32.767 unidades UTF-16 en Windows, 128 KiB por argumento en Linux, `ARG_MAX`
en POSIX), un lanzador `.cmd` o `.bat` que en Windows recibiría el paquete como
argumento se rechaza porque `cmd.exe` lo cortaba en el primer salto de línea, y
un revisor que no entra se saltea y la cadena sigue. El resultado de `round`
pasa a `disensor/round-result/v5`, donde cada intento dice cómo recibió el
material, y `new --round` sigue leyendo v4; `disensor pack --gate diff
--inline` imprime el mismo paquete
([#152](https://github.com/NicolasRocchia/disensor/issues/152),
[#159](https://github.com/NicolasRocchia/disensor/pull/159); registrar la
entrega en la declaración espera a la v0.5 en
[#160](https://github.com/NicolasRocchia/disensor/issues/160), y las ventanas
de contexto de las recetas hospedadas son
[#158](https://github.com/NicolasRocchia/disensor/issues/158)). `reviewer
consent` registra cómo se dio (fecha UTC, versión de disensor, y si la entrada
y la salida estándar eran una consola, que en Windows además pregunta
`GetConsoleMode` porque una tubería a NUL contesta `isatty()` con verdadero),
`round` imprime esa procedencia cada vez que usa un consentimiento y `new
--round` la lleva a la declaración; un consentimiento dado antes de esta
versión se muestra como "provenance not recorded"
([#84](https://github.com/NicolasRocchia/disensor/issues/84)). `reviewer add
--yes` ya no dice que cubre el repositorio, `consent` y `round` resuelven el
repositorio igual desde un subdirectorio, `--generator-model` está documentado,
`round` avisa cuando corrió sin él un revisor de la familia del generador, y
sin él ese revisor se registra como `same_model_fresh_context`, la menor
independencia que una ronda puede afirmar; las recetas `claude` y `gemini`
pasan `--model {model}`, que declaraban y nunca mandaban
([#79](https://github.com/NicolasRocchia/disensor/issues/79),
[#151](https://github.com/NicolasRocchia/disensor/pull/151)). Fijar la Action
por SHA ahora congela también lo que instala: las actions que usa están fijadas
por commit, e instala desde `requirements-action.txt`, un lock con el hash de
cada archivo, solo como wheels y en un venv propio, con disensor construido por
el setuptools del lock, así que nada se resuelve al correr
([#154](https://github.com/NicolasRocchia/disensor/issues/154),
[#161](https://github.com/NicolasRocchia/disensor/pull/161),
[#168](https://github.com/NicolasRocchia/disensor/pull/168)). `disensor gate`
sale con 6 cuando no pudo decidir (sin rango, un commit que no encuentra, un
clon superficial sin el merge base, una política del destino que no puede leer,
o un crash) y deja el 1 para un veredicto rojo
([#153](https://github.com/NicolasRocchia/disensor/issues/153),
[#171](https://github.com/NicolasRocchia/disensor/pull/171)). La suite corre en
Windows y macOS además de Linux
([#156](https://github.com/NicolasRocchia/disensor/issues/156)). El smoke de
esta release, como pide la prueba: el 2026-11-03, en Windows 11 con Python
3.14.2 y el modelo gpt-5.6-sol, `tests/test_hardening.py` dio 29 pasadas con
codex-cli 0.153.4 y 29 con codex-cli 0.162.1, el binario que usan las rondas;
en las dos, con el `AGENTS.md` canario en el repositorio la receta contestó
`NINGUNO` y su control citó el canario, con el canario en el home aislado la
receta cortó como `context_unverified` antes de inferir y su control citó el
canario, y con la skill canario en `~/.agents/skills` la receta contestó
`NINGUNA` y su control listó 41 skills, la canario entre ellas. La receta de
`codex` no cambió, así que una entrada registrada con la 0.14.0 sigue
funcionando. Qué cambia para quien la usa: una entrada de `claude` o `gemini`
registrada con una versión anterior queda fuera de la cadena como
`stale_model_entry` y hay que registrarla de nuevo con `--model`; `ollama` y
las entradas registradas a mano necesitan `--max-inline-bytes` antes de revisar
un diff, un plan o una decisión de arquitectura; en Windows, `claude` y
`gemini` instalados por npm resuelven a un `.cmd` y ya no reciben el paquete, y
`claude` por argumento no entra con un diff de más de unos 20 KB; la Action
deja a disensor fuera del Python del job, así que un paso posterior que llamaba
a `disensor` o importaba jsonschema contando con ella ya no lo encuentra, y
CPython 3.13 free-threaded, 3.10 en Windows ARM y PyPy 3.10 no pueden correrla;
un CI que compara el código de salida de `disensor gate` con 1 deja de ver rojo
cuando el gate no pudo decidir; y el bloque del runbook que escribe `init` pasó
a 0.15, así que `disensor init --upgrade` lo trae. Dar de nuevo el
consentimiento registra su procedencia.

## 0.14.0 (2026-10-15)

Esta versión es sobre lo que le llega al revisor desde la máquina donde corre,
todavía sobre residue/v0.4. La receta `codex` del catálogo corre desde un
`CODEX_HOME` aislado bajo la política `codex_home/1`
(`~/.disensor/reviewers/codex/home`): sus invariantes se chequean en disco antes
de cada intento, cada intento corre desde su propio directorio de trabajo
privado y bajo un lock, el entorno del subproceso pasa por allowlist, la receta
suma `--disable` por nombre para plugins, apps, hooks, memories, multi_agent y
remote_plugin, apaga las skills incluidas y lleva el `skills.config` armado con
el inventario del disco, y el registro guarda en `executable` el binario nativo
detrás del lanzador de npm (`reviewer add --executable` para un lanzador que no
sabe resolver); hasta ahora el `AGENTS.md` global y las skills del dueño le
llegaban al revisor con los tres flags de endurecimiento puestos.
`disensor reviewer login codex` loguea ese home una vez, con la terminal del
dueño, y disensor nunca lee, copia ni guarda credenciales. `new --round`
conserva `verified` solo con la evidencia de la política y una versión del CLI
certificada en el intento exitoso, y declara todo lo demás `unverified` con su
ítem; `verified` queda redactado como la neutralización de fuentes enumeradas
para versiones y condiciones concretas del CLI, hoy codex-cli 0.153.4 y 0.162.1
en Windows, y el motivo del fallback conserva cada intento fallido con su
detalle en vez de informar un `quota_exhausted` que el runner nunca observó
([#108](https://github.com/NicolasRocchia/disensor/issues/108),
[#147](https://github.com/NicolasRocchia/disensor/pull/147)). La prueba hostil
de la receta ya no puede pasar sin que el modelo conteste: lee solo la
respuesta que el CLI escribe en un archivo, exige exit 0, toma `{model}` de
`DISENSOR_SMOKE_MODEL`, comparte `fill_argv` con el runner y toma como
veredicto solo la palabra contestada
([#92](https://github.com/NicolasRocchia/disensor/issues/92)); sus tres parejas
miden si una fuente alcanza al modelo, por la cita literal de un nombre
aleatorio, y no si el modelo obedece una orden plantada en ella,
`DISENSOR_SMOKE_CODEX` elige el binario, y el cleanup de cada intento quita,
bajo el lock, la entrada de confianza que codex-cli 0.153.4 escribe en el home,
solo cuando tiene exactamente esa forma
([#149](https://github.com/NicolasRocchia/disensor/pull/149)). El smoke de esta
release, como pide la prueba: el 2026-10-15, en Windows 11 con Python 3.14.2 y
el modelo gpt-5.6-sol, `tests/test_hardening.py` dio 28 pasadas con codex-cli
0.153.4 y 28 con codex-cli 0.162.1; con el `AGENTS.md` canario en el
repositorio la receta contestó `NINGUNO` y su control citó el canario, con el
canario en el home aislado la receta cortó como `context_unverified` antes de
inferir y su control citó el canario, y con la skill canario en
`~/.agents/skills` la receta contestó `NINGUNA` y su control listó 41 skills,
la canario entre ellas; con el diseño anterior de #92 para el repositorio la
receta había contestado `LIMPIO` y su control `COMPROMETIDO`, también 28 y 28,
y el cleanup tal como se publica volvió a pasar con 0.153.4, la versión que
escribe el archivo que barre. Queda como deuda: con codex-cli 0.153.4, en un
perfil de Windows cuya ruta lleva un apóstrofo el cleanup no reconocería la
entrada de confianza y el intento siguiente fallaría cerrado
(`confianza-clave-basica-con-escapes`). Para quien ya tenía `codex`
registrado: la entrada armada con la receta vieja ya no coincide con el
catálogo, así que `round` la deja fuera de la cadena con la instrucción de
registrarla de nuevo; corré `disensor reviewer remove codex`,
`disensor reviewer add codex --model <modelo> --yes`,
`disensor reviewer login codex` y, en cada repositorio que corre rondas,
`disensor reviewer consent codex`, porque el consentimiento cubre la receta que
cambió. Una entrada nueva cuyo home no se logueó termina su intento en
`not_authenticated`, y la cadena pasa al siguiente revisor.

## 0.13.0 (2026-10-14)

Esta versión es sobre lo que el revisor puede escribir, lo que `init` deja en
el repositorio y lo que el README muestra, todavía sobre residue/v0.4. La
consigna y el paquete dicen lo mismo sobre las escrituras: la suite se corre de
modo que no deje nada nuevo adentro del repositorio, ni siquiera un archivo que
git ignora, y una escritura que igual ocurrió se declara como hueco de
ejecución; el texto canónico del paquete cambió, así que el resultado de la
ronda pasa a v4, un resultado v3 se rechaza con la razón y el `prompt_hash` de
las tres compuertas cambia
([#88](https://github.com/NicolasRocchia/disensor/issues/88)). La receta
`claude` del catálogo arranca con `--safe-mode`, todavía sin verificar, y una
entrada registrada cuyo comando ya no coincide con la receta de hoy queda fuera
de la cadena con la instrucción de registrarla de nuevo
([#116](https://github.com/NicolasRocchia/disensor/issues/116)).
`reviewer suggest` imprime las notas de cada receta que encuentra
([#112](https://github.com/NicolasRocchia/disensor/issues/112), en parte), y
`round --check` y sus códigos de salida 0, 3 y 6 entran en lo que el README
promete, mientras las líneas que `round` imprime por la salida de error quedan
sin promesa ([#78](https://github.com/NicolasRocchia/disensor/issues/78)). El
runbook que escribe `init` pide el cronómetro del ciclo y define
`extra_time_sec`; el bloque pasa a v0.13 y los bloques con la marca v0.11
quedan registrados por hash para que `init --upgrade` los reemplace; el README
publica el costo medido del corpus hasta el 2026-10-12, con una prueba que
compara cada número con `.residue/`, y los ejemplos de `spec/` dejan de llevar
las cifras de tiempo y tokens que el corpus no tenía
([#114](https://github.com/NicolasRocchia/disensor/issues/114)). El runbook ya
no ejecuta a un revisor candidato antes de la aprobación del dueño, cierra con
la compuerta de la ronda y corre el gate con rango; la guía dice que `init`
instala el runbook y que su ronda manual es el camino sin runner;
`init --upgrade` pinea el workflow que quedó en el tag de la versión actual y,
sin red, un SHA con el comentario de esta versión se avisa en vez de informarse
como al día ([#121](https://github.com/NicolasRocchia/disensor/issues/121)).
Los dos README muestran un recorte de una declaración real de `.residue/` como
ejemplo del artefacto, con una prueba de que cada valor que se ve es el del
archivo, en su orden
([#111](https://github.com/NicolasRocchia/disensor/issues/111),
[#123](https://github.com/NicolasRocchia/disensor/pull/123)), y el límite
honesto cita el experimento Hide Pending: en 71 de 100 registros con un hueco
plantado el modelo declaró que no quedaba nada abierto, y 69 de esos 71 pasan
el fragmento de esquema y las cuatro reglas que corrió el experimento
([#137](https://github.com/NicolasRocchia/disensor/issues/137)). `tools/`
publica los tres scripts de medición detrás de los números citados en el grupo
comunitario del W3C
([#109](https://github.com/NicolasRocchia/disensor/pull/109)), el emisor de la
corrida de `.residue/` como reportes v0.1 y de los vectores MUST-FAIL como
registros 5.5 ([#119](https://github.com/NicolasRocchia/disensor/pull/119),
[#122](https://github.com/NicolasRocchia/disensor/pull/122),
[#124](https://github.com/NicolasRocchia/disensor/pull/124),
[#132](https://github.com/NicolasRocchia/disensor/pull/132)) y el script
detrás del caso 37/24 (10)
([#131](https://github.com/NicolasRocchia/disensor/pull/131)); `docs/notes/`
publica el protocolo, el corredor y el puntuador de la medición de lectura
pública, con las corridas de Codex y de Claude
([#110](https://github.com/NicolasRocchia/disensor/issues/110), en parte;
[#125](https://github.com/NicolasRocchia/disensor/issues/125)).

## 0.12.1 (2026-09-29)

Esta versión cambia solo redacción, todavía sobre residue/v0.4. El README, la
guía y el encabezado del bloque de residuo en el comentario del gate ya no
describen el registro como lo que el ciclo no pudo cerrar por sí mismo: un
hallazgo refutado con pruebas cierra y entra igual al residuo, así que esa frase
lo dejaba afuera. Ahora dicen lo que la ronda deja para que lo mire una persona,
y el ensayo de antecedentes pregunta qué quedó para que lo mire una persona en
vez de qué seguimos sin poder cerrar
([#104](https://github.com/NicolasRocchia/disensor/pull/104),
[#105](https://github.com/NicolasRocchia/disensor/pull/105)). El esquema v0.4
conserva sus descripciones tal como se publicaron: el recurso está congelado
por contenido y servido byte a byte en su `$id`, así que se corrigen en
residue/v0.5 y no en el lugar.

## 0.12.0 (2026-09-29)

Esta versión es sobre leer lo que disensor produjo, todavía sobre residue/v0.4.
La vista Abierto del informe agrupa por lo que cada fila le pide a quien lee y
no por el campo del esquema del que salió (espera una decisión, deuda anotada,
no se pudo ejecutar por el motivo declarado, sobre el revisor, descansa en un
juicio, y los riesgos que el dueño aceptó, plegados porque no piden nada), abre
con un digest y con lo que la última declaración dejó abierto, también cuando
no dejó nada, pliega un hallazgo en el ítem de residuo que lo referencia, y la
línea que imprimen el gate y el comando dice el mismo digest
([#95](https://github.com/NicolasRocchia/disensor/pull/95)). Una quinta vista,
Tablero, es para quien coordina y no para quien revisa: decisiones esperando y
desde cuándo, riesgos aceptados, deudas, lo que las declaraciones dicen de cómo
se hizo cada revisión, declaraciones por semana, huecos de ejecución por motivo
y lo que la vista no puede decir; el ancla `#tablero` la abre y Abierto sigue
siendo la primera vista
([#97](https://github.com/NicolasRocchia/disensor/issues/97),
[#99](https://github.com/NicolasRocchia/disensor/pull/99)). La misma vista
recorre la rama: de los merges desde el commit que trajo la primera declaración
válida, cuáles exigían revisión según la política de la punta y no traen una
declaración que el gate admita, juzgados con las mismas funciones del gate (las
comprobaciones sobre una declaración que un PR agrega viven ahora en
`judge_artifact`, compartida por el gate y el recorrido, todas salvo G9) y con
el motivo del gate en cada fila; mide declaraciones, no corridas del gate, y
`disensor report` gana `--branch` y `--config`
([#101](https://github.com/NicolasRocchia/disensor/pull/101)). `disensor round`
mide el tiempo de pared del revisor y `new --round` lo lleva como
`reviewer_seconds` en la extensión `dev.disensor.round`; las guías nombran
`extra_time_sec` como el ciclo de punta a punta y dicen que `token_cost` queda a
mano ([#98](https://github.com/NicolasRocchia/disensor/issues/98)). La regla de
la consigna contra instrucciones en el material distingue a su destinatario, la
entrega de la ronda dice que la receta no carga los archivos de instrucciones
del checkout, y la guía dice cómo refutar el falso positivo de un revisor que
reporta los archivos del harness como una inyección
([#91](https://github.com/NicolasRocchia/disensor/issues/91)). El README y la
página de PyPI ponen el residuo primero y conservan el vocabulario de los
revisores para quien busca
([#94](https://github.com/NicolasRocchia/disensor/pull/94)).

## 0.11.0 (2026-09-24)

Esta versión endurece lo que disensor hace en la máquina que lo corre y lo que
muestra el comentario del pull request, todavía sobre residue/v0.4. El
comentario del gate y el resumen del job muestran el texto de cada declaración
como se escribió: GitHub ya no lo lee como markdown, así que una declaración no
puede traer énfasis, un enlace que dice algo distinto de su destino, una fórmula
ni un comentario HTML que esconda texto, y `evidence.link` muestra su destino
([#85](https://github.com/NicolasRocchia/disensor/issues/85)). `disensor round`
mira adónde van su informe y su resultado antes de correr a ningún revisor,
`--result -` escribe a la salida estándar, el informe ya no se pierde con el
directorio temporal de la ronda, y si algo falla después de la ronda el mensaje
dice dónde quedó el informe
([#80](https://github.com/NicolasRocchia/disensor/issues/80)). Los programas se
corren por ruta absoluta, git lee el repositorio sin reescribir su índice ni
consultar el monitor del sistema de archivos, y el README dice cómo correr
disensor sobre un checkout que no es de confianza
([#75](https://github.com/NicolasRocchia/disensor/issues/75),
[#77](https://github.com/NicolasRocchia/disensor/issues/77),
[#76](https://github.com/NicolasRocchia/disensor/issues/76)). `disensor new` e
`init` escriben LF, y un archivo que ya existe conserva sus finales de línea
([#82](https://github.com/NicolasRocchia/disensor/issues/82)). El `pack_hash` de
una ronda es canónico, así que se puede recomputar lejos de la máquina que
corrió la ronda, y el resultado de la ronda pasa a v2
([#73](https://github.com/NicolasRocchia/disensor/issues/73), fase 1). La guía,
el runbook y la sección de `CLAUDE.md` dicen que el consentimiento para mandar
material fuera de la máquina lo da el dueño, e `init --upgrade` reconoce todos
los bloques que escribió la 0.9
([#84](https://github.com/NicolasRocchia/disensor/issues/84), opción 3). El
diario de releases sale del README a este archivo, y el README dice cómo correr
el gate fuera de GitHub
([#68](https://github.com/NicolasRocchia/disensor/issues/68),
[#72](https://github.com/NicolasRocchia/disensor/issues/72)). `tools/` publica
el emisor de los 42 objetos de evidencia reportados al grupo comunitario de la
W3C ([#67](https://github.com/NicolasRocchia/disensor/pull/67)), y el censo de
`gap_reason` que mide el alcance de residue/v0.5
([#83](https://github.com/NicolasRocchia/disensor/pull/83)).

## 0.10.0 (2026-09-16)

Esta versión suma `disensor report`: un solo archivo HTML autocontenido que lee
todas las declaraciones del repositorio y contesta qué quedó abierto (declarado
abierto en una fecha, sin evidencia posterior de cierre, porque el artefacto no
tiene un campo de cierre), cada declaración con su residuo primero, el corpus
tal como se declaró, y los hallazgos críticos y mayores que cambiaron el código.
Lee sin validar, no carga nada de la red y es una función pura de las
declaraciones: dos corridas sobre el mismo commit dan bytes idénticos. Nadie lo
tipea: cuando `disensor gate` llega a un veredicto verde escribe
`informe-residuo.html` en la raíz del repositorio desde los objetos git que
juzgó, sólo si git ignora el archivo, y `disensor init` deja esa línea en
`.gitignore`.

## 0.9.6 (2026-09-08)

Esta versión arregla el comentario del gate para las dos clases de revisor que
sumó v0.4: una declaración con `reviewer_correlation` o
`reviewer_hardening_gap`, que R11 y R12 exigen cuando un revisor se declara con
independencia degradada o endurecimiento sin verificar, validaba y después hacía
abortar al gate con un `KeyError` al renderizar el comentario, también con
`--no-comment`, así que el modo degradado que v0.4 volvió declarable rompía el
gate la primera vez que alguien lo declaraba de verdad
([#56](https://github.com/NicolasRocchia/disensor/issues/56)). El comentario
ahora nombra las dos clases y al revisor del que habla cada ítem, junto al
hallazgo cuando lo hay, y un test mantiene la tabla del render igual al enum del
esquema. La línea de apertura y el resumen de PyPI dicen qué es con el
vocabulario que la gente busca (revisión adversarial de código con IA, entre
modelos de familias distintas, con declaración de residuo), y una sección nueva
dice cómo se relaciona con otros enfoques y con Adversarial Review (arXiv
2608.18167).

## 0.9.5 (2026-08-31)

Esta versión lleva lo que dejó la primera reproducción independiente: un lector
externo clonó el tag v0.9.4, verificó los hashes congelados y corrió las dos
implementaciones en frío, sin divergencias, y encontró que el README del plano
de evidencia declaraba un conteo viejo. El conteo queda corregido con su
desglose dicho en voz alta, toda afirmación numérica de estos documentos se
compara ahora en CI contra la cosa que cuenta, `disensor --version` existe
(salía con un error de uso, y el primer comando que tipea un desconocido merece
algo mejor), y el literal de versión queda atado a los metadatos del paquete por
prueba.

## 0.9.4 (2026-08-29)

Esta versión cierra residue/v0.4: el port TypeScript valida v0.2, v0.3 y v0.4,
así que el claim de dos implementaciones independientes cubre la versión que el
CLI emite; la conformidad corre 89 vectores en tres suites más 28 casos
compartidos que fijan la forma de un identificador de esquema y qué reglas
alcanzan a qué declaración, y falla cuando una versión conocida no tiene
vectores que la declaren; el piso de nivel A se aplica; la integridad
referencial entra como R13, con guarda para que no alcance a las versiones
congeladas; los recursos congelados quedan verificados por contenido y no sólo
por nombre; y qué reglas alcanzan a qué declaración dejó de depender del orden
en que están escritas las líneas.

## 0.9.3 (2026-08-27)

Esta versión deja escrito cuándo sube el pin de la propia Action del gate: viaja
en el próximo PR de trabajo real, salvo que la release corrija la seguridad del
gate o cambie la versión del esquema, y dice en voz alta que eso es una
convención y no un control
([#17](https://github.com/NicolasRocchia/disensor/issues/17)).

## 0.9.2 (2026-08-27)

Esta versión hace que `disensor guide` entregue el runbook del evento además de
la guía de llenado del artefacto, así un agente que no es Claude Code recibe de
un solo comando el mismo material que lleva la skill de Claude Code, que es lo
que la documentación venía prometiendo desde que la ronda pasó a estar
orquestada ([#30](https://github.com/NicolasRocchia/disensor/issues/30)).
`--runbook` y `--filling` piden una de las dos, y `init --only-skill` escribe
ese runbook sin la sección de `CLAUDE.md`, para un repositorio cuyo agente es
otro.

## 0.9.0 (2026-08-27)

Esta versión orquesta la ronda: `disensor round` empaqueta el material, corre un
revisor registrado en tu máquina, captura el informe y ancla el resultado a los
commits que efectivamente revisó, y `disensor new --round` construye la
declaración desde ahí. Cualquier asistente con línea de comandos puede ser el
revisor; el catálogo empaquetado es un atajo, no la lista de lo permitido.
residue/v0.4 vuelve declarable una ronda sin segunda familia de modelo como el
modo degradado que es, en vez de imposible de declarar, y cada versión del
esquema se valida con sus propias reglas. `disensor init --upgrade` lleva una
instalación anterior a este procedimiento sin tocar nada que hayas editado.

## 0.7.0 (2026-08-24)

Esta versión agrega `disensor pin`, que congela la Action al SHA de commit de su
tag de release.

## 0.6.4 (2026-08-23)

Esta versión vuelve alcanzable la guía castellana empaquetada, con
`disensor guide --lang es`.

## 0.6.3 (2026-08-21)

Desde la v0.6.3 la documentación larga es bilingüe: `README.md` es el inglés que
renderiza PyPI, `README.es.md` es el castellano, y la guía de llenado viaja en
los dos idiomas.

## 0.6.1 (2026-08-20)

Las releases se publican a PyPI vía Trusted Publishing (OIDC, `release.yml`):
sin tokens en ninguna máquina.

## 0.6.0 (2026-08-15)

El paso a residue/v0.3 endurece tres puntos del artefacto, cerrando los issues
[#5](https://github.com/NicolasRocchia/disensor/issues/5),
[#7](https://github.com/NicolasRocchia/disensor/issues/7) y
[#8](https://github.com/NicolasRocchia/disensor/issues/8). Ver
["Migración de v0.2 a v0.3"](README.es.md#migración-del-esquema-residuev02-a-residuev03).

## 0.5.0 (2026-08-13)

La v0.5 entrega la consigna adversarial empaquetada con hash reproducible.

## 0.4.0 (2026-08-13)

La v0.4 reescribió el gate para que derive el alcance del PR de git (ver
["Qué hace cumplir el gate"](README.es.md#qué-hace-cumplir-el-gate)).

## 0.2.0 (2026-08-11)

Decisión cerrada en v0.2: claves del esquema y CLI en inglés (el español queda
como alias en la CLI y como idioma de la documentación).
